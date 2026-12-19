# Elsie Local Web Chat

Local browser chat frontend for Elsie (`ai_agent`), built with Vite, React, TypeScript, Tailwind CSS, and shadcn/ui. It connects directly to Elsie's FastAPI backend without going through Discord.

## Running Locally

1. Start Elsie's `ai_agent` on port `8000` (and local Ollama Gemma containers via `docker compose -f docker-compose.models.yml up -d`).
2. Start the frontend:

```bash
npm install
npm run dev
```

3. Open `http://127.0.0.1:4177`.

By default, Vite proxies `/api/*` requests to `http://127.0.0.1:8000`. Override with `VITE_API_TARGET=http://host:port` if your `ai_agent` runs elsewhere.

## Features

- Multiple local channels mapped to Elsie's channel context (`GUILD_PUBLIC_THREAD`, `GUILD_TEXT`, `DM`) with local transcript persistence
- Speaker & roleplay character identity (`[Character Name]` auto-tagging)
- Built-in `[DGM]`, `[DGM][Elsie]`, and `[DGM][END]` scene controls and `NO_RESPONSE` listening-mode feedback
- Interactive Galactic Bar Menu (`/menu`)
- Diagnostics panel (`/status`) showing AI Agent, `elsiebrain` PostgreSQL, all six local Gemma containers, and live roleplay state with one-click reset
