# Dexter

A local-first personal AI assistant and workflow automation agent. It runs on your machine, talks to Ollama, remembers conversations in SQLite, takes notes, fetches the web, runs scheduled YAML workflows, and exposes a small web dashboard plus a Telegram channel.

This is a learning-friendly starter for building the kind of product Dexter AI is: an agent that both chats and does work.

## Features

- Local LLM via Ollama (no API keys)
- Tool-calling agent loop (time, notes, web fetch, workflows)
- Conversation memory per session (SQLite, built into Node)
- YAML workflow engine with `agent`, `http`, `note`, and `telegram` steps
- Cron schedules (for example a daily briefing)
- CLI chat, Telegram bot, and a web dashboard
- Run history and notes stored locally

## Requirements

- Node.js 22+ (uses the built-in `node:sqlite`)
- [Ollama](https://ollama.com) running locally
- A tool-capable model, for example:

```bash
ollama pull qwen3:8b
```

If your machine is limited, `llama3.2:3b` is a lighter option.

## Setup

```bash
npm install
copy .env.example .env
```

Edit `.env` if needed (model, timezone, owner name, Telegram token).

Start it:

```bash
npm run dev
```

Then open http://localhost:3000 for the dashboard. You can also chat in the terminal or on Telegram.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama server |
| `OLLAMA_MODEL` | `qwen3:8b` | Model used for chat + tools |
| `PORT` | `3000` | Dashboard port |
| `OWNER_NAME` | `friend` | How the agent addresses you |
| `TIMEZONE` | `Asia/Kolkata` | Time + workflow schedules |
| `TELEGRAM_BOT_TOKEN` | empty | Enables the Telegram bot |
| `TELEGRAM_CHAT_ID` | empty | Enables workflow messages to Telegram |
| `DATA_DIR` | `./data` | SQLite database location |
| `WORKFLOWS_DIR` | `./workflows` | YAML workflow location |

## Architecture

```text
channels            agent                    automations
---------           -------------------      -----------------
CLI  ------------>  tool-calling loop  --->  workflow engine
Telegram  ------->  |  Ollama /api/chat |     |  YAML steps
Dashboard -------->  |  tool registry    |     |  cron schedules
                    |  SQLite memory    |     |  run history
                    -------------------      -----------------
```

Key files:

- `src/agent/agent.ts` - the tool-calling loop and system prompt
- `src/agent/ollama.ts` - Ollama chat client
- `src/agent/tools.ts` - tool registry and built-in tools
- `src/agent/memory.ts` - SQLite messages, notes, workflow runs
- `src/workflows/engine.ts` - YAML loader, step runner, cron schedules
- `src/server/app.ts` - REST API and dashboard
- `src/index.ts` - wiring for everything

## Workflows

Drop a YAML file in `workflows/`:

```yaml
name: morning-weather
description: Fetch the local weather and write a friendly morning note.
schedule: "30 7 * * *"

steps:
  - action: http
    url: https://wttr.in/?format=3

  - action: agent
    prompt: >
      The current weather report is: {{steps.0.output}}
      Write a friendly morning greeting, mention what to wear, and save it
      as a note using the save_note tool.
```

Step types:

- `agent` - run the agent with a prompt
- `http` - call an API (`method`, `url`, `body`, `headers`)
- `note` - save a note directly
- `telegram` - send a message to `TELEGRAM_CHAT_ID`

Templates available in step fields: `{{steps.N.output}}` and `{{now}}`.

Schedules use cron syntax and the configured timezone. Manual runs work from the dashboard, the agent (`run_workflow` tool), or the API.

## API

- `POST /api/chat` with `{ "session": "dashboard", "message": "..." }`
- `GET /api/sessions/:session/messages`
- `DELETE /api/sessions/:session`
- `GET /api/workflows`
- `POST /api/workflows/reload`
- `POST /api/workflows/:name/run`
- `GET /api/runs`
- `GET /api/health`

## Adding a tool

Create a tool in `src/agent/tools.ts` and register it in `src/index.ts`:

```ts
registry.register({
  definition: {
    type: 'function',
    function: {
      name: 'my_tool',
      description: 'What the tool does.',
      parameters: { type: 'object', properties: {} },
    },
  },
  execute: async () => 'result',
});
```

Tool results are returned to the model as text, so keep them compact.

## Roadmap ideas

- Gmail / Calendar / Notion integrations as tools and workflow steps
- Approval steps for risky actions
- RAG over local documents
- Voice input and speech output
- A proper workflow builder UI
- Multi-user support if you turn this into a product

## Security notes

- The server binds to `127.0.0.1` only. Do not expose it publicly as-is.
- There is intentionally no shell tool in this starter. Add one only with allowlists and confirmations.
- `.env`, `data/`, and `node_modules/` are gitignored.
