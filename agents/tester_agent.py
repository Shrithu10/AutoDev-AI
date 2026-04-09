"""
TesterAgent — validates a working application.

After the Executor succeeds, this agent:
  1. Reviews the source code
  2. Writes pytest tests covering core functionality
  3. Runs them via the CodeRunner
  4. Reports pass/fail counts

If test_command is null in the plan, it writes its own tests.

Tools:
  read_file(path)
  create_file(path, content)
  list_files()
"""

from __future__ import annotations

from pathlib import Path

from agents.base_agent import BaseAgent
from core.state import AutoDevState, make_event
from core.workspace import Workspace
from tools.code_runner import CodeRunner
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
        "description": "Write a test file (e.g. tests/test_app.py).",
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
        "description": "List workspace files.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM_PROMPT = """You are a QA engineer writing tests for a newly built application.

Your job:
1. Read the project's source files.
2. Write clear pytest tests that cover the core functionality.
3. Save them to tests/test_main.py (create tests/ directory via path).
4. Tests should be self-contained and not require a running server for unit tests.
5. For Flask apps, use app.test_client() — import the app object directly.
6. After writing tests, respond with: "Tests written."

Rules:
- Import from the project's modules, not absolute paths.
- Use pytest — no unittest.
- Each test function must start with test_.
- Keep tests simple and focused — 5-10 tests is enough.
- If the app needs a DB, set it up in a pytest fixture with tmp_path.
"""


class TesterAgent(BaseAgent):
    name = "Tester"
    system = SYSTEM_PROMPT
    tools = TOOLS

    def test(self, workspace: Workspace, plan: dict) -> dict:
        console.print(f"\n[bold cyan]🧪 Tester[/bold cyan] writing and running tests...")
        self._workspace = workspace

        snapshot = workspace.snapshot(max_chars_per_file=2000)
        prompt = (
            f"Project: **{plan.get('project_name')}**\n"
            f"Entry point: `{plan.get('entry_point')}`\n\n"
            f"Source files:\n{snapshot}\n\n"
            "Write tests for this project."
        )
        self.run_with_tools(prompt, context=workspace)

        # Run the tests
        test_cmd = plan.get("test_command") or "python -m pytest tests/ -v --tb=short"
        runner = CodeRunner(Path(str(workspace)))
        result = runner.run(test_cmd)

        output = result.get("stdout", "") + result.get("stderr", "")
        passed, failed, errors = _parse_pytest_output(output)

        success = result["success"] and failed == 0 and errors == 0

        if success:
            console.print(f"  [green]✓[/green] {passed} tests passed")
            self.emit_log(f"{passed} tests passed")
        else:
            console.print(f"  [yellow]⚠[/yellow]  {passed} passed, {failed} failed, {errors} errors")
            self.emit_log(f"{passed} passed, {failed} failed, {errors} errors")

        return {
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "output": output[:2000],
            "success": success,
        }

    def _dispatch_tool(self, name: str, inp: dict, ctx: Workspace) -> str:
        if name == "read_file":
            return ctx.read_file(inp["path"])
        if name == "create_file":
            result = ctx.create_file(inp["path"], inp["content"])
            console.print(f"    [dim]  test:[/dim] {inp['path']}")
            return result
        if name == "list_files":
            return "\n".join(ctx.list_files())
        return f"Unknown: {name}"


# ── LangGraph node ───────────────────────────────────────────────────────────

def tester_node(state: AutoDevState) -> dict:
    workspace = Workspace(state["plan"]["project_name"])
    agent = TesterAgent()
    agent.emit_agent_start()
    agent.emit_log("Running pytest tests...")
    result = agent.test(workspace, state["plan"])

    agent.emit_agent_done(
        status="success" if result["success"] else "warning",
        stats={"passed": result["passed"], "failed": result["failed"]},
    )
    return {
        "test_result": result,
        "phase": "deploying",
        "events": [
            make_event(
                "Tester",
                f"{result['passed']} passed, {result['failed']} failed",
                "info" if result["success"] else "warning",
            )
        ],
    }


# ── Helper ───────────────────────────────────────────────────────────────────

def _parse_pytest_output(output: str) -> tuple[int, int, int]:
    """Extract pass/fail/error counts from pytest output."""
    import re
    # "3 passed, 1 failed, 0 errors"
    m = re.search(
        r"(\d+) passed(?:,\s*(\d+) failed)?(?:,\s*(\d+) error)?",
        output,
    )
    if m:
        passed = int(m.group(1) or 0)
        failed = int(m.group(2) or 0)
        errors = int(m.group(3) or 0)
        return passed, failed, errors
    # fallback: if "passed" in output, assume ok
    if "passed" in output:
        return 1, 0, 0
    if "failed" in output or "error" in output.lower():
        return 0, 1, 0
    return 0, 0, 0
