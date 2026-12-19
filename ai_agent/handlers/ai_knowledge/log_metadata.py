"""Helpers for distinguishing wiki articles from session logs and extracting in-universe stardates."""

import re
from typing import Any, Dict, Optional

# PostgreSQL predicate matching session/mission logs without catching "Hologram" or "Technology"
SQL_IS_LOG_PREDICATE = (
    "(EXISTS (SELECT 1 FROM unnest(COALESCE(categories, ARRAY[]::text[])) AS _c WHERE _c ~* '\\mlogs?\\M') "
    "OR title ~* '\\mlog\\M' "
    "OR title ~ '\\d{4}/\\d{1,2}/\\d{1,2}' "
    "OR title ~ '\\d{1,2}/\\d{1,2}/\\d{4}')"
)

_LOG_CAT_RE = re.compile(r"\blogs?\b", re.IGNORECASE)
_LOG_TITLE_RE = re.compile(
    r"(?:\blog\b|\d{4}/\d{1,2}/\d{1,2}|\d{1,2}/\d{1,2}/\d{4})",
    re.IGNORECASE,
)
_OOC_DATE_IN_TITLE_RE = re.compile(
    r"\b(?:\d{4}[/\-]\d{1,2}[/\-]\d{1,2}/?|\d{1,2}[/\-]\d{1,2}[/\-]\d{4})\b"
)
_LEADING_BOLD_TITLE_RE = re.compile(r"^\s*\*\*[^*\n]{3,120}\*\*\s*")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_EXPLICIT_STARDATE_RE = re.compile(
    r"\bstardate\b[\s:,\-#]*([0-9]{4,7}(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_OPENING_NUMBER_STARDATE_RE = re.compile(
    r"(?:narrator|setting|captains?\s+log|ship'?s?\s+log|log)[^:\n]{0,30}:\s*[\*\s]*([0-9]{5,7}\.[0-9]{1,6})\b",
    re.IGNORECASE,
)
_STANDALONE_STARDATE_RE = re.compile(r"\b([0-9]{5,7}\.[0-9]{1,6})\b")


def is_log_record(record: Dict[str, Any]) -> bool:
    """Return True if a wiki_pages record is a mission/session log rather than a wiki article."""
    categories = record.get("categories") or []
    for cat in categories:
        if isinstance(cat, str) and _LOG_CAT_RE.search(cat):
            return True
    title = record.get("title") or ""
    return bool(_LOG_TITLE_RE.search(title))


def strip_ooc_date_from_title(title: str) -> str:
    """Remove real-world OOC filing dates from a log title so the LLM never mistakes them for in-universe dates."""
    cleaned = _OOC_DATE_IN_TITLE_RE.sub("", title or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|:/")
    return cleaned or (title or "Mission Log")


def strip_ooc_log_header(raw_content: str) -> str:
    """Strip the leading bold wiki title (which repeats the OOC date) from log body text."""
    text = (raw_content or "").replace("\\n", "\n")
    return _LEADING_BOLD_TITLE_RE.sub("", text, count=1).lstrip()


def extract_log_stardate(raw_content: str) -> Optional[str]:
    """
    Extract the in-universe stardate from the beginning of a log entry.
    Real-world calendar dates in log titles (e.g. 2025/06/27, 9/18/2022) are NOT stardates.
    """
    if not raw_content:
        return None

    head = raw_content[:2000].replace("\\n", "\n")
    head_no_urls = _URL_RE.sub("", head)

    m = _EXPLICIT_STARDATE_RE.search(head_no_urls)
    if m:
        return m.group(1)

    m = _OPENING_NUMBER_STARDATE_RE.search(head_no_urls)
    if m:
        return m.group(1)

    opening_lines = "\n".join(head_no_urls.splitlines()[:8])
    m = _STANDALONE_STARDATE_RE.search(opening_lines)
    if m:
        return m.group(1)

    return None


def format_record_header(record: Dict[str, Any]) -> str:
    """Format a clear header distinguishing wiki articles from logs and using stardates (not OOC title dates)."""
    title = record.get("title") or "Untitled"
    cats = record.get("categories") or []
    cat_str = f" ({', '.join(cats[:4])})" if cats else ""
    url = record.get("url") or ""
    url_str = f" [{url}]" if url else ""

    if is_log_record(record):
        stardate = extract_log_stardate(record.get("raw_content") or "")
        stardate_label = stardate if stardate else "Not recorded at start of log"
        clean_title = strip_ooc_date_from_title(title)
        return f"[LOG ENTRY | {clean_title}{cat_str} | In-Universe Stardate: {stardate_label}]"

    return f"[ARCHIVE ARTICLE] {title}{cat_str}{url_str}"
