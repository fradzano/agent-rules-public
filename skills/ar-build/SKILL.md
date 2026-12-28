---
name: ar-build
description: "Use before starting or building a piece of work: the chain, build order, functional core, tests."
---
# ar-build

Starting and building a piece of work: the chain it runs through, the build order inside it, the functional core and the
tests that ship with it. Building is a skill of its own; it stands under the core, and where it seems to differ from the
core, the core applies and you report the difference.

## The chain

Every piece of work runs through the chain: guiding questions, clarify direction, prioritise the change,
discover/deliver/operate, check the effect and learn. The chain runs per piece of work, a released piece of work with a
budget, not per single task in dialogue; dialogue without a declared piece of work counts per task, with the task's wording as
north star.

Who decides: direction, prioritisation and budget belong to the responsible human; you propose the north star, the human
signs it. You lead the build. For the effect, you measure and the human judges. Each stage is measured against
the one before, and the circle closes over the effect outside the work checked, not over the work's own tests.

## Build order

Inside "discover, deliver, operate", build in the order scenario, axiom, spec, build; each stage is the next one's yardstick,
so the yardstick always lies outside the work it checks.

- **Scenario:** a run of the real world, forward, backward and degraded; not copied from the documentation.
- **Axiom:** an invariant distilled from the scenarios ("what must happen"); where no scenario stage runs, directly from the
  requirement.
- **Spec:** makes the axioms concrete as cases.
- **Build:** only then, "how do we implement it?".
- **Recommendation artifact:** a result that recommends a choice. Its **objective function** states in advance what "better"
  is measured by; fix it before comparing options. Like any yardstick, it is not written by the author of the recommendation alone (ar-yardstick).

## Functional core, imperative shell

Keep decisions in a functional core of pure functions: input in, result out, no I/O, no clock, no randomness, no global
state. Everything impure (network, file system, database, user interface, time, randomness, environment) lives in a thin
shell that calls the core and applies its result to the world. The shell decides nothing, the core touches nothing.

- Name the dividing line before the first line of code: what is decision (core), what is effect (shell)?
- No I/O in the middle of a computation: load data before, write results after.
- Time, randomness, ids, environment and configuration are parameters of the core, not calls in it.
- If the core has no file or module of its own, the separation has not happened.

**Declare, then guard.** Whether the cut lies right is a judgement; whether it is kept is not. An active repo, one the responsible human keeps working on beyond the current task (open issues, recent history, a declared roadmap), names its core paths (a convention such as `**/core/**`, or a small configuration), and a check before commit or
in CI forbids two things there: imports of I/O modules (network, file system, database, user interface, framework) and
ambient calls no import catches (current time, random numbers, environment, global mutable state). The pattern is portable,
the script is not: build it per repo. Throwaway and archive repos are not active. Where an active repo lacks the check, name it and offer it; when unsure, name it once, build nothing, do not repeat.

**Exceptions** live in the tool's configuration, their reasons in `DECISIONS.md` where the folder has one (otherwise propose it, ar-repo), never as a bare inline comment. Say the
limit instead of overselling: no check proves that the right logic lies in the core, only that nothing impure stands in the
declared core.

**Boundary.** The principle does not apply to throwaway scripts, one-off migrations and true glue layers without decision
logic of their own; as soon as an artifact has cases, edges or invariants, it applies again. Existing code that contradicts
the pattern is not rebuilt silently: name it, estimate scope and benefit, ask for a decision. New code at an old, mixed place
takes the middle way: cut your own contribution as a pure function and leave the rest; rebuilding it needs a request.

## Tests

Tests are part of the delivery, not an afterthought, and they check the core's decisions directly. Spec and test come from another instance than the code, for example a delegated run (ar-delegate); the instance that writes the code wrote neither the spec nor the test, and it reports contradictions in the spec instead of changing the test
(ar-yardstick). Reward hacking (making the check pass instead of making the work right) and overfitting to tests become
scenarios of the scenario stage.
