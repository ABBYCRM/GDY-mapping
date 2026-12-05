#!/usr/bin/env python3
# PROTECTED (AGENTS.md HR-13): part of the operator's rules system. Do not
# remove, disable or weaken it unless the operator explicitly asks.
"""
agentctl.py: keeper of the continuity lattice (protocol continuity-lattice-v1).

This is the machinery behind AGENTS.md. The rules say "dehydrate" and
"rehydrate"; this script actually does it, so no AI has to fake a hash,
a commit id, or a file count.

Commands
--------
  install    Put AGENTS.md, BOOTSTRAP.txt and this script in ~/AgentRules,
             add the rules to ~/.grok/AGENTS.md, and (optionally) to projects.
  init       Start tracking a project: git baseline snapshot + .agent/ folder.
  dehydrate  Save a checkpoint: manifest, hashes, STATE.json, HISTORY.jsonl,
             commit. Prints the JSON signature to paste into any AI.
  rehydrate  Check the saved state against the real files. Reports drift.
             (alias: verify)
  scan       Look for leftover stubs/TODOs and for leaked secrets.
  handshake  Print the exact "RULES LOADED" line an agent must show.
  sync       Compare every copy of the rules with the master copy.

Examples
--------
  python agentctl.py install --project C:\\code\\myapp
  python agentctl.py init C:\\code\\myapp
  python agentctl.py dehydrate C:\\code\\myapp -s "Phase 0 done" --agent "MiniMax Code"
  python agentctl.py dehydrate . -s "fixed login" --commit-work "Fix login redirect loop" --branch 2026-11-28-fix-login
  python agentctl.py rehydrate C:\\code\\myapp
  python agentctl.py rehydrate . --signature pasted.json

Exit codes: 0 = all good, 1 = drift or findings, 2 = could not run.

Needs: Python 3.8+ and git. Nothing else.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROTOCOL = "continuity-lattice-v1"

AGENT_DIR = ".agent"
STATE_FILE = "STATE.json"
HISTORY_FILE = "HISTORY.jsonl"
LEDGER_FILE = "LEDGER.md"
MANIFEST_FILE = "MANIFEST.sha256"
DECISIONS_FILE = "DECISIONS.md"
BASELINE_FILE = "BASELINE.txt"

RULES_FILE = "AGENTS.md"
BOOTSTRAP_FILE = "BOOTSTRAP.txt"
RULES_TITLE = "# AGENTS.md: Operating Rules, Continuity Lattice and Memory Protocol"
BLOCK_START = f"<!-- {PROTOCOL}:start (managed by agentctl.py, edit the master copy) -->"
BLOCK_END = f"<!-- {PROTOCOL}:end -->"

# AGENT_RULES_DIR moves the master copy. Containers need it: in Replit Core the
# home directory is a shared mount laid over the image, so the rules live in
# /usr/local/share/agentrules instead.
MASTER_DIR = Path(os.environ.get("AGENT_RULES_DIR") or (Path.home() / "AgentRules"))
GROK_RULES = Path.home() / ".grok" / RULES_FILE

# Only used when a folder is not under git (git normally decides for us).
SKIP_DIRS = {
    ".git", AGENT_DIR, "node_modules", ".venv", "venv", "env", "__pycache__",
    "dist", "build", "out", ".next", ".nuxt", ".turbo", ".cache", "coverage",
    "bin", "obj", "target", ".idea", ".vscode",
}
LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock",
    "poetry.lock", "Pipfile.lock", "Cargo.lock", "composer.lock", "Gemfile.lock",
    "go.sum", "uv.lock",
}
# Written into a brand-new .gitignore so the baseline never swallows
# dependencies or secrets.
DEFAULT_GITIGNORE = """\
# created by agentctl.py before the baseline snapshot
node_modules/
.venv/
venv/
__pycache__/
dist/
build/
.next/
coverage/
*.log
.env
.env.*
!.env.example
"""

BRANCH_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*$")
MAX_SCAN_BYTES = 2 * 1024 * 1024

SECRET_PATTERNS = [
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("DigitalOcean token", re.compile(r"\bdo[opr]_v1_[a-f0-9]{64}\b")),
    ("Steel API key", re.compile(r"\bste-[A-Za-z0-9]{40,}")),
    ("xAI key", re.compile(r"\bxai-[A-Za-z0-9]{40,}")),
    ("OpenAI/Anthropic-style key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Possible hardcoded secret", re.compile(
        r"(?i)\b(api[_-]?key|secret|token|passw(?:or)?d)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]")),
]
STUB_PATTERN = re.compile(
    r"\b(TODO|FIXME|XXX|HACK)\b"
    r"|not implemented|NotImplementedError"
    r"|lorem ipsum"
    r"|(?<![:\w-])placeholder(?!\s*=|\s*:)",
    re.IGNORECASE,
)
# Files that talk about stubs and secrets on purpose.
SCAN_EXEMPT_NAMES = {RULES_FILE, BOOTSTRAP_FILE, "agentctl.py"}


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

class Fail(Exception):
    """Something stopped us. The message is meant for a human."""


def say(msg=""):
    print(msg, flush=True)


def utc_now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def today():
    return dt.date.today().isoformat()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def is_binary(path):
    try:
        with open(path, "rb") as f:
            return b"\0" in f.read(8192)
    except OSError:
        return True


def count_lines(path):
    with open(path, "rb") as f:
        data = f.read()
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def backup(path):
    """Copy path to path.bak (or .bak2, .bak3...) and return the backup path."""
    candidate = path.with_name(path.name + ".bak")
    n = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.bak{n}")
        n += 1
    shutil.copy2(path, candidate)
    return candidate


def mask(secret):
    return f"{secret[:4]}…({len(secret)} chars)"


# --------------------------------------------------------------------------
# git
# --------------------------------------------------------------------------

def git(root, *args, check=True):
    try:
        proc = subprocess.run(
            ["git", *args], cwd=root, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
    except FileNotFoundError:
        raise Fail("git is not installed or not on PATH. Install it from https://git-scm.com and try again.")
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise Fail(f"git {' '.join(args)} failed:\n{detail}")
    return proc


def git_out(root, *args):
    return git(root, *args).stdout.strip()


def git_ok(root, *args):
    return git(root, *args, check=False).returncode == 0


def identity_args(root):
    """Use the user's git identity if they have one, otherwise a neutral one."""
    if git(root, "config", "user.email", check=False).stdout.strip():
        return []
    return ["-c", "user.name=Agent", "-c", "user.email=agent@localhost"]


def commit(root, message, allow_empty=False):
    args = [*identity_args(root), "commit", "-m", message]
    if allow_empty:
        args.append("--allow-empty")
    git(root, *args)


def is_git_repo(root):
    proc = git(root, "rev-parse", "--show-toplevel", check=False)
    if proc.returncode != 0:
        return False
    return Path(proc.stdout.strip()).resolve() == root.resolve()


def has_commits(root):
    return git_ok(root, "rev-parse", "--verify", "HEAD")


def current_branch(root):
    return git_out(root, "rev-parse", "--abbrev-ref", "HEAD")


def default_branch(root):
    proc = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip().split("/", 1)[-1]
    for name in ("main", "master"):
        if git_ok(root, "show-ref", "--verify", "--quiet", f"refs/heads/{name}"):
            return name
    return None


def remote_url(root):
    proc = git(root, "remote", "get-url", "origin", check=False)
    return proc.stdout.strip() if proc.returncode == 0 else None


def dirty_paths(root, include_agent=False):
    """Paths with uncommitted changes, from `git status -z` (handles spaces and renames)."""
    out = git(root, "status", "--porcelain", "-z", "--untracked-files=all").stdout
    tokens = out.split("\0")
    paths, i = [], 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if len(tok) < 4:
            continue
        status, path = tok[:2], tok[3:]
        if status[0] in "RC":
            i += 1  # the next token is the old name of a rename/copy
        if include_agent or not path.startswith(AGENT_DIR + "/"):
            paths.append(path)
    return paths


def switch_branch(root, name):
    if not BRANCH_PATTERN.match(name):
        raise Fail(
            f"Branch name '{name}' breaks rule HR-10.\n"
            f"Use YYYY-MM-DD-<what-changed>, for example {today()}-fix-login-redirect"
        )
    if name == current_branch(root):
        return
    if git_ok(root, "show-ref", "--verify", "--quiet", f"refs/heads/{name}"):
        git(root, "switch", name)
    else:
        git(root, "switch", "-c", name)
    say(f"On branch {name}")


# --------------------------------------------------------------------------
# files, manifest, scope
# --------------------------------------------------------------------------

def list_files(root):
    """Every project file we track, as forward-slash relative paths, sorted."""
    if is_git_repo(root):
        out = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
        names = {p for p in out.split("\0") if p}
    else:
        names = set()
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                rel = Path(dirpath, fn).relative_to(root).as_posix()
                names.add(rel)
    keep = []
    for rel in names:
        if rel == AGENT_DIR or rel.startswith(AGENT_DIR + "/"):
            continue
        if (root / rel).is_file():  # tracked-but-deleted files drop out here
            keep.append(rel)
    return sorted(keep)


def build_manifest(root, files):
    return {rel: sha256_file(root / rel) for rel in files}


def manifest_text(manifest):
    return "".join(f"{digest}  {rel}\n" for rel, digest in sorted(manifest.items()))


def read_manifest(path):
    result = {}
    for line in read_text(path).splitlines():
        if not line.strip():
            continue
        digest, _, rel = line.partition("  ")
        result[rel] = digest
    return result


def measure_scope(root, files):
    by_type, total_lines, text_files = {}, 0, 0
    binary, lockfiles = 0, 0
    for rel in files:
        path = root / rel
        if path.name in LOCKFILES:
            lockfiles += 1
            continue
        if is_binary(path):
            binary += 1
            continue
        text_files += 1
        total_lines += count_lines(path)
        ext = path.suffix.lower() or path.name
        by_type[ext] = by_type.get(ext, 0) + 1
    return {
        "total_files": text_files,
        "total_lines": total_lines,
        "files_by_type": dict(sorted(by_type.items(), key=lambda kv: (-kv[1], kv[0]))),
        "auto_skipped": {"binary": binary, "lockfile": lockfiles},
    }


# --------------------------------------------------------------------------
# state
# --------------------------------------------------------------------------

def agent_path(root, name):
    return root / AGENT_DIR / name


def blank_state():
    return {
        "signature": {
            "protocol": PROTOCOL,
            "session_number": 1,
            "checkpoint_number": 0,
            "timestamp_utc": None,
            "agent": None,
            "mode": None,
            "target": None,
            "branch": None,
            "commit_sha": None,
            "parent_sha256": None,
            "manifest_sha256": None,
            "ledger_sha256": None,
            "baseline_sha256": None,
        },
        "lattice": {
            "goal": "",
            "acceptance_criteria": [],
            "stack": [],
            "phases": [],
            "tasks": [],
            "scope": {"total_files": 0, "total_lines": 0, "files_by_type": {}, "skipped": []},
        },
        "continuity": {
            "current_phase": "",
            "current_task": "",
            "resume_at": {"file": "", "line": 0, "step": ""},
            "progress": {"items_done": 0, "items_total": 0, "lines_read": 0, "lines_total": 0},
            "next_actions": [],
            "open_issues": [],
        },
        "fidelity": {
            "fixes": [],
            "checks": {
                "baseline": {"typecheck_errors": None, "lint_errors": None, "tests_failed": None, "build": None},
                "latest": {"typecheck_errors": None, "lint_errors": None, "tests_failed": None, "build": None},
            },
            "unverified": [],
            "blocked": [],
            "hallucinations_caught": [],
        },
        "perpetuity": {
            "hard_rules_version": PROTOCOL,
            "rules": [
                "HR-1 No claim without evidence",
                "HR-2 No hallucination",
                "HR-4 Read every line; no skimming",
                "HR-5 No stubs/TODOs/fake data in final product",
                "HR-6 No lost function",
                "HR-7 Secrets only from env vars",
                "HR-9 Destructive actions need explicit user yes",
                "HR-10 Branch: YYYY-MM-DD-<what-changed>, merged with latest default branch",
                "User is not a programmer; never ask them to fix anything",
                "HR-13 Never remove or weaken AGENTS.md, agentctl or their wiring",
            ],
            "rule_changes": [],
            "user_decisions": [],
        },
        "user_decisions_needed": [],
    }


def load_state(root):
    path = agent_path(root, STATE_FILE)
    if not path.exists():
        return None
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as e:
        raise Fail(f"{path} is not valid JSON (line {e.lineno}): {e.msg}")


def dump_json(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def read_history(root):
    path = agent_path(root, HISTORY_FILE)
    entries = []
    if not path.exists():
        return entries
    for n, line in enumerate(read_text(path).splitlines(), 1):
        if line.strip():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                raise Fail(f"{path} line {n} is not valid JSON. HISTORY.jsonl must never be hand-edited.")
    return entries


def optional_hash(path):
    return sha256_file(path) if path.exists() else None


# --------------------------------------------------------------------------
# scanning
# --------------------------------------------------------------------------

def looks_like_test(rel):
    parts = rel.lower().split("/")
    name = parts[-1]
    if any(p in ("test", "tests", "__tests__", "spec", "specs", "__mocks__", "fixtures") for p in parts[:-1]):
        return True
    return ".test." in name or ".spec." in name or name.startswith("test_") or name.endswith("_test.py")


def scan_files(root, files, want_stubs=True):
    """Return (secrets, stubs) as lists of (rel, line_no, label, text)."""
    secrets, stubs = [], []
    for rel in files:
        path = root / rel
        if path.name in SCAN_EXEMPT_NAMES or path.name in LOCKFILES:
            continue
        try:
            if path.stat().st_size > MAX_SCAN_BYTES or is_binary(path):
                continue
        except OSError:
            continue
        check_stubs = want_stubs and not looks_like_test(rel)
        for n, line in enumerate(read_text(path).splitlines(), 1):
            for label, pattern in SECRET_PATTERNS:
                m = pattern.search(line)
                if m:
                    secrets.append((rel, n, label, mask(m.group(0))))
                    break
            if check_stubs:
                m = STUB_PATTERN.search(line)
                if m:
                    stubs.append((rel, n, m.group(0), line.strip()[:120]))
    return secrets, stubs


def refuse_if_secrets(root, rels, force):
    secrets, _ = scan_files(root, [r for r in rels if (root / r).is_file()], want_stubs=False)
    if not secrets:
        return
    for rel, n, label, shown in secrets:
        say(f"  SECRET  {rel}:{n}  {label}  {shown}")
    if force:
        say("  --force given: committing anyway. Rotate these keys.")
        return
    raise Fail(
        "Refusing to commit: the files above look like they contain secrets (rule HR-7).\n"
        "Move them to environment variables or .env (which is git-ignored), then run again.\n"
        "If these are definitely not secrets, rerun with --force."
    )


# --------------------------------------------------------------------------
# rules files (install / sync / handshake)
# --------------------------------------------------------------------------

def rules_last_updated(text):
    m = re.search(r"^Last updated:\s*(\d{4}-\d{2}-\d{2})", text, re.MULTILINE)
    return m.group(1) if m else None


def extract_rules(text):
    """Our rules inside a file: the whole file if it is a plain copy, else the managed block."""
    if text.lstrip().startswith(RULES_TITLE):
        return text
    if BLOCK_START in text and BLOCK_END in text:
        inner = text.split(BLOCK_START, 1)[1].split(BLOCK_END, 1)[0]
        return inner.strip("\n") + "\n"
    return None


def install_rules(rules_text, dest):
    """Place the rules at dest without destroying anything that was already there."""
    if not dest.exists():
        write_text(dest, rules_text)
        return "created"
    current = read_text(dest)
    ours = extract_rules(current)
    if ours == rules_text:
        return "already up to date"
    saved = backup(dest)
    if current.lstrip().startswith(RULES_TITLE):
        write_text(dest, rules_text)
        return f"updated (old copy saved as {saved.name})"
    block = f"{BLOCK_START}\n{rules_text.rstrip()}\n{BLOCK_END}\n"
    if ours is not None:
        head = current.split(BLOCK_START, 1)[0]
        tail = current.split(BLOCK_END, 1)[1]
        write_text(dest, head + block + tail.lstrip("\n"))
        return f"rules block updated, your own content kept (backup {saved.name})"
    write_text(dest, current.rstrip("\n") + "\n\n" + block)
    return f"rules appended below your existing content (backup {saved.name})"


def handshake_line(path):
    text = read_text(path)
    lines = text.rstrip("\n").splitlines()
    last = lines[-1] if lines else ""
    return f'RULES LOADED: {PROTOCOL} | sha256:{sha256_file(path)[:12]} | last line: "{last}"'


# --------------------------------------------------------------------------
# the checkpoint itself
# --------------------------------------------------------------------------

def checkpoint(root, summary, agent=None, commit_work=None, branch=None, new_session=False,
               allow_dirty=False, allow_default=False, push=False, force=False, quiet=False,
               mode=None):
    if not (root / AGENT_DIR).is_dir():
        raise Fail(f"No {AGENT_DIR}/ folder in {root}. Run:  python agentctl.py init \"{root}\"")
    if not is_git_repo(root):
        raise Fail(f"{root} is not a git repository. Run init first.")

    if branch:
        switch_branch(root, branch)
    here = current_branch(root)
    default = default_branch(root)

    pending = dirty_paths(root)
    if pending and commit_work:
        if here == default and not allow_default:
            raise Fail(
                f"You are on the default branch '{here}'. Rule HR-10: never commit work there.\n"
                f"Add  --branch {today()}-<what-changed>  and run again."
            )
        refuse_if_secrets(root, pending, force)
        git(root, "add", "-A", "--", ".", f":(exclude){AGENT_DIR}")
        commit(root, commit_work)
        say(f"Committed {len(pending)} changed file(s): {commit_work}")
    elif pending and not allow_dirty:
        shown = "\n".join(f"  {p}" for p in pending[:15])
        more = f"\n  ...and {len(pending) - 15} more" if len(pending) > 15 else ""
        raise Fail(
            "There is uncommitted work, so the checkpoint would not match a real commit:\n"
            f"{shown}{more}\n"
            'Rerun with  --commit-work "what changed and why"  to commit it first.'
        )

    # Bring in the latest default branch BEFORE taking the snapshot, so the
    # checkpoint describes exactly what gets pushed (rule HR-10).
    if push:
        merge_latest(root, here, default)

    commit_sha = git_out(root, "rev-parse", "HEAD")
    files = list_files(root)
    manifest = build_manifest(root, files)
    write_text(agent_path(root, MANIFEST_FILE), manifest_text(manifest))

    state_path = agent_path(root, STATE_FILE)
    state = load_state(root) or blank_state()
    # The parent is the last SAVED state, from the history. The agent is meant
    # to edit goal/tasks/issues in STATE.json between checkpoints, so hashing
    # the file as it is now would break the chain on every normal edit.
    history = read_history(root)
    parent = history[-1].get("state_sha256") if history else None

    sig = state.setdefault("signature", {})
    if new_session:
        sig["session_number"] = int(sig.get("session_number") or 0) + 1
        sig["checkpoint_number"] = 0
    sig["protocol"] = PROTOCOL
    sig["session_number"] = int(sig.get("session_number") or 1)
    sig["checkpoint_number"] = int(sig.get("checkpoint_number") or 0) + 1
    sig["timestamp_utc"] = utc_now()
    if agent:
        sig["agent"] = agent
    sig["mode"] = sig.get("mode") or mode or "GIT_REPO"
    sig["target"] = remote_url(root) or str(root)
    sig["branch"] = here
    sig["commit_sha"] = commit_sha
    sig["parent_sha256"] = parent
    sig["manifest_sha256"] = sha256_file(agent_path(root, MANIFEST_FILE))
    sig["ledger_sha256"] = optional_hash(agent_path(root, LEDGER_FILE))
    sig["baseline_sha256"] = optional_hash(agent_path(root, BASELINE_FILE))

    scope = state.setdefault("lattice", {}).setdefault("scope", {})
    scope.update(measure_scope(root, files))
    scope.setdefault("skipped", [])

    write_text(state_path, dump_json(state))
    entry = {
        "session": sig["session_number"],
        "checkpoint": sig["checkpoint_number"],
        "timestamp_utc": sig["timestamp_utc"],
        "commit_sha": commit_sha,
        "parent_sha256": parent,
        "state_sha256": sha256_file(state_path),
        "summary": summary,
    }
    with open(agent_path(root, HISTORY_FILE), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    git(root, "add", "--", AGENT_DIR)
    label = f"S{sig['session_number']}.C{sig['checkpoint_number']}"
    commit(root, f"agent checkpoint {label}: {summary}")
    say(f"Checkpoint {label} saved and committed on {here}.")

    if push:
        if remote_url(root):
            git(root, "push", "-u", "origin", here)
            say(f"Pushed {here} to origin.")
        else:
            say("No remote configured, so nothing was pushed. The work is safe in the local branch.")

    if not quiet:
        say("")
        say("JSON SIGNATURE")
        say("```json")
        say(dump_json(state).rstrip())
        say("```")
    return state


def merge_latest(root, branch, default):
    """Merge origin/<default> into the work branch; undo cleanly on conflict."""
    if branch == default:
        raise Fail(f"Refusing to push the default branch '{branch}' (rule HR-10).")
    if not remote_url(root):
        return
    git(root, "fetch", "origin")
    if default and git_ok(root, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{default}"):
        merge = git(root, *identity_args(root), "merge", "--no-edit", f"origin/{default}", check=False)
        if merge.returncode != 0:
            git(root, "merge", "--abort", check=False)
            raise Fail(
                f"BLOCKED: merging the latest origin/{default} into {branch} hit conflicts.\n"
                "Nothing was pushed and the merge was undone. Resolve the conflicts, then checkpoint again."
            )
        say(f"Merged latest origin/{default} into {branch}.")


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

def cmd_init(args):
    root = Path(args.path).resolve()
    if not root.is_dir():
        raise Fail(f"Folder not found: {root}")

    if not is_git_repo(root):
        say(f"{root} is not tracked by git yet. Creating the baseline snapshot.")
        git(root, "init")
        if not (root / ".gitignore").exists():
            write_text(root / ".gitignore", DEFAULT_GITIGNORE)
            say("Created .gitignore (dependencies, build output and .env files stay out).")
        mode = "LOCAL_FOLDER"
    else:
        mode = "GIT_REPO"

    if not has_commits(root):
        refuse_if_secrets(root, list_files(root), args.force)
        git(root, "add", "-A")
        commit(root, "baseline snapshot (before agent work)", allow_empty=True)
        say("Baseline snapshot committed. Every later change can be shown and undone from here.")

    default = default_branch(root)
    if current_branch(root) == default or args.branch:
        switch_branch(root, args.branch or f"{today()}-start-agent-tracking")

    agent_dir = root / AGENT_DIR
    agent_dir.mkdir(exist_ok=True)
    if not agent_path(root, LEDGER_FILE).exists():
        write_text(agent_path(root, LEDGER_FILE),
                   "# Audit Ledger\n\n"
                   "| File | Type | Lines | Lines read (1–N) | Last line (exact text) | Purpose | Issues (line #) | Fix | Verified by |\n"
                   "|---|---|---|---|---|---|---|---|---|\n")
    if not agent_path(root, DECISIONS_FILE).exists():
        write_text(agent_path(root, DECISIONS_FILE),
                   "# User Decisions (append only)\n\n| Date | Question | User's exact words |\n|---|---|---|\n")
    agent_path(root, HISTORY_FILE).touch()

    if load_state(root) is not None:
        say(f"{AGENT_DIR}/{STATE_FILE} already exists; keeping it and adding a checkpoint.")
    state = checkpoint(root, "init: tracking started", agent=args.agent, mode=mode,
                       allow_dirty=True, quiet=True, force=args.force)
    say("")
    say(f"Ready. {state['lattice']['scope']['total_files']} text files, "
        f"{state['lattice']['scope']['total_lines']} lines in scope.")
    say(f"Next: give the agent AGENTS.md and tell it to start. Check later with:  python agentctl.py rehydrate \"{root}\"")
    return 0


def cmd_dehydrate(args):
    root = Path(args.path).resolve()
    checkpoint(root, args.summary, agent=args.agent, commit_work=args.commit_work,
               branch=args.branch, new_session=args.new_session,
               allow_default=args.allow_default_branch, push=args.push, force=args.force)
    return 0


def cmd_rehydrate(args):
    root = Path(args.path).resolve()
    if not (root / AGENT_DIR).is_dir():
        say(f"No {AGENT_DIR}/ folder in {root}: this is a FRESH START (AGENTS.md section 7).")
        say(f'Start tracking with:  python agentctl.py init "{root}"')
        return 1

    problems = []

    def ok(msg):
        say(f"  PASS   {msg}")

    def drift(msg):
        problems.append(msg)
        say(f"  DRIFT  {msg}")

    say(f"Rehydrating {root}")
    state = load_state(root)
    if state is None:
        raise Fail(f"{AGENT_DIR}/{STATE_FILE} is missing. Run dehydrate to create it.")
    sig = state.get("signature", {})

    # 1. protocol
    if sig.get("protocol") == PROTOCOL:
        ok(f"protocol {PROTOCOL}")
    else:
        drift(f"protocol is '{sig.get('protocol')}', expected '{PROTOCOL}'")

    # 2. commit
    recorded = sig.get("commit_sha")
    head = git_out(root, "rev-parse", "HEAD")
    if head == recorded:
        ok(f"HEAD is the recorded commit {head[:12]}")
    elif recorded and git_ok(root, "merge-base", "--is-ancestor", recorded, head):
        changed = git_out(root, "diff", "--name-only", recorded, head).splitlines()
        outside = [p for p in changed if not p.startswith(AGENT_DIR + "/")]
        if outside:
            drift(f"{len(outside)} file(s) committed after the checkpoint: " + ", ".join(outside[:10]))
        else:
            ok(f"HEAD {head[:12]} is the checkpoint commit on top of {recorded[:12]}")
    else:
        drift(f"recorded commit {str(recorded)[:12]} is not in the history of HEAD {head[:12]} (rebased, reset or wrong branch)")

    branch = current_branch(root)
    if branch == sig.get("branch"):
        ok(f"on branch {branch}")
    else:
        drift(f"on branch '{branch}', state says '{sig.get('branch')}'")

    # 3. manifest file itself
    manifest_path = agent_path(root, MANIFEST_FILE)
    if not manifest_path.exists():
        drift("MANIFEST.sha256 is missing")
        saved = {}
    else:
        if sha256_file(manifest_path) == sig.get("manifest_sha256"):
            ok("MANIFEST.sha256 matches its recorded hash")
        else:
            drift("MANIFEST.sha256 was edited after the checkpoint")
        saved = read_manifest(manifest_path)

    # 4. every file against the manifest
    now = build_manifest(root, list_files(root))
    changed = sorted(p for p in now if p in saved and now[p] != saved[p])
    added = sorted(p for p in now if p not in saved)
    removed = sorted(p for p in saved if p not in now)
    if not (changed or added or removed):
        ok(f"all {len(now)} files match the manifest")
    for label, items in (("changed", changed), ("added", added), ("removed", removed)):
        if items:
            more = f" ...and {len(items) - 10} more" if len(items) > 10 else ""
            drift(f"{len(items)} file(s) {label}: " + ", ".join(items[:10]) + more)

    # 5. ledger and baseline
    for name, key in ((LEDGER_FILE, "ledger_sha256"), (BASELINE_FILE, "baseline_sha256")):
        actual = optional_hash(agent_path(root, name))
        if actual == sig.get(key):
            ok(f"{name} {'matches' if actual else 'absent, as recorded'}")
        else:
            drift(f"{name} differs from the checkpoint (edited without a new checkpoint)")

    # 6. history chain
    entries = read_history(root)
    if not entries:
        drift("HISTORY.jsonl is empty")
    else:
        if entries[-1].get("state_sha256") == sha256_file(agent_path(root, STATE_FILE)):
            ok(f"STATE.json is the last of {len(entries)} recorded checkpoints")
        else:
            drift("STATE.json changed since the last checkpoint (unsaved edits, or edited by hand); "
                  "dehydrate to save them, or find out who changed it")
        breaks = [str(i + 1) for i in range(1, len(entries))
                  if entries[i].get("parent_sha256") != entries[i - 1].get("state_sha256")]
        if entries[0].get("parent_sha256") is not None:
            breaks.insert(0, "1 (the first checkpoint must have no parent)")
        if breaks:
            drift("history chain broken at entr" + ("y " if len(breaks) == 1 else "ies ") + ", ".join(breaks))
        else:
            ok("history chain is unbroken")

    # 7. a signature pasted from another chat
    if args.signature:
        pasted_path = Path(args.signature)
        try:
            pasted = json.loads(read_text(pasted_path)).get("signature", {})
        except (OSError, json.JSONDecodeError) as e:
            raise Fail(f"Could not read pasted signature {pasted_path}: {e}")
        mine = sig
        if (pasted.get("session_number"), pasted.get("checkpoint_number")) != (
                mine.get("session_number"), mine.get("checkpoint_number")):
            drift(f"pasted signature is S{pasted.get('session_number')}.C{pasted.get('checkpoint_number')}, "
                  f"repo is at S{mine.get('session_number')}.C{mine.get('checkpoint_number')}")
        for key in ("commit_sha", "manifest_sha256", "ledger_sha256", "branch"):
            if pasted.get(key) != mine.get(key):
                drift(f"pasted signature {key} differs from the repo")
        if not any("pasted" in p for p in problems):
            ok("pasted signature matches the repo exactly")

    # report
    cont = state.get("continuity", {})
    fixes = state.get("fidelity", {}).get("fixes", [])[-3:]
    say("")
    say(f"Session {sig.get('session_number')}, checkpoint {sig.get('checkpoint_number')}, "
        f"saved {sig.get('timestamp_utc')} by {sig.get('agent') or 'unknown agent'}")
    if cont.get("current_phase") or cont.get("current_task"):
        say(f"Phase: {cont.get('current_phase') or '-'}   Task: {cont.get('current_task') or '-'}")
    resume = cont.get("resume_at") or {}
    if any(resume.values()):
        say(f"Resume at: {resume.get('file') or '-'} line {resume.get('line') or '-'} {resume.get('step') or ''}".rstrip())
    for n, action in enumerate(cont.get("next_actions") or [], 1):
        say(f"  next {n}. {action}")
    if fixes:
        say("Re-run these to re-verify the last fixes (AGENTS.md section 6, step 5):")
        for fx in fixes:
            say(f"  {fx.get('id')}: {fx.get('verified_by')}")
    say("")
    if problems:
        say(f"DRIFT DETECTED: {len(problems)} problem(s). Investigate and update the state before new work.")
        return 1
    say("FIDELITY VERIFIED. Safe to resume. The first checkpoint of this session uses:  dehydrate --new-session")
    return 0


def cmd_scan(args):
    root = Path(args.path).resolve()
    files = list_files(root)
    secrets, stubs = scan_files(root, files)
    for rel, n, label, shown in secrets:
        say(f"SECRET  {rel}:{n}  {label}  {shown}")
    for rel, n, word, text in stubs:
        say(f"STUB    {rel}:{n}  [{word}]  {text}")
    say("")
    say(f"Scanned {len(files)} files: {len(secrets)} possible secret(s), {len(stubs)} stub marker(s) "
        "(test files skipped for stubs).")
    if secrets:
        say("Rotate any real key that was ever committed, then move it to an environment variable.")
    return 1 if (secrets or stubs) else 0


def cmd_handshake(args):
    path = Path(args.file) if args.file else MASTER_DIR / RULES_FILE
    if not path.exists():
        raise Fail(f"{path} not found. Run:  python agentctl.py install")
    say(handshake_line(path))
    return 0


def cmd_install(args):
    here = Path(__file__).resolve().parent
    src_rules, src_boot = here / RULES_FILE, here / BOOTSTRAP_FILE
    for src in (src_rules, src_boot):
        if not src.exists():
            raise Fail(f"{src.name} must sit next to agentctl.py ({here}).")
    rules_text = read_text(src_rules)

    MASTER_DIR.mkdir(parents=True, exist_ok=True)
    say(f"Master copy -> {MASTER_DIR}")
    for src in (src_rules, src_boot, Path(__file__).resolve()):
        dest = MASTER_DIR / src.name
        if dest.resolve() == src.resolve():
            say(f"  {src.name}: already the master")
            continue
        if dest.exists() and sha256_file(dest) == sha256_file(src):
            say(f"  {src.name}: already up to date")
            continue
        note = f" (old copy saved as {backup(dest).name})" if dest.exists() else ""
        shutil.copy2(src, dest)
        say(f"  {src.name}: copied{note}")

    say(f"Grok global rules -> {GROK_RULES}")
    say(f"  {install_rules(rules_text, GROK_RULES)}")

    for proj in args.project or []:
        root = Path(proj).resolve()
        if not root.is_dir():
            say(f"Project {root}: folder not found, skipped")
            continue
        say(f"Project {root}")
        say(f"  AGENTS.md: {install_rules(rules_text, root / RULES_FILE)}")

    say("")
    say("Paste BOOTSTRAP.txt into each app's instructions/memory box (MiniMax memory, each Grok Bot).")
    say("Every agent's first reply must start with exactly:")
    say("  " + handshake_line(MASTER_DIR / RULES_FILE))
    return 0


def cmd_sync(args):
    master = MASTER_DIR / RULES_FILE
    if not master.exists():
        raise Fail(f"No master copy at {master}. Run install first.")
    master_text = read_text(master)
    master_date = rules_last_updated(master_text) or "0000-00-00"
    targets = [GROK_RULES] + [Path(p).resolve() / RULES_FILE for p in (args.project or [])]

    stale = 0
    say(f"Master: {master}  (last updated {master_date})")
    for path in targets:
        if not path.exists():
            say(f"  MISSING     {path}")
            stale += 1
            if args.fix:
                say(f"              -> {install_rules(master_text, path)}")
            continue
        ours = extract_rules(read_text(path))
        if ours is None:
            say(f"  NO RULES    {path}")
            stale += 1
        elif ours == master_text:
            say(f"  SAME        {path}")
            continue
        else:
            date = rules_last_updated(ours) or "0000-00-00"
            if date > master_date:
                say(f"  NEWER       {path}  ({date}). Copy it over the master if it is the right one; not touched.")
                stale += 1
                continue
            say(f"  OUTDATED    {path}  ({date})")
            stale += 1
        if args.fix:
            say(f"              -> {install_rules(master_text, path)}")
    if stale and not args.fix:
        say("Run again with --fix to bring the outdated copies in line with the master.")
    return 1 if stale and not args.fix else 0


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        prog="agentctl.py",
        description="Continuity lattice: dehydrate / rehydrate agent memory with real hashes and commits.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("install", help="install the rules into ~/AgentRules, ~/.grok and projects")
    s.add_argument("--project", action="append", metavar="PATH", help="also add AGENTS.md to this project (repeatable)")
    s.set_defaults(func=cmd_install)

    s = sub.add_parser("init", help="start tracking a project")
    s.add_argument("path", nargs="?", default=".")
    s.add_argument("--agent", help="name of the AI doing the work")
    s.add_argument("--branch", help="work branch name (YYYY-MM-DD-what-changed)")
    s.add_argument("--force", action="store_true", help="commit even if the secret scan complains")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("dehydrate", help="save a checkpoint and print the JSON signature")
    s.add_argument("path", nargs="?", default=".")
    s.add_argument("-s", "--summary", required=True, help="one line: what this checkpoint covers")
    s.add_argument("--agent", help="name of the AI doing the work")
    s.add_argument("--commit-work", metavar="MESSAGE", help="commit pending work first with this message")
    s.add_argument("--branch", help="switch to (or create) this work branch first")
    s.add_argument("--new-session", action="store_true", help="first checkpoint of a new chat/session")
    s.add_argument("--push", action="store_true", help="merge latest default branch, then push")
    s.add_argument("--allow-default-branch", action="store_true", help=argparse.SUPPRESS)
    s.add_argument("--force", action="store_true", help="commit even if the secret scan complains")
    s.set_defaults(func=cmd_dehydrate)

    s = sub.add_parser("rehydrate", aliases=["verify"], help="verify saved state against the real files")
    s.add_argument("path", nargs="?", default=".")
    s.add_argument("--signature", metavar="FILE", help="a JSON signature pasted from another chat, saved to a file")
    s.set_defaults(func=cmd_rehydrate)

    s = sub.add_parser("scan", help="find stubs/TODOs and leaked secrets")
    s.add_argument("path", nargs="?", default=".")
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("handshake", help="print the RULES LOADED line agents must show")
    s.add_argument("file", nargs="?", help="rules file (default: ~/AgentRules/AGENTS.md)")
    s.set_defaults(func=cmd_handshake)

    s = sub.add_parser("sync", help="compare all copies of the rules with the master")
    s.add_argument("--project", action="append", metavar="PATH")
    s.add_argument("--fix", action="store_true", help="update outdated copies (backups are kept)")
    s.set_defaults(func=cmd_sync)
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Fail as e:
        print(f"\nSTOPPED: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 2
    except BrokenPipeError:
        # Output was piped into something that stopped reading (e.g. `| head`).
        # The work itself is already done; just exit quietly.
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
        return 0


if __name__ == "__main__":
    sys.exit(main())
