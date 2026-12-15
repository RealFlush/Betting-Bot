import asyncio
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse

from bot.config import Config
from bot.prompts.system_prompt import build_system_prompt
from bot.services.search import SearchResult, search

logger = logging.getLogger(__name__)

MAX_SNIPPETS_PER_SECTION = 3
SNIPPET_LIMIT = 200
SEARCH_DELAY_SECONDS = 1.0
SEARCH_TIMELIMIT = "m"
GEMINI_TIMEOUT_MS = 90_000

FALLBACK_NOTICE = "⚠️ ИИ-анализ недоступен: ниже сырые данные поиска без выводов.\n\n"
NO_VERDICT = (
    "💡 Итог и ставка\n"
    "Без анализа модели вывод не формируется: сниппеты поиска не дают основания для ставки. "
    "Сверьте составы, форму и линию букмекера перед ставкой."
)

TEAM_SEPARATORS = (" vs ", " - ", " – ", " — ", " против ", " vs. ")

NOISE_WORDS = {
    "прогноз", "прогнозы", "прогнозна", "ставка", "ставки", "ставку", "анализ",
    "матч", "матча", "матче", "тотал", "тотала", "исход", "коэффициент",
    "коэффициенты", "и", "с", "на", "по", "для", "сделай", "дай", "напиши",
    "please", "match", "game", "make", "give", "write",
}


class PredictionError(Exception):
    pass


@dataclass(frozen=True)
class Section:
    emoji: str
    title: str
    rows: list[SearchResult]


class Predictor:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._system_prompt = build_system_prompt(
            ref_link=config.ref_link,
            group_link=config.group_link,
            promo_code=config.promo_code,
        )
        self._genai_types = None
        self._gemini = None
        try:
            from google import genai
            from google.genai import types

            self._genai_types = types
            self._gemini = genai.Client(
                api_key=config.gemini_api_key,
                http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
            )
        except Exception:
            logger.exception("Failed to initialize Gemini client")

    def needs_clarification(self, request_text: str) -> bool:
        return not _split_teams(request_text)

    async def predict(self, request_text: str) -> str:
        # 1. Gemini с поиском Google (grounding) — основной путь.
        if self._gemini:
            try:
                return await asyncio.to_thread(self._gemini_predict, request_text)
            except PredictionError as exc:
                logger.warning("Gemini с поиском Google недоступен: %s", exc)

        # 2. Поиск DuckDuckGo выполняется один раз и используется и для Gemini, и для резерва.
        try:
            topic, sections = await asyncio.to_thread(self._collect, request_text)
        except ModuleNotFoundError as exc:
            logger.exception("Missing dependency for search")
            module = getattr(exc, "name", None) or str(exc).replace("No module named", "").strip("' ")
            raise PredictionError(
                f"Не установлена библиотека {module}. Активируйте окружение проекта и "
                "выполните: pip install -r requirements.txt"
            ) from exc
        except Exception:
            logger.exception("DuckDuckGo search failed")
            raise PredictionError(
                "Поиск не сработал (причина — в логе консоли). Попробуйте позже."
            ) from None
        if not any(section.rows for section in sections):
            raise PredictionError(
                "Свежих данных по этому матчу не найдено. Уточните команды или попробуйте позже."
            )

        # 3. Gemini по данным из DuckDuckGo (без grounding, отдельная квота не нужна).
        if self._gemini:
            try:
                return await asyncio.to_thread(self._gemini_with_context, request_text, sections)
            except PredictionError as exc:
                logger.warning("Gemini без поиска тоже недоступен: %s", exc)

        # 4. Чистый сборщик из сниппетов — без выводов и ставок.
        return FALLBACK_NOTICE + _render(topic, sections)

    def _today(self) -> str:
        return datetime.now().strftime("%d.%m.%Y")

    def _generate(self, contents: str, *, grounded: bool) -> str:
        types = self._genai_types
        kwargs: dict = {"system_instruction": self._system_prompt}
        if grounded:
            kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
        label = "с поиском Google" if grounded else "без поиска"
        try:
            response = self._gemini.models.generate_content(
                model=self.config.gemini_model,
                contents=contents,
                config=types.GenerateContentConfig(**kwargs),
            )
        except Exception as exc:
            logger.warning("Gemini request %s failed: %s", label, exc)
            raise PredictionError(f"Gemini {label}: {str(exc)[:300]}") from exc
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise PredictionError(f"Gemini {label} вернул пустой ответ.")
        return text

    def _gemini_predict(self, request_text: str) -> str:
        return self._generate(f"Сегодня {self._today()}. {request_text}", grounded=True)

    def _gemini_with_context(self, request_text: str, sections: list[Section]) -> str:
        context = _format_context(sections)
        if not context:
            raise PredictionError("Нет данных поиска для контекста.")
        contents = (
            f"Сегодня {self._today()}. {request_text}\n\n"
            "ВАЖНО: пользователь просит прогноз на ПРЕДСТОЯЩИЙ матч этих команд. "
            "В данных могут быть сведения о сыгранных встречах — используй их только как "
            "текущую форму и историю. Найди в данных дату ближайшей будущей встречи; "
            "если её нет — честно скажи, что дата следующего матча не определена, и сделай "
            "прогноз по форме на будущий матч, не разбирая сыгранный.\n\n"
            "Данные из поиска DuckDuckGo (сниппеты с источниками):\n\n"
            f"{context}\n\n"
            "На основе этих данных составь аналитический отчёт по шаблону из инструкции. "
            "Разделы, по которым данных не хватает, помечай как требующие уточнения, "
            "а не выдумывай факты."
        )
        return self._generate(contents, grounded=False)

    def _collect(self, request_text: str) -> tuple[str, list[Section]]:
        topic = _clean_topic(request_text)
        teams = _split_teams(request_text)

        if teams:
            form_queries = [f"{team} recent form last 5 matches results" for team in teams]
        else:
            form_queries = [f"{topic} recent form last 5 matches results"]
        month_year = datetime.now().strftime("%B %Y")

        plans: list[tuple[str, str, list[str]]] = [
            ("📊", "Форма команд", form_queries),
            (
                "📅",
                "Расписание и ближайший матч",
                [
                    f"{topic} next match fixture {month_year}",
                    f"{topic} fixtures upcoming matches schedule",
                ],
            ),
            ("🚑", "Травмы и дисквалификации", [f"{topic} team news injuries suspensions lineup"]),
            ("🎯", "Тактика и схемы", [f"{topic} predicted lineup formation tactics"]),
        ]
        if teams:
            plans.append(("⚔️", "История очных встреч", [f"{topic} head to head statistics"]))
        plans.append(("💰", "Коэффициенты букмекеров", [f"{topic} betting odds"]))
        plans.append(("📰", "Прогнозы аналитиков", [f"{topic} next match preview prediction"]))

        sections: list[Section] = []
        for emoji, title, queries in plans:
            rows: list[SearchResult] = []
            for query in queries:
                # Без повторного поиска без фильтра по дате: старые матчи в отчёт не попадают.
                found = search(query, self.config, timelimit=SEARCH_TIMELIMIT)
                rows.extend(_dedupe(found, existing=[r.url for r in rows]))
                if rows:
                    break
                time.sleep(SEARCH_DELAY_SECONDS)
            sections.append(Section(emoji, title, rows[:MAX_SNIPPETS_PER_SECTION]))
        return topic, sections


def _clean_topic(request_text: str) -> str:
    words = re.findall(r"[\w\-]+", request_text, re.UNICODE)
    kept = [
        w for w in words
        if w.strip("-") and w.lower() not in NOISE_WORDS and not w.isdigit()
    ]
    topic = " ".join(kept[:10])
    return topic or request_text.strip()[:80]


def _split_teams(request_text: str) -> list[str]:
    lowered = request_text.lower()
    for separator in TEAM_SEPARATORS:
        if separator in lowered:
            index = lowered.find(separator)
            first = _clean_topic(request_text[:index].strip(" .!,?"))
            second = _clean_topic(request_text[index + len(separator):].strip(" .!,?"))
            if first and second:
                return [first, second]
    return []


def _dedupe(rows: list[SearchResult], existing: list[str]) -> list[SearchResult]:
    seen = set(existing)
    unique: list[SearchResult] = []
    for row in rows:
        if row.url in seen:
            continue
        seen.add(row.url)
        unique.append(row)
    return unique


def _snippet_text(row: SearchResult) -> str:
    snippet = " ".join(row.snippet.split())
    if not snippet:
        snippet = " ".join(row.title.split())
    return snippet[:SNIPPET_LIMIT]


def _confidence(rows: list[SearchResult]) -> str:
    domains = {urlparse(row.url).netloc for row in rows}
    return "средняя" if len(domains) >= 3 else "низкая"


def _format_context(sections: list[Section]) -> str:
    blocks: list[str] = []
    for section in sections:
        if not section.rows:
            continue
        lines = [f"{section.title}:"]
        for row in section.rows:
            domain = urlparse(row.url).netloc.removeprefix("www.")
            lines.append(f"- {_snippet_text(row)} (источник: {domain}, {row.url})")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _render(topic: str, sections: list[Section]) -> str:
    lines = [f"⚽️ Сырые данные поиска: {topic}", ""]
    for section in sections:
        lines.append(f"{section.emoji} {section.title}")
        if not section.rows:
            lines.append("Актуальных данных не найдено — проверьте источники вручную.")
            lines.append("Уверенность: низкая")
        else:
            for row in section.rows:
                domain = urlparse(row.url).netloc.removeprefix("www.")
                lines.append(f"• {_snippet_text(row)} (источник: {domain})")
            lines.append(f"Подробнее: {section.rows[0].url}")
            lines.append(f"Уверенность: {_confidence(section.rows)}")
        lines.append("")
    lines.append(NO_VERDICT)
    return "\n".join(lines)
