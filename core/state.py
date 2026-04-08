"""
AutoDev AI — Shared LangGraph State

All eight upgrades require new state fields:
  critic_iteration    — how many critic→builder cycles have run
  critic_feedback     — latest critique (passed to builder for fixes)
  error_fingerprints  — hashes of seen errors (detects repeated failures)
  memory_insights     — relevant memories injected into debugger prompt
  use_github          — whether to run the git-push node at the end
  demo_mode           — cinematic output flag
"""

from __future__ import annotations

import time
from typing import Annotated, Any, Optional
from typing_extensions import TypedDict


def _append(existing: list, new: list) -> list:
    """LangGraph reducer: accumulate list items across node updates."""
    return (existing or []) + (new or [])


class AutoDevState(TypedDict, total=False):

    # ── Input ────────────────────────────────────────────────────────────
    idea:            str
    use_github:      bool   # set by CLI flag
    demo_mode:       bool   # set by CLI flag

    # ── Planning ─────────────────────────────────────────────────────────
    plan: Optional[dict[str, Any]]

    # ── Workspace ────────────────────────────────────────────────────────
    workspace_path: Optional[str]

    # ── Critic loop (NEW) ────────────────────────────────────────────────
    critic_iteration: int            # 0-based; capped at MAX_CRITIC_CYCLES
    critic_feedback:  Optional[str]  # Detailed issue list from Critic agent
    critic_approved:  bool           # True once code passes review

    # ── Execution tracking ───────────────────────────────────────────────
    iteration:         int           # Build→debug cycles
    max_iterations:    int
    execution_result:  Optional[dict]

    # ── Error fingerprinting (NEW) ───────────────────────────────────────
    error_fingerprints: Annotated[list[str], _append]  # dedup error hashes

    # ── Memory (NEW) ─────────────────────────────────────────────────────
    memory_insights: Optional[str]   # Relevant past fixes, injected into debug

    # ── Tests + results ──────────────────────────────────────────────────
    tests_written:  bool             # True after test_writer ran
    test_result:    Optional[dict]

    # ── Deployment ───────────────────────────────────────────────────────
    deployment_files: Annotated[list[str], _append]

    # ── Debug history ────────────────────────────────────────────────────
    debug_reports: Annotated[list[dict], _append]

    # ── Git (NEW) ────────────────────────────────────────────────────────
    git_result: Optional[dict]       # keys: success, repo_url, message

    # ── Timeline ─────────────────────────────────────────────────────────
    events: Annotated[list[dict], _append]

    # ── Status ───────────────────────────────────────────────────────────
    phase:         str
    error_message: Optional[str]
    started_at:    float


def make_event(agent: str, message: str, level: str = "info") -> dict:
    return {"agent": agent, "message": message, "level": level, "ts": time.time()}


def initial_state(
    idea: str,
    max_iterations: int = 6,
    use_github: bool = False,
    demo_mode: bool = False,
) -> AutoDevState:
    return AutoDevState(
        idea=idea,
        use_github=use_github,
        demo_mode=demo_mode,
        plan=None,
        workspace_path=None,
        critic_iteration=0,
        critic_feedback=None,
        critic_approved=False,
        iteration=0,
        max_iterations=max_iterations,
        execution_result=None,
        error_fingerprints=[],
        memory_insights=None,
        tests_written=False,
        test_result=None,
        deployment_files=[],
        debug_reports=[],
        git_result=None,
        events=[make_event("system", f'Starting AutoDev for: "{idea}"')],
        phase="planning",
        error_message=None,
        started_at=time.time(),
    )
