"""Load map_config.json (next to pcfind.py). Every tool works without it: the defaults below are used."""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULTS = {
    "owner": "the owner",
    "master_name": "master",
    "map_dir": HERE,
    "rules_file": "~/AgentRules/AGENTS.md",
    # folder names that are never listed (not even their existence below the top)
    "deny_dirs": [],
    # a path containing one of these words gets the role "AGENT STORE / do not move"
    "agent_store_markers": ["agent memory", "agent-memory", "agent-brain", "agent brain"],
    # a path containing one of these words gets the role "OFFLOAD TARGET / do not move"
    "offload_markers": [],
    "machines": [],      # rows: [name, what, addresses, how to reach, notes]
    "drives": [],        # rows: [drive, label, type, what is on it / rules]
    "where": [],         # rows: [if you need, look here, then search with]
    "rules": [],         # extra bullet lines for the Rules section
    "ai_tools": {},      # {"FOR-NAME.md": ["Display name", ["bullet", ...]]}
    # roles for folders merged from a Linux/Mac machine: [path prefix or fragment, role]
    "remote_roles": [],
}


def load():
    cfg = dict(DEFAULTS)
    path = os.path.join(HERE, "map_config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            cfg.update(json.load(fh))
    return cfg
