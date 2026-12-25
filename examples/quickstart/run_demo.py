# -*- coding: utf-8 -*-
"""Build the quickstart demo character with makehuman-mcp and save its artifacts.

MakeHuman must be running with plugin 9_ai_mcp loaded (see README).
Run from the repository root:

    uv run python examples/quickstart/run_demo.py
    uv run python examples/quickstart/run_demo.py --out-dir examples/quickstart --no-glb

Outputs (in --out-dir):
    demo_character.mhm   MakeHuman model with all modifiers / outfit / camera
    demo_face.png        face close-up screenshot from MakeHuman's viewport
    demo_full_body.png   full-body screenshot
    demo_character.glb   FBX -> Blender -> GLB export (unless --no-glb)
    demo_manifest.json   what was requested, what came back, file sizes
"""
import argparse
import base64
import json
import os
import shutil
import sys
import time
from pathlib import Path

from makehuman_mcp.client import MHClient, MHError

MODEL_NAME = "makehuman_mcp_demo"

FACE_MODIFIERS = {
    "head/head-oval": 0.65,
    "head/head-age-decr|incr": -0.25,
    "nose/nose-width1-decr|incr": -0.20,
    "nose/nose-scale-vert-decr|incr": -0.15,
    "mouth/mouth-scale-horiz-decr|incr": -0.10,
    "chin/chin-width-decr|incr": -0.25,
    "chin/chin-height-decr|incr": -0.10,
}


def step(client, name, op, params=None, timeout=60):
    try:
        data = client.request(op, params or {}, timeout=timeout)
    except MHError as exc:
        raise SystemExit("FAILED at %s: %s" % (name, exc))
    print("[ok] %s" % name, flush=True)
    return data


def save_png(client, path, width=900, square=False):
    data = client.request("screenshot", {"max_width": width, "square": square,
                                         "path": str(path)}, timeout=60)
    path.write_bytes(base64.b64decode(data["image_b64"]))
    print("[ok] screenshot %dx%d -> %s" % (data["width"], data["height"], path), flush=True)
    return {"file": path.name, "width": data["width"], "height": data["height"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--no-glb", action="store_true", help="skip the GLB export")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    client = MHClient(host=args.host, port=args.port, connect_timeout=3.0)
    manifest = {"model": MODEL_NAME, "artifacts": {}}

    st = step(client, "status", "get_status", timeout=15)
    manifest["plugin_version"] = (st.get("ai_mcp") or {}).get("version")

    # Start from a clean default human, then shape it.
    step(client, "reset modifiers", "reset_modifiers", {"all": True}, timeout=60)
    step(client, "set macro", "set_macro", {
        "gender": 0.0, "age": 0.38, "height": 0.50, "weight": 0.42, "muscle": 0.40,
        "ethnicity": {"asian": 0.60, "caucasian": 0.40, "african": 0.0},
    }, timeout=60)
    mod_result = step(client, "set face modifiers", "set_modifiers",
                      {"values": FACE_MODIFIERS, "apply": True}, timeout=60)
    manifest["modifiers_requested"] = FACE_MODIFIERS
    manifest["modifiers_result"] = {
        "changed": mod_result.get("changed"),
        "errors": mod_result.get("errors"),
    }
    step(client, "symmetry", "symmetry", {"direction": "left"}, timeout=60)

    # Fresh outfit. remove_asset on a single-slot type clears it; clothes use all=True.
    for slot in ("hair", "clothes", "pose"):
        step(client, "clear %s" % slot, "remove_asset", {"type": slot, "all": True}, timeout=60)
    step(client, "wear skin", "wear_asset", {"type": "skin", "name": "young_asian_female"}, timeout=60)
    step(client, "wear eyes", "wear_asset", {"type": "eyes", "name": "high-poly"}, timeout=60)
    step(client, "wear hair", "wear_asset", {"type": "hair", "name": "ponytail01"}, timeout=60)
    step(client, "wear clothes", "wear_asset",
         {"type": "clothes", "name": "female_casualsuit01"}, timeout=60)
    step(client, "wear shoes", "wear_asset", {"type": "clothes", "name": "shoes01"}, timeout=60)
    outfit = step(client, "outfit", "get_outfit", timeout=10)
    manifest["outfit"] = outfit

    # Face close-up, then full body.
    step(client, "camera face", "camera_preset", {"preset": "face"}, timeout=10)
    manifest["artifacts"]["face_png"] = save_png(
        client, out_dir / "demo_face.png", width=900, square=True)
    step(client, "camera full body", "camera_preset", {"preset": "full-body", "zoom": 1.15}, timeout=10)
    step(client, "camera quarter turn", "set_camera", {"rotation": 22.0}, timeout=10)
    manifest["artifacts"]["full_body_png"] = save_png(
        client, out_dir / "demo_full_body.png", width=900)

    saved = step(client, "save model", "save_model", {"name": MODEL_NAME}, timeout=60)
    mhm_target = out_dir / "demo_character.mhm"
    shutil.copyfile(saved["saved"], str(mhm_target))
    manifest["model_height_cm"] = round(float(saved.get("height_cm") or 0.0), 1)
    manifest["artifacts"]["mhm"] = {"file": mhm_target.name,
                                    "size_bytes": mhm_target.stat().st_size}

    if not args.no_glb:
        t0 = time.time()
        exported = step(client, "export glb", "export_model",
                        {"format": "glb", "name": MODEL_NAME, "c": True}, timeout=300)
        manifest["glb_seconds"] = round(time.time() - t0, 1)
        files = exported.get("files") or []
        if files:
            src = Path(files[0]["path"])
            glb_target = out_dir / "demo_character.glb"
            shutil.copyfile(str(src), str(glb_target))
            manifest["artifacts"]["glb"] = {
                "file": glb_target.name,
                "size_bytes": glb_target.stat().st_size,
                "size_mb": round(glb_target.stat().st_size / 1048576.0, 2),
            }
            print("[ok] GLB %s (%.2f MB)" % (glb_target, glb_target.stat().st_size / 1048576.0),
                  flush=True)

    manifest_path = out_dir / "demo_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[ok] manifest -> %s" % manifest_path, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
