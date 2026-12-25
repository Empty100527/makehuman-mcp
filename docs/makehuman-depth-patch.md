# MakeHuman depth-buffer patch

## Symptom

In MakeHuman Community 1.3.0 (QOpenGLWidget viewport), from the second rendered
frame onward the 3D scene is drawn **without depth testing**:

- eyeballs, teeth and tongue render on top of the face,
- hair strands draw over the face even when they are behind it,
- the effect is most visible in close-up `face` screenshots.

Geometry positions are correct — only the GL depth state is wrong.

## Root cause

MakeHuman 1.3.0 alpha replaced the old `QGLWidget` canvas with
`QtWidgets.QOpenGLWidget`. Qt's 2D painting engine shares the GL context and,
after compositing the widget tree, leaves `GL_DEPTH_TEST` and depth writes
disabled. MakeHuman enables depth state only once in `OnInit()`, so every frame
after compositing renders without hidden-surface removal. MakeHuman's render
priorities (`0` for body, `5..50` for eyes/teeth/tongue/hair) then put the
higher-priority parts on top.

This was verified by inspecting `makehuman/lib/glmodule.py` and the viewport
behaviour: restoring the depth state at the start of every frame fixes the
"eyes/hair through the face" rendering without touching any mesh data.

## The patch

`makehuman/lib/glmodule.py`, inside `drawBegin()` right after the `glClear(...)`
call (the function already calls `glClearColor` and `glClear`), add:

```python
glEnable(GL_DEPTH_TEST)
glDepthMask(GL_TRUE)
```

Before:

```python
def drawBegin():
    # clear the screen & depth buffer
    glClearColor(G.clearColor[0], G.clearColor[1], G.clearColor[2], G.clearColor[3])
    glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)
```

After:

```python
def drawBegin():
    # clear the screen & depth buffer
    glClearColor(G.clearColor[0], G.clearColor[1], G.clearColor[2], G.clearColor[3])
    glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)
    # ai_mcp depth fix: restore GL depth state every frame (MakeHuman 1.3.0 QOpenGLWidget)
    glEnable(GL_DEPTH_TEST)
    glDepthMask(GL_TRUE)
```

The patch is required for correct viewport rendering (and therefore correct
`mh_screenshot` feedback) when using MakeHuman 1.3.0 with `makehuman-mcp`.

## What the installer does

`makehuman-mcp install` (or `install.ps1`) calls `patch_glmodule()` in
`makehuman_mcp/installer.py`:

1. Reads `<MakeHuman>/makehuman/lib/glmodule.py` as UTF-8 and keeps its line
   endings (LF or CRLF).
2. Locates `def drawBegin():` and inspects its body.
   - `glEnable(GL_DEPTH_TEST)` **and** `glDepthMask(GL_TRUE)` already present →
     `already_patched`, nothing is written.
   - Otherwise inserts the three lines above immediately after the `glClear(...)`
     line inside `drawBegin()`.
3. Before the first modification, writes a backup next to the original:
   `glmodule.py.bak-ai-mcp` (existing backups are never overwritten).
4. If `drawBegin()` or its `glClear(...)` call cannot be found, the installer
   **aborts without modifying the file** and tells you to patch manually using
   this document.
5. Running the installer again is a no-op for the patch.

The installer needs write access to the MakeHuman install directory; use an
Administrator terminal when MakeHuman is under `Program Files`.

`makehuman-mcp doctor` (and the `mh_doctor` tool) reports `depth_patch` as
`ok` / `fail`, so you can check the state at any time.

## Manual patching / verification

1. Open `<MakeHuman>\makehuman\lib\glmodule.py` in a text editor.
2. Locate `def drawBegin():` and add the two GL calls after its `glClear(...)`
   line as shown above.
3. Restart MakeHuman.
4. Verify:

   ```powershell
   uv run makehuman-mcp doctor
   # [OK  ] depth_patch  glmodule.py depth patch is applied.
   ```

   Then take a `face` screenshot: the eyes and hair should no longer show
   through the face.

## Rollback

Close MakeHuman and restore the original file from the one-time backup:

```powershell
Copy-Item "<MakeHuman>\makehuman\lib\glmodule.py.bak-ai-mcp" "<MakeHuman>\makehuman\lib\glmodule.py" -Force
```

(Or remove only the three added lines — the `# ai_mcp depth fix` comment plus
the two GL calls.) After a MakeHuman upgrade or reinstall, the file is replaced
with the upstream version; re-run `makehuman-mcp install`.

## Scope

- Tested with MakeHuman Community 1.3.0 on Windows (the community installer
  version; `makehuman.py` reports internal version 1.2.1 + `alpha`).
- If a future MakeHuman release fixes the depth state itself, the installer
  detects the present calls and reports `already_patched`; the extra calls are
  harmless.
