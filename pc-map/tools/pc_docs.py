"""Generate PC-MAP.md (the if/then/else map), README.md and one file per AI tool from the index + map_config.json.
Usage: py pc_docs.py <pc_index.sqlite> <out_dir>"""
import sqlite3, sys, os, datetime
from mapconfig import load

DB, OUT = sys.argv[1], sys.argv[2]
CFG = load()
OWNER = CFG["owner"]; MAP = CFG["map_dir"]; RULES_FILE = CFG["rules_file"]
c = sqlite3.connect(DB)
today = datetime.date.today().isoformat()
nfiles = c.execute("select count(*) from files").fetchone()[0]
nfold = c.execute("select count(*) from folders").fetchone()[0]
hosts = [r[0] for r in c.execute("select distinct host from folders order by 1")]
roles = c.execute("select role, count(*) from folders group by role order by 2 desc limit 14").fetchall()

def tbl(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(x).replace("|", "/") for x in r) + " |" for r in rows]

def section(title, head, rows, empty):
    return ["## " + title, ""] + (tbl(head, rows) if rows else [empty]) + [""]

FIND = 'py "%s"' % os.path.join(MAP, "pcfind.py")
BASE_RULES = [
    "Read `%s` first. Its hard rules win over this map." % RULES_FILE,
    "This index holds NAMES, SIZES and DATES only. It never contains file contents. Secret-looking file names (.env, *token*, *secret*, *password*, *credential*, *.pem, *.key, id_*, auth.json ...) are NOT listed, and nothing inside secret-named folders (secrets, credentials, keys, .ssh, .gnupg ...) is listed: such a folder shows only as a marker with role 'SECRETS / never open'.",
    "Do not move or rename folders whose role says SYSTEM, PROJECT, AGENT STORE, OFFLOAD or LINK, or anything a shortcut, junction, scheduled task or script points at.",
    "Move files only with a log and an undo script. Never delete without %s's explicit yes." % OWNER,
]

L = ["# PC MAP: where everything is (if / then / else)", "",
     "Built %s. Index: **%d folders, %d files** on %s (names, sizes and dates only; no file contents). Search it with `pcfind.py` (same folder)." % (today, nfold, nfiles, ", ".join(hosts) or "no host yet"), "",
     "## STEP 0: the decision tree", "", "```",
     "IF you know the topic (project, model, download, document, photo):",
     "    THEN look it up in 'Where to look' below.",
     "    IF the table has it  -> go to that path, then run pcfind.py there to narrow down.",
     "    ELSE                 -> run:  %s \"your words\"            (folders: words + meaning)" % FIND,
     "                             then  %s \"your words\" --files    (single files)" % FIND,
     "IF it is a code repo -> open REPO-MAP.md (one tree per repo) instead of listing folders.",
     "IF you want to change, move or delete something:",
     "    IF its role says SYSTEM / PROJECT / AGENT STORE / OFFLOAD / LINK -> DO NOT. Ask %s." % OWNER,
     "    ELSE (DATA: ...) -> move only with a log + undo script, never delete without an explicit yes.",
     "ELSE (still lost) -> pcfind.py --roles shows the categories; pcfind.py --tree <folder> lists its children.",
     "```", ""]
L += section("Machines", ["Machine", "What", "Addresses", "How to reach", "Notes"], CFG["machines"], "_Fill in `machines` in map_config.json._")
L += section("Drives", ["Drive", "Label", "Type", "What is on it / rules"], CFG["drives"], "_Fill in `drives` in map_config.json._")
L += section("Where to look", ["If you need", "Look here", "Then search with"], CFG["where"], "_Fill in `where` in map_config.json._")
L += section("Folder roles used by the index", ["Role", "Folders"], roles, "_Index is empty._")
L += ["## Rules", ""] + ["- " + r for r in BASE_RULES + CFG["rules"]] + ["",
      "## Refresh", "", "Run `refresh-pc-map.cmd` in this folder: it re-crawls (read-only) and rebuilds the search tables and these documents. Then run `py tools\\repo_map.py` for the repo trees.", "",
      "Last built: %s." % today]
open(os.path.join(OUT, "PC-MAP.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")

COMMON = "\n".join([
    "## Fast search (do this BEFORE hunting through folders)", "```",
    "%s \"what you are looking for\"        # folders: words + meaning" % FIND,
    "%s \"name or word\" --files            # single files" % FIND,
    "%s --tree \"<folder>\"                 # children of a folder" % FIND,
    "```",
    "Repo trees: `%s`. Full decision tree, machines, drives, rules: `%s`." % (os.path.join(MAP, "REPO-MAP.md"), os.path.join(MAP, "PC-MAP.md")), "",
    "## Hard limits (same for every AI)"] + ["- " + r for r in BASE_RULES + CFG["rules"]])

for fn, (name, lines) in CFG["ai_tools"].items():
    body = ["# PC MAP for %s" % name, "", "Read this once. It tells you where everything is without searching blindly. Built %s." % today, "",
            "## You, specifically", ""] + ["- " + x for x in lines] + ["", COMMON]
    open(os.path.join(OUT, fn), "w", encoding="utf-8").write("\n".join(body) + "\n")

open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write(
    "# PC-MAP\n\nSearchable map of this computer setup (every drive, folder and file name, plus any merged remote machines).\n\n"
    "- `PC-MAP.md`: the if/then/else decision tree, machines, drives, rules\n- `REPO-MAP.md` + `REPO-MAP/`: every code repo and its folder tree\n"
    "- `FOR-*.md`: one file per AI tool (from `ai_tools` in map_config.json)\n- `pcfind.py`: the search tool (`py pcfind.py \"words\"`)\n"
    "- `pc_index.sqlite`, `pc_vectors.npy`, `pc_vector_ids.npy`, `pc_dim_idf.npy`: the index (rebuildable, never edit by hand)\n\n"
    "Metadata only: names, sizes, dates. No file contents, no secrets.\n")
print("wrote:", ", ".join(sorted(f for f in os.listdir(OUT) if f.endswith(".md"))))
