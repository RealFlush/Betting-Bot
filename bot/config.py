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
    google_api_key: str
    google_cse_id: str


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("BOT_TOKEN не задан — укажите его в файле .env")
    return Config(
        bot_token=bot_token,
        ref_link=os.getenv("REF_LINK", "").strip() or "[РЕФЕРАЛЬНАЯ ССЫЛКА]",
        group_link=os.getenv("GROUP_LINK", "").strip() or "[ССЫЛКА НА ГРУППУ]",
        promo_code=os.getenv("PROMO_CODE", "").strip() or "[ПРОМОКОД]",
        google_api_key=os.getenv("GOOGLE_API_KEY", "").strip(),
        google_cse_id=os.getenv("GOOGLE_CSE_ID", "").strip(),
    )
