# Betting Predictor AI — Telegram-бот для прогнозов на футбол

Бот для Telegram-канала: ИИ-аналитик футбольных матчей на Mistral AI с веб-поиском.
Работает локально на вашем компьютере, полностью бесплатен (платной остаётся только подписка Mistral API).

## Возможности

- Прогнозы на футбольные матчи по аналитическому шаблону: форма команд (xG, xGA, PPDA), травмы,
  усталость, тактика, очные встречи, моральный фон, внешние факторы, судьи, коэффициенты.
- Актуальные данные из интернета: поиск через DuckDuckGo (бесплатно, без API-ключа) или
  опционально Google CSE; данные берутся с WhoScored, Understat, Sofascore, Transfermarkt и др.
- Собственный цикл агента: Chat Completions Mistral с function calling — модель сама решает,
  что искать, получает результаты поиска и формирует отчёт.
- Самопроверка: оценка уверенности по каждому разделу, отмечаются противоречия и предположения.
- Стартовые шаблоны-кнопки для быстрых запросов.
- Реферальный блок со ссылкой и промокодом автоматически добавляется в конец каждого прогноза.

## Быстрый старт

1. Создайте бота у [@BotFather](https://t.me/BotFather) в Telegram и скопируйте токен.
2. Получите API-ключ Mistral: https://console.mistral.ai/api-keys
3. Установите Python 3.10+ и выполните:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```

4. Заполните `.env` (BOT_TOKEN, MISTRAL_API_KEY, REF_LINK, PROMO_CODE).
5. Запустите бота:

```bash
python -m bot.main
```

## Настройка

Все параметры — в файле `.env` (скопируйте его из `.env.example`):

| Переменная | Описание |
|---|---|
| `BOT_TOKEN` | Токен бота из @BotFather |
| `MISTRAL_API_KEY` | Ключ Mistral API |
| `MISTRAL_MODEL` | Модель Mistral, по умолчанию `mistral-medium-latest` |
| `REF_LINK` | Реферальная ссылка букмекера |
| `GROUP_LINK` | Ссылка на вашу группу/канал |
| `PROMO_CODE` | Промокод для бонуса |
| `GOOGLE_API_KEY`, `GOOGLE_CSE_ID` | Опционально: Google Custom Search вместо DuckDuckGo |

Кастомизация:

- **Инструкция ИИ** — файл `bot/prompts/system_prompt.py`: роль, тон, источники данных,
  аналитический шаблон, правила самопроверки.
- **Стартовые шаблоны-кнопки** — список `TEMPLATE_BUTTONS` в `bot/handlers/start.py`.
- **Реферальный блок** — формируется из `REF_LINK`/`GROUP_LINK`/`PROMO_CODE` в `bot/services/referral.py`.

## Структура проекта

```
bot/
├── main.py                  # точка входа, запуск polling
├── config.py                # загрузка .env и проверка обязательных переменных
├── handlers/
│   ├── start.py             # /start, приветствие и кнопки-шаблоны
│   └── predict.py           # приём запроса, вызов ИИ, отправка прогноза
├── services/
│   ├── predictor.py         # цикл агента: Chat Completions + function calling
│   ├── search.py            # поиск: DuckDuckGo (по умолчанию) или Google CSE
│   └── referral.py          # реферальный блок в конце прогноза
└── prompts/
    └── system_prompt.py     # системный промпт аналитика
```

## Важно

Прогнозы носят информационно-аналитический характер и не гарантируют результат.
Ставки — для лиц 18+. Играйте ответственно.
