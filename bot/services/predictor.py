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

TEAM_SEPARATORS = (" vs ", " - ", " – ", " — ", " против ", " vs. ")

NOISE_WORDS = {
    "прогноз", "прогнозы", "прогнозна", "ставка", "ставки", "ставку", "анализ",
    "матч", "матча", "матче", "тотал", "тотала", "исход", "коэффициент",
    "коэффициенты", "и", "с", "на", "по", "для", "сделай", "дай", "напиши",
    "please", "match", "game", "make", "give", "write",
}

OVER_WORDS = re.compile(r"\b(over|тб|больше|забьют|гол[оа]в?)\b", re.IGNORECASE)
UNDER_WORDS = re.compile(r"\b(under|тм|меньше|не забьют)\b", re.IGNORECASE)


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
        except ImportError:
            logger.error(
                "Библиотека google-genai не установлена или конфликтует с другим пакетом 'google'. "
                "Активируйте окружение проекта и выполните: pip install -r requirements.txt. "
                "Если не поможет: pip uninstall google google-genai -y && pip install google-genai. "
                "Пока бот работает в резервном режиме DuckDuckGo без ИИ."
            )
        else:
            try:
                self._genai_types = types
                self._gemini = genai.Client(api_key=config.gemini_api_key)
            except Exception:
                logger.exception("Failed to initialize Gemini client")

    def needs_clarification(self, request_text: str) -> bool:
        return not _split_teams(request_text)

    async def predict(self, request_text: str) -> str:
        if self._gemini:
            try:
                return await asyncio.to_thread(self._gemini_predict, request_text)
            except PredictionError as exc:
                logger.warning(
                    "Gemini с поиском Google недоступен (%s). Пробую Gemini с данными из DuckDuckGo.",
                    exc,
                )
                try:
                    return await asyncio.to_thread(self._gemini_with_context, request_text)
                except PredictionError as context_exc:
                    logger.warning(
                        "Gemini без grounding тоже недоступен (%s). "
                        "Переключаюсь на резервный отчёт из DuckDuckGo.",
                        context_exc,
                    )

        try:
            report = await asyncio.to_thread(self._build_report, request_text)
        except PredictionError:
            raise
        except ModuleNotFoundError as exc:
            logger.exception("Missing dependency for fallback search")
            module = getattr(exc, "name", None) or str(exc).replace("No module named", "").strip("' ")
            raise PredictionError(
                f"Не установлена библиотека {module}. Активируйте окружение проекта и "
                "выполните: pip install -r requirements.txt"
            ) from exc
        except Exception:
            logger.exception("Fallback DuckDuckGo report failed")
            raise PredictionError(
                "Резервный поиск DuckDuckGo не сработал (причина — в логе консоли). "
                "Попробуйте позже."
            ) from None
        if report is None:
            raise PredictionError(
                "Не удалось получить прогноз: Gemini недоступен (причина — в логе консоли), "
                "резервный поиск DuckDuckGo тоже не сработал. Попробуйте позже."
            )
        return report

    def _gemini_predict(self, request_text: str) -> str:
        types = self._genai_types
        try:
            response = self._gemini.models.generate_content(
                model=self.config.gemini_model,
                contents=request_text,
                config=types.GenerateContentConfig(
                    system_instruction=self._system_prompt,
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                ),
            )
        except Exception as exc:
            logger.warning("Gemini request failed: %s", exc)
            raise PredictionError(str(exc)[:300]) from exc
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise PredictionError("Gemini вернул пустой ответ. Попробуйте переформулировать запрос.")
        return text

    def _gemini_with_context(self, request_text: str) -> str:
        types = self._genai_types
        topic, sections, _ = self._collect(request_text)
        context = _format_context(sections)
        if not context:
            raise PredictionError("Поиск DuckDuckGo не дал данных для контекста.")
        contents = (
            f"{request_text}\n\n"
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
        try:
            response = self._gemini.models.generate_content(
                model=self.config.gemini_model,
                contents=contents,
                config=types.GenerateContentConfig(system_instruction=self._system_prompt),
            )
        except Exception as exc:
            logger.warning("Gemini request without grounding failed: %s", exc)
            raise PredictionError(str(exc)[:300]) from exc
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise PredictionError("Gemini вернул пустой ответ. Попробуйте переформулировать запрос.")
        return text

    def _collect(self, request_text: str) -> tuple[str, list[Section], list[SearchResult]]:
        topic = _clean_topic(request_text)
        teams = _split_teams(request_text)

        sections: list[Section] = []
        all_rows: list[SearchResult] = []

        plans: list[tuple[str, str, list[str]]] = []
        if teams:
            form_queries = [f"{team} recent form last 5 matches results" for team in teams]
        else:
            form_queries = [f"{topic} recent form last 5 matches results"]
        plans.append(("📊", "Форма команд", form_queries))
        month_year = datetime.now().strftime("%B %Y")
        plans.append(
            (
                "📅",
                "Расписание и ближайший матч",
                [
                    f"{topic} next match fixture {month_year}",
                    f"{topic} fixtures upcoming matches schedule",
                ],
            )
        )
        plans.append(
            ("🚑", "Травмы и дисквалификации", [f"{topic} team news injuries suspensions lineup"])
        )
        plans.append(("🎯", "Тактика и схемы", [f"{topic} predicted lineup formation tactics"]))
        if teams:
            plans.append(("⚔️", "История очных встреч", [f"{topic} head to head statistics"]))
        plans.append(("💰", "Коэффициенты букмекеров", [f"{topic} betting odds"]))
        plans.append(("📰", "Прогнозы аналитиков", [f"{topic} next match preview prediction"]))

        for emoji, title, queries in plans:
            rows: list[SearchResult] = []
            for query in queries:
                found = search(query, self.config, timelimit="m")
                rows.extend(_dedupe(found, existing=[r.url for r in rows]))
                if not found:
                    found = search(query, self.config)
                    rows.extend(_dedupe(found, existing=[r.url for r in rows]))
                if rows:
                    break
                time.sleep(SEARCH_DELAY_SECONDS)
            sections.append(Section(emoji, title, rows[:MAX_SNIPPETS_PER_SECTION]))
            all_rows.extend(rows)
        return topic, sections, all_rows

    def _build_report(self, request_text: str) -> str | None:
        topic, sections, all_rows = self._collect(request_text)
        if not any(section.rows for section in sections):
            return None
        return _render(topic, sections, all_rows)


def _clean_topic(request_text: str) -> str:
    words = re.findall(r"[\w\-]+", request_text, re.UNICODE)
    kept = [w for w in words if w.lower() not in NOISE_WORDS and not w.isdigit()]
    topic = " ".join(kept[:10])
    return topic or request_text.strip()[:80]


def _split_teams(request_text: str) -> list[str]:
    lowered = request_text.lower()
    for separator in TEAM_SEPARATORS:
        if separator in lowered:
            index = lowered.find(separator)
            first = request_text[:index].strip(" .!,?")
            second = request_text[index + len(separator):].strip(" .!,?")
            first = _clean_topic(first)
            second = _clean_topic(second)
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


def _totals_verdict(rows: list[SearchResult]) -> str:
    text = " ".join(f"{row.title} {row.snippet}" for row in rows).lower()
    over = len(OVER_WORDS.findall(text))
    under = len(UNDER_WORDS.findall(text))
    if over > under:
        pick = "ТБ 2.5 (тотал больше 2.5 гола)"
    elif under > over:
        pick = "ТМ 2.5 (тотал меньше 2.5 гола)"
    else:
        pick = "рынок голов без явного сигнала — лучше пропустить"
    return (
        f"💡 Итог и ставка\n"
        f"Предположение (не гарантия): по упоминаниям в открытых источниках "
        f"наиболее обсуждаемый рынок — {pick}.\n"
        f"Уверенность: низкая. Перед ставкой сверьте линию и составы за час до матча."
    )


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


def _render(topic: str, sections: list[Section], all_rows: list[SearchResult]) -> str:
    lines = [f"⚽️ Аналитический отчёт: {topic}", ""]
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
    lines.append(_totals_verdict(all_rows))
    return "\n".join(lines)
