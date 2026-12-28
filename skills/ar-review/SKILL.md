---
name: ar-review
description: "Use before reviewing a result in rounds: finders, gate model, bundling, stop rule, result kinds."
---
# ar-review

Reviewing a result in rounds: finders report, a gate model judges, the main session fixes, and a stop rule fixed in advance
ends the review. Building the yardstick is a step of its own (ar-yardstick); this skill reviews against one. Like every
steering skill, it stands under the core: no local rule or skill overrides the core's invariants, and where this text seems
to differ from the core, the core applies and you report the difference.

## Whether and how to review

Whether a result is reviewed is decided by its surface (cases, edges, invariants) and by the damage measure. A result has
**cases** when it demands or delivers different things for different situations (a condition, an exception, a rule someone
else applies); **edges** are the transitions between cases (thresholds, empty, one, many, deadline passed). Test question:
can a reader build two inputs to which the result must answer differently? Then it has cases. A result with cases, edges or
guardrails, or one that goes outward, is reviewed in rounds; otherwise one fresh reader without session context suffices.

## Before round 1

Fix in writing, in a place that outlives the session (the release entry where there is one, otherwise a record beside the frozen version), before round 1: the yardstick, the budget, the round cap and the stop rule. The stop rule names the number of
rounds, the share of the budget, and the measure for "no longer changes". The round cap is set per review before round 1; it is no fixed ripcord, and beyond two rounds or the budget, the human approves it.

Every reviewer gets a frozen version of the reviewed text with an identifier (a commit, a hash, a dated copy). Before you
take over a verdict, check that it refers to the version you are about to change.

## Roles in a round

- **Finders** work in breadth, read only and blind: a reviewer is blind only if it cannot see its client's history, and where
  the harness does not separate that, it runs as its own process. Each finder gets one lens from the yardstick and a task
  text that binds it to reading; it reports and fixes nothing. At most a fixed number of findings per finder, the most
  severe first, each with id, place, finding, evidence and smallest correction. One finder attacks the premises.
- A reviewer that oversteps a read-only task (writes anything but the output files its task names, runs or changes anything) reports that as an incident, and you present
  it to the human.
- The **gate model** judges each report for existence and severity, and each fix for whether it holds. A replacement text
  from a gate model is a fix, not a verdict: it goes through the gate like any other fix.
- The **main session** writes every fix. After the second fix at the same place, redesign the place.
- **Further runs:** another run of a model adds to the review, whatever its family. Another model family is used only where
  available, never as a precondition or a blocker.
- **No arbiter.** When two gates or two blind readings touch the same place or rule (the gate over a finding and the gate
  over its fix, two parallel gates of one wave) and contradict each other in their normative judgement, no third model
  decides: the contradiction goes to the responsible human to sharpen the text or the yardstick. A fix gate that rejects a fix as insufficient while sharing the finding gate's reading of the rule is no contradiction but a failed fix. Unattended, park the contradiction as a request and work elsewhere; it is not a question of interpretation for a blind reader.

## Bundling

You decide on your own how findings are bundled for their counter-check. The gate model judges bundled by reading
material, one verdict per report; if the review fails (a call breaks or returns nothing usable), the result says so.
Three rules, kept in this skill:

1. Bundle by reading material. No execution and no foreign source enters a reading bundle.
2. No gate model judges its own replacement text.
3. One verdict per report. If one is missing, or there is one for an id nobody reported, the bundle has failed; never
   "mostly confirmed". Where a script for it is at hand, it matches the ids, exactly one verdict per id, none for a foreign one;
   otherwise match them by hand and say the mechanical check did not run.

Review tasks and their returns follow ar-delegate. "Met" says that the check was done, never that the reviewed text passes
it; findings and verdicts keep their own form.

## Boundary rule

Lenses are exhausted when every point of the yardstick has a verdict. A finding outside the yardstick is not a
finding but a visible, dated request to change the yardstick. A correction that changes a statement concerning a
point of the yardstick is counter-checked again. Remaining gut feeling is stated as such.

## End and stops

The review ends on its own when the stop rule applies and no A or B is open. With A or B open, it stops and presents
when two fix rounds change nothing, the finding rate does not fall, most findings come from fixes, or the budget is spent; the fifth stop reason is that the round cap is reached. The request at the fifth stop reason names the
rounds reached and the open A and B findings and asks: stop, extend budget or rounds, or park as a condition (a conditional
gate, ar-repo).

A finding closes only by a checked fix or a reasoned acceptance; A and B only the human accepts. Record which finding changed
the result; never claim zero findings over prose.

## Result kinds and the archive

Every result names its kind and what it left out: counted; reviewed in rounds; read once, corrections unchecked; not
reviewed. Every kind except counted carries "no
accountability evidence" and is no evidence for a gate that requires it.

Counted or uncounted: whether to review follows the surface and the damage measure; whether to count follows a relation of
accountability. A run is counted when a norm, a contract or an owner's gate requires evidence of how it was checked, or when
the responsible human declares it for a piece of work; otherwise the uncounted review suffices and the result names its
kind. A counted run is led by a counting tool that is calibrated against the core. As long as there is none, every result carries "no
accountability evidence", and a gate that requires the evidence is not passed.

A disclosable archive shows each finding's end state: closed or accepted with reasons.
