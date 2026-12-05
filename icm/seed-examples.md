# Starter facts for ICM (examples: replace the paths with yours)

Run these once after installing, so the memory is useful on day one. Never store secrets, keys or passwords.

```
icm.exe store -t pc-map -i critical -k "pc-map,find,search,where" -c "Before searching any disk, read D:\AGENT-MEMORY\PC-MAP\PC-MAP.md and search with: py D:\AGENT-MEMORY\PC-MAP\pcfind.py \"words\" (add --files for single files). Crawling drives is slow and wastes tokens."
icm.exe store -t pc-map -i critical -k "repo,repos,folder structure,tree" -c "Every code repo and its folder tree is in D:\AGENT-MEMORY\PC-MAP\REPO-MAP.md, one tree file per repo in REPO-MAP\. Open that instead of listing folders."
icm.exe store -t preferences -i critical -k "reply format,style" -c "Answer first, then short topic blocks. Do the technical work yourself; ask only product decisions or destructive-action approvals."
icm.exe store -t preferences -i high -k "scope,changes" -c "Do only what was asked. No extra fixes or commits beyond the request."
```

Good topics: `pc-map`, `preferences`, `errors-resolved`, `decisions-<project>`, `context-<project>`, `context-machines`.

Copy the memory to another machine:

```
icm.exe export -o snapshot.jsonl          # on the source
icm import --from-export snapshot.jsonl   # on the target
```
