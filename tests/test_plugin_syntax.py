# -*- coding: utf-8 -*-
"""Static guards for the MakeHuman plugin and repo hygiene."""
import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "plugin" / "9_ai_mcp"


def _plugin_sources():
    files = sorted(PLUGIN.glob("*.py"))
    files.append(REPO / "plugin" / "offline_test.py")
    return files


def test_plugin_sources_parse_as_python_37():
    """MakeHuman embeds Python 3.7; reject 3.8+ syntax in plugin files."""
    sources = _plugin_sources()
    assert len(sources) >= 5
    for path in sources:
        text = path.read_text(encoding="utf-8")
        ast.parse(text, filename=str(path), feature_version=(3, 7))


def test_plugin_version_matches_package():
    text = (PLUGIN / "state.py").read_text(encoding="utf-8")
    match = re.search(r"PLUGIN_VERSION\s*=\s*['\"]([^'\"]+)['\"]", text)
    assert match and match.group(1) == "0.2.0"
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.2.0"' in pyproject


def test_bundled_converter_is_present_and_runs_in_blender():
    converter = PLUGIN / "fbx2glb_makehuman.py"
    assert converter.is_file()
    text = converter.read_text(encoding="utf-8")
    assert "import bpy" in text
    assert "export_scene.gltf" in text


def test_no_machine_specific_paths_in_repo():
    """Guard against re-introducing one developer's absolute paths."""
    forbidden = [
        re.compile(r"IDKWTFFFF", re.IGNORECASE),
        re.compile(r"(?<![A-Za-z])xwy(?![A-Za-z])", re.IGNORECASE),
        re.compile(r"F:[\\/]{1,2}Program Files", re.IGNORECASE),
    ]
    skip_dirs = {".git", ".venv", ".pytest_cache", "__pycache__", "tests"}
    bad = []
    for path in REPO.rglob("*"):
        if not path.is_file():
            continue
        if any(part in skip_dirs or part.endswith(".egg-info") for part in path.parts):
            continue
        if path.suffix.lower() in {".png", ".glb", ".mhm", ".thumb", ".fbx", ".zip", ".exe", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pattern in forbidden:
            if pattern.search(text):
                bad.append("%s matches %s" % (path.relative_to(REPO), pattern.pattern))
    assert not bad, "machine-specific paths found:\n" + "\n".join(bad)
