"""
DeploymentAgent — makes the project production-ready.

After testing, this agent:
  1. Writes a Dockerfile
  2. Writes a docker-compose.yml (if relevant)
  3. Writes a comprehensive README.md
  4. Writes a .env.example (if env vars are used)
  5. Generates deployment instructions

Tools: create_file, read_file, list_files
"""

from __future__ import annotations

from agents.base_agent import BaseAgent
from core.state import AutoDevState, make_event
from core.workspace import Workspace
from ui.terminal import console

TOOLS = [
    {
        "name": "create_file",
        "description": "Create a deployment artifact (Dockerfile, README, etc.).",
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
        "name": "read_file",
        "description": "Read a source file for context.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "list_files",
        "description": "List current workspace files.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM_PROMPT = """You are a DevOps engineer preparing a Python application for deployment.

Create these files:
1. **Dockerfile** — multi-stage Python image, non-root user, COPY only needed files
2. **docker-compose.yml** — if the app has a web server or needs services
3. **README.md** — project title, description, local setup, Docker deployment, API docs
4. **.env.example** — template for environment variables (if any used)

Rules:
- Dockerfile: use python:3.11-slim, install deps from requirements.txt if it exists
- README: include exact commands a developer needs to clone & run the project
- Be thorough — this is the documentation a user will read first
- After creating all files, list them and respond: "Deployment artifacts ready."
"""


class DeploymentAgent(BaseAgent):
    name = "Deployer"
    system = SYSTEM_PROMPT
    tools = TOOLS

    def deploy(self, workspace: Workspace, plan: dict) -> list[str]:
        console.print(f"\n[bold magenta]🚀 Deployer[/bold magenta] preparing artifacts...")
        self._workspace = workspace

        before = set(workspace.list_files())
        snapshot = workspace.snapshot(max_chars_per_file=1500)

        prompt = (
            f"**Project:** {plan.get('project_name')}\n"
            f"**Description:** {plan.get('description')}\n"
            f"**Tech stack:** {', '.join(plan.get('tech_stack', []))}\n"
            f"**Dependencies:** {', '.join(plan.get('dependencies', []))}\n"
            f"**Entry point:** `{plan.get('entry_point')}`\n\n"
            f"**Current files:**\n{snapshot}\n\n"
            "Create the deployment artifacts."
        )
        self.run_with_tools(prompt, context=workspace)

        after = set(workspace.list_files())
        new_files = sorted(after - before)
        console.print(
            f"  [green]✓[/green] Artifacts: " + ", ".join(new_files)
        )
        for f in new_files:
            self.emit_log(f"Writing {f}")
        return new_files

    def _dispatch_tool(self, name: str, inp: dict, ctx: Workspace) -> str:
        if name == "create_file":
            result = ctx.create_file(inp["path"], inp["content"])
            console.print(f"    [dim]  deploy:[/dim] {inp['path']}")
            return result
        if name == "read_file":
            return ctx.read_file(inp["path"])
        if name == "list_files":
            return "\n".join(ctx.list_files())
        return f"Unknown: {name}"


# ── LangGraph node ───────────────────────────────────────────────────────────

def deployer_node(state: AutoDevState) -> dict:
    workspace = Workspace(state["plan"]["project_name"])
    agent = DeploymentAgent()
    agent.emit_agent_start()
    agent.emit_log("Generating deployment artifacts...")
    new_files = agent.deploy(workspace, state["plan"])

    agent.emit_agent_done(status="success")
    return {
        "deployment_files": new_files,
        "phase": "complete",
        "events": [
            make_event("Deployer", f"Created {len(new_files)} deployment artifacts")
        ],
    }
