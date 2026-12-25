## Summary

<!-- What problem does this solve, and how? Link related issues. -->

## Changes

- 

## Testing

<!-- Paste commands and results. -->

- [ ] `uv run pytest tests -q` passes
- [ ] Plugin offline suite passes with MakeHuman's Python 3.7:
      `& "<MakeHuman>\Python\python.exe" plugin\offline_test.py`
- [ ] Live check performed if behaviour touches the MakeHuman bridge: `e2e_check.py` / `run_demo.py`

## Checklist

- [ ] Plugin files remain Python 3.7 compatible (`tests/test_plugin_syntax.py` passes)
- [ ] No machine-specific absolute paths added
- [ ] Existing MCP tool names/signatures/response fields stay backwards compatible
- [ ] Docs updated (`README.md`, `README.zh-CN.md`, `SKILL.md`, `CHANGELOG.md` as applicable)
- [ ] No generated binaries / secrets committed
