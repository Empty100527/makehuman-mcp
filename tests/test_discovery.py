# -*- coding: utf-8 -*-
"""Unit tests for MakeHuman / Blender / user-data discovery (no real install needed)."""
from pathlib import Path

from makehuman_mcp import discovery


def _fake_makehuman_home(root: Path) -> Path:
    (root / "makehuman" / "plugins").mkdir(parents=True)
    (root / "mhstartwrapper.py").write_text("# stub\n", encoding="utf-8")
    return root


def test_is_makehuman_home(tmp_path):
    home = _fake_makehuman_home(tmp_path / "mh")
    assert discovery.is_makehuman_home(home)
    assert discovery.is_makehuman_home(str(home))
    assert not discovery.is_makehuman_home(tmp_path / "nope")
    assert not discovery.is_makehuman_home("")


def test_find_makehuman_home_env_override(tmp_path, monkeypatch):
    home = _fake_makehuman_home(tmp_path / "custom-mh")
    monkeypatch.setattr(discovery, "_registry_makehuman_homes", lambda: [])
    monkeypatch.setattr(discovery, "_common_makehuman_homes", lambda env=None: [])
    env = {"MH_MAKEHUMAN_HOME": str(home)}
    assert discovery.find_makehuman_home(env) == home


def test_find_makehuman_home_registry_fallback(tmp_path, monkeypatch):
    home = _fake_makehuman_home(tmp_path / "registry-mh")
    monkeypatch.setattr(discovery, "_registry_makehuman_homes", lambda: [tmp_path / "missing", home])
    monkeypatch.setattr(discovery, "_common_makehuman_homes", lambda env=None: [])
    assert discovery.find_makehuman_home({}) == home


def test_find_makehuman_home_common_fallback(tmp_path, monkeypatch):
    home = _fake_makehuman_home(tmp_path / "common-mh")
    monkeypatch.setattr(discovery, "_registry_makehuman_homes", lambda: [])
    monkeypatch.setattr(discovery, "_common_makehuman_homes", lambda env=None: [home])
    assert discovery.find_makehuman_home({}) == home


def test_find_makehuman_home_none(monkeypatch):
    monkeypatch.setattr(discovery, "_registry_makehuman_homes", lambda: [])
    monkeypatch.setattr(discovery, "_common_makehuman_homes", lambda env=None: [])
    assert discovery.find_makehuman_home({}) is None


def test_get_user_data_dir_overrides(tmp_path):
    docs = tmp_path / "Docs"
    assert discovery.get_documents_dir({"MH_MCP_DOCUMENTS_DIR": str(docs)}) == docs
    assert discovery.get_user_data_dir({"MH_MCP_DOCUMENTS_DIR": str(docs)}) == docs / "makehuman" / "v1py3"
    custom = tmp_path / "custom-user"
    assert discovery.get_user_data_dir({"MH_MCP_USER_DIR": str(custom)}) == custom


def test_find_blender_env_and_configured(tmp_path, monkeypatch):
    env_blender = tmp_path / "env-blender.exe"
    cfg_blender = tmp_path / "cfg-blender.exe"
    env_blender.write_bytes(b"")
    cfg_blender.write_bytes(b"")

    monkeypatch.setattr(discovery, "_blender_candidates", lambda env=None: [])
    env = {"MH_MCP_BLENDER": str(env_blender)}
    assert discovery.find_blender(env, configured=str(cfg_blender)) == env_blender
    assert discovery.find_blender({}, configured=str(cfg_blender)) == cfg_blender


def test_find_blender_autodetect_and_none(tmp_path, monkeypatch):
    auto = tmp_path / "auto-blender.exe"
    auto.write_bytes(b"")
    monkeypatch.setattr(discovery, "_blender_candidates", lambda env=None: [tmp_path / "missing", auto])
    assert discovery.find_blender({}) == auto
    monkeypatch.setattr(discovery, "_blender_candidates", lambda env=None: [])
    assert discovery.find_blender({}) is None


def test_blender_version_key_orders_versions():
    assert discovery._version_key(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe") == (5, 2)
    assert discovery._version_key("/opt/Blender 4.10/blender") > discovery._version_key("/opt/Blender 4.9/blender")
