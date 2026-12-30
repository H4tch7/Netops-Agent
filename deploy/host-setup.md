# SCOUT agent host setup

How to build the host SCOUT runs on. Everything here is done once by an administrator. SCOUT itself never installs software or changes this setup.

## Design in one picture

```
Engineer ──ssh──► agent host
                    │
                    ├─ user "scout"      runs Claude Code in /opt/scout
                    │     can only run:  sudo -n -u scoutcred /opt/scout/automation/scripts/run_show.py ...
                    │     cannot read:   /etc/scout/ (vault config), credential files
                    │
                    └─ user "scoutcred"  owns /etc/scout/dvls.json (mode 600) and /var/lib/scout/
                          run_show.py ─► Devolutions Server (fetch device credential) ─► pyATS SSH to devices
```

Four layers keep credentials and changes out of reach:

1. **ISE**: the device account `svc-scout` has a read-only TACACS+ command set. Even a leaked credential can't change config.
2. **OS users**: Claude Code runs as `scout`; credentials belong to `scoutcred`. Linux file permissions block access whatever the model tries.
3. **sudoers**: `scout` can run only the exact scripts listed in `deploy/sudoers-scout`, as `scoutcred`.
4. **Managed settings**: `deploy/managed-settings.json` limits Claude Code to those scripts, the approved MCP servers and a few files, and nothing else.

## 1. Accounts and access outside the host

| Where | What | Access |
|---|---|---|
| Cisco ISE | TACACS+ user `svc-scout` | Command set: `show *`, `terminal length`, `terminal width`, `ping`, `traceroute` only. Command accounting on. |
| Devices | Management ACLs | Allow `svc-scout` logins only from the agent host IP |
| Devolutions Server | Vault `SCOUT` | Entries: `scout-device-ro` (svc-scout), `scout-device42`, `scout-logicmonitor` |
| Devolutions Server | Application identity `scout-agent` | Role with **read-only access to the SCOUT vault only** |
| Device42 | API user | Read-only |
| LogicMonitor | API token | Read-only role |
| Kentik | Engineers sign in with OAuth from Claude Code (`/mcp`) | Member role |

## 2. Build the host (Debian 12)

```bash
# Patching from day one
apt install -y unattended-upgrades python3-venv git sudo
dpkg-reconfigure -plow unattended-upgrades

# Users: scout runs the agent, scoutcred holds credentials
useradd --system --create-home --shell /bin/bash scout
useradd --system --create-home --shell /usr/sbin/nologin scoutcred

# Code: root-owned, read-only to everyone else
git clone <private repo URL> /opt/scout
chown -R root:root /opt/scout && chmod -R go-w /opt/scout
# The two files SCOUT is allowed to update
cp /opt/scout/environment/artifacts.md.template /opt/scout/environment/artifacts.md
cp /opt/scout/automation/artifacts.md.template  /opt/scout/automation/artifacts.md
chown scout /opt/scout/environment/artifacts.md /opt/scout/automation/artifacts.md

# Python environment (all dependencies installed here, by an administrator)
python3 -m venv /opt/scout/venv
/opt/scout/venv/bin/pip install "pyats[full]" requests pyyaml lm-mcp
chown -R root:root /opt/scout/venv

# Vault config: readable only by scoutcred
install -d -m 700 -o scoutcred /etc/scout
install -m 600 -o scoutcred /opt/scout/deploy/dvls.json.example /etc/scout/dvls.json
#   then edit /etc/scout/dvls.json with the real application identity (as root)

# Testbed directory
install -d -m 755 -o scoutcred /var/lib/scout

# sudo rules
visudo -cf /opt/scout/deploy/sudoers-scout && install -m 440 /opt/scout/deploy/sudoers-scout /etc/sudoers.d/scout

# Claude Code policy (root-owned, overrides every user and project setting)
install -d /etc/claude-code
install -m 644 /opt/scout/deploy/managed-settings.json /etc/claude-code/managed-settings.json

# MCP servers for the scout user
install -m 644 /opt/scout/.mcp.json.example /opt/scout/.mcp.json   # then edit LM_PORTAL (and sudoers to match)
```

Install Claude Code for the `scout` user following Anthropic's instructions, and sign it in to your organization's account (or configure your cloud provider). Then check, as `scout`, inside Claude Code:

- `/status` shows the managed settings file in effect
- `claude doctor` reports nothing dropped

## 3. Testbed from Device42

Edit `deploy/d42_testbed.sql` for your Device42 data, then:

```bash
sudo -u scoutcred /opt/scout/automation/scripts/d42_testbed.py --dry-run   # review
sudo -u scoutcred /opt/scout/automation/scripts/d42_testbed.py             # write
```

Run it nightly with the systemd units in `deploy/systemd/`:

```bash
install -m 644 /opt/scout/deploy/systemd/scout-testbed.* /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now scout-testbed.timer
```

## 4. Network egress (ufw)

Allow outbound only to what SCOUT needs, for example:

- Devices' management IPs on TCP 22
- Devolutions Server, Device42, LogicMonitor, Kentik APIs on TCP 443
- The Claude model endpoint (or your corporate proxy) on TCP 443
- DNS and NTP

Allow inbound SSH only from the NOC's admin networks.

## 5. Smoke test

```bash
# As scout:
sudo -n -u scoutcred /opt/scout/automation/scripts/run_show.py --devices <lab device> --command "show version"
sudo -n -u scoutcred /opt/scout/automation/scripts/run_show.py --devices <lab device> --command "conf t"      # must be refused
cat /etc/scout/dvls.json                                                                                    # must fail: permission denied
```

On a device, try `configure terminal` as `svc-scout` by hand. ISE must deny it.

## Adding a new tool later

1. Add the script to `automation/scripts/` through a reviewed merge request.
2. Add it to `deploy/sudoers-scout` and to the `allow` list in `deploy/managed-settings.json`.
3. Redeploy both files. Until then, SCOUT can read the script but cannot run it.
