# Roadmap

This roadmap reflects the current, honest state of the project: a
Windows-focused MCP bridge maintained by one person and driven by real
MakeHuman character workflows. Priorities are listed in order; nothing here is
a promise of a date.

## Now — v0.2.x (reliability on Windows)

- Gather real bug reports from users and fix installer/diagnostic edge cases
  (registry layouts, redirected Documents folders, multiple MakeHuman/Blender
  installs, port conflicts).
- Improve error messages from the plugin when Blender or the converter fails,
  including the relevant Blender stderr tail instead of hiding it.
- Keep the plugin offline suite and MCP unit tests green on every push, and
  extend them when bugs are found.
- Document more real character workflows (face iteration, outfits, GLB export
  for Unity/Unreal/Godot).

## Next — developer & agent experience

- Add small, backwards-compatible conveniences on top of the existing 24 tools
  (no breaking renames) driven by observed usage.
- Expand the Agent Skill (`skills/makehuman-mcp/SKILL.md`) with prompt examples
  and troubleshooting recipes.
- Publish more sample `.mhm` models and export examples (with their source
  scripts) so people can evaluate output quality before installing.

## Later — explore

- Investigate macOS/Linux support for MakeHuman (code paths are kept free of
  Windows-only hard-coding where practical, but only Windows is tested and
  supported today).
- Optional batch/scripted mode for the MCP server if users need it.
- Evaluate additional MakeHuman features (expressions, poses, proxy
  management) that existing workflows actually ask for.

## Out of scope

- Headless MakeHuman rendering/replacement: this project drives the real
  MakeHuman application, it does not fork or emulate it.
- Bypassing MakeHuman's licensing or asset licenses.
- Any artificial growth mechanics (fake stars, issues, commits or adoption
  claims).

## Feedback

Open an issue with your workflow and `makehuman-mcp doctor --json` output.
Real usage reports and PRs are the main input to this roadmap.
