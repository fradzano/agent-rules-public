---
name: ar-intake
description: Use before proposing a rule, skill or yardstick change or writing into another repo's staging.
---
# ar-intake

Writing an input into another repo: an observation, a finding or a proposal that belongs there, not where you work. It
stands under the core; where it seems to differ from the core, the core applies and you report the difference.

## Why inputs exist

The rule set learns through inputs: observations from other repos, feedback after some days of use, and unsolicited
feedback of the agent. An input is how a lesson from one repo reaches the repo that owns the matter, also the
one your rules come from.

## Before a proposal to change a rule

A graveyard is the list in which the repo of a rule keeps its discarded proposals. Before you propose a change to a
rule, skill or yardstick, look for discarded predecessors of your proposal in the graveyard that the `AGENTS.md` of that repo names. If you find one, name it and say what is new in yours; without anything new, say so to the human, who decides whether it goes on. If you find none, say that you looked. If no graveyard is named there, or you cannot open it, do not search further: say that it was not checked, and why. A
proposal still takes the core's path for rules: the responsible human first, then a blind gate.

## Where the input goes

The target is the other repo's `staging/` folder, or the place its `ar:places` declares for it.
Write one entry, a file, or a folder whose README carries the head. The head names date, author, status, occasion, next step and owner; a new entry is `received`, its next step triage, its owner the receiving repo's owner. You do not take your
own input over into the other repo's canon.

Writing into a shared repo and any push are outward, unless a signed workspace declaration covers the push, and need the human's approval for exactly that action.

## Abstraction by the source repo's confidentiality

How abstract the input must be follows the confidentiality of the repo it comes from, not of the target:

- `private`: the content leaves only abstracted, without names, amounts or case content;
- `internal`: it may go into the remotes of the source repo's signing authority, not to third parties;
- `public`: no limit beyond the core.

Without a declared level, the source repo counts as `private`. Names of projects, clients and employers never travel by
default.

## Format: an error report in five steps

An input that reports a failure follows five steps:

1. **Promise:** what was supposed to happen.
2. **Reality:** what happened, with its evidence state (verified, plausible, unverified).
3. **Delta:** the difference, as precisely as the evidence allows; an honest estimate beats a precise wrong number.
4. **Root cause:** a mechanism, never a culprit.
5. **Structural consequence:** what changes so the mechanism cannot repeat, proposed, not decided.

An input that is not a failure (an observation, a proposal) names its occasion, what it observed with evidence state, and
what it proposes; a proposal to change a rule adds the graveyard check above.
