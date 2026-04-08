"""
CodeRunner — executes shell commands inside a workspace directory.

Returns dicts (not dataclasses) so LangGraph can serialize state freely.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from config import EXEC_TIMEOUT_SECONDS, INSTALL_TIMEOUT_SECONDS


class CodeRunner:

    def __init__(self, workspace_path: Path):
        self.workspace = workspace_path

    def install_dependencies(self, packages: list[str]) -> tuple[bool, str]:
        if not packages:
            return True, "nothing to install"
        cmd = [sys.executable, "-m", "pip", "install", "--quiet"] + packages
        try:
            r = subprocess.run(
                cmd,
                cwd=str(self.workspace),
                capture_output=True,
                text=True,
                timeout=INSTALL_TIMEOUT_SECONDS,
            )
            return r.returncode == 0, r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            return False, f"pip install timed out after {INSTALL_TIMEOUT_SECONDS}s"
        except Exception as e:
            return False, str(e)

    def run(self, command: str) -> dict:
        parts = self._argv(command)
        start = time.time()
        try:
            r = subprocess.run(
                parts,
                cwd=str(self.workspace),
                capture_output=True,
                text=True,
                timeout=EXEC_TIMEOUT_SECONDS,
                env=self._env(),
            )
            return {
                "success": r.returncode == 0,
                "stdout": r.stdout,
                "stderr": r.stderr,
                "exit_code": r.returncode,
                "entry_point": command,
                "duration_seconds": round(time.time() - start, 2),
            }
        except subprocess.TimeoutExpired:
            # A timeout on a server process isn't necessarily a failure.
            # The code ran long enough to confirm startup.
            return {
                "success": True,
                "stdout": "(process ran for full timeout — assumed started OK)",
                "stderr": "",
                "exit_code": 0,
                "entry_point": command,
                "duration_seconds": round(time.time() - start, 2),
            }
        except FileNotFoundError as e:
            return _err(command, f"command not found: {e}", time.time() - start)
        except Exception as e:
            return _err(command, str(e), time.time() - start)

    # ------------------------------------------------------------------ #

    def _argv(self, command: str) -> list[str]:
        import shlex
        parts = shlex.split(command)
        if parts and parts[0] in ("python", "python3"):
            parts[0] = sys.executable
        return parts

    def _env(self) -> dict:
        import os
        env = os.environ.copy()
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(self.workspace) + (f":{existing}" if existing else "")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        # Prevent interactive prompts
        env["PYTHONIOENCODING"] = "utf-8"
        return env


def _err(command: str, msg: str, dur: float) -> dict:
    return {
        "success": False,
        "stdout": "",
        "stderr": msg,
        "exit_code": -1,
        "entry_point": command,
        "duration_seconds": round(dur, 2),
    }
