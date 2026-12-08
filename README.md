# Offline Auto-Tutor Agentic System

A fully offline coding tutor: React frontend + FastAPI backend + a Multi-Agent + RAG layer
+ your local Ollama models (`qwen2.5-coder:1.5b` / `tinyllama`) + SQLite storage. No
internet connection is required once set up — everything runs on `localhost`.

## What's included

- **Auth** — local username/password accounts (bcrypt-hashed), stored in SQLite.
- **Dashboard** — a module-card home page with live performance stats, plus Quiz, Code
  Understanding, Practice & Evaluation, Debugging, Core Subjects, History, and Performance.
- **Quiz** — pick language (C / Python / Java / C++), difficulty, question type; a
  Difficulty Adapter + Question Generator agent pipeline (grounded via RAG) generates the
  question, grades your answer, and explains it. Nudges topics toward your weak areas.
- **Code Understanding** — paste code, get a full line-by-line explanation plus a Code
  Analyzer / Complexity / Simplifier agent pipeline, then optionally generate
  comprehension questions about it.
- **Practice & Evaluation** — LeetCode-style generated problems, difficulty-based; submit
  code and get correctness/errors/improvements + a 1–5 score. Also includes an AI Study
  Assistant panel (Problem Explainer / Hint / Solution agents) - the Solution agent only
  unlocks after you've submitted your answer.
- **Debugging** — paste buggy code; a Bug Detection → Fix Suggestion → Explanation agent
  pipeline (grounded via RAG against known bug patterns) finds, fixes, and explains bugs.
- **Core Subjects** — quiz-style Q&A across core CS subjects, plus a doubt-asking feature.
- **History** — a tabbed view across Practice / Debugging / Code Understanding / Quiz /
  Core Subjects. Clicking a Practice row reopens that exact past submission read-only.
- **Performance tracking** — per-topic accuracy, weak/strong areas, and a local
  leaderboard ranking all registered users.

## Prerequisites

- Python 3.10+
- Node.js 18+
- Ollama running locally with the models you already have:
  ```
  ollama list
  qwen2.5-coder:1.5b   <- used by default (fast + code-aware)
  tinyllama:latest     <- automatic fallback if the coder model isn't available
  ```
  Make sure Ollama is running: `ollama serve` (or it's already running as a service on
  Windows — check the tray icon).

  Optional but recommended: pull an embedding model so the RAG layer uses real semantic
  embeddings instead of its offline fallback (see "About the RAG layer" below):
  ```
  ollama pull nomic-embed-text
  ```

## Backend setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

The first run creates `backend/data/autotutor.db` (SQLite) automatically — no manual DB
setup needed. The API will be live at `http://localhost:8000` (docs at
`http://localhost:8000/docs`).

Watch this terminal while using the app - every LLM call prints a `[llm] ...` timing line
(model load time, generation time, tokens/sec), which is the fastest way to tell whether a
slow request was a cold model load, a JSON-retry, or just normal generation time.

## Frontend setup

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

## Using it

1. Register a username/password (stored only in your local SQLite file).
2. Log in, land on the Dashboard - a card grid of every module plus your live stats.
3. Try Quiz first — generate a question, answer it, see the AI's grading + explanation.
4. Check Performance (or the stat cards on the Dashboard) after a few attempts to see
   weak-area detection and the leaderboard.
5. Check History any time to revisit past attempts across every section.

## Notes on "agentic" behavior

Every major feature runs as an explicit multi-agent pipeline (Planner → Retriever (RAG)
→ specialized agents → Evaluator → response) rather than one single LLM call - see
`backend/agents/` and `backend/rag/`. Quiz generation also reads your `topic_stats` table
and asks the LLM to favor topics you're weak in when it makes sense, and Practice problem
generation checks your last 5 scores to nudge difficulty. All grading is done by the LLM
itself (not hardcoded answer matching), so it tolerates reasonable variation in
phrasing/formatting.

## About the RAG layer

`backend/rag/knowledge/*.json` is a small seeded knowledge base (coding patterns, bug
patterns, CS concepts, quiz topics) used to ground the agents' answers. Retrieval tries
Ollama's embedding endpoint first (`nomic-embed-text` if pulled); if that's not available
it automatically falls back to a deterministic offline hashing vectorizer, so RAG works
either way with zero required extra downloads - pulling the embedding model just improves
retrieval quality.

## Swapping models

Edit `backend/llm.py`:
```python
DEFAULT_MODEL = "qwen2.5-coder:1.5b"
FALLBACK_MODEL = "tinyllama:latest"
```
If a call to `DEFAULT_MODEL` fails, it automatically retries once with `FALLBACK_MODEL`.
Because these are small models, occasionally the JSON they emit is malformed — `llm.py`
retries generation once and strips/repairs common formatting mistakes (markdown fences,
trailing commas, missing commas between fields) before giving up. Code fields (like a
generated fix or solution) are extracted as verbatim text via marker delimiters instead
of being embedded as JSON strings, so quotes/braces inside code can't break parsing.

## Project structure

```
auto-tutor/
  backend/
    main.py                  FastAPI app + auth routes
    database.py               SQLite schema + helpers
    auth.py                    bcrypt + JWT session handling
    llm.py                      Ollama HTTP client, JSON-safe generation, timing logs
    executor.py                  Sandboxed code execution for Practice judging
    judge.py                      Test-case comparison logic
    schemas.py                     Pydantic request models
    routers/
      quiz.py
      code_understanding.py
      practice.py
      debugging.py
      performance.py
      core_subjects.py
    agents/                          Multi-agent pipelines
      base.py, planner.py, evaluator.py, pipeline.py, retriever_agent.py
      practice_agents.py, debug_agents.py, understanding_agents.py, quiz_agents.py
    rag/                              Retrieval-Augmented Generation layer
      embeddings.py, vector_store.py, retriever.py
      knowledge/*.json                Seeded knowledge base
    requirements.txt
  frontend/
    src/
      pages/   Login, Dashboard, DashboardHome, Quiz, CodeUnderstanding, Practice,
               Debugging, CoreSubjects, History, Performance
      components/  Sidebar, Header, AgentMeta, CodeEditor
      api.js   fetch wrapper for the backend
      App.jsx  routing
    package.json
```

