# -*- coding: utf-8 -*-
"""Unit tests for plugin deployment, glmodule patch and ai_mcp.cfg migration."""
import json
from pathlib import Path

import pytest

from makehuman_mcp import installer

ORIGINAL_GLMODULE = """# -*- coding: utf-8 -*-
from OpenGL.GL import *


def drawBegin():
    # clear the screen & depth buffer
    glClearColor(G.clearColor[0], G.clearColor[1], G.clearColor[2], G.clearColor[3])
    glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)


def drawEnd():
    pass
"""


def _make_home(root: Path) -> Path:
    (root / "makehuman" / "plugins").mkdir(parents=True)
    (root / "makehuman" / "lib").mkdir(parents=True)
    (root / "makehuman" / "lib" / "glmodule.py").write_text(ORIGINAL_GLMODULE, encoding="utf-8")
    (root / "mhstartwrapper.py").write_text("# stub\n", encoding="utf-8")
    return root


@pytest.fixture()
def fake_env(tmp_path, monkeypatch):
    home = _make_home(tmp_path / "MakeHuman")
    user_dir = tmp_path / "userdata"
    blender = tmp_path / "blender.exe"
    blender.write_bytes(b"")
    monkeypatch.setenv("MH_MAKEHUMAN_HOME", str(home))
    monkeypatch.setenv("MH_MCP_USER_DIR", str(user_dir))
    monkeypatch.setenv("MH_MCP_BLENDER", str(blender))
    return {"home": home, "user_dir": user_dir, "blender": blender, "tmp": tmp_path}


def test_bundled_plugin_source_is_complete():
    src = installer.plugin_source_dir()
    for name in installer.PLUGIN_FILES:
        assert (src / name).is_file(), name
    assert installer.plugin_version_from_dir(src) == "0.2.0"


def test_patch_glmodule_inserts_and_is_idempotent(tmp_path):
    path = tmp_path / "glmodule.py"
    path.write_text(ORIGINAL_GLMODULE, encoding="utf-8")

    result = installer.patch_glmodule(path)
    assert result["status"] == "patched"
    assert result["backup"] and Path(result["backup"]).read_text(encoding="utf-8") == ORIGINAL_GLMODULE

    patched = path.read_text(encoding="utf-8")
    assert installer.glmodule_patch_status(patched) == "patched"
    assert patched.count("glEnable(GL_DEPTH_TEST)") == 1
    assert patched.count("glDepthMask(GL_TRUE)") == 1
    assert patched.index("glEnable(GL_DEPTH_TEST)") > patched.index("glClear(GL_DEPTH_BUFFER_BIT")
    assert patched.index("glEnable(GL_DEPTH_TEST)") < patched.index("def drawEnd")

    again = installer.patch_glmodule(path)
    assert again["status"] == "already_patched"
    assert path.read_text(encoding="utf-8") == patched


def test_patch_glmodule_detects_existing_patch(tmp_path):
    path = tmp_path / "glmodule.py"
    already = ORIGINAL_GLMODULE.replace(
        "glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)\n",
        "glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)\n"
        "    glEnable(GL_DEPTH_TEST)\n    glDepthMask(GL_TRUE)\n",
    )
    path.write_text(already, encoding="utf-8")
    result = installer.patch_glmodule(path)
    assert result["status"] == "already_patched"
    assert not (tmp_path / "glmodule.py.bak-ai-mcp").exists()
    assert path.read_text(encoding="utf-8") == already


def test_patch_glmodule_preserves_crlf(tmp_path):
    path = tmp_path / "glmodule.py"
    path.write_bytes(ORIGINAL_GLMODULE.replace("\n", "\r\n").encode("utf-8"))
    installer.patch_glmodule(path)
    data = path.read_bytes()
    assert b"\r\n" in data
    assert data.replace(b"\r\n", b"").find(b"\n") == -1
    assert b"glEnable(GL_DEPTH_TEST)" in data


def test_patch_glmodule_unknown_structure_raises(tmp_path):
    path = tmp_path / "glmodule.py"
    path.write_text("# no drawBegin here\n", encoding="utf-8")
    with pytest.raises(installer.PatchError):
        installer.patch_glmodule(path)
    assert path.read_text(encoding="utf-8") == "# no drawBegin here\n"
    assert not (tmp_path / "glmodule.py.bak-ai-mcp").exists()


def test_install_deploys_plugin_patches_and_writes_cfg(fake_env):
    report = installer.install()

    home = fake_env["home"]
    plugin_dir = home / "makehuman" / "plugins" / installer.PLUGIN_NAME
    for name in installer.PLUGIN_FILES:
        assert (plugin_dir / name).is_file(), name
    assert not (plugin_dir / "__pycache__").exists()

    glmodule = (home / "makehuman" / "lib" / "glmodule.py").read_text(encoding="utf-8")
    assert installer.glmodule_patch_status(glmodule) == "patched"
    assert (
        home / "makehuman" / "lib" / "glmodule.py.bak-ai-mcp"
    ).read_text(encoding="utf-8") == ORIGINAL_GLMODULE

    cfg_path = fake_env["user_dir"] / "ai_mcp.cfg"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["enabled"] is True
    assert cfg["host"] == "127.0.0.1"
    assert cfg["port"] == 12346
    assert cfg["max_width"] == 1280
    assert cfg["blender"] == str(fake_env["blender"])
    assert cfg["converter"] == str(plugin_dir / "fbx2glb_makehuman.py")
    assert cfg["glb_out_root"] == str(fake_env["user_dir"] / "exports" / "ai_mcp")
    assert report["patch"]["status"] == "patched"
    assert report["config"]["created"] is True
    assert "Next steps" in installer.format_report(report)

    # Second run is a no-op for plugin files/patch and leaves cfg unchanged.
    before = cfg_path.read_text(encoding="utf-8")
    report2 = installer.install()
    assert report2["patch"]["status"] == "already_patched"
    assert report2["config"]["changed"] is False
    assert cfg_path.read_text(encoding="utf-8") == before


def test_install_preserves_valid_user_config(fake_env):
    user_dir = fake_env["user_dir"]
    user_dir.mkdir(parents=True, exist_ok=True)
    custom_converter = fake_env["tmp"] / "my_converter.py"
    custom_converter.write_text("# custom\n", encoding="utf-8")
    custom_root = fake_env["tmp"] / "my_out"
    cfg_path = user_dir / "ai_mcp.cfg"
    cfg_path.write_text(json.dumps({
        "enabled": False,
        "host": "127.0.0.1",
        "port": 23456,
        "max_width": 800,
        "blender": "",
        "converter": str(custom_converter),
        "glb_out_root": str(custom_root),
    }), encoding="utf-8")

    report = installer.install()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["enabled"] is False
    assert cfg["port"] == 23456
    assert cfg["max_width"] == 800
    assert cfg["converter"] == str(custom_converter)
    assert cfg["glb_out_root"] == str(custom_root)
    assert cfg["blender"] == str(fake_env["blender"])
    assert report["config"]["created"] is False
    assert report["config"]["changed"] is True


def test_ensure_cfg_replaces_stale_paths(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    (user_dir / "ai_mcp.cfg").write_text(json.dumps({
        "converter": str(tmp_path / "gone.py"),
        "blender": str(tmp_path / "gone.exe"),
        "glb_out_root": "",
        "port": 20000,
    }), encoding="utf-8")
    converter = tmp_path / "bundled.py"
    converter.write_text("", encoding="utf-8")
    blender = tmp_path / "blender.exe"
    blender.write_text("", encoding="utf-8")

    report = installer.ensure_cfg(user_dir, converter, blender)
    cfg = report["cfg"]
    assert cfg["converter"] == str(converter)
    assert cfg["blender"] == str(blender)
    assert cfg["glb_out_root"] == str(user_dir / "exports" / "ai_mcp")
    assert cfg["port"] == 20000
    assert any("stale" in a for a in report["actions"])
    # Also fills in missing defaults.
    assert cfg["enabled"] is True
    assert cfg["host"] == "127.0.0.1"
    assert cfg["max_width"] == 1280


def test_ensure_cfg_rejects_corrupt_json(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    (user_dir / "ai_mcp.cfg").write_text("{not json", encoding="utf-8")
    with pytest.raises(installer.InstallError):
        installer.ensure_cfg(user_dir, tmp_path / "c.py", None)


def test_install_dry_run_writes_nothing(fake_env):
    report = installer.install(dry_run=True)
    home = fake_env["home"]
    assert not (home / "makehuman" / "plugins" / installer.PLUGIN_NAME).exists()
    assert (home / "makehuman" / "lib" / "glmodule.py").read_text(encoding="utf-8") == ORIGINAL_GLMODULE
    assert not (fake_env["user_dir"] / "ai_mcp.cfg").exists()
    assert report["patch"]["status"] == "would_patch"
    assert report["config"]["created"] is True
    assert report["config"]["changed"] is True
    assert "[dry run]" in installer.format_report(report)


def test_install_rejects_bad_explicit_home(tmp_path):
    with pytest.raises(installer.InstallError):
        installer.install(makehuman_home=tmp_path / "not-makehuman")
