# Elsie AI Agent

Elsie is a modular, multi-engine AI agent designed for context-aware conversation, lore-grounded Q&A, live web research, and immersive Star Trek roleplay. Built with Python, FastAPI, PostgreSQL, React/Vite, and a multi-container local Ollama stack (no external API keys required).

## Core Capabilities

- **Local Web Chat UI (`http://localhost:4177`)**: React + Vite + Tailwind web client with DM/channel/roleplay switching, Dizzy Lizzy's Drink Menu dialog, and a **Live Thinking Monitor** in Diagnostics showing real-time per-stage and per-engine timings, API ping latency, stall detection, and request cancellation.
- **Multi-Engine Local Ollama Architecture**: Six dedicated Ollama model containers so voice generation, emotional analysis, roleplay direction, logic, knowledge, and wisdom stay decoupled:
  - `gemma-voice` (`hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q4_K_M` on GPU): Expressive, candid voice generation for both standard chat and adult roleplay.
  - `gemma-attention` (`gemma3:4b` on GPU): Roleplay scene direction and response strategy.
  - `gemma-emotion` (`gemma3:1b` on GPU): Fast emotional & tone analysis.
  - `gemma-wisdom` (`gemma3:4b` on GPU) & `gemma-logic` (`gemma3:1b` on GPU): Structured query reasoning and synthesis.
  - `gemma-knowledge` (`gemma3:1b`): Knowledge support engine.
- **Fast Wiki-First PostgreSQL Grounding**: Every lore query hits `elsiebrain_db` (`wiki_pages`) via GIN-indexed full-text + typo-resilient title lookup (checking wiki articles before raw mission logs), extracts in-universe Stardates from log openings while stripping out-of-character real-world filing dates, and prevents lore hallucination.
- **Standard Mode (Analytical Assistant + Live Web Search)**: Helpful, analytical, warm, candid, and inquisitive assistant with full general knowledge, coding, math, and translation abilities, plus automatic keyless live internet search (`ddgs` with Google News RSS and Wikimedia fallbacks) for current events and real-world facts.
- **Roleplay Mode (Dizzy Lizzy's Bar, USS Stardancer)**: Triggered by `[DGM]` scene posts, with fast GPU attention/emotion routing, multi-turn conversation continuity (anti-repetition), cached crew/relationship bios, verified house drink menu grounding, and candid adult lounge dialogue.
- **Persistent Character Memory & Evolving Demeanor**: PostgreSQL-backed character memory tables (`character_memories`, `character_interaction_logs`, `character_memory_nodes`, `channel_conversation_log`) updated asynchronously in the background after each reply (`ai_agent/handlers/ai_memory/`). Elsie remembers individual characters across sessions, tracks an evolving demeanor score (`-100` hostile to `+100` close) per character, and adjusts her emotional tone naturally based on how each character has treated her.

## Architecture

The agent employs a decoupled, engine-driven architecture. For a detailed explanation and diagrams, see [**Engine-Driven Architecture documentation**](./docs/ARCHITECTURE.md).

## Getting Started

### Prerequisites
- Docker and Docker Compose (with NVIDIA Container Toolkit for GPU acceleration)
- Python 3.11+ (optional, for local script execution)

### Configuration

1. **Copy the sample environment file:**
   ```bash
   cp sample.env .env
   ```
2. **Review `.env` settings:**
   Set your PostgreSQL credentials (`DB_NAME`, `DB_USER`, `DB_PASSWORD`). Local Ollama endpoints are pre-wired in Docker Compose:
   ```env
   OLLAMA_VOICE_URL=http://gemma-voice:11434
   OLLAMA_ATTENTION_URL=http://gemma-attention:11435
   OLLAMA_EMOTION_URL=http://gemma-emotion:11436
   OLLAMA_LOGIC_URL=http://gemma-logic:11437
   OLLAMA_KNOWLEDGE_URL=http://gemma-knowledge:11438
   OLLAMA_WISDOM_URL=http://gemma-wisdom:11439
   ```

### Running the Stack

1. **Start the local Ollama model containers (with NVIDIA GPU acceleration):**
   ```bash
   docker compose -f docker-compose.models.yml -f docker-compose.models.gpu.yml up -d
   ```
   *(Omit `-f docker-compose.models.gpu.yml` for CPU-only hosts.)*

2. **Start PostgreSQL, the AI Agent, and the Local Web Chat UI:**
   ```bash
   docker compose -f docker-compose.db.yml -f docker-compose.yml up -d --build
   ```
   - Local Web Chat UI: `http://localhost:4177`
   - AI Agent API: `http://localhost:8000` (`/process`, `/status`, `/health`, `/menu`, `/memory/characters`, `/diagnostics/thinking`)
   - Discord Bot is optional behind the `discord` profile (`--profile discord`).

3. **Frontend hot-reload development (optional):**
   ```bash
   cd web_chat
   npm install
   npm run dev
   ```

4. **Viewing logs & stopping services:**
   ```bash
   docker compose -f docker-compose.db.yml -f docker-compose.yml logs -f ai_agent
   docker compose -f docker-compose.db.yml -f docker-compose.yml down
   ```

### Populating the Database

The `db_populator` service imports wiki and log content into `elsiebrain_db` (`wiki_pages` and `page_metadata`):
- **Initial Import**: Runs `fresh_import.py` on first startup.
- **Incremental Imports**: Runs `incremental_import.py` on subsequent startups/intervals for new or modified files in `db_populator/content_files`.

## How It Works

The agent automatically routes messages through `ResponseRouter`:

### 1. Standard Mode (Non-Roleplay)
- Checks `elsiebrain_db` via GIN-indexed wiki-first lookup for fleet/Starfleet lore queries.
- Runs keyless live web search (`ai_agent/handlers/ai_knowledge/web_search.py`) automatically for explicit web/current-events requests and real-world factual queries without local matches.
- Uses native Ollama `/api/chat` with `gemma-voice` for direct general knowledge, coding, translations, and grounded lore/web synthesis.

### 2. Roleplay Mode
- Activated by `[DGM]` scene posts and tracked per channel in `RoleplayStateManager`.
- `EmotionEngine` (`gemma-emotion`) and `AttentionEngine` (`gemma-attention`) decide emotional cues and response strategy on GPU.
- `RoleplayContextBuilder` assembles scene state, cached crew relationships, and per-turn database/bar grounding, and `AIEngine` generates in-character `[Elsie]` responses via `gemma-voice`.

**Example Roleplay Usage:**
- `[DGM] Evening at Dizzy Lizzy's Bar aboard the USS Stardancer.` (Starts a session)
- `*Tavi walks up to the bar.* "A synthale, please."` (Interacting within a session)
- `[DGM] End scene.` or `[DGM][END]` (Ends a session)

### 3. Character Memory & Evolving Demeanor
- **Multi-turn continuity**: Both Standard Mode and Roleplay Mode pass recent alternating `user`/`assistant` conversation turns to `gemma-voice` (with server-side fallback in `channel_conversation_log`) and enforce anti-repetition guidelines so Elsie never loops greetings or actions.
- **Per-character database tables**:
  - `character_memories`: Tracks each character's rolling summary, `demeanor_score` (`-100` to `+100`), `demeanor_label` (`hostile`, `cold`, `wary`, `neutral`, `friendly`, `warm`, `close`), and `demeanor_notes`.
  - `character_interaction_logs`: Foreign-key linked log of every exchange with `sentiment_tag`, `demeanor_delta`, `demeanor_after`, and reason.
  - `character_memory_nodes`: Deduplicated atomic facts, preferences, events, and impressions linked to both the character and originating interaction log.
- **Asynchronous background updates**: After Elsie replies, `CharacterMemoryService` runs a background worker (`gemma-voice` / `Wayfarer-12B`, JSON mode) to decide demeanor shifts and new memory nodes without slowing down responses.
- **Inspection endpoints**: `GET /memory/characters`, `GET /memory/characters/{name}`, and `DELETE /memory/characters/{name}`.

**Purpose and Methodologies:**
- The original purpose of elsie was to test the AI driven coding paradigm. First Elsie's code was generated with aroudn 200 one line behaviour prompts into cursor's agent running anthropics claude 4.0 I specifically limited myself to take what it gave me test it and then correct rather than rollback. This was done to test the "no experience" coding capabilities of the system. The budget for this project was 500 calls. Broken down into a budget of 200 for initial generation, 150 for first stage refactor to add a complicated new feature (roleplaying feature) and finally the remaining prompts would be for a full conversion to an agentic model.
- At each phase of the project I "upgraded" my thinking. Allowing myself to do more. In stage 2 I operated hand and hand with the agent now running gemini 2.5 pro as we refactored the the code base into a single LLM point but heavily heuristic approached system for handling various interactions and database queries. As the system started out monolithic spread only over a few files with thousands of lines of code. The heuristic approach eventually entered a state where code maintainablilty for adding new features and refining feature sets to work within the limits of a single LLM lead to fail over. This combined with datasource issues due to the MediaWiki's esoteric data imports, eventually lead the project to enter phase three.
- Phase three was a comprehensive design overhaul to a fully agentic system migrating logic from a heuristic engine powering prompts to a neural net powering the final response. During this process complex prompts that provided architectural goals were provided to gemini 2.5 to create the plan while the work was offloaded at times to background agents. Each module was refactored from the heuristic rules to its own seperated concerns until eventually the architecture was clean.

**Lessons**
- When it comes to ai Measure once Measure twice, measure three times, have an ai measure, correct it, then Prompt. The final agentic AI system was obtained with 10 prompts and 1 human edit. And had I performed this level of pre planning and development of the prompts that would go into the system. It is very likely that this could have been built effeciently.
- Vague result in vague result out, always prompt your AI to keep the existing state unless absolutely necssary this will preserve variable names module and class structures and imports cutting down on rabbit hole debugging. Focus the AI on the problem you need solved within guardrails. And watch it shine.
- Branch early branch often and don't be afraid to abandon a branch all together and start over. Desing is far more important than the code when you can generate thousands of lines with a button push.
