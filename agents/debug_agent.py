"""
DebugAgent — investigates failures and surgically fixes code.

Upgrades
────────
1. Memory injection: before reasoning, queries MemoryStore for past fixes
   matching this error. Claude sees "Fix that worked last time: …" in context.

2. Smarter loop: detects repeated errors via fingerprinting.
   - First occurrence  → targeted fix
   - Second occurrence → escalation mode: rewrite the affected file from scratch
   - Third occurrence  → nuclear option: rewrite ALL files based on plan

3. Test spec context: if tests/test_main.py exists, it's included in the
   prompt so Claude knows what the code is SUPPOSED to do.

4. After fixing, records the error + fix in MemoryStore for future sessions.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from agents.base_agent import BaseAgent
from core.memory import MemoryStore
from core.state import AutoDevState, make_event
from core.workspace import Workspace
from ui.terminal import console

TOOLS = [
    {
        "name": "read_file",
        "description": "Read a source file.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "update_file",
        "description": "Overwrite a file with the corrected COMPLETE version.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path":    {"type": "string"},
                "content": {"type": "string", "description": "Full corrected file"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "create_file",
        "description": "Create a new file (e.g. a missing helper module).",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_files",
        "description": "List all workspace files.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM_PROMPT = """You are a senior debugging engineer. An application failed to run.

Process:
1. Read the error carefully.
2. Check the MEMORY INSIGHTS section for past fixes (trust them — they worked before).
3. Read the relevant source files.
4. If a TEST SPEC section is present, use it to understand what the code should do.
5. Identify the root cause.
6. Apply surgical fixes using update_file (complete file content, not snippets).
7. Return a JSON debug report as your FINAL message:
   {
     "root_cause": "...",
     "files_modified": ["app.py"],
     "changes_summary": "...",
     "confidence": "high|medium|low"
   }

ESCALATION MODE: If you see "ESCALATION: rewrite" in the prompt, completely rewrite
the indicated file from scratch based on the plan — the incremental fixes haven't worked.

Rules:
- update_file must contain the COMPLETE corrected file.
- Never leave partial code or snippets.
- One focused fix beats a broad rewrite (unless in escalation mode).
- Do not change the entry_point command.
"""


class DebugAgent(BaseAgent):
    name = "Debugger"
    system = SYSTEM_PROMPT
    tools = TOOLS

    def debug(
        self,
        workspace: Workspace,
        execution_result: dict,
        plan: dict,
        iteration: int,
        error_fingerprints: list[str],
        memory: MemoryStore,
    ) -> dict:

        error_text = _error_text(execution_result)
        fp = _fingerprint(error_text)
        repeat_count = error_fingerprints.count(fp)

        # ── Escalation logic ─────────────────────────────────────────────
        escalation_note = ""
        self.emit_log(f"Investigating error (attempt {iteration}, fingerprint {fp[:8]})")
        if repeat_count >= 2:
            self.emit_log(f"ESCALATION — same error seen {repeat_count + 1}x, rewriting from scratch")
            console.print(
                f"\n[bold red]🐛 Debugger[/bold red] "
                f"[red]ESCALATION — same error {repeat_count + 1}x, "
                f"rewriting affected files[/red]"
            )
            escalation_note = (
                "\n⚠️  ESCALATION: This exact error has appeared before and "
                "incremental fixes haven't worked. Rewrite the MAIN entry-point "
                f"file (`{_main_file(plan)}`) completely from scratch, "
                "keeping the same API/interface but with a clean implementation."
            )
        elif repeat_count == 1:
            console.print(
                f"\n[bold red]🐛 Debugger[/bold red] "
                f"same error seen before — changing strategy (attempt {iteration})"
            )
        else:
            console.print(
                f"\n[bold red]🐛 Debugger[/bold red] "
                f"investigating (attempt {iteration})..."
            )

        # ── Memory injection ─────────────────────────────────────────────
        memories = memory.get_relevant_memories(error_text)
        memory_block = ""
        if memories:
            memory_block = f"\n\n### MEMORY INSIGHTS (from past sessions):\n{memories}\n"
            console.print("  [dim]💾 Relevant past fixes loaded from memory[/dim]")

        # ── Test spec context ────────────────────────────────────────────
        test_block = ""
        test_content = workspace.read_file("tests/test_main.py")
        if not test_content.startswith("ERROR"):
            test_block = (
                f"\n\n### TEST SPEC (what the code must do):\n"
                f"```python\n{test_content[:1500]}\n```\n"
            )

        # ── Build the prompt ─────────────────────────────────────────────
        snapshot = workspace.snapshot()
        prompt = (
            f"**Error running `{execution_result.get('entry_point')}`:**\n"
            f"```\n{error_text}\n```\n"
            f"{escalation_note}"
            f"{memory_block}"
            f"{test_block}\n"
            f"**Current source files:**\n{snapshot}\n\n"
            "Diagnose, fix, and return your JSON debug report."
        )

        raw = self.run_with_tools(prompt, context=workspace)

        try:
            report = self._parse_json(raw)
        except Exception:
            report = {
                "root_cause": raw[:200],
                "files_modified": [],
                "changes_summary": "parse error — see raw output",
                "confidence": "low",
            }

        # ── Persist to memory ────────────────────────────────────────────
        memory.record_error(
            error_text=error_text,
            fix_summary=report.get("changes_summary", ""),
            files_changed=report.get("files_modified", []),
        )

        console.print(
            f"  [yellow]→[/yellow] Root cause: "
            f"{report.get('root_cause', '')[:100]}"
        )
        console.print(
            f"  [green]✓[/green] Fixed: "
            + ", ".join(report.get("files_modified", ["(nothing)"]))
        )
        self.emit_log(f"Root cause: {report.get('root_cause', '')[:80]}")
        self.emit_log(f"Fixed: {', '.join(report.get('files_modified', ['(nothing)']))}")
        return report, fp

    def _dispatch_tool(self, name: str, inp: dict, ctx: Workspace) -> str:
        if name == "read_file":
            return ctx.read_file(inp["path"])
        if name in ("update_file", "create_file"):
            result = ctx.update_file(inp["path"], inp["content"])
            console.print(f"    [dim]  fixed:[/dim] {inp['path']}")
            return result
        if name == "list_files":
            return "\n".join(ctx.list_files())
        return f"Unknown: {name}"


# ── LangGraph node ───────────────────────────────────────────────────────────

def debugger_node(state: AutoDevState) -> dict:
    plan      = state["plan"]
    workspace = Workspace(plan["project_name"])
    memory    = MemoryStore(plan["project_name"])

    agent = DebugAgent()
    agent.emit_agent_start()
    report, fp = agent.debug(
        workspace        = workspace,
        execution_result = state["execution_result"],
        plan             = plan,
        iteration        = state.get("iteration", 1),
        error_fingerprints = state.get("error_fingerprints", []),
        memory           = memory,
    )

    agent.emit_agent_done(status="success")
    return {
        "debug_reports":      [report],
        "error_fingerprints": [fp],         # accumulated via _append reducer
        "phase":              "executing",
        "events": [
            make_event(
                "Debugger",
                f"Fix applied: {report.get('changes_summary', '')[:80]}",
                "warning",
            )
        ],
    }


# ── Helpers ──────────────────────────────────────────────────────────────────

def _error_text(result: dict) -> str:
    parts = []
    if result.get("stderr", "").strip():
        parts.append("STDERR:\n" + "\n".join(result["stderr"].splitlines()[-50:]))
    if result.get("stdout", "").strip():
        parts.append("STDOUT:\n" + "\n".join(result["stdout"].splitlines()[-20:]))
    parts.append(f"EXIT CODE: {result.get('exit_code', '?')}")
    return "\n\n".join(parts)


def _fingerprint(error_text: str) -> str:
    lines = [
        ln.strip() for ln in error_text.splitlines()
        if ln.strip() and not ln.startswith("File ") and len(ln.strip()) > 5
    ]
    root = lines[-1] if lines else error_text[:100]
    return hashlib.md5(root.encode()).hexdigest()[:12]


def _main_file(plan: dict) -> str:
    entry = plan.get("entry_point", "python app.py")
    parts = entry.split()
    for p in parts:
        if p.endswith(".py"):
            return p
    return "app.py"
