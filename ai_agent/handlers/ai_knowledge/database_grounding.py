"""Always-on database grounding so Elsie checks elsiebrain_db before answering."""

import re
from typing import Any, Dict, List, Optional

from psycopg2.extras import RealDictCursor

from handlers.ai_logic.structured_query_detector import StructuredQueryDetector
from handlers.thinking_monitor import thinking_monitor

MAX_RECORDS = 4
MAX_SNIPPET_CHARS = 1000
MAX_TOTAL_CONTEXT_CHARS = 4200

STOP_WORDS = {
    "a", "about", "after", "all", "am", "an", "and", "any", "are", "as", "at",
    "be", "been", "being", "but", "by", "can", "could", "did", "do", "does",
    "doing", "done", "elsie", "evening", "for", "from", "get", "give", "good",
    "got", "had", "has", "have", "hello", "help", "her", "here", "hey", "hi",
    "him", "his", "how", "i", "if", "in", "info", "information", "into", "is",
    "it", "its", "just", "know", "like", "make", "me", "more", "morning", "my",
    "need", "no", "not", "now", "of", "ok", "okay", "on", "one", "or", "our",
    "out", "please", "pour", "really", "recommend", "say", "see", "she",
    "should", "so", "some", "something", "tell", "than", "thanks", "thank",
    "that", "the", "their", "them", "then", "there", "these", "they", "thing",
    "things", "think", "this", "those", "to", "today", "tonight", "too", "try",
    "up", "us", "very", "want", "was", "we", "well", "were", "what", "whats",
    "when", "where", "which", "who", "why", "will", "with", "would", "yeah",
    "yes", "you", "your",
}

GENERIC_ENTITY_PREFIXES = {
    "admiral", "cadet", "captain", "chief", "commander", "commodore", "crew",
    "doctor", "dr", "ensign", "fleet", "lieutenant", "lt", "ltcmdr", "officer",
    "planet", "ship", "species", "starship", "station", "uss", "vessel",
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


def _clean_snippet(raw_content: str, limit: int = MAX_SNIPPET_CHARS) -> str:
    text = re.sub(r"\s+", " ", (raw_content or "")).strip()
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


def _indexed_search(
    db,
    phrase: str,
    categories: Optional[List[str]] = None,
    limit: int = MAX_RECORDS,
) -> List[Dict[str, Any]]:
    """
    Fast indexed search using wiki_pages title ILIKE + the GIN index expression
    `to_tsvector('english', title || ' ' || raw_content)` with strict AND matching.
    """
    cleaned = (phrase or "").strip()
    if not cleaned:
        return []

    results: List[Dict[str, Any]] = []
    with db.get_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # 1. Exact/substring title match first (very fast & highest precision)
            title_sql = """
                SELECT id, title, raw_content, url, categories
                FROM wiki_pages
                WHERE title ILIKE %s
            """
            title_params: List[Any] = [f"%{cleaned}%"]
            if categories:
                title_sql += " AND categories IS NOT NULL AND categories && %s"
                title_params.append(categories)
            title_sql += " ORDER BY CASE WHEN LOWER(title) = LOWER(%s) THEN 0 ELSE 1 END, length(title) ASC LIMIT %s"
            title_params.extend([cleaned, limit])
            cur.execute(title_sql, title_params)
            results.extend(dict(row) for row in cur.fetchall())

            # 2. GIN-indexed full-text AND search matching idx_wiki_pages_content_search
            if len(results) < limit:
                fts_sql = """
                    SELECT id, title, raw_content, url, categories,
                           ts_rank(
                               to_tsvector('english', title || ' ' || raw_content),
                               plainto_tsquery('english', %s)
                           ) AS rank
                    FROM wiki_pages
                    WHERE to_tsvector('english', title || ' ' || raw_content)
                          @@ plainto_tsquery('english', %s)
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
) -> str:
    sections: List[str] = []

    if records:
        lines = [f"[DATABASE RECORDS from elsiebrain_db for query: '{query_used}']"]
        total_chars = 0
        for idx, rec in enumerate(records, 1):
            title = rec.get("title") or "Untitled"
            cats = rec.get("categories") or []
            cat_str = f" ({', '.join(cats[:4])})" if cats else ""
            url = rec.get("url") or ""
            remaining = MAX_TOTAL_CONTEXT_CHARS - total_chars
            if remaining < 200:
                break
            snippet = _clean_snippet(rec.get("raw_content") or "", min(MAX_SNIPPET_CHARS, remaining))
            entry = f"{idx}. {title}{cat_str}"
            if url:
                entry += f" [{url}]"
            entry += f"\n   {snippet}"
            lines.append(entry)
            total_chars += len(entry)
        sections.append("\n".join(lines))
    else:
        sections.append(
            f"[DATABASE RECORDS from elsiebrain_db for query: '{query_used}']\n"
            "NO MATCHING RECORDS FOUND in elsiebrain_db."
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

    Uses indexed PostgreSQL lookups (`idx_wiki_pages_content_search` + title matching)
    with strict AND semantics so every turn checks the database in milliseconds
    without false-positive matches or hallucination.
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

        try:
            if query_type == "logs":
                query_used = structured.get("subject") or user_message
                retriever = get_content_retriever()
                records = retriever.get_content(structured) or []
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

                # Try exact phrase first (e.g. "USS Stardancer"), then distinctive terms
                records = _indexed_search(db, raw_term, categories=categories, limit=MAX_RECORDS)
                if not records and query_used.lower() != raw_term.strip().lower():
                    records = _indexed_search(db, query_used, categories=categories, limit=MAX_RECORDS)
                # Broaden across all categories with strict AND if category filter missed
                if not records and categories:
                    records = _indexed_search(db, query_used, categories=None, limit=MAX_RECORDS)
            else:
                keywords = _extract_keywords(user_message)
                non_drink_keywords = [k for k in keywords if k.lower() not in DRINK_KEYWORDS]

                if include_drink_menu and not non_drink_keywords:
                    # Pure drink/menu request: serve authoritative bar menu + Elsie identity
                    query_used = "Elsie Dizzy Lizzy's"
                    records = _indexed_search(db, "Elsie", limit=1)
                else:
                    # For short follow-ups with no keywords, check recent conversation terms
                    if not keywords and conversation_history:
                        recent_text = " ".join(
                            (m.get("content", "") if isinstance(m, dict) else str(m))
                            for m in conversation_history[-2:]
                        )
                        keywords = _extract_keywords(recent_text)[:5]

                    specific = _distinctive_keywords(non_drink_keywords or keywords)
                    if specific:
                        query_used = " ".join(specific[:6])
                        records = _indexed_search(db, query_used, limit=MAX_RECORDS)
                    else:
                        query_used = "Elsie USS Stardancer"
                        records = _dedupe_records(
                            _indexed_search(db, "Elsie", limit=1)
                            + _indexed_search(db, "USS Stardancer", limit=1),
                            2,
                        )

            records = _dedupe_records(records, MAX_RECORDS)
            titles = ", ".join(r.get("title", "") for r in records[:2] if r.get("title"))
            if step is not None:
                step["detail"] = (
                    f"{len(records)} match(es)"
                    + (f" · {titles}" if titles else f" · '{query_used}'")
                    + (" + bar menu" if include_drink_menu else "")
                )
        except Exception as exc:
            print(f"   ⚠️ Database grounding lookup error: {exc}")
            if step is not None:
                step["detail"] = f"db error: {exc}"

    prompt_block = _format_records_block(records, query_used or user_message, include_drink_menu)
    print(
        f"   🗄️ DB GROUNDING: type={query_type}, query='{query_used}', "
        f"matches={len(records)}, drink_menu={include_drink_menu}"
    )

    return {
        "query_type": query_type,
        "query_used": query_used,
        "records": records,
        "has_matches": len(records) > 0,
        "drink_menu_included": include_drink_menu,
        "prompt_block": prompt_block,
    }
