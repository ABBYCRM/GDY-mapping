"""Merge another computer's file list (type, path, size, date) into the PC-MAP index. Metadata only.
Make the list on the remote Linux/Mac machine (keep it OUT of shared folders: it contains secret-looking names):
    find <folders> -xdev -printf '%y\\t%p\\t%s\\t%TY-%Tm-%Td\\n' > list.tsv
Usage: py pc_merge_slave.py <db> <list.tsv> <host-name>"""
import sqlite3, sys, os, re, posixpath, collections
from mapconfig import load

CFG = load()
DB, TSV, HOST = sys.argv[1], sys.argv[2], sys.argv[3]
DENY_DIRS = re.compile(r"/(%s)(/|$)" % "|".join(re.escape(d) for d in CFG["deny_dirs"]), re.I) if CFG["deny_dirs"] else None
DENY_FILES = re.compile(r"(^\.env($|\.)|\.env$|secret|token|password|passwd|credential|\.pem$|\.key$|\.p12$|\.pfx$|\.ppk$|\.jks$|\.keystore$|^id_(rsa|ed25519|ecdsa|dsa)|auth\.json|login-code|agent-keys|ai-keys|apikey|api[_-]?key|\.kdbx$|wallet|\.netrc$|\.npmrc$|\.pypirc$|\.git-credentials|kubeconfig|ssh_host_)", re.I)
AI_DIRS = ("/.claude", "/.codex", "/.grok", "/.gemini", "/.minimax", "/.cursor", "/.config/icm")
EXT_KIND = {}
for kind, exts in {"image": ".png .jpg .jpeg .webp .gif .bmp .avif .svg .heic", "video": ".mp4 .mov .mkv .avi .webm", "audio": ".mp3 .wav .m4a .ogg .flac", "document": ".pdf .doc .docx .odt .txt .pptx",
                   "sheet": ".xlsx .xls .csv .tsv", "notes": ".md .rst", "code": ".py .js .ts .rs .go .java .c .cpp .sh .json .yml .yaml .toml .html .css", "archive": ".zip .rar .7z .tar .gz .xz .iso",
                   "installer": ".deb .dmg .appimage", "data": ".sqlite .db .parquet .jsonl .gguf .safetensors .bin"}.items():
    for e in exts.split(): EXT_KIND[e] = kind

def role(path, kinds, project):
    p = path.lower()
    for fragment, name in CFG["remote_roles"]:
        if fragment.lower() in p: return name
    if any(x in p for x in AI_DIRS): return "AI CONFIG/STATE / do not move"
    if any(m.replace(" ", "-") in p or m in p for m in CFG["agent_store_markers"]) or "agentrules" in p: return "AGENT STORE / do not move"
    if project: return "PROJECT (code) / do not move"
    if kinds:
        top = kinds.most_common(1)[0][0]
        return {"image": "DATA: images", "video": "DATA: videos", "audio": "DATA: audio", "document": "DATA: documents", "sheet": "DATA: spreadsheets", "notes": "DATA: notes", "archive": "DATA: archives", "installer": "APPS: installers", "data": "DATA: databases/models", "code": "CODE or web files"}.get(top, "DATA: mixed")
    return "FOLDER (container)"

db = sqlite3.connect(DB)
db.execute("delete from files where host=?", (HOST,)); db.execute("delete from folders where host=?", (HOST,))
dirs = {}; files = collections.defaultdict(list); denied = 0
for line in open(TSV, encoding="utf-8", errors="replace"):
    parts = line.rstrip("\n").split("\t")
    if len(parts) < 4: continue
    t, path, size, date = parts[0], parts[1], int(parts[2] or 0), parts[3]
    if DENY_DIRS and DENY_DIRS.search(path + "/"): denied += 1; continue
    if t == "d": dirs[path] = {"project": False, "files": 0, "bytes": 0, "kinds": collections.Counter(), "newest": ""}
    elif t == "f": files[posixpath.dirname(path)].append((path, posixpath.basename(path), size, date))
for d, fl in files.items():
    if d not in dirs: continue
    for path, name, size, date in fl:
        low = name.lower()
        if low in ("package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "go.mod", "makefile"): dirs[d]["project"] = True
        ext = os.path.splitext(low)[1]; k = EXT_KIND.get(ext, "other")
        e = dirs[d]; e["files"] += 1; e["bytes"] += size; e["kinds"][k] += 1
        if date > e["newest"]: e["newest"] = date
tot = {p: [e["files"], e["bytes"], collections.Counter(e["kinds"]), e["newest"]] for p, e in dirs.items()}
for p in sorted(dirs, key=lambda x: -x.count("/")):
    par = posixpath.dirname(p)
    if par in tot and par != p:
        tot[par][0] += tot[p][0]; tot[par][1] += tot[p][1]; tot[par][2].update(tot[p][2])
        if tot[p][3] > tot[par][3]: tot[par][3] = tot[p][3]
ids = {}
for p, e in dirs.items():
    top = ", ".join("%s:%d" % (k, n) for k, n in tot[p][2].most_common(4))
    cur = db.execute("insert into folders(host,drive,path,parent,name,depth,n_files_direct,bytes_direct,n_files_total,bytes_total,top_kinds,newest,role,is_junction,junction_target,is_project,is_system,walked) values(?,?,?,?,?,?,?,?,?,?,?,?,?,0,'',?,0,1)",
        (HOST, HOST, p, posixpath.dirname(p), posixpath.basename(p) or p, p.count("/"), e["files"], e["bytes"], tot[p][0], tot[p][1], top, tot[p][3], role(p, tot[p][2], e["project"]), 1 if e["project"] else 0))
    ids[p] = cur.lastrowid
nrows = 0
for d, fl in files.items():
    if d not in ids: continue
    rows = []
    for path, name, size, date in fl:
        if DENY_FILES.search(name): denied += 1; continue
        ext = os.path.splitext(name.lower())[1]; rows.append((ids[d], HOST, path, name, ext, EXT_KIND.get(ext, "other"), size, date))
    db.executemany("insert into files(folder_id,host,path,name,ext,kind,size,mtime) values(?,?,?,?,?,?,?,?)", rows); nrows += len(rows)
db.commit()
print("%s merged: %d folders, %d files, %d skipped as secrets/denied" % (HOST, len(dirs), nrows, denied))
