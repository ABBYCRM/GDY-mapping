"""Add full-text search (FTS5) and folder vectors (hashed TF-IDF, numpy) to the PC-MAP database.
Usage: py pc_vectors.py <pc_index.sqlite>  -> writes folders_fts, files_fts and pc_vectors.npy / pc_vector_ids.npy / pc_dim_idf.npy next to the DB."""
import sqlite3, sys, os, re, zlib, math, collections
import numpy as np

DB = sys.argv[1]; DIM = 512
HERE = os.path.dirname(os.path.abspath(DB))

def tokens(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return [t for t in re.split(r"[^A-Za-z0-9]+", text.lower()) if len(t) > 1 and not t.isdigit() or t.isdigit() and len(t) == 4]

def hv(toks):
    v = np.zeros(DIM, dtype=np.float32)
    for t, n in collections.Counter(toks).items():
        h = zlib.crc32(t.encode()); v[h % DIM] += (1 if (h >> 16) & 1 else -1) * (1 + math.log(n))
    return v

def main():
    c = sqlite3.connect(DB)
    c.executescript("drop table if exists folders_fts; drop table if exists files_fts;")
    c.execute("create virtual table folders_fts using fts5(path, name, role, kinds, samples)")
    c.execute("create virtual table files_fts using fts5(name, path)")
    samples = collections.defaultdict(list)
    for fid, name in c.execute("select folder_id, name from files"):
        s = samples[fid]
        if len(s) < 40: s.append(name)
    rows = c.execute("select id, path, name, role, top_kinds, depth, n_files_total from folders").fetchall()
    ids, vecs, texts = [], [], []
    for fid, path, name, role, kinds, depth, ntot in rows:
        smp = " ".join(samples.get(fid, []))
        c.execute("insert into folders_fts(rowid, path, name, role, kinds, samples) values(?,?,?,?,?,?)", (fid, path, name, role or "", kinds or "", smp))
        if (ntot or 0) != 0 or depth <= 3:
            toks = tokens(path) * 2 + tokens(name) * 3 + tokens(role or "") + tokens(kinds or "") + tokens(smp)
            if toks: ids.append(fid); texts.append(toks)
    c.execute("insert into files_fts(rowid, name, path) select id, name, path from files")
    c.commit()
    M = np.stack([hv(t) for t in texts]) if texts else np.zeros((0, DIM), dtype=np.float32)
    df = (M != 0).sum(axis=0).astype(np.float32)
    idf = np.log((1 + len(ids)) / (1 + df)) + 1.0
    M = M * idf
    n = np.linalg.norm(M, axis=1, keepdims=True); n[n == 0] = 1
    np.save(os.path.join(HERE, "pc_vectors.npy"), (M / n).astype(np.float16))
    np.save(os.path.join(HERE, "pc_vector_ids.npy"), np.array(ids, dtype=np.int64))
    np.save(os.path.join(HERE, "pc_dim_idf.npy"), idf.astype(np.float32))
    print("folders in FTS:", len(rows), "| vectors:", len(ids), "x", DIM, "| files in FTS:", c.execute("select count(*) from files").fetchone()[0])

main()
