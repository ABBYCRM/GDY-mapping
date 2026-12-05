"""PC-MAP crawler (Windows): metadata only (names, sizes, dates). Never opens file contents.
Writes SQLite: folders + files (+ search tables added by pc_vectors.py).
Usage: py pc_crawl.py <out.sqlite> <drive-or-folder> [more ...]"""
import os, sys, re, sqlite3, time, collections, stat
from mapconfig import load

CFG = load()
OUT = sys.argv[1]; ROOTS = sys.argv[2:]
SKIP_FILES_IN = {"node_modules", ".git", "__pycache__", ".venv", "venv", "site-packages", ".pnpm-store", "derivedatacache", "intermediate",
                 "$recycle.bin", "system volume information", ".thumbnails", "lost.dir"}
SYSTEM_ZONES = [r"c:\windows", r"c:\program files", r"c:\program files (x86)", r"c:\programdata", r"c:\$winreagent", r"c:\recovery"]
APPDATA_RE = re.compile(r"^c:\\users\\[^\\]+\\appdata", re.I)
DENY_DIRS = re.compile(r"\\(%s)(\\|$)" % "|".join(re.escape(d) for d in CFG["deny_dirs"]), re.I) if CFG["deny_dirs"] else None
DENY_FILES = re.compile(r"(^\.env($|\.)|\.env$|secret|token|password|passwd|credential|\.pem$|\.key$|\.p12$|\.pfx$|\.ppk$|\.jks$|\.keystore$|^id_(rsa|ed25519|ecdsa|dsa)|auth\.json|login-code|agent-keys|ai-keys|apikey|api[_-]?key|\.kdbx$|wallet|\.netrc$|\.npmrc$|\.pypirc$|\.git-credentials|kubeconfig|ssh_host_)", re.I)
PROJECT_MARKERS = {".git", "package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "go.mod", "pom.xml", "build.gradle", "cmakelists.txt"}
EXT_KIND = {}
for kind, exts in {"image": ".png .jpg .jpeg .webp .gif .bmp .avif .svg .heic .ico", "video": ".mp4 .mov .mkv .avi .webm .3gp", "audio": ".mp3 .wav .m4a .ogg .flac .aac",
                   "document": ".pdf .doc .docx .odt .rtf .txt .pptx .ppt", "sheet": ".xlsx .xls .csv .tsv .ods", "notes": ".md .rst", "code": ".py .js .ts .tsx .jsx .rs .go .java .c .cpp .h .cs .ps1 .sh .bat .cmd .html .css .json .yml .yaml .toml",
                   "archive": ".zip .rar .7z .tar .gz .xz .iso", "installer": ".exe .msi .dmg .deb .appimage", "3d": ".stl .3mf .gcode .obj .fbx .blend .step .dwg", "data": ".sqlite .db .parquet .jsonl .gguf .safetensors .bin .vhdx"}.items():
    for e in exts.split(): EXT_KIND[e] = kind

def in_system_zone(p):
    pl = p.lower()
    return any(pl == z or pl.startswith(z + "\\") for z in SYSTEM_ZONES) or bool(APPDATA_RE.match(p))

def guess_role(path, kinds, flags):
    pl = path.lower()
    if flags.get("system"): return "SYSTEM / do not touch"
    if flags.get("junction"): return "LINK (junction) / follow target"
    if any(m in pl for m in CFG["agent_store_markers"]): return "AGENT STORE / do not move"
    if any(m in pl for m in CFG["offload_markers"]): return "OFFLOAD TARGET / do not move"
    if flags.get("project"): return "PROJECT (code) / do not move"
    if kinds:
        top = kinds.most_common(1)[0][0]
        return {"image": "DATA: images", "video": "DATA: videos", "audio": "DATA: audio", "document": "DATA: documents", "sheet": "DATA: spreadsheets", "notes": "DATA: notes",
                "archive": "DATA: archives", "installer": "APPS: installers", "3d": "DATA: 3D/CAD", "data": "DATA: databases/models", "code": "CODE or web files"}.get(top, "DATA: mixed")
    return "FOLDER (container)"

def blank(path, parent, depth, flags):
    return {"path": path, "parent": parent, "depth": depth, "files": 0, "bytes": 0, "kinds": collections.Counter(), "newest": "", "subdirs": [], "flags": flags, "rows": []}

def main():
    if os.path.exists(OUT): os.remove(OUT)
    db = sqlite3.connect(OUT)
    db.executescript("""
    create table folders(id integer primary key, host text, drive text, path text unique, parent text, name text, depth int, n_files_direct int, bytes_direct int,
        n_files_total int, bytes_total int, top_kinds text, newest text, role text, is_junction int, junction_target text, is_project int, is_system int, walked int);
    create table files(id integer primary key, folder_id int, host text, path text, name text, ext text, kind text, size int, mtime text);
    """)
    host = CFG["master_name"]
    t0 = time.time(); nf = 0; nfile = 0; denied = 0
    for start in ROOTS:
        root = start if len(start.rstrip("\\")) > 2 else start.rstrip("\\") + "\\"
        stack = [(root, 0, None)]; info = {}; order = []
        while stack:
            path, depth, parent = stack.pop()
            d = blank(path, parent, depth, {}); info[path] = d; order.append(path)
            name = os.path.basename(path.rstrip("\\")) or path
            skip_files = name.lower() in SKIP_FILES_IN
            zone = in_system_zone(path.rstrip("\\"))
            if zone: d["flags"]["system"] = True
            try:
                it = list(os.scandir(path))
            except OSError:
                d["flags"]["unreadable"] = True; continue
            for e in it:
                try:
                    is_dir = e.is_dir(follow_symlinks=False)
                    st = e.stat(follow_symlinks=False)
                except OSError: continue
                if is_dir:
                    child = os.path.join(path, e.name)
                    if DENY_DIRS and DENY_DIRS.search(child + "\\"): denied += 1; continue
                    is_link = bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                    if is_link:
                        try: tgt = os.path.realpath(child)
                        except OSError: tgt = ""
                        info[child] = blank(child, path, depth + 1, {"junction": True, "target": tgt}); order.append(child); d["subdirs"].append(child); continue
                    d["subdirs"].append(child)
                    # system zones are listed 3 levels deep only; dependency/cache folders are listed but not walked
                    if zone and depth >= 3: info[child] = blank(child, path, depth + 1, {"system": True, "notwalked": True}); order.append(child); continue
                    if skip_files: info[child] = blank(child, path, depth + 1, {"notwalked": True}); order.append(child); continue
                    stack.append((child, depth + 1, path))
                else:
                    nm = e.name; low = nm.lower()
                    if low in PROJECT_MARKERS or low.endswith((".uproject", ".sln", ".csproj")): d["flags"]["project"] = True
                    d["files"] += 1; d["bytes"] += st.st_size
                    ext = os.path.splitext(low)[1]; kind = EXT_KIND.get(ext, "other")
                    d["kinds"][kind] += 1
                    mt = time.strftime("%Y-%m-%d", time.localtime(st.st_mtime))
                    if mt > d["newest"]: d["newest"] = mt
                    if DENY_FILES.search(nm): denied += 1; continue
                    if skip_files or zone: continue
                    d["rows"].append((os.path.join(path, nm), nm, ext, kind, st.st_size, mt))
        tot = {p: [info[p]["files"], info[p]["bytes"], collections.Counter(info[p]["kinds"]), info[p]["newest"]] for p in info}
        for p in sorted(info, key=lambda x: -info[x]["depth"]):
            par = info[p]["parent"]
            if par and par in tot:
                tot[par][0] += tot[p][0]; tot[par][1] += tot[p][1]; tot[par][2].update(tot[p][2])
                if tot[p][3] > tot[par][3]: tot[par][3] = tot[p][3]
        for p in order:
            d = info[p]; fl = d["flags"]
            name = os.path.basename(p.rstrip("\\")) or p
            kinds = tot[p][2]
            role = guess_role(p, kinds, fl)
            top = ", ".join(f"{k}:{n}" for k, n in kinds.most_common(4))
            cur = db.execute("insert or ignore into folders(host,drive,path,parent,name,depth,n_files_direct,bytes_direct,n_files_total,bytes_total,top_kinds,newest,role,is_junction,junction_target,is_project,is_system,walked) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (host, start[:2], p, d["parent"], name, d["depth"], d["files"], d["bytes"], -1 if fl.get("notwalked") else tot[p][0], -1 if fl.get("notwalked") else tot[p][1], top, tot[p][3], role,
                 1 if fl.get("junction") else 0, fl.get("target", ""), 1 if fl.get("project") else 0, 1 if fl.get("system") else 0, 0 if fl.get("notwalked") else 1))
            fid = cur.lastrowid; nf += 1
            if d["rows"]:
                db.executemany("insert into files(folder_id,host,path,name,ext,kind,size,mtime) values(?,?,?,?,?,?,?,?)", [(fid, host) + r for r in d["rows"]]); nfile += len(d["rows"])
        db.commit()
        print(f"{start} done: {nf} folders, {nfile} file rows so far, {time.time()-t0:.0f}s", flush=True)
    db.execute("create index i_f_path on folders(path)"); db.execute("create index i_files_name on files(name)"); db.execute("create index i_files_ext on files(ext)"); db.commit()
    print(f"TOTAL folders {nf}, file rows {nfile}, names skipped as secrets/denied {denied}, {time.time()-t0:.0f}s")
main()
