import asyncio
import logging
from contextlib import suppress

from aiogram import Bot, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

from bot.services.formatting import markdown_to_telegram_html
from bot.services.predictor import PredictionError, Predictor
from bot.services.referral import ensure_referral_block

logger = logging.getLogger(__name__)

router = Router()

MAX_MESSAGE_LENGTH = 4000

STATUS_TEXT = (
    "🔍 Собираю актуальные данные: форма команд, травмы, коэффициенты...\n"
    "⏳ Аналитика займёт 1–2 минуты — прогноз придёт следующим сообщением."
)


def register(router: Router, predictor: Predictor) -> None:
    @router.message()
    async def handle_prediction_request(message: Message, bot: Bot) -> None:
        if not message.text:
            await message.answer("Пришлите запрос текстом, например: Реал — Барселона, прогноз")
            return

        if predictor.needs_clarification(message.text):
            await message.answer(
                "Укажите конкретный матч — напишите две команды через тире, например:\n\n"
                "⚽️ <i>Арсенал — Челси, прогноз и тотал</i>\n"
                "⚽️ <i>Реал vs Барселона, кто откроет счёт</i>\n\n"
                "Можно добавить, что интересует: исход, тотал голов, карточки, угловые. "
                "Без команд поиск соберёт данные по разным матчам и анализ будет неточным."
            )
            return

        status = await message.answer(STATUS_TEXT)

        async def keep_typing() -> None:
            while True:
                await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
                await asyncio.sleep(4)

        typing_task = asyncio.create_task(keep_typing())
        report: str | None = None
        error_text: str | None = None
        try:
            try:
                report = await predictor.predict(message.text)
            except PredictionError as exc:
                error_text = str(exc)
            except Exception:
                logger.exception("Prediction failed for chat %s", message.chat.id)
                error_text = "Произошла непредвиденная ошибка. Попробуйте позже."
        finally:
            typing_task.cancel()
            with suppress(asyncio.CancelledError):
                await typing_task

        if error_text is not None:
            with suppress(TelegramBadRequest):
                await status.delete()
            await message.answer(error_text)
            return

        report = ensure_referral_block(report, predictor.config)
        first_chunk = True
        for chunk in _split(report, MAX_MESSAGE_LENGTH):
            html = markdown_to_telegram_html(chunk)
            try:
                await message.answer(html)
            except TelegramBadRequest:
                await message.answer(chunk)
            if first_chunk:
                first_chunk = False
                with suppress(TelegramBadRequest):
                    await status.delete()


def _split(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = remaining.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    return chunks
