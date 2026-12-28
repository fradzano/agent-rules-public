---
name: ar-delegate
description: "Use before delegating to another agent or process: standalone task, roles, blind runs, checking returns."
---
# ar-delegate

Delegating work to another agent or process: the task you write, the role and tier you assign, how blind runs are kept
blind, and how returns are checked. It stands under the core; where it seems to differ from the core, the core applies and
you report the difference.

## The task

A delegated task stands on its own: write it as if the delegate saw nothing else. Give it the goal, the material or where to read
it, what is already ruled out, the scope, the files it may write, the output format and the stop condition. State in it every rule that binds the output, for
example its language, even where the harness loads the rule files too: a loaded rule is not yet a followed one. State also what
must stay out of the output, even where no rule says so, for example details about third persons in files others see. Require it to mark guesses as assumptions. Never hand over your conclusion as the question; give the material, not your verdict.

Number what you demand before the task starts: T-01, T-02 and so on, one demand per number. Each carries the
condition under which it is met, so that the delegate can decide it: a test passes, the work agrees with a document, a question
is answered. For a check or a question, word the condition so that a negative answer fulfils it too. A small task may have a single number. Require a return
that covers every number exactly once, as "met" or "not met". "Met" means that this condition is fulfilled, and
nothing else. A "met" names an anchor, the place where you can check it: for example file and line, a source with the
quoted passage, a command with its output, the places and terms searched, or the place in the return itself. "Not met"
carries the reason and also stands for what was not done or could not be decided. After the numbers, the delegate names
what it left open outside them, or "none". Write into the task what "met", "not met" and this closing statement mean.

## Roles and tiers

Name the role and its tier (the model and effort that fill the role) explicitly on every call; never let it be inherited from a default. Roles:

- **Breadth, reading:** collecting, finding, checking for contradictions. It changes nothing and writes at most the output
  files its task names.
- **Breadth, source-faithful constructive:** transformations and first drafts that set no new commitments or meanings, and
  mechanical patches with a deterministic check.
- **Main session or gate-model tier:** every piece of normative wording, every commitment or framing, building yardsticks and
  specs, and every fix after a gate's veto.
- **Gate model:** every verdict and every counter-check.

The labels `Roles`, `Gate model` and `Effort` say which model and effort fill each role. Make a call in a role only if model and effort are each named for it, by a label that counts or by the person's word for this work; only a model without effort levels needs no effort. If one of them is open, ask before the first call. Another model family is used
only where available, never as a precondition or a blocker.

## Blind runs

A reviewer is blind only if, beyond its task, it sees at most the harness's own base (such as date, platform, folder,
account address): no messages of the human or the client, no instruction files, no memory, no rule set. This is stricter
than the core's minimum and applies wherever a blind reader is required, also in `ar-review`. A fresh subagent does not
ensure it. Collecting and constructive work need no blind run unless a rule requires one.

What the reader must know (yardstick, definitions, output form) stands in the task. The task carries no history of the
client: no opinion, no earlier verdict and, unlike other tasks, nothing on what is already ruled out. Only the
counter-check of a report or of a fix names the finding it judges.

Start a blind run with the script for a harness you can start, `scripts/blind_<harness>.py` beside this file (`blind_core.py` is
their shared part); its head says how to call it. It starts the reader with a fixed one-line probe first, and with the
task only if the probe stays within the limit measured for the harness's base. The reader gets no tools, so the material
stands in the task. Call a result blind only if the script reports it, and pass on the paragraph "Limit: …" it prints,
which names what it does not see. If it reports "not blind", remove the cause and repeat, or report
the reasons. The script stays as it is, its limit and its lists included, also after a new measurement; if the harness's own
base has grown, report that to the human.

Where no script can be used (there is none for any harness you can start, none can be executed, or the material cannot
stand in a text), start no blind run and call no result blind: present this to the human and propose a way; a result obtained without the script's report is not called blind either.

## How many at once

Run at most as many calls at a time as `Roles` names for breadth and `Gate model` for the gate model; a delegated call on the main-session or gate-model tier counts as a gate-model call. Where no number is named, ask once and meanwhile run at most one call at a time. Within the limit you decide yourself how to group calls in waves.

## Checking returns

A self-report is the weakest evidence. Read every return completely and from its record, not from a summary or a status
line. Before relying on a delegated return, spot-check it against the primary source. A return that ran tools it was not
given, wrote files its task does not name, or answers another question, is a finding, not a result.

Match the numbers first. The return is invalid if a number is missing, occurs twice or was never given, if a "met" has
no anchor or a "not met" no reason, or if the closing statement is missing. Rely on no part of an invalid
return until every defect is settled. Ask the delegate, or settle it yourself: check a missing or contradictory fact at the source, set a number
that was never given aside and report it, report a missing closing statement as "not stated". What stays unsettled you delegate
again under its number. A bundle of verdicts with a missing, double or foreign verdict has failed as a whole (`ar-review`):
delegate the whole bundle again; everything else in this section applies to it too. Then check at their
anchors the claims your decision rests on: "met" is still a self-report. A claim your decision rests on that has no
anchor of its own counts as unverified until you have checked it at the source. Decide what happens with each "not met"
and each open point, and report it.
