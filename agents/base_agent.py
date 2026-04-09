"""
BaseAgent — wraps the Anthropic streaming API with live thinking display.

Upgrades from v1
────────────────
• Streams responses so thinking blocks appear in real-time (demo mode).
• Uses get_final_message() to get the complete Message after streaming.
• Thinking display is gated by config.SHOW_THINKING / config.DEMO_MODE.
• run_with_tools() still handles the full agentic loop.
"""

from __future__ import annotations

import json
import re
import time
from abc import ABC
from typing import Any

import anthropic

import config
from config import MAX_TOOL_CALLS_PER_AGENT, MODEL
from core import events as _ev
from ui.terminal import console, show_thinking_block


class BaseAgent(ABC):
    """
    Abstract base for all AutoDev agents.

    Subclasses set:
        name    — display name
        system  — system prompt
        tools   — list of Anthropic tool dicts

    Subclasses implement:
        _dispatch_tool(tool_name, tool_input, ctx) → str
    """

    name:   str        = "agent"
    system: str        = ""
    tools:  list[dict] = []

    def __init__(self):
        api_key = _ev.get_api_key()
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self._thinking_blocks: list[str] = []

    # ------------------------------------------------------------------ #
    # Primary interface                                                    #
    # ------------------------------------------------------------------ #

    def run_with_tools(self, user_message: str, context: Any = None) -> str:
        """
        Full agentic loop: send → detect tool_use → dispatch → repeat.
        Streams each turn so thinking appears live.
        """
        messages: list[dict] = [{"role": "user", "content": user_message}]
        call_count = 0

        while call_count < MAX_TOOL_CALLS_PER_AGENT:
            response = self._stream_call(messages)
            tool_blocks = [b for b in response.content if b.type == "tool_use"]

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn" or not tool_blocks:
                return self._text(response.content)

            # Execute every tool in this batch, collect results
            results: list[dict] = []
            for block in tool_blocks:
                call_count += 1
                tool_msg = f"→ {block.name}" + (
                    f"({block.input.get('path', '')})" if "path" in block.input else ""
                )
                console.print(f"  [dim]{self.name}:[/dim] [cyan]{tool_msg}[/cyan]")
                self.emit_log(tool_msg)
                if config.DEMO_MODE:
                    time.sleep(0.15)   # cinematic pause
                try:
                    result = self._dispatch_tool(block.name, block.input, context)
                except Exception as e:
                    result = f"Tool error: {e}"

                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": str(result),
                })

            messages.append({"role": "user", "content": results})

        return "(max tool calls reached)"

    def run_once(self, user_message: str) -> str:
        """Single call with no tools. Good for pure-JSON generation."""
        response = self._stream_call(
            [{"role": "user", "content": user_message}],
            tools_override=[],
        )
        return self._text(response.content)

    # ------------------------------------------------------------------ #
    # Event emission                                                       #
    # ------------------------------------------------------------------ #

    def emit_log(self, message: str) -> None:
        """Push a log line to the WebSocket stream (no-op when running CLI-only)."""
        _ev.emit({"type": "log", "agent": self.name, "message": message})

    def emit_agent_start(self) -> None:
        _ev.emit({"type": "agent_start", "agent": self.name})

    def emit_agent_done(self, status: str = "success", verdict: str | None = None,
                        trace: list | None = None, stats: dict | None = None) -> None:
        # Auto-build trace from captured thinking if not provided
        if trace is None:
            trace = [
                {"type": "reasoning", "text": t[:300]}
                for t in self._thinking_blocks[:4]
                if t.strip()
            ]
        _ev.emit({
            "type": "agent_done",
            "agent": self.name,
            "status": status,
            "verdict": verdict,
            "trace": trace,
            "stats": stats,
        })

    # ------------------------------------------------------------------ #
    # Subclass hook                                                        #
    # ------------------------------------------------------------------ #

    def _dispatch_tool(self, tool_name: str, tool_input: dict, context: Any) -> str:
        return f"Unknown tool: {tool_name}"

    # ------------------------------------------------------------------ #
    # Streaming call — the core upgrade                                    #
    # ------------------------------------------------------------------ #

    def _stream_call(
        self,
        messages: list[dict],
        tools_override: list[dict] | None = None,
    ) -> anthropic.types.Message:
        """
        Stream a Claude response.

        In DEMO_MODE or SHOW_THINKING mode the thinking blocks are printed
        to the terminal as they stream. Either way we return the complete
        final Message (via get_final_message()).
        """
        tools = tools_override if tools_override is not None else self.tools
        kwargs: dict[str, Any] = {
            "model":    MODEL,
            "max_tokens": 8096,
            "system":   self.system,
            "messages": messages,
            "thinking": {"type": "adaptive"},
        }
        if tools:
            kwargs["tools"] = tools

        show = config.SHOW_THINKING or config.DEMO_MODE

        with self.client.messages.stream(**kwargs) as stream:
            if show:
                self._live_stream(stream)
            msg = stream.get_final_message()

        # Capture thinking blocks for trace emission
        self._thinking_blocks = [
            b.thinking for b in msg.content
            if hasattr(b, "thinking") and getattr(b, "type", "") == "thinking"
        ]
        return msg

    def _live_stream(self, stream) -> None:
        """
        Print thinking and text deltas to the terminal as they arrive.
        Used only in demo / show-thinking mode.
        """
        in_thinking = False
        thinking_buf: list[str] = []

        for event in stream:
            etype = event.type

            if etype == "content_block_start":
                btype = getattr(event.content_block, "type", "")
                if btype == "thinking":
                    in_thinking = True
                    thinking_buf = []
                    console.print(
                        f"\n  [dim italic]💭 {self.name} thinking...[/dim italic]"
                    )
                elif btype == "text":
                    in_thinking = False

            elif etype == "content_block_delta":
                delta = event.delta
                dtype = getattr(delta, "type", "")
                if dtype == "thinking_delta" and in_thinking:
                    thinking_buf.append(delta.thinking)
                    # Print in small chunks to feel live
                    if len("".join(thinking_buf)) % 120 == 0:
                        console.print(
                            "  [dim]" + delta.thinking.replace("\n", " ") + "[/dim]",
                            end="",
                        )

            elif etype == "content_block_stop" and in_thinking:
                in_thinking = False
                full_thought = "".join(thinking_buf)
                show_thinking_block(self.name, full_thought)

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _text(content: list) -> str:
        return "\n".join(
            b.text for b in content
            if hasattr(b, "text") and b.type == "text"
        ).strip()

    @staticmethod
    def _parse_json(text: str) -> dict:
        """Extract JSON from a response that may have markdown fences."""
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if m:
            return json.loads(m.group(1))
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise ValueError(f"No JSON in response:\n{text[:400]}")

    # Legacy alias used by subclasses written before the refactor
    _parse_json_response = _parse_json
