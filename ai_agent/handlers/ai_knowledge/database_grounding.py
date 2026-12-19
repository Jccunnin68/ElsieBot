"""Always-on database grounding so Elsie checks elsiebrain_db before answering."""

import re
from typing import Any, Dict, List, Optional

from psycopg2.extras import RealDictCursor

from handlers.ai_knowledge.log_metadata import (
    SQL_IS_LOG_PREDICATE,
    extract_log_stardate,
    format_record_header,
    is_log_record,
    strip_ooc_log_header,
)
from handlers.ai_logic.structured_query_detector import StructuredQueryDetector
from handlers.thinking_monitor import thinking_monitor

MAX_RECORDS = 4
MAX_SNIPPET_CHARS = 1000
MAX_TOTAL_CONTEXT_CHARS = 4200

STOP_WORDS = {
    "a", "about", "abou", "after", "all", "am", "an", "and", "any", "are", "as", "at",
    "be", "been", "being", "best", "between", "build", "but", "by", "can", "check",
    "code", "compare", "could", "create", "current", "currently", "did", "difference",
    "do", "does", "doing", "done", "elsie", "evening", "example", "explain", "find",
    "for", "from", "function", "get", "give", "good", "google", "got", "had", "has",
    "have", "hello", "help", "her", "here", "hey", "hi", "him", "his", "how", "i",
    "if", "in", "info", "information", "internet", "into", "is", "it", "its", "just",
    "know", "latest", "like", "list", "look", "lookup", "make", "me", "more",
    "morning", "my", "need", "news", "no", "not", "now", "of", "ok", "okay", "on",
    "one", "online", "or", "our", "out", "please", "pour", "really", "recent",
    "recommend", "say", "search", "see", "she", "should", "so", "some", "something",
    "tell", "than", "thanks", "thank", "that", "the", "their", "them", "then",
    "there", "these", "they", "thing", "things", "think", "this", "those", "to",
    "today", "tonight", "too", "try", "up", "us", "very", "want", "was", "we", "web",
    "well", "were", "what", "whats", "when", "where", "which", "who", "why", "will",
    "with", "work", "works", "would", "write", "yeah", "yes", "you", "your",
}

GENERIC_ENTITY_PREFIXES = {
    "admiral", "cadet", "captain", "chief", "commander", "commodore", "crew",
    "doctor", "dr", "ensign", "fleet", "lieutenant", "lt", "ltcmdr", "mission",
    "missions", "officer", "planet", "ship", "species", "starship", "station",
    "uss", "vessel",
}

DRINK_KEYWORDS = {
    "ale", "alcohol", "bar", "beer", "beverage", "beverages", "blood", "booze",
    "bourbon", "brandy", "brew", "cocktail", "cocktails", "coffee", "dizzy",
    "drink", "drinks", "earl", "gin", "glass", "grey", "kanar", "lager",
    "liquor", "lizzy", "menu", "mug", "order", "pint", "pour", "raktajino",
    "refill", "romulan", "rum", "scotch", "shot", "slug", "stout", "synthehol",
    "tap", "tea", "thirsty", "tranya", "vodka", "whiskey", "whisky", "wine",
}


def _extract_keywords(text: str) -> List[str]:
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", text or "")
    seen = set()
    keywords: List[str] = []
    for tok in tokens:
        low = tok.lower().strip("'-")
        if len(low) < 2 or low in STOP_WORDS or low in seen:
            continue
        seen.add(low)
        keywords.append(tok.strip("'-"))
    return keywords


def _distinctive_keywords(keywords: List[str]) -> List[str]:
    specific = [k for k in keywords if k.lower() not in GENERIC_ENTITY_PREFIXES]
    return specific if specific else keywords


def _is_drink_related(text: str) -> bool:
    tokens = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
    return bool(tokens & DRINK_KEYWORDS)


def _clean_snippet(raw_content: str, is_log: bool = False, limit: int = MAX_SNIPPET_CHARS) -> str:
    content = strip_ooc_log_header(raw_content) if is_log else (raw_content or "").replace("\\n", "\n")
    text = re.sub(r"\s+", " ", content).strip()
    if len(text) <= limit:
        return text
    cutoff = text.rfind(" ", 0, limit)
    return text[: cutoff if cutoff > limit // 2 else limit].rstrip() + "…"


def _dedupe_records(records: List[Dict[str, Any]], max_count: int = MAX_RECORDS) -> List[Dict[str, Any]]:
    seen = set()
    unique: List[Dict[str, Any]] = []
    for rec in records:
        key = rec.get("id") or rec.get("title")
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(rec)
        if len(unique) >= max_count:
            break
    return unique


def _title_only_search(
    db,
    phrase: str,
    categories: Optional[List[str]] = None,
    limit: int = MAX_RECORDS,
    log_filter: str = "wiki_only",
) -> List[Dict[str, Any]]:
    """Fast exact/substring title lookup on wiki_pages."""
    cleaned = (phrase or "").strip()
    if not cleaned:
        return []

    log_clause = ""
    if log_filter == "wiki_only":
        log_clause = f" AND NOT {SQL_IS_LOG_PREDICATE}"
    elif log_filter == "logs_only":
        log_clause = f" AND {SQL_IS_LOG_PREDICATE}"

    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            sql = f"""
                SELECT id, title, raw_content, url, categories
                FROM wiki_pages
                WHERE title ILIKE %s
                {log_clause}
            """
            params: List[Any] = [f"%{cleaned}%"]
            if categories:
                sql += " AND categories IS NOT NULL AND categories && %s"
                params.append(categories)
            sql += " ORDER BY CASE WHEN LOWER(title) = LOWER(%s) THEN 0 ELSE 1 END, length(title) ASC LIMIT %s"
            params.extend([cleaned, limit])
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]


def _indexed_search(
    db,
    phrase: str,
    categories: Optional[List[str]] = None,
    limit: int = MAX_RECORDS,
    log_filter: str = "wiki_only",
) -> List[Dict[str, Any]]:
    """
    Fast indexed search using wiki_pages title ILIKE + the GIN index expression
    `to_tsvector('english', title || ' ' || raw_content)` with strict AND matching.
    """
    cleaned = (phrase or "").strip()
    if not cleaned:
        return []

    log_clause = ""
    if log_filter == "wiki_only":
        log_clause = f" AND NOT {SQL_IS_LOG_PREDICATE}"
    elif log_filter == "logs_only":
        log_clause = f" AND {SQL_IS_LOG_PREDICATE}"

    results = _title_only_search(db, cleaned, categories=categories, limit=limit, log_filter=log_filter)

    if len(results) < limit:
        with db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                fts_sql = f"""
                    SELECT id, title, raw_content, url, categories,
                           ts_rank(
                               to_tsvector('english', title || ' ' || raw_content),
                               plainto_tsquery('english', %s)
                           ) AS rank
                    FROM wiki_pages
                    WHERE to_tsvector('english', title || ' ' || raw_content)
                          @@ plainto_tsquery('english', %s)
                    {log_clause}
                """
                fts_params: List[Any] = [cleaned, cleaned]
                if categories:
                    fts_sql += " AND categories IS NOT NULL AND categories && %s"
                    fts_params.append(categories)
                fts_sql += " ORDER BY rank DESC, id DESC LIMIT %s"
                fts_params.append(limit)
                cur.execute(fts_sql, fts_params)
                results.extend(dict(row) for row in cur.fetchall())

    return _dedupe_records(results, limit)


def _wiki_first_search(
    db,
    phrase: str,
    fallback_phrase: Optional[str] = None,
    categories: Optional[List[str]] = None,
    limit: int = MAX_RECORDS,
    allow_token_title_fallback: bool = True,
) -> tuple[List[Dict[str, Any]], str]:
    """
    Always check non-log wiki pages first (including individual distinctive keywords
    against wiki page titles for entity lookups so a typo in a filler word never skips
    a real wiki page); only search session/mission logs if no matching wiki page exists.
    """
    # Step 1a: Exact phrase & full-text AND against non-log wiki pages
    wiki_hits = _indexed_search(db, phrase, categories=categories, limit=limit, log_filter="wiki_only")
    if not wiki_hits and fallback_phrase and fallback_phrase.lower() != phrase.strip().lower():
        wiki_hits = _indexed_search(db, fallback_phrase, categories=categories, limit=limit, log_filter="wiki_only")
    if not wiki_hits and categories:
        wiki_hits = _indexed_search(db, fallback_phrase or phrase, categories=None, limit=limit, log_filter="wiki_only")
    if wiki_hits:
        return wiki_hits, "wiki"

    # Step 1b: Typo-resilient wiki-title lookup on distinctive tokens (length >= 4, longest first)
    tokens = _distinctive_keywords(_extract_keywords(fallback_phrase or phrase))
    if allow_token_title_fallback and len(tokens) > 1:
        title_candidates: List[Dict[str, Any]] = []
        for token in sorted((t for t in tokens if len(t) >= 4), key=len, reverse=True):
            hits = _title_only_search(db, token, categories=categories, limit=limit, log_filter="wiki_only")
            if not hits and categories:
                hits = _title_only_search(db, token, categories=None, limit=limit, log_filter="wiki_only")
            title_candidates.extend(hits)
            if len(title_candidates) >= limit:
                break
        if title_candidates:
            return _dedupe_records(title_candidates, limit), "wiki"

    # Step 2: Only if no wiki page exists, fall back into the logs
    log_hits = _indexed_search(db, fallback_phrase or phrase, categories=None, limit=limit, log_filter="logs_only")
    if log_hits:
        return log_hits, "logs"

    return [], "none"


def _format_drink_menu_block() -> str:
    from handlers.service_container import get_drink_service

    drink_service = get_drink_service()
    lines = ["[HOUSE DRINK MENU (Dizzy Lizzy's Bar — authoritative list)]"]
    for name, desc in drink_service.DRINK_INFO.items():
        lines.append(f"- {name.title()}: {desc}")
    return "\n".join(lines)


def _format_records_block(
    records: List[Dict[str, Any]],
    query_used: str,
    include_drink_menu: bool,
    source_kind: str,
) -> str:
    sections: List[str] = []

    if records:
        lines = [f"## Reference Notes (internal — share facts naturally without mentioning 'database' or 'wiki')"]
        total_chars = 0
        for idx, rec in enumerate(records, 1):
            header = format_record_header(rec)
            remaining = MAX_TOTAL_CONTEXT_CHARS - total_chars
            if remaining < 200:
                break
            snippet = _clean_snippet(
                rec.get("raw_content") or "",
                is_log=is_log_record(rec),
                limit=min(MAX_SNIPPET_CHARS, remaining),
            )
            entry = f"{idx}. {header}\n   {snippet}"
            lines.append(entry)
            total_chars += len(entry)
        sections.append("\n".join(lines))
    else:
        sections.append(
            f"## Reference Notes (query: '{query_used}')\n"
            "No matching archive records found."
        )

    if include_drink_menu:
        sections.append(_format_drink_menu_block())

    return "\n\n".join(sections)


def lookup_database_context(
    user_message: str,
    conversation_history: Optional[list] = None,
) -> Dict[str, Any]:
    """
    Query elsiebrain_db before Elsie answers so responses are grounded in real records.

    Always checks non-log wiki pages before searching logs (unless the user explicitly
    asks for logs), and extracts the in-universe stardate from the beginning of any log.
    """
    from handlers.service_container import get_content_retriever, get_db_controller

    detector = StructuredQueryDetector()
    structured = detector.detect_query(user_message)
    query_type = structured.get("type", "general")
    include_drink_menu = _is_drink_related(user_message)

    with thinking_monitor.stage("db_lookup", f"{query_type}") as step:
        db = get_db_controller()
        records: List[Dict[str, Any]] = []
        query_used = ""
        source_kind = "none"

        try:
            if query_type == "logs":
                query_used = structured.get("subject") or user_message
                retriever = get_content_retriever()
                records = retriever.get_content(structured) or []
                source_kind = "logs_explicit" if records else "none"
            elif query_type in ("ship", "character", "species", "planet", "tell_me_about", "explicit"):
                raw_term = (
                    structured.get("subject")
                    or structured.get("term")
                    or structured.get("query")
                    or user_message
                )
                kw = _distinctive_keywords(_extract_keywords(raw_term))
                query_used = " ".join(kw[:6]) if kw else raw_term.strip()

                categories = None
                if query_type == "ship":
                    categories = db.get_ship_categories()
                elif query_type == "character":
                    categories = db.get_character_categories()
                elif query_type == "explicit" and structured.get("category"):
                    categories = [structured["category"]]

                records, source_kind = _wiki_first_search(
                    db,
                    phrase=raw_term,
                    fallback_phrase=query_used,
                    categories=categories,
                    limit=MAX_RECORDS,
                )
            else:
                keywords = _extract_keywords(user_message)
                non_drink_keywords = [k for k in keywords if k.lower() not in DRINK_KEYWORDS]

                if include_drink_menu and not non_drink_keywords:
                    query_used = "Elsie Dizzy Lizzy's"
                    records = _indexed_search(db, "Elsie", limit=1, log_filter="wiki_only")
                    source_kind = "wiki" if records else "none"
                else:
                    if not keywords and conversation_history:
                        recent_text = " ".join(
                            (m.get("content", "") if isinstance(m, dict) else str(m))
                            for m in conversation_history[-2:]
                        )
                        keywords = _extract_keywords(recent_text)[:5]

                    specific = _distinctive_keywords(non_drink_keywords or keywords)
                    if specific:
                        query_used = " ".join(specific[:6])
                        records, source_kind = _wiki_first_search(
                            db,
                            phrase=query_used,
                            limit=MAX_RECORDS,
                            allow_token_title_fallback=False,
                        )
                    elif re.search(
                        r"\b(?:who\s+are\s+you|what\s+are\s+you|about\s+yourself|who\s+is\s+elsie|about\s+elsie)\b",
                        user_message or "",
                        re.IGNORECASE,
                    ):
                        query_used = "Elsie"
                        records = _indexed_search(db, "Elsie", limit=1, log_filter="wiki_only")
                        source_kind = "wiki" if records else "none"
                    else:
                        query_used = ""
                        records = []
                        source_kind = "none"

            records = _dedupe_records(records, MAX_RECORDS)
            summary_items = []
            for rec in records[:2]:
                title = rec.get("title", "")
                if is_log_record(rec):
                    sd = extract_log_stardate(rec.get("raw_content") or "")
                    summary_items.append(f"{title} (SD {sd})" if sd else title)
                else:
                    summary_items.append(title)
            titles = ", ".join(t for t in summary_items if t)

            if step is not None:
                kind_label = "wiki" if source_kind == "wiki" else "log" if "log" in source_kind else "db"
                step["detail"] = (
                    f"{len(records)} {kind_label} match(es)"
                    + (f" · {titles}" if titles else f" · '{query_used}'")
                    + (" + bar menu" if include_drink_menu else "")
                )
        except Exception as exc:
            print(f"   ⚠️ Database grounding lookup error: {exc}")
            if step is not None:
                step["detail"] = f"db error: {exc}"

    prompt_block = _format_records_block(
        records,
        query_used or user_message,
        include_drink_menu,
        source_kind,
    )
    print(
        f"   🗄️ DB GROUNDING: type={query_type}, source={source_kind}, query='{query_used}', "
        f"matches={len(records)}, drink_menu={include_drink_menu}"
    )

    return {
        "query_type": query_type,
        "source_kind": source_kind,
        "query_used": query_used,
        "records": records,
        "has_matches": len(records) > 0,
        "drink_menu_included": include_drink_menu,
        "prompt_block": prompt_block,
    }
