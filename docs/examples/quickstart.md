# Quickstart walkthrough: a real MakeHuman session

This page records what actually happened when
[`examples/quickstart/run_demo.py`](../../examples/quickstart/run_demo.py) was
run on **2026-12-26** against:

| Component | Version / environment |
|---|---|
| OS | Windows (Administrator desktop session) |
| MakeHuman | MakeHuman Community 1.3.0 installer, embedded Python 3.7.6 |
| makehuman-mcp | 0.2.0 (`plugin 9_ai_mcp` 0.2.0) |
| Blender | 5.2 (headless, for GLB export) |
| MCP server runtime | Python 3.11 virtual environment managed by `uv` |

The run used the **new plugin defaults**: `ai_mcp.cfg` had empty `converter`
and `glb_out_root`, so the plugin resolved the converter bundled next to
itself and wrote GLB output under MakeHuman's user-data directory. The
MakeHuman window was restored from minimized state before taking screenshots
(openGL viewport capture requires a visible window).

## What the script sends

```powershell
uv run python examples/quickstart/run_demo.py --out-dir examples\quickstart
```

The script talks to MakeHuman through `MHClient` (the same NDJSON/TCP protocol
the MCP tools use) and performs:

| Step | op / params | Result |
|---|---|---|
| status | `get_status` | `ai_mcp.version == "0.2.0"` |
| clean human | `reset_modifiers {"all": true}` | default MakeHuman human |
| macro shape | `set_macro {"gender": 0.0, "age": 0.38, "height": 0.50, "weight": 0.42, "muscle": 0.40, "ethnicity": {"asian": 0.60, "caucasian": 0.40, "african": 0.0}}` | one recompute |
| face | `set_modifiers {"values": {...7 sliders...}, "apply": true}` | `changed: 7`, `errors: {}` |
| symmetry | `symmetry {"direction": "left"}` | mirrored |
| clear slots | `remove_asset` for `hair`, `clothes`, `pose` | clean outfit |
| dress | `wear_asset` skin `young_asian_female`, eyes `high-poly`, hair `ponytail01`, clothes `female_casualsuit01`, shoes `shoes01` | all `ok` |
| face shot | `camera_preset {"preset": "face"}` → `screenshot {"max_width": 900, "square": true}` | 900×900 PNG |
| full body | `camera_preset {"preset": "full-body", "zoom": 1.15}` → `set_camera {"rotation": 22.0}` → `screenshot {"max_width": 900}` | 900×560 PNG |
| save | `save_model {"name": "makehuman_mcp_demo"}` | `.mhm` copied into this repo |
| export | `export_model {"format": "glb", "name": "makehuman_mcp_demo", "c": true}` | **24.8 MB**, **7.2 s**, bundled converter + default output root |

Face modifiers requested in one batch:

```json
{
  "head/head-oval": 0.65,
  "head/head-age-decr|incr": -0.25,
  "nose/nose-width1-decr|incr": -0.20,
  "nose/nose-scale-vert-decr|incr": -0.15,
  "mouth/mouth-scale-horiz-decr|incr": -0.10,
  "chin/chin-width-decr|incr": -0.25,
  "chin/chin-height-decr|incr": -0.10
}
```

## Result

<p>
  <img src="../../examples/quickstart/demo_full_body.png" width="49%" alt="Demo character full body">
  <img src="../../examples/quickstart/demo_face.png" width="49%" alt="Demo character face close-up">
</p>

> The screenshots are raw MakeHuman viewport captures passed back through the
> MCP bridge; the dark grid background is MakeHuman's viewport floor. This is
> the visual feedback an agent sees when iterating on the character.

Committed artifacts in [`examples/quickstart/`](../../examples/quickstart/):

| File | Size | Notes |
|---|---|---|
| `run_demo.py` | source | reproducible script |
| `demo_character.mhm` | 1.4 KB | MakeHuman model: modifiers, outfit and camera |
| `demo_face.png` | 527 KB | 900×900 viewport screenshot |
| `demo_full_body.png` | 89 KB | 900×560 viewport screenshot |
| `demo_manifest.json` | 2 KB | machine-readable summary (plugin version, modifiers, outfit, artifact sizes, GLB seconds) |

The GLB (`demo_character.glb`, 24.8 MB) is **not committed** to keep git lean.
It is produced by the same command and attached to the v0.2.0 GitHub Release.
It was verified to land in the default output root:

```
<MakeHuman user data>\exports\ai_mcp\makehuman_mcp_demo\c\c.glb
```

using the converter shipped at:

```
<MakeHuman install>\makehuman\plugins\9_ai_mcp\fbx2glb_makehuman.py
```

## Reproduce it yourself

Prerequisites: Windows, MakeHuman Community 1.3.0 running with the 0.2.0 plugin
loaded, Blender installed if you want the GLB.

```powershell
git clone https://github.com/Empty100527/makehuman-mcp.git
cd makehuman-mcp
uv sync
uv run makehuman-mcp install
# restart MakeHuman, make sure its window is visible (not minimized)
uv run makehuman-mcp doctor
uv run python examples/quickstart/run_demo.py
```

`--no-glb` skips the Blender export (much faster); `--out-dir <dir>` writes
artifacts somewhere else.

Notes:

- `reset_modifiers(all=true)` resets the current MakeHuman human to defaults
  before shaping; save any unsaved work in MakeHuman first.
- AI edits bypass MakeHuman's undo stack.
- The demo uses MakeHuman's bundled assets (`young_asian_female` skin,
  `ponytail01` hair, `female_casualsuit01` clothes, `shoes01`,
  `high-poly` eyes); asset licenses remain with their authors.
