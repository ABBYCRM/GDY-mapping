"""pcfind: ask the PC map where things are. Metadata only (names, sizes, dates); it never opens your files.
  py pcfind.py "invoice template"            hybrid search (words + meaning), folders first
  py pcfind.py "holiday photos" --files      search individual files instead
  py pcfind.py "website" --drive D --role project -n 10
  py pcfind.py "backup" --host server1        search a merged remote machine
  py pcfind.py --tree D:\\Projects            list the children of a folder with sizes and roles
  py pcfind.py --roles                       how many folders per role (the if/then/else categories)
"""
import sqlite3, sys, os, re, zlib, math, collections, argparse
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "pc_index.sqlite")
DIM = 512

def toks(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return [t for t in re.split(r"[^A-Za-z0-9]+", text.lower()) if len(t) > 1]

def human(n):
    if n is None or n < 0: return "?"
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB": return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024

def fts_query(q):
    words = [w for w in re.split(r"[^\w]+", q) if w]
    return " ".join('"%s"*' % w for w in words)

def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("query", nargs="*"); ap.add_argument("--files", action="store_true"); ap.add_argument("--drive"); ap.add_argument("--host"); ap.add_argument("--role")
    ap.add_argument("-n", type=int, default=15); ap.add_argument("--tree"); ap.add_argument("--roles", action="store_true"); ap.add_argument("-h", "--help", action="store_true")
    a = ap.parse_args()
    if a.help or not (a.query or a.tree or a.roles): print(__doc__); return
    c = sqlite3.connect(DB)
    if a.roles:
        for role, n, b in c.execute("select role, count(*), sum(max(bytes_direct,0)) from folders group by role order by 2 desc"): print("%6d  %-40s %s" % (n, role, human(b)))
        return
    if a.tree:
        p = a.tree.rstrip("\\") or a.tree
        for path, role, n, b, newest in c.execute("select path, role, n_files_total, bytes_total, newest from folders where parent=? order by bytes_total desc", (p,)):
            print("%-70s %8s files %10s  %s  [%s]" % (path[:70], n if n >= 0 else "?", human(b), newest, role))
        return
    q = " ".join(a.query); where = ""; args = []
    if a.drive and len(a.drive.rstrip(":")) == 1: where += " and f.drive=?"; args.append(a.drive.rstrip(":").upper() + ":")
    elif a.drive: where += " and f.host=?"; args.append(a.drive.lower())
    if a.host: where += " and f.host=?"; args.append(a.host.lower())
    if a.role: where += " and f.role like ?"; args.append("%" + a.role + "%")
    if a.files:
        rows = c.execute("select f.path, f.size, f.mtime, d.role from files_fts join files f on f.id=files_fts.rowid join folders d on d.id=f.folder_id where files_fts match ?" + where.replace("f.drive", "d.drive") + " order by rank limit ?", [fts_query(q)] + args + [a.n]).fetchall()
        for p, s, m, r in rows: print("%s  %9s  %s  [%s]" % (m, human(s), p, r))
        print(len(rows), "files"); return
    lex = [r[0] for r in c.execute("select f.id from folders_fts join folders f on f.id=folders_fts.rowid where folders_fts match ?" + where + " order by rank limit 200", [fts_query(q)] + args)]
    lexn = []
    nterms = [w for w in re.split(r'[^\w]+', q) if len(w) > 2]
    if nterms:
        nq = 'name: (' + ' OR '.join('"%s"*' % w for w in nterms) + ')'
        try: lexn = [r[0] for r in c.execute('select f.id from folders_fts join folders f on f.id=folders_fts.rowid where folders_fts match ?' + where + ' order by f.depth asc, rank limit 80', [nq] + args)]
        except Exception: lexn = []
    sem = []
    try:
        M = np.load(os.path.join(HERE, "pc_vectors.npy"), mmap_mode="r"); ids = np.load(os.path.join(HERE, "pc_vector_ids.npy")); idf = np.load(os.path.join(HERE, "pc_dim_idf.npy"))
        v = np.zeros(DIM, dtype=np.float32)
        for t, n in collections.Counter(toks(q)).items():
            h = zlib.crc32(t.encode()); v[h % DIM] += (1 if (h >> 16) & 1 else -1) * (1 + math.log(n))
        v = v * idf; nv = np.linalg.norm(v)
        if nv: v /= nv; sc = np.asarray(M, dtype=np.float32) @ v; order = np.argsort(-sc)[:60]; sem = [int(ids[i]) for i in order if sc[i] >= 0.30]
    except Exception: pass
    score = collections.defaultdict(float)
    for rank, i in enumerate(lex): score[i] += 1.0 / (10 + rank)
    for rank, i in enumerate(sem): score[i] += 0.3 / (10 + rank)
    for rank, i in enumerate(lexn): score[i] += 1.5 / (10 + rank)
    if score:   # prefer shallow folders whose own name matches; demote noise folders (node_modules, .git, caches)
        qt = [t for t in toks(q) if len(t) > 2]
        meta = {r[0]: r[1:] for r in c.execute("select id, depth, name, path from folders where id in (%s)" % ",".join("?" * len(score)), list(score)).fetchall()}
        noise = re.compile(r"\\(node_modules|\.git|__pycache__|\.cache|site-packages|\.tanstack|\.pnpm-store|intermediate|derivedatacache)(\\|$)", re.I)
        for i in score:
            dep, name, path = meta.get(i, (6, "", ""))
            score[i] *= 1 + 3.0 / (1 + dep)
            nt = toks(name)
            hits = sum(1 for t in qt if any(x == t or x.startswith(t) or t.startswith(x) for x in nt))
            if qt: score[i] *= 1 + 2.0 * hits / len(qt)
            if noise.search(path): score[i] *= 0.15
    top = sorted(score, key=lambda i: -score[i])
    shown = 0
    for fid in top:
        r = c.execute("select path, role, n_files_total, bytes_total, newest, top_kinds, drive from folders f where id=?" + where, [fid] + args).fetchone()
        if not r: continue
        print("%s\n     %s | %s files, %s | newest %s | %s%s" % (r[0], r[1], r[2] if r[2] >= 0 else "?", human(r[3]), r[4], r[5], "   <- word match" if fid in lex else "   <- meaning match"))
        shown += 1
        if shown >= a.n: break
    print(shown, "folders (words + meaning). Add --files to search single files, --drive F, --role project.")

main()
