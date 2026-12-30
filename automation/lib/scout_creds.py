"""
scout_creds.py - fetch a credential from Devolutions Server at run time.

Scripts call get_credential("<entry name>") and get (username, password) back.
Nothing is cached on disk and nothing is printed.

Configuration file (default /etc/scout/dvls.json, override with SCOUT_DVLS_CONFIG):

    {
      "url": "https://dvls.example.internal",
      "app_key": "<application identity ID>",
      "app_secret": "<application identity secret>",
      "vault_id": "<ID of the vault that holds SCOUT's entries>",
      "ca_bundle": "/etc/ssl/certs/ca-certificates.crt"
    }

The file must be owned by the scoutcred user and readable only by it (mode 600).
This module refuses to run if anyone else can read it.

REST calls used (Devolutions Server /api/v1):
    POST /login                      {"appKey", "appSecret"} -> {"tokenId"}
    GET  /vault/{vaultId}/entry?name=<text>   (list, no passwords)
    GET  /vault/{vaultId}/entry/{id}          (data.username, data.password)
    POST /logout
Every password read is recorded in the entry's logs in Devolutions Server.
Check these against the API documentation built into your server
(Help & tools > Apps and companion tools > API documentation).
"""

import json
import os
import stat

import requests

CONFIG_PATH = os.environ.get("SCOUT_DVLS_CONFIG", "/etc/scout/dvls.json")
TIMEOUT = 15  # seconds


class CredentialError(RuntimeError):
    """Raised with a message that names the entry, never a secret."""


def _load_config() -> dict:
    try:
        st = os.stat(CONFIG_PATH)
    except FileNotFoundError:
        raise CredentialError(f"vault config not found: {CONFIG_PATH}")
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise CredentialError(
            f"{CONFIG_PATH} is readable by group or others; run: chmod 600 {CONFIG_PATH}"
        )
    with open(CONFIG_PATH) as fh:
        cfg = json.load(fh)
    for key in ("url", "app_key", "app_secret", "vault_id"):
        if not cfg.get(key):
            raise CredentialError(f"{CONFIG_PATH} is missing '{key}'")
    return cfg


def _items(payload):
    """Accept either a bare list or a {"data": [...]} wrapper."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "entries", "items"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def get_credential(entry_name: str) -> tuple[str, str]:
    """Return (username, password) for the entry with exactly this name."""
    cfg = _load_config()
    base = cfg["url"].rstrip("/") + "/api/v1"
    session = requests.Session()
    session.verify = cfg.get("ca_bundle", True)  # never disable TLS verification

    resp = session.post(
        f"{base}/login",
        json={"appKey": cfg["app_key"], "appSecret": cfg["app_secret"]},
        timeout=TIMEOUT,
    )
    if resp.status_code != 200:
        raise CredentialError(f"vault login failed (HTTP {resp.status_code})")
    session.headers["tokenId"] = resp.json()["tokenId"]

    try:
        vault = cfg["vault_id"]
        resp = session.get(f"{base}/vault/{vault}/entry", params={"name": entry_name}, timeout=TIMEOUT)
        resp.raise_for_status()
        # The name filter matches substrings, so insist on an exact match.
        matches = [e for e in _items(resp.json()) if e.get("name") == entry_name]
        if len(matches) != 1:
            raise CredentialError(
                f"expected exactly one vault entry named '{entry_name}', found {len(matches)}"
            )

        resp = session.get(f"{base}/vault/{vault}/entry/{matches[0]['id']}", timeout=TIMEOUT)
        resp.raise_for_status()
        entry = resp.json()
        data = entry.get("data", entry) if isinstance(entry, dict) else {}
        username, password = data.get("username"), data.get("password")
        if not password:
            raise CredentialError(f"vault entry '{entry_name}' has no password field")
        return username or "", password
    except requests.RequestException as exc:
        raise CredentialError(f"vault request failed for '{entry_name}': {type(exc).__name__}")
    finally:
        try:
            session.post(f"{base}/logout", timeout=TIMEOUT)
        except requests.RequestException:
            pass
