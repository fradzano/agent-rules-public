"""Blind run in its own process, Claude Code.

Usage: python3 blind_claude.py TASK_FILE OUT_FILE --model MODEL --effort EFFORT [--timeout SECONDS]

The reader sees only TASK_FILE: put the material, the yardstick and the output form into it. It has no tools. OUT_FILE
(JSON: blind, reasons, result, ...) must not exist yet. Exit 0: blind. 1: not blind, see `reasons`. 2: nothing started.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blind_core import LIMIT, Reply, conduct  # noqa: E402

# Measured 2026-12-21, Claude Code 2.1.354, Linux: 621 to 623 tokens with three models. If a new version raises
# the base, the probe fails: look at what is new in the context before raising this number.
PROBE_LIMIT = 750


def command(exe: str, model: str, effort: str) -> List[str]:
    return [exe, "-p", "--model", model, "--effort", effort, "--output-format", "stream-json", "--verbose",
            "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", "--system-prompt", "Answer exactly the task in the text."]


def _dicts(value) -> list:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _loaded(init: dict) -> tuple:
    def names(key):
        value = init.get(key)
        return [str(x.get("name", "?")) if isinstance(x, dict) else str(x) for x in value] if isinstance(value, list) else []
    plugins = [str(p.get("name", "?")) for p in _dicts(init.get("plugins")) if p.get("path") != "builtin"]
    return tuple(["tool:" + n for n in names("tools")] + ["mcp:" + n for n in names("mcp_servers")]
                 + ["skill:" + n for n in names("skills")] + ["command:" + n for n in names("slash_commands")]
                 + ["plugin:" + n for n in plugins])


def _tokens(usage) -> Optional[int]:
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    if not isinstance(usage, dict) or not any(k in usage for k in keys):
        return None
    return sum(v for v in (usage.get(k) for k in keys) if isinstance(v, int))


def parse(stdout: str, returncode: int = 0, stderr: str = "") -> Reply:
    """Turn the stream-json output into a Reply; pure, never raises."""
    init, result, errors, texts, models, tool_calls = None, None, [], [], [], 0
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            event = None
        if not isinstance(event, dict):
            errors.append("unreadable output line: " + line[:120])
        elif event.get("type") == "system" and event.get("subtype") == "init":
            init = event
        elif event.get("type") == "result":
            result = event
        elif event.get("type") == "assistant":
            message = event.get("message") if isinstance(event.get("message"), dict) else {}
            model = message.get("model")
            if model and str(model) not in models:
                models.append(str(model))
            for block in _dicts(message.get("content")):
                if block.get("type") == "text":
                    texts.append(str(block.get("text") or ""))
                tool_calls += block.get("type") == "tool_use"
    if init is None:
        errors.append("no init event")
    if result is None:
        errors.append("no result event")
    elif result.get("is_error"):
        errors.append("harness reports an error: " + str(result.get("result") or result.get("subtype") or "?")[:300])
    if returncode:
        errors.append(f"exit code {returncode}: {stderr.strip()[-300:]}")
    return Reply("".join(texts), _tokens((result or {}).get("usage")), tuple(models), tool_calls,
                 _loaded(init or {}), "; ".join(errors))


def starter(model: str, effort: str, timeout: float) -> Callable[[str], Reply]:
    """The real start: own process, empty folder, only the text on stdin."""
    def start(text: str) -> Reply:
        exe = shutil.which("claude")
        if not exe:
            return Reply(error="claude not found on PATH")
        try:
            with tempfile.TemporaryDirectory() as empty:
                done = subprocess.run(command(exe, model, effort), input=text, cwd=empty, capture_output=True,
                                      encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return Reply(error=f"timeout after {timeout:g} s")
        except OSError as e:
            return Reply(error=f"start failed: {e}")
        return parse(done.stdout, done.returncode, done.stderr)
    return start


def _named(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return value


def _guarded(start: Callable[[str], Reply]) -> Callable[[str], Reply]:
    """An unexpected exception of the start becomes a reason in the record, not a traceback."""
    def call(text: str) -> Reply:
        try:
            return start(text)
        except Exception as e:  # noqa: BLE001
            return Reply(error=f"start raised {type(e).__name__}: {e}")
    return call


def main(argv: List[str], start: Optional[Callable[[str], Reply]] = None) -> int:
    parser = argparse.ArgumentParser(prog="blind_claude.py", description="Blind run in its own process, Claude Code.",
                                     epilog="Limit: " + LIMIT)
    parser.add_argument("task_file", type=Path)
    parser.add_argument("out_file", type=Path)
    parser.add_argument("--model", type=_named, required=True)
    parser.add_argument("--effort", type=_named, required=True)
    parser.add_argument("--timeout", type=float, default=1800)
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        task = args.task_file.read_text(encoding="utf-8")
        out = args.out_file.open("x", encoding="utf-8", newline="\n")   # "x": never overwrites an earlier record
    except (OSError, UnicodeDecodeError) as e:
        print(f"blind_claude: NOT RUN, {e}", file=sys.stderr)
        return 2
    with out:
        record = conduct(_guarded(start or starter(args.model, args.effort, args.timeout)), task, PROBE_LIMIT)
        record.update(harness="claude-code", model=args.model, effort=args.effort)
        json.dump(record, out, ensure_ascii=False, indent=1)
        out.write("\n")
    print(f"blind_claude: {'BLIND' if record['blind'] else 'NOT BLIND'}, probe {record['probe_tokens']} of at most "
          f"{PROBE_LIMIT} tokens, run {record['input_tokens']}")
    for reason in record["reasons"]:
        print("  " + reason)
    print("Limit: " + LIMIT)
    return 0 if record["blind"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
