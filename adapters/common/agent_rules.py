"""Start check, update and pin of the agent rules: the shell around `state_core.py`.

It reads facts, does what the functions of the core say, reads everything again and prints what is there then.

    agent_rules.py check --harness claude-code                                          (JSON of the hook on stdin)
    agent_rules.py check --harness opencode --event before|first|later --session <id>   (JSON of the plugin on stdin)
    agent_rules.py status [--harness claude-code|opencode]
    agent_rules.py update
    agent_rules.py pin <version>
"""

import argparse
import concurrent.futures
import contextlib
import ctypes
import glob
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.dont_write_bytecode = True  # `status` leaves no file behind, not even in the clone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

core = None  # `state_core`, loaded in `main`, so that a missing or broken one still gives an answer

HARNESSES = ("claude-code", "opencode")
SKILLS = tuple(
    "ar-" + name
    for name in ("build", "delegate", "handoff", "intake", "repo", "request", "review", "unattended", "yardstick")
)
CORE_FILE = "ar-core.md"
LABELS_FILE = "adapters/common/labels.json"
CORE_TITLE = "# Agent rules: core"
GUARD = "No `[agent-rules]` line in this main session? Say so first."
PLUGIN, MARKETPLACE = "ar@agent-rules", "agent-rules"
ADDRESS = "https://fradzano.com/agent-rules.txt"  # website of the guide
SOURCE = "origin"

NO_CHECK = "The start check did not run ({}). Whether the rules here are whole and current is not known."
TELL = "Tell the person before your first result:"
NEXT_STEP = (
    "Start a new session or use `/clear`; `/reload-plugins` would mix old and new."
    " Open sessions may change version midway."
)

# Seconds
ASK = 5  # one question to a source
FETCH = 5
LOCAL = 10  # one Git call without network
LOCK_WAIT = 10
LOCK_OLD = 60
LOCKED = 40  # all calls under the lock together, well below LOCK_OLD
CHECK_CALLS = 21  # after this no Git call of `check` goes on
CHECK_END = 23.5  # after this `check` answers whatever happens
CREATE_SUSPENDED = 0x4  # Windows; not named by `subprocess`
IMPORT_DEPTH = 5  # Claude Code follows imports that far

# Variables that would point a call at another repository or alter what it reads
FOREIGN_GIT = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_REPLACE_REF_BASE",
    "GIT_ATTR_SOURCE", "GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS",
    "GIT_ASKPASS", "SSH_ASKPASS",
)  # fmt: skip


class OutOfTime(Exception):
    pass


class GitNotFound(Exception):
    pass


# Files and paths


def read_text(path):
    """The text of a file, or None if it cannot be read."""
    try:
        return Path(path).read_text(encoding="utf-8-sig", errors="replace")
    except (OSError, ValueError):
        return None


JSON_NOISE = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.DOTALL)
JSON_COMMA = re.compile(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])', re.DOTALL)


def read_json(path, comments=False):
    """The object in a JSON file, or None if there is none."""
    text = read_text(path)
    if text is None:
        return None
    if comments:
        for noise in (JSON_NOISE, JSON_COMMA):
            text = noise.sub(lambda found: found.group() if found.group().startswith('"') else "", text)
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def real(path):
    return os.path.normcase(os.path.realpath(str(path)))


def lies_in(path, folder):
    inner, outer = real(path), real(folder)
    return inner == outer or inner.startswith(outer.rstrip(os.sep) + os.sep)


class Places:
    def __init__(self):
        self.home = Path.home()
        self.clone = self.home / ".agent-rules"
        self.own = self.home / ".agent-rules-local"
        self.config = self.own / "config.json"
        self.keys = self.own / "release-key.txt"
        self.guard = self.own / "guard.md"
        self.run = self.own / "run"
        self.lock = self.run / "lock"
        self.core = self.clone / CORE_FILE
        self.claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or self.home / ".claude")
        self.opencode = Path(os.environ.get("XDG_CONFIG_HOME") or self.home / ".config") / "opencode"

    def expand(self, text, base):
        if text == "~" or text.startswith(("~/", "~\\")):
            return self.home / text[2:]
        return Path(base) / text

    def short(self, path):
        """The path as it stands in a link line."""
        try:
            return "~/" + Path(path).relative_to(self.home).as_posix()
        except ValueError:
            return Path(path).as_posix()


# Git


class Git:
    """Calls Git with settings of its own; every call names its repository and has a time limit."""

    def __init__(self, places, deadline):
        self.exe = shutil.which("git")
        if not self.exe:
            raise GitNotFound()
        self.deadline = deadline  # moment after which no call goes on, or None
        self.children = set()
        self.extra = {}  # repository -> variables for all calls that name it
        self.hooks_off = {}  # repository -> settings that switch off the hooks its configuration defines
        self.asking = threading.Lock()
        self.folder = tempfile.mkdtemp(prefix="agent-rules-")
        signers = Path(self.folder, "signers")
        lines = [line.strip() for line in (read_text(places.keys) or "").splitlines()]
        entries = ['release namespaces="git" {}\n'.format(line) for line in lines if line and line[0] != "#"]
        signers.write_bytes("".join(entries).encode("utf-8"))
        settings = {
            "gpg.format": "ssh",
            "gpg.ssh.program": "ssh-keygen",
            # A signature of another kind must not be judged by the person's own program and keys.
            "gpg.program": "ssh-keygen",
            "gpg.openpgp.program": "ssh-keygen",
            "gpg.x509.program": "ssh-keygen",
            "gpg.ssh.allowedSignersFile": signers.as_posix(),
            "gpg.ssh.revocationFile": "",
            "gpg.minTrustLevel": "fully",
            "commit.gpgSign": "false",
            "tag.gpgSign": "false",
            "core.hooksPath": Path(self.folder, "no-hooks").as_posix(),
            "core.fsmonitor": "false",
            "core.askPass": "",
            "credential.interactive": "false",
            "gc.auto": "0",
            "maintenance.auto": "false",
            "advice.detachedHead": "false",
        }
        self.settings = [part for item in settings.items() for part in ("-c", "=".join(item))]
        self.environment = {name: value for name, value in os.environ.items() if name.upper() not in FOREIGN_GIT}
        self.environment.update(
            GIT_TERMINAL_PROMPT="0",
            GIT_ASKPASS="",
            SSH_ASKPASS_REQUIRE="never",
            GCM_INTERACTIVE="never",
            GIT_OPTIONAL_LOCKS="0",
            GIT_NO_REPLACE_OBJECTS="1",
            LC_ALL="C",
        )

    def close(self):
        for place, _, names in os.walk(self.folder):  # Git writes objects read-only, and Windows then keeps them
            for name in names:
                with contextlib.suppress(OSError):
                    os.chmod(os.path.join(place, name), 0o600)
        shutil.rmtree(self.folder, ignore_errors=True)

    def call(self, repo, args, limit=LOCAL, given=None):
        """Exit code (None: out of time) and output."""
        with self.asking:
            if str(repo) not in self.hooks_off:
                code, names = self._run(repo, ["config", "--name-only", "-z", "--get-regexp", r"^hook\."], LOCAL)
                if code not in (0, 1):  # 1: none defined
                    return code, ""  # without this answer a hook could run, so nothing else is called
                self.hooks_off[str(repo)] = self._switch_off(names)
        code, text = self._run(repo, self.hooks_off[str(repo)] + args, limit, given)
        return code, text.decode("utf-8", "replace")

    def _switch_off(self, keys):
        """Newer Git runs hooks from the configuration of any scope, and `core.hooksPath` does not stop them.

        They are switched off by a file of this run, read after the person's settings, because `-c` cannot name a hook
        with "=" in its name, nor on Windows one that is no UTF-8.
        """
        names = {key[len(b"hook.") : key.rindex(b".")] for key in keys.split(b"\0") if key.count(b".") > 1}
        if not names:
            return []
        quoted = [name.replace(b"\\", b"\\\\").replace(b'"', b'\\"') for name in sorted(names)]
        file = Path(self.folder, "hooks-off-{}".format(len(self.hooks_off)))
        file.write_bytes(b"".join(b'[hook "' + name + b'"]\n\tenabled = false\n' for name in quoted))
        return ["-c", "include.path=" + file.as_posix()]

    def _run(self, repo, args, limit, given=None):
        if self.deadline is not None:
            limit = min(limit, self.deadline - time.monotonic())
        if limit <= 0:
            return None, b""
        command = [self.exe, "--git-dir=" + str(Path(repo, ".git")), "--work-tree=" + str(repo)]
        # Files, not pipes: a grandchild that keeps a pipe open would hold up this program.
        with tempfile.TemporaryFile(dir=self.folder) as out, tempfile.TemporaryFile(dir=self.folder) as entry:
            entry.write((given or "").encode("utf-8"))
            entry.seek(0)
            child = start(
                command + self.settings + args,
                cwd=str(repo),
                env=dict(self.environment, **self.extra.get(str(repo), {})),
                stdin=entry,
                stdout=out,
                stderr=subprocess.DEVNULL,
            )
            self.children.add(child)
            try:
                code = child.wait(limit)
            except subprocess.TimeoutExpired:
                code = None
            finally:
                if child.poll() is None:
                    end(child)
                self.children.discard(child)
                forget(child)
            out.seek(0)
            return code, out.read()

    def local(self, repo, args, **more):
        """A call without network: running out of time is an error of the whole run."""
        code, text = self.call(repo, args, **more)
        if code is None:
            raise OutOfTime()
        return code, text


def start(command, **options):
    """Start a program so that `end` reaches it and everything it starts."""
    if os.name != "nt":
        return subprocess.Popen(command, start_new_session=True, **options)  # one group, and no terminal to ask on
    # A job, because the shell tools of Git for Windows do not stand under their parent in the list of processes.
    # The program is held until it belongs to the job.
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    child = subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW | CREATE_SUSPENDED, **options)
    child.job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    process = ctypes.c_void_p(int(child._handle))
    kernel.AssignProcessToJobObject(child.job, process)
    ctypes.WinDLL("ntdll").NtResumeProcess(process)
    return child


def end(child):
    """End a child and its children."""
    if os.name == "nt":
        ctypes.WinDLL("kernel32").TerminateJobObject(child.job, 1)
        with contextlib.suppress(OSError):
            child.kill()
    else:
        for step in (signal.SIGTERM, signal.SIGKILL):  # Git removes its lock files on the first
            with contextlib.suppress(OSError):
                os.killpg(child.pid, step)
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(1)
    with contextlib.suppress(subprocess.TimeoutExpired):
        child.wait(1)


def forget(child):
    """Give back what `start` took; what runs on goes on."""
    if os.name == "nt":
        ctypes.WinDLL("kernel32").CloseHandle(child.job)


# What the harnesses load

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
CODE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]*`", re.DOTALL | re.MULTILINE)
IMPORT = re.compile(r"(?<!\S)@((?:\\ |\S)+)")


def imports(places, path):
    """Files a Claude Code instruction file imports by `@` lines."""
    text = CODE.sub(" ", COMMENT.sub(" ", read_text(path) or ""))
    return [places.expand(name.replace("\\ ", " "), Path(path).parent) for name in IMPORT.findall(text)]


def with_imports(places, files):
    seen, level = {}, list(files)
    for _ in range(IMPORT_DEPTH + 1):
        level = [path for path in level if real(path) not in seen]
        seen.update((real(path), path) for path in level)
        level = [found for path in level for found in imports(places, path)]
    return list(seen.values())


def managed_claude():
    """The instruction file an organisation may put on the machine."""
    if os.name == "nt":
        return Path(os.environ.get("ProgramFiles", r"C:\Program Files"), "ClaudeCode", "CLAUDE.md")
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode/CLAUDE.md")
    return Path("/etc/claude-code/CLAUDE.md")


def skill_names(folder):
    """Names of the skills in a folder of skill folders, or of the one skill the folder is."""
    found = [Path(folder, "SKILL.md")] if Path(folder, "SKILL.md").is_file() else Path(folder).glob("*/SKILL.md")
    for path in found:
        yield path.parent.name, path
        head = re.match(r"---\s*\n(.*?)\n---", read_text(path) or "", re.DOTALL)
        name = head and re.search(r"^name:\s*[\"']?([^\"'\s]+)", head.group(1), re.MULTILINE)
        if name:
            yield name.group(1), path


class ClaudeCode:
    def __init__(self, places, cwd=None):
        self.places, self.cwd = places, cwd

    def links(self, layers):
        """Link lines that belong into the person's file -> whether they are there."""
        file = self.places.claude / "CLAUDE.md"
        there = {real(path) for path in imports(self.places, file)}
        lines = {"@" + self.places.short(path): real(path) in there for path in [self.places.core] + layers}
        lines[GUARD] = GUARD in COMMENT.sub(" ", read_text(file) or "")
        return lines

    def _plugins(self):
        """(name, entry) of the installed plugins that are not switched off and apply here."""
        settings = as_dict(read_json(self.places.claude / "settings.json"))
        installed = as_dict(read_json(self.places.claude / "plugins" / "installed_plugins.json"))
        for name, entries in as_dict(installed.get("plugins")).items():
            if as_dict(settings.get("enabledPlugins")).get(name) is False:
                continue
            for entry in entries if isinstance(entries, list) else [entries]:
                entry = as_dict(entry)
                project = entry.get("projectPath")
                if not project or (self.cwd and lies_in(self.cwd, project)):
                    yield name, entry

    def missing_plugin(self):
        """Counts like a link line; not in `links`, because the plugin alone does not load the rules."""
        return [] if any(name == PLUGIN for name, _ in self._plugins()) else ["plugin ar"]

    def elsewhere(self):
        """Our plugin, unless its source is the clone as a folder: then Claude Code reads the clone itself."""
        known = as_dict(read_json(self.places.claude / "plugins" / "known_marketplaces.json"))
        source = as_dict(as_dict(known.get(MARKETPLACE)).get("source"))
        if source.get("source") == "directory" and real(source.get("path") or "") == real(self.places.clone):
            return []
        copies = []
        for name, entry in self._plugins():
            if name == PLUGIN:
                place = str(entry.get("installPath") or "the plugin cache")
                manifest = as_dict(read_json(Path(place, ".claude-plugin", "plugin.json")))
                version = str(entry.get("version") or manifest.get("version") or "unknown")
                version = "v" + version if core.parse_version("v" + version) else version
                copies.append({"part": "plugin ar", "place": place, "version": version})
        return copies

    def _skill_folders(self):
        yield self.places.claude / "skills"
        if self.cwd:
            here = Path(self.cwd)
            above = [here] + list(here.parents)
            root = next((n for n, folder in enumerate(above) if (folder / ".git").exists()), 0)
            for folder in above[: root + 1]:
                yield folder / ".claude" / "skills"
        for name, entry in self._plugins():
            if name != PLUGIN and entry.get("installPath"):
                root = Path(str(entry["installPath"]))
                more = as_dict(read_json(root / ".claude-plugin" / "plugin.json")).get("skills")
                for part in ["skills"] + ([more] if isinstance(more, str) else as_list(more)):
                    yield root / str(part)

    def same_skills(self):
        found = {
            name
            for folder in self._skill_folders()
            for name, path in skill_names(folder)
            if name in SKILLS and not lies_in(path, self.places.clone)
        }
        return sorted(found)

    def instruction_files(self):
        rules = sorted((self.places.claude / "rules").glob("**/*.md"))
        return with_imports(self.places, [managed_claude(), self.places.claude / "CLAUDE.md"] + rules)


class OpenCode:
    def __init__(self, places, skills=None):
        self.places, self.skills = places, skills

    def _entries(self, key):
        for name in ("opencode.json", "opencode.jsonc"):
            for entry in as_list(as_dict(read_json(self.places.opencode / name, comments=True)).get(key)):
                if isinstance(entry, dict):
                    entry = entry.get("package")
                if isinstance(entry, str) and entry:
                    yield entry

    def _path(self, entry):
        if entry.startswith("file://"):
            entry = unquote(urlparse(entry).path)
            entry = entry[1:] if re.match(r"/[A-Za-z]:", entry) else entry
        return self.places.expand(entry, self.places.opencode)

    def _instructions(self):
        for entry in self._entries("instructions"):
            if not re.match(r"https?://", entry):
                path = self._path(entry)
                yield path
                for found in glob.glob(str(path), recursive=True):
                    yield Path(found)

    def links(self, layers):
        there = {real(path) for path in self._instructions()}
        files = [self.places.core, self.places.guard] + layers
        lines = {self.places.short(path): real(path) in there for path in files}
        plugin = self.places.clone / "adapters" / "opencode"
        lines[self.places.short(plugin)] = real(plugin) in {real(self._path(e)) for e in self._entries("plugins")}
        lines[GUARD] = GUARD in (read_text(self.places.guard) or "")
        return lines

    def missing_plugin(self):
        return []  # the plugin is one of the entries in `links`

    def elsewhere(self):
        return []

    def same_skills(self):
        """Our names whose skill in effect does not lie in our clone; none as long as the harness has not said."""
        found = set()
        for skill in as_list(self.skills):
            name, path = as_dict(skill).get("name"), as_dict(skill).get("path")
            if name in SKILLS and not (isinstance(path, str) and lies_in(path, self.places.clone)):
                found.add(name)
        return sorted(found)

    def instruction_files(self):
        own = self.places.opencode / "AGENTS.md"  # without it OpenCode reads the file of Claude Code
        found = [own if own.is_file() else self.places.claude / "CLAUDE.md"] + list(self._instructions())
        return list({real(path): path for path in found}.values())


ADAPTERS = {"claude-code": ClaudeCode, "opencode": OpenCode}


def second_cores(places, adapter):
    """Files the harness loads globally that hold a copy of our core."""
    copies = []
    for path in adapter.instruction_files():
        if real(path) != real(places.core) and Path(path).is_file():
            if CORE_TITLE in [line.strip() for line in (read_text(path) or "").splitlines()]:
                copies.append(str(path))
    return copies


# Signs of life


def _ages(folder, matches, session):
    def stop(error):
        if not isinstance(error, FileNotFoundError):
            raise error

    now = time.time()
    for place, _, names in os.walk(str(folder), onerror=stop):
        for name in names:
            if matches(name) and not (session and session in name):
                with contextlib.suppress(FileNotFoundError):
                    yield now - os.stat(os.path.join(place, name)).st_mtime


def signs_of_life(places, session):
    """Seconds since each other session last showed itself, or None if that cannot be read."""
    try:
        claude = list(_ages(places.claude / "projects", lambda name: name.endswith(".jsonl"), session))
        return claude + list(_ages(places.run, lambda name: name.startswith("opencode-"), session))
    except OSError:
        return None


# One run


class Run:
    def __init__(self, harnesses, event, session=None, wanted=None, update=False, look_only=False, deadline=None):
        """`harnesses`: name -> adapter; empty if no harness links the clone. `look_only`: nothing is changed."""
        self.places = next(iter(harnesses.values())).places if harnesses else Places()
        self.harnesses, self.event, self.session = harnesses, event, session
        self.wanted, self.update, self.look_only = wanted, update, look_only
        self.remote, self.reached = {}, False  # tags of the package source: name -> object
        self.tags_came = False  # tags of the source became tags of the clone in this run
        self.layer_remote = None  # commit of the layer's source, None if not reached
        self.layer_before = None  # text of the personal layer before the run
        self.layer_forward = False
        self.verdicts = {}  # object -> (inner name, signature); an object never changes
        self.lock_mark = None
        self.git = Git(self.places, deadline)

    def close(self):
        self.release()
        self.git.close()

    # Reading what is here

    def config(self):
        return read_json(self.places.config)

    def look(self):
        """Everything on this machine that the facts need."""
        config = self.config()
        seen = {"config": config, "missing": [], "changed": [], "tags": {}, "head": None, "repo": False}
        settings = config or {}
        layers = as_dict(settings.get("layers"))
        given = layers.get("personal")
        personal = self.places.expand(given if isinstance(given, str) else "personal.md", self.places.own)
        organisation = self.places.own / "organisation.md"
        if isinstance(layers.get("organisation"), str):
            organisation = self.places.expand(layers["organisation"], self.places.own)
        elif "organisation" in layers or not organisation.is_file():
            organisation = None  # declined
        seen["layers"] = [path for path in (personal, organisation) if path]
        seen["personal"] = read_text(personal)
        seen["organisation"] = read_text(organisation) if organisation else None
        seen["layer_files_missing"] = [str(path) for path in seen["layers"] if read_text(path) is None]
        repo = settings.get("layer_repo")
        seen["layer_repo"] = self.places.expand(repo, self.places.own) if repo and isinstance(repo, str) else None

        clone = self.places.clone
        if not self.places.core.is_file():
            seen["missing"].append("core")
        seen["missing"] += ["skill:" + name for name in SKILLS if not (clone / "skills" / name / "SKILL.md").is_file()]
        # From the clone, not from beside this program: after a switch the labels of the new version count.
        seen["labels"] = core.read_labels(read_json(clone / LABELS_FILE))
        if seen["labels"] is None:
            seen["missing"].append("labels.json")
        if config is None:
            seen["missing"].append("config.json")
        if (clone / ".git").exists():
            code, _ = self.git.local(clone, ["rev-parse", "--git-dir"])
            seen["repo"] = code == 0
        if seen["repo"]:
            self._look_at_clone(clone, seen)
        seen["ages"] = signs_of_life(self.places, self.session)
        return seen

    def _look_at_clone(self, clone, seen):
        code, head = self.git.local(clone, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"])
        seen["head"] = head.strip() if code == 0 else None
        form = "%(objectname) %(*objectname) %(refname)"
        _, text = self.git.local(clone, ["for-each-ref", "--format=" + form, "refs/tags"])
        for line in text.splitlines():
            tag, commit, name = line.split(" ", 2)
            seen["tags"][name[len("refs/tags/") :]] = (tag, commit or tag)
        gone = {CORE_FILE} if "core" in seen["missing"] else set()
        gone |= {"skills/{}/SKILL.md".format(part[6:]) for part in seen["missing"] if part.startswith("skill:")}
        if not (clone / LABELS_FILE).exists():
            gone.add(LABELS_FILE)
        status = ["status", "--porcelain=v1", "-z", "--untracked-files=no", "--no-renames"]
        code, text = self.git.local(clone, status)
        changed = [entry[3:] for entry in text.split("\0") if entry]
        if code != 0:
            changed.append("files that Git could not compare")
        # Without the ignore rules of anyone, so that no foreign skill stays hidden
        _, text = self.git.local(clone, ["ls-files", "-z", "--others", "--", "skills"])
        changed += [path for path in text.split("\0") if path.rsplit("/", 1)[-1] == "SKILL.md"]
        seen["changed"] = [path for path in changed if path not in gone and "__pycache__" not in path.split("/")]

    def verdict(self, name, tag):
        """What the core says about a tag object under the name it is offered by."""
        if tag not in self.verdicts:
            code, text = self.git.local(self.places.clone, ["cat-file", "tag", tag])
            head = text.split("\n\n", 1)[0].splitlines() if code == 0 else []
            inner = next((line[4:] for line in head if line.startswith("tag ")), None)
            signed = code == 0 and self.git.local(self.places.clone, ["verify-tag", tag])[0] == 0
            self.verdicts[tag] = (inner, signed)
        return core.judge_tag(name, *self.verdicts[tag])

    def _judge_ahead(self, tags):
        """Judge many tags side by side; `verdict` then finds the answers."""
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda item: self.verdict(*item), {tag: (name, tag) for name, tag in tags}.values()))

    def layer_state(self, repo):
        """The state of the layer repo, in the words `core.layer` decides by."""
        if repo is None:
            return None
        if self.layer_remote is None:
            return "not reached"
        code, text = self.git.local(repo, ["status", "--porcelain=v1", "-z", "--untracked-files=normal"])
        if code != 0 or text:
            return "changed here"
        _, head = self.git.local(repo, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"])
        if head.strip() == self.layer_remote:
            return "equal"
        code, _ = self.git.local(repo, ["merge-base", "--is-ancestor", "HEAD", self.layer_remote])
        return "behind" if code == 0 else "changed here"

    # Facts

    def facts(self, seen):
        """The facts that decisions and message are made from, once per harness."""
        versions = {name: tag for name, tag in self.remote.items() if core.parse_version(name)}
        local = {name: tag for name, (tag, _) in seen["tags"].items() if core.parse_version(name)}
        at_head = [name for name in local if seen["head"] and seen["tags"][name][1] == seen["head"]]
        self._judge_ahead([(name, local[name]) for name in at_head])

        valid_here = [name for name in at_head if self.verdict(name, local[name]) == core.VALID]
        installed = max(valid_here, key=core.parse_version, default=None)
        offer = core.offer(installed, versions, local)
        same = [(name, tag) for name, tag in versions.items() if name not in offer["moved"]]
        self._judge_ahead(same)
        reasons = {name: self.verdict(name, tag) for name, tag in same}
        reasons.update((name, "moved") for name in offer["moved"])
        valid = [name for name in versions if reasons[name] == core.VALID]
        held = []
        if self.event == "asked":  # only then the choice looks at what the clone holds beyond the offer
            self._judge_ahead(list(local.items()))
            held = [name for name, tag in local.items() if self.verdict(name, tag) == core.VALID]
        choice = core.pick(installed, list(versions), valid, held, self.wanted, self.update)
        settings = seen["config"] or {}
        agreed = as_list(settings.get("agreed"))
        personal = seen["personal"] or ""
        common = {
            "event": self.event,
            "changed": seen["changed"],
            "installed": installed,
            "target": choice["target"],
            "highest": choice["highest"],
            "wanted": choice["wanted"],
            "pin": settings.get("pin") or None,
            "reached": self.reached,
            "refused": [
                {"name": name, "reason": reasons[name]}
                for name in sorted(versions, key=core.parse_version, reverse=True)
                if name not in valid
            ],
            "withdrawn": self.reached and installed is not None and not offer["on_offer"],
            "mode": "automatic" if settings.get("mode") == "automatic" else "report",
            "others": core.others(seen["ages"]),
            "layers": core.judge_layers(
                seen["personal"], seen["organisation"], seen["labels"], settings.get("labels_for")
            ),
            "layer_files_missing": seen["layer_files_missing"],
            "layer_repo": self.layer_state(seen["layer_repo"]),
            "layer_moved": self.layer_forward and personal != self.layer_before,
            "layer_text": personal,
            "address": ADDRESS,
        }
        result = []
        for harness, adapter in self.harnesses.items() or [("claude-code", None)]:
            links = adapter.links(seen["layers"]) if adapter else {}
            unlinked = [line for line, there in links.items() if not there]
            unlinked += adapter.missing_plugin() if adapter else []
            same = adapter.same_skills() if adapter else []
            result.append(
                dict(
                    common,
                    harness=harness,
                    missing=seen["missing"] + ["link:" + line for line in unlinked],
                    elsewhere=adapter.elsewhere() if adapter else [],
                    yours=same,
                    double={
                        "skills": [name for name in same if name not in agreed],
                        "cores": second_cores(self.places, adapter) if adapter else [],
                    },
                )
            )
        return result

    # Asking the sources

    def ask(self, seen):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            source = pool.submit(self._ask_source, seen)
            layer = pool.submit(self._ask_layer, seen["layer_repo"])
            source.result()
            layer.result()

    def _quarantine(self, repo, name):
        """For `status`: what is fetched goes into a folder of this run, not into the repository."""
        if not self.look_only:
            return
        _, objects = self.git.local(repo, ["rev-parse", "--git-path", "objects"])
        folder = Path(self.git.folder, name)
        folder.mkdir(exist_ok=True)
        self.git.extra[str(repo)] = {
            "GIT_OBJECT_DIRECTORY": str(folder),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(Path(repo, objects.strip())),
        }

    def _fetch(self, repo, remote, wishes):
        fetch = ["fetch", "--quiet", "--no-tags", "--no-prune", "--no-write-fetch-head", "--no-recurse-submodules"]
        given = "\n".join(wishes) + "\n"
        until = time.monotonic() + FETCH
        while True:
            left = until - time.monotonic()
            code, _ = self.git.call(repo, fetch + ["--refmap=", "--stdin", remote], left, given=given)
            if code == 0:
                return True
            # The source answered a moment ago. On Windows Git fails if another run writes the same object just then.
            pause = random.uniform(0.05, 0.25)  # so that runs that met once do not meet again
            if code is None or time.monotonic() + pause >= until:
                return False
            time.sleep(pause)

    def _ask_source(self, seen):
        clone = self.places.clone
        if not seen["repo"]:
            return
        code, text = self.git.call(clone, ["ls-remote", "--tags", SOURCE], ASK)
        if code != 0:
            return
        offered = {}
        for line in text.splitlines():
            tag, _, ref = line.partition("\t")
            name = ref[len("refs/tags/") :]
            if ref.startswith("refs/tags/") and core.parse_version(name):
                offered[name] = tag
        new = [name for name in offered if name not in seen["tags"]]
        # Names that are here with another object are not fetched: they are refused as moved, whatever they hold.
        self._quarantine(clone, "package")
        own = "refs/agent-rules/{}/".format(uuid.uuid4().hex)
        try:
            if new:
                wishes = ["refs/tags/" + name + ("" if self.look_only else ":" + own + name) for name in new]
                if not self._fetch(clone, SOURCE, wishes):
                    return
            self.remote, self.reached = offered, True
            if new:
                self._judge_ahead([(name, offered[name]) for name in new])
            if not self.look_only:
                for name in new:
                    if self.verdict(name, offered[name]) == core.VALID:
                        # "create" fails if the tag exists by now, so none is ever moved.
                        order = "create refs/tags/{} {}\n".format(name, offered[name])
                        self.git.local(clone, ["update-ref", "--stdin"], given=order)
                        self.tags_came = True
        finally:
            if new and not self.look_only:
                orders = "".join("delete {}{}\n".format(own, name) for name in new)
                self.git.call(clone, ["update-ref", "--stdin"], given=orders)

    def _ask_layer(self, repo):
        if repo is None or not (repo / ".git").exists():
            return
        code, branch = self.git.local(repo, ["symbolic-ref", "--quiet", "--short", "HEAD"])
        if code != 0:
            return
        key = "branch.{}.".format(branch.strip())
        remote = self.git.local(repo, ["config", "--get", key + "remote"])[1].strip()
        ref = self.git.local(repo, ["config", "--get", key + "merge"])[1].strip()
        if not remote or not ref or remote.startswith("-"):
            return
        code, text = self.git.call(repo, ["ls-remote", remote, ref], ASK)
        commit = next((line.split("\t")[0] for line in text.splitlines() if line.endswith("\t" + ref)), None)
        if code != 0 or not commit:
            return
        self._quarantine(repo, "layer")
        there = self.git.local(repo, ["cat-file", "-e", commit + "^{commit}"])[0] == 0
        if there or self._fetch(repo, remote, [ref]):
            self.layer_remote = commit

    # Acting

    def acquire(self):
        """Take the lock, waiting for it; False if it was not to be had in time."""
        until = time.monotonic() + LOCK_WAIT
        if self.git.deadline is not None:
            until = min(until, self.git.deadline - 4)  # what follows needs time too
        mark = uuid.uuid4().hex
        while True:
            try:
                self.places.run.mkdir(parents=True, exist_ok=True)
                handle = os.open(str(self.places.lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except OSError:  # held; on Windows also while it is being removed
                self._remove_old_lock()
            else:
                self.lock_mark = mark
                with os.fdopen(handle, "w") as file:
                    file.write(mark)
                return True
            if time.monotonic() >= until:
                return False
            time.sleep(0.1)

    def _lock_is_held(self):
        try:
            return time.time() - self.places.lock.stat().st_mtime <= LOCK_OLD
        except OSError:
            return False

    def _remove_old_lock(self):
        lock = self.places.lock
        with contextlib.suppress(OSError):
            if time.time() - lock.stat().st_mtime > LOCK_OLD:
                aside = lock.with_name("lock-" + uuid.uuid4().hex)
                os.rename(str(lock), str(aside))
                fresh = time.time() - aside.stat().st_mtime <= LOCK_OLD
                if fresh and not lock.exists():  # another run was faster, and this is its new lock
                    os.rename(str(aside), str(lock))
                else:
                    os.remove(str(aside))

    def release(self):
        if self.lock_mark and read_text(self.places.lock) == self.lock_mark:
            with contextlib.suppress(OSError):
                os.remove(str(self.places.lock))
        self.lock_mark = None

    @contextlib.contextmanager
    def locked(self):
        before = self.git.deadline
        held = self.acquire()
        if held:  # nobody may take the lock for an old one while this run works under it
            end_of_lock = time.monotonic() + LOCKED
            self.git.deadline = end_of_lock if before is None else min(before, end_of_lock)
        try:
            yield held
        finally:
            self.git.deadline = before
            self.release()

    def switch(self):
        with self.locked() as held:
            if not held:
                return
            plan = core.plan(self.facts(self.look())[0])
            if plan["action"] == "switch":
                checkout = ["checkout", "--quiet", "--detach", "--no-overwrite-ignore", "--no-recurse-submodules"]
                self.git.local(self.places.clone, checkout + ["refs/tags/" + plan["target"]], limit=LOCKED)

    def forward_layer(self):
        self.layer_forward = True
        with self.locked() as held:
            if not held:
                return
            seen = self.look()
            if core.layer(self.facts(seen)[0])["action"] == "forward":
                merge = ["merge", "--quiet", "--ff-only", "--no-stat", self.layer_remote]
                self.git.local(seen["layer_repo"], merge, limit=LOCKED)

    def store_pin(self, version):
        """Change `pin` in `config.json`, and nothing else there. One that cannot be read is left alone."""
        config = self.config()
        if config is None or config.get("pin") == version:
            return
        config["pin"] = version
        place = os.path.realpath(str(self.places.config))
        aside = "{}.{}".format(place, uuid.uuid4().hex)
        try:
            Path(aside).write_bytes((json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
            os.replace(aside, place)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.remove(aside)

    def read_again(self):
        """The facts as they are now; a state that another run is just changing is waited for."""
        until = time.monotonic() + LOCK_WAIT
        if self.git.deadline is not None:
            until = min(until, self.git.deadline - 3)
        while True:
            busy = self._lock_is_held()
            seen = self.look()
            facts = self.facts(seen)
            unsettled = seen["changed"] or seen["missing"] or facts[0]["installed"] is None
            if not (busy and unsettled) or time.monotonic() >= until:
                return facts
            time.sleep(0.2)

    def go(self):
        """One run in the numbered order below; returns the facts before and after."""
        seen = self.look()  # 1
        self.layer_before = seen["personal"] or ""
        self.ask(seen)  # 2
        before = self.facts(self.look() if self.tags_came else seen)  # 3
        if self.look_only:
            return before, before
        if core.plan(before[0])["action"] == "switch":  # 4
            self.switch()
        if core.layer(before[0])["action"] == "forward":  # 5
            self.forward_layer()
        if self.update:
            self.store_pin(None)
        after = self.read_again()  # 6
        if self.wanted and after[0]["installed"] == self.wanted:
            self.store_pin(self.wanted)
            after = self.read_again()
        return before, after


# Commands


def adapters(places, cwd=None):
    """The harnesses whose files link the clone."""
    found = {}
    for name in HARNESSES:
        adapter = ADAPTERS[name](places, cwd) if name == "claude-code" else ADAPTERS[name](places)
        if any(adapter.links([]).values()):
            found[name] = adapter
    return found


class Check:
    """`check`: answers in any case, once."""

    def __init__(self, arguments, cwd):
        self.opencode = "opencode" in arguments
        self.arguments, self.cwd = arguments, cwd
        self.started = time.monotonic()
        self.reload = False  # whether Claude Code is to read the skills again
        self.run = None
        self.answered = threading.Lock()

    def answer(self, text, line, notices, installed):
        if not self.answered.acquire(False):
            return
        if self.opencode:
            result = {"line": line, "notices": notices, "text": text, "installed": installed}
        else:
            special = {"hookEventName": "SessionStart", "additionalContext": text}
            if self.reload:
                special["reloadSkills"] = True
            result = {"hookSpecificOutput": special}
            if notices:
                result["systemMessage"] = "\n".join(notice for _, notice in notices)
        sys.stdout.write(json.dumps(result) + "\n")
        sys.stdout.flush()

    def no_check(self, reason):
        text = NO_CHECK.format(reason)
        self.answer(TELL + "\n" + text, "", [["NO-CHECK", text]], None)

    def give_up(self):
        """The time is over, whatever this program hangs on."""
        self.no_check(OutOfTime.__name__)
        run = self.run
        if run:
            for child in list(run.git.children):
                end(child)
            run.close()
        os._exit(0)

    def work(self):
        options = parser().parse_args(self.arguments)
        try:
            given = as_dict(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
        except ValueError:
            given = {}  # nothing said about the session: it counts as one under way
        cwd = given["cwd"] if isinstance(given.get("cwd"), str) and given["cwd"] else self.cwd
        places = Places()
        if self.opencode:
            event, session = options.event, options.session
            adapter = OpenCode(places, given.get("skills"))
        else:
            event = "before" if given.get("source") in ("startup", "clear") else "later"
            # A compacted session takes the core as it is on disk now; its skills have to come from the same version.
            self.reload = event == "before" or given.get("source") == "compact"
            session = given.get("session_id")
            adapter = ClaudeCode(places, cwd)
        load_core()
        session = session if isinstance(session, str) else None
        self.run = Run({options.harness: adapter}, event, session, deadline=self.started + CHECK_CALLS)
        try:
            _, after = self.run.go()
            message = core.message(after[0])
            notices = [list(notice) for notice in message["notices"]]
            self.answer(message["text"], message["line"], notices, after[0]["installed"])
        finally:
            self.run.close()

    def __call__(self):
        timer = threading.Timer(CHECK_END, self.give_up)
        timer.daemon = True
        timer.start()
        try:
            self.work()
        except (Exception, SystemExit) as error:
            self.no_check(type(error).__name__)
        timer.cancel()
        return 0


def described_labels(facts):
    if "labels.json" in facts["missing"]:
        return [("labels", "not checked")]
    layers, lines = facts["layers"], []
    for entry in layers["known"]:
        place = "in a layer" if entry["found"] else "not in a layer"
        value = {"optional": place, "retired": "retired, " + place}.get(entry["state"])
        value = value or layers["labels"][entry["name"]]
        lines.append(("label " + entry["name"], "{}, since {}".format(value, entry["since"])))
    return lines + [("label not on the list", name) for name in layers["unknown"]]


def described(facts):
    """The facts for a reader."""
    names = lambda values: ", ".join(values) or "none"  # noqa: E731
    copies = ["{part} from {place}, version {version}".format(**copy) for copy in facts["elsewhere"]]
    refused = ["{name} ({reason})".format(**entry) for entry in facts["refused"]]
    lines = [
        ("installed", facts["installed"] or "none"),
        ("package source", "reached" if facts["reached"] else "not reached"),
        ("highest valid version on offer", facts["highest"] or "none"),
        ("target", facts["target"] or "none"),
        ("refused", names(refused)),
        ("withdrawn", "yes" if facts["withdrawn"] else "no"),
        ("missing", names(facts["missing"])),
        ("changed", names(facts["changed"])),
        ("from elsewhere", names(copies)),
        ("skills that exist twice", names(facts["double"]["skills"])),
        ("skills of the person with our names", names(facts["yours"])),
        ("second core", names(facts["double"]["cores"])),
        ("mode", facts["mode"]),
        ("pin", facts["pin"] or "none"),
        ("other sessions", facts["others"]),
        ("layer repo", facts["layer_repo"] or "none"),
        ("layer files missing", names(facts["layer_files_missing"])),
    ]
    for layer, words in facts["layers"]["words"].items():
        verdict = "within" if facts["layers"]["within"][layer] else "over"
        limit = "{} words, {} the limit of {}".format(words, verdict, core.WORD_LIMITS[layer])
        lines.append(("{} layer".format(layer), limit))
    lines += described_labels(facts)
    return "\n".join("- {}: {}".format(*line) for line in lines)


def status(options):
    places, cwd = Places(), options.cwd
    if options.harness == "claude-code":
        harnesses = {"claude-code": ClaudeCode(places, cwd)}
    elif options.harness:
        harnesses = {options.harness: OpenCode(places)}
    else:
        harnesses = adapters(places, cwd)
    run = Run(harnesses, "later", look_only=True)
    try:
        _, after = run.go()
    finally:
        run.close()
    good = bool(harnesses)
    if not harnesses:
        print("No harness on this machine links the rules in {}.\n".format(places.clone))
    for facts in after:
        message = core.message(facts)
        whole = re.match(r"\[agent-rules\] [^,]+, whole\b", message["line"])
        unsettled = re.search(r"; layers: (gaps|not checked)\b", message["line"])
        good = good and bool(whole) and not unsettled
        if harnesses:
            print("## {}\n".format(facts["harness"]))
        print(described(facts))
        if facts["harness"] == "opencode":
            print("- skills in effect: known inside a session only, not looked at here")
        print("\n{}\n".format(message["text"]))
    return 0 if good else 1


def change(wanted, cwd):
    """`update` (no version named) and `pin`."""
    run = Run(adapters(Places(), cwd), "asked", wanted=wanted, update=wanted is None)
    try:
        before, after = run.go()
    finally:
        run.close()
    print("Before: {}. Now: {}.".format(*(facts[0]["installed"] or "no released version" for facts in (before, after))))
    print("Pin: {}.\n".format(after[0]["pin"] or "none"))
    for text in dict.fromkeys(core.message(facts)["text"] for facts in after):
        print(text + "\n")
    print(NEXT_STEP)
    return 0 if after[0]["wanted"] and after[0]["installed"] == after[0]["wanted"] else 1


def parser():
    top = argparse.ArgumentParser(prog="agent_rules.py", description="Start check, update and pin of the agent rules.")
    commands = top.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="what a session is told at its start")
    check.add_argument("--harness", choices=HARNESSES, required=True)
    check.add_argument("--event", choices=("before", "first", "later"), default="later")
    check.add_argument("--session")
    show = commands.add_parser("status", help="show all facts, change nothing")
    show.add_argument("--harness", choices=HARNESSES)
    commands.add_parser("update", help="take the newest version")
    pin = commands.add_parser("pin", help="take a certain version and stay on it")
    pin.add_argument("version")
    return top


def load_core():
    global core
    import state_core

    core = state_core


def main(arguments):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        cwd = os.getcwd()
    except OSError:
        cwd = None
    with contextlib.suppress(OSError, RuntimeError):
        os.chdir(str(Path.home()))  # Windows looks for programs in the current folder first, and that is a project
    if arguments[:1] == ["check"]:
        return Check(arguments, cwd)()
    options = parser().parse_args(arguments)
    options.cwd = cwd
    try:
        load_core()
        if options.command == "status":
            return status(options)
        return change(options.version if options.command == "pin" else None, cwd)
    except Exception as error:
        print("{}: {}".format(type(error).__name__, error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
