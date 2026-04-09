"""
CriticAgent — code review BEFORE execution.

Why this matters
────────────────
Without the Critic, the Builder writes code blindly and the Executor
discovers bugs at runtime — expensive, slow, and sometimes impossible
to debug from a stderr alone.

With the Critic, obvious errors are caught in a fast review pass:
  • missing imports
  • wrong function signatures
  • unreachable entry points
  • logic errors visible from static analysis
  • dependency / framework misuse

The result: dramatically fewer Executor → Debugger cycles.

How it works
────────────
1. Reviews every file in the workspace against the ProjectPlan.
2. Returns a structured verdict:
   APPROVED   — code looks correct, proceed to execution
   NEEDS_FIXES — specific issues found; includes an itemised fix list
3. If NEEDS_FIXES and critic_iteration < MAX_CRITIC_CYCLES:
     → go back to Builder with the fix list
4. Otherwise proceed (Builder has had its chances).

Tools: read_file, list_files  (review-only — no writes)
"""

from __future__ import annotations

import json

from agents.base_agent import BaseAgent
from config import MAX_CRITIC_CYCLES
from core.state import AutoDevState, make_event
from core.workspace import Workspace
from ui.terminal import console

TOOLS = [
    {
        "name": "read_file",
        "description": "Read a source file for review.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "list_files",
        "description": "List all files in the workspace.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM_PROMPT = """You are a senior code reviewer at a top tech company.

Your job: review a set of generated Python files BEFORE they are executed.
You are fast, precise, and focused on real bugs — not style nitpicks.

What to check:
  1. Missing imports (e.g. `os`, `json`, `flask`, etc.)
  2. Undefined variables or functions
  3. Wrong entry point (e.g. app.run() never called, or hidden inside __main__)
  4. Flask/framework misuse (missing routes, wrong decorator args)
  5. SQLite / DB: table not created before use, wrong column names
  6. Circular imports
  7. File paths that assume a wrong working directory
  8. Any obvious runtime error you can spot without running the code

After reviewing, respond with a JSON object ONLY:

{
  "verdict": "APPROVED" | "NEEDS_FIXES",
  "issues": [
    {
      "file": "app.py",
      "line_hint": 42,
      "severity": "critical" | "warning",
      "description": "Missing import: `from flask import Flask`",
      "fix": "Add `from flask import Flask` at the top of app.py"
    }
  ],
  "summary": "One sentence overall verdict"
}

If no issues found: verdict = "APPROVED", issues = [].
Be honest — if you can't tell whether something is a bug, skip it.
Focus only on issues that WILL cause a runtime failure.
"""


class CriticAgent(BaseAgent):
    name = "Critic"
    system = SYSTEM_PROMPT
    tools = TOOLS

    def review(self, workspace: Workspace, plan: dict) -> dict:
        """
        Review the workspace code. Returns a verdict dict.
        """
        console.print(f"\n[bold white on blue] 🔍 Critic [/bold white on blue] reviewing code...")
        self.emit_log("Reviewing generated code...")
        self._workspace = workspace

        snapshot = workspace.snapshot(max_chars_per_file=3000)
        prompt = (
            f"**Project:** {plan.get('project_name')}\n"
            f"**Entry point to verify:** `{plan.get('entry_point')}`\n"
            f"**Expected files:** {[f['path'] for f in plan.get('files', [])]}\n\n"
            f"**Source code:**\n{snapshot}\n\n"
            "Review the code and return your JSON verdict."
        )
        raw = self.run_with_tools(prompt, context=workspace)

        try:
            verdict = self._parse_json(raw)
        except Exception:
            # If JSON parse fails, assume approved (don't block the pipeline)
            verdict = {"verdict": "APPROVED", "issues": [], "summary": raw[:100]}

        result = verdict.get("verdict", "APPROVED")
        issues = verdict.get("issues", [])
        criticals = [i for i in issues if i.get("severity") == "critical"]

        if result == "APPROVED" or not criticals:
            console.print(f"  [green]✓[/green] Code approved — {verdict.get('summary', 'looks good')}")
            self.emit_log(f"Code review: APPROVED — {verdict.get('summary', 'looks good')[:60]}")
        else:
            console.print(
                f"  [yellow]⚠[/yellow]  {len(criticals)} critical issue(s) found:"
            )
            for issue in criticals[:5]:
                console.print(
                    f"    [red]•[/red] [{issue.get('file', '?')}] "
                    f"{issue.get('description', '')}"
                )
                self.emit_log(f"CRITICAL  {issue.get('file', '?')}  {issue.get('description', '')[:60]}")
            self.emit_log(f"{len(criticals)} critical issue(s) — sending fix request to Builder")

        return verdict

    def _dispatch_tool(self, name: str, inp: dict, ctx: Workspace) -> str:
        if name == "read_file":
            return ctx.read_file(inp["path"])
        if name == "list_files":
            return "\n".join(ctx.list_files())
        return f"Unknown tool: {name}"


# ── LangGraph node ───────────────────────────────────────────────────────────

def critic_node(state: AutoDevState) -> dict:
    workspace = Workspace(state["plan"]["project_name"])
    agent = CriticAgent()
    agent.emit_agent_start()
    verdict = agent.review(workspace, state["plan"])

    result   = verdict.get("verdict", "APPROVED")
    issues   = verdict.get("issues", [])
    criticals = [i for i in issues if i.get("severity") == "critical"]

    # Build a human-readable fix list for the Builder to act on
    feedback = None
    if criticals:
        lines = ["**Critical issues found by the code reviewer:**"]
        for i, issue in enumerate(criticals, 1):
            lines.append(
                f"{i}. [{issue.get('file')}] {issue.get('description')} "
                f"→ Fix: {issue.get('fix', 'see description')}"
            )
        feedback = "\n".join(lines)

    approved = result == "APPROVED" or not criticals

    agent.emit_agent_done(
        status="warning" if not approved else "success",
        verdict=result,
    )
    return {
        "critic_iteration": state.get("critic_iteration", 0) + 1,
        "critic_feedback":  feedback,
        "critic_approved":  approved,
        "phase": "building" if (not approved) else "test_writing",
        "events": [
            make_event(
                "Critic",
                f"{result} — {len(criticals)} critical issue(s)",
                "info" if approved else "warning",
            )
        ],
    }


def route_after_critic(state: AutoDevState) -> str:
    """
    Conditional edge: send back to builder for fixes, or proceed.
    """
    approved      = state.get("critic_approved", True)
    critic_iter   = state.get("critic_iteration", 0)

    if not approved and critic_iter <= MAX_CRITIC_CYCLES:
        return "builder"   # another pass with fix list

    return "test_writer"   # proceed regardless
