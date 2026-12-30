# Documentation Discovery

Drop network documentation into this folder and SCOUT will read it during initialization.

## What belongs here

Anything that describes your network:

- Markdown files with device inventory, topology notes, addressing plans
- PDFs of network diagrams or runbooks
- Text exports from Confluence, Notion, or other wikis
- Ansible inventory files and playbooks
- Terraform configurations
- Containerlab or similar topology definitions
- README files from your network automation repos
- Config snapshots or backups

Organize however makes sense to you. SCOUT reads recursively.

Starter templates for a site page and for your naming, description and fabric conventions are in `environment/discovery/templates/`. Copy them here and fill them in.

**Keep this repository private before adding real documentation.** Site docs, hostnames, addressing and standards are internal information.

## What does not belong here

- Credentials of any kind
- Private keys
- Anything you would not commit to version control

SCOUT reads these files as context. If something sensitive is in here, it enters the model's context window. Treat this folder like a public repo even if it is not.

## How SCOUT uses what it finds

During initialization, SCOUT reads the contents of this folder and extracts what it can about:

- Devices and their roles
- Topology and connectivity
- Addressing and autonomous systems
- Naming conventions
- Operational procedures or quirks

SCOUT treats documentation as reference material, not authoritative truth. If live discovery (via MCP or scripts) contradicts what documentation says, SCOUT flags the conflict rather than silently picking one.

If documentation is the only discovery source available, SCOUT uses it but notes in the environment notes that findings are documentation-derived and may not reflect current state.

## Keeping documentation fresh

Documentation goes stale. SCOUT does not refresh your docs for you — it just reads what is here when asked to initialize or refresh. Update this folder when your network changes, or pair it with live discovery sources that stay current on their own.
