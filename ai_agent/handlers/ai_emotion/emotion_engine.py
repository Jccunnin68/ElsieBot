"""
Emotion Engine - Context-Aware Emotional Intelligence
=====================================================

Analyzes the emotional subtext of incoming messages using the dedicated
`gemma-emotion` container with scene, conversation, and character-relationship
context, returning an advisory emotional read for Elsie rather than overriding
roleplay strategy.
"""
from typing import Dict, List, Optional
import json
import re

from config import OLLAMA_EMOTION_MODEL, OLLAMA_EMOTION_URL
from ..local_gemma import LocalGemma


class EmotionEngine:
    """LLM-powered emotional intelligence analyzer for Elsie."""

    def __init__(self, model_name=None):
        self.client = LocalGemma(
            OLLAMA_EMOTION_URL,
            model_name or OLLAMA_EMOTION_MODEL,
            engine_key="emotion",
        )

    def analyze_emotion(
        self,
        text: str,
        recent_history: Optional[List[Dict]] = None,
        scene_summary: str = "",
        character_demeanor: str = "",
        mode: str = "roleplay",
    ) -> Dict:
        """
        Analyze emotional tone, intent, and empathy cues in full scene context.
        Returns an advisory dict that informs Elsie's emotional intelligence
        without hijacking or censoring adult/playful roleplay.
        """
        if not text or not self.client.configured:
            return self._default_emotion()

        try:
            prompt = self._build_prompt(
                text=text,
                recent_history=recent_history,
                scene_summary=scene_summary,
                character_demeanor=character_demeanor,
                mode=mode,
            )
            raw = self.client.generate(
                prompt,
                temperature=0.2,
                json_mode=True,
                max_tokens=160,
                timeout=20,
            )
            analysis = self._parse_analysis(raw)
            print(f"   🧠 EMOTION ANALYSIS ({mode}): {analysis}")
            return analysis

        except Exception as e:
            print(f"   ⚠️ EmotionEngine analysis error ({e}) — using neutral read")
            return self._default_emotion()

    def format_advisory_block(self, analysis: Optional[Dict]) -> str:
        """Format emotional intelligence output as an advisory cue for Elsie."""
        if not analysis:
            return ""
        primary = analysis.get("primary_emotion", "neutral")
        tone = analysis.get("tone", "neutral")
        intent = analysis.get("intent", "conversation")
        intensity = analysis.get("intensity", 0.5)
        needs_support = bool(analysis.get("needs_support", False))
        cue = (analysis.get("empathy_cue") or "").strip()

        lines = [
            "=== EMOTIONAL INTELLIGENCE READ (ADVISORY) ===",
            f"- Perceived emotion: {primary} (tone: {tone}, intent: {intent}, intensity: {intensity:.2f})",
            f"- Needs emotional comfort/support: {'yes' if needs_support else 'no'}",
        ]
        if cue:
            lines.append(f"- Social/emotional cue: {cue}")
        lines.append(
            "- Use this read for emotional awareness alongside the active scene and your character memory; "
            "do NOT let it override consensual banter, flirting, or the established scene mood."
        )
        return "\n".join(lines)

    def _build_prompt(
        self,
        text: str,
        recent_history: Optional[List[Dict]],
        scene_summary: str,
        character_demeanor: str,
        mode: str,
    ) -> str:
        history_lines = []
        for msg in (recent_history or [])[-3:]:
            if isinstance(msg, dict):
                who = msg.get("author") or msg.get("role") or "user"
                body = (msg.get("content") or "").strip()[:180]
                if body:
                    history_lines.append(f"{who}: {body}")
        history_block = "\n".join(history_lines) if history_lines else "None"
        scene_block = (scene_summary or "General conversation").strip()[:360]
        rel_block = (character_demeanor or "neutral / new acquaintance").strip()[:160]

        return f"""You are Elsie's emotional intelligence module ({mode} mode).
Read the speaker's latest message IN CONTEXT of the active scene, recent exchange, and relationship.

ACTIVE SCENE: {scene_block}
ELSIE'S RELATIONSHIP WITH SPEAKER: {rel_block}
RECENT TURNS:
{history_block}

LATEST MESSAGE:
"{text[:500]}"

GUIDELINES:
- Distinguish genuine emotional distress (sadness, grief, burnout, fear, asking for comfort) from playful teasing, flirting, adult/sexual banter, or casual bar humor.
- Set "needs_support": true ONLY when the speaker is genuinely hurting, stressed, sad, lonely, or seeking comfort — NEVER set "needs_support": true for flirting, dirty jokes, sexual propositions, or playful teasing.
- Keep "empathy_cue" to ONE brief, practical sentence describing what Elsie perceives emotionally.

Return ONLY valid JSON:
{{
  "primary_emotion": "<one word: playful|flirtatious|warm|amused|curious|tired|sad|anxious|stressed|angry|hostile|neutral|affectionate>",
  "tone": "<1-3 words>",
  "intent": "<flirting|banter|casual chat|venting|seeking comfort|ordering|question|insulting>",
  "intensity": <0.0 to 1.0>,
  "needs_support": <true or false>,
  "empathy_cue": "<1 brief sentence>"
}}"""

    def _parse_analysis(self, raw: str) -> Dict:
        cleaned = (raw or "").strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
        data = None
        try:
            data = json.loads(cleaned)
        except Exception:
            m = re.search(r"\{[\s\S]*\}", cleaned)
            if m:
                data = json.loads(m.group(0))
        if not isinstance(data, dict):
            return self._default_emotion()

        primary = str(data.get("primary_emotion") or "neutral").strip().lower()[:30]
        tone = str(data.get("tone") or "neutral").strip().lower()[:40]
        intent = str(data.get("intent") or "casual chat").strip().lower()[:40]
        try:
            intensity = max(0.0, min(1.0, float(data.get("intensity", 0.5))))
        except (TypeError, ValueError):
            intensity = 0.5
        needs_support = bool(data.get("needs_support", False))
        # Guardrail: playful/flirtatious/banter intents are not emotional distress
        if primary in ("playful", "flirtatious", "amused", "affectionate") or intent in ("flirting", "banter"):
            needs_support = False
        cue = str(data.get("empathy_cue") or "").strip()[:240]

        return {
            "primary_emotion": primary,
            "tone": tone,
            "intent": intent,
            "intensity": round(intensity, 2),
            "needs_support": needs_support,
            "empathy_cue": cue,
        }

    def _default_emotion(self) -> Dict:
        return {
            "primary_emotion": "neutral",
            "tone": "neutral",
            "intent": "casual chat",
            "intensity": 0.5,
            "needs_support": False,
            "empathy_cue": "",
        }
