---
name: ar-yardstick
description: "Use before building a yardstick: the five tests, scenarios, author versus yardstick, effect probe."
---
# ar-yardstick

Building a yardstick: what a piece of work is measured against, fixed before the work exists. Building the yardstick is a
step of its own; reviewing against it is ar-review. This skill stands under the core; where it seems to differ from the
core, the core applies and you report the difference.

## What a yardstick is, and where the tests apply

Yardsticks are the core, a spec, a scenario, a test and a mechanical check. The core is a standard and is measured
by five tests. Every yardstick passes them; the core is the first yardstick, and every further one rests on it. This
holds for everything built on the core, in every repo, for every piece of work, but only where there are
cases, edges or invariants (defined in ar-review). Exploration needs no yardstick; its result is called "not
reviewed".

## The five tests

1. **Falsifiable.** For every sentence of the core there is a scenario in which its violation is observable; a sentence
   without one is struck or moves to the personal layer. An appeal is a demand that is announced but not checked,
   measured or enforced ("make no mistakes"). It cannot be measured directly; its occurrence, strength and effect can be
   captured indirectly, and whoever fixes a scenario or a test case in advance can measure.
2. **Versioned in advance.** The yardstick stands in version 1 before the work exists. Measuring work that already
   exists is the minimum, allowed only for such work, and needs a yardstick derived blind, by someone who has not seen the
   work.
3. **Changes visible, dated, counted, never by whoever just failed.** A change to a yardstick is a proposal and takes the core's path for rules: the human first, then a blind gate. Before proposing a rule change, look for discarded predecessors in the graveyard of the rule's repo, as ar-intake says.
4. **Not written by those it checks.** Whoever writes a piece of work did not write its yardstick alone; for an
   agent, the instance that writes the code wrote neither the spec nor the test. Another model is not required;
   one model family must suffice. The intelligence belongs in the yardstick, so building the yardstick runs on the
   expensive tier; which model that is, the labels `Roles` and `Gate model` say. Four consequences:
   1. Back channel: whoever writes the code does not change the yardstick, but may and must report contradictions in the
      spec; the change goes through test 3.
   2. If the yardstick consists only of tests, a second instance checks what tests cannot catch.
   3. Blind spots shared by a model family are balanced only by a source outside the model: real scenarios, the human,
      public sources. The result names this limit.
   4. Reward hacking and overfitting to tests become scenarios of the scenario stage (ar-build).
5. **Discriminating.** A deliberately broken run, a scenario in which a sentence is violated, fails against the core: the violation is detected.

For a yardstick other than the core, read "the core" in tests 1 and 5 as that yardstick.

## The scenario stage

Tests 1 and 5 need scenarios before the build. A scenario is a run of the real world (forward, backward, degraded) in which a
violation would be observable, derived blind from the requirement, not copied from the work. Reviews of real transcripts
supply scenarios and calibration; public sources are the second source of scenarios. Fix the oracle (what counts as a violation, read from what the run did) before the first run; change it only by test 3.

## Thresholds and disagreeing reviewers

Two things are material for this skill: a gate that judges against a preference (a degree, "good enough") instead of a
threshold, and the missing rule for reviewers who disagree. When you build a yardstick, turn degrees into thresholds a
reader can decide; when reviewers contradict each other in their normative judgement (ar-review, no arbiter), treat the contradiction as a finding about the yardstick and take it to the
human, not to a third reviewer (ar-review).

## Mechanics as yardstick

The verdict stands in the text. Use mechanics where a tool can check the fact itself and either the check repeats over many changes or a break would be irreversible. Every mechanical check is a
yardstick: it stands before the work it checks; a deliberately broken case fails it; it names its limit and reports when it
did not run or checked nothing; it is changed visibly and with a date, never by whoever failed it, and never
written alone by whoever's work it checks. A hook the agent writes for its own work counts only after the human has signed
it. A mechanical check shows existence and fulfilment, never that something is complete or correct. A new test counts
as evidence only once a targeted change to the checked code has made it fail.

## The effect probe

The effect probe is the tool of word economy: if striking a sentence changes nothing, the sentence gives back its words.
Whether a sentence works is decided by the effect probe, in this order:

1. Fix scenario, oracle, model and effort before the first run.
2. Calibrate without the sentence: 10 runs. If none goes wrong, there is no room; the result is "not measurable", which
   strikes nothing.
3. Only if at least one calibration run goes wrong: 10 runs with and 10 without the sentence, on exactly the same model and
   effort as the calibration that showed the room.
4. Fix the separation threshold before the first run. It is a proposal, not decided; the human sets it. Proposed starting value, unvalidated: the failure counts differ by at least 5; coarse, small effects stay invisible.

Each sentence's result is one of: effect, no effect, not measurable, or not run (budget). "No effect" is a proposal to strike and takes the path of test 3.
