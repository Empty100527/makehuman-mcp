---
name: makehuman-mcp
description: Create, customize, dress, screenshot, save and export 3D characters in MakeHuman Community 1.3 through the makehuman-mcp MCP server (24 mh_* tools). Use when the user wants to sculpt a character's face/body with MakeHuman modifiers, change hair/clothes/skin/pose, take viewport screenshots for visual feedback, save or load .mhm models, or export characters as OBJ/FBX/GLB for Unity, Unreal, Godot, Blender or animation/rigging. Triggers include "MakeHuman", "捏人", "捏脸", "改体型", "换装", "导出角色", "character creator", ".mhm", "mh_export".
license: MIT
---

# MakeHuman MCP

Drive a real MakeHuman Community 1.3 application through the `makehuman-mcp`
MCP server. The server exposes 24 tools prefixed `mh_`; every edit happens in
MakeHuman's own scene, so changes are visible in the app and exportable
immediately.

## Prerequisites

- **Windows** with **MakeHuman Community 1.3.0** installed, plus the
  `9_ai_mcp` plugin deployed and the `glmodule.py` depth patch applied. The
  repo's `makehuman-mcp install` (or `install.ps1`) does both.
- The `makehuman` MCP server registered in the client (`uv --directory
  <repo> run makehuman-mcp` as a stdio server).
- MakeHuman running with its window **visible** (not minimized) — screenshot
  capture needs the OpenGL viewport.
- Blender installed only if you need `format="glb"` export. OBJ and FBX work
  without Blender.

If anything looks broken, call **`mh_doctor`** first; it reports the MakeHuman
install, deployed plugin version, depth patch, config, converter/Blender and
bridge reachability. Ask the user to run `makehuman-mcp install` (from an
Administrator terminal if needed) if it reports the plugin or patch is missing.

## Standard workflow

1. **Orient** — `mh_status` to confirm the bridge is alive and see the current
   height, camera, outfit and loaded plugins. Never start blind-editing before
   this call succeeds.
2. **Plan in batches** — decide the character idea (gender/age/ethnicity, face
   shape, hair, clothes, skin, pose) and pick modifiers with
   `mh_list_modifiers(group=..., search=...)` when unsure of exact names.
3. **Shape the base** — `mh_set_macro` for overall body/ethnicity (one mesh
   recompute), then `mh_set_modifiers` with a dict of many `"group/name": value`
   entries in one call. Check the returned `errors` for rejected names.
   `mh_symmetry(direction="left")` mirrors asymmetric facial edits.
4. **Dress** — `mh_list_assets(type)` then `mh_wear_asset(type, name)` (name
   may be a full name or unique substring). Clear a slot with
   `mh_remove_asset(type, ...)`; `mh_get_outfit` verifies the result.
5. **Look** — set the camera (`mh_camera(preset="face")` for close-ups,
   `preset="full-body"` / `reset`, optional `zoom`, `rotation`) and call
   `mh_screenshot`. Actually inspect the returned image before claiming a
   visual result. Iterate: adjust modifiers → screenshot again.
6. **Save** — `mh_save_model(name)` stores an `.mhm` checkpoint in MakeHuman's
   models folder (modifiers, outfit, camera). `mh_load_model` restores it.
7. **Export** — `mh_export(format=..., name=..., ...)` when the user asks for
   a deliverable:
   - `"obj"`: fast mesh, default MakeHuman exports folder;
   - `"fbx"`: binary FBX, centimetres, feet on ground;
   - `"glb"`: FBX → headless Blender → GLB (about 10–60 s per file). `c=true`
     exports the dressed character, `nc=true` additionally exports a stripped
     no-hair/no-clothes version for rigging/animation. Default output:
     `<user data>\exports\ai_mcp\<name>\c\c.glb` (and `...\nc\nc.glb`).
8. **Report** — return the saved/exported file paths and sizes from the tool
   results, and mention which checks you actually performed (status, outfit,
   screenshot inspected).

## Modifier value ranges

- Macros (`mh_set_macro`, and `macrodetails/*`): `0..1`.
  - `gender`: 0 = female, 1 = male.
  - `age`: 0 = 1 year, 0.5 ≈ 25 years, 1 = 90 years.
  - `height`, `weight`, `muscle`: `0..1`.
  - `ethnicity`: `{"caucasian": x, "african": y, "asian": z}` (roughly sum 1.0).
- Two-sided sliders (names containing `-decr|incr`): `-1..1`, negative = the
  first term ("decr"), positive = the second ("incr").
- Other sliders: `0..1`.
- Full modifier names are `group/name`, e.g. `head/head-oval`,
  `head/head-age-decr|incr`, `nose/nose-width1-decr|incr`.
  Groups include `macrodetails`, `macrodetails-height`, `body`, `breast`,
  `head`, `nose`, `mouth`, `eyes`, `eyebrows`, `eyelashes`, `ear`, `chin`,
  `neck`, `torso`, `arms`, `legs`, `feet`, `hands`.
- Values are clamped to each slider's min/max automatically; unknown names are
  not fatal and are returned under `errors` (with the changed count).

## Camera & screenshots

- `mh_camera(preset="front"|"back"|"left"|"right"|"top"|"bottom"|"face"|"full-body"|"reset", inclination=..., rotation=..., zoom=..., position=...)`.
  - `inclination` = pitch degrees (0 level, 90 top view), `rotation` =
    horizontal degrees (0 front, 180 back), `zoom` `0.25..15` (1 = full body).
  - `face` anchors on MakeHuman's eye/head geometry; pass `zoom=10` for a
    tighter close-up (default face zoom is 8.7).
  - Presets can be combined with fine-tuning parameters; without a preset the
    tool changes only the given camera fields.
- `mh_screenshot(max_width=1280, square=False, save_path=None)` returns a PNG
  plus its saved path. Keep `max_width` modest (e.g. 800–1024) to save tokens
  while iterating. If MakeHuman is minimized the call fails with a clear error
  — ask the user to restore the window.
- `square=True` crops the centre square, good for portraits.

## Outfit notes

- Asset types: `hair`, `clothes`, `eyes`, `eyebrows`, `eyelashes`, `teeth`,
  `tongue`, `skin`, `pose`.
- `clothes` can be layered (e.g. wear an outfit then shoes); use
  `mh_remove_asset(type="clothes", all=True)` to clear everything.
- Single-slot types such as `hair` are replaced by the next `mh_wear_asset`.
- `skin` uses `.mhmat` skin materials (e.g. `young_asian_female`,
  `middleage_caucasian_male`); these affect texture/colour more than geometry.
- `pose` accepts `.mhp` / `.bvh`; `mh_remove_asset(type="pose")` restores the
  standing pose.
- After `mh_reset_modifiers(all=True)` the outfit is not necessarily cleared;
  explicitly remove/re-wear assets when building a fresh character.

## Export notes

- `mh_export(format="glb")` needs both `c` and `nc` not both false; the Blender
  converter path is bundled with the plugin (0.2.0+) and a valid `blender` path
  is required (config `ai_mcp.cfg` or env `MH_MCP_BLENDER`; `mh_doctor` shows
  the resolved path).
- `out_dir` overrides the output root for `obj`, `fbx` and `glb`.
- If GLB export fails, run `mh_doctor` and report the doctor output plus the
  tool error. Do not silently fall back to OBJ without telling the user.
- AI edits bypass MakeHuman's undo stack. Save an `.mhm` checkpoint before
  large destructive changes; reset or reload to roll back.

## Escape hatch

`mh_run_python(code, redraw=True)` executes arbitrary Python on MakeHuman's
main thread with `G`, `app`, `human`, `mh`, `gui3d`, `os`, `json`,
`importlib`, `getpath` injected. Use it only when no `mh_*` tool covers the
need (inspecting MakeHuman APIs, custom measurements). It returns
`result/stdout/stderr`; exceptions come back with a traceback. It is powerful
and unsafe with untrusted code — treat it as a last resort.

## Quick troubleshooting

| Symptom | Action |
|---|---|
| "cannot connect to MakeHuman AI bridge" | Call `mh_doctor`. If MakeHuman is not running, call `mh_start_makehuman`. If the plugin is missing/outdated, tell the user to run `makehuman-mcp install` and restart MakeHuman. |
| Bridge port occupied | Change `port` in MakeHuman's `ai_mcp.cfg` and set `MH_MCP_PORT` for the MCP server, or free the port. |
| Screenshot fails "minimized" | Ask the user to restore MakeHuman (OpenGL viewport cannot be captured while minimized). |
| Eyes/hair draw over the face | Depth patch missing — `mh_doctor` reports it; ask the user to re-run `makehuman-mcp install` and restart MakeHuman. |
| GLB export fails with Blender not found | Set `blender` in `ai_mcp.cfg` or `MH_MCP_BLENDER`; `mh_doctor` shows the resolved path. OBJ/FBX still work. |
| Plugin version mismatch warning | The repo was updated; ask the user to re-run `makehuman-mcp install` and restart MakeHuman. |
| Modifier name rejected | Use `mh_list_modifiers(group=..., search=...)` to get exact `group/name` strings. |
| User asks "did it work?" | Show the actual tool output and screenshot/export path; never claim success without a successful response. |
