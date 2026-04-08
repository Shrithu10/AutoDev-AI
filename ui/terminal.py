"""
Terminal UI — Rich-powered cinematic output for AutoDev AI.

Upgrades
────────
• show_thinking_block()  — renders Claude's <thinking> as a collapsible panel
• Demo mode             — slower, dramatic reveal with colour-coded phases
• print_graph_map()     — shows the LangGraph topology at startup
• Richer summary panel  — shows memory, critic cycles, git URL
"""

from __future__ import annotations

import time

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

console = Console()

_PHASE_META: dict[str, tuple[str, str, str]] = {
    "planner":     ("🧠", "blue",    "Planner"),
    "builder":     ("🛠 ", "green",   "Builder"),
    "critic":      ("🔍", "white",   "Critic"),
    "test_writer": ("📋", "cyan",    "TestWriter"),
    "executor":    ("⚡", "yellow",  "Executor"),
    "debugger":    ("🐛", "red",     "Debugger"),
    "tester":      ("🧪", "cyan",    "Tester"),
    "deployer":    ("🚀", "magenta", "Deployer"),
    "git":         ("📦", "blue",    "GitAgent"),
}


# ── Phase headers ─────────────────────────────────────────────────────────────

def print_phase_header(node_name: str, phase: str = "") -> None:
    import config
    meta = _PHASE_META.get(node_name, ("•", "white", node_name.title()))
    icon, colour, label = meta

    if config.DEMO_MODE:
        time.sleep(0.3)
        console.print()

    console.rule(f"[bold {colour}]{icon}  {label}[/bold {colour}]")


def style_agent(name: str) -> str:
    meta = _PHASE_META.get(name.lower(), ("•", "white", name))
    icon, colour, label = meta
    return f"[bold {colour}]{icon} {label}[/bold {colour}]"


# ── Thinking block display (demo mode) ───────────────────────────────────────

def show_thinking_block(agent_name: str, thinking: str) -> None:
    """
    Render a Claude thinking block as a dim panel.
    Only shown when SHOW_THINKING or DEMO_MODE is on.
    """
    import config
    if not (config.SHOW_THINKING or config.DEMO_MODE):
        return
    if not thinking.strip():
        return

    # Truncate very long thoughts for readability
    display = thinking.strip()
    if len(display) > 800:
        display = display[:800] + "\n[dim]… (truncated)[/dim]"

    console.print(
        Panel(
            f"[dim italic]{display}[/dim italic]",
            title=f"[dim]💭 {agent_name} — internal reasoning[/dim]",
            border_style="dim blue",
            box=box.MINIMAL,
            padding=(0, 1),
        )
    )


# ── Graph topology map ────────────────────────────────────────────────────────

def print_graph_map() -> None:
    """Print the LangGraph node topology as an ASCII tree."""
    console.print()
    tree = Tree("[bold blue]AutoDev AI — Agent Graph[/bold blue]")
    plan  = tree.add("[blue]🧠 Planner[/blue]")
    build = plan.add("[green]🛠  Builder[/green]")
    crit  = build.add("[white]🔍 Critic[/white]")
    crit.add("[dim](→ Builder if issues)[/dim]")
    tw    = crit.add("[cyan]📋 TestWriter[/cyan]  ← tests as spec")
    exe   = tw.add("[yellow]⚡ Executor[/yellow]")
    ok    = exe.add("[green]✓ success[/green]")
    ok.add("[cyan]🧪 Tester[/cyan]").add("[magenta]🚀 Deployer[/magenta]").add("[blue]📦 Git[/blue]  (optional)")
    fail  = exe.add("[red]✗ failure[/red]")
    dbg   = fail.add("[red]🐛 Debugger[/red]  (memory + escalation)")
    dbg.add("[dim]→ Executor (retry loop)[/dim]")
    console.print(tree)
    console.print()


# ── Final summary ─────────────────────────────────────────────────────────────

def print_summary(state: dict, elapsed: float) -> None:
    phase  = state.get("phase", "unknown")
    plan   = state.get("plan") or {}
    name   = plan.get("project_name", "project")
    ws     = state.get("workspace_path", "—")
    exec_r = state.get("execution_result") or {}
    test_r = state.get("test_result") or {}
    git_r  = state.get("git_result") or {}
    dbg    = state.get("debug_reports", [])
    dep    = state.get("deployment_files", [])
    critic = state.get("critic_iteration", 0)
    mem    = len(state.get("error_fingerprints", []))

    success = phase == "complete"
    colour  = "green" if success else "red"
    status  = "✓  COMPLETE" if success else "✗  FAILED"

    # Build summary lines
    lines: list[str] = [
        f"[bold]Project:[/bold]        {name}",
        f"[bold]Workspace:[/bold]      {ws}",
        f"[bold]Duration:[/bold]       {elapsed:.1f}s",
        "",
    ]

    if exec_r:
        ok_icon = "[green]✓[/green]" if exec_r.get("success") else "[red]✗[/red]"
        lines.append(
            f"[bold]Execution:[/bold]      {ok_icon} "
            f"exit {exec_r.get('exit_code', '?')} "
            f"({exec_r.get('duration_seconds', 0):.1f}s)"
        )

    if critic:
        lines.append(f"[bold]Critic cycles:[/bold]  {critic}")

    if dbg:
        lines.append(f"[bold]Debug cycles:[/bold]   {len(dbg)}")

    if mem:
        lines.append(f"[bold]Error patterns:[/bold] {mem} recorded to memory")

    if test_r:
        p = test_r.get("passed", 0)
        f = test_r.get("failed", 0)
        lines.append(
            f"[bold]Tests:[/bold]          [green]{p} passed[/green]  "
            f"[red]{f} failed[/red]"
        )

    if dep:
        lines.append(f"[bold]Artifacts:[/bold]      " + ", ".join(dep[:5]))

    if git_r.get("repo_url"):
        lines.append(f"[bold]GitHub:[/bold]         {git_r['repo_url']}")

    if phase == "failed":
        lines += ["", "[red]Pipeline stopped — max debug iterations reached.[/red]"]

    console.print()
    console.print(
        Panel(
            "\n".join(lines),
            title=f"[bold {colour}]{status}[/bold {colour}]",
            border_style=colour,
            box=box.DOUBLE_EDGE,
            padding=(1, 2),
        )
    )

    # Event timeline
    _print_timeline(state)


def _print_timeline(state: dict) -> None:
    events = (state.get("events") or [])[-18:]
    if not events:
        return

    table = Table(
        title="Event Timeline",
        box=box.SIMPLE,
        show_header=True,
        header_style="bold dim",
        padding=(0, 1),
    )
    table.add_column("t(s)",  style="dim", width=6,  no_wrap=True)
    table.add_column("Agent", width=13, no_wrap=True)
    table.add_column("Message")

    start = state.get("started_at", 0)
    for ev in events:
        ts    = f"{ev.get('ts', 0) - start:.1f}"
        agent = ev.get("agent", "")
        msg   = ev.get("message", "")
        level = ev.get("level", "info")
        style = {"error": "red", "warning": "yellow"}.get(level, "")
        table.add_row(ts, agent, Text(msg[:90], style=style))

    console.print(table)
