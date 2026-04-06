import os
from typing import Any, Optional

from langchain_openai import ChatOpenAI

from .base_client import BaseLLMClient
from typing import Any, Optional, Dict
from langchain_core.messages import AIMessage
from .validators import validate_model

class MoonshotWrapper(ChatOpenAI):
    """Wrapper specifically for Moonshot to handle its strict reasoning format requirements.
    Moonshot API rejects multi-turn tool calls if the assistant message doesn't have reasoning_content.
    """
    
    def _create_message_dicts(self, messages: list, stop: Optional[list] = None) -> list:
        # Langchain ChatOpenAI calls this to format messages before sending to the API
        message_dicts = super()._create_message_dicts(messages, stop)
        
        # We need to deeply mutate the message dictionaries to satisfy Moonshot
        mutated_dicts = []
        for msg in message_dicts:
            # Need to copy to avoid modifying original references that might crash other parts
            new_msg = dict(msg)
            
            if new_msg.get("role") == "assistant":
                # Kimi-k2.5 absolutely requires reasoning_content to exist for ALL assistant messages
                # It specifically checks for this exact string key in the JSON body
                if "reasoning_content" not in new_msg or not new_msg["reasoning_content"]:
                    new_msg["reasoning_content"] = "思考中"
                    
                if new_msg.get("tool_calls"):
                    # Ensure content is not None
                    if new_msg.get("content") is None:
                        new_msg["content"] = ""
                        
                    # Fix: If there are multiple tool calls in history, Moonshot requires EACH 
                    # tool call to be properly formatted and the assistant message to have reasoning
                    for tool_call in new_msg.get("tool_calls", []):
                        if isinstance(tool_call, dict) and "function" in tool_call:
                            if not tool_call["function"].get("arguments"):
                                tool_call["function"]["arguments"] = "{}"
                                
            elif new_msg.get("role") == "tool":
                # If it's a Tool message, we MUST ensure the tool_call_id exists and matches
                if not new_msg.get("tool_call_id"):
                    new_msg["tool_call_id"] = "unknown"
            
            mutated_dicts.append(new_msg)
            
        return mutated_dicts

    def _generate(self, messages: list, **kwargs: Any) -> Any:
        # We must ensure the Langchain Message objects themselves have reasoning_content
        for msg in messages:
            # Langchain's ChatOpenAI._create_message_dicts does not easily allow modifying
            # the resulting dictionary unless we override it entirely.
            # And in modern LangChain, they use convert_message_to_dict instead of _create_message_dicts
            # Let's forcibly mutate the original message additional_kwargs here
            if getattr(msg, "type", "") == "ai":
                if not hasattr(msg, "additional_kwargs"):
                    msg.additional_kwargs = {}
                if "reasoning_content" not in msg.additional_kwargs or not msg.additional_kwargs["reasoning_content"]:
                    msg.additional_kwargs["reasoning_content"] = "思考中"
                    
                if hasattr(msg, "tool_calls") and msg.tool_calls:
                    msg.additional_kwargs["reasoning_content"] = "思考中"
        
        # We also need to monkey patch the payload directly before sending
        # The easiest way is to wrap the client temporarily
        original_client = self.client
        
        class InterceptorClient:
            def __init__(self, client):
                self.client = client
                
            def __getattr__(self, name):
                return getattr(self.client, name)
                
            def create(self, *args, **create_kwargs):
                if "messages" in create_kwargs:
                    for m in create_kwargs["messages"]:
                        if m.get("role") == "assistant":
                            if "reasoning_content" not in m or not m["reasoning_content"]:
                                m["reasoning_content"] = "思考中"
                            if m.get("tool_calls"):
                                if m.get("content") is None:
                                    m["content"] = ""
                        elif m.get("role") == "tool":
                            if not m.get("tool_call_id"):
                                m["tool_call_id"] = "unknown"
                return self.client.create(*args, **create_kwargs)
                
        try:
            self.client = InterceptorClient(self.client)
            return super()._generate(messages, **kwargs)
        finally:
            self.client = original_client

    # Langchain 0.2/0.3 might use convert_message_to_dict instead
    def _convert_message_to_dict(self, message: Any) -> dict:
        # We need to monkey patch the internal method if it exists
        msg_dict = super()._convert_message_to_dict(message) if hasattr(super(), "_convert_message_to_dict") else {}
        
        if getattr(message, "type", "") == "ai" or msg_dict.get("role") == "assistant":
            # Inject reasoning content
            if "reasoning_content" not in msg_dict or not msg_dict["reasoning_content"]:
                msg_dict["reasoning_content"] = "思考中"
                
            if msg_dict.get("tool_calls"):
                if msg_dict.get("content") is None:
                    msg_dict["content"] = ""
                
                # Fix arguments
                for tool_call in msg_dict.get("tool_calls", []):
                    if isinstance(tool_call, dict) and "function" in tool_call:
                        if not tool_call["function"].get("arguments"):
                            tool_call["function"]["arguments"] = "{}"
                            
        elif getattr(message, "type", "") == "tool" or msg_dict.get("role") == "tool":
            if not msg_dict.get("tool_call_id"):
                msg_dict["tool_call_id"] = "unknown"
                
        return msg_dict

    def _create_chat_result(self, response: Any, generation_info: Optional[Dict] = None, **kwargs: Any) -> Any:
        # Sometimes responses from Moonshot missing reasoning_content get cached and passed back
        result = super()._create_chat_result(response, generation_info, **kwargs)
        for gen in result.generations:
            if hasattr(gen.message, "additional_kwargs"):
                if not gen.message.additional_kwargs.get("reasoning_content"):
                    gen.message.additional_kwargs["reasoning_content"] = "思考中"
        return result

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        # Instead of just binding tools normally, we need to wrap the resulting runnable
        # to inject reasoning_content into the messages before they hit the API
        kwargs.pop("strict", None)
        bound = super().bind_tools(tools, **kwargs)
        return bound

class UnifiedChatOpenAI(ChatOpenAI):
    """ChatOpenAI subclass that strips temperature/top_p for GPT-5 family models and handles Poe compatibility.

    GPT-5 family models use reasoning natively. temperature/top_p are only
    accepted when reasoning.effort is 'none'; with any other effort level
    (or for older GPT-5/GPT-5-mini/GPT-5-nano which always reason) the API
    rejects these params. Langchain defaults temperature=0.7, so we must
    strip it to avoid errors.

    Poe API does not support structured outputs/json schema and strict function calling.
    """

    def __init__(self, **kwargs):
        is_poe = kwargs.get("base_url") == "https://api.poe.com/v1"
        is_moonshot = kwargs.get("base_url") == "https://api.moonshot.cn/v1"
        
        if "gpt-5" in kwargs.get("model", "").lower():
            kwargs.pop("temperature", None)
            kwargs.pop("top_p", None)
            
        # Moonshot API specific fixes
        if is_moonshot:
            # Moonshot's k2.5 model does not accept reasoning_effort parameter (which OpenAI client injects)
            # or temperature if it's considered a pure reasoning model. We strip them.
            kwargs.pop("reasoning_effort", None)
            
        # Poe API specific fixes
        if is_poe:
            # Poe doesn't support model_kwargs which langchain uses for some features
            # Let's remove them to be safe
            kwargs.pop("model_kwargs", None)
            # Poe does not support temperature and top_p for some models (or it is handled differently)
            kwargs.pop("temperature", None)
            kwargs.pop("top_p", None)
            # Poe does not support max_tokens parameter correctly with LangChain OpenAI client
            # in some combinations, we should also pop it to use the default
            kwargs.pop("max_tokens", None)
            
            # Additional cleanup for Poe: sometimes the API expects extra parameters but doesn't
            # know what to do with the default arguments that ChatOpenAI passes
            if "max_retries" in kwargs:
                kwargs.pop("max_retries")
                
            # Poe doesn't properly support presence_penalty or frequency_penalty 
            # via their OpenAI wrapper, so we remove those if they exist
            kwargs.pop("presence_penalty", None)
            kwargs.pop("frequency_penalty", None)
            
            # Remove reasoning_effort which OpenAI client defaults to
            kwargs.pop("reasoning_effort", None)
            
        super().__init__(**kwargs)

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        """Override bind_tools to handle Poe API limitations and Moonshot Kimi-k2.5 specific errors."""
        # Need to check self.base_url as well as kwargs
        base_url_str = str(getattr(self, "base_url", ""))
        is_poe = base_url_str.startswith("https://api.poe.com")
        is_moonshot = base_url_str.startswith("https://api.moonshot.cn")
        
        model_name = getattr(self, "model_name", "") or kwargs.get("model", "")
        model_to_check = model_name or getattr(self, "model", "") or getattr(self, "kwargs", {}).get("model", "")
        
        # If it's the main unified client being instantiated from Langchain kwargs, it might be deep in dict
        if not model_to_check and hasattr(self, "model_kwargs"):
            model_to_check = getattr(self, "model_kwargs", {}).get("model", "")
            
        # We also check if we are in the MoonshotWrapper
        if is_moonshot or "moonshot" in model_to_check.lower() or "kimi" in model_to_check.lower() or isinstance(self, MoonshotWrapper):
            # DO NOT bind tools for any moonshot models for now because the framework heavily relies on
            # multi-turn tool calling state injection, which Moonshot's current API schema parser rejects
            # due to missing reasoning_content in history.
            
            # Since Langchain uses a bind wrapper, we must return a dummy runnable or just self 
            # with tools removed from kwargs if it tries to pass them down.
            return self

        if is_poe:
            # DO NOT bind tools for Anthropic models on Poe (like Claude-3.5-Sonnet)
            # Poe's OpenAI-compatible endpoint frequently throws 500 Internal Server Errors
            # when translating OpenAI-style tools to Anthropic-style tools.
            if "Claude" in model_name:
                return self

            # Poe API ignores strict parameter, so we should ensure it's not set
            # or set to False to avoid validation errors on our end
            kwargs.pop("strict", None)
            
            # Important: Poe sometimes fails with 500 when tool choice is enforced or structured outputs are used
            # We remove tool_choice if it's set to "auto" to let the API handle it naturally
            if kwargs.get("tool_choice") in ("auto", "any"):
                kwargs.pop("tool_choice")
                
            # Remove parallel_tool_calls as well, just in case Poe struggles with it on complex schemas
            if "parallel_tool_calls" in kwargs:
                kwargs.pop("parallel_tool_calls")
            
        return super().bind_tools(tools, **kwargs)


class OpenAIClient(BaseLLMClient):
    """Client for OpenAI, Ollama, OpenRouter, and xAI providers."""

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
        llm_kwargs = {"model": self.model}

        if self.provider == "xai":
            llm_kwargs["base_url"] = "https://api.x.ai/v1"
            api_key = os.environ.get("XAI_API_KEY")
            if api_key:
                llm_kwargs["api_key"] = api_key
        elif self.provider == "openrouter":
            llm_kwargs["base_url"] = "https://openrouter.ai/api/v1"
            api_key = os.environ.get("OPENROUTER_API_KEY")
            if api_key:
                llm_kwargs["api_key"] = api_key
        elif self.provider == "poe":
            llm_kwargs["base_url"] = "https://api.poe.com/v1"
            api_key = os.environ.get("POE_API_KEY")
            if api_key:
                llm_kwargs["api_key"] = api_key
        elif self.provider == "moonshot (kimi)":
            llm_kwargs["base_url"] = "https://api.moonshot.cn/v1"
            api_key = os.environ.get("MOONSHOT_API_KEY")
            if api_key:
                llm_kwargs["api_key"] = api_key
        elif self.provider == "ollama":
            llm_kwargs["base_url"] = "http://localhost:11434/v1"
            llm_kwargs["api_key"] = "ollama"  # Ollama doesn't require auth
        elif self.base_url:
            llm_kwargs["base_url"] = self.base_url

        for key in ("timeout", "max_retries", "reasoning_effort", "api_key", "callbacks", "http_client", "http_async_client"):
            if key in self.kwargs:
                # Add default max_retries if missing to prevent connection drops on some endpoints
                llm_kwargs[key] = self.kwargs[key]
        
        # Explicitly set higher retries and timeout for Moonshot / Poe APIs to prevent Connection Errors
        if self.provider in ("moonshot (kimi)", "poe"):
            if "max_retries" not in llm_kwargs:
                llm_kwargs["max_retries"] = 10
            if "timeout" not in llm_kwargs:
                import httpx
                # We can't use httpx.Timeout in Langchain kwargs directly due to hashing issues,
                # but we can configure a custom httpx.Client instead
                client = httpx.Client(timeout=httpx.Timeout(timeout=300.0, connect=60.0))
                llm_kwargs["http_client"] = client
                
        if self.provider == "moonshot (kimi)":
            # For Moonshot we return the custom wrapper class that blocks tools
            self.model_instance = MoonshotWrapper(**llm_kwargs)
            return self.model_instance

        self.model_instance = UnifiedChatOpenAI(**llm_kwargs)
        return self.model_instance

    def validate_model(self) -> bool:
        """Validate model for the provider."""
        return validate_model(self.provider, self.model)
