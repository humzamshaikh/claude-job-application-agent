from __future__ import annotations

from datetime import date
from pathlib import Path

from jobagent.cli import main
from jobagent.profile import (
    DECLINE,
    QUESTIONS,
    learn_answer,
    learned_answers,
    parse_resume,
    render_profile,
    run_interview,
)

from .conftest import FIXTURES


def test_parse_resume_finds_contact_and_education():
    facts = parse_resume((FIXTURES / "sample_resume.md").read_text())
    assert facts.name == "Jordan Example"
    assert facts.email == "jordan.example@example.com"
    assert facts.phone == "(555) 123-4567"
    assert facts.linkedin == "linkedin.com/in/jordan-example"
    assert facts.github == "github.com/jordanexample"
    assert facts.school == "University of Example"  # from Education, not "College Ave"
    assert facts.degree.startswith("B.S. Computer Science")
    assert facts.graduation == "June 2027"


def test_interview_defaults_demographics_to_decline():
    answers = run_interview(
        input_fn=lambda _prompt: "", print_fn=lambda _msg: None, prefill={"name": "Jordan Example"}
    )
    assert answers["name"] == "Jordan Example"
    for key in ("race", "hispanic", "veteran", "gender", "disability"):
        assert answers[key] == DECLINE
    assert answers["sponsorship"] == "No"


def test_interview_accepts_numbered_choice_and_retries_bad_input():
    replies = iter(["Ada"] + [""] * 8 + ["9", "2"] + [""] * 20)  # "9" invalid, then "2" = "No"
    printed: list[str] = []
    answers = run_interview(input_fn=lambda _p: next(replies), print_fn=printed.append)
    assert answers["name"] == "Ada"
    assert answers["authorized"] == "No"
    assert any("Please enter one of the numbers" in m for m in printed)


def test_render_profile_has_every_question_and_learned_section():
    text = render_profile({"name": "Ada"}, today=date(2026, 12, 21))
    assert "- Legal name (and preferred name, if different): Ada" in text
    assert all(q.prompt in text for q in QUESTIONS)
    assert "## Learned answers" in text and "(not set)" in text


def test_learn_answer_adds_then_updates(tmp_path: Path):
    path = tmp_path / "profile.md"
    path.write_text(render_profile({}, today=date(2026, 12, 21)))
    assert learn_answer(path, "Do you have a non-compete?", "No") == "added"
    assert learn_answer(path, "Are you 18 or older?", "Yes") == "added"
    assert learn_answer(path, "do you have a NON-COMPETE", "No, none") == "updated"
    assert learned_answers(path) == {
        "Do you have a non-compete?": "No, none",
        "Are you 18 or older?": "Yes",
    }


def test_learn_answer_creates_file(tmp_path: Path):
    path = tmp_path / "new.md"
    learn_answer(path, "Q1?", "A1")
    assert learned_answers(path) == {"Q1?": "A1"}


def test_cli_init_and_learn(tmp_path: Path, monkeypatch, capsys):
    out = tmp_path / "profile.md"
    monkeypatch.setattr("builtins.input", lambda _p: "")
    toml = tmp_path / "jobagent.toml"
    template = Path(__file__).parent.parent / "config" / "jobagent.example.toml"
    args = ["--config", str(toml), "init", "--resume", str(FIXTURES / "sample_resume.md"),
            "--output", str(out), "--template", str(template)]  # fmt: skip
    assert main(args) == 0
    from jobagent.config import load_config

    loaded = load_config(toml)  # a valid config, with the resume's graduation date
    assert loaded.candidate.type == "new-grad" and loaded.candidate.graduation == "2027-06"
    assert loaded.tracker.backend == "csv" and loaded.ai.provider == "none"  # template kept
    text = out.read_text()
    assert "jordan.example@example.com" in text and "University of Example" in text
    assert main(["--config", str(toml), "init", "--output", str(out)]) == 1  # no overwrite
    assert main(["profile", "learn", "--question", "Q?", "--answer", "A", "--file", str(out)]) == 0
    assert learned_answers(out) == {"Q?": "A"}
    assert main(["profile", "import-resume", str(FIXTURES / "sample_resume.md")]) == 0
    assert '"graduation": "June 2027"' in capsys.readouterr().out


def test_search_interview_internship_international():
    from jobagent.profile import render_candidate_block, run_search_interview

    replies = iter([
        "1",            # internship
        "2,3",          # data, ml_ai
        "",             # degree default (Bachelor's)
        "2028-05",      # graduation
        "Summer 2027",  # terms
        "3",            # f1-opt
        "",             # sponsorship default -> Yes for F-1
    ])  # fmt: skip
    answers = run_search_interview(input_fn=lambda _p: next(replies), print_fn=lambda _m: None)
    assert answers["type"] == "internship"
    assert answers["role_families"] == ["data", "ml_ai"]
    assert answers["terms"] == ["Summer 2027"]
    assert answers["work_authorization"] == "f1-opt" and answers["needs_sponsorship"] is True
    block = render_candidate_block(answers)
    assert 'role_families = ["data", "ml_ai"]' in block and "needs_sponsorship = true" in block
