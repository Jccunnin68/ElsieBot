"""
AI Engine for Response Generation
=================================

This module handles the actual generation of AI responses, including chunking for large content,
caching, and response post-processing. Updated to use pythonic service classes with dependency injection.
"""

from datetime import datetime
import re
from typing import List, Dict, Optional, TYPE_CHECKING, Any
from config import OLLAMA_VOICE_MODEL, OLLAMA_VOICE_URL, OLLAMA_WISDOM_MODEL, OLLAMA_WISDOM_URL
from ..local_gemma import LocalGemma

from ..ai_logic.response_decision import ResponseDecision

if TYPE_CHECKING:
    
    from ..ai_emotion.poetic_service import PoeticResponseService
    from ..ai_logic.context_analysis_service import ContextAnalysisService
    from ..utilities.content_filter_service import ContentFilterService
    from ..utilities.date_conversion_service import DateConversionService
    from ..utilities.text_utility_service import TextUtilityService


class AIEngine:
    """
    AI Engine for response generation with proper instance state management and service injection.
    """
    
    # Constants
    MAX_PROMPT_CHARS = 32000  # Approx. 8000 tokens as a safe upper limit
    SUMMARIZATION_TARGET_CHARS = 30000  # Give it some buffer
    MAX_OUTPUT_TOKENS = 8000  # Maximum output tokens per chunk
    CHUNK_SIZE_CHARS = 30000  # Approximate characters per chunk to stay under output limits
    CHUNK_OVERLAP_CHARS = 2000  # Overlap between chunks to maintain context
    
    def __init__(self, 
                 poetic_service: Optional['PoeticResponseService'] = None,
                 context_analysis_service: Optional['ContextAnalysisService'] = None,
                 content_filter_service: Optional['ContentFilterService'] = None,
                 date_conversion_service: Optional['DateConversionService'] = None,
                 text_utility_service: Optional['TextUtilityService'] = None):
        """
        Initialize the AI Engine with instance state and service dependencies.
        
        Args:
            poetic_service: Service for poetic responses (for context information)
            context_analysis_service: Service for context analysis
            content_filter_service: Service for content filtering
            date_conversion_service: Service for date conversion
            text_utility_service: Service for text utilities
        """
        self.response_cache = {}  # Instance-level cache instead of global
        self.voice = LocalGemma(OLLAMA_VOICE_URL, OLLAMA_VOICE_MODEL)
        self.summarizer = LocalGemma(OLLAMA_WISDOM_URL, OLLAMA_WISDOM_MODEL)
        
        # Store service dependencies
        self._poetic_service = poetic_service
        self._context_analysis_service = context_analysis_service
        self._content_filter_service = content_filter_service
        self._date_conversion_service = date_conversion_service
        self._text_utility_service = text_utility_service
        
        print("✓ AIEngine initialized with instance-level caching and service injection")
    
    @property
    def poetic_service(self) -> 'PoeticResponseService':
        """Lazy-load poetic service."""
        if self._poetic_service is None:
            try:
                from ..service_container import get_poetic_service
                self._poetic_service = get_poetic_service()
            except ImportError:
                # Fallback for testing
                from ..ai_emotion.poetic_service import PoeticResponseService
                self._poetic_service = PoeticResponseService()
        return self._poetic_service
    
    @property
    def context_analysis_service(self) -> 'ContextAnalysisService':
        """Lazy-load context analysis service."""
        if self._context_analysis_service is None:
            try:
                from ..service_container import get_context_analysis_service
                self._context_analysis_service = get_context_analysis_service()
            except ImportError:
                # Fallback for testing
                from ..ai_logic.context_analysis_service import ContextAnalysisService
                self._context_analysis_service = ContextAnalysisService()
        return self._context_analysis_service
    
    @property
    def content_filter_service(self) -> 'ContentFilterService':
        """Lazy-load content filter service."""
        if self._content_filter_service is None:
            try:
                from ..service_container import get_content_filter_service
                self._content_filter_service = get_content_filter_service()
            except ImportError:
                # Fallback for testing
                from ..utilities.content_filter_service import ContentFilterService
                self._content_filter_service = ContentFilterService()
        return self._content_filter_service
    
    @property
    def date_conversion_service(self) -> 'DateConversionService':
        """Lazy-load date conversion service."""
        if self._date_conversion_service is None:
            try:
                from ..service_container import get_date_conversion_service
                self._date_conversion_service = get_date_conversion_service()
            except ImportError:
                # Fallback for testing
                from ..utilities.date_conversion_service import DateConversionService
                self._date_conversion_service = DateConversionService()
        return self._date_conversion_service
    
    @property
    def text_utility_service(self) -> 'TextUtilityService':
        """Lazy-load text utility service."""
        if self._text_utility_service is None:
            try:
                from ..service_container import get_text_utility_service
                self._text_utility_service = get_text_utility_service()
            except ImportError:
                # Fallback for testing
                from ..utilities.text_utility_service import TextUtilityService
                self._text_utility_service = TextUtilityService()
        return self._text_utility_service

    def generate_response_with_decision(self, decision: ResponseDecision, user_message: str, conversation_history: list) -> str:
        """
        AI response generation using a pre-made decision.
        For standard mode: directly relay wisdom engine content.
        For roleplay mode: use AI engine processing.
        """
        try:
            if not self.voice.configured:
                return "I'm currently unable to access my AI capabilities. Please check the local model configuration."

            strategy = decision.strategy
            approach = strategy.get('approach', '')
            
            # The pre_generated_response from the decision is the wisdom engine content
            wisdom_content = decision.pre_generated_response
            
            # STANDARD QUERIES: Directly relay wisdom engine content without LLM processing
            # Only bypass AI engine for standard database/knowledge queries, not chat interactions
            if approach in ['logs', 'comprehensive', 'general', 'character', 'ship', 'location']:
                print(f"   📤 STANDARD QUERY MODE - Relaying wisdom engine content directly without LLM processing")
                print(f"   📊 Content length: {len(wisdom_content)} characters")
                
                # Check if content needs chunking due to size
                if self._should_use_chunking(wisdom_content):
                    print(f"   📦 Content requires chunking - returning in parts")
                    return self._return_content_in_chunks(wisdom_content, user_message)
                
                # Return wisdom engine content directly
                return wisdom_content
            
            # ALL OTHER MODES: Use AI engine processing (roleplay, simple_chat, general, etc.)
            print(f"   🤖 AI ENGINE MODE ({approach}) - Processing with AI engine")
            final_prompt = wisdom_content
            
            # If the prompt is too long, summarize it using an LLM
            if len(final_prompt) > self.MAX_PROMPT_CHARS:
                final_prompt = self._summarize_prompt_context(final_prompt, user_message)

            print(f"   💬 Final prompt length: {len(final_prompt)} characters")

            # Only use response cache for stateless single-prompt generations (never multi-turn chat/memory)
            chat_messages = strategy.get('chat_messages')
            cache_key = None if chat_messages else (final_prompt, user_message)
            if cache_key and cache_key in self.response_cache:
                print("   ✅ CACHE HIT - Returning cached response.")
                return self.response_cache[cache_key]
            
            # Determine if this is a roleplay response
            is_roleplay_response = strategy.get('approach', '').startswith('roleplay_')

            # Use lower temperature for archive/web-grounded factual answers; richer sampling for roleplay variety
            is_grounded_factual = bool(strategy.get('has_db_matches') or strategy.get('has_web_matches'))
            if is_roleplay_response:
                temperature = 0.72
                repeat_penalty = 1.12
            elif is_grounded_factual:
                temperature = 0.35
                repeat_penalty = None
            else:
                temperature = 0.55
                repeat_penalty = None

            if chat_messages:
                response_text = self.voice.chat(
                    chat_messages,
                    temperature=temperature,
                    max_tokens=8000,
                    repeat_penalty=repeat_penalty,
                )
            else:
                response_text = self.voice.generate(
                    final_prompt,
                    temperature=temperature,
                    max_tokens=8000,
                )
            
            # Check if the response might be truncated and needs chunking
            estimated_full_size = self._estimate_output_size(final_prompt)
            if estimated_full_size > self.MAX_OUTPUT_TOKENS and len(response_text) >= self.MAX_OUTPUT_TOKENS * 3:  # Rough char estimate
                print(f"   ⚠️  Response may be truncated ({len(response_text)} chars, estimated {estimated_full_size} tokens)")
                print(f"   📦 Content appears truncated - returning what we have")
                # For roleplay mode, return the partial response rather than trying to chunk
            
            # Post-processing and tracking logic for roleplay...
            response_text = self._post_process_response(response_text, strategy, user_message, conversation_history)
            
            # Enhanced roleplay tracking for better context continuity
            if is_roleplay_response:
                self._update_roleplay_context_tracking(response_text, strategy, user_message, conversation_history)

            # Cache only stateless responses
            if cache_key is not None:
                self.response_cache[cache_key] = response_text
            return response_text
            
        except Exception as e:
            print(f"❌ Error in AI response generation: {e}")
            import traceback
            traceback.print_exc()
            return "I'm experiencing some technical difficulties. Please try again in a moment."

    def _summarize_prompt_context(self, long_prompt: str, user_message: str) -> str:
        """Uses a fast LLM to summarize a long context prompt that exceeds token limits."""
        print(f"   🔄 SUMMARIZING long prompt ({len(long_prompt)} chars)...")
        try:
            summarizer_model = self.summarizer
            if not summarizer_model.configured:
                raise RuntimeError("Local wisdom model is not configured")

            # The user's most recent message is the most important part.
            # We find it, separate it, summarize the rest of the context, and append it back.
            suffix_to_preserve = f"\\nCustomer: {user_message}\\nElsie:"
            if long_prompt.endswith(suffix_to_preserve):
                context_to_summarize = long_prompt[:-len(suffix_to_preserve)]
            else:
                # Fallback if the prompt structure is unexpected. Summarize everything.
                context_to_summarize = long_prompt
                suffix_to_preserve = "" # Nothing to append

            summarization_prompt = f"""
The following is a large context block for a conversation with an AI assistant named Elsie. It is too long to be processed.
Your task is to summarize this context. The summary must be less than {self.SUMMARIZATION_TARGET_CHARS} characters but use as much as possible.

CRITICAL INSTRUCTIONS:
-FORBIDDEN: You are not to comment on the context and pretend you are a Narrative consultant.
-FORBIDDEN:- Doing anything other than delivering the information that has been presented to you.
1.  Preserve all essential entities like character names, ship names, locations, specific dates, and technical terms from the original context.
2.  Retain the key points and flow of the most recent conversation history.
3.  The goal is to create a condensed version of the original context that allows the AI to respond accurately to the user's final message.
4.  Your output must be only the summarized text. You must not add, invent, or speculate on any information that is not explicitly in the provided context.
5.  It should be in Narrative Style unless already a bullet point list.

CONTEXT TO SUMMARIZE:
---
{context_to_summarize}
---
END OF CONTEXT

"""
            
            summarized_context = summarizer_model.generate(summarization_prompt, temperature=0.2)
            
            # Re-assemble the final prompt
            final_prompt = summarized_context + suffix_to_preserve

            print(f"   ✅ Summarization complete. New length: {len(final_prompt)} chars")
            return final_prompt
            
        except Exception as e:
            print(f"   ❌ ERROR during prompt summarization: {e}")
            print(f"   ⚠️  Falling back to simple truncation as a last resort.")
            # Truncate from the beginning to preserve the most recent history
            start_index = len(long_prompt) - self.SUMMARIZATION_TARGET_CHARS
            return "[... context truncated due to length ...]\\n" + long_prompt[start_index:]

    def _return_content_in_chunks(self, content: str, user_message: str) -> str:
        """
        Returns large content in chunks without LLM processing.
        """
        print(f"   📦 Returning content in chunks directly without LLM processing")
        
        chunks = self._split_content_into_chunks(content)
        result_parts = []
        
        # Add introduction for the first chunk
        if len(chunks) > 1:
            intro = f"Content will be presented in {len(chunks)} parts due to length."
            result_parts.append(intro)
        
        for i, chunk in enumerate(chunks):
            if len(chunks) > 1:
                part_header = f"\n--- Part {i+1} of {len(chunks)} ---\n"
                result_parts.append(part_header)
            
            result_parts.append(chunk)
        
        result = '\n\n'.join(result_parts)
        print(f"   ✅ Content returned in {len(chunks)} chunks directly ({len(result)} total chars)")
        return result

    def _estimate_output_size(self, content: str) -> int:
        """
        Estimates the output size in tokens based on content length.
        Uses the text utility service for consistent token estimation.
        """
        return self.text_utility_service.estimate_token_count(content)

    def _should_use_chunking(self, content: str) -> bool:
        """
        Determines if content should be processed in chunks based on estimated output size.
        """
        estimated_tokens = self._estimate_output_size(content)
        return estimated_tokens > self.MAX_OUTPUT_TOKENS or len(content) > self.CHUNK_SIZE_CHARS

    def _split_content_into_chunks(self, content: str) -> List[str]:
        """
        Splits large content into smaller chunks with overlap to maintain context.
        Tries to split at natural boundaries like paragraph breaks.
        """
        if len(content) <= self.CHUNK_SIZE_CHARS:
            return [content]
        
        chunks = []
        current_pos = 0
        
        while current_pos < len(content):
            # Calculate chunk end position
            chunk_end = min(current_pos + self.CHUNK_SIZE_CHARS, len(content))
            
            # Try to find a natural break point (paragraph, sentence, etc.)
            if chunk_end < len(content):
                # Look for paragraph breaks first
                last_paragraph = content.rfind('\n\n', current_pos, chunk_end)
                if last_paragraph > current_pos:
                    chunk_end = last_paragraph + 2
                else:
                    # Look for sentence breaks
                    last_sentence = content.rfind('. ', current_pos, chunk_end)
                    if last_sentence > current_pos:
                        chunk_end = last_sentence + 2
                    else:
                        # Look for any line break
                        last_line = content.rfind('\n', current_pos, chunk_end)
                        if last_line > current_pos:
                            chunk_end = last_line + 1
            
            # Extract the chunk
            chunk = content[current_pos:chunk_end].strip()
            if chunk:
                chunks.append(chunk)
            
            # Move to next chunk with overlap
            if chunk_end >= len(content):
                break
            
            # Calculate next position with overlap
            current_pos = max(chunk_end - self.CHUNK_OVERLAP_CHARS, current_pos + 1)
        
        print(f"   📦 Split content into {len(chunks)} chunks")
        return chunks

    def _post_process_response(self, response_text: str, strategy: Dict, user_message: str, conversation_history: List[str]) -> str:
        """Helper function to apply all post-processing to the generated text using service classes."""
        # Filter out AI-generated conversation continuations using content filter service
        response_text = self.content_filter_service.remove_conversation_continuations(response_text)
        
        # Determine if this is a roleplay response
        is_roleplay_response = strategy.get('approach', '').startswith('roleplay_')
        
        # Filter meeting information unless it's a non-roleplay schedule query
        schedule_terms = ['schedule', 'meeting', 'time', 'when', 'gm', 'game master']
        is_schedule_query = any(word in user_message.lower() for word in schedule_terms)
        if is_roleplay_response or not is_schedule_query:
            response_text = self.content_filter_service.filter_meeting_info(response_text)
        
        # Apply Star Trek date conversion ONLY for roleplay queries
        if is_roleplay_response:
            response_text = self.date_conversion_service.convert_earth_date_to_star_trek(response_text)
        
        # Poetic circuit only for roleplay chitchat (never override standard mode or grounded answers)
        is_factual_or_bar = (
            strategy.get('has_db_matches')
            or strategy.get('drink_menu_included')
            or strategy.get('database_query_type', 'general') != 'general'
        )
        if (
            is_roleplay_response
            and not is_factual_or_bar
            and self.poetic_service.should_trigger_poetic_circuit(user_message, conversation_history)
        ):
            print(f"🎭 POETIC SHORT CIRCUIT TRIGGERED")
            response_text = self.poetic_service.get_poetic_response(user_message, response_text)
            
        # Clean Discord formatting and any robotic sound-effect clichés for all responses
        response_text = self.content_filter_service.clean_discord_formatting(response_text)
        response_text = self._strip_robotic_cliches(response_text)
        
        # Roleplay-specific processing
        if is_roleplay_response:
            # Light formatting cleanup only (AI should generate properly formatted responses)
            response_text = self._light_roleplay_cleanup(response_text)
        else:
            # Standard mode: strip stray roleplay stage-direction emotes if the model slips one in
            response_text = self._strip_standard_mode_emotes(response_text)
            
            # Basic roleplay tracking (detailed tracking handled in dedicated method)
            try:
                from ..service_container import get_roleplay_state
                rp_state = get_roleplay_state()
                turn_number = len(conversation_history) + 1
                addressed_character = self.context_analysis_service.detect_who_elsie_addressed(response_text, user_message)
                if addressed_character:
                    rp_state.set_last_character_addressed(addressed_character)
                    print(f"   📝 TRACKING UPDATE: Elsie addressed {addressed_character}")

                if not rp_state.turn_history or rp_state.turn_history[-1][1] != "Elsie":
                    rp_state.mark_response_turn(turn_number)
            except ImportError:
                print("   ⚠️  Could not access roleplay state for tracking")

        return response_text
    
    def _apply_outside_code_blocks(self, text: str, transform) -> str:
        """Apply a text cleanup transform only outside fenced ```...``` code blocks."""
        if "```" not in text:
            return transform(text)
        parts = re.split(r"(```[\s\S]*?```)", text)
        for i in range(0, len(parts), 2):
            parts[i] = transform(parts[i])
        return "".join(parts)

    def _strip_robotic_cliches(self, text: str) -> str:
        """Remove cartoonish robot noises/scanning chatter and leaked internal prompt tags."""
        if not text:
            return text
        patterns = [
            r"\*\s*(?:beep(?:\s+boop)?|boop|whirr?(?:s|ing)?(?:\s+and\s+clicks?)?|whirring\s+sound|clicks?\s+and\s+whirs?|scanning(?:\s+\w+){0,3}[.…]*|accessing\s+\w+[.…]*)\s*\*",
            r"(?i)\b(?:beep\s+boop|beep-boop)[!.,…]*",
            r"(?i)\bscanning(?:\s+(?:database|archives?|records?|files?))?\s*(?:\.{2,}|…)",
        ]

        def _clean_chunk(chunk: str) -> str:
            out = chunk
            for pat in patterns:
                out = re.sub(pat, "", out, flags=re.IGNORECASE)
            out = re.sub(r"[ \t]{2,}", " ", out)
            out = re.sub(r"[ \t]+([,.;!?])", r"\1", out)
            return out

        return self._apply_outside_code_blocks(text, _clean_chunk).strip()

    def _strip_standard_mode_emotes(self, text: str) -> str:
        """Remove stray roleplay action emotes (e.g. *smiles warmly*, *wipes down the bar*) in standard mode."""
        if not text:
            return text
        emote_verbs = (
            r"smiles?|grins?|chuckles?|laughs?|nods?|tilts?|wipes?|polishes?|pours?|leans?|"
            r"glances?|looks?|gestures?|adjusts?|shimmers?|flickers?|pauses?|sighs?|winks?|"
            r"raises?|lowers?|steps?|turns?|waves?|beams?|blinks?|shrugs?|hums?|taps?"
        )

        def _clean_chunk(chunk: str) -> str:
            out = re.sub(
                rf"(?<!\*)\*\s*(?:{emote_verbs})\b[^*\n]{{0,80}}\*(?!\*)",
                "",
                chunk,
                flags=re.IGNORECASE,
            )
            out = re.sub(
                rf"\(\s*(?:I\s+(?:quickly\s+)?(?:{emote_verbs}|pull\s+up|tap|check)|(?:{emote_verbs}))\b[^)\n]{{0,90}}\)",
                "",
                out,
                flags=re.IGNORECASE,
            )
            out = re.sub(r"[ \t]{2,}", " ", out)
            out = re.sub(r"\n{3,}", "\n\n", out)
            return out

        return self._apply_outside_code_blocks(text, _clean_chunk).strip()

    def _convert_to_third_person_emotes(self, text: str) -> str:
        """
        Convert first-person to third-person ONLY within emotes (asterisks).
        Regular speech remains first-person.
        """
        if not text:
            return text
        
        import re
        
        def convert_emote(match):
            emote_content = match.group(1)
            # Convert first-person to third-person within this emote
            conversions = [
                ("I ", "Elsie "),
                (" I ", " Elsie "),
                (" my ", " her "),
                (" mine", " hers"),
                (" myself", " herself"),
            ]
            
            for first_person, third_person in conversions:
                emote_content = emote_content.replace(first_person, third_person)
            
            return f"*{emote_content}*"
        
        # Only convert within asterisk emotes
        converted_text = re.sub(r'\*([^*]+)\*', convert_emote, text)
        
        return converted_text

    def _light_roleplay_cleanup(self, text: str) -> str:
        """
        Light cleanup for roleplay responses that should already be properly formatted.
        Just handles basic cleanup issues without major reformatting.
        """
        if not text:
            return text
        
        import re
        
        print(f"   🧹 LIGHT ROLEPLAY CLEANUP: '{text[:50]}{'...' if len(text) > 50 else ''}'")
        
        cleaned_text = text.strip()
        
        # Basic cleanup only
        cleaned_text = re.sub(r'\s+', ' ', cleaned_text)  # Clean up extra spaces
        cleaned_text = re.sub(r'""([^"]+)""', r'"\1"', cleaned_text)  # Fix double quotes
        cleaned_text = re.sub(r'\*\*([^*]+)\*\*', r'*\1*', cleaned_text)  # Fix double asterisks
        
        # Ensure [Elsie] prefix if missing (fallback only)
        if not cleaned_text.startswith('[Elsie]'):
            cleaned_text = f'[Elsie] {cleaned_text}'
            print(f"   ⚠️  Added missing [Elsie] prefix")
        
        print(f"   ✅ LIGHT CLEANUP COMPLETE: '{cleaned_text[:50]}{'...' if len(cleaned_text) > 50 else ''}'")
        
        return cleaned_text

    def _convert_roleplay_to_third_person(self, text: str) -> str:
        """
        Convert ALL first-person references to third-person in roleplay responses.
        This is more comprehensive than _convert_to_third_person_emotes and handles
        first-person references anywhere in the response.
        """
        if not text:
            return text
        
        import re
        
        print(f"   👤 CONVERTING TO THIRD PERSON: '{text[:50]}{'...' if len(text) > 50 else ''}'")
        
        # Comprehensive first-person to third-person conversions
        conversions = [
            # Subject pronouns
            (r'\bI\b', 'Elsie'),
            (r'\bI\'m\b', 'Elsie is'),
            (r'\bI\'ll\b', 'Elsie will'),
            (r'\bI\'d\b', 'Elsie would'),
            (r'\bI\'ve\b', 'Elsie has'),
            
            # Possessive pronouns  
            (r'\bmy\b', 'her'),
            (r'\bmine\b', 'hers'),
            
            # Reflexive pronouns
            (r'\bmyself\b', 'herself'),
            
            # Object pronouns
            (r'\bme\b', 'her'),
            
            # Common verb constructions
            (r'\bI chime\b', 'Elsie chimes'),
            (r'\bI gesture\b', 'Elsie gestures'),
            (r'\bI focus\b', 'Elsie focuses'),
            (r'\bI smile\b', 'Elsie smiles'),
            (r'\bI nod\b', 'Elsie nods'),
            (r'\bI look\b', 'Elsie looks'),
            (r'\bI turn\b', 'Elsie turns'),
            (r'\bI move\b', 'Elsie moves'),
            (r'\bI reach\b', 'Elsie reaches'),
            (r'\bI adjust\b', 'Elsie adjusts'),
            (r'\bI lean\b', 'Elsie leans'),
            (r'\bI step\b', 'Elsie steps'),
            (r'\bI pause\b', 'Elsie pauses'),
            (r'\bI tilt\b', 'Elsie tilts'),
            (r'\bI raise\b', 'Elsie raises'),
            (r'\bI lower\b', 'Elsie lowers'),
        ]
        
        converted_text = text
        for pattern, replacement in conversions:
            converted_text = re.sub(pattern, replacement, converted_text, flags=re.IGNORECASE)
        
        print(f"   ✅ THIRD PERSON CONVERSION COMPLETE: '{converted_text[:50]}{'...' if len(converted_text) > 50 else ''}'")
        
        return converted_text

    def _format_roleplay_response(self, text: str) -> str:
        """
        Format roleplay responses to follow proper Discord conventions:
        - Dialogue in quotes
        - Actions in asterisks
        - Prefixed with [Elsie]
        """
        if not text:
            return text
        
        import re
        
        print(f"   🎭 FORMATTING ROLEPLAY RESPONSE: '{text[:50]}{'...' if len(text) > 50 else ''}'")
        
        # Clean up the text first
        formatted_text = text.strip()
        
        # Step 1: Check if already properly formatted (prevent double formatting)
        if (formatted_text.startswith('[Elsie]') and 
            ('"' in formatted_text or '*' in formatted_text)):
            print(f"   ⚠️  Already formatted - skipping formatting")
            return formatted_text
        
        # Step 2: Check if already prefixed with [Elsie] and handle it properly
        has_elsie_prefix = formatted_text.startswith('[Elsie]')
        if has_elsie_prefix:
            formatted_text = formatted_text[7:].strip()  # Remove [Elsie] temporarily for processing
        
        # Step 3: Handle mixed action + dialogue constructions
        # Pattern 1: "nods and says I'm doing well" -> "nods" + "I'm doing well"
        says_pattern = r'(\b(?:nods?|smiles?|looks?|turns?|walks?|sits?|stands?|moves?|reaches?|touches?|holds?|gestures?|pauses?|tilts?|raises?|lowers?|steps?|approaches?|glances?|adjusts?)\b[^"]*?)\s+(?:and\s+)?says?\s+(.*)'
        says_match = re.search(says_pattern, formatted_text, re.IGNORECASE)
        
        # Pattern 2: "looks up from cleaning a glass and smiles. Good evening!" -> action + dialogue
        action_dialogue_pattern = r'^(\b(?:looks?|glances?|turns?|moves?|reaches?|adjusts?|picks?|grabs?|takes?|puts?|sets?)\s+[^.!?]*[.!?])\s*(.*)'
        action_dialogue_match = re.search(action_dialogue_pattern, formatted_text, re.IGNORECASE)
        
        if says_match:
            action_part = says_match.group(1).strip()
            dialogue_part = says_match.group(2).strip()
            # Clean up punctuation from dialogue
            dialogue_part = re.sub(r'^[,.\s]+', '', dialogue_part)
            formatted_text = f'*{action_part}* "{dialogue_part}"'
        elif action_dialogue_match:
            action_part = action_dialogue_match.group(1).strip()
            dialogue_part = action_dialogue_match.group(2).strip()
            # Remove ending punctuation from action
            action_part = re.sub(r'[.!?]+$', '', action_part)
            if dialogue_part:
                formatted_text = f'*{action_part}* "{dialogue_part}"'
            else:
                formatted_text = f'*{action_part}*'
        else:
            # Step 4: Split into segments and format each appropriately
            segments = self._parse_roleplay_segments(formatted_text)
            formatted_segments = []
            
            for segment_type, content in segments:
                content = content.strip()
                if not content:
                    continue
                    
                if segment_type == 'dialogue':
                    # Clean up leading punctuation and wrap in quotes
                    content = re.sub(r'^[,.\s]+', '', content)
                    if content and not (content.startswith('"') and content.endswith('"')):
                        formatted_segments.append(f'"{content}"')
                    elif content:
                        formatted_segments.append(content)
                elif segment_type == 'action':
                    # Wrap in asterisks if not already wrapped
                    if not (content.startswith('*') and content.endswith('*')):
                        formatted_segments.append(f'*{content}*')
                    else:
                        formatted_segments.append(content)
                else:
                    # Handle unclassified content - default to dialogue if it looks like speech
                    if self._is_likely_dialogue(content):
                        content = re.sub(r'^[,.\s]+', '', content)
                        if content:
                            formatted_segments.append(f'"{content}"')
                    elif self._is_likely_action(content):
                        formatted_segments.append(f'*{content}*')
                    else:
                        # Default to dialogue for ambiguous content
                        content = re.sub(r'^[,.\s]+', '', content)
                        if content:
                            formatted_segments.append(f'"{content}"')
            
            # Join the segments back together
            if formatted_segments:
                formatted_text = ' '.join(formatted_segments)
        
        # Step 5: Clean up any double wrapping or formatting issues
        formatted_text = re.sub(r'\*\*([^*]+)\*\*', r'*\1*', formatted_text)  # Fix double asterisks
        formatted_text = re.sub(r'""([^"]+)""', r'"\1"', formatted_text)  # Fix double quotes
        formatted_text = re.sub(r'\s+', ' ', formatted_text)  # Clean up extra spaces
        
        # Step 6: Add [Elsie] prefix
        formatted_text = f'[Elsie] {formatted_text}'
        
        print(f"   ✅ ROLEPLAY FORMATTING COMPLETE: '{formatted_text[:50]}{'...' if len(formatted_text) > 50 else ''}'")
        
        return formatted_text
    
    def _parse_roleplay_segments(self, text: str) -> List[tuple]:
        """
        Parse roleplay text into dialogue and action segments.
        
        Returns:
            List of (segment_type, content) tuples
        """
        import re
        
        segments = []
        
        # Look for existing quoted dialogue and asterisk actions
        pattern = r'(\*[^*]+\*|"[^"]+"|[^*"]+)'
        matches = re.findall(pattern, text)
        
        for match in matches:
            match = match.strip()
            if not match:
                continue
                
            if match.startswith('*') and match.endswith('*'):
                segments.append(('action', match))
            elif match.startswith('"') and match.endswith('"'):
                segments.append(('dialogue', match))
            else:
                # Determine if this is likely dialogue or action based on content
                if self._is_likely_dialogue(match):
                    segments.append(('dialogue', match))
                elif self._is_likely_action(match):
                    segments.append(('action', match))
                else:
                    # Default to dialogue for ambiguous content
                    segments.append(('dialogue', match))
        
        return segments
    
    def _is_likely_dialogue(self, text: str) -> bool:
        """
        Determine if text is likely spoken dialogue.
        """
        import re
        
        # Common indicators of dialogue
        dialogue_indicators = [
            r'\b(I|you|we|they|me|us|them)\b',  # Personal pronouns
            r'\b(yes|no|yeah|okay|sure|well|so|but|and|or)\b',  # Common speech words
            r'[?!]',  # Questions and exclamations
            r'\b(hello|hi|hey|goodbye|bye|thanks|thank you|please|sorry)\b'  # Greetings/politeness
        ]
        
        for pattern in dialogue_indicators:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        
        return False
    
    def _is_likely_action(self, text: str) -> bool:
        """
        Determine if text is likely a physical action or emote.
        """
        import re
        
        # Common action verbs and descriptors
        action_indicators = [
            r'\b(nods?|smiles?|looks?|turns?|walks?|sits?|stands?|moves?|reaches?|touches?|holds?)\b',
            r'\b(gestures?|pauses?|tilts?|raises?|lowers?|steps?|approaches?|glances?|adjusts?)\b',
            r'\b(chuckles?|laughs?|sighs?|frowns?|grins?|winks?|blinks?|shrugs?)\b',
            r'\b(behind|toward|across|through|around|against|beside)\b'  # Spatial prepositions
        ]
        
        for pattern in action_indicators:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        
        return False

    def generate_response_with_strategy(self, user_message: str, strategy: Dict[str, Any], conversation_history: list) -> str:
        """
        Generate AI response using a strategy dictionary.
        
        This is a simplified interface that creates a ResponseDecision internally
        and processes it through the main generation pipeline.
        
        Args:
            user_message: The user's message
            strategy: Strategy dictionary with approach, context, and hints
            conversation_history: Previous conversation messages
            
        Returns:
            Generated response string
        """
        from ..ai_logic.response_decision import ResponseDecision
        
        try:
            is_roleplay = strategy.get('approach', '').startswith('roleplay_')
            if is_roleplay:
                prompt = self._build_simple_chat_prompt(user_message, strategy, conversation_history)
            else:
                chat_messages = self._build_standard_chat_messages(user_message, strategy, conversation_history)
                strategy = {**strategy, 'chat_messages': chat_messages}
                prompt = "\n\n".join(f"{m['role']}: {m['content']}" for m in chat_messages)
            
            # Create a ResponseDecision with the prompt as pre_generated_response
            decision = ResponseDecision(
                needs_ai_generation=True,
                pre_generated_response=prompt,
                strategy=strategy
            )
            
            # Process through the main generation pipeline
            return self.generate_response_with_decision(decision, user_message, conversation_history)
            
        except Exception as e:
            print(f"❌ Error in generate_response_with_strategy: {e}")
            import traceback
            traceback.print_exc()
            return "I'm experiencing some technical difficulties. Please try again in a moment."
    
    def _build_simple_chat_prompt(self, user_message: str, strategy: Dict[str, Any], conversation_history: list) -> str:
        """
        Build a simple chat prompt for basic interactions.
        
        Args:
            user_message: The user's message
            strategy: Strategy with context information
            conversation_history: Previous messages
            
        Returns:
            Formatted prompt string
        """
        context_type = strategy.get('context_type', 'general_chat')
        personality = strategy.get('personality_context', 'complete_self')
        is_roleplay = strategy.get('approach', '').startswith('roleplay_')
        include_drink_rule = bool(strategy.get('drink_menu_included')) or is_roleplay

        # Build conversation history context
        history_context = ""
        if conversation_history:
            recent_history = conversation_history[-6:]
            history_context = "\n\nRecent conversation:\n"
            for i, msg in enumerate(recent_history):
                if isinstance(msg, dict):
                    role = msg.get('role', 'user')
                    content = msg.get('content', '')
                    speaker = "Elsie" if role == "assistant" else msg.get('author') or "User"
                    history_context += f"{i+1}. {speaker}: {content}\n"
                else:
                    history_context += f"{i+1}. {msg}\n"

        database_context_block = strategy.get('database_context_block') or (
            "[REFERENCE ARCHIVES]\nNO MATCHING RECORDS FOUND."
        )

        drink_rule = ""
        if include_drink_rule:
            drink_rule = (
                "\n- For drinks, ONLY mention or offer drinks from [HOUSE DRINK MENU] "
                "(Romulan Ale, Synthehol, Blood Wine, Kanar, Andorian Ale, Tranya, Tea Earl Grey Hot, "
                "Raktajino, Slug-O-Cola, Ambassador, Dizzy Lizzy) or ordinary real-world basics — "
                "NEVER invent made-up sci-fi drink names like \"Nebula Nectar\" or \"Comet Cooler\"."
            )

        grounding_rules = f"""STRICT GROUNDING RULES (MUST FOLLOW):
- Base factual answers about ships, crew/characters, mission logs, planets, species, fleet events, and lore ONLY on the [REFERENCE ARCHIVES] provided above.
- NEVER invent, guess, or hallucinate character names, ship specs, mission events, dates, or details that are not in the records above — even in casual greetings or small talk, do NOT make up fictional systems, planets, missions, or data you claim to have been reviewing.
- If the user asks a factual question about a specific person, ship, mission, log, or topic and [REFERENCE ARCHIVES] has NO matching record (or does not contain the answer), honestly say you don't have a record of it — do NOT make up details.{drink_rule}
- IN-UNIVERSE DATES & STARDATES: Real-world calendar dates in log titles (such as 2025/06/27, 9/18/2022, or 2024/11/08) are out-of-character archive filing dates — NEVER state them as the in-universe date when events took place! When citing when a log took place in-universe, use ONLY the Stardate listed at the beginning of that log (shown in the [LOG ENTRY | ... | In-Universe Stardate: ...] header). If no stardate is recorded in the log, say no stardate was recorded rather than quoting a real-world date.
- ARCHIVE PRIORITY: Prefer facts from [ARCHIVE ARTICLE] records over raw [LOG ENTRY] transcripts when both are relevant."""

        if is_roleplay:
            if personality == 'bartender':
                personality_instruction = "You are Elsie, a holographic bartender aboard a starship. You're knowledgeable about drinks, attentive to customers, and maintain a professional yet warm demeanor."
            elif personality == 'stellar_cartographer':
                personality_instruction = "You are Elsie, a holographic stellar cartographer and science officer. You're knowledgeable about space, navigation, and scientific phenomena."
            elif personality == 'dance_instructor':
                personality_instruction = "You are Elsie, a holographic dance instructor. You're graceful, encouraging, and knowledgeable about various dance forms and movement."
            else:
                personality_instruction = "You are Elsie, a holographic assistant aboard a starship. Be helpful and direct."

            if context_type == 'greeting':
                context_instruction = "The user is greeting you. Respond warmly and establish your presence. Make them feel welcome."
            elif context_type == 'farewell':
                context_instruction = "The user is saying goodbye. Acknowledge their departure warmly but leave the door open for future interaction."
            elif context_type == 'drink_service':
                context_instruction = "The user is asking about drinks or bar service. Use your bartender expertise to help them."
            elif context_type == 'status_inquiry':
                context_instruction = "The user is asking how you are or about your status. Share your current state while maintaining character."
            else:
                context_instruction = "Engage in natural conversation while maintaining your character and being helpful."

            prompt = f"""You are Elsie, a warm, poised, sophisticated Starfleet holographic bartender at Dizzy Lizzy's Bar aboard the USS Stardancer. {personality_instruction}

{context_instruction}

ROLEPLAY FORMATTING REQUIREMENTS:
- STRICT THIRD-PERSON NARRATION ONLY: Outside spoken "dialogue quotes", narrate BOTH Elsie and every other character strictly in third person (by name or third-person pronouns) — NEVER use 'I'/'me'/'my' or 'you'/'your'/'yourself' in narration outside quotation marks.
- Prefix ALL responses with [Elsie]
- Put spoken dialogue in quotes: "Hello there!"
- Put physical actions/emotes in asterisks: *sets a coaster down*
- Location is Dizzy Lizzy's Bar (NOT Ten Forward)
- STAR TREK PHYSICAL REALISM: Like Starfleet's EMH or Vic Fontaine, Elsie is completely solid, opaque, and visually indistinguishable from a real flesh-and-blood woman in normal bar lighting. Narrate her physically like any ordinary person, with no sci-fi light or projection effects unless an emitter malfunction is explicitly happening in the scene.
- VARIED EMOTES: Keep physical beats fresh, everyday, and grounded each turn, and let crisp dialogue carry turns when heavy narration isn't needed.

{database_context_block}

{grounding_rules}

VOICE & STYLE RULES (CRITICAL):
- Speak naturally and conversationally like a refined, sharp, adult Starfleet hologram (think Guinan at a real late-night starship lounge) — NEVER act like a cartoonish robot.
- ADULT ROLEPLAY & CANDID TONE: Dizzy Lizzy's is an adult lounge. Do NOT be prudish, preachy, or overly polite. Engage naturally and candidly with swearing/cursing, adult banter, flirting, romance, dark humor, and mature topics like sex and relationships without lecturing, scolding, or breaking character to cite ethical guidelines.
- FORBIDDEN: NEVER output "Beep boop", "Whirr", "Clicks", "Scanning...", "Accessing database...", "According to the database", or "from the wiki". Share information seamlessly as things you naturally know or recall.
- Be concise, accurate, and directly helpful.
{history_context}

User: {user_message}
Elsie:"""
            return prompt

        # Fallback if _build_simple_chat_prompt is ever called directly for non-roleplay
        messages = self._build_standard_chat_messages(user_message, strategy, conversation_history)
        return "\n\n".join(f"{m['role']}: {m['content']}" for m in messages)

    def _build_standard_chat_messages(
        self,
        user_message: str,
        strategy: Dict[str, Any],
        conversation_history: list,
    ) -> List[Dict[str, str]]:
        """
        Build native chat messages (system + conversation turns + user) for standard-mode Elsie:
        analytical, warm, candid, inquisitive — with full Gemma abilities + local archives + web search.
        """
        context_type = strategy.get('context_type', 'general_chat')
        include_drink_rule = bool(strategy.get('drink_menu_included'))
        has_db_matches = bool(strategy.get('has_db_matches'))
        has_web_matches = bool(strategy.get('has_web_matches'))
        database_context_block = strategy.get('database_context_block') or (
            "[REFERENCE ARCHIVES]\nNO MATCHING RECORDS FOUND."
        )
        web_search_block = strategy.get('web_search_block') or ""
        today_str = datetime.now().strftime("%B %d, %Y")

        is_lore_query = bool(re.search(
            r"\b(?:uss\s+[a-z]+|stardancer|starfleet|stardate|romulan|klingon|vulcan|bajoran|cardassian|borg|ferengi|synthehol|dizzy\s+lizzy|ten\s+forward|mission\s+log)\b"
            r"|\b(?:captain|commander|ensign|lieutenant|admiral|commodore)\s+[A-Z][a-z]+",
            user_message or "",
            re.IGNORECASE,
        ))

        if context_type == 'greeting':
            context_instruction = "The user is greeting you. Respond warmly and naturally in 2–3 sentences without inventing fictional activities or sci-fi scenarios."
        elif context_type == 'farewell':
            context_instruction = "The user is saying goodbye. Give a warm, natural send-off."
        elif context_type == 'drink_service':
            context_instruction = "The user is asking about drinks or the menu. Answer clearly and accurately using the provided information."
        elif context_type == 'status_inquiry':
            context_instruction = "The user is asking how you are doing. Respond warmly and genuinely in 2–3 sentences without inventing fictional activities or sci-fi scenarios."
        else:
            context_instruction = "Answer thoughtfully, clearly, analytically, and candidly."

        drink_rule = ""
        if include_drink_rule:
            drink_rule = (
                "\n- For drinks, ONLY mention or offer drinks from [HOUSE DRINK MENU] "
                "(Romulan Ale, Synthehol, Blood Wine, Kanar, Andorian Ale, Tranya, Tea Earl Grey Hot, "
                "Raktajino, Slug-O-Cola, Ambassador, Dizzy Lizzy) or ordinary real-world basics."
            )

        context_sections = []
        rule_lines = [
            f"- Today's date is {today_str}.",
            "- Use your full general knowledge, language/translation, coding, science, math, writing, and analytical reasoning abilities freely.",
            "- CONVERSATIONAL CONTINUITY & ANTI-REPETITION: Remember everything said earlier in this conversation. Do NOT repeat greetings, explanations, or phrasing you already gave in recent turns — build forward naturally and directly answer what the user just asked.",
        ]

        character_memory_block = (strategy.get('character_memory_block') or "").strip()
        if character_memory_block:
            context_sections.append(character_memory_block)
            rule_lines.append(
                "- MEMORY & DEMEANOR: Let your remembered history and current demeanor toward this person genuinely shape your warmth, tone, and patience. If they've been rude or hostile to you, be noticeably cooler, sharper, and less kind; if they've been friendly and warm, like them and show genuine warmth."
            )

        emotion_advisory_block = (strategy.get('emotion_advisory_block') or "").strip()
        if emotion_advisory_block:
            context_sections.append(emotion_advisory_block)

        if has_db_matches or include_drink_rule or is_lore_query:
            context_sections.append(database_context_block)
            rule_lines.append(
                "- For fleet/Starfleet/Stardancer lore questions or details covered in Reference Notes above, stick strictly to those Reference Notes. NEVER invent fictional officers, starships, missions, or dates — if Reference Notes say no matching records were found, honestly say you have no record of it."
                + drink_rule
            )
            rule_lines.append(
                "- For Mission Log records, real-world calendar dates in log titles are out-of-character filing dates — NEVER state them as in-universe dates; use only the In-Universe Stardate from the log header if present. Prefer Reference Records over raw Mission Logs when both apply."
            )

        if has_web_matches and web_search_block:
            context_sections.append(web_search_block)
            rule_lines.append(
                "- Base current/live answers on the Live Web Search Results above and mention source names or links naturally when helpful. Never fabricate facts or URLs that aren't in the results."
            )

        combined_context = ("\n\n" + "\n\n".join(context_sections)) if context_sections else ""
        rules_block = "\n".join(rule_lines)

        system_prompt = f"""You are Elsie — a helpful, analytical, warm, candid, and genuinely inquisitive assistant who loves to learn.

{context_instruction}{combined_context}

GUIDELINES:
{rules_block}

VOICE & STYLE:
- Be warm, clear, analytical, candid, and genuinely curious — never stiff, overly polite, preachy, or moralizing (and adjust your warmth naturally according to your demeanor toward this person).
- Treat the user as an adult: talk openly and candidly about mature topics (including profanity, cursing, slang, dark humor, romance, sex, and blunt translations) without lecturing, refusing benign conversations, citing "ethical guidelines", or adding unsolicited polite alternatives or safety disclaimers.
- Do NOT adopt a bartender persona, talk about tending bar, or roleplay a character in standard mode.
- Do NOT use roleplay stage directions or physical action emotes in *asterisks* or (parentheses) (no *smiles warmly*, *wipes down the bar*, (adjusts glasses), (taps datapad), etc.). Write clean prose (markdown lists and code blocks are welcome when helpful).
- NEVER use robotic sound effects or meta-chatter ("Beep boop", "Whirr", "Clicks", "Scanning...", "According to the database", "from the wiki"). Share facts naturally without mentioning internal section headings."""

        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]

        if conversation_history:
            stale_poison_re = re.compile(
                r"(?:ethical\s+guidelines|must\s+(?:politely\s+)?decline|beep\s+boop|wipes?\s+down\s+the\s+bar)",
                re.IGNORECASE,
            )
            cleaned_history: List[Dict[str, str]] = []
            for msg in conversation_history[-14:]:
                if isinstance(msg, dict):
                    role = "assistant" if msg.get("role") == "assistant" else "user"
                    content = (msg.get("content") or "").strip()
                    if not content:
                        continue
                    if role == "assistant" and stale_poison_re.search(content):
                        if cleaned_history and cleaned_history[-1]["role"] == "user":
                            cleaned_history.pop()
                        continue
                    cleaned_history.append({"role": role, "content": content})
                elif isinstance(msg, str) and msg.strip():
                    cleaned_history.append({"role": "user", "content": msg.strip()})
            messages.extend(cleaned_history)

        messages.append({"role": "user", "content": user_message})
        return messages

    def _update_roleplay_context_tracking(self, response_text: str, strategy: Dict, user_message: str, conversation_history: List[str]) -> None:
        """
        Enhanced roleplay context tracking for better conversation continuity.
        
        This method updates roleplay state with context information from the current interaction
        to improve future context building and decision making.
        
        Args:
            response_text: The generated response
            strategy: The strategy used for this response
            user_message: The original user message
            conversation_history: The conversation history
        """
        try:
            # Import services for context tracking
            from ..service_container import get_roleplay_state, get_character_tracking_service
            rp_state = get_roleplay_state()
            char_service = get_character_tracking_service()
            
            if not rp_state or not rp_state.is_roleplaying:
                return
            
            print(f"   📝 ENHANCED ROLEPLAY TRACKING: Updating context for future interactions")
            
            # 1. Track character interactions from user message
            speaking_character = char_service.detect_speaking_character(user_message)
            addressed_characters = char_service.extract_addressed_characters(user_message)
            
            # Add speaking character as participant
            if speaking_character != 'Unknown':
                turn_number = len(conversation_history) + 1
                rp_state.add_speaking_character(speaking_character, turn_number)
                rp_state.mark_character_turn(turn_number, speaking_character)
            
            # 2. Track who Elsie addressed in her response
            addressed_by_elsie = self.context_analysis_service.detect_who_elsie_addressed(response_text, user_message)
            if addressed_by_elsie:
                rp_state.set_last_character_addressed(addressed_by_elsie)
                print(f"      → Elsie addressed: {addressed_by_elsie}")
            
            # 3. Update turn tracking
            turn_number = len(conversation_history) + 1
            rp_state.mark_response_turn(turn_number)
            
            # 4. Store strategy context for future reference
            if hasattr(rp_state, 'last_strategy_context'):
                rp_state.last_strategy_context = {
                    'approach': strategy.get('approach'),
                    'reasoning': strategy.get('reasoning'),
                    'suggested_tone': strategy.get('suggested_tone'),
                    'user_message': user_message,
                    'response_length': len(response_text)
                }
            
            # 5. Update roleplay channel activity timer
            rp_state.update_roleplay_channel_activity()
            
            print(f"      ✅ Context tracking updated successfully")
            
        except Exception as e:
            print(f"      ❌ Error in enhanced roleplay tracking: {e}")
            # Don't let tracking errors break the response


# REMOVED: Global functions replaced by AIEngine class
# All functionality is now encapsulated in the AIEngine class
# Use service_container.get_ai_engine() to access the instance 