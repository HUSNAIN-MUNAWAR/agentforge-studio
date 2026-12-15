import httpx
import pytest

from agent_engine.providers import (
    OllamaProvider,
    OpenAICompatibleProvider,
    ProviderConfigurationError,
    ProviderError,
    ProviderResponseError,
    provider_from_settings,
)


def test_openai_provider_requires_explicit_credentials():
    with pytest.raises(ProviderConfigurationError, match="requires an API key"):
        OpenAICompatibleProvider("", "http://provider.invalid").generate("system", "user")


def test_ollama_transport_failure_is_not_relabelled_as_mock(monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "Client", fail)
    with pytest.raises(ProviderError, match="Ollama provider request failed"):
        OllamaProvider("http://localhost:11434").generate("system", "user")


def test_empty_provider_response_is_rejected(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"response": ""}

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(httpx, "Client", lambda *args, **kwargs: Client())
    with pytest.raises(ProviderResponseError, match="empty response"):
        OllamaProvider("http://localhost:11434").generate("system", "user")


def test_unknown_provider_fails_closed_instead_of_returning_mock():
    with pytest.raises(ProviderConfigurationError, match="Unsupported LLM provider"):
        provider_from_settings("not-a-provider", {"llm_provider": "not-a-provider"})


def test_runtime_provider_override_wins_over_pack_default():
    provider = provider_from_settings(
        "ollama",
        {"llm_provider": "openai_compatible", "openai_api_key": "test-key"},
    )
    assert isinstance(provider, OpenAICompatibleProvider)
