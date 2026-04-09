"""
PlannerAgent — thinks like a system architect.

Given the user's idea, it produces a structured JSON ProjectPlan that every
downstream agent builds from. It uses adaptive thinking so Claude can reason
through architecture trade-offs before committing to a plan.

No tools needed here — pure reasoning → structured JSON output.
"""

from __future__ import annotations

import json

from agents.base_agent import BaseAgent
from core.state import AutoDevState, make_event
from ui.terminal import console


SYSTEM_PROMPT = """You are a senior software architect at a top tech company.
Your job: take a user's app idea and produce a concrete, buildable implementation plan.

You MUST respond with a single JSON object (no markdown fences, no prose outside it).

JSON schema:
{
  "project_name": "snake_case_name",
  "description": "1-2 sentence summary",
  "tech_stack": ["Python 3", "Flask", ...],
  "dependencies": ["flask", "sqlite3", ...],   // pip packages only
  "files": [
    {"path": "app.py", "description": "Main Flask app", "type": "main"},
    {"path": "models.py", "description": "DB models", "type": "module"},
    ...
  ],
  "entry_point": "python app.py",              // exact shell command to run
  "test_command": "python -m pytest tests/",   // or null
  "setup_steps": ["python init_db.py"],        // pre-run shell commands, or []
  "architecture_notes": "brief design rationale"
}

Rules:
- Prefer simple, working solutions over clever ones.
- Use standard library + minimal dependencies.
- Always include an entry_point that starts the app.
- For web apps use Flask (not FastAPI) unless the idea specifically needs async.
- For CLIs, use argparse from stdlib.
- The entry_point must be a command that can run without user interaction.
- If a DB is needed, use SQLite (stdlib sqlite3) — not Postgres.
- Do NOT include "pip install" in entry_point or setup_steps; dependencies
  are installed separately before running.
"""


class PlannerAgent(BaseAgent):
    name = "Planner"
    system = SYSTEM_PROMPT
    tools = []  # Pure reasoning — no tool calls needed

    def plan(self, idea: str) -> dict:
        """Generate a project plan for the given idea."""
        console.print(f"\n[bold blue]🧠 Planner[/bold blue] analyzing idea...")
        self.emit_log(f"Analyzing: '{idea}'")
        self.emit_log("Evaluating framework options...")

        prompt = (
            f"User's idea: {idea}\n\n"
            "Produce the implementation plan as a single JSON object."
        )
        raw = self.run_once(prompt)

        try:
            plan = json.loads(raw)
        except json.JSONDecodeError:
            plan = self._parse_json_response(raw)

        self.emit_log(f"Selected stack: {', '.join(plan.get('tech_stack', [])[:3])}")
        self.emit_log(f"Plan: {len(plan.get('files', []))} files, entry: {plan.get('entry_point', '?')}")
        console.print(
            f"  [green]✓[/green] Plan: [bold]{plan.get('project_name')}[/bold] "
            f"— {plan.get('description', '')[:80]}"
        )
        return plan


# ── LangGraph node ──────────────────────────────────────────────────────────

def planner_node(state: AutoDevState) -> dict:
    """LangGraph node: runs the Planner and updates state."""
    agent = PlannerAgent()
    agent.emit_agent_start()
    plan = agent.plan(state["idea"])

    agent.emit_agent_done(status="success")
    return {
        "plan": plan,
        "phase": "building",
        "events": [make_event("Planner", f"Plan created: {plan.get('project_name')}")],
    }
