# AGENT BRAIN

The runtime side: what agents run and the state they keep while working. AGENT-MEMORY is what they know; AGENT-BRAIN is what they do.

| Area | What |
| --- | --- |
| `INBOX/` | Tasks waiting for an agent. One file per task. |
| `scripts/` | Schedulers, watchers and sync scripts. |
| `state/` | Machine-written state (locks, cursors, last-run stamps). Do not edit by hand. |
| `reports/` | Finished-work reports, dated, one per task. |
| `Tools/` | Portable tools the agents call. |

Handoffs between agents are files named `HANDOFF-<date>-<topic>.md` at the top of this folder: what was done, what is proven, what is next.

Do not move or rename this folder: scheduled tasks and shortcuts point into it.
