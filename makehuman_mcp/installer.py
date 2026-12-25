# -*- coding: utf-8 -*-
"""Install / configure the MakeHuman side of makehuman-mcp.

``makehuman-mcp install`` does three things, all idempotently:

1. copy the bundled ``plugin/9_ai_mcp`` (including the FBX->GLB converter) into
   ``<MakeHuman>/makehuman/plugins/9_ai_mcp``;
2. apply the depth-buffer patch to ``<MakeHuman>/makehuman/lib/glmodule.py``
   (a backup is written once; an already patched file is left untouched);
3. create or migrate ``<MakeHuman user data>/ai_mcp.cfg`` while keeping valid
   user customisations.

Only Windows is officially supported, but the helpers are testable on any OS.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from . import discovery

__all__ = [
    "InstallError",
    "PatchError",
    "PLUGIN_NAME",
    "PLUGIN_FILES",
    "CONVERTER_NAME",
    "plugin_source_dir",
    "plugin_version_from_dir",
    "glmodule_patch_status",
    "patch_glmodule",
    "ensure_cfg",
    "install",
    "format_report",
]

PLUGIN_NAME = "9_ai_mcp"
PLUGIN_FILES = (
    "__init__.py",
    "ops.py",
    "server.py",
    "state.py",
    "fbx2glb_makehuman.py",
)
CONVERTER_NAME = "fbx2glb_makehuman.py"
BACKUP_SUFFIX = ".bak-ai-mcp"
PATCH_MARKER = "ai_mcp depth fix"


class InstallError(RuntimeError):
    """Raised when installation cannot proceed; message is user-facing."""


class PatchError(InstallError):
    """Raised when glmodule.py cannot be safely patched."""


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def plugin_source_dir() -> Path:
    src = _repo_root() / "plugin" / PLUGIN_NAME
    if not (src / "__init__.py").is_file():
        raise InstallError(
            "Cannot find the bundled MakeHuman plugin at %s. "
            "Run install from a git checkout of makehuman-mcp (not a bare wheel)." % src
        )
    return src


def plugin_version_from_dir(directory: object) -> Optional[str]:
    state_file = Path(directory) / "state.py"
    try:
        text = state_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.search(r"PLUGIN_VERSION\s*=\s*['\"]([^'\"]+)['\"]", text)
    return match.group(1) if match else None


# ---------------------------------------------------------------------------
# glmodule.py depth-buffer patch

_DRAW_BEGIN_RE = re.compile(r"^def drawBegin\(\):[ \t]*\r?\n", re.MULTILINE)


def _draw_begin_span(text: str):
    match = _DRAW_BEGIN_RE.search(text)
    if not match:
        return None
    start = match.end()
    nxt = re.search(r"^\S", text[start:], re.MULTILINE)
    end = start + nxt.start() if nxt else len(text)
    return start, end


def glmodule_patch_status(text: str) -> str:
    """Return ``'patched'``, ``'missing'`` or ``'unknown'`` for glmodule.py text."""
    span = _draw_begin_span(text)
    if span is None:
        return "unknown"
    body = text[span[0]:span[1]]
    if "glEnable(GL_DEPTH_TEST)" in body and "glDepthMask(GL_TRUE)" in body:
        return "patched"
    return "missing"


def _newline_for(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def patch_glmodule(path: object, dry_run: bool = False) -> Dict[str, object]:
    """Idempotently patch ``drawBegin()`` in MakeHuman's glmodule.py.

    Returns a dict with ``status`` in ``patched | already_patched | would_patch``
    and ``backup`` (path or None). Raises PatchError instead of guessing if the
    file structure is not recognised.
    """
    path = Path(path)
    if not path.is_file():
        raise PatchError("glmodule.py not found: %s" % path)
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise PatchError("Cannot read %s: %s" % (path, exc))

    status = glmodule_patch_status(text)
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if status == "patched":
        return {"status": "already_patched", "backup": None, "path": str(path)}
    if status == "unknown":
        raise PatchError(
            "Cannot locate `def drawBegin():` in %s; no changes were made. "
            "See docs/makehuman-depth-patch.md and apply the patch manually." % path
        )

    span = _draw_begin_span(text)
    assert span is not None
    body = text[span[0]:span[1]]
    clear = re.search(r"^[ \t]*glClear\([^\r\n]*\r?\n", body, re.MULTILINE)
    if not clear:
        raise PatchError(
            "drawBegin() in %s has no glClear(...) call; no changes were made. "
            "See docs/makehuman-depth-patch.md and apply the patch manually." % path
        )
    nl = _newline_for(text)
    insert_at = span[0] + clear.end()
    block = (
        "    # %s: restore GL depth state every frame (MakeHuman 1.3.0 QOpenGLWidget)" % PATCH_MARKER
        + nl
        + "    glEnable(GL_DEPTH_TEST)"
        + nl
        + "    glDepthMask(GL_TRUE)"
        + nl
    )
    new_text = text[:insert_at] + block + text[insert_at:]
    if dry_run:
        return {"status": "would_patch", "backup": None, "path": str(path)}

    try:
        if not backup.exists():
            backup.write_bytes(raw)
        path.write_bytes(new_text.encode("utf-8"))
    except OSError as exc:
        raise PatchError(
            "Cannot write %s (%s). Re-run from an Administrator terminal." % (path, exc)
        )
    return {"status": "patched", "backup": str(backup), "path": str(path)}


# ---------------------------------------------------------------------------
# ai_mcp.cfg

def _default_cfg(converter_path: Path, glb_out_root: Path) -> Dict[str, object]:
    return {
        "enabled": True,
        "host": "127.0.0.1",
        "port": 12346,
        "max_width": 1280,
        "blender": "",
        "converter": str(converter_path),
        "glb_out_root": str(glb_out_root),
    }


def _existing_file(value: object) -> bool:
    if not value:
        return False
    try:
        return Path(str(value)).is_file()
    except OSError:
        return False


def ensure_cfg(
    user_data_dir: Path,
    converter_path: Path,
    blender_path: Optional[object] = None,
    dry_run: bool = False,
) -> Dict[str, object]:
    """Create or migrate ``<user data>/ai_mcp.cfg``.

    * valid user values (existing files for blender/converter, non-empty output
      directory) are preserved;
    * missing keys are filled with defaults;
    * stale blender/converter paths are replaced with discovered/bundled ones.
    """
    user_data_dir = Path(user_data_dir)
    cfg_path = user_data_dir / "ai_mcp.cfg"
    default_root = user_data_dir / "exports" / "ai_mcp"
    defaults = _default_cfg(converter_path, default_root)
    existed = cfg_path.is_file()
    current: Dict[str, object] = {}
    if existed:
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InstallError(
                "Cannot parse %s: %s. Fix or remove it and re-run install." % (cfg_path, exc)
            )
        if not isinstance(loaded, dict):
            raise InstallError("%s must contain a JSON object." % cfg_path)
        current = loaded

    cfg = dict(defaults)
    cfg.update(current)
    for key in ("enabled", "host", "port", "max_width"):
        if current.get(key) is None:
            cfg[key] = defaults[key]

    actions: List[str] = []
    # blender: keep a valid custom path, otherwise use the discovered one.
    if not _existing_file(cfg.get("blender")):
        if cfg.get("blender"):
            actions.append("blender: replaced stale path %r" % cfg.get("blender"))
        blender_text = str(blender_path) if blender_path else ""
        if cfg.get("blender") != blender_text:
            actions.append("blender: %s" % (blender_text or "(not found; set it later for GLB export)"))
        cfg["blender"] = blender_text
    # converter: keep a valid custom path, otherwise point at the bundled copy.
    if not _existing_file(cfg.get("converter")):
        if cfg.get("converter"):
            actions.append("converter: replaced stale path %r" % cfg.get("converter"))
        actions.append("converter: %s" % converter_path)
        cfg["converter"] = str(converter_path)
    # glb_out_root: any non-empty string is acceptable; keep user choice.
    if not cfg.get("glb_out_root"):
        cfg["glb_out_root"] = str(default_root)
        actions.append("glb_out_root: %s" % default_root)
    for key in ("enabled", "host", "port", "max_width"):
        if not existed or key not in current:
            actions.append("%s: %s" % (key, cfg[key]))

    changed = (not existed) or cfg != current
    if changed and not dry_run:
        try:
            user_data_dir.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(json.dumps(cfg, indent=4, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            raise InstallError(
                "Cannot write %s (%s). Check permissions for the MakeHuman user data folder."
                % (cfg_path, exc)
            )
    return {
        "path": str(cfg_path),
        "created": not existed,
        "changed": changed,
        "dry_run": dry_run,
        "cfg": cfg,
        "actions": actions,
    }


# ---------------------------------------------------------------------------
# install

def _copy_plugin(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for name in PLUGIN_FILES:
        source = src / name
        if not source.is_file():
            raise InstallError("Bundled plugin file is missing: %s" % source)
        shutil.copy2(str(source), str(dst / name))
    pycache = dst / "__pycache__"
    if pycache.is_dir():
        shutil.rmtree(str(pycache), ignore_errors=True)


def install(
    makehuman_home: Optional[object] = None,
    dry_run: bool = False,
) -> Dict[str, object]:
    """Deploy plugin, patch MakeHuman and configure ai_mcp.cfg."""
    if makehuman_home:
        home = Path(str(makehuman_home)).expanduser()
        if not discovery.is_makehuman_home(home):
            raise InstallError(
                "Not a MakeHuman install directory: %s (expected makehuman/ inside)." % home
            )
    else:
        home = discovery.find_makehuman_home()
        if home is None:
            raise InstallError(
                "MakeHuman installation not found. Install MakeHuman Community 1.3.0, "
                "pass --makehuman-home, or set MH_MAKEHUMAN_HOME."
            )

    src = plugin_source_dir()
    dst = home / "makehuman" / "plugins" / PLUGIN_NAME
    try:
        if not dry_run:
            _copy_plugin(src, dst)
    except PermissionError as exc:
        raise InstallError(
            "No permission to write %s (%s). Re-run from an Administrator terminal." % (dst, exc)
        )
    except OSError as exc:
        raise InstallError("Failed to copy plugin to %s: %s" % (dst, exc))

    glmodule = home / "makehuman" / "lib" / "glmodule.py"
    patch = patch_glmodule(glmodule, dry_run=dry_run)

    user_data_dir = discovery.get_user_data_dir()
    converter = dst / CONVERTER_NAME
    blender = discovery.find_blender()
    cfg = ensure_cfg(user_data_dir, converter, blender, dry_run=dry_run)

    return {
        "makehuman_home": str(home),
        "plugin_source": str(src),
        "plugin_dir": str(dst),
        "plugin_files": list(PLUGIN_FILES),
        "plugin_copied": not dry_run,
        "patch": patch,
        "user_data_dir": str(user_data_dir),
        "config": cfg,
        "blender": str(blender) if blender else None,
        "dry_run": dry_run,
    }


def format_report(report: Dict[str, object]) -> str:
    """Human-readable summary printed by ``makehuman-mcp install``."""
    lines: List[str] = []
    prefix = "[dry run] " if report.get("dry_run") else ""
    lines.append("%sMakeHuman home : %s" % (prefix, report.get("makehuman_home")))
    if report.get("dry_run"):
        lines.append("%sPlugin         : %s -> %s" % (prefix, report.get("plugin_source"), report.get("plugin_dir")))
    else:
        lines.append("Plugin         : %s (%d files)" % (report.get("plugin_dir"), len(report.get("plugin_files") or [])))
    patch = report.get("patch") or {}
    patch_line = "%sDepth patch    : %s (%s)" % (prefix, patch.get("status"), patch.get("path"))
    if patch.get("backup"):
        patch_line += " backup=%s" % patch.get("backup")
    lines.append(patch_line)
    cfg = report.get("config") or {}
    cfg_line = "%sConfig         : %s [%s]" % (
        prefix,
        cfg.get("path"),
        "written" if cfg.get("changed") and not cfg.get("dry_run") else
        ("would change" if cfg.get("changed") else "unchanged"),
    )
    lines.append(cfg_line)
    for action in cfg.get("actions") or []:
        lines.append("  - %s" % action)
    lines.append("")
    lines.append("Next steps:")
    lines.append("  1. Restart MakeHuman so the plugin loads (or start it now).")
    lines.append("  2. Register the MCP server in your client, e.g.:")
    lines.append('     {"mcpServers": {"makehuman": {"command": "uv", "args": ["--directory",')
    lines.append('       "<path-to-makehuman-mcp>", "run", "makehuman-mcp"]}}}')
    lines.append("  3. Verify everything with: makehuman-mcp doctor")
    return "\n".join(lines)
