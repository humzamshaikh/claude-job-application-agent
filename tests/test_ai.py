"""AI features, with fake providers and fake SDK clients (no network, no keys)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from jobagent.ai import AIError, get_provider
from jobagent.ai.providers import (
    ClaudeProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAIProvider,
)
from jobagent.ai.rank import ai_rank, parse_json_list
from jobagent.ai.tailor import (
    kit_markdown,
    new_numbers,
    resume_html,
    split_reply,
    tailor,
    unsupported_terms,
)
from jobagent.config import AIConfig, CandidateConfig, config_from_dict
from jobagent.models import Job

FIXTURES = Path(__file__).parent / "fixtures"


class FakeProvider:
    name = "fake"
    model = "fake-1"

    def __init__(self, reply: str):
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, prompt: str) -> str:
        self.calls.append((system, prompt))
        return self.reply


def job(company: str, score: int = 50) -> Job:
    return Job(source="simplify", company=company, title="Software Engineer", url="u", score=score)


# --- config and provider selection ---


def test_ai_config_defaults_to_none_and_validates_provider():
    assert config_from_dict({}).ai.provider == "none"
    assert config_from_dict({"ai": {"provider": "gemini"}}).ai.provider == "gemini"
    with pytest.raises(ValueError, match="provider must be one of"):
        config_from_dict({"ai": {"provider": "skynet"}})


def test_get_provider_explains_how_to_set_one_up(monkeypatch):
    with pytest.raises(AIError, match=r"\[ai\]"):
        get_provider(AIConfig())
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    try:
        import openai  # noqa: F401
    except ImportError:
        with pytest.raises(AIError, match=r"jobagent\[openai\]"):
            get_provider(AIConfig(provider="openai"))
    else:
        with pytest.raises(AIError, match="OPENAI_API_KEY"):
            get_provider(AIConfig(provider="openai"))


def test_claude_provider_uses_fallbacks_and_reads_text():
    seen: dict[str, Any] = {}

    def create(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="hi")],
        )

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    provider = ClaudeProvider(AIConfig(provider="claude"), client=client)
    assert provider.complete("sys", "hello") == "hi"
    assert seen["model"] == "claude-opus-5-5"
    assert seen["system"] == "sys"
    assert seen["fallbacks"] == "default"


def test_claude_refusal_is_an_error():
    def create(**_):
        return SimpleNamespace(stop_reason="refusal", content=[])

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    with pytest.raises(AIError, match="declined"):
        ClaudeProvider(AIConfig(provider="claude"), client=client).complete("s", "p")


def test_openai_and_gemini_providers_pass_instructions():
    seen: dict[str, Any] = {}

    def responses_create(**kwargs):
        seen["openai"] = kwargs
        return SimpleNamespace(output_text="from openai")

    def interactions_create(**kwargs):
        seen["gemini"] = kwargs
        return SimpleNamespace(output_text="from gemini")

    oa = OpenAIProvider(
        AIConfig(provider="openai", model="my-model"),
        client=SimpleNamespace(responses=SimpleNamespace(create=responses_create)),
    )
    gm = GeminiProvider(
        AIConfig(provider="gemini"),
        client=SimpleNamespace(interactions=SimpleNamespace(create=interactions_create)),
    )
    assert oa.complete("sys", "p") == "from openai"
    assert gm.complete("sys", "p") == "from gemini"
    assert seen["openai"]["model"] == "my-model"
    assert seen["openai"]["instructions"] == "sys"
    assert seen["gemini"]["system_instruction"] == "sys"
    assert seen["gemini"]["model"] == "gemini-3.8-flash"


def test_ollama_provider_posts_to_local_chat():
    calls: list[tuple[str, dict]] = []

    def post(url, body):
        calls.append((url, body))
        return {"message": {"role": "assistant", "content": "local reply"}}

    provider = OllamaProvider(AIConfig(provider="ollama", model="qwen3"), post=post)
    assert provider.complete("sys", "p") == "local reply"
    url, body = calls[0]
    assert url == "http://localhost:11434/api/chat"
    assert body["model"] == "qwen3"
    assert body["stream"] is False
    assert body["messages"][0] == {"role": "system", "content": "sys"}


# --- ranking ---


def test_parse_json_list_tolerates_fences_and_rejects_garbage():
    assert parse_json_list('Sure!\n```json\n[{"n": 1, "fit": 80}]\n```') == [{"n": 1, "fit": 80}]
    with pytest.raises(AIError):
        parse_json_list("no json here")


def test_ai_rank_reorders_top_jobs_and_keeps_the_rest():
    jobs = [job("A", 90), job("B", 80), job("C", 70), job("D", 60)]
    reply = (
        '[{"n": 1, "fit": 40, "why": "senior-leaning", "gap": "Go"},'
        ' {"n": 3, "fit": 95, "why": "Python match", "gap": ""},'
        ' {"n": 9, "fit": 99}, {"n": "x"}]'
    )
    provider = FakeProvider(reply)
    ranked = ai_rank(jobs, "Python dev", CandidateConfig(graduation="2027-06"), provider, top=3)
    assert [j.company for j in ranked] == ["C", "A", "B", "D"]
    assert ranked[0].ai_fit == 95 and ranked[0].ai_why == "Python match"
    assert ranked[1].ai_gap == "Go"
    assert ranked[2].ai_fit is None  # skipped by the model, kept after scored ones
    system, prompt = provider.calls[0]
    assert "Never add" in system
    assert "[3] C: Software Engineer" in prompt and "[4]" not in prompt


# --- tailoring ---

REPLY = """\
=== RESUME ===
# Jordan Example
## Experience
- Built Kubernetes services in Python, cutting latency 40%
## Skills
Python, TypeScript
=== CHANGES ===
- Moved Python first
=== ANSWERS ===
### Why are you interested in this company?
I like your product.
=== GAPS ===
- Go
"""

POSTING = "We use Python, Go and Kubernetes. You will build services and cut latency."


def test_split_reply_needs_a_resume_section():
    parts = split_reply(REPLY)
    assert parts["GAPS"] == "- Go"
    assert parts["ANSWERS"].startswith("### Why")
    with pytest.raises(AIError, match="RESUME"):
        split_reply("just some text")


def test_guard_flags_posting_words_and_new_numbers():
    resume = (FIXTURES / "sample_resume.md").read_text()
    assert unsupported_terms(resume, "Built Kubernetes services in Python", POSTING) == [
        "Kubernetes"
    ]
    assert new_numbers("GPA 3.8, 2026", "GPA 3.8, cut latency 40%") == ["40%"]


def test_tailor_builds_a_kit_with_checks():
    resume = (FIXTURES / "sample_resume.md").read_text()
    provider = FakeProvider(REPLY)
    kit = tailor(resume, POSTING, provider, company="Acme", role="SWE", questions=["Why us?"])
    assert kit.needs_review
    assert "Kubernetes" in kit.check_terms and "40%" in kit.check_numbers
    assert "- Why us?" in provider.calls[0][1]
    md = kit_markdown(kit, "Acme", "SWE", profile="- Sponsorship: No")
    assert md.startswith("# Acme - SWE")
    assert "Check these" in md and "Sponsorship: No" in md


def test_resume_html_escapes_and_formats():
    page = resume_html("# Name <x>\n- **Bold** and [site](https://example.com)\n\nPlain")
    assert "<h1>Name &lt;x&gt;</h1>" in page
    assert '<li><strong>Bold</strong> and <a href="https://example.com">site</a></li>' in page
    assert "<script" not in resume_html("<script>alert(1)</script>")


def test_tailor_cli_writes_kit(tmp_path: Path, monkeypatch):
    from jobagent import cli

    toml = tmp_path / "jobagent.toml"
    toml.write_text('[ai]\nprovider = "ollama"\n')
    posting = tmp_path / "posting.txt"
    posting.write_text(POSTING)
    monkeypatch.setattr(
        "jobagent.ai.providers.post_json", lambda url, body: {"message": {"content": REPLY}}
    )
    monkeypatch.setitem(
        __import__("jobagent.ai.providers", fromlist=["PROVIDERS"]).PROVIDERS,
        "ollama",
        lambda cfg: OllamaProvider(cfg, post=lambda u, b: {"message": {"content": REPLY}}),
    )
    out = tmp_path / "out"
    code = cli.main(
        [
            "--config", str(toml), "tailor",
            "--resume", str(FIXTURES / "sample_resume.md"),
            "--job", str(posting), "--company", "Acme", "--out", str(out),
            "--profile", str(tmp_path / "missing.md"),
        ]
    )  # fmt: skip
    assert code == 0
    assert (out / "resume.md").read_text().startswith("# Jordan Example")
    assert "<h1>Jordan Example</h1>" in (out / "resume.html").read_text()
    assert "Answers to paste" in (out / "kit.md").read_text()


def test_portable_prompts_carry_the_rules():
    root = Path(__file__).parent.parent
    assistant = (root / "prompts" / "job-assistant.md").read_text()
    assert len(assistant) < 8000  # ChatGPT Custom GPT instruction limit
    for name in ("job-assistant.md", "tailor-resume.md"):
        text = (root / "prompts" / name).read_text().lower()
        assert "never add" in text or "never invent" in text
    assert "never apply" in (root / "AGENTS.md").read_text().lower()
