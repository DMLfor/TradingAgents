import threading
from typing import Any, Dict, List, Union

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_core.messages import AIMessage


class StatsCallbackHandler(BaseCallbackHandler):
    """Callback handler that tracks LLM calls, tool calls, and token usage."""

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self.llm_calls = 0
        self.tool_calls = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.llm_calls_by_model: Dict[str, int] = {}
        self.tokens_in_by_model: Dict[str, int] = {}
        self.tokens_out_by_model: Dict[str, int] = {}

    def _get_model_name_from_serialized(self, serialized: Dict[str, Any], kwargs: Dict[str, Any]) -> str:
        try:
            if isinstance(kwargs.get("invocation_params"), dict):
                m = kwargs["invocation_params"].get("model") or kwargs["invocation_params"].get("model_name")
                if isinstance(m, str) and m.strip():
                    return m.strip()
        except Exception:
            pass
        try:
            if isinstance(serialized, dict):
                kwargs2 = serialized.get("kwargs")
                if isinstance(kwargs2, dict):
                    m = kwargs2.get("model") or kwargs2.get("model_name")
                    if isinstance(m, str) and m.strip():
                        return m.strip()
        except Exception:
            pass
        return ""

    def _get_model_name_from_response(self, response: LLMResult) -> str:
        try:
            if isinstance(getattr(response, "llm_output", None), dict):
                llm_output = response.llm_output
                m = llm_output.get("model_name") or llm_output.get("model")
                if isinstance(m, str) and m.strip():
                    return m.strip()
        except Exception:
            pass
        try:
            for gen_list in response.generations:
                for gen in gen_list:
                    msg = getattr(gen, "message", None)
                    if isinstance(msg, AIMessage):
                        rm = getattr(msg, "response_metadata", None)
                        if isinstance(rm, dict):
                            m = rm.get("model_name") or rm.get("model")
                            if isinstance(m, str) and m.strip():
                                return m.strip()
        except Exception:
            pass
        return ""

    def on_llm_start(
        self,
        serialized: Dict[str, Any],
        prompts: List[str],
        **kwargs: Any,
    ) -> None:
        """Increment LLM call counter when an LLM starts."""
        with self._lock:
            self.llm_calls += 1
            model = self._get_model_name_from_serialized(serialized, kwargs)
            if model:
                self.llm_calls_by_model[model] = self.llm_calls_by_model.get(model, 0) + 1

    def on_chat_model_start(
        self,
        serialized: Dict[str, Any],
        messages: List[List[Any]],
        **kwargs: Any,
    ) -> None:
        """Increment LLM call counter when a chat model starts."""
        with self._lock:
            self.llm_calls += 1
            model = self._get_model_name_from_serialized(serialized, kwargs)
            if model:
                self.llm_calls_by_model[model] = self.llm_calls_by_model.get(model, 0) + 1

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Extract token usage from LLM response."""
        model = self._get_model_name_from_response(response)
        for gen_list in getattr(response, "generations", []) or []:
            for gen in gen_list or []:
                usage_metadata = None
                message = getattr(gen, "message", None)
                if isinstance(message, AIMessage) and hasattr(message, "usage_metadata"):
                    usage_metadata = message.usage_metadata
                if usage_metadata:
                    in_tok = int(usage_metadata.get("input_tokens", 0) or 0)
                    out_tok = int(usage_metadata.get("output_tokens", 0) or 0)
                    with self._lock:
                        self.tokens_in += in_tok
                        self.tokens_out += out_tok
                        if model:
                            self.tokens_in_by_model[model] = self.tokens_in_by_model.get(model, 0) + in_tok
                            self.tokens_out_by_model[model] = self.tokens_out_by_model.get(model, 0) + out_tok

    def on_tool_start(
        self,
        serialized: Dict[str, Any],
        input_str: str,
        **kwargs: Any,
    ) -> None:
        """Increment tool call counter when a tool starts."""
        with self._lock:
            self.tool_calls += 1

    def get_stats(self) -> Dict[str, Any]:
        """Return current statistics."""
        with self._lock:
            tokens_by_model: Dict[str, Dict[str, int]] = {}
            models = set(self.llm_calls_by_model.keys()) | set(self.tokens_in_by_model.keys()) | set(
                self.tokens_out_by_model.keys()
            )
            for m in sorted(models):
                tokens_by_model[m] = {
                    "llm_calls": int(self.llm_calls_by_model.get(m, 0)),
                    "tokens_in": int(self.tokens_in_by_model.get(m, 0)),
                    "tokens_out": int(self.tokens_out_by_model.get(m, 0)),
                }
            return {
                "llm_calls": self.llm_calls,
                "tool_calls": self.tool_calls,
                "tokens_in": self.tokens_in,
                "tokens_out": self.tokens_out,
                "tokens_by_model": tokens_by_model,
            }
