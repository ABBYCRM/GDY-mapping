"""REPO-MAP: folder structure of every code repo on this PC, for AI agents.

Reads the repo list from pc_index.sqlite (folders named .git), then asks git
itself (read-only) for the branch, last commit and tracked files of each repo.
Writes REPO-MAP.md (one row per repo) and REPO-MAP/<n>-<name>.md (one tree per
repo). Names only: no file contents, no secret-looking file names, and remote
URLs have any user:token@ part removed.

    py tools\\repo_map.py            (run from the pc-map folder, after the index exists)
"""
import collections
import datetime
import os
import re
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(HERE, "pc_index.sqlite")
OUT_DIR = os.path.join(HERE, "REPO-MAP")
OUT_INDEX = os.path.join(HERE, "REPO-MAP.md")

SKIP_PARTS = ("\\node_modules\\", "\\site-packages\\", "\\$recycle", "\\.git\\")
SECRET = re.compile(r"(^\.env|\.env$|token|secret|password|credential|\.pem$|\.key$|^id_[a-z0-9]+$|auth\.json)", re.I)
KEY_FILES = ("README.md", "AGENTS.md", "CLAUDE.md", "HANDOFF.md", "package.json", "pnpm-workspace.yaml",
             "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod", "CMakeLists.txt", "Dockerfile",
             "docker-compose.yml", "compose.yaml", "Makefile", "project.godot", ".agent/STATE.json")
STACK = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".mjs": "JavaScript",
         ".rs": "Rust", ".go": "Go", ".cpp": "C++", ".h": "C/C++", ".c": "C", ".cs": "C#", ".gd": "Godot",
         ".java": "Java", ".kt": "Kotlin", ".swift": "Swift", ".ps1": "PowerShell", ".sh": "Shell",
         ".html": "HTML", ".css": "CSS", ".md": "Markdown", ".kicad_pcb": "KiCad", ".uasset": "Unreal"}


def git(root, *args):
    try:
        r = subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.quotepath=off", "-C", root, *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def kind_of(path):
    p = path.lower()
    for mark, label in (("backup", "backup copy"), ("\\.tmp\\", "tool cache"), ("marketplaces", "plugin source"),
                        ("\\sessions\\", "agent scratch"), ("\\scratch", "agent scratch"), ("\\worktrees\\", "worktree"),
                        ("custom_nodes", "third-party"), ("third_party", "third-party"), ("skill-sources", "plugin source")):
        if mark in p:
            return label
    return "project"


def clean_remote(url):
    return re.sub(r"//[^/@]+@", "//", url)


def describe(root):
    files = [f for f in git(root, "ls-files").splitlines() if f]
    files = [f for f in files if not SECRET.search(os.path.basename(f))]
    d1 = collections.Counter()
    d2 = collections.Counter()
    exts = collections.Counter()
    top_files = []
    for f in files:
        parts = f.split("/")
        exts[os.path.splitext(f)[1].lower()] += 1
        if len(parts) == 1:
            top_files.append(f)
        else:
            d1[parts[0]] += 1
            if len(parts) > 2:
                d2[(parts[0], parts[1])] += 1
    stack = []
    for ext, _ in exts.most_common():
        name = STACK.get(ext)
        if name and name not in stack and name != "Markdown":
            stack.append(name)
    last = git(root, "log", "-1", "--format=%cs")
    return {
        "root": root, "name": os.path.basename(root), "kind": kind_of(root),
        "branch": git(root, "rev-parse", "--abbrev-ref", "HEAD"),
        "last": last, "remote": clean_remote(git(root, "config", "--get", "remote.origin.url")),
        "n": len(files), "stack": stack[:3], "d1": d1, "d2": d2, "top_files": top_files,
        "keys": [k for k in KEY_FILES if k in files],
        "subject": git(root, "log", "-1", "--format=%s")[:90],
    }


def tree_md(r):
    lines = [f"# {r['name']}", "",
             f"- Path: `{r['root']}`", f"- Kind: {r['kind']}", f"- Branch: `{r['branch'] or '?'}`",
             f"- Last commit: {r['last'] or '?'}  {r['subject']}", f"- Remote: {r['remote'] or 'none'}",
             f"- Tracked files: {r['n']}", f"- Stack: {', '.join(r['stack']) or '?'}",
             f"- Read first: {', '.join(r['keys']) or 'no README / rules file tracked'}", "",
             "## Folders (tracked files per folder, 2 levels)", "", "```"]
    for d, n in sorted(r["d1"].items(), key=lambda x: (-x[1], x[0]))[:40]:
        lines.append(f"{d}/  ({n})")
        subs = sorted(((k[1], v) for k, v in r["d2"].items() if k[0] == d), key=lambda x: (-x[1], x[0]))
        for s, m in subs[:12]:
            lines.append(f"    {s}/  ({m})")
        if len(subs) > 12:
            lines.append(f"    ... {len(subs) - 12} more folders")
    if len(r["d1"]) > 40:
        lines.append(f"... {len(r['d1']) - 40} more top-level folders")
    lines += ["```", "", "## Files at the top level", "", "```"]
    lines += sorted(r["top_files"])[:60]
    if len(r["top_files"]) > 60:
        lines.append(f"... {len(r['top_files']) - 60} more")
    lines += ["```", ""]
    return "\n".join(lines)


def main():
    con = sqlite3.connect(DB)
    rows = con.execute("select parent from folders where name='.git' and path like '_:%'").fetchall()  # local Windows paths only
    roots = sorted({p for (p,) in rows if p and not any(s in (p + "\\").lower() for s in SKIP_PARTS)})
    roots = [r for r in roots if os.path.isdir(os.path.join(r, ".git")) or os.path.isfile(os.path.join(r, ".git"))]
    os.makedirs(OUT_DIR, exist_ok=True)
    repos = []
    for i, root in enumerate(roots, 1):
        r = describe(root)
        r["file"] = f"{i:03d}-{re.sub(r'[^A-Za-z0-9._-]+', '-', r['name'])[:50]}.md"
        with open(os.path.join(OUT_DIR, r["file"]), "w", encoding="utf-8") as fh:
            fh.write(tree_md(r))
        repos.append(r)
        print(f"{i}/{len(roots)} {root}", file=sys.stderr)
    order = {"project": 0, "worktree": 1, "third-party": 2, "plugin source": 3, "agent scratch": 4, "tool cache": 5, "backup copy": 6}
    repos.sort(key=lambda r: (order.get(r["kind"], 9), r["last"] and -int(r["last"].replace("-", "")) or 0, r["root"].lower()))
    today = datetime.date.today().isoformat()
    out = ["# REPO MAP: every code repo on this PC and its folder structure", "",
           f"Built {today} by `tools\\repo_map.py`. {len(repos)} repos. Names only (no file contents, no secret-looking names).",
           "", "HOW TO USE (saves a disk search): find the repo in the table, open its file in `REPO-MAP\\` for the",
           "folder tree and the files to read first, then go straight to the path. Do not crawl the drives.",
           "A repo cloned after the last PC-MAP refresh is not listed: run `refresh-pc-map.cmd`, then this script.", ""]
    for kind in sorted({r["kind"] for r in repos}, key=lambda k: order.get(k, 9)):
        group = [r for r in repos if r["kind"] == kind]
        out += [f"## {kind} ({len(group)})", "", "| Repo | Path | Branch | Last commit | Files | Stack | Tree |", "|---|---|---|---|---|---|---|"]
        for r in group:
            out.append(f"| {r['name']} | `{r['root']}` | {r['branch'] or '?'} | {r['last'] or '?'} | {r['n']} | "
                       f"{', '.join(r['stack']) or '?'} | [tree](REPO-MAP/{r['file']}) |")
        out.append("")
    with open(OUT_INDEX, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    print(f"wrote {OUT_INDEX} and {len(repos)} trees")


if __name__ == "__main__":
    main()
