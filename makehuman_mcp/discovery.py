# -*- coding: utf-8 -*-
"""Locate MakeHuman, Blender and the MakeHuman user-data directory.

Everything here is best-effort discovery with explicit overrides, so the MCP
server and CLI do not depend on machine-specific paths baked into the source.

Overrides (environment variables):
  MH_MAKEHUMAN_HOME      MakeHuman install directory (contains makehuman/ and mhstartwrapper.py)
  MH_MCP_BLENDER         Path to blender.exe (also used by the in-MakeHuman plugin)
  MH_MCP_USER_DIR        MakeHuman user data directory (default: Documents\\makehuman\\v1py3)
  MH_MCP_DOCUMENTS_DIR   Documents folder override (useful for redirected/OneDrive folders)
"""
from __future__ import annotations

import os
import re
import shutil
import string
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence

__all__ = [
    "is_makehuman_home",
    "find_makehuman_home",
    "find_blender",
    "get_documents_dir",
    "get_user_data_dir",
]


def _env(env: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    return os.environ if env is None else env


def _clean_path(value: object) -> Optional[Path]:
    if not value:
        return None
    text = str(value).strip().strip('"')
    if not text:
        return None
    return Path(text).expanduser()


def is_makehuman_home(path: object) -> bool:
    """Return True if *path* looks like a MakeHuman Community install root."""
    p = _clean_path(path)
    if p is None:
        return False
    try:
        if not (p / "makehuman").is_dir():
            return False
        return (p / "mhstartwrapper.py").is_file() or (p / "makehuman" / "plugins").is_dir()
    except OSError:
        return False


def _registry_makehuman_homes() -> list[Path]:
    """Read ``InstallLocation`` from Windows' uninstall registry entries."""
    homes: list[Path] = []
    if os.name != "nt":
        return homes
    try:
        import winreg  # type: ignore
    except ImportError:  # pragma: no cover - non-Windows
        return homes
    uninstall = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, uninstall),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, uninstall),
    )
    for hive, subkey in roots:
        try:
            key = winreg.OpenKey(hive, subkey)
        except OSError:
            continue
        try:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(key, name) as entry:
                        try:
                            display, _ = winreg.QueryValueEx(entry, "DisplayName")
                        except OSError:
                            display = ""
                        try:
                            location, _ = winreg.QueryValueEx(entry, "InstallLocation")
                        except OSError:
                            location = ""
                    text = "%s %s" % (display, location)
                    if location and "makehuman" in str(text).lower():
                        candidate = _clean_path(location)
                        if candidate is not None:
                            homes.append(candidate)
                except OSError:
                    continue
        finally:
            try:
                key.Close()
            except OSError:
                pass
    return homes


def _common_makehuman_homes(env: Optional[Mapping[str, str]] = None) -> list[Path]:
    env = _env(env)
    roots: list[str] = []
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        value = env.get(key)
        if value:
            roots.append(value)
    if os.name == "nt":
        # Windows installers default to Program Files; also cover non-system drives
        # only when they actually contain a Program Files folder.
        for letter in string.ascii_uppercase:
            root = letter + ":\\"
            try:
                pf = os.path.join(root, "Program Files")
                if os.path.isdir(root) and os.path.isdir(pf):
                    roots.append(pf)
            except OSError:
                continue
    homes: list[Path] = []
    names = ("makehuman-community", "MakeHuman Community", "makehuman")
    for root in roots:
        for name in names:
            homes.append(Path(root) / name)
        # LOCALAPPDATA installs usually live under Programs\
        homes.append(Path(root) / "Programs" / "makehuman-community")
    return homes


def _dedupe_paths(paths: Iterable[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for p in paths:
        key = os.path.normcase(os.path.abspath(str(p)))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def find_makehuman_home(env: Optional[Mapping[str, str]] = None) -> Optional[Path]:
    """Return the MakeHuman install directory, or None.

    Order: ``MH_MAKEHUMAN_HOME`` -> Windows uninstall registry -> common paths.
    """
    env = _env(env)
    candidates: list[Path] = []
    env_home = _clean_path(env.get("MH_MAKEHUMAN_HOME"))
    if env_home is not None:
        candidates.append(env_home)
    candidates.extend(_registry_makehuman_homes())
    candidates.extend(_common_makehuman_homes(env))
    for candidate in _dedupe_paths(candidates):
        if is_makehuman_home(candidate):
            return candidate
    return None


def get_documents_dir(env: Optional[Mapping[str, str]] = None) -> Path:
    """Return the user's Documents folder (honours folder redirection on Windows)."""
    env = _env(env)
    override = _clean_path(env.get("MH_MCP_DOCUMENTS_DIR"))
    if override is not None:
        return override
    if os.name == "nt":
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(32768)
            # CSIDL_PERSONAL = 5
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def get_user_data_dir(env: Optional[Mapping[str, str]] = None) -> Path:
    """Return MakeHuman's user data directory (``.../makehuman/v1py3``)."""
    env = _env(env)
    override = _clean_path(env.get("MH_MCP_USER_DIR"))
    if override is not None:
        return override
    return get_documents_dir(env) / "makehuman" / "v1py3"


def _version_key(path: str) -> tuple:
    """Natural sort key from the parent folder name, e.g. 'Blender 5.2' -> (5, 2).

    Handles both Windows and POSIX separators so tests and tooling behave the
    same on every platform.
    """
    parts = [part for part in re.split(r"[\\/]+", str(path)) if part]
    folder = parts[-2] if len(parts) >= 2 else ""
    nums = [int(n) for n in re.findall(r"\d+", folder)]
    return tuple(nums)


def _blender_candidates(env: Optional[Mapping[str, str]] = None) -> list[Path]:
    env = _env(env)
    found: list[Path] = []
    for name in ("blender", "blender.exe"):
        hit = shutil.which(name, path=env.get("PATH", os.environ.get("PATH")))
        if hit:
            found.append(Path(hit))
    roots: list[str] = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        value = env.get(key)
        if value:
            roots.append(value)
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            root = letter + ":\\"
            try:
                pf = os.path.join(root, "Program Files")
                if os.path.isdir(root) and os.path.isdir(pf):
                    roots.append(pf)
            except OSError:
                continue
    exe_names = ("blender.exe", "blender")
    for root in roots:
        base = Path(root) / "Blender Foundation"
        try:
            children = sorted(base.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for child in children:
            for exe in exe_names:
                candidate = child / exe
                try:
                    if candidate.is_file():
                        found.append(candidate)
                except OSError:
                    continue
    # Highest version first; stable tie-breaker on the full path.
    found = sorted(set(found), key=lambda p: (_version_key(str(p)), str(p)), reverse=True)
    return found


def find_blender(
    env: Optional[Mapping[str, str]] = None,
    configured: Optional[str] = None,
) -> Optional[Path]:
    """Return blender executable path, or None.

    Order: ``MH_MCP_BLENDER`` -> *configured* -> auto-discovery
    (common install folders / PATH, highest version first).
    """
    env = _env(env)
    for candidate in (_clean_path(env.get("MH_MCP_BLENDER")), _clean_path(configured)):
        if candidate is not None:
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                pass
    for candidate in _blender_candidates(env):
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None
