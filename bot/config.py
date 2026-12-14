import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    mistral_api_key: str
    model: str
    ref_link: str
    group_link: str
    promo_code: str
    google_api_key: str
    google_cse_id: str


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    mistral_api_key = os.getenv("MISTRAL_API_KEY", "").strip()
    if not bot_token:
        raise RuntimeError("BOT_TOKEN не задан — укажите его в файле .env")
    if not mistral_api_key:
        raise RuntimeError("MISTRAL_API_KEY не задан — укажите его в файле .env")
    return Config(
        bot_token=bot_token,
        mistral_api_key=mistral_api_key,
        model=os.getenv("MISTRAL_MODEL", "mistral-medium-latest").strip(),
        ref_link=os.getenv("REF_LINK", "").strip() or "[РЕФЕРАЛЬНАЯ ССЫЛКА]",
        group_link=os.getenv("GROUP_LINK", "").strip() or "[ССЫЛКА НА ГРУППУ]",
        promo_code=os.getenv("PROMO_CODE", "").strip() or "[ПРОМОКОД]",
        google_api_key=os.getenv("GOOGLE_API_KEY", "").strip(),
        google_cse_id=os.getenv("GOOGLE_CSE_ID", "").strip(),
    )
