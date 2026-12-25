# Contributing to makehuman-mcp

Thanks for helping improve the MakeHuman MCP bridge. Bug reports from real use
(especially with `makehuman-mcp doctor --json` output) are just as valuable as
code changes.

## Ways to contribute

- **Report a bug**: open an issue with the bug template, your MakeHuman /
  Blender / Windows versions, what you called, and the `doctor --json` output
  (remove personal paths if you prefer).
- **Request a feature**: open an issue describing the character workflow you
  are trying to complete and what blocks it.
- **Send a fix**: keep PRs focused; one topic per PR.

## Architecture in 60 seconds

```
MCP client  <-stdio->  makehuman_mcp/ (Python 3.11+)  <-TCP NDJSON->  plugin/9_ai_mcp/ (Python 3.7, inside MakeHuman)
```

- `makehuman_mcp/tools.py`: MCP tool definitions (`mh_*`). Keep existing tool
  names, parameters and response fields stable; additions must be backwards
  compatible.
- `makehuman_mcp/client.py`: NDJSON client. One request at a time; reconnects
  after transport errors.
- `makehuman_mcp/discovery.py`: best-effort path discovery with env overrides.
- `makehuman_mcp/installer.py`: plugin copy, `glmodule.py` patch, `ai_mcp.cfg`
  migration. Everything must be idempotent and dry-runnable.
- `makehuman_mcp/doctor.py`: read-only diagnosis shared by the CLI and
  `mh_doctor`.
- `plugin/9_ai_mcp/`: runs inside MakeHuman. `server.py` receives requests and
  dispatches them to the Qt main thread via `mh.callAsyncThread`; `ops.py`
  implements all ops; `state.py` handles config and export path resolution.
- `plugin/9_ai_mcp/fbx2glb_makehuman.py`: Blender-side converter (runs inside
  Blender, not inside MakeHuman).

## Hard rules

1. **The plugin must stay Python 3.7 compatible** — no walrus operator, no
   `match`, no `dict | dict`, no f-strings with `=`, stdlib only (plus numpy,
   which MakeHuman already bundles). The gate is
   `uv run pytest tests/test_plugin_syntax.py -q` and the Python 3.7 CI job.
2. **No machine-specific absolute paths** in source, docs or tests. Use
   discovery helpers and environment variables. The same static test guards
   this.
3. **Existing 23 tool signatures and response fields stay compatible** in
   minor releases. Add new fields/tools instead of renaming or removing.
4. **Plugin offline tests must pass** with MakeHuman's embedded Python:
   ```powershell
   & "<MakeHuman>\Python\python.exe" plugin\offline_test.py
   ```
5. **Installer actions must be idempotent** and safe on failure: never leave a
   half-patched `glmodule.py`; back it up once before the first change; do not
   overwrite valid user config values.

## Development setup

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
uv sync
uv run pytest tests -q
```

Testing against real MakeHuman (Windows):

```powershell
uv run makehuman-mcp install          # copy plugin + patch + config
# restart MakeHuman
uv run makehuman-mcp doctor
uv run python e2e_check.py --out-dir .\tmp_e2e
uv run python examples/quickstart/run_demo.py --no-glb
```

Deploying a plugin change during development is just `uv run makehuman-mcp
install` followed by restarting MakeHuman (the plugin is copied from
`plugin/9_ai_mcp/` in your checkout).

## Adding or changing an MCP tool

1. Add the op in `plugin/9_ai_mcp/ops.py` and register it in the `OPS` table
   with a sensible timeout.
2. Add the wrapper in `makehuman_mcp/tools.py` with a clear docstring and a
   matching entry in `TIMEOUTS` if applicable.
3. Extend `plugin/offline_test.py` (stub MakeHuman objects as needed) and add
   the tool name to `tests/test_cli.py::OLD_TOOLS` only if it is part of the
   compatibility baseline.
4. Update the tool tables in `README.md`, `README.zh-CN.md` and the skill
   `skills/makehuman-mcp/SKILL.md`.
5. Run both test suites and the Python 3.7 syntax gate.

## Commit and PR guidelines

- Use clear, imperative commit subjects (e.g.
  `fix(plugin): resolve converter path from plugin directory`).
- Update `CHANGELOG.md` under `Unreleased` for user-visible changes.
- Fill in the PR template: what changed, how it was tested, and any
  platform/version limitations.
- Do not include generated binaries (`.glb`, large screenshots) unless they are
  small documentation assets; attach large demo assets to a Release instead.
- By contributing you agree that your contributions are licensed under the
  MIT License.

## Release checklist (maintainers)

1. All CI jobs green on `main`.
2. Bump `pyproject.toml` version, `makehuman_mcp/__init__.py` `__version__`
   and `plugin/9_ai_mcp/state.py` `PLUGIN_VERSION` together.
3. Move `CHANGELOG.md` entries from `Unreleased` to the new version.
4. `uv run pytest tests -q`, plugin offline tests with Python 3.7, live e2e.
5. `git tag vX.Y.Z && git push origin main vX.Y.Z`.
6. Create the GitHub Release from `docs/RELEASE_NOTES_vX.Y.Z.md` and attach the
   generated `examples/quickstart/demo_character.glb` if relevant.
