# Automation

This folder is where you give SCOUT access to your operational automation — scripts, playbooks, and anything else that executes real work on the network.

## What belongs here

Drop your automation artifacts into `scripts/`. Anything SCOUT can execute:

- Python scripts (netmiko, Napalm, SDK wrappers, API calls)
- Ansible playbooks
- Bash scripts
- Executable HTTP request collections

SCOUT reads what you drop in and learns what each artifact does. Once learned, the artifact becomes part of SCOUT's toolbelt — usable during normal ticket workflows when the task matches.

## How SCOUT learns your automation

When you add a new artifact and tell SCOUT to learn it, SCOUT follows the workflow in `references/learn-automation.md`:

1. Reads the artifact
2. Identifies the type and what dependencies it needs
3. Checks dependencies and reports anything missing (it never installs software)
4. Summarizes what the artifact does, what parameters it takes, what it returns
5. Appends the summary to `artifacts.md` after you confirm

SCOUT does not modify your scripts. It only reads, understands, and catalogs them.

## Safety

Every artifact SCOUT catalogs gets a declared safety classification — read-only or state-changing. Read-only artifacts can run as part of investigation without approval. **SCOUT never runs state-changing artifacts**; it can only mention them in a recommendation for an engineer.

If SCOUT cannot determine whether an artifact is safe, it marks it as state-changing.

The classification is guidance for the model. What actually allows a script to run is the allow list in `deploy/managed-settings.json` on the agent host, plus the `sudoers` rule in `deploy/sudoers-scout`. A new script cannot run until an administrator adds it to both.

## Tools in this repo

| Artifact | Type | Safety |
|---|---|---|
| `scripts/run_show.py` | Python (pyATS) | Read-only: show commands on Cisco IOS XR, NX-OS, IOS XE; parsed JSON; secrets scrubbed |
| `scripts/d42_testbed.py` | Python | Read-only to Device42; writes the local pyATS testbed (run on a timer by an administrator, not by SCOUT) |
| `lib/scout_creds.py` | Python library | Fetches credentials from Devolutions Server at run time; not run directly |
| `bin/mcp-with-secret` | Python wrapper | Starts an MCP server with a token from Devolutions Server; launched by Claude Code, not by SCOUT |

## Keeping artifacts current

If you modify an artifact after SCOUT has learned it, tell SCOUT to relearn it so the catalog stays accurate.
