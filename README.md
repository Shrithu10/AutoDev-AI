<div align="center">

# AutoDev AI

**A multi-agent AI system that takes a plain-English idea and produces a working, tested, deployable application.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Claude](https://img.shields.io/badge/Powered%20by-Claude%20Opus%204.6-CC785C?style=for-the-badge&logo=anthropic&logoColor=white)](https://anthropic.com)
[![LangGraph](https://img.shields.io/badge/Orchestrated%20by-LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

</div>

---

```
$ python main.py "Build a URL shortener with click analytics"

Planner     -> Designed Flask + SQLite architecture
Builder     -> Wrote 6 source files
Critic      -> Caught 2 critical bugs before execution
TestWriter  -> Generated 8 pytest tests as a spec
Executor    -> App started successfully
Tester      -> 8/8 tests passed
Deployer    -> Dockerfile + README + .env.example created

COMPLETE in 47 seconds
```

---

## Overview

AutoDev AI is not a code generator. It is a self-correcting engineering system — a pipeline of specialised AI agents that collaborate through a structured LangGraph workflow to build, review, run, debug, test, and deploy software autonomously.

| Code Generator | AutoDev AI |
|---|---|
| Writes code once | Writes, reviews, fixes, retries |
| Bugs discovered at runtime | Critic catches issues before execution |
| No memory of past failures | Memory layer learns from every error |
| You write the tests | Tests generated early as a functional spec |
| You handle deployment | Produces Dockerfile and README automatically |

---

## Architecture

```
START
  |
Planner       adaptive thinking -> structured JSON plan
  |
Builder       tool calls -> writes all source files
  |
Critic   --(issues found)--> Builder   (max 2 cycles)
  |
  +--(approved)-->
                 TestWriter    writes tests as a spec before execution
                     |
                 Executor      pip install -> run
                     |
          +----------+----------+
          |                     |
       success               failure
          |                     |
       Tester              Debugger    memory + escalation logic
          |                     |
       Deployer                 +--> Executor (retry loop)
          |
       Git (optional: --github)
          |
         END
```

The graph has two real back-edges managed by LangGraph — `critic -> builder` and `debugger -> executor` — forming proper retry loops. All agents share a typed `StateGraph` state so every decision is auditable.

---

## Agents

### Planner
Uses adaptive thinking on `claude-opus-4-6` to reason through architecture trade-offs before producing a strict JSON plan covering tech stack, file list, entry point, dependencies, and setup steps. Every downstream agent builds from this single source of truth.

### Builder
Equipped with `create_file`, `read_file`, and `list_files` tools. Claude decides what to write — there are no templates. On subsequent passes it accepts a structured issue list from the Critic and applies targeted fixes before rewriting.

### Critic
Reviews all generated code before it runs. Catches missing imports, undefined variables, incorrect framework usage, database tables used before creation, and path assumptions that break at runtime. Returns `APPROVED` or `NEEDS_FIXES` with a structured issue list. Critical issues route back to the Builder. This single step significantly reduces debug cycles.

### TestWriter
Writes `tests/test_main.py` before the app is executed. These tests act as a functional spec. When the Debugger runs, it receives the test file alongside the runtime error — it knows what the code was supposed to do, not just that it crashed.

### Executor
Deterministic runner. Installs pip packages, runs setup steps, then launches the entry point. Returns a structured result with stdout, stderr, exit code, and duration. A timeout is treated as a successful start since server processes do not exit cleanly.

### Debugger
The most sophisticated agent in the system.

1. **Memory injection** — queries `MemoryStore` for past errors matching the current failure. If the same error was fixed in a previous session, Claude sees what worked.
2. **Error fingerprinting** — hashes the root traceback line to detect repeated failures across iterations.
3. **Escalation** — same error twice triggers a full rewrite of the affected file. Same error three times triggers a rewrite of all core files.
4. **Persistence** — records every error and fix in memory for future projects.

### Tester
Runs the spec written by TestWriter. Reports pass/fail counts. Surfaced in the final summary.

### Deployer
Generates production-ready artifacts: `Dockerfile`, `docker-compose.yml`, project `README.md`, and `.env.example`.

### GitAgent
Runs `git init`, writes `.gitignore`, and commits. With `--github --github-token`, creates a public GitHub repository via the REST API and pushes.

---

## Memory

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
          "summary": "Added flask import to app.py",
          "files": ["app.py"],
          "outcome": "resolved"
        }
      ]
    }
  }
}
```

Human-readable JSON. Persists across runs. The Debugger's effectiveness improves with use — past fixes are injected directly into the prompt when a matching error is detected.

---

## Installation

```bash
git clone https://github.com/Shrithu10/AutoDev-AI.git
cd AutoDev-AI

pip install -r requirements.txt

export ANTHROPIC_API_KEY=sk-ant-...
```

**Requirements:** Python 3.11+, `anthropic>=0.40.0`, `langgraph>=0.2.0`, `rich>=13.7.0`

---

## Usage

```bash
# Build from an idea
python main.py "Build a URL shortener with click analytics"

# Increase the debug budget
python main.py "Build a REST API for a blog with authentication" --max-iter 8

# Show Claude's thinking blocks as they stream
python main.py "Build a CLI expense tracker" --demo

# Push to GitHub after build
python main.py "Build a weather dashboard" --github --github-token ghp_xxx

# Interactive prompt
python main.py --interactive
```

### Flags

| Flag | Default | Description |
|---|---|---|
| `idea` | — | The app to build |
| `--max-iter N` | `6` | Max build/debug cycles |
| `--demo` | off | Stream Claude's thinking blocks live |
| `--github` | off | Auto-push to GitHub after deploy |
| `--github-token` | `$GITHUB_TOKEN` | GitHub personal access token |
| `--interactive` | off | Prompt for idea at runtime |

---

## Example prompts

- `"URL shortener with click analytics and a dashboard"`
- `"REST API for a blog with posts, comments, and authentication"`
- `"CLI todo app with SQLite and due dates"`
- `"File organiser that sorts a downloads folder by file type"`
- `"Simple key-value store with a REST interface"`
- `"CSV report generator from a SQLite database"`

---

## Project structure

```
autodev/
├── agents/
│   ├── base_agent.py          # Streaming tool-use loop
│   ├── planner_agent.py       # JSON plan via adaptive thinking
│   ├── builder_agent.py       # File-writing tools
│   ├── critic_agent.py        # Static review before execution
│   ├── test_writer_agent.py   # Early test spec
│   ├── executor_agent.py      # Subprocess runner
│   ├── debug_agent.py         # Memory-augmented debugger
│   ├── tester_agent.py        # Runs test spec
│   ├── deployment_agent.py    # Dockerfile and README generation
│   └── git_agent.py           # Git commit and GitHub push
├── core/
│   ├── orchestrator.py        # LangGraph StateGraph
│   ├── state.py               # Typed shared state
│   ├── workspace.py           # Path-safe file I/O
│   └── memory.py              # Persistent error learning
├── tools/
│   └── code_runner.py         # Subprocess execution
├── ui/
│   └── terminal.py            # Terminal output
├── main.py
├── config.py
└── requirements.txt
```

---

## Design decisions

**LangGraph for orchestration.**
The retry loops are real graph back-edges, not Python control flow. Conditional edges read from state to make routing decisions. This makes the system inspectable and checkpointable.

**Tool-use for file writes.**
Agents write files via structured tool calls, not string output parsing. Every write is logged and path-traversal-safe. Claude decides the content; the harness controls where it lands.

**Adaptive thinking on every call.**
`thinking: {type: "adaptive"}` lets Claude decide how much to reason per request — minimal for simple tool calls, deep for architecture and debugging. In `--demo` mode the thinking streams to the terminal.

**Tests before execution.**
Writing tests before running the app gives the Debugger a functional spec. The fix target becomes precise rather than speculative.

---

## Roadmap

- [ ] Web UI with streaming progress
- [ ] Docker sandbox for isolated execution
- [ ] LangGraph checkpointing to resume interrupted builds
- [ ] Node.js and Go project support
- [ ] Per-project cost tracking
- [ ] Parallel agent execution

---

## License

MIT
