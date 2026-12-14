import asyncio
import json
import logging

from mistralai import Mistral

from bot.config import Config
from bot.prompts.system_prompt import build_system_prompt
from bot.services.search import web_search

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 6

SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Поиск актуальной информации в интернете: статистика матчей, "
            "травмы, составы, коэффициенты, погода, новости команд."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Поисковый запрос (можно на любом языке)",
                },
            },
            "required": ["query"],
        },
    },
}


class PredictionError(Exception):
    pass


class Predictor:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._client = Mistral(api_key=config.mistral_api_key)
        self._system_prompt = build_system_prompt(
            ref_link=config.ref_link,
            group_link=config.group_link,
            promo_code=config.promo_code,
        )

    async def predict(self, request_text: str) -> str:
        try:
            return await asyncio.to_thread(self._predict_sync, request_text)
        except PredictionError:
            raise
        except Exception:
            logger.exception("Prediction failed")
            raise PredictionError(
                "Не удалось получить ответ от Mistral AI. "
                "Проверьте MISTRAL_API_KEY и лимиты подписки."
            ) from None

    def _predict_sync(self, request_text: str) -> str:
        messages: list = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": request_text},
        ]

        for _ in range(MAX_TOOL_ROUNDS):
            response = self._client.chat.complete(
                model=self.config.model,
                messages=messages,
                tools=[SEARCH_TOOL],
            )
            message = response.choices[0].message
            tool_calls = getattr(message, "tool_calls", None)
            if not tool_calls:
                text = (message.content or "").strip()
                if not text:
                    raise PredictionError(
                        "Модель вернула пустой ответ. Попробуйте переформулировать запрос."
                    )
                return text

            messages.append(message)
            for tool_call in tool_calls:
                result = self._run_tool(tool_call)
                messages.append(
                    {
                        "role": "tool",
                        "name": "web_search",
                        "content": result,
                        "tool_call_id": tool_call.id,
                    }
                )

        return self._final_answer(messages)

    def _final_answer(self, messages: list) -> str:
        response = self._client.chat.complete(
            model=self.config.model,
            messages=messages
            + [{"role": "user", "content": "Данных достаточно. Сформируй финальный отчёт."}],
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            raise PredictionError(
                "Модель вернула пустой ответ. Попробуйте переформулировать запрос."
            )
        return text

    def _run_tool(self, tool_call) -> str:
        function = tool_call.function
        if function.name != "web_search":
            return f"Ошибка: неизвестный инструмент {function.name}."
        try:
            arguments = json.loads(function.arguments or "{}")
        except json.JSONDecodeError:
            return "Ошибка: некорректные аргументы поиска."
        query = str(arguments.get("query", "")).strip()
        if not query:
            return "Ошибка: пустой поисковый запрос."
        logger.info("web_search: %s", query)
        return web_search(query, self.config)
