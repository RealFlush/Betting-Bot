import logging

from aiogram import Bot, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

from bot.services.predictor import PredictionError, Predictor
from bot.services.referral import ensure_referral_block

logger = logging.getLogger(__name__)

router = Router()

MAX_MESSAGE_LENGTH = 4000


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

        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        try:
            report = await predictor.predict(message.text)
        except PredictionError as exc:
            await message.answer(str(exc))
            return
        except Exception:
            logger.exception("Prediction failed for chat %s", message.chat.id)
            await message.answer("Произошла непредвиденная ошибка. Попробуйте позже.")
            return

        report = ensure_referral_block(report, predictor.config)
        for chunk in _split(report, MAX_MESSAGE_LENGTH):
            try:
                await message.answer(chunk, parse_mode=None)
            except TelegramBadRequest:
                await message.answer(chunk)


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
