"""
MemoryStore — persistent cross-iteration learning.

What it stores
──────────────
  error_patterns   Error fingerprint → fix summary + count.
                   When the same traceback root appears again the system
                   already knows what worked last time.

  fix_outcomes     Whether a fix actually resolved the error (positive / negative
                   reinforcement so the system stops suggesting broken fixes).

How the Debugger uses it
────────────────────────
  Before reasoning it calls get_relevant_memories(error_text).
  The store does a lightweight keyword search and returns the N most
  relevant past fixes, injected verbatim into Claude's prompt.
  This turns "retry bot" into "learning engineer".

Storage
───────
  JSON file at workspaces/.memory/<project_name>.json
  Human-readable so you can inspect/edit what the system has learned.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Optional

from config import WORKSPACE_ROOT


class MemoryStore:

    MAX_PATTERNS = 200  # Prevent unbounded growth

    def __init__(self, project_name: str):
        self.path = Path(WORKSPACE_ROOT) / ".memory" / f"{project_name}.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data = self._load()

    # ------------------------------------------------------------------ #
    # Write                                                                #
    # ------------------------------------------------------------------ #

    def record_error(
        self,
        error_text: str,
        fix_summary: str,
        files_changed: list[str],
    ) -> str:
        """
        Record an error + the fix that was applied.
        Returns the fingerprint (error hash) for later outcome tracking.
        """
        fp = self._fingerprint(error_text)
        patterns = self._data.setdefault("error_patterns", {})

        if fp in patterns:
            patterns[fp]["count"] += 1
            patterns[fp]["fixes"].append({
                "summary": fix_summary[:300],
                "files": files_changed,
                "ts": time.time(),
                "outcome": "pending",
            })
        else:
            patterns[fp] = {
                "fingerprint": fp,
                "error_snippet": self._snippet(error_text),
                "count": 1,
                "fixes": [{
                    "summary": fix_summary[:300],
                    "files": files_changed,
                    "ts": time.time(),
                    "outcome": "pending",
                }],
            }

        # Prune oldest if over limit
        if len(patterns) > self.MAX_PATTERNS:
            oldest = sorted(patterns, key=lambda k: patterns[k]["fixes"][-1]["ts"])
            for k in oldest[:10]:
                del patterns[k]

        self._save()
        return fp

    def mark_fix_outcome(self, fingerprint: str, success: bool) -> None:
        """Call this after the next execution to record whether the fix worked."""
        patterns = self._data.get("error_patterns", {})
        if fingerprint not in patterns:
            return
        fixes = patterns[fingerprint]["fixes"]
        if fixes:
            fixes[-1]["outcome"] = "resolved" if success else "failed"
        self._save()

    def record_successful_pattern(self, pattern_type: str, detail: str) -> None:
        """Log a pattern that led to success (for future reference)."""
        successes = self._data.setdefault("successful_patterns", [])
        successes.append({
            "type": pattern_type,
            "detail": detail[:200],
            "ts": time.time(),
        })
        self._save()

    # ------------------------------------------------------------------ #
    # Read                                                                 #
    # ------------------------------------------------------------------ #

    def get_relevant_memories(self, error_text: str, top_n: int = 3) -> str:
        """
        Return a formatted string of the most relevant past fixes to inject
        into the Debugger's prompt.

        Relevance = keyword overlap between error_text and stored error_snippets.
        """
        patterns = self._data.get("error_patterns", {})
        if not patterns:
            return ""

        error_words = set(error_text.lower().split())
        scored: list[tuple[float, dict]] = []

        for pat in patterns.values():
            snippet_words = set(pat["error_snippet"].lower().split())
            overlap = len(error_words & snippet_words)
            if overlap > 0:
                scored.append((overlap, pat))

        scored.sort(key=lambda x: -x[0])
        top = [p for _, p in scored[:top_n]]

        if not top:
            return ""

        lines = ["### Relevant past errors & fixes (from memory):"]
        for pat in top:
            lines.append(f"\n**Error pattern** (seen {pat['count']}x):")
            lines.append(f"  `{pat['error_snippet']}`")
            # Show the most recent resolved fix, or the latest if none resolved
            fixes = pat["fixes"]
            resolved = [f for f in fixes if f.get("outcome") == "resolved"]
            best = resolved[-1] if resolved else (fixes[-1] if fixes else None)
            if best:
                lines.append(f"  **Fix that worked:** {best['summary']}")
                lines.append(f"  **Files changed:** {', '.join(best['files'])}")

        return "\n".join(lines)

    def is_repeated_error(self, error_text: str) -> bool:
        """True if this exact error has been seen before this session."""
        fp = self._fingerprint(error_text)
        return fp in self._data.get("error_patterns", {})

    def get_error_count(self, error_text: str) -> int:
        fp = self._fingerprint(error_text)
        pat = self._data.get("error_patterns", {}).get(fp)
        return pat["count"] if pat else 0

    # ------------------------------------------------------------------ #
    # Internal                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _fingerprint(error_text: str) -> str:
        """
        Hash the first meaningful traceback line.
        This is stable across minor text changes (line numbers, paths)
        while still distinguishing different error types.
        """
        lines = [
            ln.strip() for ln in error_text.splitlines()
            if ln.strip()
            and not ln.strip().startswith("File ")
            and len(ln.strip()) > 5
        ]
        root = lines[-1] if lines else error_text[:100]
        return hashlib.md5(root.encode()).hexdigest()[:12]

    @staticmethod
    def _snippet(error_text: str) -> str:
        """Extract a concise representative line from the error."""
        for line in reversed(error_text.splitlines()):
            line = line.strip()
            if line and not line.startswith("File ") and len(line) > 5:
                return line[:120]
        return error_text[:120]

    def _load(self) -> dict:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save(self) -> None:
        self.path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
