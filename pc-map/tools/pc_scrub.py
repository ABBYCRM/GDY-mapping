"""Scrub the PC-MAP database: remove everything inside secret-named folders and any file named like a key/credential file.
Keeps the secret folder itself (role 'SECRETS / never open') so agents know it exists but cannot see inside it. Usage: py pc_scrub.py <db>"""
import sqlite3, sys, re

DB = sys.argv[1]
SECRET_DIR = re.compile(r"(^|[\\/])(ai-keys|secrets?|credentials?|passwords?|private-keys|keys|\.ssh|\.gnupg|\.aws|\.kube)([\\/]|$)", re.I)
SECRET_FILE = re.compile(r"(^\.env($|\.)|\.env$|secret|token|password|passwd|credential|\.pem$|\.key$|\.p12$|\.pfx$|\.ppk$|\.jks$|\.keystore$|^id_(rsa|ed25519|ecdsa|dsa)|auth\.json|login-code|agent-keys|ai-keys|apikey|api[_-]?key|\.kdbx$|wallet|\.netrc$|\.npmrc$|\.pypirc$|\.git-credentials|kubeconfig|ssh_host_)", re.I)

c = sqlite3.connect(DB)
c.create_function("secret_dir", 1, lambda p: 1 if p and SECRET_DIR.search(p) else 0)
c.create_function("secret_file", 1, lambda n: 1 if n and SECRET_FILE.search(n) else 0)
before_f = c.execute("select count(*) from files").fetchone()[0]; before_d = c.execute("select count(*) from folders").fetchone()[0]
# files in secret folders or with secret-looking names
c.execute("delete from files where secret_file(name) = 1 or secret_dir(path) = 1")
# folder rows: keep the secret folder itself, drop everything beneath it
roots = [r[0] for r in c.execute("select path from folders") if SECRET_DIR.search(r[0] + "\\")]
secret_tops = set()
for p in roots:
    m = SECRET_DIR.search(p + "\\")
    if m: secret_tops.add(p[:m.end() - 1 if p.endswith(("\\", "/")) else m.end()].rstrip("\\/"))
removed = 0
for top in sorted(secret_tops, key=len):
    sep = "\\" if "\\" in top else "/"
    removed += c.execute("delete from folders where path like ? escape '!'", (top.replace("!", "!!").replace("%", "!%").replace("_", "!_") + sep + "%",)).rowcount
    c.execute("update folders set role='SECRETS / never open', n_files_direct=0, bytes_direct=0, n_files_total=0, bytes_total=0, top_kinds='', is_project=0 where path=?", (top,))
c.commit()
after_f = c.execute("select count(*) from files").fetchone()[0]; after_d = c.execute("select count(*) from folders").fetchone()[0]
print("files: %d -> %d (removed %d) | folders: %d -> %d (removed %d, secret folders kept as markers: %d)" % (before_f, after_f, before_f - after_f, before_d, after_d, before_d - after_d, len(secret_tops)))
for t in sorted(secret_tops)[:25]: print("  marker:", t)
