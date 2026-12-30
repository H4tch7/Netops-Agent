#!/usr/bin/env python3
"""
run_show.py - run one read-only "show" command on one or more Cisco devices
(IOS XR, NX-OS, IOS XE) with SCOUT's read-only device account.

Safety: READ-ONLY.

Examples (on the agent host SCOUT runs it through sudo as scoutcred):
  run_show.py --devices pe1-site1 pe2-site1 --command "show bgp summary"
  run_show.py --group site1-leaf --command "show interface counters errors"
  run_show.py --devices leaf3-site1 --command "show interface brief" --raw

Output (JSON on stdout):
  {"command": "...", "results": {"<device>": {"ok": true, "parsed": {...}} | {"ok": true, "raw": "..."} | {"ok": false, "error": "..."}}}

Safety layers:
  1. ISE TACACS+ command authorization (the real control: config is denied there)
  2. This script allows only "show ..." with a small allowlist of pipe filters,
     and blocks redirection and chaining that could write files on a device
  3. Secrets are scrubbed from output before it is printed (and before parsing)
  4. The credential is fetched from Devolutions Server at run time; SCOUT never sees it
"""

import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from scout_creds import CredentialError, get_credential  # noqa: E402

from pyats.topology import loader  # noqa: E402

# ---------------------------------------------------------------- settings
TESTBED_FILE = os.environ.get("SCOUT_TESTBED", "/var/lib/scout/testbed.yaml")
CREDENTIAL_ENTRY = os.environ.get("SCOUT_DEVICE_ENTRY", "scout-device-ro")
MAX_WORKERS = 10            # devices contacted in parallel
MAX_DEVICES = 50            # refuse larger runs unless --all is given explicitly
MAX_OUTPUT_CHARS = 40_000   # per device, so huge outputs don't flood the agent
CONNECT_TIMEOUT = 30        # seconds

# ----------------------------------------------------------- command guard
# Pipe filters that only filter output. Anything else after "|" is refused
# ("| redirect", "| tee", "| append", "| file" can write to flash).
ALLOWED_PIPES = {
    "include", "inc", "in", "i",
    "exclude", "exc", "ex",
    "begin", "beg", "be", "b",
    "section", "sec", "s",
    "count",
    "no-more",
    "json",
}

BLOCKED_PATTERNS = [
    re.compile(r"[;\n\r]"),                    # command chaining / multi-line
    re.compile(r">"),                          # NX-OS "> bootflash:file" redirection
    re.compile(r"^\s*sh(ow)?\s+tech", re.I),   # very large and CPU heavy
]


def validate_command(cmd: str) -> str:
    """Return the cleaned command, or raise ValueError if it isn't allowed."""
    cmd = cmd.strip()
    if not re.match(r"^(show|sh)\s+\S", cmd, re.I):
        raise ValueError("only 'show' commands are allowed")
    for pattern in BLOCKED_PATTERNS:
        if pattern.search(cmd):
            raise ValueError(f"command blocked by rule: {pattern.pattern}")
    for segment in cmd.split("|")[1:]:
        words = segment.strip().split()
        if not words or words[0].lower() not in ALLOWED_PIPES:
            raise ValueError(f"pipe filter not allowed: '| {segment.strip()}'")
    return cmd


# ---------------------------------------------------------- secret scrubbing
# Over-scrubbing is fine; leaking a secret into the agent's context is not.
SECRET_RE = re.compile(
    r"(?im)\b("
    r"password|secret|key-string|key|community|pre-shared-key|"
    r"authentication-key|md5|sha1|psk"
    r")\b"
    r"(\s+(?:0|5|6|7|8|9|encrypted|clear|hidden|cipher))?"
    r"\s+\S+"
)


def scrub(text: str) -> str:
    return SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2) or ''} <removed>", text)


# --------------------------------------------------------------- execution
def connect(device):
    kwargs = dict(
        log_stdout=False,
        learn_hostname=True,
        # Unicon normally sends a few config commands on login (e.g. "no logging
        # console"). The read-only account can't, so skip them.
        init_config_commands=[],
        connection_timeout=CONNECT_TIMEOUT,
    )
    if getattr(device, "os", None) == "generic":
        # Let pyATS run "show version" and pick the right OS plugin.
        try:
            device.connect(learn_os=True, **kwargs)
            return
        except TypeError:
            pass  # older pyATS without learn_os support
    device.connect(**kwargs)


def run_on_device(device, cmd: str, raw_only: bool) -> dict:
    try:
        connect(device)
        output = scrub(device.execute(cmd))

        result = {"ok": True}
        if not raw_only:
            try:
                result["parsed"] = device.parse(cmd, output=output)
                return result
            except Exception:
                result["note"] = "no parser for this command; raw output"

        if len(output) > MAX_OUTPUT_CHARS:
            result["truncated"] = True
            output = output[:MAX_OUTPUT_CHARS]
        result["raw"] = output
        return result

    except Exception as exc:  # report per device, keep going on the others
        return {"ok": False, "error": scrub(str(exc))[:500]}
    finally:
        try:
            device.disconnect()
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description="Run a read-only show command.")
    target = ap.add_mutually_exclusive_group(required=True)
    target.add_argument("--devices", nargs="+", help="device names from the testbed")
    target.add_argument("--group", help="testbed group, e.g. a site or role")
    target.add_argument("--all", action="store_true", help="every device in the testbed")
    ap.add_argument("--command", required=True, help='e.g. "show bgp summary"')
    ap.add_argument("--raw", action="store_true", help="skip Genie parsing")
    args = ap.parse_args()

    try:
        cmd = validate_command(args.command)
    except ValueError as exc:
        print(json.dumps({"error": str(exc), "command": args.command}))
        return 2

    testbed = loader.load(TESTBED_FILE)

    if args.all:
        names = list(testbed.devices)
    elif args.group:
        names = [n for n, d in testbed.devices.items()
                 if args.group in ((getattr(d, "custom", None) or {}).get("groups") or [])]
        if not names:
            print(json.dumps({"error": f"no devices in group '{args.group}'"}))
            return 2
    else:
        names = args.devices

    if len(names) > MAX_DEVICES and not args.all:
        print(json.dumps({"error": f"{len(names)} devices requested; limit is {MAX_DEVICES} without --all"}))
        return 2

    try:
        username, password = get_credential(CREDENTIAL_ENTRY)
    except CredentialError as exc:
        print(json.dumps({"error": f"credential: {exc}"}))
        return 2

    # Same read-only credential for every device, held in memory only.
    for dev in testbed.devices.values():
        dev.credentials["default"] = {"username": username, "password": password}

    unknown = [n for n in names if n not in testbed.devices]
    results = {n: {"ok": False, "error": "not in testbed"} for n in unknown}

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(run_on_device, testbed.devices[n], cmd, args.raw): n
            for n in names if n in testbed.devices
        }
        for fut in as_completed(futures):
            results[futures[fut]] = fut.result()

    print(json.dumps({"command": cmd, "results": results}, indent=2, default=str))
    return 0 if all(r.get("ok") for r in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
