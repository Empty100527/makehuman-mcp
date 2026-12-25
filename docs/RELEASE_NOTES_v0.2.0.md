# makehuman-mcp v0.2.0 — Windows one-stop install, diagnostics & real example

First maintenance release. 0.2.0 makes a fresh clone usable on a Windows machine
without editing source files, ships the GLB converter inside the plugin, adds
installation diagnostics, and verifies everything against a live MakeHuman
Community 1.3.0 session.

## Highlights

- **One-command install** — `install.ps1` / `uv run makehuman-mcp install`:
  copies the `9_ai_mcp` plugin (with bundled `fbx2glb_makehuman.py`) into
  MakeHuman, idempotently patches the MakeHuman 1.3.0 depth-buffer bug
  (`glmodule.py`, one-time backup), and creates/migrates `ai_mcp.cfg` while
  preserving valid custom settings. `--dry-run`, `--makehuman-home`.
- **Path discovery** — finds MakeHuman via `MH_MAKEHUMAN_HOME`, Windows
  uninstall registry entries or common folders; finds Blender and the
  MakeHuman user-data directory; env overrides documented. No more hard-coded
  machine paths.
- **Diagnostics** — `makehuman-mcp doctor [--json] [--offline]` and the new
  `mh_doctor` MCP tool (24 tools total) report MakeHuman dir, plugin version,
  depth patch, config, converter, Blender and live bridge.
- **GLB export works out of the box** — the FBX → Blender → GLB converter now
  ships inside the plugin; default output root is
  `<user data>\exports\ai_mcp\<name>\<tag>\<tag>.glb`.
- **Agent Skill** — `skills/makehuman-mcp/SKILL.md` for Claude Code, Codex,
  Cursor and other Agent Skills clients.
- **Real example** — `examples/quickstart/run_demo.py` plus a committed `.mhm`
  and real viewport screenshots from a MakeHuman 1.3.0 run; the 24.8 MB GLB is
  attached below as a release asset (reproducible with the script).
- **Docs & community** — English README + `README.zh-CN.md`, `CHANGELOG.md`,
  `CONTRIBUTING.md`, `SECURITY.md`, `docs/makehuman-depth-patch.md`,
  `docs/examples/quickstart.md`, `docs/ROADMAP.md`, issue/PR templates,
  GitHub Actions CI.

## Backwards compatibility

- Existing 23 MCP tool names, signatures and response fields are unchanged.
- Running `makehuman-mcp` with no arguments still starts the stdio MCP server.
- Old `ai_mcp.cfg` files keep working; valid custom `blender` / `converter` /
  `glb_out_root` values are preserved. Missing or stale export paths now
  auto-resolve.
- Plugin remains Python 3.7-compatible (MakeHuman's embedded runtime).

## Verification

- `pytest`: 44 tests passing (client protocol, discovery, installer/patch/cfg
  migration, doctor, CLI, Python 3.7 syntax gate, no machine-specific paths).
- Plugin offline suite: 39 checks passing under MakeHuman's embedded Python
  3.7.6 (real TCP round trips, modifier clamping, camera, screenshot, export
  preconditions, export path resolution).
- Live end-to-end on Windows + MakeHuman Community 1.3.0 + Blender 5.2:
  quickstart demo produced a 24.8 MB GLB in 7.2 s using the bundled converter
  and default output root; `doctor` reported 8 ok / 0 warnings / 0 failed.
- CI workflow added (Ubuntu + Windows, Python 3.11/3.12, plus a Python 3.7
  plugin job).

## Known limitations

- Officially supported on **Windows** only (MakeHuman desktop) — macOS/Linux
  are not validated.
- GLB export requires Blender; FBX/OBJ do not.
- The bridge listens on localhost without authentication; `mh_run_python`
  executes arbitrary Python in MakeHuman. Use on trusted machines only (see
  `SECURITY.md`).
- Screenshots require the MakeHuman window to be visible (not minimized).

## Install / upgrade

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
powershell -ExecutionPolicy Bypass -File install.ps1
# restart MakeHuman, then:
uv run makehuman-mcp doctor
```

If you already have a checkout, pull `v0.2.0` and run
`uv run makehuman-mcp install` again (it re-deploys the plugin and adds the
bundled converter to the config if the old path is missing).

**Full diff:** https://github.com/Empty100527/makehuman-mcp/compare/v0.1.0...v0.2.0
