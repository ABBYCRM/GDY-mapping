
## REMOTE SERVER ({{SERVER_NAME}})

> Owner rule. Obey in every AI/agent session.

**Trigger phrases.** "save it to the server", "deploy to the server", "run it on the server" mean the machine **{{SERVER_NAME}}**: a private, always-on test server. Do not create a paid cloud machine for this.

**Connect**
- `ssh {{USER}}@{{VPN_ADDRESS}}` (key only, no password). The key path lives in an environment variable; never print or copy the key.

**Where things go (HARD RULE: never the system disk)**
```
{{DATA_ROOT}}/
  apps/     app code/projects
  data/     databases, uploads, volumes, app state
  docker/   Docker data-root
  backups/  backups
  tmp/      scratch/build temp
```
- Before writing anything big, check the data disk is mounted. If it is not, STOP and tell the owner; never fall back to the system disk.
- Never delete anything on the server without the owner's approval.

**Network / exposure**
- Private only. Bind apps to 127.0.0.1 or the VPN address, never 0.0.0.0. No public tunnels, no open router ports.
- Do not open the firewall to the internet and do not re-enable SSH password login.
