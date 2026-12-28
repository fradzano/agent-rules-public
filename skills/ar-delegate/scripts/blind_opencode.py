"""Blind run in its own process, OpenCode.

Usage: python3 blind_opencode.py TASK_FILE OUT_FILE --model MODEL --effort EFFORT [--timeout SECONDS]

The reader sees only TASK_FILE: put the material, the yardstick and the output form into it. It has no tools. OUT_FILE
(JSON: blind, reasons, result, ...) must not exist yet. Exit 0: blind. 1: not blind, see `reasons`. 2: nothing started.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blind_core import LIMIT, Reply, conduct  # noqa: E402

# Measured 2026-12-21, OpenCode v2.6.6, macOS (darwin): 257 to 295 tokens with four models and several efforts.
# Variation of ~6 tokens comes from the random temp directory path in core/environment. If a new version raises the
# base, the probe fails: look at what is new in the context before raising this number.
PROBE_LIMIT = 400

AGENT_NAME = "blind"
BASELINE_INSTRUCTIONS = frozenset({"core/date", "core/environment", "core/temp-dir"})
_PROVIDER_KEYS = ("providers", "provider", "identities", "enabled_providers", "disabled_providers")
_PROVIDER_POLICY_ACTIONS = frozenset({"provider.use", "integration.connect", "integration.use"})
_FILE_REF_RE = re.compile(r"\{file:([^}]+)\}")


def command(exe: str, model: str, effort: str) -> List[str]:
    return [exe, "run", "--standalone", "--format", "json", "--agent", AGENT_NAME, "--title", "blind",
            "--model", f"{model}#{effort}"]


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments and trailing commas outside JSON strings; pure."""
    no_comments: List[str] = []
    i, n, in_str = 0, len(text), False
    while i < n:
        ch = text[i]
        if in_str:
            no_comments.append(ch)
            if ch == "\\" and i + 1 < n:
                no_comments.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            no_comments.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
        else:
            no_comments.append(ch)
            i += 1

    cleaned = "".join(no_comments)
    out: List[str] = []
    i, n, in_str = 0, len(cleaned), False
    while i < n:
        ch = cleaned[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(cleaned[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == ",":
            j = i + 1
            while j < n and cleaned[j] in " \t\r\n":
                j += 1
            if j < n and cleaned[j] in "}]":
                i += 1
                continue
            out.append(ch)
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _resolve_file_refs(value, base_dir: Optional[Path]):
    """Turn relative {file:...} placeholders into absolute paths; resolves symlinks, never opens the files."""
    if base_dir is None:
        return value
    if isinstance(value, str):
        def repl(match: re.Match) -> str:
            ref = match.group(1)
            if ref.startswith(("/", "~/")) or os.path.isabs(ref):
                return match.group(0)
            return "{file:" + str((base_dir / ref).resolve()) + "}"
        return _FILE_REF_RE.sub(repl, value)
    if isinstance(value, list):
        return [_resolve_file_refs(x, base_dir) for x in value]
    if isinstance(value, dict):
        return {k: _resolve_file_refs(v, base_dir) for k, v in value.items()}
    return value


def build_config(global_cfg: Optional[dict] = None, config_dir: Optional[Path] = None) -> dict:
    """Build an inline OpenCode config keeping only provider access and blocking all context and tools."""
    provider_policies: List[dict] = []
    cfg: Dict[str, object] = {
        "update": "disable",
        "snapshots": False,
        "compaction": {"auto": False},
    }
    if isinstance(global_cfg, dict):
        for key in _PROVIDER_KEYS:
            if key in global_cfg:
                cfg[key] = _resolve_file_refs(global_cfg[key], config_dir)
        raw_policies: List[object] = []
        if isinstance(global_cfg.get("policies"), list):
            raw_policies.extend(global_cfg["policies"])
        exp = global_cfg.get("experimental")
        if isinstance(exp, dict) and isinstance(exp.get("policies"), list):
            raw_policies.extend(exp["policies"])
        for stmt in raw_policies:
            if isinstance(stmt, dict) and stmt.get("action") in _PROVIDER_POLICY_ACTIONS:
                provider_policies.append(stmt)
    cfg["policies"] = provider_policies + [
        {"action": "mcp.use", "resource": "*", "effect": "deny"},
        {"action": "skill.use", "resource": "*", "effect": "deny"},
        {"action": "plugin.use", "resource": "*", "effect": "deny"},
        {"action": "websearch.use", "resource": "*", "effect": "deny"},
        {"action": "tool.use", "resource": "*", "effect": "deny"},
    ]
    cfg["agents"] = {
        AGENT_NAME: {
            "mode": "primary",
            "system": "Answer exactly the task in the text.",
            "permissions": [{"action": "*", "resource": "*", "effect": "deny"}],
        }
    }
    return cfg


def _dicts(value) -> list:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _tokens(usage) -> Optional[int]:
    """Sum disjoint input, cache.read and cache.write token counts; returns None if unmeasured."""
    if not isinstance(usage, dict):
        return None
    cache = usage.get("cache") if isinstance(usage.get("cache"), dict) else {}
    parts: List[int] = []
    if _is_int(usage.get("input")):
        parts.append(usage["input"])
    if _is_int(cache.get("read")):
        parts.append(cache["read"])
    if _is_int(cache.get("write")):
        parts.append(cache["write"])
    return sum(parts) if parts else None


def _model_label(model) -> Optional[str]:
    if isinstance(model, str) and model.strip():
        return model.strip()
    if not isinstance(model, dict):
        return None
    pid = model.get("providerID")
    mid = model.get("id") or model.get("model")
    var = model.get("variant")
    if not mid:
        return None
    base = f"{pid}/{mid}" if pid else str(mid)
    return f"{base}#{var}" if var else base


def _error_text(value) -> str:
    if isinstance(value, dict):
        msg = value.get("message") or value.get("type") or value.get("name")
        if msg:
            return str(msg)[:300]
    return str(value or "?")[:300]


def parse(stdout: str, returncode: int = 0, stderr: str = "", session: Optional[dict] = None) -> Reply:
    """Turn OpenCode's JSON stream and session metadata into a Reply; pure, never raises."""
    errors: List[str] = []
    texts: List[str] = []
    models: List[str] = []
    loaded: List[str] = []
    tool_calls = 0
    step_finishes = 0
    saw_tool_reason = False
    token_total = 0
    tokens_missing = False

    for line in (stdout if isinstance(stdout, str) else "").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            event = None
        if not isinstance(event, dict):
            errors.append("unreadable output line: " + line[:120])
            continue
        etype = event.get("type")
        part = event.get("part") if isinstance(event.get("part"), dict) else {}
        if etype == "text":
            texts.append(str(part.get("text") or ""))
        elif etype == "tool_use":
            tool_calls += 1
        elif etype == "step_finish":
            step_finishes += 1
            reason = part.get("reason")
            if reason == "tool-calls":
                saw_tool_reason = True
            elif reason != "stop":
                errors.append("unexpected finish reason: " + str(reason or "none")[:120])
            step_tokens = _tokens(part.get("tokens"))
            if step_tokens is None:
                tokens_missing = True
            else:
                token_total += step_tokens
        elif etype == "error":
            errors.append("harness reports an error: " + _error_text(event.get("error")))

    if step_finishes == 0:
        errors.append("no step_finish event")
    if saw_tool_reason and tool_calls == 0:
        tool_calls = 1

    if session is None:
        errors.append("no session metadata")
    elif not isinstance(session, dict):
        errors.append("unreadable session metadata")
    else:
        db_err = session.get("db_error")
        if db_err:
            errors.append("session db: " + str(db_err)[:300])
        for msg in _dicts(session.get("assistant_messages")):
            label = _model_label(msg.get("model"))
            if label and label not in models:
                models.append(label)
            if msg.get("error"):
                errors.append("assistant error: " + _error_text(msg.get("error")))
        raw_keys = session.get("instruction_keys")
        keys = [str(k) for k in raw_keys if k] if isinstance(raw_keys, list) else []
        unseen = sorted(BASELINE_INSTRUCTIONS.difference(keys))
        if unseen:   # without the base keys, the list is no evidence that loaded sources were measured
            errors.append("loaded instruction sources not measured, missing: " + ", ".join(unseen))
        for k in keys:
            if k not in BASELINE_INSTRUCTIONS and "instruction:" + k not in loaded:
                loaded.append("instruction:" + k)

    if returncode:
        err_tail = (stderr if isinstance(stderr, str) else "").strip()[-300:]
        errors.append(f"exit code {returncode}: {err_tail}")

    input_tokens = None if (step_finishes == 0 or tokens_missing) else token_total
    return Reply("".join(texts), input_tokens, tuple(models), tool_calls, tuple(loaded), "; ".join(errors))


def _global_config_dir(env: Dict[str, str]) -> Path:
    if env.get("OPENCODE_CONFIG_DIR"):
        return Path(env["OPENCODE_CONFIG_DIR"]).expanduser()
    if env.get("XDG_CONFIG_HOME"):
        return Path(env["XDG_CONFIG_HOME"]).expanduser() / "opencode"
    return Path.home() / ".config" / "opencode"


def _load_global_config(env: Dict[str, str]) -> Tuple[Optional[dict], Optional[Path], str]:
    """Read existing global opencode.json(c) in memory so provider access stays intact without copying keys to disk."""
    cfg_dir = _global_config_dir(env)
    merged: Dict[str, object] = {}
    found = False
    for name in ("opencode.json", "opencode.jsonc"):
        path = cfg_dir / name
        if not path.is_file():
            continue
        found = True
        try:
            data = json.loads(strip_jsonc(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError, ValueError) as e:
            return None, None, f"cannot read global config {path.name}: {e}"
        if isinstance(data, dict):
            merged.update(data)
    return (merged, cfg_dir, "") if found else (None, None, "")


def _session_id_from_stdout(stdout: str) -> str:
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("sessionID"):
            return str(event["sessionID"])
    return ""


def _read_session_db(db_path: Path, session_id: str) -> dict:
    """Read assistant messages and loaded instruction keys from the temporary session DB; never raises."""
    if not db_path.is_file():
        return {"assistant_messages": [], "instruction_keys": [], "db_error": "session database not created"}
    con = None
    try:
        con = sqlite3.connect(str(db_path))
        if session_id:
            msg_rows = con.execute(
                "SELECT data FROM session_message WHERE type = 'assistant' AND session_id = ? ORDER BY seq",
                (session_id,),
            ).fetchall()
            inst_rows = con.execute(
                "SELECT initial_values, current_values FROM instruction_state WHERE session_id = ?",
                (session_id,),
            ).fetchall()
        else:
            msg_rows = con.execute(
                "SELECT data FROM session_message WHERE type = 'assistant' ORDER BY seq"
            ).fetchall()
            inst_rows = con.execute(
                "SELECT initial_values, current_values FROM instruction_state"
            ).fetchall()
        assistant_messages: List[dict] = []
        for (raw,) in msg_rows:
            parsed = json.loads(raw) if isinstance(raw, str) else None
            if isinstance(parsed, dict):
                assistant_messages.append(parsed)
        keys = set()
        for init_raw, curr_raw in inst_rows:
            for raw in (init_raw, curr_raw):
                parsed = json.loads(raw) if isinstance(raw, str) else None
                if isinstance(parsed, dict):
                    keys.update(str(k) for k in parsed.keys())
        return {"assistant_messages": assistant_messages, "instruction_keys": sorted(keys), "db_error": ""}
    except (sqlite3.Error, ValueError, OSError) as e:
        return {"assistant_messages": [], "instruction_keys": [], "db_error": str(e)}
    finally:
        if con is not None:
            con.close()


def _temp_root() -> Optional[str]:
    """Ensure the empty working directory does not sit under $HOME (AGENTS.md walks upward toward $HOME)."""
    try:
        home = Path.home().resolve()
        tmp = Path(tempfile.gettempdir()).resolve()
        if tmp != home and home not in tmp.parents:
            return None
        fallback = Path("/tmp")
        if fallback.is_dir():
            fb = fallback.resolve()
            if fb != home and home not in fb.parents:
                return str(fb)
    except OSError:
        pass
    return None


def starter(model: str, effort: str, timeout: float) -> Callable[[str], Reply]:
    """The real start: own standalone server, empty folder outside $HOME, isolated config, only the text on stdin."""
    def start(text: str) -> Reply:
        exe = shutil.which("opencode")
        if not exe:
            return Reply(error="opencode not found on PATH")
        base_env = os.environ.copy()
        global_cfg, cfg_dir, cfg_err = _load_global_config(base_env)
        if cfg_err:
            return Reply(error=cfg_err)
        inline_cfg = json.dumps(build_config(global_cfg, cfg_dir))
        root = _temp_root()
        try:
            with tempfile.TemporaryDirectory(dir=root) as empty, tempfile.TemporaryDirectory(dir=root) as state:
                empty_cfg = Path(state) / "cfg"
                empty_cfg.mkdir()
                db_path = Path(state) / "blind.db"
                env = base_env.copy()
                env.pop("OPENCODE_CONFIG", None)
                env["OPENCODE_CONFIG_DIR"] = str(empty_cfg)
                env["OPENCODE_CONFIG_CONTENT"] = inline_cfg
                env["OPENCODE_DISABLE_PROJECT_CONFIG"] = "1"
                env["OPENCODE_DISABLE_CLAUDE_CODE"] = "1"
                env["OPENCODE_DISABLE_CLAUDE_CODE_PROMPT"] = "1"
                env["OPENCODE_DB"] = str(db_path)
                done = subprocess.run(command(exe, model, effort), input=text, cwd=empty, env=env,
                                      capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
                sid = _session_id_from_stdout(done.stdout)
                session = _read_session_db(db_path, sid)
        except subprocess.TimeoutExpired:
            return Reply(error=f"timeout after {timeout:g} s")
        except OSError as e:
            return Reply(error=f"start failed: {e}")
        return parse(done.stdout, done.returncode, done.stderr, session)
    return start


def _named(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return value


def _model_arg(value: str) -> str:
    value = _named(value)
    if "#" in value:
        raise argparse.ArgumentTypeError("pass effort via --effort, not #variant in --model")
    return value


def _positive_float(value: str) -> float:
    try:
        num = float(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError("must be a number") from e
    if not math.isfinite(num) or num <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return num


def _guarded(start: Callable[[str], Reply]) -> Callable[[str], Reply]:
    """An unexpected exception of the start becomes a reason in the record, not a traceback."""
    def call(text: str) -> Reply:
        try:
            return start(text)
        except Exception as e:  # noqa: BLE001
            return Reply(error=f"start raised {type(e).__name__}: {e}")
    return call


def main(argv: List[str], start: Optional[Callable[[str], Reply]] = None) -> int:
    parser = argparse.ArgumentParser(prog="blind_opencode.py", description="Blind run in its own process, OpenCode.",
                                     epilog="Limit: " + LIMIT)
    parser.add_argument("task_file", type=Path)
    parser.add_argument("out_file", type=Path)
    parser.add_argument("--model", type=_model_arg, required=True)
    parser.add_argument("--effort", type=_named, required=True)
    parser.add_argument("--timeout", type=_positive_float, default=1800)
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        task = args.task_file.read_text(encoding="utf-8")
        out = args.out_file.open("x", encoding="utf-8", newline="\n")   # "x": never overwrites an earlier record
    except (OSError, UnicodeDecodeError) as e:
        print(f"blind_opencode: NOT RUN, {e}", file=sys.stderr)
        return 2
    with out:
        record = conduct(_guarded(start or starter(args.model, args.effort, args.timeout)), task, PROBE_LIMIT)
        record.update(harness="opencode", model=args.model, effort=args.effort)
        json.dump(record, out, ensure_ascii=False, indent=1)
        out.write("\n")
    print(f"blind_opencode: {'BLIND' if record['blind'] else 'NOT BLIND'}, probe {record['probe_tokens']} of at most "
          f"{PROBE_LIMIT} tokens, run {record['input_tokens']}")
    for reason in record["reasons"]:
        print("  " + reason)
    print("Limit: " + LIMIT)
    return 0 if record["blind"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
