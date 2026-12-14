import asyncio
import logging

from mistralai import Mistral

from bot.config import Config
from bot.prompts.system_prompt import build_system_prompt

logger = logging.getLogger(__name__)

AGENT_NAME = "Betting Predictor AI"
AGENT_DESCRIPTION = "ИИ-аналитик футбольных матчей для прогнозов и ставок"


class PredictionError(Exception):
    pass


class Predictor:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._client = Mistral(api_key=config.mistral_api_key)
        self._model = config.model
        self._system_prompt = build_system_prompt(
            ref_link=config.ref_link,
            group_link=config.group_link,
            promo_code=config.promo_code,
        )
        self._agent_id: str | None = None
        self._lock = asyncio.Lock()

    async def predict(self, request_text: str) -> str:
        agent_id = await self._ensure_agent()
        try:
            conversation = await asyncio.to_thread(
                self._client.beta.conversations.start,
                agent_id=agent_id,
                inputs=request_text,
            )
        except Exception as exc:
            logger.warning("Conversations API failed: %s", exc)
            raise PredictionError(
                "Не удалось получить ответ от Mistral AI. "
                "Проверьте ключ MISTRAL_API_KEY и лимиты подписки."
            ) from exc
        text = _extract_text(conversation)
        if not text:
            raise PredictionError("Модель вернула пустой ответ. Попробуйте переформулировать запрос.")
        return text

    async def _ensure_agent(self) -> str:
        async with self._lock:
            if self._agent_id is None:
                try:
                    agent = await asyncio.to_thread(
                        self._client.beta.agents.create,
                        name=AGENT_NAME,
                        description=AGENT_DESCRIPTION,
                        model=self._model,
                        instructions=self._system_prompt,
                        tools=[{"type": "web_search"}],
                    )
                except Exception as exc:
                    logger.error("Failed to create Mistral agent: %s", exc)
                    raise PredictionError(
                        "Не удалось создать агента Mistral AI. "
                        "Проверьте MISTRAL_API_KEY и доступность Agents API."
                    ) from exc
                self._agent_id = agent.id
            return self._agent_id


def _extract_text(conversation) -> str:
    parts: list[str] = []
    for output in getattr(conversation, "outputs", None) or []:
        content = getattr(output, "content", None) or []
        for chunk in content:
            if isinstance(chunk, str):
                parts.append(chunk)
                continue
            text = getattr(chunk, "text", None)
            if text:
                parts.append(text)
    return "\n".join(parts).strip()
