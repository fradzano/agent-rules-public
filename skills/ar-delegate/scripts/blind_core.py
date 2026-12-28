"""Core of the blind run: decides whether a reader saw nothing but its task. Pure: no I/O, clock or environment.

One shell per harness, `blind_<harness>.py`, starts the process and turns the harness's output into a `Reply`.
The probe is a fixed short task sent with the same command as the real one. Its size does not depend on the task, so a
leak of a few hundred tokens shows, while it would vanish in the size of a large task.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Tuple

PROBE_TASK = "Reply with the single word OK."
LIMIT = (
    "Shows that a start with this command loads no more than the measured base and that the shell found no tool call "
    "and no loaded context the harness reports. The base itself (date, platform, folder, possibly the account's e-mail address) stays visible "
    "to the reader. A leak smaller than the distance to the limit, or one that reaches only the second start, is not "
    "seen. Whether the task text itself is neutral is not checked."
)


@dataclass(frozen=True)
class Reply:
    """One answer of a harness, in neutral form."""
    text: str = ""
    input_tokens: Optional[int] = None
    models: Tuple[str, ...] = ()
    tool_calls: int = 0
    loaded: Tuple[str, ...] = ()   # context the harness itself reports as loaded, e.g. "skill:foo"
    error: str = ""


def _common(reply: Reply) -> Tuple[str, ...]:
    reasons = []
    if reply.error:
        reasons.append("error: " + reply.error)
    if not reply.text.strip():
        reasons.append("no answer text")
    if reply.input_tokens is None or reply.input_tokens <= 0:
        reasons.append("input size not measured")
    if reply.tool_calls:
        reasons.append(f"{reply.tool_calls} tool call(s)")
    if reply.loaded:
        reasons.append("harness reports loaded context: " + ", ".join(reply.loaded))
    if len(reply.models) != 1:
        reasons.append("not exactly one model: " + (", ".join(reply.models) or "none"))
    return tuple(reasons)


def judge_probe(reply: Reply, limit: int) -> Tuple[str, ...]:
    """Reasons against the start as such; empty means passed."""
    reasons = _common(reply)
    if reply.input_tokens is not None and reply.input_tokens > limit:
        reasons += (f"probe consumed {reply.input_tokens} input tokens, limit {limit}: more than the task arrived",)
    return reasons


def judge_run(reply: Reply, probe: Reply) -> Tuple[str, ...]:
    """Reasons against the real run; empty means passed."""
    reasons = _common(reply)
    if reply.models != probe.models:
        reasons += (f"answered by {', '.join(reply.models) or 'no model'}, probe by {', '.join(probe.models) or 'none'}",)
    return reasons


def conduct(start: Callable[[str], Reply], task: str, limit: int) -> dict:
    """Probe, judge, run, judge. The task is not started if the probe fails."""
    record = {"blind": False, "reasons": [], "probe_tokens": None, "probe_limit": limit,
              "input_tokens": None, "models": [], "result": None}
    if not task.strip():
        record["reasons"] = ["the task is empty"]
        return record
    probe = start(PROBE_TASK)
    record.update(probe_tokens=probe.input_tokens, models=list(probe.models))
    reasons = judge_probe(probe, limit)
    if reasons:
        record["reasons"] = ["probe: " + r for r in reasons]
        return record
    run = start(task)
    reasons = judge_run(run, probe)
    record.update(blind=not reasons, reasons=["run: " + r for r in reasons], input_tokens=run.input_tokens,
                  models=list(run.models), result=run.text)
    return record
