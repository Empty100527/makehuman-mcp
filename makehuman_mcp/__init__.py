# -*- coding: utf-8 -*-
"""makehuman-mcp: MCP server + Windows installer/diagnostics CLI.

Without arguments the console script runs the MCP server over stdio
(``stdio`` <-> ``NDJSON over TCP 127.0.0.1:12346`` <-> MakeHuman plugin
``9_ai_mcp``). Subcommands:

    makehuman-mcp                 run the MCP server (stdio)
    makehuman-mcp install         deploy the plugin, patch MakeHuman, write config
    makehuman-mcp doctor          check the local installation and live bridge
    makehuman-mcp --version
"""
from __future__ import annotations

import argparse
import json
import sys

__version__ = "0.2.0"

from .client import MHClient, MHError, MHConnectionError  # noqa: E402,F401


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="makehuman-mcp",
        description="MCP server for MakeHuman Community 1.3 (run without arguments to start the MCP server).",
    )
    parser.add_argument("--version", action="version", version="makehuman-mcp " + __version__)
    sub = parser.add_subparsers(dest="command")

    p_install = sub.add_parser(
        "install",
        help="deploy the MakeHuman plugin, apply the depth patch and configure ai_mcp.cfg",
    )
    p_install.add_argument("--makehuman-home", default=None,
                           help="MakeHuman install directory (contains makehuman/ and mhstartwrapper.py)")
    p_install.add_argument("--dry-run", action="store_true",
                           help="report what would change without writing anything")

    p_doctor = sub.add_parser("doctor", help="check MakeHuman, plugin, patch, config, Blender and bridge")
    p_doctor.add_argument("--json", action="store_true", dest="as_json",
                          help="print the full report as JSON")
    p_doctor.add_argument("--offline", action="store_true",
                          help="skip the live bridge ping")
    return parser


def _run_install(args: argparse.Namespace) -> int:
    from .installer import InstallError, format_report, install

    try:
        report = install(makehuman_home=args.makehuman_home, dry_run=args.dry_run)
    except InstallError as exc:
        print("install failed: %s" % exc, file=sys.stderr)
        return 1
    print(format_report(report))
    return 0


def _run_doctor(args: argparse.Namespace) -> int:
    from .doctor import format_doctor, run_doctor

    report = run_doctor(ping=not args.offline)
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_doctor(report))
    return 0 if report.get("ok") else 1


def main(argv=None):
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list:
        from .tools import build_mcp

        build_mcp().run()  # stdio
        return 0
    parser = _build_parser()
    ns = parser.parse_args(args_list)
    if ns.command == "install":
        return _run_install(ns)
    if ns.command == "doctor":
        return _run_doctor(ns)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
