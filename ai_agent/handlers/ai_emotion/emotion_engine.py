"""
Emotion Engine - Context-Aware Emotional Intelligence
=====================================================

Analyzes the emotional subtext of incoming messages using the dedicated
`gemma-emotion` container with scene, conversation, and character-relationship
context, returning a clean structured emotional read for Elsie without injecting
stage directions or misreading adult/playful roleplay as distress.
"""
from typing import Dict, List, Optional
import json
import re

from config import OLLAMA_EMOTION_MODEL, OLLAMA_EMOTION_URL
from ..local_gemma import LocalGemma

DISTRESS_EMOTIONS = {
    "sad", "grieving", "hurt", "anxious", "stressed", "lonely",
    "overwhelmed", "fearful", "upset", "distressed", "heartbroken", "tired", "exhausted",
}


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
        Analyze the SPEAKER's emotional state in full scene context.
        Returns a structured advisory dict (never stage directions for Elsie).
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
                temperature=0.15,
                json_mode=True,
                max_tokens=110,
                timeout=20,
            )
            analysis = self._parse_analysis(raw)
            print(f"   🧠 EMOTION ANALYSIS ({mode}): {analysis}")
            return analysis

        except Exception as e:
            print(f"   ⚠️ EmotionEngine analysis error ({e}) — using neutral read")
            return self._default_emotion()

    def format_advisory_block(self, analysis: Optional[Dict]) -> str:
        """Format emotional intelligence output as a clean, non-overriding advisory cue."""
        if not analysis:
            return ""
        primary = analysis.get("primary_emotion", "neutral")
        tone = analysis.get("tone", "neutral")
        intent = analysis.get("intent", "casual chat")
        intensity = analysis.get("intensity", 0.5)
        needs_support = bool(analysis.get("needs_support", False))

        lines = [
            "=== SPEAKER EMOTIONAL READ (ADVISORY) ===",
            f"- Speaker's mood: {primary} (tone: {tone}, intent: {intent}, intensity: {intensity:.2f})",
        ]
        if needs_support:
            lines.append(
                "- Speaker appears genuinely distressed/hurting — show authentic empathy and care."
            )
        else:
            lines.append(
                "- Speaker is NOT in distress — match the energy and mood of the active scene naturally."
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
                body = (msg.get("content") or "").strip()[:160]
                if body:
                    history_lines.append(f"{who}: {body}")
        history_block = "\n".join(history_lines) if history_lines else "None"
        scene_block = (scene_summary or "General conversation").strip()[:320]
        rel_block = (character_demeanor or "neutral").strip()[:120]

        return f"""Classify ONLY the SPEAKER's emotional state in this message ({mode} mode). Do NOT describe Elsie.

ACTIVE SCENE: {scene_block}
RELATIONSHIP: {rel_block}
RECENT TURNS:
{history_block}

SPEAKER'S LATEST MESSAGE:
"{text[:450]}"

RULES:
- Playful teasing, flirting, provocative bar actions, dirty jokes, or adult party banter are "flirtatious" or "playful" with "needs_support": false.
- Set "needs_support": true ONLY when the speaker is genuinely grieving, sad, exhausted, hurt, anxious, or asking for comfort.

Return ONLY valid JSON:
{{
  "primary_emotion": "<playful|flirtatious|warm|amused|curious|neutral|tired|sad|grieving|anxious|stressed|angry|hostile|affectionate>",
  "tone": "<1-2 words>",
  "intent": "<flirting|banter|ordering|casual chat|venting|seeking comfort|question|insulting>",
  "intensity": <0.0 to 1.0>,
  "needs_support": <true or false>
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

        # Strictly require an actual distress emotion before flagging needs_support=True
        raw_support = bool(data.get("needs_support", False))
        needs_support = raw_support and (
            primary in DISTRESS_EMOTIONS or intent == "seeking comfort"
        )
        if primary in ("playful", "flirtatious", "amused", "affectionate", "curious", "neutral"):
            needs_support = False

        return {
            "primary_emotion": primary,
            "tone": tone,
            "intent": intent,
            "intensity": round(intensity, 2),
            "needs_support": needs_support,
        }

    def _default_emotion(self) -> Dict:
        return {
            "primary_emotion": "neutral",
            "tone": "neutral",
            "intent": "casual chat",
            "intensity": 0.5,
            "needs_support": False,
        }
