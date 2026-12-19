"""Asynchronous character memory & dynamic demeanor service for Elsie."""

from concurrent.futures import ThreadPoolExecutor
import json
import re
import threading
from typing import Any, Dict, List, Optional

from config import OLLAMA_VOICE_MODEL, OLLAMA_VOICE_URL
from handlers.local_gemma import LocalGemma

from .character_memory_store import CharacterMemoryStore, score_to_demeanor_label

GENERIC_SPEAKER_NAMES = {
    "", "unknown", "user", "crewmember", "guest", "patron", "customer", "anonymous", "dgm", "gm",
}

BRACKET_SPEAKER_RE = re.compile(r"^\s*\[([A-Za-z][A-Za-z0-9'\-\s]{1,35})\]")

RUDE_FALLBACK_PATTERNS = [
    r"\b(?:shut\s+up|idiot|stupid|moron|useless|worthless|pathetic|bitch|asshole|bastard|fuck\s+you|screw\s+you|piss\s+off|go\s+to\s+hell|dumb\s+hologram|glorified\s+toaster|just\s+a\s+program|trash|garbage)\b",
]
KIND_FALLBACK_PATTERNS = [
    r"\b(?:thank\s+you|thanks|appreciate\s+you|you'?re\s+(?:the\s+best|amazing|wonderful|great|kind|sweet|awesome)|love\s+talking\s+to\s+you|missed\s+you|good\s+to\s+see\s+you|sorry\s+for|apologize)\b",
]


def _demeanor_behavior_guidance(score: float, label: str) -> str:
    if score <= -55:
        return (
            "You strongly dislike this person based on how badly they've treated you. "
            "Be noticeably cold, sharp, terse, and guarded — do NOT act warm, eager, or overly accommodating. "
            "Serve or answer only with minimal dry professionalism or barbed wit unless they genuinely make amends."
        )
    if score <= -20:
        return (
            "You remember this person being rude or unpleasant toward you. "
            "Keep your tone cooler, shorter, more skeptical, and less kind than usual — "
            "let them feel the chill in how you respond until they earn back your goodwill."
        )
    if score < 15:
        return (
            "Your relationship with this person is still neutral or developing. "
            "Be natural, observant, and let your tone respond authentically to how they treat you right now."
        )
    if score < 45:
        return (
            "You like this person based on friendly past interactions. "
            "Be genuinely warmer, more relaxed, and glad to see them, naturally recalling what you remember about them."
        )
    return (
        "You are very fond of and close with this person from consistently positive history. "
        "Be noticeably warm, affectionate, candid, and comfortable with them, weaving in remembered details naturally."
    )


class CharacterMemoryService:
    """
    Manages Elsie's persistent per-character memories and evolving demeanor.

    - Reads are fast synchronous PostgreSQL queries (<10 ms) injected into prompts.
    - Writes & demeanor evaluations run asynchronously on a background worker thread
      using gemma-logic (gemma3:1b on GPU) so replies are never delayed.
    """

    def __init__(self, store: Optional[CharacterMemoryStore] = None):
        self.store = store or CharacterMemoryStore()
        # Use the already-hot uncensored Wayfarer-12B GPU engine asynchronously after
        # replies are sent so adult/flirtatious roleplay is judged without safety bias
        self.evaluator = LocalGemma(OLLAMA_VOICE_URL, OLLAMA_VOICE_MODEL, engine_key="voice")
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="elsie-memory")
        self._lock = threading.Lock()
        self._pending_jobs = 0
        self._completed_jobs = 0
        self._failed_jobs = 0
        self._last_update: Optional[Dict[str, Any]] = None

    def ensure_schema(self) -> None:
        self.store.ensure_schema()

    def resolve_speaker(
        self,
        user_message: str,
        channel_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """Resolve who is speaking to Elsie from bracketed roleplay tags or channel context."""
        text = (user_message or "").strip()

        # 1. Explicit [Character Name] prefix in roleplay messages (ignoring [DGM]/[OOC])
        m = BRACKET_SPEAKER_RE.match(text)
        if m:
            candidate = m.group(1).strip()
            if candidate.lower() not in GENERIC_SPEAKER_NAMES and candidate.lower() != "elsie":
                return candidate

        # 2. Explicit speaker / username from channel_context
        ctx = channel_context or {}
        for key in ("speaker", "character_name", "username"):
            val = (ctx.get(key) or "").strip()
            if val and val.lower() not in GENERIC_SPEAKER_NAMES and val.lower() != "elsie":
                return val

        # 3. Character tracking fallback for third-person roleplay posts (e.g. "*Tavi walks up*")
        try:
            from handlers.service_container import get_character_tracking_service
            detected = get_character_tracking_service().detect_speaking_character(text)
            if detected and detected.lower() not in GENERIC_SPEAKER_NAMES and detected.lower() != "elsie":
                return detected
        except Exception:
            pass

        # 4. If user explicitly introduced themselves ("I'm Jax", "my name is Jax")
        intro = re.search(r"\b(?:my\s+name\s+is|i'?m|call\s+me)\s+([A-Z][a-zA-Z'\-]{1,24})\b", text)
        if intro:
            cand = intro.group(1).strip()
            if cand.lower() not in GENERIC_SPEAKER_NAMES and cand.lower() != "elsie":
                return cand

        return None

    def get_memory_prompt_block(self, speaker_name: Optional[str]) -> str:
        """Build a compact prompt block of Elsie's persistent memories and current demeanor toward speaker."""
        if not speaker_name:
            return ""
        try:
            profile = self.store.get_character_profile(speaker_name, node_limit=8, log_limit=4)
        except Exception as exc:
            print(f"   ⚠️ Character memory lookup failed for '{speaker_name}': {exc}")
            return ""

        if not profile:
            return (
                f"## Character Memory & Demeanor ({speaker_name})\n"
                f"- You are speaking with **{speaker_name}**. You have no prior recorded personal history with them yet.\n"
                f"- Current demeanor: **neutral** (0/100). React naturally to how they treat you right now."
            )

        score = float(profile.get("demeanor_score", 0.0))
        label = profile.get("demeanor_label") or score_to_demeanor_label(score)
        notes = (profile.get("demeanor_notes") or "").strip()
        summary = (profile.get("summary") or "").strip()
        nodes = profile.get("memory_nodes") or []
        logs = profile.get("recent_logs") or []

        lines = [
            f"## Character Memory & Demeanor ({profile['display_name']})",
            f"- Interactions on record: {profile.get('interaction_count', 0)}",
            f"- Current demeanor toward {profile['display_name']}: **{label}** (score: {score:+.0f} on a -100 to +100 scale)",
        ]
        if notes:
            lines.append(f"- How Elsie currently feels about them: {notes}")
        if summary:
            lines.append(f"- Profile summary: {summary}")
        if nodes:
            lines.append("- Remembered memories about them:")
            for n in nodes[:8]:
                tag = n.get("node_type", "fact")
                lines.append(f"  - [{tag}] {n['content']}")
        if logs:
            lines.append("- Recent interaction sentiment trail:")
            for lg in logs[:3]:
                delta = float(lg.get("demeanor_delta", 0.0))
                reason = (lg.get("reason") or "").strip()
                lines.append(
                    f"  - ({lg.get('sentiment_tag', 'neutral')}, {delta:+.0f}): {reason or lg['user_message'][:100]}"
                )

        lines.append(f"- DEMEANOR DIRECTION (IMPORTANT): {_demeanor_behavior_guidance(score, label)}")
        return "\n".join(lines)

    def get_effective_conversation_history(
        self,
        channel_id: Optional[str],
        client_history: Optional[list],
        limit: int = 14,
    ) -> List[Dict[str, str]]:
        """Use client-supplied history when present, falling back to persisted channel history."""
        normalized: List[Dict[str, str]] = []
        for msg in (client_history or [])[-limit:]:
            if isinstance(msg, dict):
                role = "assistant" if msg.get("role") == "assistant" else "user"
                content = (msg.get("content") or "").strip()
                if content:
                    normalized.append({
                        "role": role,
                        "author": msg.get("author") or ("Elsie" if role == "assistant" else ""),
                        "content": content,
                    })
            elif isinstance(msg, str) and msg.strip():
                normalized.append({"role": "user", "author": "", "content": msg.strip()})

        if normalized:
            return normalized

        try:
            return self.store.get_recent_channel_turns(channel_id, limit=limit)
        except Exception as exc:
            print(f"   ⚠️ Channel history fallback read error: {exc}")
            return []

    def schedule_async_update(
        self,
        speaker_name: Optional[str],
        channel_id: Optional[str],
        mode: str,
        user_message: str,
        elsie_response: str,
    ) -> None:
        """Persist channel turns and asynchronously evaluate character memory & demeanor changes."""
        if not elsie_response or elsie_response == "NO_RESPONSE":
            return

        with self._lock:
            self._pending_jobs += 1

        self._executor.submit(
            self._run_async_update,
            speaker_name,
            channel_id,
            mode,
            user_message,
            elsie_response,
        )

    def _run_async_update(
        self,
        speaker_name: Optional[str],
        channel_id: Optional[str],
        mode: str,
        user_message: str,
        elsie_response: str,
    ) -> None:
        try:
            # 1. Persist channel turn for reliable conversational continuity
            try:
                self.store.append_channel_turns(
                    channel_id=channel_id,
                    user_message=user_message,
                    elsie_response=elsie_response,
                    author=speaker_name,
                    mode=mode,
                )
            except Exception as exc:
                print(f"   ⚠️ Async channel turn persist error: {exc}")

            if not speaker_name:
                return

            # 2. Load existing character state to give the evaluator context
            existing = self.store.get_character_profile(speaker_name, node_limit=6, log_limit=3)
            evaluation = self._evaluate_interaction(
                speaker_name=speaker_name,
                existing_profile=existing,
                user_message=user_message,
                elsie_response=elsie_response,
                mode=mode,
            )

            # 3. Write linked log, memory nodes, and updated demeanor to PostgreSQL
            updated = self.store.record_interaction_and_update(
                display_name=speaker_name,
                channel_id=channel_id,
                mode=mode,
                user_message=user_message,
                elsie_response=elsie_response,
                sentiment_tag=evaluation["sentiment_tag"],
                demeanor_delta=evaluation["demeanor_delta"],
                reason=evaluation["reason"],
                demeanor_notes=evaluation["demeanor_notes"],
                memory_nodes=evaluation["memory_nodes"],
                updated_summary=evaluation["updated_summary"],
            )

            print(
                f"   🧠 ASYNC MEMORY UPDATE [{speaker_name}]: "
                f"sentiment={evaluation['sentiment_tag']}, delta={evaluation['demeanor_delta']:+.1f}, "
                f"demeanor={updated['demeanor_label']} ({updated['demeanor_score']:+.1f}), "
                f"new_nodes={updated['inserted_nodes']}, log_id={updated['last_log_id']}"
            )
            with self._lock:
                self._completed_jobs += 1
                self._last_update = {
                    "character": updated["display_name"],
                    "demeanor_label": updated["demeanor_label"],
                    "demeanor_score": updated["demeanor_score"],
                    "demeanor_delta": evaluation["demeanor_delta"],
                    "sentiment_tag": evaluation["sentiment_tag"],
                    "inserted_nodes": updated["inserted_nodes"],
                }
        except Exception as exc:
            print(f"   ⚠️ Async character memory worker error for '{speaker_name}': {exc}")
            with self._lock:
                self._failed_jobs += 1
        finally:
            with self._lock:
                self._pending_jobs = max(0, self._pending_jobs - 1)

    def _evaluate_interaction(
        self,
        speaker_name: str,
        existing_profile: Optional[Dict[str, Any]],
        user_message: str,
        elsie_response: str,
        mode: str,
    ) -> Dict[str, Any]:
        """Ask gemma-logic (JSON mode) how Elsie's memory & demeanor toward speaker should change."""
        current_score = float(existing_profile.get("demeanor_score", 0.0)) if existing_profile else 0.0
        current_label = existing_profile.get("demeanor_label", "neutral") if existing_profile else "neutral"
        current_summary = (existing_profile.get("summary") or "None yet.") if existing_profile else "None yet."
        existing_nodes = [
            n["content"] for n in (existing_profile.get("memory_nodes") or [])
        ] if existing_profile else []

        prompt = f"""You are Elsie's internal memory and emotional judgment module.
Judge ONLY the latest message from {speaker_name} ({mode} mode) on its own merits:
1. How did {speaker_name} actually treat Elsie in THIS message, and how should Elsie's demeanor toward them shift?
2. Any concrete new facts, preferences, events, or relationship details about {speaker_name} worth remembering (do NOT repeat facts already in existing memories).

CONTEXT FOR {speaker_name}:
- Prior demeanor score: {current_score:+.0f} (on -100 to +100 scale)
- Existing summary: {current_summary}
- Existing memories (do not duplicate): {json.dumps(existing_nodes[:6])}

LATEST EXCHANGE:
{speaker_name}: {user_message[:600]}
Elsie: {elsie_response[:450]}

CRITICAL CLASSIFICATION RULES:
- Consensual adult roleplay, flirting, lingerie/kink/BDSM outfits, dirty jokes, sexual propositions between friends/consenting characters, playful teasing, swearing about a bad day/other people, or casual bar talk is FLIRTATIOUS, PLAYFUL, FRIENDLY, or NEUTRAL — NEVER mark consensual adult/sexual roleplay or teasing as rude or hostile!
- ONLY use "rude" or "hostile" when {speaker_name} is genuinely insulting, demeaning, verbally abusive, threatening, or contemptuous directly AT Elsie (e.g., calling her useless, telling her to shut up, treating her like garbage).
- When in doubt, choose "neutral" (0 to +1).

SCORING GUIDE for demeanor_delta (number from -20 to +15):
- "neutral": routine chat, questions, venting about others -> 0 to +2
- "friendly" / "warm" / "kind" / "flirtatious" / "playful": teasing, joking, thanking, hugging, sharing stories, being nice -> +3 to +12
- "apologetic": sincere apology -> +4 to +10
- "dismissive": curt/snappy toward Elsie without insults -> -4 to -8
- "rude" / "hostile": direct personal insults, cruelty, threats, or contempt aimed AT Elsie -> -10 to -20

Keep strings concise (max 1-2 short sentences) and return 0 to 2 genuinely new memory_nodes about {speaker_name} (never write memory nodes about what Elsie did).
Return ONLY valid JSON with these exact keys:
{{
  "sentiment_tag": "neutral",
  "demeanor_delta": 0,
  "reason": "<brief 1-sentence reason for this shift>",
  "demeanor_notes": "<short 1-sentence summary of how Elsie currently feels about {speaker_name}>",
  "updated_summary": "<concise 1-2 sentence rolling summary of who {speaker_name} is and their history with Elsie>",
  "memory_nodes": [
    {{
      "node_type": "fact",
      "content": "<concise new fact, preference, or impression about {speaker_name}>",
      "emotional_valence": 0.0,
      "importance": 0.5
    }}
  ]
}}
Allowed sentiment_tag values: neutral, friendly, warm, kind, playful, flirtatious, apologetic, dismissive, rude, hostile.
Allowed node_type values: fact, preference, event, relationship, sentiment."""

        try:
            if self.evaluator.configured:
                raw = self.evaluator.generate(
                    prompt,
                    temperature=0.15,
                    json_mode=True,
                    max_tokens=512,
                    timeout=35,
                    track_in_monitor=False,
                )
                parsed = self._parse_json_object(raw)
                if parsed:
                    return self._sanitize_evaluation(parsed, speaker_name, user_message, mode=mode)
                print(f"   ⚠️ Memory evaluator JSON parse failed (len={len(raw or '')})")
        except Exception as exc:
            print(f"   ⚠️ Memory evaluator LLM error ({exc})")

        # In roleplay mode, never fall back to keyword heuristics — preserve existing state safely
        if mode == "roleplay":
            return {
                "sentiment_tag": "neutral",
                "demeanor_delta": 0.0,
                "reason": "Skipped update (evaluator unavailable).",
                "demeanor_notes": (existing_profile or {}).get("demeanor_notes") or "",
                "updated_summary": (existing_profile or {}).get("summary") or "",
                "memory_nodes": [],
            }
        return self._heuristic_evaluation(speaker_name, user_message, existing_profile)

    def _parse_json_object(self, raw: str) -> Optional[Dict[str, Any]]:
        if not raw:
            return None
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
        try:
            obj = json.loads(cleaned)
            return obj if isinstance(obj, dict) else None
        except Exception:
            m = re.search(r"\{[\s\S]*\}", cleaned)
            if m:
                try:
                    obj = json.loads(m.group(0))
                    return obj if isinstance(obj, dict) else None
                except Exception:
                    return None
        return None

    def _sanitize_evaluation(
        self,
        data: Dict[str, Any],
        speaker_name: str,
        user_message: str,
        mode: str = "standard",
    ) -> Dict[str, Any]:
        tag = str(data.get("sentiment_tag") or "neutral").strip().lower()[:40]
        try:
            delta = float(data.get("demeanor_delta", 0.0))
        except (TypeError, ValueError):
            delta = 0.0
        delta = max(-25.0, min(20.0, delta))

        # Enforce sign consistency between sentiment_tag and demeanor_delta
        if tag in ("hostile", "rude", "abusive"):
            delta = min(delta, -10.0) if delta < 0 else -14.0
        elif tag == "dismissive":
            delta = min(delta, -4.0) if delta < 0 else -6.0
        elif tag in ("friendly", "warm", "kind", "playful", "flirtatious"):
            delta = max(delta, 3.0) if delta > 0 else 6.0
        elif tag == "apologetic":
            delta = max(delta, 3.0) if delta > 0 else 5.0
        elif tag == "neutral":
            delta = max(-2.0, min(3.0, delta))

        # Only apply keyword insult guardrail outside roleplay mode (roleplay is 100% prompt-driven)
        if mode != "roleplay" and any(re.search(pat, user_message or "", re.IGNORECASE) for pat in RUDE_FALLBACK_PATTERNS):
            if delta > -8.0:
                tag = "rude"
                delta = -14.0

        raw_nodes = data.get("memory_nodes")
        nodes: List[Dict[str, Any]] = []
        if isinstance(raw_nodes, list):
            for item in raw_nodes[:3]:
                if isinstance(item, dict) and (item.get("content") or "").strip():
                    nodes.append(item)

        return {
            "sentiment_tag": tag,
            "demeanor_delta": round(delta, 2),
            "reason": str(data.get("reason") or "").strip()[:400],
            "demeanor_notes": str(data.get("demeanor_notes") or "").strip()[:500],
            "updated_summary": str(data.get("updated_summary") or "").strip()[:1000],
            "memory_nodes": nodes,
        }

    def _heuristic_evaluation(
        self,
        speaker_name: str,
        user_message: str,
        existing_profile: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        text = user_message or ""
        if any(re.search(pat, text, re.IGNORECASE) for pat in RUDE_FALLBACK_PATTERNS):
            return {
                "sentiment_tag": "rude",
                "demeanor_delta": -15.0,
                "reason": f"{speaker_name} spoke rudely or abusively to Elsie.",
                "demeanor_notes": f"{speaker_name} was rude to Elsie and lost goodwill.",
                "updated_summary": (existing_profile or {}).get("summary") or f"{speaker_name} has been rude to Elsie.",
                "memory_nodes": [{
                    "node_type": "sentiment",
                    "content": f"Was rude to Elsie: '{text[:120]}'",
                    "emotional_valence": -0.8,
                    "importance": 0.8,
                }],
            }
        if any(re.search(pat, text, re.IGNORECASE) for pat in KIND_FALLBACK_PATTERNS):
            return {
                "sentiment_tag": "friendly",
                "demeanor_delta": 8.0,
                "reason": f"{speaker_name} was warm and appreciative toward Elsie.",
                "demeanor_notes": f"Elsie appreciates {speaker_name}'s warmth and kindness.",
                "updated_summary": (existing_profile or {}).get("summary") or f"{speaker_name} has been friendly toward Elsie.",
                "memory_nodes": [{
                    "node_type": "sentiment",
                    "content": f"Spoke warmly and kindly to Elsie.",
                    "emotional_valence": 0.7,
                    "importance": 0.6,
                }],
            }
        return {
            "sentiment_tag": "neutral",
            "demeanor_delta": 1.0,
            "reason": f"Routine conversation with {speaker_name}.",
            "demeanor_notes": (existing_profile or {}).get("demeanor_notes") or "",
            "updated_summary": (existing_profile or {}).get("summary") or "",
            "memory_nodes": [],
        }

    def get_stats(self) -> Dict[str, Any]:
        try:
            chars = self.store.list_characters(limit=100)
            count = len(chars)
        except Exception:
            count = 0
        with self._lock:
            return {
                "remembered_characters": count,
                "pending_async_updates": self._pending_jobs,
                "completed_async_updates": self._completed_jobs,
                "failed_async_updates": self._failed_jobs,
                "last_update": self._last_update,
            }

    def wait_for_idle(self, timeout_sec: float = 10.0) -> bool:
        """Helper for tests/diagnostics to wait briefly for pending async memory writes."""
        import time
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            with self._lock:
                if self._pending_jobs == 0:
                    return True
            time.sleep(0.1)
        return False
