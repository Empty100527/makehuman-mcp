#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
# 9_ai_mcp 共享状态(ai_mcp 配置 + 服务器引用 + JSON 消毒)。
# 配置文件: <用户数据目录>\ai_mcp.cfg(JSON,仿 socket.cfg),首次运行自动生成。
# 日志: makehuman.log(关键字 ai_mcp)。py3.7 纯标准库。
# ============================================================================
import os
import json
import getpath

# 默认配置;blender/converter/glb_out_root 仅导出 GLB 时使用,可按需改写
DEFAULT_CFG = {
    'enabled': True,
    'host': '127.0.0.1',
    'port': 12346,
    'max_width': 1280,
    'blender': r"F:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
    'converter': r"F:\xwy\IDKWTFFFF\tools\fbx2glb_makehuman.py",
    'glb_out_root': r"F:\xwy\IDKWTFFFF\1231231",
}

CFG_PATH = os.path.join(getpath.getPath(), 'ai_mcp.cfg')

CFG = dict(DEFAULT_CFG)
SERVER = None  # server.AiServer 实例,__init__.load() 赋值


def load_cfg():
    global CFG
    if os.path.isfile(CFG_PATH):
        try:
            with open(CFG_PATH, 'r', encoding='utf-8') as f:
                user = json.loads(f.read())
            if isinstance(user, dict):
                CFG = dict(DEFAULT_CFG)
                CFG.update(user)
        except Exception:
            # 配置损坏时回退默认值
            CFG = dict(DEFAULT_CFG)
    else:
        save_cfg()
    return CFG


def save_cfg():
    d = os.path.dirname(CFG_PATH)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with open(CFG_PATH, 'w', encoding='utf-8') as f:
        f.write(json.dumps(CFG, indent=4))


def jsonable(v, depth=0):
    """把返回值递归转成 json 可序列化的纯 python 类型(numpy 标量/Qt 对象兜底 str)。"""
    if depth > 6:
        return str(v)
    if v is None or isinstance(v, (bool, int)):
        return v
    if isinstance(v, float):
        try:
            f = float(v)
        except Exception:
            return str(v)
        if f != f or f in (float('inf'), float('-inf')):
            return str(f)
        return f
    if isinstance(v, str):
        return v
    if isinstance(v, bytes):
        return v.decode('utf-8', 'replace')
    if isinstance(v, dict):
        return {str(k): jsonable(x, depth + 1) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [jsonable(x, depth + 1) for x in v]
    if hasattr(v, 'item') and not hasattr(v, 'shape'):
        try:
            return jsonable(v.item(), depth)
        except Exception:
            pass
    if hasattr(v, 'tolist'):
        try:
            return jsonable(v.tolist(), depth)
        except Exception:
            pass
    return str(v)
