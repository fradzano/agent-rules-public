"""Decisions of the start check: pure functions of the facts they are given.

Nothing here reads a file, the network, the clock or the environment, and no argument is changed. `agent_rules.py` gathers the facts and acts.
"""

import re

VERSION = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")

VALID = "valid"
NOT_SIGNED = "not signed by the known key"
OTHER_NAME = "signed under another name"

FIRST_RELEASE = "v1.1.0"  # counts where nobody has noted for which version the labels are settled
LABEL_STATES = ("required", "optional", "retired")
OPEN_LINE = "Open, ask before it matters"
NOT_APPLICABLE_LINE = "Not applicable"
WORD_LIMITS = {"personal": 145, "organisation": 200}

# One to three words, then a colon; the number of a list item is no word, and the colon in an address ends no label.
LABEL_LIKE = re.compile(r"(?!\d+[.)]\s)([^\W_][^\s:]*(?:[ \t]+[^\W_][^\s:]*){0,2}):(?=\s|$)")

# A tag such as {C12} or {C3a} marks a sentence of the rules. It is no word, so it is left out when words are counted;
# a layer normally holds none. A word holds at least one of the characters in WORD_CHARACTER.
CORE_TAG = re.compile(r"\{C\d+[a-z]?\}")
WORD_CHARACTER = re.compile(r"[A-Za-z0-9ÄÖÜäöüß]")


# Versions and tags


def parse_version(name):
    match = VERSION.fullmatch(name)
    return tuple(int(number) for number in match.groups()) if match else None


def _is_above(name, installed):
    """Whether `name` is a higher version than `installed`; every version is above none."""
    number = parse_version(name) if name else None
    if number is None:
        return False
    return installed is None or number > (parse_version(installed) or ())


def offer(installed, remote, local):
    offered = sorted((name for name in remote if parse_version(name)), key=parse_version)
    return {
        "newer": [name for name in reversed(offered) if _is_above(name, installed)],
        "moved": [name for name in offered if name in local and local[name] != remote[name]],
        "on_offer": installed is None or installed in remote,
    }


def pick(installed, offered, valid, held, wanted, update):
    """What is asked for and what may be taken; `held` are the valid names in the clone itself."""
    names = [name for name in valid if parse_version(name)]
    highest = max(names, key=parse_version, default=None)
    above = highest if _is_above(highest, installed) else None
    if update:
        # A name moved at the source counts with the object known here: a moved tag must not make `update` go down.
        known = [name for name in held if name in offered and parse_version(name)]
        wanted = max(names + known, key=parse_version, default=None)
    if wanted is None:
        target = above
    elif parse_version(wanted) and (wanted in valid or wanted in held):
        target = wanted
    else:
        target = None
    return {"highest": highest, "wanted": wanted, "target": target}


def judge_tag(name, inner_name, signature_ok):
    if not signature_ok:
        return NOT_SIGNED
    # `git verify-tag` accepts a tag v9.9.9 that points to the signed v1.0.1.
    if inner_name != name:
        return OTHER_NAME
    return VALID


def others(ages, hold=1800):
    if ages is None:
        return "unknown"
    return "active" if any(age <= hold for age in ages) else "none"


# Layers


def count_words(text):
    return sum(1 for token in CORE_TAG.sub(" ", text).split() if WORD_CHARACTER.search(token))


def _is_blank(value):
    return not isinstance(value, str) or not value.strip()


def read_labels(data):
    """The entries of `labels.json`, or None if its form is not met; keys not known here are ignored."""
    entries = data.get("labels") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        return None
    names = set()
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        name, since = entry.get("name"), entry.get("since")
        if _is_blank(name) or name in names:
            return None
        if entry.get("state") not in LABEL_STATES or not isinstance(since, str) or not parse_version(since):
            return None
        if entry["state"] == "retired" and _is_blank(entry.get("reason")):
            return None
        names.add(name)
    return entries


def _label_places(text):
    """Yield (label, state) for each place where a label has content or is named as open or not applicable."""
    for line in text.splitlines():
        head, _, content = line.partition(":")  # a label begins its line, so an indented one is none
        content = content.strip()
        if not content:
            continue
        listed = [label.strip() for label in content.rstrip(".").split(",")]
        if head == OPEN_LINE:
            for label in listed:
                yield label, "open"
        elif head == NOT_APPLICABLE_LINE:
            for label in listed:
                yield label, "not applicable"
        else:
            yield head, "settled"


def _label_result(states):
    if not states:
        return "missing"
    return states[0] if len(states) == 1 else "double"


def _unknown_labels(text, names):
    """What looks like a label at the beginning of a line and is none of `names`."""
    for line in text.splitlines():
        match = LABEL_LIKE.match(line)
        if match and match.group(1) not in names and match.group(1) not in (OPEN_LINE, NOT_APPLICABLE_LINE):
            yield match.group(1)


def judge_layers(personal, organisation, labels, labels_for):
    """`labels`: result of `read_labels`; `labels_for`: the version whose labels the person has settled."""
    texts = {"personal": personal or "", "organisation": organisation or ""}
    settled_for = parse_version(labels_for) if isinstance(labels_for, str) else None
    settled_for = settled_for or parse_version(FIRST_RELEASE)
    places = {entry["name"]: [] for entry in labels or ()}
    for text in texts.values():
        for label, state in _label_places(text):
            if label in places:
                places[label].append(state)
    required, retired, matches, known = {}, {}, {}, []
    for entry in labels or ():
        name, states = entry["name"], places[entry["name"]]
        known.append({"name": name, "state": entry["state"], "since": entry["since"], "found": bool(states)})
        if entry["state"] == "retired":
            if "settled" in states or "not applicable" in states:
                retired[name] = entry["reason"]
            continue
        if "settled" in states and parse_version(entry["since"]) > settled_for:
            matches[name] = entry["since"]
        if entry["state"] == "required":
            if entry.get("not_applicable") is not True:  # that line may not name it, so it settles nothing
                states = [state for state in states if state != "not applicable"]
            result = _label_result(states)
            required[name] = "open" if name in matches and result == "settled" else result
    unknown = [name for text in texts.values() for name in _unknown_labels(text, places)] if labels else []
    words = {layer: count_words(text) for layer, text in texts.items()}
    return {
        "labels": required,
        "retired": retired,
        "matches": matches,
        "known": known,
        "unknown": list(dict.fromkeys(unknown)),
        "words": words,
        "within": {layer: words[layer] <= WORD_LIMITS[layer] for layer in words},
    }


# What to do


def _in_disorder(facts):
    """Whether what is installed is not in order, so that no version is switched: row P1 of `plan`."""
    links = [part for part in facts["missing"] if part.startswith("link:")]
    if facts["installed"] is None or len(links) < len(facts["missing"]) or facts["changed"]:
        return True
    return facts["event"] != "asked" and bool(links or facts["elsewhere"])


def _stay(row, reason):
    return {"row": row, "action": "stay", "target": None, "reason": reason}


def plan(facts):
    """Whether the clone switches to another version, and why not: the first row below that applies decides.

    P1 to P7 name these rows and stand in the result under `row`.
    """
    event = facts["event"]
    asked = event == "asked"
    if _in_disorder(facts):
        return _stay("P1", "what is installed is not in order")
    if facts["target"] is None:
        return _stay("P2", "no valid version of this name here or at the source" if facts["wanted"] else None)
    if facts["pin"] and not asked:
        return _stay("P3", "you chose this version")
    if facts["mode"] == "report" and not asked:
        return _stay("P4", "you chose to be told only")
    if event in ("first", "later"):
        return _stay("P5", "this session has already read its version")
    if facts["others"] != "none" and not asked:
        return _stay("P6", "a session worked in the last 30 minutes, or that could not be determined")
    return {"row": "P7", "action": "switch", "target": facts["target"], "reason": "the switch did not go through"}


def layer(facts):
    """Whether the layer repo is brought forward, and with which notice, by its state before the run and the event."""
    state, event = facts["layer_repo"], facts["event"]
    if state == "not reached":
        return {"action": "leave", "notice": "UNCHECKED"}
    if state == "changed here":
        return {"action": "leave", "notice": "LAYER-LOCAL"}
    if state == "behind":
        if event == "first":
            return {"action": "forward", "notice": "LAYER-NEW"}
        if event == "later":
            return {"action": "leave", "notice": "LAYER-LOCAL"}
        return {"action": "forward", "notice": None}
    return {"action": "leave", "notice": None}


# State line


def _version(facts):
    return facts["installed"] or "no released version"


def _is_whole(facts):
    return not (_not_whole(facts) or facts["double"]["cores"])


def _newness(facts):
    """Third part of the line, only for a version that is checked out: the first that applies counts."""
    if facts["withdrawn"]:
        return "no longer offered"
    if not facts["reached"]:
        return "not checked for a newer one"
    if _is_above(facts["highest"], facts["installed"]):
        return "newer: " + facts["highest"]
    refused = [entry["name"] for entry in facts["refused"] if _is_above(entry["name"], facts["installed"])]
    if refused:
        return "newer offered, refused: " + max(refused, key=parse_version)
    return "newest"


def _layer_state(facts):
    if "labels.json" in facts["missing"]:
        return "not checked"
    if _layer_gap(facts) or _layer_old(facts) or _layer_match(facts):
        return "gaps"
    if facts["layer_repo"] in ("changed here", "behind"):
        return "not current"
    if facts["layer_repo"] == "not reached":
        return "not checked"
    return "current"


def _state_line(facts):
    parts = [_version(facts), "whole" if _is_whole(facts) else "not whole"]
    if facts["installed"] is not None:
        parts.append(_newness(facts))
    line = "[agent-rules] {}; layers: {}".format(", ".join(parts), _layer_state(facts))
    if facts["yours"]:
        line += "; your own in effect: " + ", ".join(facts["yours"])
    line += "."
    if facts["event"] == "later":
        line += (
            " If an earlier [agent-rules] line here names another version, work begun under it"
            " is still measured against it; say so."
        )
    return line


# Notices: each function returns its text, or None if its condition does not hold

FOLLOW_LABELS = 'Follow "Labels" in ~/.agent-rules/README.md.'
LINE_BELOW = "A line below it that may belong to it counts as part of it until the person says otherwise."
TELL_AGENTS = "Tell every agent you start that loads the layers the same."


def _part_name(part):
    kind, _, name = part.partition(":")
    return {"skill": "skill ", "link": "link line "}[kind] + name if name else part


def _not_whole(facts):
    findings = []
    if facts["missing"]:
        findings.append(", ".join(_part_name(part) for part in facts["missing"]) + " missing")
    if facts["changed"]:
        released = facts["installed"] or "version"
        findings.append("{} differ from the released {}".format(", ".join(facts["changed"]), released))
    if facts["installed"] is None:
        findings.append("no released version is checked out")
    findings.extend("{part} comes from {place}, version {version}".format(**copy) for copy in facts["elsewhere"])
    if not findings:
        return None
    return 'The rule set here is not whole: {}. Nothing was overwritten. Say "repair agent-rules".'.format(
        "; ".join(findings)
    )


def _unchecked(facts):
    sources, used = [], []
    if not facts["reached"]:
        sources.append("the package source")
        used.append(_version(facts))
    if layer(facts)["notice"] == "UNCHECKED":
        sources.append("the layer repo")
        used.append("the personal layer as it is here")
    if not sources:
        return None
    source = " and ".join(sources)
    return "{} could not be reached. This session works on {}; a newer one may exist.".format(
        source[0].upper() + source[1:], " and ".join(used)
    )


def _refused(facts):
    if not facts["refused"]:
        return None
    by_reason = {}
    for entry in facts["refused"]:
        by_reason.setdefault(entry["reason"], []).append(entry["name"])
    if len(by_reason) == 1:
        reason = next(iter(by_reason))
    else:
        reason = "; ".join("{} ({})".format(why, ", ".join(names)) for why, names in by_reason.items())
    return (
        "The source offers {}, refused: {}. They do not count as released on this machine. If the key is unknown, it"
        ' may have been changed: follow "New key" in ~/.agent-rules/README.md, not on the website, and never take it over'
        " unasked."
    ).format(", ".join(entry["name"] for entry in facts["refused"]), reason)


def _withdrawn(facts):
    if not facts["withdrawn"]:
        return None
    place = " at " + facts["address"] if facts["address"] else ""
    text = '{} is no longer offered. Which and why: "Withdrawn versions"{}; follow no other step from there.'.format(
        _version(facts), place
    )
    if _not_whole(facts):  # an update would not go through before the repair
        return text
    return text + (
        ' Say "update agent-rules" for the highest version still on offer; if one was refused for its key,'
        ' "New key" comes first.'
    )


def _behind(facts):
    if facts["event"] == "asked" or not _is_above(facts["target"], facts["installed"]):
        return None
    text = "{} is released; this session works on {}: {}.".format(
        facts["target"], _version(facts), plan(facts)["reason"]
    )
    if _not_whole(facts):  # an update would not go through before the repair
        return text
    return text + (
        ' To take it, say "update agent-rules", then start a new session.'
        " Open sessions may then change version midway."
    )


def _not_switched(facts):
    if facts["event"] != "asked" or facts["wanted"] in (None, facts["installed"]):
        return None
    return "{} was not taken: {}. This machine stays on {}.".format(
        facts["wanted"], plan(facts)["reason"], _version(facts)
    )


def _double_skill(name, harness):
    if harness == "opencode":
        effect = "OpenCode: yours is in effect, the package's is not"
    else:
        effect = "Claude Code: both are loaded, the package's as ar:" + name
    return (
        "Skill: {} exists twice, yours and the package's. {}. Nothing of yours was changed."
        " Ask the person whether this shall stay so; if yes, note the name in `agreed`."
    ).format(name, effect)


def _double_core(place):
    return (
        "Core: a second copy of the core is loaded from {}. Nothing was changed. Ask the person whether to remove it."
    ).format(place)


def _double(facts):
    texts = [_double_skill(name, facts["harness"]) for name in facts["double"]["skills"]]
    texts.extend(_double_core(place) for place in facts["double"]["cores"])
    return " ".join(texts) or None


def _layer_gap(facts):
    labels = facts["layers"]["labels"]
    gaps = [label for label in labels if labels[label] in ("missing", "double")]
    if not gaps:  # a missing file whose labels are all settled elsewhere still needs the notice
        gaps = ["what belongs in the missing " + path for path in facts["layer_files_missing"]]
    if not gaps:
        return None
    return "The layers do not settle {}. Ask before it matters, assume nothing. {}".format(
        ", ".join(gaps), FOLLOW_LABELS
    )


def _layer_old(facts):
    retired = facts["layers"]["retired"]
    if not retired:
        return None
    texts = ["{} in your layer no longer counts: {}".format(label, reason) for label, reason in retired.items()]
    texts.append("Rest no work begun under this version on it; what it forbids or narrows still holds.")
    return " ".join(texts + [LINE_BELOW, TELL_AGENTS, FOLLOW_LABELS])


def _layer_match(facts):
    matches = facts["layers"]["matches"]
    if not matches:
        return None
    form = "{} is new in {}, and your layer already has a line of that name."
    texts = [form.format(label, since) for label, since in matches.items()]
    texts.append("It counts as open; what the line forbids or narrows still holds.")
    return " ".join(texts + [LINE_BELOW, TELL_AGENTS, FOLLOW_LABELS])


def _layer_local(facts):
    # Not from `layer`, which answers for the state before the run: still behind after it means not brought forward.
    if facts["layer_repo"] not in ("changed here", "behind"):
        return None
    return "The personal layer here differs from its source ({}). Neither side was changed.".format(
        facts["layer_repo"]
    )


def _layer_new(facts):
    if not (facts["layer_moved"] and facts["event"] == "first"):
        return None
    return (
        "The personal layer changed just now. This text replaces the one loaded with this session: {}."
    ).format(facts["layer_text"])


# In the order of telling. NO-CHECK is missing here: the shell writes it when this program did not run.
NOTICES = (
    ("NOT-WHOLE", _not_whole),
    ("UNCHECKED", _unchecked),
    ("REFUSED", _refused),
    ("WITHDRAWN", _withdrawn),
    ("BEHIND", _behind),
    ("NOT-SWITCHED", _not_switched),
    ("DOUBLE", _double),
    ("LAYER-GAP", _layer_gap),
    ("LAYER-OLD", _layer_old),
    ("LAYER-MATCH", _layer_match),
    ("LAYER-LOCAL", _layer_local),
    ("LAYER-NEW", _layer_new),
)


def message(facts):
    """What the session is told; `facts` are those read again after the run."""
    line = _state_line(facts)
    written = [(kind, write(facts)) for kind, write in NOTICES]
    notices = [(kind, text) for kind, text in written if text]
    lines = [line]
    if notices:
        lines.append("Tell the person before your first result:")
        lines.extend(text for _, text in notices)
    return {"line": line, "notices": notices, "text": "\n".join(lines)}
