# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-26

### Added

- **Windows installer CLI**: `makehuman-mcp install` deploys the MakeHuman plugin
  (including the FBX -> GLB converter), idempotently patches MakeHuman's
  `glmodule.py` depth-buffer bug with a one-time backup, and creates or migrates
  `ai_mcp.cfg` while preserving valid user customisations. Supports `--dry-run`
  and `--makehuman-home`.
- **Diagnostics**: `makehuman-mcp doctor [--json] [--offline]` and the new
  `mh_doctor` MCP tool (24 tools total) check MakeHuman discovery, deployed
  plugin version, depth patch, config, converter, Blender and live bridge.
- **Path discovery** (`discovery.py`): MakeHuman install directory via
  `MH_MAKEHUMAN_HOME` -> Windows uninstall registry -> common folders; Blender
  via `MH_MCP_BLENDER` -> config -> common folders/PATH (highest version first);
  user-data directory via `MH_MCP_USER_DIR` / Documents known folder.
- **Bundled converter**: `fbx2glb_makehuman.py` now ships inside
  `plugin/9_ai_mcp/`, so GLB export works on a fresh install without an
  external converter path.
- **Plugin defaults that auto-resolve**: empty `blender` / `converter` /
  `glb_out_root` in `ai_mcp.cfg` now fall back to auto-detection, the bundled
  converter, and `<MakeHuman user data>/exports/ai_mcp` respectively.
- **`install.ps1`** thin PowerShell bootstrap for `uv run makehuman-mcp install`.
- **Agent Skill**: `skills/makehuman-mcp/SKILL.md` describes when and how an
  agent should drive the MakeHuman tools.
- **Real quickstart example**: `examples/quickstart/run_demo.py` plus generated
  `.mhm`, screenshots and manifest from an actual MakeHuman Community 1.3.0 run.
- **Docs**: rewritten English `README.md` with a Chinese mirror
  `README.zh-CN.md`, `docs/makehuman-depth-patch.md`,
  `docs/examples/quickstart.md`, `docs/ROADMAP.md`,
  `docs/RELEASE_NOTES_v0.2.0.md`, `CONTRIBUTING.md`, `SECURITY.md`,
  issue templates and a PR template.
- **CI**: GitHub Actions workflow runs MCP unit tests on Ubuntu/Windows with
  Python 3.11/3.12, runs the plugin offline suite with host Python and with
  Python 3.7, and compiles the plugin with Python 3.7 as a syntax gate.
- **Tests**: new pytest suites for discovery, installer/patch/config migration,
  doctor, CLI and static guards (44 tests total); the plugin offline suite grew
  from 30 to 39 checks (export path resolution, plugin version, camera anchor).
- `makehuman-mcp --version` and `python -m makehuman_mcp`.

### Changed

- `mh_start_makehuman` discovers the MakeHuman install directory instead of
  using hard-coded paths and reports actionable errors when it cannot find it.
- `MHClient` reads `MH_MCP_HOST` / `MH_MCP_PORT` at instantiation time rather
  than at import time.
- `plugin/9_ai_mcp/__init__.py` logs the plugin version on load;
  `get_status` additionally reports `ai_mcp.version` (additive field).
- `e2e_check.py` takes `--out-dir` (defaults to a temporary directory) instead
  of writing to a hard-coded path.
- `.gitignore` is now tracked and covers virtualenvs, caches, egg-info, local
  test output and the generated demo GLB; `uv.lock` stays tracked.

### Fixed

- Removed machine-specific absolute paths from `tools.py`, `state.py`,
  `e2e_check.py` and comments; a static test now guards against regressions.
- GLB export no longer depends on a converter file outside the repository.
- README no longer references a missing `docs/` directory and describes the
  real GLB output layout (`<root>/<name>/<tag>/<tag>.glb`).
- Plugin offline test: `FakeHuman` now provides `meshData` and `FakeCam`
  implements `focusOn`, matching the head-anchored `face` camera preset; the
  stale `setTargetCamera(132)` expectation was replaced.

## 0.1.0 - 2026-11-27

### Added

- Initial release: 23 MCP tools, the `9_ai_mcp` MakeHuman TCP bridge plugin,
  offline plugin tests, client protocol tests and a Windows-oriented README.

[0.2.0]: https://github.com/Empty100527/makehuman-mcp/releases/tag/v0.2.0
