# GDY mapping

A setup that lets every AI agent on a computer find things without searching, and remember what the last agent learned. It saves tokens and time.

It has four parts. Each works alone; together they are the whole structure.

| Part | Folder | What it gives the agents |
|---|---|---|
| Rules | `rules/` | One master rulebook every agent reads at session start, plus `agentctl.py` (checkpoints with real hashes). |
| PC map | `pc-map/` | An index of every drive, folder and file NAME (never contents), a search tool, and a decision-tree document. |
| Repo map | `pc-map/tools/repo_map.py` | One short table of every code repo and one folder tree per repo. |
| Shared memory | `icm/` | [ICM](https://github.com/rtk-ai/icm): one small database all agents save facts to and recall from. |
| Folder structure | `structure/` | The AGENT-MEMORY (what agents know) and AGENT-BRAIN (what agents run) skeleton. |

Nothing in this repo describes a real computer. The index, the generated maps and `map_config.json` are in `.gitignore` because they do.

## How an agent uses it

The rulebook tells every agent to check, in this order, before touching the disks:

1. `icm recall "what you need"`: a saved fact, in one line.
2. `REPO-MAP.md`: which repo, where it is, its folder tree.
3. `PC-MAP.md` and `pcfind.py "words"`: anything else on any drive.

After solving an error, making a decision or learning a preference, the agent saves it with `icm store`. The next agent, even a different product, gets it back.

## Set up (Windows; Python 3 with numpy, Git)

1. **Folders**: `powershell -ExecutionPolicy Bypass -File structure\setup-structure.ps1 -Root D:\ -Agents claude,codex`
2. **Rules**: run `rules\install.bat` (installs `rules\AGENTS.md` to `~/AgentRules`). Paste `rules\BOOTSTRAP.txt` into any AI app that has an instructions box.
3. **PC map**: copy `pc-map\` to `D:\AGENT-MEMORY\PC-MAP`, copy `map_config.example.json` to `map_config.json` and fill it in, then run `refresh-pc-map.cmd C:\ D:\`. This also builds the repo map.
4. **Shared memory**: `powershell -ExecutionPolicy Bypass -File icm\install-windows.ps1`, then store the starter facts in `icm\seed-examples.md`.
5. **Wire it in**: `powershell -ExecutionPolicy Bypass -File rules\wire-rules.ps1 -MapDir "D:\AGENT-MEMORY\PC-MAP" -Files "$HOME\AgentRules\AGENTS.md","$HOME\.codex\AGENTS.md"` (list every rules file your AI tools read). It only appends, and keeps a backup beside each file.

Linux server: `sh icm/install-linux.sh [APP_DIR] [DATA_DIR]`, then append `rules/snippets/shared-memory-and-maps.md` to that machine's rules files. To put a Linux machine into the PC map, see the header of `pc-map/tools/pc_merge_slave.py`. `rules/snippets/remote-server-template.md` is a rules section for a private always-on server.

## Safety choices built in

- **Names only.** The crawler never opens a file. Secret-looking file names and everything inside secret-named folders are left out of the index, and `deny_dirs` removes whole folders you name.
- **ICM kept quiet.** `icm/config.toml` turns off the 2 GB embedding model (keyword search only), automatic capture of tool output, and background AI calls. Agents store facts on purpose, and are told never to store secrets.
- **Rules are appended, never rewritten.** `wire-rules.ps1` backs up each file first.
- **ICM downloads are checksum-verified** against the release's own `checksums.txt` before anything is installed.

## Limits

- The PC-map crawler is Windows-only. Linux and macOS machines are merged from a `find` listing.
- Maps are snapshots: a folder or repo created after the last refresh is not in them.
- ICM recall is keyword matching in this configuration, so ask with words close to what was saved.
- ICM is a separate project (Apache-2.0, beta). `icm.exe uninstall` reverses what its `init` wrote.
- No licence file is included yet: the owner has to choose one before sharing this repo.
