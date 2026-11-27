# -*- coding: utf-8 -*-
"""makehuman-mcp:MCP 服务器入口(stdio)。

架构:Claude Code ──stdio──> 本服务器 ──NDJSON/TCP 127.0.0.1:12346──>
MakeHuman 插件 9_ai_mcp(主线程执行操作)。
"""
from .client import MHClient, MHError, MHConnectionError  # noqa: F401


def main():
    from .tools import build_mcp
    mcp = build_mcp()
    mcp.run()  # stdio


if __name__ == '__main__':
    main()
