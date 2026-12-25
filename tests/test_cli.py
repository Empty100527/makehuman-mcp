# -*- coding: utf-8 -*-
"""Tests for the CLI entry point and the MCP tool registry."""
import asyncio
import json

import pytest

from makehuman_mcp import __version__, installer, main

OLD_TOOLS = {
    "mh_status", "mh_start_makehuman",
    "mh_list_modifier_groups", "mh_list_modifiers", "mh_get_modifier",
    "mh_set_modifiers", "mh_set_macro", "mh_reset_modifiers", "mh_symmetry",
    "mh_camera", "mh_get_camera", "mh_screenshot",
    "mh_list_assets", "mh_wear_asset", "mh_remove_asset", "mh_get_outfit",
    "mh_save_model", "mh_load_model", "mh_list_models",
    "mh_export", "mh_list_plugins", "mh_load_plugin", "mh_run_python",
}


def _fake_home(root):
    (root / "makehuman" / "plugins").mkdir(parents=True)
    (root / "makehuman" / "lib").mkdir(parents=True)
    (root / "makehuman" / "lib" / "glmodule.py").write_text(
        "def drawBegin():\n    glClearColor(0, 0, 0, 1)\n"
        "    glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)\n\n"
        "def drawEnd():\n    pass\n",
        encoding="utf-8",
    )
    (root / "mhstartwrapper.py").write_text("# stub\n", encoding="utf-8")
    return root


def _fake_env(tmp_path, monkeypatch):
    home = _fake_home(tmp_path / "MakeHuman")
    user_dir = tmp_path / "userdata"
    blender = tmp_path / "blender.exe"
    blender.write_bytes(b"")
    monkeypatch.setenv("MH_MAKEHUMAN_HOME", str(home))
    monkeypatch.setenv("MH_MCP_USER_DIR", str(user_dir))
    monkeypatch.setenv("MH_MCP_BLENDER", str(blender))
    return home, user_dir


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "makehuman-mcp " + __version__ in capsys.readouterr().out
    assert __version__ == "0.2.0"


def test_mcp_registry_has_old_tools_plus_doctor():
    from makehuman_mcp.tools import build_mcp

    mcp = build_mcp()
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}
    assert OLD_TOOLS <= names
    assert "mh_doctor" in names
    assert len(tools) == 24
    doctor_tool = next(t for t in tools if t.name == "mh_doctor")
    assert doctor_tool.description


def test_cli_install_dry_run(capsys, tmp_path, monkeypatch):
    home, user_dir = _fake_env(tmp_path, monkeypatch)
    rc = main(["install", "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "[dry run]" in out
    assert "Next steps" in out
    assert not (home / "makehuman" / "plugins" / installer.PLUGIN_NAME).exists()
    assert not (user_dir / "ai_mcp.cfg").exists()


def test_cli_install_real_then_doctor_json(capsys, tmp_path, monkeypatch):
    home, user_dir = _fake_env(tmp_path, monkeypatch)
    rc = main(["install"])
    assert rc == 0
    assert (home / "makehuman" / "plugins" / installer.PLUGIN_NAME / "state.py").is_file()
    capsys.readouterr()

    rc = main(["doctor", "--json", "--offline"])
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["summary"]["fail"] == 0
    assert report["effective"]["glb_out_root"] == str(user_dir / "exports" / "ai_mcp")

    rc = main(["doctor", "--offline"])
    assert rc == 0
    text = capsys.readouterr().out
    assert "makehuman-mcp 0.2.0 doctor" in text


def test_cli_install_bad_home_returns_1(capsys, tmp_path):
    rc = main(["install", "--makehuman-home", str(tmp_path / "nope")])
    assert rc == 1
    assert "install failed" in capsys.readouterr().err
