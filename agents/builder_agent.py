"""
BuilderAgent — writes (and re-writes) the project source code.

Upgrades
────────
• Accepts critic_feedback from the Critic agent and applies fixes
  on subsequent build passes.
• Injects the feedback as a high-priority block in the prompt so
  Claude addresses each issue before touching anything else.
"""

from __future__ import annotations

from agents.base_agent import BaseAgent
from core.state import AutoDevState, make_event
from core.workspace import Workspace
from ui.terminal import console

TOOLS = [
    {
        "name": "create_file",
        "description": "Create or overwrite a file. Use for every file you write.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path":    {"type": "string", "description": "Relative path, e.g. app.py"},
                "content": {"type": "string", "description": "Complete file content — no placeholders"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a file you've already written.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "list_files",
        "description": "List all files currently in the workspace.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

SYSTEM_PROMPT = """You are a senior software engineer implementing a project plan.

Tools: create_file, read_file, list_files.

Rules:
1. Write EVERY file in the plan using create_file — complete, runnable code.
2. No '# TODO', no placeholders, no '...' — real implementations only.
3. Use only the dependencies listed in the plan (already pip-installed).
4. Include all imports at the top of every file.
5. Flask apps: host='0.0.0.0', port=5000, debug=False.
6. SQLite: DB file in the same directory as the script.
7. If setup_steps include an init script, write that file too.
8. After writing all files, call list_files to confirm.
9. If a CRITIC FEEDBACK section is present in the prompt, fix those issues FIRST
   before writing anything else.
"""


class BuilderAgent(BaseAgent):
    name = "Builder"
    system = SYSTEM_PROMPT
    tools = TOOLS

    def build(
        self,
        plan: dict,
        workspace: Workspace,
        critic_feedback: str | None = None,
        iteration: int = 0,
    ) -> list[str]:
        label = "fixing critic issues" if critic_feedback else "writing code"
        pass_num = f" (pass {iteration + 1})" if iteration > 0 else ""
        console.print(f"\n[bold green]🛠  Builder[/bold green] {label}{pass_num}...")
        self.emit_log(f"{label}{pass_num}...")
        self._workspace = workspace

        feedback_block = ""
        if critic_feedback:
            feedback_block = (
                f"\n\n⚠️  **CRITIC FEEDBACK — fix these FIRST:**\n"
                f"{critic_feedback}\n"
                f"After fixing the above issues, ensure all other files are also correct.\n"
            )

        prompt = (
            f"Implement this project plan completely.\n\n"
            f"**Plan:**\n```json\n{_dump(plan)}\n```\n"
            f"{feedback_block}\n"
            f"Create every file. Make the code production-quality and fully runnable."
        )
        self.run_with_tools(prompt, context=workspace)

        created = workspace.list_files()
        console.print(
            f"  [green]✓[/green] {len(created)} file(s): "
            + ", ".join(created[:6])
            + (" …" if len(created) > 6 else "")
        )
        return created

    def _dispatch_tool(self, name: str, inp: dict, ctx: Workspace) -> str:
        if name == "create_file":
            result = ctx.create_file(inp["path"], inp["content"])
            console.print(f"    [dim]  write:[/dim] {inp['path']}")
            self.emit_log(f"Writing {inp['path']}")
            return result
        if name == "read_file":
            return ctx.read_file(inp["path"])
        if name == "list_files":
            files = ctx.list_files()
            return "\n".join(files) if files else "(workspace empty)"
        return f"Unknown tool: {name}"


# ── LangGraph node ───────────────────────────────────────────────────────────

def builder_node(state: AutoDevState) -> dict:
    plan              = state["plan"]
    critic_feedback   = state.get("critic_feedback")
    critic_iteration  = state.get("critic_iteration", 0)

    workspace = Workspace(plan["project_name"])
    agent = BuilderAgent()
    agent.emit_agent_start()
    created = agent.build(
        plan,
        workspace,
        critic_feedback=critic_feedback,
        iteration=critic_iteration,
    )

    agent.emit_log(f"{len(created)} file(s) created")
    agent.emit_agent_done(status="success")
    return {
        "workspace_path": str(workspace),
        # Reset critic feedback so it's not re-applied on the next build
        "critic_feedback": None,
        "phase": "reviewing",
        "events": [make_event("Builder", f"Wrote {len(created)} file(s)")],
    }


def _dump(obj) -> str:
    import json
    return json.dumps(obj, indent=2)
