"""
AutoDev Orchestrator — upgraded LangGraph StateGraph.

Full graph topology
───────────────────

  START
    │
  planner          ← adaptive-thinking architecture plan
    │
  builder ◄────────────────────────────────────────────────────────────┐
    │                                                                   │
  critic ──(NEEDS_FIXES & cycles left)─────────────────────────────────┘
    │
    └──(APPROVED | max critic cycles)──►
                                     test_writer   ← writes test spec early
                                         │
                                     executor      ← pip install + run
                                         │
                          ┌──────────────┴─────────────┐
                          │ success                     │ failure
                          ▼                             ▼
                       tester                       debugger   ←─ memory +
                          │                             │          smarter loop
                          ▼                             │
                       deployer                         └──► executor (retry)
                          │                                  (until max_iter)
                          ▼
                       git_push  (only if use_github flag)
                          │
                         END

Conditional edges
─────────────────
  critic    → builder (NEEDS_FIXES) | test_writer (APPROVED)
  executor  → tester  (success)     | debugger    (failure, retries left)
                                    | END         (failure, exhausted)
  deployer  → git     (use_github)  | END         (no git)
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from agents.builder_agent    import builder_node
from agents.critic_agent     import critic_node, route_after_critic
from agents.debug_agent      import debugger_node
from agents.deployment_agent import deployer_node
from agents.executor_agent   import executor_node
from agents.git_agent        import git_node
from agents.planner_agent    import planner_node
from agents.tester_agent     import tester_node
from agents.test_writer_agent import test_writer_node
from core import events as _ev
from core.state import AutoDevState, initial_state
from ui.terminal import console, print_phase_header, print_summary


# ── Conditional routing ──────────────────────────────────────────────────────

def route_after_executor(state: AutoDevState) -> str:
    result    = state.get("execution_result", {})
    iteration = state.get("iteration", 0)
    max_iter  = state.get("max_iterations", 6)

    if result.get("success"):
        return "tester"

    if iteration < max_iter:
        return "debugger"

    console.print(
        f"\n[bold red]✗ AutoDev exhausted {max_iter} debug cycles.[/bold red]"
    )
    return END


def route_after_deployer(state: AutoDevState) -> str:
    return "git" if state.get("use_github") else END


# ── Graph construction ───────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    g = StateGraph(AutoDevState)

    # Nodes
    g.add_node("planner",     planner_node)
    g.add_node("builder",     builder_node)
    g.add_node("critic",      critic_node)
    g.add_node("test_writer", test_writer_node)
    g.add_node("executor",    executor_node)
    g.add_node("debugger",    debugger_node)
    g.add_node("tester",      tester_node)
    g.add_node("deployer",    deployer_node)
    g.add_node("git",         git_node)

    # Fixed edges
    g.add_edge(START,         "planner")
    g.add_edge("planner",     "builder")
    g.add_edge("builder",     "critic")
    g.add_edge("test_writer", "executor")
    g.add_edge("debugger",    "executor")    # ← retry back-edge
    g.add_edge("tester",      "deployer")

    # Conditional: critic → builder (fix) | test_writer (proceed)
    g.add_conditional_edges(
        "critic",
        route_after_critic,
        {"builder": "builder", "test_writer": "test_writer"},
    )

    # Conditional: executor → tester | debugger | END
    g.add_conditional_edges(
        "executor",
        route_after_executor,
        {"tester": "tester", "debugger": "debugger", END: END},
    )

    # Conditional: deployer → git | END
    g.add_conditional_edges(
        "deployer",
        route_after_deployer,
        {"git": "git", END: END},
    )

    g.add_edge("git", END)

    return g.compile()


# ── Public API ───────────────────────────────────────────────────────────────

def run(
    idea: str,
    max_iterations: int = 6,
    use_github: bool = False,
    demo_mode: bool = False,
) -> AutoDevState:
    """
    Run the full AutoDev pipeline for the given idea.
    Returns the final state dict.
    """
    import config as cfg
    cfg.DEMO_MODE     = demo_mode
    cfg.SHOW_THINKING = demo_mode
    cfg.GITHUB_PUSH   = use_github

    app   = build_graph()
    state = initial_state(idea, max_iterations, use_github, demo_mode)

    console.rule("[bold blue]🚀 AutoDev AI[/bold blue]")
    console.print(f"  [italic]{idea}[/italic]")
    console.print(f"  Max debug iterations: {max_iterations}")
    if use_github:
        console.print("  GitHub push: [green]enabled[/green]")
    if demo_mode:
        console.print("  Demo mode: [cyan]ON[/cyan] (thinking visible)")
    console.print()

    # Stream node-by-node so phase headers print in real time
    import time
    final_state = dict(state)
    for step in app.stream(state, stream_mode="updates"):
        for node_name, update in step.items():
            print_phase_header(node_name, update.get("phase", ""))
        final_state = _merge(final_state, step)

    elapsed = time.time() - final_state.get("started_at", time.time())
    print_summary(final_state, elapsed)
    return final_state


def run_pipeline(idea: str, api_key: str, event_queue) -> AutoDevState:
    """
    Same as run() but wired to a WebSocket event queue.
    Call this from the FastAPI server in a background thread.
    """
    import queue as _q
    _ev.setup(api_key, event_queue)
    try:
        state = run(idea)
        event_queue.put({"type": "complete"})
        return state
    except Exception as exc:
        event_queue.put({"type": "error", "message": str(exc)})
        raise
    finally:
        _ev.clear()


# ── Helpers ──────────────────────────────────────────────────────────────────

def _merge(base: dict, step: dict) -> dict:
    """
    Merge one stream step (dict of node_name → update) into the running state.
    Handles the list-append reducers manually so we don't lose accumulated items.
    """
    APPEND_KEYS = {"events", "debug_reports", "deployment_files", "error_fingerprints"}
    result = dict(base)
    for update in step.values():
        for k, v in update.items():
            if k in APPEND_KEYS:
                result[k] = list(result.get(k) or []) + list(v or [])
            else:
                result[k] = v
    return result
