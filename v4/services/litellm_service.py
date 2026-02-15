"""LiteLLM wrapper for text/vision completions with fallback support."""

from __future__ import annotations

from typing import Any, Optional
import json

import litellm

# Avoid LiteLLM printing "Provider List: https://docs.litellm.ai/docs/providers"
# when the model string is not recognized (e.g. from completion_cost using response.model).
litellm.suppress_debug_info = True


class LiteLLMService:
    """Thin wrapper around litellm to centralize error handling/config."""

    async def ajson_completion(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        fallback_model: Optional[str] = None,
    ) -> tuple[dict[str, Any], Any]:
        try:
            resp = await litellm.acompletion(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        except Exception:
            if not fallback_model:
                raise
            resp = await litellm.acompletion(
                model=fallback_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        content = resp.choices[0].message.content
        if isinstance(content, dict):
            return content, resp
        try:
            return json.loads(content), resp
        except Exception:
            return {"raw_text": str(content)}, resp


litellm_service = LiteLLMService()

