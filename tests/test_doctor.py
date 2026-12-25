# -*- coding: utf-8 -*-
"""Tests for makehuman_mcp.doctor (offline checks + bridge probe)."""
import json
import socket
import threading

from makehuman_mcp import discovery, doctor, installer


def _by_id(report):
    return {item["id"]: item for item in report["checks"]}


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


def _installed_env(tmp_path, monkeypatch):
    home = _fake_home(tmp_path / "MakeHuman")
    user_dir = tmp_path / "userdata"
    blender = tmp_path / "blender.exe"
    blender.write_bytes(b"")
    monkeypatch.setenv("MH_MAKEHUMAN_HOME", str(home))
    monkeypatch.setenv("MH_MCP_USER_DIR", str(user_dir))
    monkeypatch.setenv("MH_MCP_BLENDER", str(blender))
    installer.install()
    return {"home": home, "user_dir": user_dir, "blender": blender}


def _free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def test_doctor_all_green_after_install(tmp_path, monkeypatch):
    env = _installed_env(tmp_path, monkeypatch)
    report = doctor.run_doctor(ping=False)
    checks = _by_id(report)
    assert report["version"] == "0.2.0"
    assert report["ok"] is True
    assert report["summary"]["fail"] == 0
    for check_id in ("makehuman", "user_data", "plugin", "depth_patch", "config",
                     "converter", "blender"):
        assert checks[check_id]["status"] == "ok", checks[check_id]
    assert env["home"] == discovery.find_makehuman_home()
    assert report["effective"]["blender"] == str(env["blender"])
    assert report["effective"]["converter"].endswith("fbx2glb_makehuman.py")
    assert report["effective"]["glb_out_root"] == str(env["user_dir"] / "exports" / "ai_mcp")

    text = doctor.format_doctor(report)
    assert "makehuman-mcp 0.2.0 doctor" in text
    assert "0 failed" in text
    json.dumps(report)  # must be JSON-serialisable


def test_doctor_fails_without_makehuman(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "find_makehuman_home", lambda env=None: None)
    monkeypatch.setenv("MH_MCP_USER_DIR", str(tmp_path / "user"))
    report = doctor.run_doctor(ping=False)
    checks = _by_id(report)
    assert report["ok"] is False
    assert checks["makehuman"]["status"] == "fail"
    assert checks["plugin"]["status"] == "fail"
    assert checks["depth_patch"]["status"] == "fail"
    assert checks["converter"]["status"] == "fail"


def test_doctor_warns_when_blender_missing(tmp_path, monkeypatch):
    _installed_env(tmp_path, monkeypatch)
    monkeypatch.setattr(discovery, "find_blender", lambda env=None, configured=None: None)
    report = doctor.run_doctor(ping=False)
    checks = _by_id(report)
    assert checks["blender"]["status"] == "warn"
    assert report["ok"] is True
    assert report["effective"]["blender"] == ""


def test_doctor_detects_patch_missing_and_version_mismatch(tmp_path, monkeypatch):
    env = _installed_env(tmp_path, monkeypatch)
    glmodule = env["home"] / "makehuman" / "lib" / "glmodule.py"
    glmodule.write_text(
        "def drawBegin():\n    glClearColor(0, 0, 0, 1)\n"
        "    glClear(GL_DEPTH_BUFFER_BIT | GL_COLOR_BUFFER_BIT)\n\n"
        "def drawEnd():\n    pass\n",
        encoding="utf-8",
    )
    (env["home"] / "makehuman" / "plugins" / installer.PLUGIN_NAME / "state.py").write_text(
        "PLUGIN_VERSION = '0.0.1'\n", encoding="utf-8"
    )
    checks = _by_id(doctor.run_doctor(ping=False))
    assert checks["depth_patch"]["status"] == "fail"
    assert checks["plugin"]["status"] == "warn"
    assert checks["plugin"]["plugin_version"] == "0.0.1"


def test_doctor_fails_on_corrupt_cfg_and_missing_converter(tmp_path, monkeypatch):
    env = _installed_env(tmp_path, monkeypatch)
    cfg_path = env["user_dir"] / "ai_mcp.cfg"
    cfg_path.write_text("{broken", encoding="utf-8")
    checks = _by_id(doctor.run_doctor(ping=False))
    assert checks["config"]["status"] == "fail"
    # The bundled converter is still found next to the deployed plugin.
    assert checks["converter"]["status"] == "ok"

    env["user_dir"].joinpath("ai_mcp.cfg").write_text(json.dumps({}), encoding="utf-8")
    (env["home"] / "makehuman" / "plugins" / installer.PLUGIN_NAME / "fbx2glb_makehuman.py").unlink()
    checks = _by_id(doctor.run_doctor(ping=False))
    assert checks["plugin"]["status"] == "fail"
    assert checks["converter"]["status"] == "fail"


def test_doctor_bridge_offline_is_warning(tmp_path, monkeypatch):
    _installed_env(tmp_path, monkeypatch)
    monkeypatch.setenv("MH_MCP_PORT", str(_free_port()))
    report = doctor.run_doctor(ping=True)
    checks = _by_id(report)
    assert checks["bridge"]["status"] == "warn"
    assert "not reachable" in checks["bridge"]["message"]
    assert report["ok"] is True


def test_doctor_bridge_online_is_ok(tmp_path, monkeypatch):
    _installed_env(tmp_path, monkeypatch)
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def serve():
        try:
            conn, _ = srv.accept()
            buf = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if b"\n" in buf:
                    line = buf.split(b"\n", 1)[0]
                    req = json.loads(line.decode("utf-8"))
                    conn.sendall((json.dumps({"id": req["id"], "ok": True,
                                              "data": {"pong": True}}) + "\n").encode("utf-8"))
                    break
            conn.close()
        except OSError:
            pass
        finally:
            srv.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    monkeypatch.setenv("MH_MCP_PORT", str(port))
    report = doctor.run_doctor(ping=True)
    thread.join(timeout=3)
    checks = _by_id(report)
    assert checks["bridge"]["status"] == "ok"
    assert report["ok"] is True
