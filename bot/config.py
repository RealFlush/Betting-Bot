import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    ref_link: str
    group_link: str
    promo_code: str
    gemini_api_key: str
    gemini_model: str
    google_api_key: str
    google_cse_id: str


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("BOT_TOKEN не задан — укажите его в файле .env")
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_api_key:
        raise RuntimeError(
            "GEMINI_API_KEY не задан — получите бесплатный ключ на https://aistudio.google.com/apikey"
        )
    return Config(
        bot_token=bot_token,
        ref_link=os.getenv("REF_LINK", "").strip() or "[РЕФЕРАЛЬНАЯ ССЫЛКА]",
        group_link=os.getenv("GROUP_LINK", "").strip() or "[ССЫЛКА НА ГРУППУ]",
        promo_code=os.getenv("PROMO_CODE", "").strip() or "[ПРОМОКОД]",
        gemini_api_key=gemini_api_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        google_api_key=os.getenv("GOOGLE_API_KEY", "").strip(),
        google_cse_id=os.getenv("GOOGLE_CSE_ID", "").strip(),
    )
