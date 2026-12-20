"""One small interface over the AI providers people already use.

Each provider turns (system instructions, user prompt) into text. The SDKs are optional
extras, imported only when that provider is picked, so the core package stays stdlib-only.
"""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

from jobagent.config import AIConfig

DEFAULT_MODELS = {
    "claude": "claude-opus-5-5",
    "openai": "gpt-6.2-sol",
    "gemini": "gemini-3.8-flash",
    "ollama": "llama3.2",
}
KEY_ENV = {
    "claude": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
}
EXTRAS = {"claude": "claude", "openai": "openai", "gemini": "gemini"}
OLLAMA_URL = "http://localhost:11434"


class AIError(RuntimeError):
    """The AI provider is missing, misconfigured, or declined the request."""


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, prompt: str) -> str: ...


def _missing_sdk(provider: str, exc: ImportError) -> AIError:
    return AIError(
        f'The {provider} provider needs its SDK: pip install "jobagent[{EXTRAS[provider]}]" '
        f"({exc.name or exc})"
    )


def _api_key(cfg: AIConfig, provider: str, required: bool = True) -> str | None:
    env = cfg.api_key_env or KEY_ENV[provider]
    key = os.environ.get(env)
    if required and not key:
        raise AIError(f"Set {env} to your {provider} API key (it's read from the environment).")
    return key


class ClaudeProvider:
    name = "claude"

    def __init__(self, cfg: AIConfig, client: Any = None) -> None:
        self.model = cfg.model or DEFAULT_MODELS["claude"]
        self.max_tokens = cfg.max_output_tokens
        if client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise _missing_sdk("claude", exc) from exc
            # With no key set, the SDK also picks up an `ant auth login` profile.
            key = os.environ.get(cfg.api_key_env) if cfg.api_key_env else None
            client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        self.client = client

    def complete(self, system: str, prompt: str) -> str:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            # If a safety check declines, the API retries on a suitable model itself.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise AIError("Claude declined this request.")
        return "".join(b.text for b in response.content if getattr(b, "type", "") == "text")


class OpenAIProvider:
    name = "openai"

    def __init__(self, cfg: AIConfig, client: Any = None) -> None:
        self.model = cfg.model or DEFAULT_MODELS["openai"]
        self.max_tokens = cfg.max_output_tokens
        if client is None:
            try:
                import openai
            except ImportError as exc:
                raise _missing_sdk("openai", exc) from exc
            kwargs: dict[str, Any] = {"api_key": _api_key(cfg, "openai")}
            if cfg.base_url:
                kwargs["base_url"] = cfg.base_url
            client = openai.OpenAI(**kwargs)
        self.client = client

    def complete(self, system: str, prompt: str) -> str:
        response = self.client.responses.create(
            model=self.model,
            instructions=system,
            input=prompt,
            max_output_tokens=self.max_tokens,
        )
        return response.output_text or ""


class GeminiProvider:
    name = "gemini"

    def __init__(self, cfg: AIConfig, client: Any = None) -> None:
        self.model = cfg.model or DEFAULT_MODELS["gemini"]
        self.max_tokens = cfg.max_output_tokens
        if client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise _missing_sdk("gemini", exc) from exc
            client = genai.Client(api_key=_api_key(cfg, "gemini"))
        self.client = client

    def complete(self, system: str, prompt: str) -> str:
        interaction = self.client.interactions.create(
            model=self.model,
            system_instruction=system,
            input=prompt,
            generation_config={"max_output_tokens": self.max_tokens},
        )
        return interaction.output_text or ""


PostJson = Callable[[str, dict[str, Any]], Any]


def post_json(url: str, body: dict[str, Any], timeout: float = 600.0) -> Any:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except Exception as exc:
        raise AIError(f"Couldn't reach {url}: {exc}. Is Ollama running (`ollama serve`)?") from exc


class OllamaProvider:
    """A free model running on your own computer through Ollama. Nothing leaves your machine."""

    name = "ollama"

    def __init__(self, cfg: AIConfig, post: PostJson = post_json) -> None:
        self.model = cfg.model or DEFAULT_MODELS["ollama"]
        self.max_tokens = cfg.max_output_tokens
        self.url = (cfg.base_url or OLLAMA_URL).rstrip("/") + "/api/chat"
        self.post = post

    def complete(self, system: str, prompt: str) -> str:
        data = self.post(
            self.url,
            {
                "model": self.model,
                "stream": False,
                "options": {"num_predict": self.max_tokens},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        if "error" in data:
            raise AIError(f"Ollama: {data['error']}")
        return data.get("message", {}).get("content", "")


PROVIDERS: dict[str, Callable[[AIConfig], Provider]] = {
    "claude": ClaudeProvider,
    "openai": OpenAIProvider,
    "gemini": GeminiProvider,
    "ollama": OllamaProvider,
}


def get_provider(cfg: AIConfig) -> Provider:
    if cfg.provider in ("", "none"):
        raise AIError(
            "No AI provider set. Add an [ai] section to config/jobagent.toml, "
            'for example provider = "openai".'
        )
    try:
        factory = PROVIDERS[cfg.provider]
    except KeyError:
        raise AIError(f"Unknown AI provider {cfg.provider!r}") from None
    return factory(cfg)
