#!/usr/bin/env python3
"""
d42_testbed.py - build the pyATS testbed for run_show.py from Device42.

Safety: READ-ONLY to Device42. Writes one local file (the testbed).
Run by an administrator or a systemd timer as the scoutcred user, not by SCOUT.

    d42_testbed.py --dry-run            # print the testbed, write nothing
    d42_testbed.py                      # write /var/lib/scout/testbed.yaml

How it works:
  1. Fetches the Device42 API account from Devolutions Server (entry "scout-device42").
  2. Runs a DOQL query (deploy/d42_testbed.sql) through Device42's
     /services/data/v1.0/query/ endpoint. The query must return the columns:
        name, mgmt_ip, os_name        (required)
        site, role                    (optional; become testbed groups)
     Adjust the SQL to your Device42 data: which devices count as "managed
     network devices", and where the management IP is recorded.
  3. Maps os_name to a pyATS OS (iosxr / nxos / iosxe). Anything unknown becomes
     "generic", and run_show.py learns the real OS with "show version" at connect.
  4. Writes the testbed with NO credentials in it. run_show.py adds the
     credential in memory at run time.
"""

import argparse
import csv
import io
import ipaddress
import json
import os
import sys
import tempfile

import requests
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from scout_creds import CredentialError, get_credential  # noqa: E402

D42_URL = os.environ.get("SCOUT_D42_URL", "https://device42.example.internal")
D42_ENTRY = os.environ.get("SCOUT_D42_ENTRY", "scout-device42")
D42_CA = os.environ.get("SCOUT_D42_CA", "/etc/ssl/certs/ca-certificates.crt")
SQL_FILE = os.environ.get(
    "SCOUT_D42_SQL",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "deploy", "d42_testbed.sql"),
)
OUTPUT = os.environ.get("SCOUT_TESTBED", "/var/lib/scout/testbed.yaml")


def map_os(os_name: str) -> str:
    s = (os_name or "").lower().replace("-", " ").replace("_", " ")
    if "xr" in s:
        return "iosxr"
    if "nx" in s or "nexus" in s:
        return "nxos"
    if "ios xe" in s or "iosxe" in s:
        return "iosxe"
    return "generic"


def fetch_rows() -> list[dict]:
    user, password = get_credential(D42_ENTRY)
    with open(SQL_FILE) as fh:
        query = fh.read()
    resp = requests.post(
        f"{D42_URL.rstrip('/')}/services/data/v1.0/query/",
        data={"query": query, "output_type": "csv", "header": "yes"},
        auth=(user, password),
        verify=D42_CA,
        timeout=60,
    )
    resp.raise_for_status()
    return list(csv.DictReader(io.StringIO(resp.text)))


def build_testbed(rows: list[dict]) -> tuple[dict, list[str]]:
    devices, problems = {}, []
    for row in rows:
        name = (row.get("name") or "").strip()
        ip = (row.get("mgmt_ip") or "").strip().split("/")[0]
        if not name or not ip:
            problems.append(f"skipped row without name or mgmt_ip: {name or '?'}")
            continue
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            problems.append(f"skipped {name}: invalid mgmt_ip '{ip}'")
            continue
        if name in devices:
            problems.append(f"duplicate device name {name}; kept the first")
            continue
        groups = [g for g in ((row.get("site") or "").strip(), (row.get("role") or "").strip()) if g]
        if len(groups) == 2:
            groups.append(f"{groups[0]}-{groups[1]}")
        devices[name] = {
            "os": map_os(row.get("os_name", "")),
            "type": "router",
            "connections": {"cli": {"protocol": "ssh", "ip": ip}},
            "custom": {"groups": groups},
        }
    return {"testbed": {"name": "scout"}, "devices": devices}, problems


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the pyATS testbed from Device42.")
    ap.add_argument("--dry-run", action="store_true", help="print the testbed; write nothing")
    args = ap.parse_args()

    try:
        rows = fetch_rows()
    except CredentialError as exc:
        print(f"credential: {exc}", file=sys.stderr)
        return 2
    except requests.RequestException as exc:
        print(f"Device42 query failed: {type(exc).__name__}", file=sys.stderr)
        return 2

    testbed, problems = build_testbed(rows)
    text = yaml.safe_dump(testbed, sort_keys=True)

    summary = {
        "devices": len(testbed["devices"]),
        "by_os": {},
        "problems": problems,
    }
    for d in testbed["devices"].values():
        summary["by_os"][d["os"]] = summary["by_os"].get(d["os"], 0) + 1

    if args.dry_run:
        print(text)
        print(json.dumps(summary, indent=2), file=sys.stderr)
        return 0

    # Write atomically so run_show.py never reads a half-written file.
    out_dir = os.path.dirname(OUTPUT) or "."
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".testbed.", suffix=".yaml")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.chmod(tmp, 0o644)  # contains names and IPs, no credentials
    os.replace(tmp, OUTPUT)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
