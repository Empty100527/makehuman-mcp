# -*- coding: utf-8 -*-
"""Environment diagnosis for makehuman-mcp (CLI ``doctor`` and MCP ``mh_doctor``)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from . import __version__ as PACKAGE_VERSION
from . import discovery, installer

__all__ = ["run_doctor", "format_doctor"]


def _check(check_id: str, status: str, message: str, **extra: object) -> Dict[str, object]:
    item: Dict[str, object] = {"id": check_id, "status": status, "message": message}
    item.update(extra)
    return item


def _load_cfg(cfg_path: Path) -> tuple[Optional[Dict[str, object]], Optional[str]]:
    if not cfg_path.is_file():
        return None, None
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, str(exc)
    if not isinstance(data, dict):
        return None, "ai_mcp.cfg must contain a JSON object"
    return data, None


def run_doctor(ping: bool = True) -> Dict[str, object]:
    """Run local checks and (optionally) probe the live MakeHuman bridge.

    Returns ``{'version': ..., 'checks': [...], 'ok': bool, 'summary': {...}}``.
    ``status`` is one of ``ok`` / ``warn`` / ``fail``; only ``fail`` makes
    ``ok`` false.
    """
    checks: List[Dict[str, object]] = []

    home = discovery.find_makehuman_home()
    if home is None:
        checks.append(_check(
            "makehuman", "fail",
            "MakeHuman installation not found (install MakeHuman Community 1.3.0, "
            "set MH_MAKEHUMAN_HOME, or pass --makehuman-home to install).",
        ))
    else:
        checks.append(_check("makehuman", "ok", "MakeHuman installation found: %s" % home, path=str(home)))

    user_dir = discovery.get_user_data_dir()
    user_ok = user_dir.is_dir()
    checks.append(_check(
        "user_data",
        "ok" if user_ok else "warn",
        "%s: %s" % ("MakeHuman user data directory" if user_ok else
                    "MakeHuman user data directory does not exist yet", user_dir),
        path=str(user_dir),
    ))

    plugin_dir = (home / "makehuman" / "plugins" / installer.PLUGIN_NAME) if home else None
    if plugin_dir is None or not plugin_dir.is_dir():
        checks.append(_check(
            "plugin", "fail",
            "MakeHuman plugin %s is not deployed. Run: makehuman-mcp install" % installer.PLUGIN_NAME,
        ))
    else:
        missing = [name for name in installer.PLUGIN_FILES if not (plugin_dir / name).is_file()]
        if missing:
            checks.append(_check(
                "plugin", "fail",
                "Deployed plugin is incomplete (missing: %s). Run: makehuman-mcp install"
                % ", ".join(missing),
                path=str(plugin_dir),
            ))
        else:
            deployed_version = installer.plugin_version_from_dir(plugin_dir)
            if deployed_version == PACKAGE_VERSION:
                checks.append(_check(
                    "plugin", "ok",
                    "Plugin %s is deployed (version %s)." % (installer.PLUGIN_NAME, deployed_version),
                    path=str(plugin_dir), plugin_version=deployed_version,
                ))
            else:
                checks.append(_check(
                    "plugin", "warn",
                    "Deployed plugin version %s does not match package version %s; "
                    "run: makehuman-mcp install" % (deployed_version or "unknown", PACKAGE_VERSION),
                    path=str(plugin_dir), plugin_version=deployed_version,
                ))

    if home is None:
        checks.append(_check("depth_patch", "fail", "MakeHuman not found; cannot check glmodule.py."))
    else:
        glmodule = home / "makehuman" / "lib" / "glmodule.py"
        try:
            text = glmodule.read_text(encoding="utf-8", errors="replace")
            patch_state = installer.glmodule_patch_status(text)
        except OSError as exc:
            patch_state = "unknown"
            checks.append(_check(
                "depth_patch", "fail",
                "Cannot read %s (%s)." % (glmodule, exc), path=str(glmodule),
            ))
        else:
            if patch_state == "patched":
                checks.append(_check("depth_patch", "ok", "glmodule.py depth patch is applied.", path=str(glmodule)))
            elif patch_state == "missing":
                checks.append(_check(
                    "depth_patch", "fail",
                    "glmodule.py depth patch is missing (eyeballs/hair may draw over the face). "
                    "Run: makehuman-mcp install (see docs/makehuman-depth-patch.md).",
                    path=str(glmodule),
                ))
            else:
                checks.append(_check(
                    "depth_patch", "fail",
                    "Could not recognise drawBegin() in %s; inspect docs/makehuman-depth-patch.md." % glmodule,
                    path=str(glmodule),
                ))

    cfg_path = user_dir / "ai_mcp.cfg"
    cfg_data, cfg_error = _load_cfg(cfg_path)
    converter_default = (
        plugin_dir / installer.CONVERTER_NAME if plugin_dir is not None else None
    )
    effective: Dict[str, str] = {}
    if cfg_error:
        checks.append(_check(
            "config", "fail",
            "Cannot parse %s (%s). Fix or remove the file and re-run install." % (cfg_path, cfg_error),
            path=str(cfg_path),
        ))
    elif cfg_data is None:
        checks.append(_check(
            "config", "warn",
            "ai_mcp.cfg not found yet (%s); MakeHuman or `makehuman-mcp install` will create it." % cfg_path,
            path=str(cfg_path),
        ))
    else:
        checks.append(_check("config", "ok", "MakeHuman bridge config: %s" % cfg_path, path=str(cfg_path)))

    cfg_effective = cfg_data or {}
    converter_value = str(cfg_effective.get("converter") or "")
    if converter_value and Path(converter_value).is_file():
        effective["converter"] = converter_value
    elif converter_default is not None and converter_default.is_file():
        effective["converter"] = str(converter_default)
    else:
        effective["converter"] = ""

    blender = discovery.find_blender(configured=str(cfg_effective.get("blender") or "") or None)
    effective["blender"] = str(blender) if blender else ""

    configured_root = str(cfg_effective.get("glb_out_root") or "")
    effective["glb_out_root"] = configured_root or str(user_dir / "exports" / "ai_mcp")

    if effective["converter"]:
        checks.append(_check("converter", "ok", "FBX->GLB converter: %s" % effective["converter"],
                             path=effective["converter"]))
    else:
        checks.append(_check(
            "converter", "fail",
            "Bundled FBX->GLB converter not found. Run: makehuman-mcp install",
        ))

    if effective["blender"]:
        checks.append(_check("blender", "ok", "Blender: %s" % effective["blender"],
                             path=effective["blender"]))
    else:
        checks.append(_check(
            "blender", "warn",
            "Blender not found; GLB export needs it (FBX/OBJ export still work). "
            "Install Blender or set ai_mcp.cfg blender / MH_MCP_BLENDER.",
        ))

    if ping:
        from .client import MHClient, MHConnectionError, MHError

        client = MHClient(connect_timeout=1.0)
        try:
            data = client.request("ping", timeout=3)
        except MHConnectionError as exc:
            checks.append(_check(
                "bridge", "warn",
                "MakeHuman bridge is not reachable (%s:%s) - start MakeHuman to use live tools. "
                "Detail: %s" % (client.host, client.port, str(exc).splitlines()[0]),
            ))
        except MHError as exc:
            checks.append(_check("bridge", "fail", "MakeHuman bridge returned an error: %s" % exc))
        else:
            if isinstance(data, dict) and data.get("pong"):
                checks.append(_check(
                    "bridge", "ok",
                    "MakeHuman bridge is reachable at %s:%s." % (client.host, client.port),
                    host=client.host, port=client.port,
                ))
            else:
                checks.append(_check("bridge", "warn", "Unexpected ping response from MakeHuman bridge: %r" % (data,)))

    summary = {"ok": 0, "warn": 0, "fail": 0}
    for item in checks:
        summary[str(item["status"])] = summary.get(str(item["status"]), 0) + 1
    return {
        "version": PACKAGE_VERSION,
        "checks": checks,
        "effective": effective,
        "summary": summary,
        "ok": summary["fail"] == 0,
    }


def format_doctor(report: Dict[str, object]) -> str:
    lines = ["makehuman-mcp %s doctor" % report.get("version")]
    marks = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}
    for item in report.get("checks") or []:
        status = str(item.get("status", "?"))
        lines.append("[%s] %-12s %s" % (marks.get(status, status.upper()), item.get("id"), item.get("message")))
    summary = report.get("summary") or {}
    lines.append("")
    lines.append("%d ok, %d warning(s), %d failed" % (
        int(summary.get("ok", 0)), int(summary.get("warn", 0)), int(summary.get("fail", 0))))
    return "\n".join(lines)
