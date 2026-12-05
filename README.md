# GDY mapping

**Stop paying your AI agents to search your disk.**

Every new session, an AI coding agent starts from zero. It lists folders, greps drives and re-reads projects just to learn where things are, and it forgets all of it when the session ends. If you run more than one agent, each of them does it again.

GDY mapping gives every agent on your computer the same three things: a map of the machine, a map of your code, and a memory they all share. They look things up instead of hunting, and what one agent learns, the next one already knows.

![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Platform: Windows first](https://img.shields.io/badge/platform-Windows%20first-blue) ![Runs: 100% local](https://img.shields.io/badge/runs-100%25%20local-black)

## What an agent does differently

```mermaid
flowchart LR
    Q[Agent needs to find something] --> A{1. Shared memory}
    A -- knows it --> D[Go straight to it]
    A -- no --> B{2. Repo map}
    B -- it's a code project --> D
    B -- no --> C{3. PC map search}
    C -- found --> D
    C -- no --> E[Only now: search the disk,<br>and say what was searched]
    D --> S[Solved something?<br>Save one line to shared memory]
```

One rulebook tells every agent to follow that order. That is the whole idea.

## What you get

| | Part | What it does |
|---|---|---|
| 🗺️ | **PC map** | Indexes every drive, folder and file **name** on your machine and gives agents a search command. It never opens a file. |
| 🗂️ | **Repo map** | One short table of every code repo you have, plus a folder tree for each: path, branch, last commit, languages, files to read first. |
| 🧠 | **Shared memory** | [ICM](https://github.com/rtk-ai/icm), set up as one small local database that all your agents save facts to and recall from. |
| 📜 | **One rulebook** | A single `AGENTS.md` for every agent: prove your work, never delete without a yes, keep secrets out, check the maps first. |
| 📁 | **Folder structure** | A ready-made layout for what agents know (AGENT-MEMORY) and what agents run (AGENT-BRAIN). |

Each part works on its own. Together they are the full setup.

## Why it is safe to point at your whole computer

- **Names only.** The crawler records names, sizes and dates. It never reads file contents.
- **Secrets stay invisible.** Files named like secrets (`.env`, `*token*`, `*.pem`, `id_*` and more) are left out. A folder named `secrets`, `credentials`, `.ssh` and the like appears only as a "never open" marker, with nothing inside it listed.
- **You choose what is off limits.** Name a folder in `deny_dirs` and it is skipped completely.
- **Nothing leaves the machine.** No server, no account, no API key. The shared memory is one local file.
- **Quiet memory.** The included settings turn off the 2 GB embedding-model download, automatic capture of tool output, and background AI calls. Agents store facts on purpose and are told never to store secrets.
- **Your rules files are never rewritten.** The wiring script only appends, and saves a backup beside each file first.
- **Verified downloads.** The ICM installers check the release against its own `checksums.txt` before installing anything.

## Quick start (Windows)

You need Python 3 with `numpy`, and Git.

```powershell
git clone https://github.com/ABBYCRM/GDY-mapping.git
cd GDY-mapping
```

**1. Create the folder structure**

```powershell
powershell -ExecutionPolicy Bypass -File structure\setup-structure.ps1 -Root D:\ -Agents claude,codex
```

**2. Install the rulebook**

Run `rules\install.bat`. For AI apps that only have an instructions box, paste in `rules\BOOTSTRAP.txt`.

**3. Build the maps**

Copy the `pc-map` folder to `D:\AGENT-MEMORY\PC-MAP`, copy `map_config.example.json` to `map_config.json` and fill in your drives and machines. Then:

```powershell
D:\AGENT-MEMORY\PC-MAP\refresh-pc-map.cmd C:\ D:\
```

This builds the PC map and the repo map in one go.

**4. Install the shared memory**

```powershell
powershell -ExecutionPolicy Bypass -File icm\install-windows.ps1
```

Then save the starter facts from `icm\seed-examples.md` (replace the example paths with yours).

**5. Tell your agents**

```powershell
powershell -ExecutionPolicy Bypass -File rules\wire-rules.ps1 -MapDir "D:\AGENT-MEMORY\PC-MAP" -Files "$HOME\AgentRules\AGENTS.md","$HOME\.codex\AGENTS.md"
```

List every rules file your AI tools read. Start a new agent session and it will check memory and maps before it searches.

## Try it

```powershell
py D:\AGENT-MEMORY\PC-MAP\pcfind.py "invoice template"           # folders, by words and meaning
py D:\AGENT-MEMORY\PC-MAP\pcfind.py "holiday" --files            # single files
py D:\AGENT-MEMORY\PC-MAP\pcfind.py --tree D:\Projects           # what is inside a folder

icm.exe store -t errors-resolved -i high -k "build,cache" -c "Build failed until the cache folder was cleared"
icm.exe recall "build failed"
```

In PowerShell always type `icm.exe`: plain `icm` is a built-in PowerShell command.

## Linux and macOS

The shared memory and the rulebook work on Linux:

```sh
sh icm/install-linux.sh [APP_DIR] [DATA_DIR]
```

Then append `rules/snippets/shared-memory-and-maps.md` to that machine's rules files. To include a Linux or Mac machine in the PC map, see the header of `pc-map/tools/pc_merge_slave.py`. For a private always-on server, `rules/snippets/remote-server-template.md` is a ready rules section.

Move the memory between machines with `icm export -o snapshot.jsonl` and `icm import --from-export snapshot.jsonl`.

## What is in the repo

```
rules/       AGENTS.md rulebook, agentctl.py (checkpoints with real hashes), installer, wiring script, snippets
pc-map/      pcfind.py search, refresh script, example settings, tools/ (crawler, scrubber, search tables, docs, repo map)
icm/         Windows and Linux installers, settings, starter facts
structure/   AGENT-MEMORY and AGENT-BRAIN skeleton and the script that creates it
```

Nothing here describes a real computer. Your index, generated maps and `map_config.json` are git-ignored, so they cannot be committed by accident.

## Honest limits

- The PC-map crawler runs on Windows only. Other machines are merged in from a file listing.
- The maps are snapshots. A folder or repo created after the last refresh is not in them until you refresh.
- With the included settings, memory recall matches keywords, so agents should ask with words close to what was saved.
- An agent follows the rulebook only if its tool actually loads it. Check each AI tool reads the file you wired.
- Tested end to end on a small sample folder. The ICM installer scripts mirror a manual install that worked, but have had little use beyond that.
- ICM is a separate project (Apache-2.0, beta). `icm uninstall` reverses what its `init` wrote.

## Licence

MIT. See `LICENSE`.
