# Site: <SITE CODE> — <City / facility name>

> Copy this file into `environment/discovery/docs/sites/<site-code>.md` and fill it in.
> Do not put credentials, keys or secrets in any doc. Keep internal details out of public repos.

## Overview

| Field | Value |
|---|---|
| Site code | |
| Role | (e.g. primary DC, edge POP) |
| Fabric type | (e.g. BGP-EVPN VXLAN spine/leaf, legacy L2) |
| Underlay | (e.g. OSPF / IS-IS / eBGP) |
| Overlay ASN(s) | |
| Change window | |
| Escalation contact | (team or on-call rotation, not personal phone numbers) |

## Devices by role

| Role | Hostname pattern | Platform | Notes |
|---|---|---|---|
| Spine | | NX-OS | |
| Leaf / border leaf | | NX-OS | vPC pairs: |
| Edge / PE | | IOS XR | |
| Access / OOB | | IOS XE | |
| Firewall | | FortiOS | (out of SCOUT scope for now) |

## Key links and redundancy

- Uplinks / transit:
- vPC peer links:
- Out-of-band management:

## Known quirks

- 
