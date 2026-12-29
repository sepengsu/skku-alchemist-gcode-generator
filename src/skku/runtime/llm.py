"""성균관대 Agent가 쓰는 LLM. OpenAI 형식의 chat/completions를 받는 곳이면 어디든 같은 코드로 부릅니다."""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from skku.runtime.config import LlmConfig


ADDRESSES = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai",
    "anthropic": "https://api.anthropic.com/v1",
}


class LlmError(Exception):
    """LLM이 답하지 못한 까닭"""


class Llm:
    def __init__(self, config: LlmConfig) -> None:
        provider, _, self.model = config.model.partition(":")
        self.address, self.key, self.options = config.url or ADDRESSES.get(provider, ""), config.key.get_secret_value(), config.options
        # 답의 최대 길이를 정하지 않으면 OpenRouter가 요청마다 큰 금액을 미리 잡아 두어, 잔액이 남아 있어도 거절(402)할 수 있습니다.
        self.limit = {"max_tokens": 4000} if provider == "openrouter" else {}
        self.client: httpx.AsyncClient | None = None  # Windows에서는 만드는 데 오래 걸려, 한 번 만들어 계속 씁니다.

    @property
    def ready(self) -> bool:
        return bool(self.address and self.key and self.model)

    async def ask(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        """LLM의 답 하나. tool_calls가 있으면 부를 도구, 없으면 content가 할 말입니다."""
        try:
            if self.client is None:
                self.client = await asyncio.to_thread(httpx.AsyncClient, timeout=60)
            response = await self.client.post(f"{self.address}/chat/completions", headers={"Authorization": f"Bearer {self.key}"},
                                              json={"model": self.model, "messages": messages, "tools": tools, **self.limit, **self.options})
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            for call in message.get("tool_calls") or []:
                if not isinstance(json.loads(call["function"]["arguments"] or "{}"), dict):
                    raise ValueError("도구 입력이 JSON 객체가 아닙니다.")
        except httpx.HTTPStatusError as exc:
            raise LlmError(f"모델 서버 응답 {exc.response.status_code}") from exc
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LlmError(type(exc).__name__) from exc
        return message

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()
