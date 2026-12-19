"""
Attention Engine - LLM-Powered Roleplay Strategy
=================================================

This module provides the core engine for determining Elsie's response
strategy during roleplay, using a powerful LLM to act as a "Roleplay Director."
"""
from typing import Dict, List
import json

from config import OLLAMA_VOICE_MODEL, OLLAMA_VOICE_URL
from ..local_gemma import LocalGemma
from ..ai_logic.response_decision import ResponseDecision
from .state_manager import RoleplayStateManager


class AttentionEngine:
    """
    Lightweight, prompt-driven roleplay participation gate using the uncensored
    roleplay model (Wayfarer-12B) so adult/mature scenes are never filtered or
    tone-policed by safety-biased classifier models.
    """
    def __init__(self, model_name=None):
        self.client = LocalGemma(OLLAMA_VOICE_URL, model_name or OLLAMA_VOICE_MODEL, engine_key="voice")
        self.emotion_engine = None

    def determine_response_strategy(self, user_message: str, conversation_history: List[Dict], rp_state: RoleplayStateManager) -> ResponseDecision:
        """
        Decide ONLY whether Elsie should respond to the latest roleplay turn.
        Leaves tone, emotion, and character reaction entirely to Elsie's main prompt.
        """
        if not user_message or not self.client.configured:
            return ResponseDecision(needs_ai_generation=False, strategy={'approach': 'roleplay_listening'})

        try:
            recent_lines = []
            for msg in (conversation_history or [])[-4:]:
                if isinstance(msg, dict):
                    role = msg.get('author') or msg.get('role', 'user')
                    content = (msg.get('content') or '').strip()
                    if content:
                        recent_lines.append(f"{role}: {content[:240]}")
            history_str = "\n".join(recent_lines) if recent_lines else "None"

            prompt = f"""You are deciding whether Elsie (the bartender/character in an active adult Star Trek roleplay) should take a turn replying to the latest message.

RECENT TRANSCRIPT:
{history_str}

LATEST MESSAGE:
"{user_message}"

RULES:
- Return should_respond = true if the message addresses Elsie, speaks to her, approaches/interacts with her, propositions/teases/flirts with her, or continues an ongoing exchange with her.
- Return should_respond = false ONLY if two other characters are clearly having a private side conversation with each other that does not involve Elsie.

Return ONLY valid JSON: {{"should_respond": true}} or {{"should_respond": false}}."""

            response_text = self.client.generate(
                prompt,
                temperature=0.0,
                json_mode=True,
                max_tokens=40,
                timeout=30,
            )
            should_respond = self._parse_should_respond(response_text)
            approach = 'roleplay_active' if should_respond else 'roleplay_listening'
            print(f"   🎬 ATTENTION ENGINE DECISION: should_respond={should_respond} (approach={approach})")
            return ResponseDecision(
                needs_ai_generation=should_respond,
                strategy={'should_respond': should_respond, 'approach': approach},
            )

        except Exception as e:
            print(f"   ⚠️ AttentionEngine check error ({e}) — proceeding with active roleplay prompt")
            return ResponseDecision(
                needs_ai_generation=True,
                strategy={'should_respond': True, 'approach': 'roleplay_active'},
            )

    def _parse_should_respond(self, response_text: str) -> bool:
        try:
            cleaned = (response_text or "").strip()
            if "```" in cleaned:
                cleaned = cleaned.replace("```json", "").replace("```", "").strip()
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1:
                data = json.loads(cleaned[start:end + 1])
                if isinstance(data, dict) and "should_respond" in data:
                    return bool(data["should_respond"])
        except Exception:
            pass
        return "false" not in (response_text or "").lower()

    def analyze_dgm_scene_context(self, dgm_text: str) -> Dict:
        """
        Analyze DGM scene text for enhanced character and context understanding.
        
        This method uses AI to provide deeper analysis of DGM posts when needed
        by other components like the context builder.
        
        Args:
            dgm_text: The DGM scene text (without [DGM] tag)
            
        Returns:
            Dictionary with enhanced scene analysis including characters and context
        """
        if not self.client.configured or not dgm_text.strip():
            print("      ⚠️  No local model or empty text - returning basic analysis")
            return {'characters': [], 'scene_context': {}}
        
        try:
            print(f"      🧠 ATTENTION ENGINE: Enhanced DGM analysis for '{dgm_text[:60]}...'")
            
            prompt = f"""You are analyzing a DGM roleplay scene description to extract comprehensive information for an AI character named Elsie.

SCENE TEXT TO ANALYZE:
"{dgm_text}"

Extract the following information:

1. CHARACTER ANALYSIS:
   - Extract ONLY character names (people), not locations or objects
   - Handle titles properly: "captain marcus blaine" should become "Marcus Blaine"
   - Ignore location names like "Ten Forward", "VIP section", "Dizzy Lizzy" (bar name)
   - Ignore descriptive terms like "cadets", "many", "excitement"
   - Handle case-insensitive names properly

2. SCENE CONTEXT:
   - Location: Where is the scene taking place?
   - Time: What time of day is it?
   - Atmosphere: What's the mood/feeling?
   - Activity: What's happening in the scene?

3. ROLEPLAY GUIDANCE:
   - Should Elsie be aware of this scene?
   - Are there interaction opportunities for Elsie?
   - What tone should Elsie adopt if she responds?

Return ONLY a JSON object:

{{
  "characters": ["Character Name 1", "Character Name 2"],
  "scene_context": {{
    "location": "location name or null",
    "time_of_day": "time or null",
    "atmosphere": "mood or null", 
    "activity": "what's happening or null"
  }},
  "roleplay_guidance": {{
    "elsie_awareness": "should Elsie be aware of this scene?",
    "interaction_opportunities": "potential ways Elsie could interact",
    "suggested_tone": "tone for Elsie if she responds"
  }}
}}"""

            # Use the same model (Gemma) for consistency
            response_text = self.client.generate(
                prompt,
                temperature=0.1,
                json_mode=True,
                max_tokens=250,
            )
            analysis_result = self._parse_dgm_analysis_response(response_text)
            
            print(f"      ✅ ENHANCED DGM ANALYSIS COMPLETE:")
            if analysis_result.get('characters'):
                print(f"         Characters: {analysis_result['characters']}")
            if analysis_result.get('scene_context'):
                context = analysis_result['scene_context']
                for key, value in context.items():
                    if value:
                        print(f"         {key}: {value}")
            
            return analysis_result
            
        except Exception as e:
            print(f"      ❌ Enhanced DGM analysis failed: {e}")
            print(f"      🔄 Returning basic analysis")
            return {'characters': [], 'scene_context': {}, 'roleplay_guidance': {}}

    def _parse_strategy_response(self, response_text: str) -> Dict:
        """
        Parse the strategy response from Gemma, handling various formats.
        
        Args:
            response_text: Raw response text from Gemma
            
        Returns:
            Parsed strategy dictionary
        """
        try:
            # First, try to find JSON in the response
            import re
            
            # Look for JSON object patterns
            json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
            json_matches = re.findall(json_pattern, response_text, re.DOTALL)
            
            for match in json_matches:
                try:
                    # Clean up the match and try to parse it
                    clean_match = match.strip()
                    parsed = json.loads(clean_match)
                    
                    # Validate it has the required fields
                    if 'should_respond' in parsed and 'approach' in parsed:
                        print(f"   ✅ PARSED JSON STRATEGY: {parsed}")
                        return parsed
                except json.JSONDecodeError:
                    continue
            
            # If no valid JSON found, try to extract from code blocks
            code_block_pattern = r'```(?:json)?\s*(\{.*?\})\s*```'
            code_matches = re.findall(code_block_pattern, response_text, re.DOTALL)
            
            for match in code_matches:
                try:
                    parsed = json.loads(match.strip())
                    if 'should_respond' in parsed and 'approach' in parsed:
                        print(f"   ✅ PARSED CODE BLOCK STRATEGY: {parsed}")
                        return parsed
                except json.JSONDecodeError:
                    continue
            
            # If still no luck, try manual parsing from structured text
            print(f"   ⚠️  No valid JSON found, attempting manual parsing from: {response_text[:200]}...")
            return self._manual_parse_strategy(response_text)
            
        except Exception as e:
            print(f"   ❌ Strategy parsing failed: {e}")
            return self._fallback_strategy()
    
    def _manual_parse_strategy(self, response_text: str) -> Dict:
        """
        Manually parse strategy from structured text when JSON parsing fails.
        
        Args:
            response_text: Raw response text from Gemma
            
        Returns:
            Parsed strategy dictionary
        """
        import re
        
        strategy = {}
        
        # Look for key-value patterns
        patterns = {
            'should_respond': r'should_respond[\'"]?\s*:\s*([\'"]?)(true|false)\1',
            'approach': r'approach[\'"]?\s*:\s*[\'"]([^\'"]+)[\'"]',
            'reasoning': r'reasoning[\'"]?\s*:\s*[\'"]([^\'"]+)[\'"]',
            'suggested_tone': r'suggested_tone[\'"]?\s*:\s*[\'"]([^\'"]+)[\'"]'
        }
        
        for key, pattern in patterns.items():
            match = re.search(pattern, response_text, re.IGNORECASE)
            if match:
                if key == 'should_respond':
                    strategy[key] = match.group(2).lower() == 'true'
                else:
                    strategy[key] = match.group(1) if key == 'approach' else match.group(1)
        
        # Set defaults for missing fields
        if 'should_respond' not in strategy:
            strategy['should_respond'] = False
        if 'approach' not in strategy:
            strategy['approach'] = 'roleplay_listening'
        if 'reasoning' not in strategy:
            strategy['reasoning'] = 'Parsed from unstructured response'
        
        print(f"   🔧 MANUAL PARSE RESULT: {strategy}")
        return strategy
    
    def _fallback_strategy(self) -> Dict:
        """
        Return a safe fallback strategy when all parsing fails.
        
        Returns:
            Safe fallback strategy dictionary
        """
        return {
            'should_respond': False,
            'approach': 'roleplay_listening',
            'reasoning': 'Fallback due to parsing error',
            'suggested_tone': 'observant'
        }
    
    def _parse_dgm_analysis_response(self, response_text: str) -> Dict:
        """
        Parse the DGM analysis response from Gemma.
        
        Args:
            response_text: Raw response text from Gemma
            
        Returns:
            Parsed DGM analysis dictionary
        """
        try:
            import re
            
            # Try to find JSON in the response first
            json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
            json_matches = re.findall(json_pattern, response_text, re.DOTALL)
            
            for match in json_matches:
                try:
                    clean_match = match.strip()
                    parsed = json.loads(clean_match)
                    
                    # Validate it has expected structure
                    if 'characters' in parsed or 'scene_context' in parsed:
                        return parsed
                except json.JSONDecodeError:
                    continue
            
            # Try code blocks
            code_block_pattern = r'```(?:json)?\s*(\{.*?\})\s*```'
            code_matches = re.findall(code_block_pattern, response_text, re.DOTALL)
            
            for match in code_matches:
                try:
                    parsed = json.loads(match.strip())
                    if 'characters' in parsed or 'scene_context' in parsed:
                        return parsed
                except json.JSONDecodeError:
                    continue
            
            # Manual extraction as fallback
            print(f"      ⚠️  DGM JSON parsing failed, attempting manual extraction...")
            return self._manual_parse_dgm_analysis(response_text)
            
        except Exception as e:
            print(f"      ❌ DGM analysis parsing failed: {e}")
            return {'characters': [], 'scene_context': {}, 'roleplay_guidance': {}}
    
    def _manual_parse_dgm_analysis(self, response_text: str) -> Dict:
        """
        Manually extract DGM analysis from unstructured text.
        
        Args:
            response_text: Raw response text
            
        Returns:
            Basic DGM analysis structure
        """
        import re
        
        # Basic character extraction from response text
        characters = []
        
        # Look for character names in quotes or after "Character:" patterns
        char_patterns = [
            r'"([A-Z][a-zA-Z\s]+)"',
            r'[Cc]haracter[s]?:\s*([A-Z][a-zA-Z\s,]+)',
            r'[Nn]ame[s]?:\s*([A-Z][a-zA-Z\s,]+)'
        ]
        
        for pattern in char_patterns:
            matches = re.findall(pattern, response_text)
            for match in matches:
                # Split on commas and clean up
                names = [name.strip() for name in match.split(',')]
                for name in names:
                    if len(name) > 2 and name not in characters:
                        characters.append(name)
        
        return {
            'characters': characters,
            'scene_context': {},
            'roleplay_guidance': {}
        }

    def _build_prompt(self, user_message: str, conversation_history: List[Dict], rp_state: RoleplayStateManager, emotional_analysis: Dict) -> str:
        """Constructs the master prompt for the Roleplay Director LLM."""
        
        # Compact recent history (last 5 turns, capped per turn to keep prompt eval fast)
        history_parts = []
        if conversation_history:
            for i, msg in enumerate(conversation_history[-5:]):
                if isinstance(msg, dict):
                    role = msg.get('role', 'user')
                    content = str(msg.get('content', '')).strip().replace('\n', ' ')
                    if len(content) > 240:
                        content = content[:237] + "..."
                    if '[' in content and ']' in content:
                        history_parts.append(f"  {i+1}. {content}")
                    else:
                        history_parts.append(f"  {i+1}. {role}: {content}")
                else:
                    text = str(msg).strip().replace('\n', ' ')
                    if len(text) > 240:
                        text = text[:237] + "..."
                    history_parts.append(f"  {i+1}. {text}")
        
        history_str = "\n".join(history_parts) if history_parts else "  (none)"
        
        # Compact roleplay state summary
        state_info = []
        if rp_state:
            participants = rp_state.get_participant_names()
            state_info.append(f"Characters: {', '.join(participants) if participants else 'none'}")
            if rp_state.last_character_elsie_addressed:
                state_info.append(f"Elsie last addressed: {rp_state.last_character_elsie_addressed}")
            if hasattr(rp_state, 'is_elsie_turn_overdue') and callable(rp_state.is_elsie_turn_overdue):
                state_info.append(f"Turn overdue: {rp_state.is_elsie_turn_overdue()}")
            state_info.append(f"DGM: {rp_state.is_dgm_session()} | Listening: {rp_state.listening_mode}")
            dgm_context = rp_state.get_dgm_scene_context()
            if dgm_context:
                scene_details = [
                    f"{key}={value}"
                    for key, value in dgm_context.items()
                    if key != 'raw_description' and value
                ]
                if scene_details:
                    state_info.append(f"Scene: {', '.join(scene_details)}")
        else:
            state_info.append("Roleplay state: unavailable")
        
        state_str = "; ".join(state_info)
        
        return f"""Roleplay Director for Elsie (bartender at Dizzy Lizzy's). Decide if Elsie should respond and which approach to use.

Message: "{user_message}"
Emotion: {json.dumps(emotional_analysis)}
State: {state_str}
Recent turns:
{history_str}

Approaches:
- roleplay_active_dialogue: direct conversation, drink order, or addressed to Elsie
- roleplay_subtle_action: brief non-verbal reaction
- roleplay_character_insight: observation or memory about a character
- roleplay_emotional_support: user needs support
- roleplay_listening: stay quiet and observe (should_respond=false)

Return ONLY compact JSON (keep reasoning to <= 12 words):
{{"should_respond": true|false, "approach": "...", "reasoning": "...", "suggested_tone": "2-3 keywords"}}"""

# REMOVED: Global instance replaced by service container
# Use service_container.get_attention_engine() instead 