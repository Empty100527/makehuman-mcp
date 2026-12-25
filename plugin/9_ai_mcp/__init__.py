#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
# 9_ai_mcp: AI 操控 MakeHuman 的 MCP 桥(本地 TCP JSON 服务)。
# 外部 MCP 服务器 makehuman-mcp(本仓库)经此插件驱动
# 捏脸/资产/相机/截图/模型存取/导出/插件管理/run_python。
# 配置: <用户数据目录>\ai_mcp.cfg(JSON,首次运行自动生成);
# 日志: makehuman.log(关键字 ai_mcp);py3.7 纯标准库。
# 安装: 本目录整体复制到 <MakeHuman 安装目录>\makehuman\plugins\ 下
#       (或在仓库里运行 `makehuman-mcp install`,会同时打 glmodule 深度补丁)。
# ============================================================================
import log

from . import state
from .server import AiServer

__version__ = state.PLUGIN_VERSION


def load(app):
    cfg = state.load_cfg()
    log.message('ai_mcp: plugin version %s', __version__)
    if not cfg.get('enabled', True):
        log.message('ai_mcp: enabled=false,跳过启动(ai_mcp.cfg)')
        return
    host = cfg.get('host', '127.0.0.1')
    port = int(cfg.get('port', 12346))
    server = AiServer(host, port)
    state.SERVER = server
    server.start()
    log.message('ai_mcp: loaded (host=%s port=%s)', host, port)


def unload(app):
    server = state.SERVER
    if server is not None:
        server.stop()
        server.join(timeout=3.0)
        state.SERVER = None
    try:
        state.save_cfg()
    except Exception:
        pass
    log.message('ai_mcp: unloaded')
