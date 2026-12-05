
## Shared memory and maps: check these first (saves tokens and time)
Before searching disks, listing folders or re-reading a project to learn where things are:
1. Shared memory (ICM, one database for every AI on this machine): `icm.exe recall "what you need"`. After you solve an error, make a decision or learn a preference, save it: `icm.exe store -t <topic> -c "the fact" -i high -k "keywords"`. In PowerShell always type `icm.exe` (plain `icm` is a different command); on Linux and macOS type `icm`. Never store secrets, keys or passwords.
2. Repo map (every code repo and its folder tree): `{{MAP_DIR}}/REPO-MAP.md`, one tree per repo in `{{MAP_DIR}}/REPO-MAP/`.
3. PC map (every drive, folder and machine): `{{MAP_DIR}}/PC-MAP.md`, search with `py "{{MAP_DIR}}/pcfind.py" "words"` (add `--files` for single files).
Only crawl a drive if all three have no answer, and say what you searched.
