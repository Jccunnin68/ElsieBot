"""Live internet search for standard-mode Elsie (keyless, fast, with fallbacks)."""

from datetime import datetime
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

import requests

from handlers.thinking_monitor import thinking_monitor

MAX_WEB_RESULTS = 5
MAX_SNIPPET_CHARS = 350
REQUEST_TIMEOUT = 8
WIKI_USER_AGENT = "ElsieAssistant/1.0 (https://github.com/Jccunnin68/ElsieBot)"

EXPLICIT_WEB_PATTERNS = [
    r"\b(?:search|look\s+up|find|check)\s+(?:the\s+)?(?:web|internet|online|google|net)\b",
    r"\b(?:web|internet|online)\s+search\b",
    r"\bgoogle\s+(?:this|for|about|who|what|when|where|why|how)?\b",
    r"\bonline\s+(?:for|about)\b",
    r"\b(?:latest|current|recent|today'?s|breaking|live)\s+(?:news|updates?|info|information|weather|forecast|price|prices|score|scores|version|release|status|events?|developments?)\b",
    r"\b(?:what(?:'s| is)\s+the\s+(?:latest|current|weather|news|price|score))\b",
    r"\b(?:news\s+(?:about|on)|weather\s+in|forecast\s+for)\b",
    r"\b(?:202[4-9]|this\s+year|this\s+week|this\s+month|yesterday|right\s+now|currently)\b",
]

# Pure in-universe / fleet lore queries without local records should NOT hit the public web
LORE_ONLY_PATTERNS = [
    r"\b(?:uss\s+[a-z]+|stardancer|starfleet|stardate|romulan|klingon|vulcan|bajoran|cardassian|borg|ferengi|synthehol|dizzy\s+lizzy|ten\s+forward|mission\s+log)\b",
    r"\b(?:captain|commander|ensign|lieutenant|admiral|commodore|chief\s+engineer)\s+[A-Z][a-z]+",
]

# Tasks better served directly by Gemma's built-in reasoning/coding/writing abilities
DIRECT_LLM_PATTERNS = [
    r"^\s*(?:hi|hello|hey|greetings|good\s+(?:morning|afternoon|evening)|how\s+are\s+you|how'?s\s+it\s+going|what'?s\s+up|thanks|thank\s+you|bye|goodbye|see\s+you)\b",
    r"\b(?:write\s+(?:a|me|some)|code\s+(?:a|me)|implement|refactor|debug|fix\s+this\s+code|python\s+function|javascript\s+function|sql\s+query|regex\s+for)\b",
    r"\b(?:summarize\s+this|rewrite\s+this|translate|how\s+do\s+you\s+say\b|in\s+(?:german|spanish|french|italian|japanese|russian|latin|klingon)|brainstorm|give\s+me\s+ideas|poem|story|haiku|joke|riddle)\b",
    r"\b(?:calculate|solve\s+for|what\s+is\s+\d+\s*[\+\-\*\/\^])",
]

FACTUAL_QUESTION_STARTERS = (
    "who ", "what ", "when ", "where ", "which ", "how many ", "how much ",
    "how old ", "is ", "are ", "did ", "does ", "tell me about ", "lookup ", "look up ",
)

STRIP_QUERY_PREFIXES = [
    r"^\s*(?:hey\s+|hi\s+)?elsie[,:\s]+",
    r"^\s*(?:can\s+you\s+|could\s+you\s+|please\s+)?(?:search|look\s+up|find|check)\s+(?:the\s+)?(?:web|internet|online|google|net)\s+(?:for|about)?\s*",
    r"^\s*(?:can\s+you\s+|could\s+you\s+|please\s+)?(?:google|web\s+search|internet\s+search)\s+(?:for|about)?\s*",
    r"^\s*(?:can\s+you\s+|could\s+you\s+|please\s+)?(?:tell\s+me|find\s+out|let\s+me\s+know)\s+(?:about\s+)?",
]


def _clean_search_query(user_message: str) -> str:
    query = (user_message or "").strip()
    for pat in STRIP_QUERY_PREFIXES:
        query = re.sub(pat, "", query, flags=re.IGNORECASE).strip()
    query = query.strip(" ?!.,;:")
    return query[:200] if query else (user_message or "").strip()[:200]


def _is_explicit_web_request(text: str) -> bool:
    return any(re.search(pat, text, re.IGNORECASE) for pat in EXPLICIT_WEB_PATTERNS)


def _is_lore_only_query(text: str) -> bool:
    return any(re.search(pat, text, re.IGNORECASE) for pat in LORE_ONLY_PATTERNS)


def _is_direct_llm_task(text: str) -> bool:
    return any(re.search(pat, text, re.IGNORECASE) for pat in DIRECT_LLM_PATTERNS)


def should_search_web(
    user_message: str,
    has_db_matches: bool,
    query_type: str = "general",
) -> Tuple[bool, str]:
    """Decide whether to run a live internet search and return (should_search, cleaned_query)."""
    text = (user_message or "").strip()
    if not text or len(text.split()) < 2:
        return False, ""

    cleaned = _clean_search_query(text)
    if not cleaned:
        return False, ""

    # 1. Explicit web/current-events/live-info request always searches the web
    if _is_explicit_web_request(text):
        return True, cleaned

    # 2. If local archive already matched and user didn't ask for web search, use local archive
    if has_db_matches or query_type == "logs":
        return False, ""

    # 3. Don't pollute fictional Starfleet/Stardancer lore lookups with web noise
    if _is_lore_only_query(text):
        return False, ""

    # 4. Let Gemma's native reasoning/coding/writing handle direct tasks & greetings
    if _is_direct_llm_task(text):
        return False, ""

    # 5. For real-world factual questions with proper nouns or question starters, search web
    lower = text.lower()
    has_proper_noun = bool(re.search(r"(?<!^)\b[A-Z][a-z]{2,}\b", text))
    if any(lower.startswith(prefix) for prefix in FACTUAL_QUESTION_STARTERS) and (
        has_proper_noun or len(cleaned.split()) >= 3
    ):
        return True, cleaned

    return False, ""


def _clean_url(href: Optional[str]) -> str:
    url = (href or "").strip()
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return ""


def _search_ddgs(query: str, max_results: int) -> List[Dict[str, str]]:
    from ddgs import DDGS

    raw_results = DDGS(timeout=REQUEST_TIMEOUT).text(query, max_results=max_results) or []
    results: List[Dict[str, str]] = []
    for item in raw_results:
        title = (item.get("title") or "").strip()
        snippet = re.sub(r"\s+", " ", (item.get("body") or "")).strip()[:MAX_SNIPPET_CHARS]
        url = _clean_url(item.get("href"))
        if title or snippet:
            results.append({"title": title, "snippet": snippet, "url": url, "source": "web"})
    return results


def _search_google_news_rss(query: str, max_results: int) -> List[Dict[str, str]]:
    resp = requests.get(
        "https://news.google.com/rss/search",
        params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"},
        headers={"User-Agent": WIKI_USER_AGENT},
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    results: List[Dict[str, str]] = []
    for item in root.findall(".//item")[:max_results]:
        title = (item.findtext("title") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        link = _clean_url(item.findtext("link"))
        snippet = f"Published: {pub_date}" if pub_date else ""
        if title:
            results.append({"title": title, "snippet": snippet, "url": link, "source": "news"})
    return results


def _search_wikipedia(query: str, max_results: int) -> List[Dict[str, str]]:
    resp = requests.get(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "list": "search",
            "srsearch": query,
            "format": "json",
            "srlimit": min(max_results, 3),
        },
        headers={"User-Agent": WIKI_USER_AGENT},
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    hits = resp.json().get("query", {}).get("search", [])
    results: List[Dict[str, str]] = []
    for hit in hits:
        title = (hit.get("title") or "").strip()
        snippet = re.sub(r"<[^>]+>", "", hit.get("snippet") or "")
        snippet = re.sub(r"\s+", " ", snippet).strip()[:MAX_SNIPPET_CHARS]
        url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}" if title else ""
        if title:
            results.append({"title": title, "snippet": snippet, "url": url, "source": "wikipedia"})
    return results


def search_web(query: str, max_results: int = MAX_WEB_RESULTS) -> Tuple[List[Dict[str, str]], str]:
    """Run keyless web search using DDGS first, falling back to Google News RSS + Wikipedia."""
    try:
        results = _search_ddgs(query, max_results=max_results)
        if results:
            return results, "ddgs"
    except Exception as exc:
        print(f"   ⚠️ DDGS web search failed ({exc}); trying fallbacks")

    fallback_results: List[Dict[str, str]] = []
    sources: List[str] = []

    try:
        news_hits = _search_google_news_rss(query, max_results=3)
        if news_hits:
            fallback_results.extend(news_hits)
            sources.append("news")
    except Exception as exc:
        print(f"   ⚠️ Google News RSS fallback failed: {exc}")

    try:
        wiki_hits = _search_wikipedia(query, max_results=2)
        if wiki_hits:
            fallback_results.extend(wiki_hits)
            sources.append("wikipedia")
    except Exception as exc:
        print(f"   ⚠️ Wikipedia fallback failed: {exc}")

    return fallback_results[:max_results], "+".join(sources) if sources else "none"


def format_web_results_block(results: List[Dict[str, str]], query: str) -> str:
    if not results:
        return ""
    today = datetime.now().strftime("%B %d, %Y")
    lines = [f"## Live Web Search Results (searched {today} for '{query}')"]
    for idx, item in enumerate(results, 1):
        title = item.get("title") or "Untitled"
        snippet = item.get("snippet") or ""
        url = item.get("url") or ""
        url_part = f" — {url}" if url else ""
        lines.append(f"{idx}. {title}{url_part}\n   {snippet}")
    return "\n".join(lines)


def lookup_web_context(
    user_message: str,
    has_db_matches: bool = False,
    query_type: str = "general",
) -> Dict[str, Any]:
    """Conditionally search the internet for standard-mode Elsie and return formatted prompt context."""
    do_search, query = should_search_web(user_message, has_db_matches=has_db_matches, query_type=query_type)
    if not do_search:
        return {
            "searched": False,
            "query": "",
            "provider": "none",
            "results": [],
            "has_matches": False,
            "prompt_block": "",
        }

    with thinking_monitor.stage("web_search", query) as step:
        results, provider = search_web(query, max_results=MAX_WEB_RESULTS)
        if step is not None:
            top_titles = ", ".join(r["title"][:45] for r in results[:2] if r.get("title"))
            step["detail"] = (
                f"{len(results)} web result(s) via {provider}"
                + (f" · {top_titles}" if top_titles else f" · '{query}'")
            )

    prompt_block = format_web_results_block(results, query)
    print(f"   🌐 WEB SEARCH: provider={provider}, query='{query}', results={len(results)}")
    return {
        "searched": True,
        "query": query,
        "provider": provider,
        "results": results,
        "has_matches": len(results) > 0,
        "prompt_block": prompt_block,
    }
