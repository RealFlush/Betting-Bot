import json
import logging
import urllib.parse
import urllib.request

from bot.config import Config

logger = logging.getLogger(__name__)

MAX_RESULTS = 5
REQUEST_TIMEOUT = 15

UA = "Mozilla/5.0 (compatible; BettingPredictorBot/1.0)"


def web_search(query: str, config: Config) -> str:
    if config.google_api_key and config.google_cse_id:
        try:
            return _google_search(query, config)
        except Exception as exc:
            logger.warning("Google CSE search failed: %s", exc)
    return _ddg_search(query)


def _ddg_search(query: str) -> str:
    from duckduckgo_search import DDGS

    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=MAX_RESULTS))
    except Exception as exc:
        logger.warning("DuckDuckGo search failed for %r: %s", query, exc)
        return "Ошибка поиска: сервис DuckDuckGo недоступен. Опирайся на имеющиеся знания и пометь данные как требующие проверки."

    if not results:
        return "По запросу ничего не найдено."
    return _format_results(
        [(r.get("title", ""), r.get("href", ""), r.get("body", "")) for r in results]
    )


def _google_search(query: str, config: Config) -> str:
    params = urllib.parse.urlencode(
        {
            "key": config.google_api_key,
            "cx": config.google_cse_id,
            "q": query,
            "num": MAX_RESULTS,
        }
    )
    request = urllib.request.Request(
        f"https://www.googleapis.com/customsearch/v1?{params}",
        headers={"User-Agent": UA},
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        data = json.loads(response.read().decode("utf-8"))

    items = data.get("items", [])
    if not items:
        return "По запросу ничего не найдено."
    return _format_results(
        [(i.get("title", ""), i.get("link", ""), i.get("snippet", "")) for i in items]
    )


def _format_results(rows: list[tuple[str, str, str]]) -> str:
    lines = []
    for index, (title, url, snippet) in enumerate(rows, start=1):
        snippet = " ".join((snippet or "").split())
        lines.append(f"[{index}] {title}\nURL: {url}\n{snippet}")
    return "\n\n".join(lines)
