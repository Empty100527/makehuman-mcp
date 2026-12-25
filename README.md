# makehuman-mcp

[![CI](https://github.com/Empty100527/makehuman-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Empty100527/makehuman-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)](#requirements)

**Let AI agents build 3D characters in MakeHuman Community 1.3 through the Model Context Protocol (MCP).**
Shape face and body with MakeHuman's own modifiers, dress the character, control the camera, look at real viewport screenshots, save `.mhm` models and export OBJ / FBX / GLB — all from an MCP client such as Claude Code, Codex, Cursor or any other stdio MCP host.

<p>
  <img src="examples/quickstart/demo_full_body.png" width="49%" alt="Demo character, full body, rendered in MakeHuman 1.3 viewport">
  <img src="examples/quickstart/demo_face.png" width="49%" alt="Demo character, face close-up, rendered in MakeHuman 1.3 viewport">
</p>

*Real viewport screenshots from `examples/quickstart/run_demo.py` (MakeHuman Community 1.3.0 + plugin 0.2.0). The `.mhm` source is in [examples/quickstart/](examples/quickstart/).*

[中文说明 / Chinese README](README.zh-CN.md)

## Contents

- [What it does](#what-it-does)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Register the MCP server](#register-the-mcp-server)
- [Configuration](#configuration)
- [Tools (24)](#tools-24)
- [Quickstart example](#quickstart-example)
- [The MakeHuman depth-buffer patch](#the-makehuman-depth-buffer-patch)
- [Troubleshooting](#troubleshooting)
- [Security](#security)
- [Development](#development)
- [Project layout](#project-layout)
- [Roadmap & contributing](#roadmap--contributing)
- [License](#license)

## What it does

MakeHuman has no official headless modelling API or MCP server. `makehuman-mcp` is a two-part bridge:

- a **MCP server** (`makehuman_mcp/`, Python 3.11+) that exposes 24 MCP tools (`mh_*`);
- a **MakeHuman plugin** (`plugin/9_ai_mcp/`, Python 3.7 stdlib only) that runs inside MakeHuman and executes every operation on the Qt main thread.

```
MCP client (Claude Code / Codex / Cursor / ...)
        │  stdio (MCP)
        ▼
makehuman_mcp server (this repo)
        │  NDJSON over TCP 127.0.0.1:12346
        ▼
9_ai_mcp plugin inside MakeHuman
        │  mh.callAsyncThread → Qt main thread
        ▼
MakeHuman: human / modelCamera / grabScreen / exporters
```

Why this exists: MakeHuman's parameters are real 3D morph targets and its built-in assets already fit every body. Driving them through MCP gives an agent a visual feedback loop — change modifiers in one batch, take a viewport screenshot, look at the result, adjust, then export a game-ready asset.

## Requirements

| Component | Requirement | Needed for |
|---|---|---|
| OS | Windows 10/11 (officially supported) | installer, plugin, bridge |
| MakeHuman | [MakeHuman Community 1.3.0](http://www.makehumancommunity.org/) Windows installer (bundles Python 3.7) | everything |
| Python / [uv](https://docs.astral.sh/uv/) | uv (or Python 3.11+ and `pip`) | MCP server and CLI |
| Blender | optional, tested with Blender 5.2 | `format="glb"` export only (FBX and OBJ do not need Blender) |

The MakeHuman plugin must stay Python 3.7-compatible because MakeHuman embeds Python 3.7 and executes the plugin in-process. The MCP server itself requires Python 3.11+.

## Quick start

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` is a thin wrapper around:

```powershell
uv run makehuman-mcp install
```

The installer is idempotent and does three things:

1. **Deploys the plugin** — copies `plugin/9_ai_mcp/` (including the bundled FBX→GLB converter `fbx2glb_makehuman.py`) into `<MakeHuman>\makehuman\plugins\9_ai_mcp\`.
2. **Patches MakeHuman's depth-buffer bug** — idempotently adds the missing `glEnable(GL_DEPTH_TEST)` / `glDepthMask(GL_TRUE)` to `drawBegin()` in `<MakeHuman>\makehuman\lib\glmodule.py` (after saving `glmodule.py.bak-ai-mcp` once). Already patched files are left alone. See [docs/makehuman-depth-patch.md](docs/makehuman-depth-patch.md).
3. **Creates / migrates `ai_mcp.cfg`** — writes the MakeHuman user-data config with discovered paths while preserving valid user customisations.

Useful installer flags:

```powershell
uv run makehuman-mcp install --dry-run                 # show what would change
uv run makehuman-mcp install --makehuman-home "D:\Software\makehuman-community"
```

MakeHuman is usually installed under `Program Files`; run the install from an **Administrator** terminal (or pass `-MakeHumanHome` / `--makehuman-home` if auto-detection fails). MakeHuman install location discovery order: `MH_MAKEHUMAN_HOME` → Windows uninstall registry (`InstallLocation`) → common install folders.

Then **restart MakeHuman** so the plugin loads, and check the installation:

```powershell
uv run makehuman-mcp doctor
```

`doctor` checks the MakeHuman install, deployed plugin version, depth patch, `ai_mcp.cfg`, converter, Blender and live bridge. It exits non-zero on failures; `--json` gives a machine-readable report; `--offline` skips the bridge ping.

## Register the MCP server

Any stdio MCP client works. Example for JSON-style clients (e.g. `.mcp.json` for Claude Code):

```json
{
  "mcpServers": {
    "makehuman": {
      "command": "uv",
      "args": ["--directory", "<path-to-makehuman-mcp>", "run", "makehuman-mcp"]
    }
  }
}
```

For Codex CLI (`~/.codex/config.toml`):

```toml
[mcp_servers.makehuman]
command = "uv"
args = ["--directory", "<path-to-makehuman-mcp>", "run", "makehuman-mcp"]
```

Running `makehuman-mcp` with **no arguments** starts the MCP server over stdio — existing client configs do not change in 0.2.0.

The server is lazy: it connects to MakeHuman (`127.0.0.1:12346`) on the first tool call. Start MakeHuman from its desktop shortcut or let the agent call `mh_start_makehuman`.

## Configuration

### Environment variables

| Variable | Used by | Purpose |
|---|---|---|
| `MH_MAKEHUMAN_HOME` | MCP server, CLI | MakeHuman install directory (overrides auto-discovery) |
| `MH_MCP_BLENDER` | MCP server, CLI, plugin | Path to `blender.exe` used for GLB export |
| `MH_MCP_USER_DIR` | MCP server, CLI | MakeHuman user-data directory (default: `Documents\makehuman\v1py3`) |
| `MH_MCP_DOCUMENTS_DIR` | MCP server, CLI | Override the Documents folder (redirected / OneDrive setups) |
| `MH_MCP_HOST` / `MH_MCP_PORT` | MCP server | Bridge host/port (default `127.0.0.1` / `12346`) |

### `ai_mcp.cfg` (inside MakeHuman's user-data directory)

The plugin and installer share this JSON file. Missing keys fall back to the defaults below.

| Key | Default | Notes |
|---|---|---|
| `enabled` | `true` | `false` disables the bridge on next MakeHuman start |
| `host` / `port` | `127.0.0.1` / `12346` | bridge listen address |
| `max_width` | `1280` | default screenshot width cap |
| `blender` | auto-detected | empty or nonexistent → auto-detect (common install folders / PATH); `MH_MCP_BLENDER` wins |
| `converter` | bundled `fbx2glb_makehuman.py` | empty or nonexistent → use the converter shipped next to the plugin |
| `glb_out_root` | `<user data>\exports\ai_mcp` | GLB output root; files go to `<root>\<name>\<tag>\<tag>.glb` (`tag` is `c` or `nc`) |

Restart MakeHuman after editing `ai_mcp.cfg` (the plugin reads it at startup). Changing the MCP server's environment only affects newly started server processes.

## Tools (24)

All tools are prefixed `mh_`. Existing tool names and signatures from 0.1.0 are unchanged; 0.2.0 adds `mh_doctor`.

**Status & diagnostics**

| Tool | What it does |
|---|---|
| `mh_status` | MakeHuman version, height, camera, current outfit, loaded plugins, bridge state |
| `mh_start_makehuman` | Launch MakeHuman detached via auto-discovered install dir and wait for the bridge (10–40 s) |
| `mh_doctor` | Read-only installation diagnosis: MakeHuman dir, plugin version, depth patch, `ai_mcp.cfg`, converter/Blender, bridge ping |

**Modifiers (face / body)**

| Tool | What it does |
|---|---|
| `mh_list_modifier_groups` | List modifier group names |
| `mh_list_modifiers(group, search, limit)` | Browse sliders: name / label / current value / min / max |
| `mh_get_modifier(name)` | One modifier's details and sibling slider names |
| `mh_set_modifiers(values, apply)` | Batch-set `{"group/name": value}`; one mesh recompute per call; invalid names are reported in `errors` without aborting |
| `mh_set_macro(gender, age, height, weight, muscle, ethnicity)` | Macro body shape (0..1 each); one recompute |
| `mh_reset_modifiers(group, names, all)` | Reset modifiers to defaults |
| `mh_symmetry(direction)` | Mirror facial/body modifiers left/right |

Value ranges: macro sliders `0..1` (`Age`: 0 = 1 year, 0.5 ≈ 25 years, 1 = 90 years; `Gender`: 0 = female, 1 = male); two-sided sliders `-1..1` (names containing `-decr|incr`); other sliders `0..1`. Full names look like `head/head-oval` or `nose/nose-width1-decr|incr`.

**Camera & screenshots**

| Tool | What it does |
|---|---|
| `mh_camera(preset, inclination, rotation, zoom, position)` | Presets `front/back/left/right/top/bottom/face/full-body/reset`, plus fine tuning |
| `mh_get_camera` | Current camera parameters |
| `mh_screenshot(max_width, square, save_path)` | Capture the 3D viewport and return a PNG image to the model (the visual feedback loop) |

`zoom` is `0.25..15` (`1` = full body). The face preset anchors on eye/head geometry. Screenshots require the MakeHuman window to be visible (not minimized) because the viewport is an OpenGL widget.

**Assets & outfit**

| Tool | What it does |
|---|---|
| `mh_list_assets(type)` | List assets for `hair/clothes/eyes/eyebrows/eyelashes/teeth/tongue/skin/pose` |
| `mh_wear_asset(type, name, path)` | Wear an asset by name/substring or path; `clothes` can be layered |
| `mh_remove_asset(type, name, all)` | Remove an asset / clear a slot / reset pose |
| `mh_get_outfit` | Read the full current outfit |

**Models**

| Tool | What it does |
|---|---|
| `mh_save_model(name)` | Save current character as `.mhm` in the MakeHuman models folder |
| `mh_load_model(name, path)` | Load an `.mhm` (restores modifiers, outfit and camera) |
| `mh_list_models` | List `.mhm` files in the models folder |

**Export**

| Tool | What it does |
|---|---|
| `mh_export(format, name, nc, c, out_dir)` | `obj` (fast), `fbx` (binary, cm, feet on ground) or `glb` (FBX → headless Blender → GLB); `nc=true` exports a stripped "no clothes/hair" version for rigging/animation, `c=true` the dressed version |

GLB output defaults to `<user data>\exports\ai_mcp\<name>\c\c.glb` and `...\nc\nc.glb`; `out_dir` overrides the root. `glb` needs Blender and takes roughly 10–60 s per file; `obj` and `fbx` do not need Blender.

**Plugins & escape hatch**

| Tool | What it does |
|---|---|
| `mh_list_plugins` | List plugins loaded by MakeHuman |
| `mh_load_plugin(name)` | Load a plugin that is disabled in MakeHuman's `settings.ini` |
| `mh_run_python(code, redraw)` | Run arbitrary Python in MakeHuman's main thread (escape hatch) with `G/app/human/mh/gui3d/os/json/importlib/getpath` pre-injected |

> AI edits bypass MakeHuman's undo stack (Ctrl+Z cannot revert them). Save a model first or use `mh_reset_modifiers` / `mh_load_model` to go back.

## Quickstart example

The two screenshots at the top were produced by a real, reproducible run of [examples/quickstart/run_demo.py](examples/quickstart/run_demo.py) against MakeHuman Community 1.3.0 on Windows:

```powershell
# MakeHuman must be running with the 9_ai_mcp plugin loaded
uv run python examples/quickstart/run_demo.py
```

The script creates an original character ("makehuman_mcp_demo") from scratch:

1. `reset_modifiers(all=true)` → clean default human;
2. `set_macro(gender=0, age=0.38, height=0.50, weight=0.42, muscle=0.40, ethnicity={asian:0.60, caucasian:0.40, african:0.0})`;
3. `set_modifiers` — 7 face sliders in one batch (`head/head-oval`, `head/head-age-decr|incr`, `nose/nose-width1-decr|incr`, `nose/nose-scale-vert-decr|incr`, `mouth/mouth-scale-horiz-decr|incr`, `chin/chin-width-decr|incr`, `chin/chin-height-decr|incr`);
4. `symmetry(left)`;
5. outfit: `young_asian_female` skin, `high-poly` eyes, `ponytail01` hair, `female_casualsuit01` clothes, `shoes01`;
6. `camera_preset(face)` → `screenshot(square=true)`; `camera_preset(full-body, zoom=1.15)` → quarter turn → screenshot;
7. `save_model("makehuman_mcp_demo")` → copied to [examples/quickstart/demo_character.mhm](examples/quickstart/demo_character.mhm);
8. `export_model(format="glb", name="makehuman_mcp_demo", c=true)` → 24.8 MB GLB in **7.2 s** using the bundled converter and the default output root.

Committed artifacts: [demo_character.mhm](examples/quickstart/demo_character.mhm), [demo_face.png](examples/quickstart/demo_face.png), [demo_full_body.png](examples/quickstart/demo_full_body.png), [demo_manifest.json](examples/quickstart/demo_manifest.json). The 24.8 MB `demo_character.glb` is reproducible from the script and is attached to the **v0.2.0 GitHub Release** instead of bloating git history.

A step-by-step write-up is in [docs/examples/quickstart.md](docs/examples/quickstart.md). The demo uses MakeHuman's bundled assets; their licenses remain with their authors.

## The MakeHuman depth-buffer patch

MakeHuman Community 1.3.0 alpha draws the 3D viewport with a `QOpenGLWidget`. Qt's 2D painting shares the GL context and leaves `GL_DEPTH_TEST` / depth writes disabled after compositing, so from the second frame onward the scene renders without depth testing: eyeballs, teeth, tongue and hair draw over the face. MakeHuman only enables depth once in `OnInit()`.

The fix restores depth state at the start of every frame in `drawBegin()`:

```python
glEnable(GL_DEPTH_TEST)
glDepthMask(GL_TRUE)
```

`makehuman-mcp install` applies this idempotently and backs up the original file. If MakeHuman is upgraded or reinstalled, re-run the installer. Manual steps, detection logic and rollback are documented in [docs/makehuman-depth-patch.md](docs/makehuman-depth-patch.md).

## Troubleshooting

First stop: run `makehuman-mcp doctor` (CLI) or call the `mh_doctor` MCP tool. It reports exactly which piece is missing.

| Symptom | Fix |
|---|---|
| Tools report the MakeHuman AI bridge cannot be reached | Start MakeHuman (or call `mh_start_makehuman`); run `makehuman-mcp install` if the plugin is missing; check `makehuman.log` for `ai_mcp` |
| `makehuman-mcp install` says MakeHuman was not found | Install MakeHuman Community 1.3.0, set `MH_MAKEHUMAN_HOME`, or pass `--makehuman-home` |
| Installer permission error | Run from an Administrator terminal (MakeHuman usually lives in `Program Files`) |
| `uv` fails with "file in use" for `makehuman-mcp.exe` while updating | An MCP client is still running the old server. Run `install.ps1` (it reuses the existing environment), or close the client, run `uv sync`, then retry |
| `AI MCP port 12346 is occupied` in `makehuman.log` | Change `port` in `ai_mcp.cfg` and set `MH_MCP_PORT` for the MCP server, or close the process using the port |
| Screenshot fails with "window minimized" | Restore the MakeHuman window — the OpenGL viewport cannot be grabbed while minimized |
| `depth patch is missing` / eyes and hair render over the face | Run `makehuman-mcp install` (or apply [docs/makehuman-depth-patch.md](docs/makehuman-depth-patch.md) manually), then restart MakeHuman |
| GLB export fails with "找不到 Blender" / "Blender not found" | Install Blender, set `MH_MCP_BLENDER` or `ai_mcp.cfg` → `blender`; FBX/OBJ exports still work without it |
| `converter` failure after upgrading from 0.1.0 | Re-run `makehuman-mcp install`; 0.2.0 ships `fbx2glb_makehuman.py` inside the plugin |
| Edits cannot be undone with Ctrl+Z | Expected — AI edits bypass MakeHuman's undo stack; save a `.mhm` checkpoint or reset/reload |
| Plugin version mismatch warning | Re-run `makehuman-mcp install` after updating the repo |

Log location: `makehuman.log` in MakeHuman's user-data directory (search for `ai_mcp`).

## Security

- The bridge listens on `127.0.0.1:12346` over plain TCP **without authentication**. Any local process that can reach the port can drive MakeHuman. Do not bind `host` to `0.0.0.0` on shared/untrusted machines.
- `mh_run_python` executes arbitrary Python inside the MakeHuman process. Treat any MCP client connected to this server as fully trusted.
- The installer modifies files inside the MakeHuman install directory (`plugins/9_ai_mcp/` and `lib/glmodule.py`, with a one-time backup `glmodule.py.bak-ai-mcp`).
- Report vulnerabilities privately via GitHub Security Advisories. See [SECURITY.md](SECURITY.md).

## Development

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
uv sync

# MCP server / CLI unit tests (44 tests; mocks the bridge, no MakeHuman needed)
uv run pytest tests -q

# Plugin offline tests (39 checks) — run with MakeHuman's embedded Python 3.7
& "<MakeHuman>\Python\python.exe" plugin\offline_test.py

# End-to-end against a running MakeHuman (screenshots go to --out-dir or a temp dir)
uv run python e2e_check.py --out-dir .\tmp_e2e

# Reproduce the quickstart example artifacts
uv run python examples/quickstart/run_demo.py
```

CI (`.github/workflows/ci.yml`) runs the MCP tests on Ubuntu and Windows with Python 3.11/3.12, runs the plugin offline suite with the host Python and separately with Python 3.7, and compiles the plugin with Python 3.7 to enforce the embedded-runtime syntax limit. You can check the 3.7 syntax gate locally without MakeHuman:

```powershell
uv run pytest tests/test_plugin_syntax.py -q
```

Deploying plugin changes during development is just `uv run makehuman-mcp install`, then restart MakeHuman. See [CONTRIBUTING.md](CONTRIBUTING.md) for architecture notes, coding rules and the PR checklist, and [CHANGELOG.md](CHANGELOG.md) for release history.

## Project layout

```
makehuman_mcp/                 MCP server + CLI (Python 3.11+)
  __init__.py                  CLI entry: server (no args) | install | doctor | --version
  tools.py                     24 MCP tools (mh_*)
  client.py                    NDJSON-over-TCP client, lazy connect, timeouts, reconnect
  discovery.py                 MakeHuman / Blender / user-data discovery + env overrides
  installer.py                 plugin deployment, glmodule patch, ai_mcp.cfg migration
  doctor.py                    local + live diagnosis (used by CLI doctor and mh_doctor)
plugin/
  9_ai_mcp/                    MakeHuman plugin (Python 3.7 stdlib only)
    __init__.py, server.py     TCP server thread + main-thread dispatch
    ops.py                     all ops (modifiers, assets, camera, export, ...)
    state.py                   config + export path resolution
    fbx2glb_makehuman.py       bundled Blender-side FBX -> GLB converter
  offline_test.py              plugin offline test suite (39 checks, real TCP round trips)
tests/                         pytest unit tests for server, CLI, discovery, installer, doctor
examples/quickstart/           real demo script + generated model/screenshots/manifest
skills/makehuman-mcp/          Agent Skill (SKILL.md) for Claude Code / Codex / Cursor
docs/                          depth-patch write-up, quickstart walkthrough, roadmap, release notes
install.ps1                    one-command Windows bootstrap
```

## Roadmap & contributing

See [docs/ROADMAP.md](docs/ROADMAP.md) for where the project is heading (near-term: Windows reliability, installer edge cases, more real-world examples; longer-term: explore cross-platform support). Issues and PRs are welcome — especially reproducible bug reports with `makehuman-mcp doctor --json` output, real export failures and documentation fixes from actual use. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.

## License

[MIT](LICENSE) © 2026 Empty100527
