import asyncio
import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass

from bot.config import Config

logger = logging.getLogger(__name__)

MAX_RESULTS = 5
REQUEST_TIMEOUT = 15

UA = "Mozilla/5.0 (compatible; BettingPredictorBot/1.0)"


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str


def search(query: str, config: Config, timelimit: str | None = None) -> list[SearchResult]:
    if config.google_api_key and config.google_cse_id:
        try:
            return _google_search(query, config, timelimit)
        except Exception as exc:
            logger.warning("Google CSE search failed: %s", exc)
    return _ddg_search(query, timelimit)


def _ddg_search(query: str, timelimit: str | None = None) -> list[SearchResult]:
    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS

    try:
        ddgs = DDGS()
        results = list(ddgs.text(query, max_results=MAX_RESULTS, timelimit=timelimit))
    except Exception as exc:
        logger.warning("DuckDuckGo search failed for %r: %s", query, exc)
        return []

    return [
        SearchResult(
            title=str(r.get("title", "")).strip(),
            url=str(r.get("href", "")).strip(),
            snippet=str(r.get("body", "")).strip(),
        )
        for r in results
        if r.get("href")
    ]


def _google_search(query: str, config: Config, timelimit: str | None = None) -> list[SearchResult]:
    params = urllib.parse.urlencode(
        {
            "key": config.google_api_key,
            "cx": config.google_cse_id,
            "q": query,
            "num": MAX_RESULTS,
            **({"dateRestrict": f"{timelimit}1"} if timelimit in ("d", "w", "m", "y") else {}),
        }
    )
    request = urllib.request.Request(
        f"https://www.googleapis.com/customsearch/v1?{params}",
        headers={"User-Agent": UA},
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        data = json.loads(response.read().decode("utf-8"))

    return [
        SearchResult(
            title=str(i.get("title", "")).strip(),
            url=str(i.get("link", "")).strip(),
            snippet=str(i.get("snippet", "")).strip(),
        )
        for i in data.get("items", [])
        if i.get("link")
    ]
