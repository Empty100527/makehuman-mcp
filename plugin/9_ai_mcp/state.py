#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
# 9_ai_mcp 共享状态(ai_mcp 配置 + 服务器引用 + JSON 消毒)。
# 配置文件: <用户数据目录>\ai_mcp.cfg(JSON,仿 socket.cfg),首次运行自动生成;
# 空值表示自动解析:
#   blender      -> 环境变量 MH_MCP_BLENDER 或自动探测系统里的 Blender
#   converter    -> 插件目录自带的 fbx2glb_makehuman.py
#   glb_out_root -> <用户数据目录>\exports\ai_mcp
# 日志: makehuman.log(关键字 ai_mcp)。py3.7 纯标准库。
# ============================================================================
import os
import json
import shutil
import string
import getpath

PLUGIN_VERSION = '0.2.0'

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED_CONVERTER = os.path.join(PLUGIN_DIR, 'fbx2glb_makehuman.py')

# 默认配置;空字符串 = 自动解析(见 resolve_export_paths)
DEFAULT_CFG = {
    'enabled': True,
    'host': '127.0.0.1',
    'port': 12346,
    'max_width': 1280,
    'blender': '',
    'converter': '',
    'glb_out_root': '',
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


# ---------------------------------------------------------------------------
# 导出路径解析(配置空值时自动探测;不写回配置,纯函数便于离线测试)

def _is_file(path):
    try:
        return bool(path) and isinstance(path, str) and os.path.isfile(path)
    except Exception:
        return False


def _blender_version_key(path):
    """按所在目录名里的数字做自然排序: 'Blender 5.2' -> (5, 2)。"""
    folder = os.path.basename(os.path.dirname(path))
    nums = []
    cur = ''
    for ch in folder:
        if ch.isdigit():
            cur += ch
        elif cur:
            nums.append(int(cur))
            cur = ''
    if cur:
        nums.append(int(cur))
    return tuple(nums)


def _autodetect_blender():
    """Best-effort Blender lookup (Windows common paths + PATH)."""
    found = []
    for name in ('blender', 'blender.exe'):
        hit = shutil.which(name)
        if hit:
            found.append(hit)
    roots = []
    for key in ('ProgramFiles', 'ProgramFiles(x86)'):
        val = os.environ.get(key)
        if val:
            roots.append(val)
    try:
        for letter in string.ascii_uppercase:
            root = letter + ':\\'
            if os.path.isdir(root):
                pf = os.path.join(root, 'Program Files')
                if os.path.isdir(pf) and pf not in roots:
                    roots.append(pf)
    except Exception:
        pass
    exe_names = ('blender.exe', 'blender')
    for root in roots:
        base = os.path.join(root, 'Blender Foundation')
        try:
            names = sorted(os.listdir(base))
        except Exception:
            continue
        for name in names:
            for exe in exe_names:
                cand = os.path.join(base, name, exe)
                if os.path.isfile(cand):
                    found.append(cand)
    if not found:
        return ''
    found = sorted(set(found), key=lambda p: (_blender_version_key(p), p), reverse=True)
    return found[0]


def resolve_blender(cfg=None):
    cfg = CFG if cfg is None else cfg
    env_path = os.environ.get('MH_MCP_BLENDER')
    if _is_file(env_path):
        return env_path
    configured = cfg.get('blender')
    if _is_file(configured):
        return configured
    return _autodetect_blender()


def resolve_converter(cfg=None):
    cfg = CFG if cfg is None else cfg
    configured = cfg.get('converter')
    if _is_file(configured):
        return configured
    if _is_file(BUNDLED_CONVERTER):
        return BUNDLED_CONVERTER
    return ''


def resolve_glb_out_root(cfg=None):
    cfg = CFG if cfg is None else cfg
    configured = cfg.get('glb_out_root')
    if configured:
        return configured
    try:
        exports = getpath.getPath('exports')
    except Exception:
        exports = os.path.join(getpath.getPath(), 'exports')
    return os.path.join(exports, 'ai_mcp')


def resolve_export_paths(cfg=None):
    cfg = CFG if cfg is None else cfg
    return {
        'blender': resolve_blender(cfg),
        'converter': resolve_converter(cfg),
        'glb_out_root': resolve_glb_out_root(cfg),
    }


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
