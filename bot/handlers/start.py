from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton

router = Router()

TEMPLATE_BUTTONS = [
    "Прогноз на матч Лиги чемпионов по форме и тактике команд",
    "Прогноз на матч АПЛ с учётом травм и усталости",
    "Тоталы и карточки на топ-матчи выходных",
]

WELCOME_TEXT = (
    "👋 Привет! Я <b>Betting Predictor AI</b> — ИИ-аналитик футбольных матчей.\n\n"
    "Что я умею:\n"
    "⚽️ Разбор формы команд: xG, xGA, PPDA, дома и на выезде\n"
    "🚑 Травмы, дисквалификации и ротация состава\n"
    "🎯 Тактика, усталость, судьи, погода и движение коэффициентов\n"
    "💡 Итоговая ставка с оценкой уверенности\n\n"
    "Просто напишите матч, например: <i>Реал — Барселона, прогноз и ставка</i>, "
    "или выберите готовый шаблон кнопкой ниже."
)


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=button)] for button in TEMPLATE_BUTTONS],
        resize_keyboard=True,
        input_field_placeholder="Напишите матч, например: Арсенал — Челси, прогноз",
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(WELCOME_TEXT, reply_markup=main_keyboard())


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Отправьте название матча и что хотите узнать — я соберу данные из сети и сделаю "
        "аналитический отчёт по шаблону: форма, травмы, тактика, очные встречи, "
        "внешние факторы и итоговая ставка.\n\n"
        "Пример: <i>Ливерпуль — Манчестер Сити, тотал голов и исход</i>"
    )
