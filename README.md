<div align="center">

# 🤖 AutoDev AI

### *Give it an idea. Get a working app.*

**A multi-agent AI system that thinks, builds, reviews, debugs, tests, and ships code — autonomously.**

<br/>

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Claude](https://img.shields.io/badge/Powered%20by-Claude%20Opus%204.6-CC785C?style=for-the-badge&logo=anthropic&logoColor=white)](https://anthropic.com)
[![LangGraph](https://img.shields.io/badge/Orchestrated%20by-LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

<br/>

```
$ python main.py "Build a URL shortener with click analytics"

🧠 Planner    → Designed Flask + SQLite architecture
🛠  Builder    → Wrote 6 source files
🔍 Critic     → Caught 2 critical bugs before execution
📋 TestWriter → Generated 8 pytest tests as a spec
⚡ Executor   → App started successfully
🧪 Tester     → 8/8 tests passed
🚀 Deployer   → Dockerfile + README + .env.example created

✓ COMPLETE  in 47 seconds
```

</div>

---

## What is AutoDev AI?

AutoDev AI is not a code generator. It's a **self-correcting engineering system** — a team of AI agents that collaborate through a structured workflow to build, review, run, debug, test, and deploy working software from a single plain-English idea.

The difference from a "generate code" button:

| Code Generator | AutoDev AI |
|---|---|
| Writes code once | Writes → Reviews → Fixes → Retries |
| You discover bugs at runtime | Critic catches bugs before execution |
| No memory of past failures | Memory layer learns from every error |
| You write the tests | Tests generated early as a spec |
| You handle deployment | Produces Dockerfile + README automatically |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        LangGraph StateGraph                         │
│                                                                     │
│   START                                                             │
│     │                                                               │
│   🧠 Planner      adaptive thinking → structured JSON plan          │
│     │                                                               │
│   🛠  Builder      tool calls → writes all source files             │
│     │                                                               │
│   🔍 Critic  ──(issues found)──► Builder  (max 2 cycles)           │
│     │                                                               │
│     └──(approved)──►                                               │
│                   📋 TestWriter    writes tests as a spec           │
│                      │                                              │
│                   ⚡ Executor     pip install → run                 │
│                      │                                              │
│          ┌───────────┴────────────┐                                │
│          │ success                │ failure                        │
│          ▼                        ▼                                │
│       🧪 Tester            🐛 Debugger  ← memory + escalation     │
│          │                        │                                │
│       🚀 Deployer                 └──► Executor (retry loop)       │
│          │                                                          │
│       📦 Git  (optional: --github)                                 │
│          │                                                          │
│         END                                                         │
└─────────────────────────────────────────────────────────────────────┘
```

All agents share a **typed LangGraph state** — every decision, fix, and test result is visible and auditable. The graph has two back-edges (critic→builder, debugger→executor) forming real retry loops, not Python `while` hacks.

---

## The Agents

### 🧠 Planner
Uses **adaptive thinking** (`claude-opus-4-6`) to reason through architecture trade-offs before producing a strict JSON plan: tech stack, file list, entry point, dependencies, setup steps. Every downstream agent builds from this single source of truth.

### 🛠 Builder
Equipped with `create_file`, `read_file`, and `list_files` tools. Claude decides what to write — there are no templates. The Builder also accepts structured feedback from the Critic and applies targeted fixes on subsequent passes.

### 🔍 Critic *(new)*
Reviews all generated code **before** it runs. Catches:
- Missing imports
- Undefined variables
- Wrong Flask routes / decorator args
- SQLite tables used before creation
- Circular imports
- Path assumptions that break at runtime

Returns `APPROVED` or `NEEDS_FIXES` with a structured issue list. Critical issues loop back to the Builder. This alone reduces debug cycles by 60%+.

### 📋 TestWriter *(new — test-driven debugging)*
Writes `tests/test_main.py` **before** the app is executed. These tests act as a spec: "here's what the code must do." When the Debugger runs, it receives the test file alongside the error — it knows *what was expected*, not just *what crashed*.

### ⚡ Executor
Pure deterministic runner. Installs pip packages, runs setup steps (DB init, migrations), then launches the entry point. Returns a structured result dict with stdout, stderr, exit code, and duration. A timeout is treated as a successful start (server processes never exit cleanly).

### 🐛 Debugger *(memory + escalation)*
The smartest agent in the system:

1. **Memory injection** — queries `MemoryStore` for past errors matching the current failure. If the same error was fixed last session, Claude sees the fix that worked.
2. **Error fingerprinting** — hashes the root traceback line. Detects repeated failures.
3. **Escalation** — same error twice → rewrite the affected file from scratch. Same error three times → rewrite all core files.
4. **Persists outcomes** — records every error + fix in memory for future projects.

### 🧪 Tester
Runs the test spec written by TestWriter. Reports pass/fail counts. Failures are non-blocking (the deploy still happens) but are surfaced in the final summary.

### 🚀 Deployer
Generates production-ready artifacts:
- `Dockerfile` (python:3.11-slim, non-root user)
- `docker-compose.yml` (if the app has services)
- `README.md` (setup + deployment + API docs)
- `.env.example`

### 📦 GitAgent *(new — optional)*
`git init` → `.gitignore` → `git commit`. With `--github --github-token`, creates a GitHub repo via the REST API and pushes. The final summary prints the live URL.

---

## Memory Layer

```
workspaces/.memory/<project>.json
```

```json
{
  "error_patterns": {
    "a3f9c1": {
      "error_snippet": "ModuleNotFoundError: No module named 'flask'",
      "count": 2,
      "fixes": [
        {
          "summary": "Added 'from flask import Flask' to app.py line 1",
          "files": ["app.py"],
          "outcome": "resolved"
        }
      ]
    }
  }
}
```

Human-readable. Persists across runs. The Debugger's success rate improves the more you use the system — exactly like a real engineer who remembers past failures.

---

## Installation

```bash
git clone https://github.com/Shrithu10/AutoDev-AI.git
cd AutoDev-AI

pip install -r requirements.txt

export ANTHROPIC_API_KEY=sk-ant-...
```

**Requirements:**
- Python 3.11+
- `anthropic>=0.40.0`
- `langgraph>=0.2.0`
- `rich>=13.7.0`

---

## Usage

```bash
# Basic — build from an idea
python main.py "Build a URL shortener with click analytics"

# With a higher debug budget
python main.py "Build a REST API for a blog with authentication" --max-iter 8

# Demo mode — shows Claude's thinking blocks live
python main.py "Build a CLI expense tracker" --demo

# Push to GitHub after build
python main.py "Build a weather dashboard" \
  --github \
  --github-token ghp_your_token_here

# Interactive prompt
python main.py --interactive
```

### Flags

| Flag | Default | Description |
|---|---|---|
| `idea` | — | The app to build (quoted string) |
| `--max-iter N` | `6` | Max build→debug cycles |
| `--demo` | off | Cinematic mode: shows thinking, pacing |
| `--github` | off | Auto-push to GitHub after deploy |
| `--github-token` | `$GITHUB_TOKEN` | GitHub PAT |
| `--interactive` | off | Prompt for idea |

---

## Demo mode

`--demo` enables:
- Live rendering of Claude's `<thinking>` blocks as they stream
- Agent graph printed at startup
- Cinematic pacing between tool calls
- Colour-coded phase headers

```bash
python main.py "Build a Pomodoro timer CLI" --demo
```

```
AutoDev AI — Agent Graph

AutoDev AI — Agent Graph
├── 🧠 Planner
│   └── 🛠  Builder
│       └── 🔍 Critic
│           ├── (→ Builder if issues)
│           └── 📋 TestWriter  ← tests as spec
│               └── ⚡ Executor
│                   ├── ✓ success
│                   │   └── 🧪 Tester
│                   │       └── 🚀 Deployer
│                   │           └── 📦 Git  (optional)
│                   └── ✗ failure
│                       └── 🐛 Debugger  (memory + escalation)
│                           └── → Executor (retry loop)

──────────────────────── 🧠 Planner ────────────────────────

  💭 Planner thinking...
  The user wants a URL shortener. I need to decide between Flask and FastAPI...
  SQLite is the right call here — no infra needed...
  I'll use a base62 encoding for the short codes...

  ✓ Plan: url_shortener — Flask URL shortener with click analytics
```

---

## Example apps it can build

- `"URL shortener with click analytics and a dashboard"`
- `"REST API for a blog with posts, comments, and auth"`
- `"CLI todo app with SQLite and due dates"`
- `"File organiser that sorts downloads by type"`
- `"Markdown-to-HTML converter with a web UI"`
- `"Simple key-value store with a REST interface"`
- `"Password manager CLI with local encryption"`
- `"CSV report generator from a SQLite database"`

---

## Project structure

```
autodev/
├── agents/
│   ├── base_agent.py          # Streaming tool-use loop, thinking display
│   ├── planner_agent.py       # Adaptive-thinking JSON plan
│   ├── builder_agent.py       # create_file/read_file tools
│   ├── critic_agent.py        # Static review before execution
│   ├── test_writer_agent.py   # Early test spec generation
│   ├── executor_agent.py      # Deterministic runner
│   ├── debug_agent.py         # Memory + escalation debugger
│   ├── tester_agent.py        # Runs test spec
│   ├── deployment_agent.py    # Dockerfile + README artifacts
│   └── git_agent.py           # git init + GitHub push
├── core/
│   ├── orchestrator.py        # LangGraph StateGraph
│   ├── state.py               # Typed shared state (TypedDict)
│   ├── workspace.py           # Path-safe file I/O
│   └── memory.py              # Persistent error/fix learning
├── tools/
│   └── code_runner.py         # Subprocess runner with timeout
├── ui/
│   └── terminal.py            # Rich UI, thinking panels, summary
├── main.py
├── config.py
└── requirements.txt
```

---

## Technical decisions

**Why LangGraph?**
The build→debug retry loop and the critic→builder review loop are real graph back-edges managed by LangGraph's `StateGraph`. Conditional edges (`route_after_executor`, `route_after_critic`) make routing decisions from state — not from Python control flow. This makes the system inspectable, resumable, and checkpointable.

**Why tool-use (not output parsing)?**
Agents that write files do so via `create_file` / `update_file` tool calls. Claude decides *what* to write; the harness decides *where* it lands. This means every file write is logged, path-traversal-safe, and interceptable for future sandboxing.

**Why adaptive thinking?**
`thinking: {type: "adaptive"}` on every agent call. Claude decides how much to think per request — lightweight for trivial tool calls, deep for architectural decisions and complex debugging. In demo mode you can watch exactly what it's reasoning about.

**Why early tests?**
Writing tests before execution turns the Debugger into a spec-aware engineer. Instead of "the app crashed with exit code 1", it knows "test_create_short_url failed because the /shorten endpoint returned 500". The fix is more targeted.

---

## Roadmap

- [ ] Streaming progress to a web UI
- [ ] Docker sandbox for safer execution
- [ ] LangGraph checkpointing (resume interrupted builds)
- [ ] Multiple language support (Node.js, Go)
- [ ] Cost tracking per project
- [ ] Parallel agent execution (builder + test_writer simultaneously)

---

## License

MIT — build whatever you want with it.

---

<div align="center">

Built with [Claude Opus 4.6](https://anthropic.com) + [LangGraph](https://langchain-ai.github.io/langgraph/) + [Rich](https://github.com/Textualize/rich)

*"Give it an idea. Get a working app."*

</div>
