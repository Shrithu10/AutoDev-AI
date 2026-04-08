"""Global configuration for AutoDev AI."""

import os

# Claude model
MODEL = "claude-opus-4-6"

# API Key (reads from env)
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# Orchestrator settings
MAX_BUILD_ITERATIONS  = 6     # Max build→debug→fix cycles before giving up
MAX_CRITIC_CYCLES     = 2     # Max critic→builder cycles per build
MAX_TOOL_CALLS_PER_AGENT = 40 # Guard against runaway tool loops

# Workspace root
WORKSPACE_ROOT = os.path.join(os.path.dirname(__file__), "workspaces")

# Execution settings
EXEC_TIMEOUT_SECONDS    = 30   # Subprocess timeout
INSTALL_TIMEOUT_SECONDS = 120  # pip install timeout

# ── Feature flags (set at runtime by main.py) ────────────────────────────────
DEMO_MODE     = False   # Cinematic output, show thinking, slow reveal
SHOW_THINKING = False   # Stream Claude's <thinking> blocks to terminal
GITHUB_PUSH   = False   # Auto-push to GitHub after deploy
GITHUB_TOKEN  = ""      # Optional PAT for repo creation
