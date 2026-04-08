"""
Workspace — owns all filesystem I/O for a generated project.

Agents do NOT touch the filesystem directly. They call these methods
through tool definitions so every write is logged and path-traversal-safe.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from config import WORKSPACE_ROOT


class Workspace:

    def __init__(self, project_name: str):
        safe = re.sub(r"[^\w\-]", "_", project_name.lower())[:40]
        self.root = Path(WORKSPACE_ROOT) / safe
        self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # File operations                                                      #
    # ------------------------------------------------------------------ #

    def create_file(self, relative_path: str, content: str) -> str:
        target = self._safe(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"✓ created {relative_path} ({len(content):,} chars)"

    def read_file(self, relative_path: str) -> str:
        target = self._safe(relative_path)
        if not target.exists():
            return f"ERROR: not found: {relative_path}"
        try:
            return target.read_text(encoding="utf-8")
        except Exception as e:
            return f"ERROR reading {relative_path}: {e}"

    def update_file(self, relative_path: str, content: str) -> str:
        return self.create_file(relative_path, content)

    def delete_file(self, relative_path: str) -> str:
        target = self._safe(relative_path)
        if target.exists():
            target.unlink()
            return f"✓ deleted {relative_path}"
        return f"not found: {relative_path}"

    def list_files(self) -> list[str]:
        skip = {"__pycache__", ".git", ".venv", "node_modules", ".pytest_cache"}
        result = []
        for p in sorted(self.root.rglob("*")):
            if p.is_file() and not any(part in skip for part in p.parts):
                result.append(str(p.relative_to(self.root)))
        return result

    def snapshot(self, max_chars_per_file: int = 4000) -> str:
        """Full-text dump of all project files — given to Debug/Test agents."""
        files = self.list_files()
        if not files:
            return "(workspace is empty)"
        parts: list[str] = []
        for f in files:
            content = self.read_file(f)
            if len(content) > max_chars_per_file:
                content = content[:max_chars_per_file] + "\n... (truncated)"
            parts.append(f"### {f}\n```\n{content}\n```")
        return "\n\n".join(parts)

    # ------------------------------------------------------------------ #
    # Internal                                                             #
    # ------------------------------------------------------------------ #

    def _safe(self, relative: str) -> Path:
        target = (self.root / relative).resolve()
        if not str(target).startswith(str(self.root.resolve())):
            raise ValueError(f"Path escape: {relative}")
        return target

    def __str__(self) -> str:
        return str(self.root)
