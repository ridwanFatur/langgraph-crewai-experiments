# Cymbal Air Assistant — Refactored Chat + RAG
 
A refactored version of the [Cymbal Air Toolbox Demo](https://github.com/GoogleCloudPlatform/cymbal-toolbox-demo) originally built by Google Cloud Platform. The original used Google Toolbox, AlloyDB, and Gemini. This version replaces those dependencies with a modern, maintainable stack focused on readability, testability, and local-first development.

## What Changed from the Original
 
| Original | This Project |
|---|---|
| Google Toolbox | FastMCP (custom MCP server) |
| AlloyDB | PostgreSQL + pgvector (via Docker) |
| Gemini | OpenAI / GPT OSS models (via GROQ) |
| Monolithic graph logic | Modular, readable chat flow |

---
 
## Project Structure
 
```
.
├── docker-compose.yml       # PostgreSQL + pgvector container
├── pyproject.toml           # Project dependencies (managed by uv)
├── .env                     # Environment variables (see below)
│
├── mcp/                     # MCP server (FastMCP, runs separately)
│   ├── server.py            # Entry point — Starlette + SSE + auth middleware
│   ├── tools.py             # Tool definitions exposed to the agent
│   └── utils.py             # Auth middleware and helpers
│
├── helper/
│   └── chat_template.py     # Prompt template for the LLM
│
└── agent.py                 # LangGraph agent: nodes, edges, state
```
 
---

## Chat Flow (Refactored for Readability)
 
The chat flow has been broken down into clearly separated nodes. Each node has a single responsibility, making the graph easy to follow and test independently.
 
```
User Input
    │
    ▼
[agent_node] ──── no tool calls ──────────────────────────► END
    │
    │ tool calls
    ▼
agent_should_continue()
    ├── not authenticated + auth tool  ──► [request_login_node] ──► END
    ├── insert_ticket                  ──► [booking_validation_node]
    │                                            │
    │                                  booking_should_continue()
    │                                            ├── has tool_calls ──► [insert_ticket_node] ──► END
    │                                            └── no tool_calls  ──► [agent_node]
    │
    └── other tools ──► [tool_node] ──► [agent_node]
```

**Nodes at a glance:**
 
`agent_node` — Calls the LLM with the current message history.
 
`tool_node` — Executes tool calls returned by the agent via the MCP server.
 
`booking_validation_node` — Before inserting a ticket, validates flight info and asks the user to confirm. The graph pauses here (`interrupt_after`) and resumes once the user confirms.
 
`insert_ticket_node` — Performs the actual ticket insertion after user confirmation.
 
`request_login_node` — Emits a login-required message when an authenticated tool is called without a token.
 
---

## Prerequisites
 
- [uv](https://github.com/astral-sh/uv) — Python package manager
- [Docker](https://www.docker.com/) — for the pgvector database
---
 
## Setup

### 1. Clone the repository

### 2. Create and activate a virtual environment
 
```bash
uv venv --python 3.12
source .venv/bin/activate   # Linux / macOS
# .venv\Scripts\activate    # Windows
```
 
### 3. Install dependencies
 
```bash
uv sync
```
 
### 4. Configure environment variables
 
Copy the example and fill in your keys:
 
```bash
cp .env.example .env
```
 
Required variables in `.env`:
 
```env
# LLM API Keys
GEMINI_API_KEY=your_gemini_api_key
GROQ_API_KEY=your_groq_api_key
 
# Auth
SECRET_KEY=your_jwt_secret
ALGORITHM=HS256
 
# PostgreSQL / pgvector
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=cymbal
POSTGRES_PORT=5432
```
 
### 5. Start the database
 
```bash
docker compose up -d
```
 
This starts a `pgvector/pgvector:pg16` container with persistent storage.
 
### 6. Start the MCP server
 
```bash
cd mcp
uv run python server.py
```
 
The server starts on `http://127.0.0.1:8150` by default.
 
```
🚀 Starting MCP server
📡 Server listening on 127.0.0.1:8150
🔗 SSE endpoint: http://127.0.0.1:8150/sse
```

## 7. Run the notebooks
 
The chat interface and agent are currently run via Jupyter notebooks, not a standalone CLI. Open them in order:
 
| Notebook | Purpose |
|---|---|
| `1_preparation.ipynb` | Database setup — creates tables, loads data |
| `2_agent.ipynb` | Initializes the LangGraph agent and checkpointer |
| `3_chat-interface.ipynb` | Interactive chat session (the main entry point for now) |
 
Start Jupyter and open the notebooks from the project root:
 
```bash
# From the project root, with the venv active
jupyter notebook
```
 
Run `1_preparation.ipynb` once to seed the database. After that, `2_agent.ipynb` and `3_chat-interface.ipynb` are the day-to-day entry points.
 
---
 
## Testing
 
Agent behavior is covered by a set of dedicated test notebooks, each targeting a specific scenario end-to-end:
 
| Notebook | Scenario |
|---|---|
| `test-agent - Book Flight Accept.ipynb` | Book a flight and confirm the booking |
| `test-agent - Book Flight Cancel.ipynb` | Book a flight then cancel at the confirmation step |
| `test-agent - Book Flight Another Airline.ipynb` | Book a flight on a non-default airline |
| `test-agent - Search flights for a month.ipynb` | Search available flights across a date range |
| `test-agent - Check logged in user ticket.ipynb` | List tickets for an authenticated user |
| `test-model.ipynb` | Sanity-check the underlying LLM connection and responses |
 
Run any test notebook individually by executing all cells top to bottom. Each notebook is self-contained — it sets up its own thread ID and token so tests don't interfere with each other.