import json
from collections.abc import Mapping
from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI, AuthenticationError, RateLimitError

from app.core.config import settings
from app.services.ai.exceptions import AIAuthenticationError, AIConfigurationError, AIInvalidResponseError, AIRateLimitError, AITimeoutError, AIUnavailableError


class OpenAIProvider:
    def __init__(self, *, api_key: str | None = None, model: str | None = None, timeout: float | None = None) -> None:
        resolved_key = api_key if api_key is not None else settings.openai_api_key
        if not resolved_key:
            raise AIConfigurationError("OpenAI is not configured")
        self.model_name = model or settings.openai_model
        self._client = AsyncOpenAI(api_key=resolved_key, timeout=timeout or settings.openai_timeout_seconds, max_retries=0)

    async def generate_structured(self, *, system_prompt: str, user_prompt: str) -> Mapping[str, Any]:
        try:
            response = await self._client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                response_format={"type": "json_object"},
            )
        except AuthenticationError as exc:
            raise AIAuthenticationError from exc
        except RateLimitError as exc:
            raise AIRateLimitError from exc
        except (APITimeoutError, TimeoutError) as exc:
            raise AITimeoutError from exc
        except APIConnectionError as exc:
            raise AIUnavailableError from exc
        except APIStatusError as exc:
            raise AIUnavailableError from exc
        content = response.choices[0].message.content if response.choices else None
        if not content:
            raise AIInvalidResponseError("OpenAI returned an empty response")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise AIInvalidResponseError("OpenAI returned invalid JSON") from exc
        if not isinstance(parsed, dict):
            raise AIInvalidResponseError("OpenAI returned a non-object response")
        return parsed
