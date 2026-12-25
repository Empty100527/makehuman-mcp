# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.2.x | yes |
| < 0.2 | no |

## Trust model

`makehuman-mcp` is a **local desktop automation tool**. It is designed for a
single user on a trusted Windows machine:

- The MakeHuman plugin (`9_ai_mcp`) listens on `127.0.0.1:12346` over plain TCP
  **without authentication or TLS**. Any local process or user that can reach
  the port can drive MakeHuman, read screenshots, load/save models and export
  files.
- The `mh_run_python` tool executes arbitrary Python inside the MakeHuman
  process, with the same permissions as MakeHuman itself.
- The installer modifies files inside the MakeHuman installation directory:
  it copies `9_ai_mcp/` into `makehuman/plugins/` and patches
  `makehuman/lib/glmodule.py` (creating `glmodule.py.bak-ai-mcp` once before the
  first modification).
- MakeHuman's user-data directory contains saved models, exports, logs and
  `ai_mcp.cfg`; treat it as user data.

Recommendations:

- Keep `host` set to `127.0.0.1`. Do not expose the bridge port through port
  forwarding, tunnels, reverse proxies or a firewall rule on shared or
  untrusted networks.
- Only connect MCP clients you trust to this server.
- Run the installer with the least privileges that still allow writing to the
  MakeHuman install directory (e.g. an Administrator terminal only for that
  step).

## Reporting a vulnerability

Please report security issues **privately** using GitHub's
[Report a vulnerability](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
feature (Security → Advisories → Report a vulnerability) on
[Empty100527/makehuman-mcp](https://github.com/Empty100527/makehuman-mcp).

Please include:

- affected version and environment (Windows / MakeHuman / Blender versions),
- a description of the issue and its impact,
- minimal reproduction steps or proof of concept, if available.

We will acknowledge reports as soon as possible and coordinate a fix and
disclosure. Please do not open a public issue for security reports.
