"""
TestWriterAgent — writes tests BEFORE the app is executed.

Why early tests matter
──────────────────────
Writing tests after success tells you if things still work.
Writing tests before execution gives the Debugger a spec:
  "Here's what the code is supposed to do — now figure out why it isn't."

The Debugger receives both the runtime error AND the test file, making
it far more targeted.  This is test-driven debugging.

The Tester agent (later) just runs these tests; it doesn't re-write them.
"""

from __future__ import annotations

from agents.base_agent import BaseAgent
from core.state import AutoDevState, make_event
from core.workspace import Workspace
from ui.terminal import console

TOOLS = [
    {
        "name": "read_file",
        "description": "Read a source file to understand what to test.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "create_file",
        "description": "Write a test file (tests/test_main.py).",
        "input_schema": {
            "type": "object",
            "properties": {
                "path":    {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_files",
        "description": "List workspace files.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM_PROMPT = """You are a QA engineer writing EARLY tests (before the app runs).

Your tests act as a SPECIFICATION — they define what the code must do.

Rules:
1. Read the source files first to understand the structure.
2. Write tests to tests/test_main.py.
3. Use pytest. Every test function starts with test_.
4. For Flask apps, use app.test_client() — import the app object directly.
5. For DB-dependent tests, use tmp_path fixture to create a temp DB.
6. Write 5–10 focused tests covering the core functionality.
7. Tests must be self-contained (no external server needed).
8. Keep tests simple — they're a spec, not an exhaustive suite.
9. After writing, respond: "Tests written to tests/test_main.py"
"""


class TestWriterAgent(BaseAgent):
    name = "TestWriter"
    system = SYSTEM_PROMPT
    tools = TOOLS

    def write_tests(self, workspace: Workspace, plan: dict) -> str | None:
        console.print(
            f"\n[bold cyan]📋 TestWriter[/bold cyan] generating test spec..."
        )
        before = set(workspace.list_files())

        snapshot = workspace.snapshot(max_chars_per_file=2000)
        prompt = (
            f"Project: **{plan.get('project_name')}**\n"
            f"Entry point: `{plan.get('entry_point')}`\n\n"
            f"Source files:\n{snapshot}\n\n"
            "Write the test spec."
        )
        self.run_with_tools(prompt, context=workspace)

        after = set(workspace.list_files())
        new = after - before
        test_file = next((f for f in new if "test" in f), None)

        if test_file:
            console.print(f"  [green]✓[/green] Tests written → {test_file}")
        else:
            console.print("  [yellow]⚠[/yellow]  No test file created")

        return test_file

    def _dispatch_tool(self, name: str, inp: dict, ctx: Workspace) -> str:
        if name == "read_file":
            return ctx.read_file(inp["path"])
        if name == "create_file":
            r = ctx.create_file(inp["path"], inp["content"])
            console.print(f"    [dim]  spec:[/dim] {inp['path']}")
            return r
        if name == "list_files":
            return "\n".join(ctx.list_files())
        return f"Unknown: {name}"


# ── LangGraph node ───────────────────────────────────────────────────────────

def test_writer_node(state: AutoDevState) -> dict:
    workspace = Workspace(state["plan"]["project_name"])
    agent = TestWriterAgent()
    agent.emit_agent_start()
    agent.emit_log("Reading source files...")
    test_file = agent.write_tests(workspace, state["plan"])

    if test_file:
        agent.emit_log(f"Test spec written → {test_file}")
    agent.emit_agent_done(status="success")
    return {
        "tests_written": test_file is not None,
        "phase": "executing",
        "events": [
            make_event(
                "TestWriter",
                f"Test spec written: {test_file}" if test_file else "No tests written",
            )
        ],
    }
