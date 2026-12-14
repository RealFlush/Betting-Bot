from bot.config import Config

REFERRAL_BLOCK_TEMPLATE = (
    "\n\n🔗 Получи расширенную аналитику и эксклюзивные ставки — переходи по ссылке "
    "{ref_link} и активируй промокод {promo_code} для бонуса!\n"
    "👥 Обсуждение прогнозов в нашей группе: {group_link}"
)


def build_referral_block(config: Config) -> str:
    return REFERRAL_BLOCK_TEMPLATE.format(
        ref_link=config.ref_link,
        promo_code=config.promo_code,
        group_link=config.group_link,
    )


def ensure_referral_block(text: str, config: Config) -> str:
    if config.ref_link in text and config.promo_code in text:
        return text
    return text.rstrip() + build_referral_block(config)
