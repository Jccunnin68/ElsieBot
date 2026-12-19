"""Main FastAPI application for the AI Agent"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import os
import traceback

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import requests

import config
from handlers.ai_coordinator.response_coordinator import coordinate_response
from handlers.thinking_monitor import thinking_monitor

# Check if cleanup flag is set
CLEANUP_ON_STARTUP = os.getenv("CLEANUP_DATABASE", "false").lower() == "true"

ENGINE_SPECS = [
    ("voice", "Voice", lambda: (config.OLLAMA_VOICE_URL, config.OLLAMA_VOICE_MODEL)),
    ("attention", "Attention", lambda: (config.OLLAMA_ATTENTION_URL, config.OLLAMA_ATTENTION_MODEL)),
    ("emotion", "Emotion", lambda: (config.OLLAMA_EMOTION_URL, config.OLLAMA_EMOTION_MODEL)),
    ("logic", "Logic", lambda: (config.OLLAMA_LOGIC_URL, config.OLLAMA_LOGIC_MODEL)),
    ("knowledge", "Knowledge", lambda: (config.OLLAMA_KNOWLEDGE_URL, config.OLLAMA_KNOWLEDGE_MODEL)),
    ("wisdom", "Wisdom", lambda: (config.OLLAMA_WISDOM_URL, config.OLLAMA_WISDOM_MODEL)),
]


def _check_engine(spec):
    key, label, get_cfg = spec
    url, model = get_cfg()
    online = False
    if url:
        try:
            resp = requests.get(f"{url.rstrip('/')}/api/tags", timeout=0.5)
            online = resp.status_code == 200
        except Exception:
            online = False
    return {
        "key": key,
        "label": label,
        "model": model,
        "url": url,
        "online": online,
    }


class ChatMessage(BaseModel):
    message: str
    context: dict = {}
    conversation_history: list = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events"""
    print("🚀 Starting Elsie AI Agent...")
    
    # Initialize service container and register all services
    from handlers.service_container import register_default_services
    register_default_services()
    print("✅ Service container initialized with dependency injection")
    
    # Check database connection and ensure character memory schema
    try:
        from handlers.service_container import get_db_controller, get_character_memory_service
        db = get_db_controller()
        db.get_all_categories()
        get_character_memory_service().ensure_schema()
        print("✅ Database connection & character memory tables ready.")
    except Exception as e:
        print(f"⚠️  Database connection issues detected: {e}")
    
    # CLEANUP: Reset roleplay state on startup to ensure clean state
    try:
        from handlers.service_container import get_roleplay_state
        rp_state = get_roleplay_state()
        if rp_state.is_roleplaying:
            print("🧹 CLEANUP: Ending orphaned roleplay session from previous run")
            rp_state.end_roleplay_session("startup_cleanup")
        else:
            print("✅ STARTUP: No active roleplay sessions to clean up")
    except Exception as e:
        print(f"⚠️  STARTUP CLEANUP ERROR: {e}")
        print(f"   Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=500,
            detail=f"Unhandled error: {str(e)}"
        )
    
    yield
    
    # Add any cleanup code here if needed
    print("👋 Shutting down Elsie AI Agent...")

# Initialize FastAPI app with lifespan
app = FastAPI(title="Elsie AI Agent", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def read_root():
    """Serve the main page"""
    return FileResponse('static/index.html')

@app.post("/process")
def process_message(message: ChatMessage):
    """Process a message and return a response."""
    try:
        print(f"\n📥 RECEIVED MESSAGE:")
        print(f"   Message: {message.message}")
        print(f"   Raw Context: {message.context}")
        print(f"   Conversation History: {message.conversation_history}")
        
        # Process channel context (normalize keys used across handlers)
        channel_context = {}
        if message.context:
            try:
                channel_name = message.context.get('channel_name') or message.context.get('name')
                channel_type = message.context.get('channel_type') or message.context.get('type') or 'unknown'
                channel_id = message.context.get('channel_id') or message.context.get('session_id')
                channel_context = {
                    'session_id': message.context.get('session_id') or channel_id,
                    'platform': message.context.get('platform', 'web'),
                    'channel_id': channel_id,
                    'channel_name': channel_name,
                    'name': channel_name,
                    'channel_type': channel_type,
                    'type': channel_type,
                    'is_dm': message.context.get('is_dm', False),
                    'is_thread': message.context.get('is_thread', False),
                    'guild_id': message.context.get('guild_id'),
                    'user_id': message.context.get('user_id'),
                    'username': message.context.get('username'),
                    'speaker': message.context.get('speaker') or message.context.get('character_name'),
                }
                print(f"   📍 Channel Context: {channel_context}")
            except Exception as e:
                print(f"❌ ERROR processing channel context:")
                print(f"   Error: {str(e)}")
                print(f"   Traceback: {traceback.format_exc()}")
                raise HTTPException(
                    status_code=500,
                    detail=f"Error processing channel context: {str(e)}"
                )
        
        # Process message through strategy engine
        try:
            with thinking_monitor.track_request(message.message, channel_context):
                response_text = coordinate_response(
                    message.message,
                    message.conversation_history,
                    channel_context
                )
            print(f"   ✅ Response generated: {response_text}")

            # Construct the response in the format Go expects
            ai_response = {
                "status": "success",
                "response": response_text,
                "session_id": message.context.get("session_id"),
                "context": message.context,
                "bartender": "elsie"
            }
            return JSONResponse(content=ai_response)

        except Exception as e:
            print(f"❌ ERROR in coordinate_response:")
            print(f"   Error: {str(e)}")
            print(f"   Traceback: {traceback.format_exc()}")
            raise HTTPException(
                status_code=500,
                detail=f"Error generating response: {str(e)}"
            )
            
    except Exception as e:
        print(f"❌ UNHANDLED ERROR in process_message:")
        print(f"   Error: {str(e)}")
        print(f"   Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=500,
            detail=f"Unhandled error: {str(e)}"
        )

def _check_database() -> str:
    try:
        from handlers.service_container import get_db_controller
        with get_db_controller().get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return "healthy"
    except Exception:
        return "unhealthy"


@app.get("/health")
def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "elsie-ai-agent", "database": _check_database()}


@app.get("/status")
def system_status():
    """Detailed status for the local chat frontend (DB, Gemma engines, roleplay state, thinking monitor)."""
    db_status = _check_database()

    with ThreadPoolExecutor(max_workers=len(ENGINE_SPECS)) as pool:
        engines = list(pool.map(_check_engine, ENGINE_SPECS))

    roleplay = {
        "is_roleplaying": False,
        "channel_id": None,
        "channel_name": None,
        "dgm_session": False,
        "listening_mode": False,
        "participants": [],
        "scene_context": {},
    }
    try:
        from handlers.service_container import get_roleplay_state
        rp_state = get_roleplay_state()
        roleplay = {
            "is_roleplaying": rp_state.is_roleplaying,
            "channel_id": rp_state.roleplay_channel_id,
            "channel_name": rp_state.roleplay_channel_name,
            "dgm_session": rp_state.is_dgm_session() if rp_state.is_roleplaying else False,
            "listening_mode": rp_state.listening_mode if rp_state.is_roleplaying else False,
            "participants": rp_state.get_participant_names() if rp_state.is_roleplaying else [],
            "scene_context": rp_state.get_dgm_scene_context() if rp_state.is_roleplaying else {},
        }
    except Exception:
        pass

    memory_stats = {}
    try:
        from handlers.service_container import get_character_memory_service
        memory_stats = get_character_memory_service().get_stats()
    except Exception:
        pass

    return {
        "status": "healthy",
        "service": "elsie-ai-agent",
        "database": db_status,
        "engines": engines,
        "roleplay": roleplay,
        "memory": memory_stats,
        "thinking": thinking_monitor.get_snapshot(),
    }


@app.get("/memory/characters")
def list_character_memories():
    """List all characters Elsie has persistent memories and demeanor for."""
    from fastapi.encoders import jsonable_encoder
    from handlers.service_container import get_character_memory_service
    service = get_character_memory_service()
    return JSONResponse(content=jsonable_encoder({
        "status": "success",
        "stats": service.get_stats(),
        "characters": service.store.list_characters(limit=100),
    }))


@app.get("/memory/characters/{character_name}")
def get_character_memory(character_name: str):
    """Inspect Elsie's full profile, memory nodes, and interaction logs for one character."""
    from fastapi.encoders import jsonable_encoder
    from handlers.service_container import get_character_memory_service
    profile = get_character_memory_service().store.get_character_profile(
        character_name, node_limit=30, log_limit=20
    )
    if not profile:
        raise HTTPException(status_code=404, detail=f"No memory record found for '{character_name}'")
    return JSONResponse(content=jsonable_encoder({"status": "success", "character": profile}))


@app.delete("/memory/characters/{character_name}")
def delete_character_memory(character_name: str):
    """Delete a character's persistent memory and logs."""
    from handlers.service_container import get_character_memory_service
    deleted = get_character_memory_service().store.delete_character(character_name)
    return {"status": "success", "deleted": deleted, "character": character_name}


@app.get("/diagnostics/thinking")
def thinking_diagnostics():
    """Live snapshot of Elsie's thinking pipeline and active LLM calls."""
    return thinking_monitor.get_snapshot()


@app.post("/diagnostics/thinking/clear")
def clear_thinking_diagnostics():
    """Clear recent completed thinking traces."""
    thinking_monitor.clear_recent()
    return {"status": "success"}


@app.get("/menu")
def drink_menu():
    """Return Elsie's galactic drink menu."""
    from handlers.service_container import get_drink_service
    drink_service = get_drink_service()
    drinks = [
        {"name": name.title(), "key": name, "description": desc}
        for name, desc in drink_service.DRINK_INFO.items()
    ]
    return {
        "status": "success",
        "menu_text": drink_service.get_menu_response(),
        "drinks": drinks,
    }

@app.post("/cleanup")
def manual_cleanup():
    """Manual cleanup endpoint for testing"""
    try:
        return {"status": "success", "message": "Manual cleanup completed"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/debug/roleplay")
def debug_roleplay_state():
    """Debug endpoint to check current roleplay state"""
    try:
        from handlers.service_container import get_roleplay_state
        rp_state = get_roleplay_state()
        
        state_info = {
            "is_roleplaying": rp_state.is_roleplaying,
            "session_info": rp_state.to_dict() if rp_state.is_roleplaying else None,
            "participants": rp_state.get_participant_names() if rp_state.is_roleplaying else [],
            "dgm_session": rp_state.is_dgm_session() if rp_state.is_roleplaying else False
        }
        
        return {"status": "success", "roleplay_state": state_info}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/debug/roleplay/reset")
def reset_roleplay_state():
    """Debug endpoint to force reset roleplay state"""
    try:
        from handlers.service_container import get_roleplay_state
        rp_state = get_roleplay_state()
        
        was_active = rp_state.is_roleplaying
        if was_active:
            rp_state.end_roleplay_session("manual_debug_reset")
            return {"status": "success", "message": "Roleplay session ended", "was_active": True}
        else:
            return {"status": "success", "message": "No active roleplay session", "was_active": False}
    except Exception as e:
        return {"status": "error", "message": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)