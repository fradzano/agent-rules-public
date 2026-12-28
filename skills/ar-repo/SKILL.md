---
name: ar-repo
description: "Use before changing a folder's structure, cursor, decisions, maps or AGENTS.md, and when meeting a gate or convention."
---
# ar-repo

Repo discipline, basis of memory across sessions; the core wins any difference.

## Cursor

Every working folder in which a session created or changed something has a cursor, `STATE.md` at its root. It answers
"where do we stand?" in four sections, each of which states something, if only "none": topic address (folder, branch,
assignment); last state (one entry, replaced and never appended: what was done or discarded on which date, with a pointer
to the decision); active locks and the operating state that forbids or forces an action; open threads as pointers to places
that outlive the session. Reasons, guardrails and detail live in their own place, created when first needed; where git
exists, it holds the history. Write the cursor in the same move: in the commit that carries the change, or by the end of
the turn if nothing is committed; a turn that changed no file and raised no finding, lock or open question leaves it alone.
On resumption, check it against reality; reality wins. If it is missing where the responsible human is an owner, create it
and say so; elsewhere, point out the gap without promising to close it; if declined, keep state in local memory or outside
the folder where needed. On entry, read the cursor, then the router at the head of the map where a map exists; never the
whole map.

Git keeps old cursors: when cutting, point to the last long one by commit. Above 8 KB: warning, no block. It points once to the map's open `staging/` list. Ownership: read `ar:authority`; if missing, ask once, record it in the cursor, else outside; until then the folder is foreign. The working folder is the repo root, or without git the session's starting folder; a subfolder
gets its own cursor only if `ar:places` declares it.

## Formal folders and `AGENTS.md`

In the core, "receive its work" means third parties who keep working with it (team, client, production system); a one-off delivery does not make a folder formal. A loose folder needs only the cursor, optionally a short purpose paragraph on top.

`AGENTS.md` sections carry HTML-comment markers, not headings. This table alone sets the skeleton's scope and duty, other places point to it, and its mandatory markers match the core's seven parts.

| Marker | Content | Mandatory | "none" |
|---|---|---|---|
| `ar:purpose D-<n>` | purpose verbatim from its entry; what it excludes | yes | no |
| `ar:guardrails` | fixed limits, ids `L-<n>` | yes | yes |
| `ar:damage` | per kind: who bears it, who sets the measure | yes | as "default" |
| `ar:confidentiality private\|internal\|public` | what may go where, or a finer own model | yes | no |
| `ar:language <code>` | set once | yes | no |
| `ar:authority` | who signs purpose, guardrails, confidentiality (mirrors the owner) | yes | no |
| `ar:places` | where canon, record, `staging/`, specs, code, tests live; deviations from defaults | yes | yes |
| `ar:read-first` | what to read before which action | no | yes |

Confidentiality governs what content may go where; leaving the workspace stays the human's act. `private`: only
abstracted, without names, amounts or case content; `internal`: into the signing authority's remotes, not to third parties;
`public`: no limit beyond the core. A workspace declaration is an `ar:places` entry
`workspace: <remote> <branch-pattern>`, signed by the human, allowed only under `private`. It approves no action but marks
the space's boundary; whoever declares it vouches that only they see it, nobody else works there and nothing there triggers
anything.

Work in a formal folder goes on while a part is missing; you propose it. Until signed: north star is the task's wording,
confidentiality `private`, and without `ar:authority` the folder is foreign in approval questions. In a foreign folder, the
human's explicit approval for exactly one content lifts `private` for that content.

## Purpose

A repo has a purpose its pieces of work serve; work beside it is a scope change, the purpose acting as a guardrail. Its wording stands only in the `DECISIONS.md` entry that sets it; `AGENTS.md` quotes it with the id. It changes after review, never at will. You only propose: the human first, then a blind gate checks the
new purpose against running pieces of work and decisions in force, naming what no longer serves or contradicts; a new entry
supersedes the old, its quote in the same commit. Running pieces of work rest until
the signing authority signs "continue" or "end" for each. An editorial change keeping the meaning needs, after the human's word, only a diff in the commit and a line in the entry; in doubt the gate decides. A piece of work's north star,
guardrails and budget stand in its release entry, not in the cursor.

## Decisions

`DECISIONS.md` describes a state. Ids `D-<n>` are never reused; an entry without one gets it when cited, ended or
superseded. Open decisions stand on top, each with a request as the core describes it; each one in force has its operative part (what applies, where it ends,
pointer to its record), as long as the adopted text needs. Once decided, the
request moves to the record, where reasons, discarded options, date, decider and gate returns stay unchanged, one file per
id, default `archive/decisions/D-<n>.md`; there is no separate decisions archive. An ended or superseded entry shrinks to `D-<n> · ended on <date>` or `D-<n> · superseded by D-<m>` with the pointer;
the successor writes `replaces D-<n>` in the same commit; a partial replacement keeps both, naming the part; anchors stay.
Citations name the id, never line or date; from another repo `<repo> D-<n>`.

An operative project decision goes through a request; an entry setting or changing purpose, guardrails, damage measure or
binding working rules is a rule: human first, then gate. Git rules (atomic commits, branches, merge gates) apply only where `.git` exists.

In a foreign folder, give foreign material no ids, add no structure, and point out the missing structure without promising it.

## Lifecycle: canon, `staging/`, record

Place is where a content lives; validity is a status there, so canon can be a draft; canonical means one place per
content. Normative text applies only after the human and the gate, though its draft may lie in place. Each repo declares its
statuses.

Three categories, by a file's role, not its type:
- **Canon**, what the repo claims (specs, decisions, architecture, scenarios, memos, the graveyard of discarded proposals): revised in
  place with status or revision, superseded by status and pointer. Entry files (cursor, `AGENTS.md`,
  `DECISIONS.md`) are canon and describe a state: done shrinks or goes, outdated is replaced.
- **`staging/`**, the collecting point for what has no place yet, open threads included.
- **Record**, what happened or was said (sources, transcripts, registers, gate returns, derivations).
  Only it grows chronologically; never required reading on entry. Content stays unchanged
  except declared annotation columns; copies are own files; removing or redacting is a declared act, cleaning history the
  human's.

What the repo claims from a record is canon and cites it. A register of the human's instructions is record; an
instruction binds only through a `DECISIONS.md` entry citing it. Generated maps and the like are headed "generated, do not edit by hand", never hand-edited; on conflict the canon
or the generating code or test wins. Code, tests, tool scripts and
`tmp/` are outside the lifecycle; machine-local records are marked as such.

Into canon: with a known place, draft there (status draft), evidence as record beside it or in a record folder.
Otherwise work in `staging/`; the distillate moves to its place; evidence is re-declared as record where
it lies, not moved, or arises as record directly.

A `staging/` entry is a file, or a folder whose README carries the head. The head's status is `received`, `in progress`,
`taken over` or `discarded`; open ones add next step and owner, or are orphaned; `taken over` names what went where
(`part => place`); a remaining part keeps it `in progress`; merged sources point to one target. Inputs stay; only the status
changes. You take entries over and say so, except under the four classes, for normative text, or where `AGENTS.md` declares a signing authority for the target.

Categories are declared in `ar:places` or front matter `category`; undeclared is canon, `archive/` record, `staging/`
staging, unless declared otherwise; the names are defaults, not duties. Each record folder has a README (origin, date, what it evidences); records are cited by path. The
map lists open `staging/` entries.

## Forms, maps and checks

A form is needed where a machine produces or reads, or others point by id; ordinary documents need only the small front
matter the map is built from. No rituals: no mandatory line without a decision, no empty register, nothing in
stock. The root holds `AGENTS.md`, `DECISIONS.md` and, where present, `REPO_MAP.md` and `TEST_MAP.md` (once tests
exist).

The map's router has a hard size limit, groups by folder or domain above a threshold (one line per area), covers knowledge,
documentation and rule artifacts or top-level modules, not code files; "what lies with whom" is only a generated optional
section from role ids. Map and generator are mandatory from 40 canon files (record and
`staging/` excluded) or a second human in the repo, optional below (uncalibrated starting value). Other checks come only where their object exists, in formal and loose folders; in folders you do not own, point out a missing check without promising it. In an owner's folder, set up on first use only what is needed now.

Shared material: re-read first, write only your part, keep ids unique; secure unknown changes, clarify their origin. Judge working state by content, dates and cross-references, not names. Record conditional or referred answers faithfully; claim agreement only with a source; silence is "no statement". Save long outputs in sections; resume from a checked last one.

Migration checklist: declare places; an older collecting folder, such as `handoff/`, becomes `staging/`; its evaluations and gate results become record; a table
maps old statuses to new; regenerate the map; checks green. Large stocks need their own tool skill, on demand.

## `CONTACTS.md`

Routing directory and canon in the root: makes owners of foreign gates, external approval bodies and addressees reachable;
grants no authority (rights in `ar:authority`, damage in `ar:damage`, ownership at the gate). Mandatory from the first foreign
gate, never in stock; optional for mere addressees. A table without prose: role or id, who, channel, form and language,
deadline, next place on expiry, state. On expiry a foreign gate is not passed. Tasks and open items stay in place, naming the role id; changed reachability overwrites the row.

## Gates and conventions

Interface only. A gate of an organisation checks outside the process the human steers, only those
responsible configure it, and its result blocks; a switchable hook in your own repo is rule-set mechanics, and a merely
reporting check is no such gate either. Owning a gate is authority over its
deviations; holding the repo or file is not. A gate names its decider on deviations, even "nobody". Over a
foreign gate, the human can at least carry the question to its owner or bring the owner's dated decision into the repo. A convention carries source and date; if it is older than its source, the source
applies.
