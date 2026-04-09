"""
ExecutorAgent — runs the generated project and reports what happened.

This agent is different from the others: it doesn't call Claude.
It's a deterministic runner that:
  1. Installs pip dependencies
  2. Runs any setup_steps (e.g. database initialisation)
  3. Runs the entry_point command
  4. Returns a structured ExecutionResult

The result is then used by the Orchestrator to decide: success → test,
failure → debug.
"""

from __future__ import annotations

from pathlib import Path

from core import events as _ev
from core.state import AutoDevState, make_event
from tools.code_runner import CodeRunner
from ui.terminal import console


class ExecutorAgent:
    name = "Executor"

    def execute(
        self,
        workspace_path: str,
        plan: dict,
    ) -> dict:
        """
        Run the project. Returns an execution_result dict.
        """
        runner = CodeRunner(Path(workspace_path))

        # 1. Install dependencies
        deps = plan.get("dependencies", [])
        if deps:
            console.print(
                f"\n[bold yellow]⚡ Executor[/bold yellow] "
                f"installing {len(deps)} packages: {', '.join(deps[:5])}"
                + (" ..." if len(deps) > 5 else "")
            )
            _ev.emit({"type": "log", "agent": "Executor", "message": f"Installing: {', '.join(deps[:5])}" + (" ..." if len(deps) > 5 else "")})
            ok, install_out = runner.install_dependencies(deps)
            if not ok:
                console.print(f"  [red]✗[/red] pip install failed")
                _ev.emit({"type": "log", "agent": "Executor", "message": "pip install failed"})
                return _failed_result(
                    entry_point="pip install",
                    stderr=install_out,
                    stdout="",
                )
            _ev.emit({"type": "log", "agent": "Executor", "message": "Packages installed successfully"})
            console.print("  [green]✓[/green] packages installed")

        # 2. Setup steps (e.g. init_db.py)
        for step in plan.get("setup_steps", []):
            console.print(
                f"\n[bold yellow]⚡ Executor[/bold yellow] setup: [cyan]{step}[/cyan]"
            )
            result = runner.run(step)
            if not result["success"]:
                console.print(f"  [red]✗[/red] setup step failed: {step}")
                return result

        # 3. Run the main entry point
        entry = plan.get("entry_point", "python app.py")
        console.print(
            f"\n[bold yellow]⚡ Executor[/bold yellow] "
            f"running: [cyan]{entry}[/cyan]"
        )
        _ev.emit({"type": "log", "agent": "Executor", "message": f"Starting: {entry}"})
        result = runner.run(entry)

        if result["success"]:
            console.print(
                f"  [green]✓[/green] exited cleanly "
                f"({result['duration_seconds']:.1f}s)"
            )
            _ev.emit({"type": "log", "agent": "Executor", "message": f"Application started successfully ({result['duration_seconds']:.1f}s)"})
        else:
            console.print(
                f"  [red]✗[/red] exit code {result['exit_code']} "
                f"({result['duration_seconds']:.1f}s)"
            )
            stderr_tail = "\n".join(result["stderr"].splitlines()[-3:])
            if stderr_tail.strip():
                console.print(f"  [dim]{stderr_tail}[/dim]")
                _ev.emit({"type": "log", "agent": "Executor", "message": f"Error: {stderr_tail[:120]}"})

        return result


# ── LangGraph node ───────────────────────────────────────────────────────────

def executor_node(state: AutoDevState) -> dict:
    _ev.emit({"type": "agent_start", "agent": "Executor"})
    agent = ExecutorAgent()
    result = agent.execute(state["workspace_path"], state["plan"])

    level = "info" if result["success"] else "error"
    msg = (
        f"Execution {'succeeded' if result['success'] else 'failed'} "
        f"(exit {result['exit_code']})"
    )

    _ev.emit({
        "type": "agent_done",
        "agent": "Executor",
        "status": "success" if result["success"] else "error",
        "verdict": None,
        "trace": [],
        "stats": None,
    })
    return {
        "execution_result": result,
        "iteration": state.get("iteration", 0) + 1,
        "phase": "testing" if result["success"] else "debugging",
        "events": [make_event("Executor", msg, level)],
    }


# ── Internal helper ──────────────────────────────────────────────────────────

def _failed_result(entry_point: str, stderr: str, stdout: str) -> dict:
    return {
        "success": False,
        "stdout": stdout,
        "stderr": stderr,
        "exit_code": 1,
        "entry_point": entry_point,
        "duration_seconds": 0.0,
    }
