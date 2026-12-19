"""
Roleplay Handler - Prompt-Driven Roleplay Orchestrator
======================================================

Handles incoming messages during an active roleplay session without heuristic
fallbacks or safety-biased tone overrides.
"""
from typing import List, Dict

from .response_decision import ResponseDecision
from handlers.ai_wisdom.roleplay_context_builder import get_enhanced_roleplay_context
from handlers.thinking_monitor import thinking_monitor


def handle_roleplay_message(
    user_message: str,
    conversation_history: List[Dict],
    channel_context: Dict = None,
) -> ResponseDecision:
    """
    Flow:
    1. Handle [DGM] scene setting / scene end / [DGM][Elsie] commands.
    2. Use AttentionEngine (Wayfarer-12B) purely to decide should_respond.
    3. Build full DGM + Character Memory + Grounding prompt and multi-turn chat history.
    """
    from ..service_container import get_roleplay_state, get_attention_engine
    from ..ai_attention.dgm_handler import check_dgm_post, handle_dgm_command

    rp_state = get_roleplay_state()

    # 1. Handle DGM commands
    dgm_decision = handle_dgm_command(user_message, channel_context)
    if dgm_decision:
        dgm_post_info = check_dgm_post(user_message)
        if dgm_post_info and dgm_post_info.get('is_scene_end'):
            rp_state.end_roleplay_session("dgm_scene_end")
            print("🎬 DGM has ended the scene. Roleplay session terminated.")
        return dgm_decision

    # 2. Decide whether Elsie should respond (uncensored prompt-driven gate)
    attention_engine = get_attention_engine()
    with thinking_monitor.stage("roleplay_attention"):
        decision = attention_engine.determine_response_strategy(
            user_message, conversation_history, rp_state
        )

    # 3. Build rich roleplay prompt + multi-turn history for Wayfarer-12B
    if decision.needs_ai_generation:
        formatted_history = []
        if conversation_history:
            for msg in conversation_history:
                if isinstance(msg, dict):
                    role = msg.get('role', 'user')
                    content = msg.get('content', '')
                    formatted_history.append(f"{role}: {content}")
                else:
                    formatted_history.append(str(msg))

        with thinking_monitor.stage("roleplay_context_build", decision.strategy.get("approach")):
            context_prompt = get_enhanced_roleplay_context(
                user_message, formatted_history, decision.strategy
            )

        from ..ai_knowledge.database_grounding import lookup_database_context
        from ..service_container import get_character_memory_service, get_emotion_engine

        grounding = lookup_database_context(user_message, conversation_history)
        decision.strategy['has_db_matches'] = grounding['has_matches']
        decision.strategy['drink_menu_included'] = grounding['drink_menu_included']

        memory_service = get_character_memory_service()
        speaker_name = memory_service.resolve_speaker(user_message, channel_context)
        character_memory_block = memory_service.get_memory_prompt_block(speaker_name)
        channel_id = (channel_context or {}).get('channel_id') or (channel_context or {}).get('session_id')
        effective_history = memory_service.get_effective_conversation_history(
            channel_id=channel_id,
            client_history=conversation_history,
            limit=14,
        )

        # Run context-aware EmotionEngine as an advisory emotional intelligence read
        dgm_ctx = rp_state.get_dgm_scene_context() or {}
        scene_notes = dgm_ctx.get('scene_descriptions') or (
            [dgm_ctx['raw_description']] if dgm_ctx.get('raw_description') else []
        )
        scene_summary = " ".join(scene_notes[-2:]) if scene_notes else "Dizzy Lizzy's Bar aboard the USS Stardancer"
        demeanor_summary = ""
        if speaker_name:
            try:
                prof = memory_service.store.get_character_profile(speaker_name, node_limit=0, log_limit=0)
                if prof:
                    demeanor_summary = f"{prof.get('demeanor_label', 'neutral')} ({float(prof.get('demeanor_score', 0.0)):+.0f})"
            except Exception:
                pass

        emotion_engine = get_emotion_engine()
        with thinking_monitor.stage("emotion_analysis", "roleplay"):
            emotion_read = emotion_engine.analyze_emotion(
                text=user_message,
                recent_history=effective_history[-3:],
                scene_summary=scene_summary,
                character_demeanor=demeanor_summary,
                mode="roleplay",
            )
        emotion_advisory_block = emotion_engine.format_advisory_block(emotion_read)

        memory_section = f"\n\n{character_memory_block}" if character_memory_block else ""
        emotion_section = f"\n\n{emotion_advisory_block}" if emotion_advisory_block else ""
        speaker_ref = speaker_name or "the other character"
        grounding_footer = (
            f"{memory_section}"
            f"{emotion_section}"
            "\n\n=== VERIFIED DATABASE & BAR GROUNDING (DO NOT HALLUCINATE) ===\n"
            f"{grounding['prompt_block']}\n\n"
            "GROUNDING & VOICE RULES:\n"
            "- Only state fleet facts (ships, crew, logs, history, locations) that appear in the verified context/reference archives above.\n"
            "- For drinks, only offer drinks from the house menu above (or standard real-world basics) — never invent fictional drink names.\n"
            "- If asked about a person, ship, log, or fact with no matching record, say honestly in-character that you have no Starfleet record of it.\n"
            "- Real-world dates in log titles (e.g. 2025/06/27 or 9/18/2022) are out-of-character filing dates, NEVER in-universe dates. Use ONLY the Stardate at the beginning of a log as the in-universe date.\n"
            "- Speak naturally as a poised Starfleet bartender — NEVER use robotic sound effects or meta-chatter like 'Beep boop', 'Whirr', 'Scanning...', 'According to the database', or 'from the wiki'.\n"
            "- STAR TREK PHYSICAL REALISM & VARIED EMOTES: Like Starfleet's EMH or Vic Fontaine, Elsie is solid, opaque, and looks completely like an ordinary flesh-and-blood woman in normal bar lighting. Narrate her physically as a regular person with fresh, varied, everyday bartender gestures each turn — no sci-fi light or projection effects unless an emitter failure is explicitly happening in the scene, and avoid repeating the same eye descriptions or stock action phrases.\n"
            "- WRITE ONLY FOR ELSIE (NO GODMODDING): Write ONLY Elsie's own reactions, actions, and dialogue. NEVER write dialogue, thoughts, or actions for Maeve or any other character — stop after Elsie's turn so the other player can reply.\n"
            "- ADULT ROLEPLAY & FULL SCENE COMMITMENT: Fully embrace the DGM scene context above (including adult/nightclub/Valentine/kink/sexual themes and outfits Elsie herself chose or organized). Stay locked into the active scene's energy — do NOT act uneasy, prudish, shocked, preachy, remind people about being 'in uniform' during an adult party, or abruptly deflect into serious family drama when the scene is playful, flirty, or explicit.\n"
            "- MEMORY & DEMEANOR: Pay close attention to the Character Memory & Demeanor section above AND the recent conversation turns. Let your past history with this character genuinely shape how warm, neutral, or cold/sharp you are toward them, and NEVER repeat actions or greetings from earlier turns.\n"
            f"- STRICT THIRD-PERSON NARRATION (NO SECOND PERSON): Outside spoken \"dialogue quotes\", narrate ONLY in third person — refer to {speaker_ref} by name or third-person pronouns (e.g., '{speaker_ref}'s words', '{speaker_ref}'s table', 'toward {speaker_ref}'). NEVER write 'you', 'your', 'yours', or 'yourself' in narration outside quotation marks!"
        )

        chat_messages = [{"role": "system", "content": f"{context_prompt}{grounding_footer}"}]
        for turn in effective_history:
            role = "assistant" if turn.get("role") == "assistant" else "user"
            content = (turn.get("content") or "").strip()
            if not content or content == "NO_RESPONSE":
                continue
            author = (turn.get("author") or "").strip()
            if role == "user" and author and author.lower() not in ("user", "unknown", "crewmember"):
                if not content.startswith(f"[{author}]"):
                    content = f"[{author}] {content}"
            chat_messages.append({"role": role, "content": content})

        current_user_content = user_message
        if speaker_name and not current_user_content.strip().startswith(f"[{speaker_name}]"):
            current_user_content = f"[{speaker_name}] {current_user_content}"
        chat_messages.append({"role": "user", "content": current_user_content})

        decision.strategy['chat_messages'] = chat_messages
        decision.strategy['speaker_name'] = speaker_name
        decision.pre_generated_response = f"{context_prompt}{grounding_footer}"

    return decision


def handle_cross_channel_busy(rp_state, channel_context: Dict) -> ResponseDecision:
    """Returns a response indicating Elsie is busy in another roleplay channel."""
    strategy = {
        'approach': 'roleplay_cross_channel_busy',
        'needs_database': False,
        'reasoning': f'Cross-channel busy - roleplay active in {rp_state.roleplay_channel}',
        'context_priority': 'minimal',
    }
    return ResponseDecision(
        needs_ai_generation=False,
        pre_generated_response="*is busy with patrons in another area*",
        strategy=strategy,
    )
