import os
from typing import Any, Optional
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).parents[3] / ".env"
load_dotenv(dotenv_path=env_path)

from langchain_openai import ChatOpenAI

from .base_client import BaseLLMClient, normalize_content
from .validators import validate_model


class NormalizedChatOpenAI(ChatOpenAI):
    """ChatOpenAI with normalized content output.

    The Responses API returns content as a list of typed blocks
    (reasoning, text, etc.). This normalizes to string for consistent
    downstream handling.
    """

    def invoke(self, input, config=None, **kwargs):
        return normalize_content(super().invoke(input, config, **kwargs))

# Kwargs forwarded from user config to ChatOpenAI
_PASSTHROUGH_KWARGS = (
    "timeout", "max_retries", "reasoning_effort",
    "api_key", "callbacks", "http_client", "http_async_client",
)

# Provider base URLs and API key env vars
_PROVIDER_CONFIG = {
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "ollama": ("http://localhost:11434/v1", None),
    "kimi": ("https://api.moonshot.cn/v1", "MOONSHOT_API_KEY"),
}


class OpenAIClient(BaseLLMClient):
    """Client for OpenAI, Ollama, OpenRouter, and xAI providers.

    For native OpenAI models, uses the Responses API (/v1/responses) which
    supports reasoning_effort with function tools across all model families
    (GPT-4.1, GPT-5). Third-party compatible providers (xAI, OpenRouter,
    Ollama) use standard Chat Completions.
    """

    def __init__(
        self,
        model: str,
        base_url: Optional[str] = None,
        provider: str = "openai",
        **kwargs,
    ):
        super().__init__(model, base_url, **kwargs)
        self.provider = provider.lower()

    def get_llm(self) -> Any:
        """Return configured ChatOpenAI instance."""
        self.warn_if_unknown_model()
        llm_kwargs = {"model": self.model}

        # Provider-specific base URL and auth
        if self.provider in _PROVIDER_CONFIG:
            base_url, api_key_env = _PROVIDER_CONFIG[self.provider]
            llm_kwargs["base_url"] = base_url
            if api_key_env:
                # First try the provider-specific env var
                api_key = os.environ.get(api_key_env)
                if not api_key:
                    # Manually parse .env if load_dotenv failed
                    try:
                        if env_path.exists():
                            with open(env_path, 'r', encoding='utf-8') as f:
                                for line in f:
                                    if line.strip().startswith(f"{api_key_env}="):
                                        api_key = line.split('=', 1)[1].strip().strip("'").strip('"')
                                        break
                    except Exception:
                        pass

                if not api_key:
                    # Then try OPENAI_API_KEY as fallback
                    api_key = os.environ.get("OPENAI_API_KEY")
                
                if api_key:
                    llm_kwargs["api_key"] = api_key
                    llm_kwargs["openai_api_key"] = api_key
                else:
                    pass
            else:
                llm_kwargs["api_key"] = "ollama"
                llm_kwargs["openai_api_key"] = "ollama"
        elif self.base_url:
            llm_kwargs["base_url"] = self.base_url

        # Forward user-provided kwargs
        for key in _PASSTHROUGH_KWARGS:
            if key in self.kwargs:
                llm_kwargs[key] = self.kwargs[key]

        # Native OpenAI: use Responses API for consistent behavior across
        # all model families. Third-party providers use Chat Completions.
        if self.provider == "openai":
            llm_kwargs["use_responses_api"] = True
        
        if self.provider == "kimi" and "k2.5" in self.model.lower():
            llm_kwargs["model_kwargs"] = llm_kwargs.get("model_kwargs", {})
            llm_kwargs["model_kwargs"]["extra_body"] = {"thinking": {"enabled": False}}

        return NormalizedChatOpenAI(**llm_kwargs)

    def validate_model(self) -> bool:
        """Validate model for the provider."""
        return validate_model(self.provider, self.model)
