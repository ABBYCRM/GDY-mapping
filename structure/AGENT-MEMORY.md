# AGENT MEMORY

The shared, local store for every AI agent on this machine. Nothing here calls out: it is a folder, and every tool that reads it reads it from disk.

## What is in here

| Area | What |
| --- | --- |
| `shared/` | Facts and handoffs for all agents. One file each, named `YYYY-MM-DD__topic.md`. |
| `shared/AgentRules/` | A copy of the master rulebook. |
| `<agent-name>/` | Notes that belong to one agent only. |
| `OWNER/` | Material the owner prepared for agents. Read `INDEX.md` there first. |
| `PC-MAP/` | The PC map, the repo map and the `pcfind.py` search tool. |
| `INDEX/` | Search indexes. Rebuildable; never edit by hand. |
| `reference/` | Manuals, specs, datasheets. |
| `sessions/` | Session logs. |
| `skills-library/` | Reusable procedures. |
| `BACKUPS/` | Dated backups. |

Short facts that an agent should recall in one line go into ICM (`icm store ...`), not into a file. Files are for anything longer than a paragraph.

## The deny-list

List here the folders that must never be indexed or read (for example `tax/`, `finances/`). Put the same names in `deny_dirs` in `PC-MAP/map_config.json`. Files whose names look like secrets (`.env`, `*secret*`, `*.pem`, `*.key`, `id_*`) are excluded by the tools automatically.

## Rules that come with this

- Nothing public goes out without the owner's OK. Draft first, then wait.
- Never put a secret in a repo, a commit, a log, a message or ICM.
- Prove it. A fix is done when a real test passed, not when it looks right.
- Write it down. If a fact will matter tomorrow, put it in the store.
- Report only what was observed. Never invent a completed task.
