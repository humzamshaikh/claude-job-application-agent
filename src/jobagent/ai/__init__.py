"""Optional AI features that work with Claude, OpenAI, Gemini, or a local Ollama model."""

from jobagent.ai.providers import AIError, Provider, get_provider

__all__ = ["AIError", "Provider", "get_provider"]
