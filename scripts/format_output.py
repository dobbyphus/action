#!/usr/bin/env python3
"""Format opencode JSON output for GitHub Actions logs."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import IO, TextIO

TOOL_ICONS = {
    "read": "📄",
    "write": "✏️",
    "edit": "✏️",
    "bash": "🔨",
    "grep": "🔍",
    "glob": "🔍",
    "task": "🤖",
    "todowrite": "📋",
    "todoread": "📋",
    "webfetch": "🌐",
    "lsp_diagnostics": "🔬",
    "lsp_hover": "🔬",
    "lsp_goto_definition": "🔬",
    "lsp_find_references": "🔬",
    "ast_grep_search": "🌳",
    "ast_grep_replace": "🌳",
}

DEFAULT_ICON = "🔧"


def env_flag_enabled(name: str) -> bool:
    """Return True when an environment flag is explicitly enabled."""
    return os.environ.get(name, "").lower() in {"1", "true"}


def should_print_logs() -> bool:
    """Enable print-logs for explicit config or GitHub debug mode."""
    return any(
        env_flag_enabled(name)
        for name in (
            "OPENCODE_PRINT_LOGS",
            "RUNNER_DEBUG",
            "ACTIONS_STEP_DEBUG",
            "ACTIONS_RUNNER_DEBUG",
        )
    )


def get_tool_icon(tool_name: str) -> str:
    """Get icon for a tool, case-insensitive."""
    return TOOL_ICONS.get(tool_name.lower(), DEFAULT_ICON)


def format_tool_name(name: str) -> str:
    """Format tool name for display."""
    return name.replace("_", " ").title()


def truncate_content(content: str, max_lines: int = 50) -> str:
    """Truncate content if too long."""
    lines = content.split("\n")
    if len(lines) <= max_lines:
        return content
    return "\n".join(lines[:max_lines]) + f"\n... ({len(lines) - max_lines} more lines)"


def format_tool_input(tool_name: str, tool_input: dict) -> str:
    """Format tool input for the group title."""
    name_lower = tool_name.lower()

    if name_lower in ("read", "write", "edit"):
        return tool_input.get("filePath", "")
    elif name_lower == "bash":
        desc = tool_input.get("description", "")
        if desc:
            return desc
        cmd = tool_input.get("command", "")
        return cmd[:60] + "..." if len(cmd) > 60 else cmd
    elif name_lower in ("grep", "glob"):
        pattern = tool_input.get("pattern", "")
        return pattern[:40] + "..." if len(pattern) > 40 else pattern
    elif name_lower == "task":
        return tool_input.get("description", "")
    elif name_lower in ("todowrite", "todoread"):
        return ""
    elif name_lower == "webfetch":
        url = tool_input.get("url", "")
        return url[:50] + "..." if len(url) > 50 else url

    return ""


def print_group_start(title: str, output: TextIO = sys.stdout) -> None:
    print(f"::group::{title}", file=output, flush=True)


def print_group_end(output: TextIO = sys.stdout) -> None:
    print("::endgroup::", file=output, flush=True)


STATUS_ICONS = {
    "completed": "✅",
    "in_progress": "🔄",
    "pending": "⬚",
    "cancelled": "❌",
}


def format_todos(todos: list) -> str:
    lines = []
    for todo in todos:
        status = todo.get("status", "pending")
        content = todo.get("content", "")
        icon = STATUS_ICONS.get(status, "•")
        lines.append(f"{icon} {content}")
    return "\n".join(lines)


SUPPRESS_OUTPUT_TOOLS = {"read", "glob", "grep"}


def format_tool_output(tool_name: str, tool_input: dict, tool_output: str) -> str:
    name_lower = tool_name.lower()

    if name_lower in SUPPRESS_OUTPUT_TOOLS:
        return ""
    elif name_lower == "todowrite":
        todos = tool_input.get("todos", [])
        if todos:
            return format_todos(todos)
    elif name_lower == "bash":
        cmd = tool_input.get("command", "")
        output_text = truncate_content(tool_output) if tool_output else ""
        if cmd:
            return f"$ {cmd}\n{output_text}" if output_text else f"$ {cmd}"
        return output_text

    return truncate_content(tool_output) if tool_output else ""


def handle_tool_use(part: dict, output: TextIO = sys.stdout) -> None:
    tool_name = part.get("tool", "unknown")
    state = part.get("state", {})
    tool_input = state.get("input", {})
    tool_output = state.get("output", "")

    icon = get_tool_icon(tool_name)
    formatted_name = format_tool_name(tool_name)
    input_summary = format_tool_input(tool_name, tool_input)

    if input_summary:
        title = f"{icon} {formatted_name}: {input_summary}"
    else:
        title = f"{icon} {formatted_name}"

    print_group_start(title, output)

    formatted_output = format_tool_output(tool_name, tool_input, tool_output)
    if formatted_output:
        print(formatted_output, file=output, flush=True)
    if state.get("status") == "error":
        print(
            f"Error: {truncate_content(state.get('error', ''))}",
            file=output,
            flush=True,
        )

    print_group_end(output)


def handle_text(part: dict, output: TextIO = sys.stdout) -> None:
    text = part.get("text", "")
    if text.strip():
        print(text, file=output, flush=True)


def handle_step_finish(event: dict, output: TextIO = sys.stdout) -> None:
    part = event.get("part", {})
    tokens = part.get("tokens", {})
    cache = tokens.get("cache", {})
    timestamp = event.get("timestamp")
    fields = {
        "reason": part.get("reason"),
        "session": event.get("sessionID"),
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp / 1000))
        if timestamp
        else None,
        "input": tokens.get("input"),
        "output": tokens.get("output"),
        "reasoning": tokens.get("reasoning"),
        "cache_read": cache.get("read"),
        "cache_write": cache.get("write"),
        "cost": part.get("cost"),
    }
    summary = " ".join(f"{k}={v}" for k, v in fields.items() if v is not None)
    print(f"Step finished: {summary}", file=output, flush=True)


SKIP_EVENT_TYPES = {"step_start"}


def process_event(event: dict, output: TextIO = sys.stdout) -> None:
    event_type = event.get("type", "")
    part = event.get("part", {})

    if event_type in SKIP_EVENT_TYPES:
        return
    elif event_type == "tool_use":
        handle_tool_use(part, output)
    elif event_type == "text":
        handle_text(part, output)
    elif event_type == "step_finish":
        handle_step_finish(event, output)
    elif event_type == "error":
        print(json.dumps(event), file=sys.stderr, flush=True)
    else:
        print(json.dumps(event), file=output, flush=True)


def process_stream(stream: IO[str], output: TextIO = sys.stdout) -> str | None:
    """Print the stream and return the finish reason of its last step."""
    last_reason = None
    for line in stream:
        line = line.strip()
        if not line:
            continue

        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            print(line, file=output, flush=True)
            continue

        process_event(event, output)
        if event.get("type") == "step_finish":
            last_reason = event.get("part", {}).get("reason")
    return last_reason


def run_opencode(prompt: str, output: TextIO = sys.stdout) -> int:
    base_cmd = ["opencode", "run"]
    if os.environ.get("DOBBYPHUS_NATIVE_DIR"):
        base_cmd.append("--standalone")
    if should_print_logs():
        base_cmd.append("--print-logs")
    base_cmd.extend(["--format", "json", prompt])

    # Use stdbuf to force line-buffered output from opencode
    stdbuf = shutil.which("stdbuf")
    if stdbuf:
        cmd = [stdbuf, "-oL"] + base_cmd
    else:
        cmd = base_cmd

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    last_reason = process_stream(process.stdout, output) if process.stdout else None
    exit_code = process.wait()

    # opencode exits 0 when the model stops at its output token limit, which
    # would end the run without its reply, review or verdict.
    if exit_code == 0 and last_reason == "length":
        summary = (
            "The model reached its output token limit before it finished, "
            "so the run ended without a result."
        )
        print(f"::error::{summary}", file=sys.stderr, flush=True)
        Path(".dobbyphus-state.json").write_text(
            json.dumps({"error_summary": summary, "failed": True})
        )
        return 1
    return exit_code


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: format_output.py <prompt>", file=sys.stderr)
        print("       opencode run --format json | format_output.py -", file=sys.stderr)
        sys.exit(1)

    if sys.argv[1] == "-":
        process_stream(sys.stdin, sys.stdout)
    else:
        prompt = sys.argv[1]
        exit_code = run_opencode(prompt, sys.stdout)
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
