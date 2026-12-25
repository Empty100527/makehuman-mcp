#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
# 9_ai_mcp 的 op 实现。每个 handler 都在 MakeHuman 主线程执行
# (server.run_on_main 投递),返回值经 state.jsonable 消毒后回传。
# API 依据(1.3.0 源码已核对):
#   modifier: human.getModifier("group/name") / setValue / getMin/getMax /
#             applyAllTargets(update=True)(批量后只调一次)
#   相机:     G.app.modelCamera.setRotation/setZoomFactor/setPosition;
#             G.app.setTargetCamera(132, 8.7, animate=False)=脸特写(顶点132)
#   截图:     mh.grabScreen 自带同步 draw()(glmodule.py:87),无旧帧问题
#   资产穿戴: G.app.categories['Geometries'].tasksByName['hair'].proxyFileSelected
#   模型:     human.save/load;导出: 9_export_fbx.mh2fbx + Blender 管线
# ============================================================================
import os
import json
import base64
import importlib
import tempfile
import shutil
import subprocess
import traceback

import mh
import gui3d
import getpath
from core import G

from . import state

# ---------------------------------------------------------------------------
# 表:slot 名 -> human 的 proxy getter/setter、Geometries 任务视图任务名
SLOT_GETTERS = {
    'hair': 'getHairProxy',
    'eyes': 'getEyesProxy',
    'eyebrows': 'getEyebrowsProxy',
    'eyelashes': 'getEyelashesProxy',
    'teeth': 'getTeethProxy',
    'tongue': 'getTongueProxy',
}
SLOT_SETTERS = {
    'hair': 'setHairProxy',
    'eyes': 'setEyesProxy',
    'eyebrows': 'setEyebrowsProxy',
    'eyelashes': 'setEyelashesProxy',
    'teeth': 'setTeethProxy',
    'tongue': 'setTongueProxy',
}
# 任务视图任务名全小写(proxychooser 体系);mhapi 的 equip* 在 1.3.0 是坏的,勿用
SLOT_TASKS = {
    'hair': 'hair',
    'eyes': 'eyes',
    'eyebrows': 'eyebrows',
    'eyelashes': 'eyelashes',
    'teeth': 'teeth',
    'tongue': 'tongue',
    'clothes': 'clothes',
}
# mhapi 资产列举(纯路径 walk,安全)
MHAPI_LIST = {
    'hair': ('getAvailableSystemHair', 'getAvailableUserHair'),
    'clothes': ('getAvailableSystemClothes', 'getAvailableUserClothes'),
    'eyebrows': ('getAvailableSystemEyebrows', 'getAvailableUserEyebrows'),
    'eyelashes': ('getAvailableSystemEyelashes', 'getAvailableUserEyelashes'),
    'skin': ('getAvailableSystemSkins', 'getAvailableUserSkins'),
}

ASSET_TYPES = ('hair', 'clothes', 'eyes', 'eyebrows', 'eyelashes',
               'teeth', 'tongue', 'skin', 'pose')

CAMERA_PRESETS = {
    'front': (0.0, 0.0),
    'back': (0.0, 180.0),
    'right': (0.0, 90.0),
    'left': (0.0, -90.0),
    'top': (90.0, 0.0),
    'bottom': (-90.0, 0.0),
}


# ---------------------------------------------------------------------------
# 小工具

def _human():
    return G.app.selectedHuman


def _status_msg(msg):
    try:
        G.app.statusPersist(msg)
    except Exception:
        pass


def _file_entry(path):
    size = os.path.getsize(path) if os.path.isfile(path) else None
    return {'path': path,
            'size_mb': round(size / 1048576.0, 2) if size is not None else None}


def _walk_files(dirs, exts):
    out = []
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        for root, _subdirs, files in os.walk(d):
            for fn in files:
                if os.path.splitext(fn)[1].lower() in exts:
                    out.append(os.path.join(root, fn))
    return out


def _pose_taskview():
    cat = G.app.categories.get('Pose/Animate')
    if cat is None:
        return None
    return cat.tasksByName.get('Pose')


def _geo_taskview(task):
    cat = G.app.categories.get('Geometries')
    if cat is None:
        return None
    tbn = cat.tasksByName
    if task in tbn:
        return tbn[task]
    # 运行时任务名是首字母大写(Hair/Clothes/...),做一次大小写不敏感兜底
    low = dict((k.lower(), v) for k, v in tbn.items())
    return low.get(task.lower())


# ---------------------------------------------------------------------------
# 状态

def op_ping(params):
    return {'pong': True}


def op_get_status(params):
    human = _human()
    cam = G.app.modelCamera
    srv = state.SERVER
    return {
        'mh_version': mh.getVersionStr(),
        'modifiers_count': len(human.modifierNames),
        'height_cm': float(human.getHeightCm()),
        'camera': _camera_info(),
        'equipped': {t: _current_of(t) for t in
                     ('hair', 'eyes', 'eyebrows', 'eyelashes', 'teeth',
                      'tongue', 'clothes', 'skin')},
        'plugins': sorted(G.app.getLoadedPlugins()),
        'ai_mcp': {
            'listening': bool(srv is not None and getattr(srv, 'listening', False)),
            'host': state.CFG.get('host'),
            'port': state.CFG.get('port'),
            'version': state.PLUGIN_VERSION,
        },
    }


# ---------------------------------------------------------------------------
# Modifier(捏脸/改人)

def _modifier_info(m):
    full = m.fullName
    return {
        'name': full,
        'group': full.split('/')[0],
        # Modifier 无 getLabel();GUI 标签来源是 description(可能为空)
        'label': str(getattr(m, 'description', '') or getattr(m, 'name', '')),
        'value': float(m.getValue()),
        'min': float(m.getMin()),
        'max': float(m.getMax()),
    }


def op_list_modifiers(params):
    human = _human()
    group = params.get('group')
    search = (params.get('search') or '').lower()
    try:
        limit = int(params.get('limit', 500))
    except (TypeError, ValueError):
        limit = 500
    limit = max(1, min(limit, 5000))
    if group:
        mods = list(human.getModifiersByGroup(group))
        if not mods:
            raise ValueError('modifier 组不存在: %s (合法组见返回的 groups 字段,'
                             '是 fullName 首段,如 head / nose / macrodetails)' % group)
    else:
        mods = [human.getModifier(n) for n in human.modifierNames]
    total = len(mods)
    infos = []
    for m in mods:
        info = _modifier_info(m)
        if search and search not in info['name'].lower() \
                and search not in str(info['label']).lower():
            continue
        infos.append(info)
    matched = len(infos)
    return {
        'total': total,
        'matched': matched,
        'returned': min(matched, limit),
        'truncated': matched > limit,
        'groups': sorted(human.modifierGroups),
        'items': infos[:limit],
    }


def op_get_modifier(params):
    name = params.get('name')
    if not name:
        raise ValueError('需要 name 参数(fullName,格式 group/name)')
    human = _human()
    try:
        m = human.getModifier(name)
    except KeyError:
        raise ValueError('modifier 不存在: %s (用 list_modifiers 查询;'
                         '名字是 group/name 格式,如 head/head-age-decr|incr)' % name)
    info = _modifier_info(m)
    info['siblings'] = [x.fullName for x in human.getModifiersByGroup(info['group'])]
    return info


def op_set_modifiers(params):
    values = params.get('values')
    if not isinstance(values, dict) or not values:
        raise ValueError('values 必须是非空字典 {"group/name": 值}')
    apply = bool(params.get('apply', True))
    skip_deps = bool(params.get('skip_dependencies', False))
    human = _human()
    results, errors = {}, {}
    n = 0
    for name, v in values.items():
        try:
            m = human.getModifier(name)
        except KeyError:
            errors[name] = 'no such modifier'
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            errors[name] = 'value not a number: %r' % (v,)
            continue
        lo, hi = float(m.getMin()), float(m.getMax())
        old = float(m.getValue())
        v = max(lo, min(hi, v))
        m.setValue(v, skipDependencies=skip_deps)
        results[name] = {'old': old, 'new': float(v), 'min': lo, 'max': hi}
        n += 1
    applied = False
    if n:
        if apply:
            human.applyAllTargets(update=True)  # 重网格重操作,整批只调一次
            applied = True
        mh.redraw()
    out = {'applied': applied, 'changed': n,
           'results': results, 'errors': errors}
    if errors:
        _status_msg('AI: %d 项生效,%d 项名称无效' % (n, len(errors)))
    return out


def op_set_macro(params):
    human = _human()
    out = {}
    errors = {}

    def _clamp01(v):
        try:
            return max(0.0, min(1.0, float(v)))
        except (TypeError, ValueError):
            return None

    for key, setter in (('gender', 'setGender'), ('age', 'setAge'),
                        ('weight', 'setWeight'), ('muscle', 'setMuscle'),
                        ('height', 'setHeight')):
        if key in params and params[key] is not None:
            v = _clamp01(params[key])
            if v is None:
                errors[key] = 'not a number'
                continue
            getattr(human, setter)(v)
            out[key] = v
    eth = params.get('ethnicity')
    if isinstance(eth, dict):
        for k, v in eth.items():
            setter = 'set' + str(k).capitalize()
            if not hasattr(human, setter):
                errors['ethnicity.' + str(k)] = '无此族群(合法: caucasian/african/asian)'
                continue
            v = _clamp01(v)
            if v is None:
                errors['ethnicity.' + str(k)] = 'not a number'
                continue
            getattr(human, setter)(v)
            out['ethnicity.' + str(k)] = v
    if out:
        human.applyAllTargets(update=True)
        mh.redraw()
    return {'set': out, 'errors': errors}


def op_reset_modifiers(params):
    group = params.get('group')
    names = params.get('names')
    all_flag = bool(params.get('all'))
    if not (group or names or all_flag):
        raise ValueError('需要 group、names 或 all=true 之一(防止误重置全部)')
    human = _human()
    if names:
        mods = []
        for n in names:
            try:
                mods.append(human.getModifier(n))
            except KeyError:
                continue
    elif group:
        mods = list(human.getModifiersByGroup(group))
    else:
        mods = [human.getModifier(n) for n in human.modifierNames]
    count = 0
    for m in mods:
        m.resetValue()
        count += 1
    if count:
        human.applyAllTargets(update=True)
        mh.redraw()
    return {'reset': count}


def op_symmetry(params):
    d = params.get('direction', 'left')
    human = _human()
    if d == 'left':
        human.applySymmetryLeft()
    elif d == 'right':
        human.applySymmetryRight()
    else:
        raise ValueError("direction 必须是 'left' 或 'right'")
    human.applyAllTargets(update=True)
    mh.redraw()
    return {'symmetry': d}


# ---------------------------------------------------------------------------
# 相机

def _camera_info():
    cam = G.app.modelCamera
    rot = cam.getRotation()
    return {'inclination': float(rot[0]), 'rotation': float(rot[1]),
            'zoom': float(cam.zoomFactor), 'position': [float(x) for x in cam.getPosition()]}


def _set_rot(cam, inc, rot):
    old = cam.limitInclination
    cam.limitInclination = False  # top/bottom 需要 >±80°,临时放开
    cam.setRotation([float(inc), float(rot)])
    cam.limitInclination = old


def op_set_camera(params):
    cam = G.app.modelCamera
    if 'inclination' in params or 'rotation' in params:
        cur = cam.getRotation()
        inc = params.get('inclination', cur[0])
        rot = params.get('rotation', cur[1])
        _set_rot(cam, inc, rot)
    if 'zoom' in params:
        cam.setZoomFactor(float(params['zoom']))
    if 'position' in params:
        p = params['position']
        if not (isinstance(p, (list, tuple)) and len(p) == 3):
            raise ValueError('position 必须是 [x, y, z],范围约 -1..1')
        cam.setPosition([float(x) for x in p])
    mh.redraw()
    return _camera_info()


def _face_anchor():
    """脸部锚点(两眼之间)+ 朝向。优先用眼球代理几何,proxy 模型也稳;
    没戴眼时退化用 meshData 头部前上区质心(basemesh 专用顶点 132 不可靠)。"""
    import numpy as np
    human = _human()
    px = human.getEyesProxy()
    obj = getattr(px, 'object', None) if px is not None else None
    m = getattr(obj, 'mesh', None) if obj is not None else None
    if m is None and px is not None:
        # 兜底:按文件名在场景对象里找
        want = os.path.splitext(os.path.basename(px.file))[0]
        for o in G.app.objects:
            if os.path.splitext(os.path.basename(o.mesh.name))[0] == want:
                m = o.mesh
                break
    if m is not None and getattr(m, 'coord', None) is not None and len(m.coord):
        c = np.asarray(m.coord, dtype=np.float64)
        center = (c.max(axis=0) + c.min(axis=0)) * 0.5
        return center, (0.0, 0.0, 1.0)
    md = human.meshData
    c = np.asarray(md.coord, dtype=np.float64)
    ymin, ymax = float(c[:, 1].min()), float(c[:, 1].max())
    zmax = float(c[:, 2].max())
    sel = c[(c[:, 1] > ymax - 0.22 * (ymax - ymin)) & (c[:, 2] > 0.45 * zmax)]
    if len(sel):
        return sel.mean(axis=0), (0.0, 0.0, 1.0)
    return None, None


def op_camera_preset(params):
    name = params.get('preset', 'reset')
    zoom = params.get('zoom')
    cam = G.app.modelCamera
    if name == 'face':
        z = float(zoom) if zoom is not None else 8.7
        coord, direction = _face_anchor()
        if coord is not None:
            cam.focusOn(coord, direction, z, animate=False)
        else:
            G.app.setTargetCamera(132, z, animate=False)  # 最后退路
        mh.redraw()
        return _camera_info()
    if name in ('reset', 'full-body'):
        _set_rot(cam, 0.0, 0.0)
        cam.setPosition([0.0, 0.0, 0.0])
        cam.setZoomFactor(float(zoom) if zoom is not None else 1.0)
        mh.redraw()
        return _camera_info()
    if name not in CAMERA_PRESETS:
        raise ValueError('preset 必须是: front|back|left|right|top|bottom|face|reset,'
                         '或用 set_camera 直接给 inclination/rotation/zoom')
    inc, rot = CAMERA_PRESETS[name]
    _set_rot(cam, inc, rot)
    cam.setPosition([0.0, 0.0, 0.0])
    cam.setZoomFactor(float(zoom) if zoom is not None else 1.0)
    mh.redraw()
    return _camera_info()


def op_get_camera(params):
    return _camera_info()


# ---------------------------------------------------------------------------
# 截图

def op_screenshot(params):
    mainwin = getattr(G.app, 'mainwin', None)
    if mainwin is not None and mainwin.isMinimized():
        raise RuntimeError('MakeHuman 窗口已最小化,GL 上下文不可用,请恢复窗口后重试')
    square = bool(params.get('square'))
    if square:
        size = min(G.windowWidth, G.windowHeight)
        img = mh.grabScreen((G.windowWidth - size) // 2,
                            (G.windowHeight - size) // 2, size, size)
    else:
        img = mh.grabScreen(1, 1, G.windowWidth - 3, G.windowHeight - 3)
    max_width = params.get('max_width') or state.CFG.get('max_width', 1280)
    try:
        max_width = int(max_width)
    except (TypeError, ValueError):
        max_width = 1280
    max_width = max(64, min(max_width, 2560))
    if img.width > max_width:
        nh = max(1, int(round(img.height * max_width / float(img.width))))
        img = img.resized(max_width, nh, filter=1)  # bilinear
    outdir = os.path.join(getpath.getPath(), 'exports', 'ai_mcp')
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    fname = params.get('path') or os.path.join(outdir, 'latest.png')
    fdir = os.path.dirname(fname)
    if fdir and not os.path.isdir(fdir):
        os.makedirs(fdir)
    img.save(fname)
    with open(fname, 'rb') as f:
        data = f.read()
    return {'image_b64': base64.b64encode(data).decode('ascii'),
            'width': img.width, 'height': img.height,
            'path': fname, 'bytes': len(data)}


# ---------------------------------------------------------------------------
# 资产(发型/眼睛/眉/睫/牙/舌/服装/皮肤/姿势)

def _current_of(t):
    human = _human()
    if t in SLOT_GETTERS:
        px = getattr(human, SLOT_GETTERS[t])()
        return px.file if px is not None else None
    if t == 'clothes':
        return [px.file for px in human.clothesProxies.values()]
    if t == 'skin':
        m = human.material
        return getattr(m, 'filename', None) or getattr(m, 'name', None)
    return None


def op_list_assets(params):
    t = params.get('type')
    if t not in ASSET_TYPES:
        raise ValueError('type 必须是: %s' % ' | '.join(ASSET_TYPES))
    if t == 'pose':
        files = _walk_files([getpath.getDataPath('poses'),
                             getpath.getSysDataPath('poses')], {'.mhp', '.bvh'})
    elif t in ('eyes', 'teeth', 'tongue'):
        # 1.3.0 里这三类是 .mhpxy(编译代理),老格式 .mhclo 也收
        files = _walk_files([getpath.getDataPath(t), getpath.getSysDataPath(t)],
                            {'.mhclo', '.mhpxy'})
    else:
        g1, g2 = MHAPI_LIST[t]
        assets = G.app.mhapi.assets
        files = list(getattr(assets, g1)() or []) + list(getattr(assets, g2)() or [])
    items = [{'name': os.path.splitext(os.path.basename(p))[0], 'path': p}
             for p in sorted(set(files))]
    return {'type': t, 'count': len(items), 'items': items, 'current': _current_of(t)}


def _resolve_asset(t, src):
    if os.path.isabs(src) and os.path.isfile(src):
        return src
    data = op_list_assets({'type': t})
    items = data['items']
    low = src.lower()
    for it in items:
        if it['name'] == src or \
                os.path.normpath(it['path']).lower() == os.path.normpath(src).lower():
            return it['path']
    cand = [it for it in items if low in it['name'].lower()]
    if len(cand) == 1:
        return cand[0]['path']
    if len(cand) > 1:
        names = ', '.join(it['name'] for it in cand)[:300]
        raise ValueError('"%s" 匹配到多个 %s 资产: %s;请用完整名称' % (src, t, names))
    raise ValueError('找不到 %s 资产 "%s";用 list_assets(type=%s) 查看可用项'
                     % (t, src, t))


def op_wear_asset(params):
    t = params.get('type')
    if t not in ASSET_TYPES:
        raise ValueError('type 必须是: %s' % ' | '.join(ASSET_TYPES))
    src = params.get('path') or params.get('name')
    if not src:
        raise ValueError('需要 name 或 path 参数')
    path = _resolve_asset(t, src)
    human = _human()
    if t == 'skin':
        import material
        human.material = material.fromFile(path)
        mh.redraw()
        return {'type': t, 'worn': path, 'current': _current_of(t)}
    if t == 'pose':
        tv = _pose_taskview()
        if tv is None:
            raise RuntimeError('Pose 任务视图不可用(3_libraries_pose 插件被禁用?)')
        tv.loadPose(path)
        mh.redraw()
        return {'type': t, 'worn': path}
    tv = _geo_taskview(SLOT_TASKS[t])
    if tv is None:
        raise RuntimeError('%s 任务视图不可用(对应 chooser 插件被禁用?)' % t)
    tv.proxyFileSelected(path)  # 走 Action/撤销栈,自动适配人体
    mh.redraw()
    return {'type': t, 'worn': path, 'current': _current_of(t)}


def op_remove_asset(params):
    t = params.get('type')
    if t not in ASSET_TYPES:
        raise ValueError('type 必须是: %s' % ' | '.join(ASSET_TYPES))
    human = _human()
    if t == 'pose':
        tv = _pose_taskview()
        if tv is None:
            human.setPosed(False)
        else:
            tv.loadPose(None)  # resetToRestPose
        mh.redraw()
        return {'type': t, 'removed': 'pose'}
    if t in SLOT_SETTERS:
        # 走 chooser 任务视图卸载(会 removeObject 清掉网格);直接 setter
        # 只清 human 引用,会留孤儿网格继续渲染
        tv = _geo_taskview(SLOT_TASKS[t])
        if tv is not None and hasattr(tv, 'deselectProxy'):
            tv.deselectProxy(None)
        else:
            getattr(human, SLOT_SETTERS[t])(None)
        mh.redraw()
        return {'type': t, 'removed': t, 'current': None}
    if t == 'clothes':
        uuids = list(human.clothesProxies.keys())
        if params.get('all'):
            targets = uuids
        else:
            src = params.get('path') or params.get('name')
            if not src:
                raise ValueError('脱单件需要 name/path,或 all=true 全脱')
            low = str(src).lower()
            targets = []
            for u in uuids:
                px = human.clothesProxies.get(u)
                base = os.path.splitext(os.path.basename(px.file))[0].lower() if px else ''
                if u == src or low in base or base == low:
                    targets.append(u)
            if not targets:
                raise ValueError('没找到匹配的已穿服装 "%s";当前: %s'
                                 % (src, ', '.join(os.path.basename(p.file)
                                                   for p in human.clothesProxies.values())))
        tv = _geo_taskview('clothes')
        removed = []
        for u in targets:
            px = human.clothesProxies.get(u)
            name = os.path.basename(px.file) if px else u
            ok = False
            if tv is not None and px is not None and hasattr(tv, 'deselectProxy'):
                try:
                    tv.deselectProxy(px.file)  # 正规卸载: removeObject + 撤销栈
                    ok = True
                except Exception:
                    ok = False
            if not ok:
                human.removeClothesProxy(u)  # 兜底(可能留孤儿网格)
            removed.append(name)
        mh.redraw()
        return {'type': t, 'removed': removed, 'remaining': _current_of('clothes')}
    raise ValueError('type 不支持脱下: %s' % t)


def op_get_outfit(params):
    human = _human()
    out = {t: _current_of(t) for t in
           ('hair', 'eyes', 'eyebrows', 'eyelashes', 'teeth', 'tongue',
            'clothes', 'skin')}
    out['posed'] = bool(getattr(human, 'isPosed', lambda: False)())
    return out


# ---------------------------------------------------------------------------
# .mhm 模型存取

def _model_path(src, ext):
    src = str(src)
    if os.path.isabs(src):
        return src if os.path.splitext(src)[1] else src + ext
    if '/' in src or '\\' in src:
        return os.path.join(getpath.getPath('models'), src) \
            if os.path.splitext(src)[1] else \
            os.path.join(getpath.getPath('models'), src + ext)
    return os.path.join(getpath.getPath('models'), src + ext)


def op_save_model(params):
    name = params.get('name')
    if not name:
        raise ValueError('需要 name(模型名,不含扩展名)')
    path = _model_path(name, '.mhm')
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    _human().save(path)
    return {'saved': path, 'height_cm': float(_human().getHeightCm())}


def op_load_model(params):
    src = params.get('name') or params.get('path')
    if not src:
        raise ValueError('需要 name 或 path')
    path = _model_path(src, '.mhm')
    if not os.path.isfile(path):
        raise ValueError('模型文件不存在: %s (用 list_models 查看)' % path)
    human = _human()
    human.load(path, update=True)
    mh.redraw()
    return {'loaded': path, 'height_cm': float(human.getHeightCm()),
            'outfit': op_get_outfit({})}


def op_list_models(params):
    d = getpath.getPath('models')
    out = []
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith('.mhm'):
                p = os.path.join(d, fn)
                out.append({'name': os.path.splitext(fn)[0], 'path': p,
                            'size_kb': round(os.path.getsize(p) / 1024.0, 1)})
    return {'dir': d, 'count': len(out), 'items': out}


# ---------------------------------------------------------------------------
# 导出(obj / fbx / glb;glb 转换在服务器线程跑,见 server.py)

def _export_fbx(human, fbx_path):
    """编程导出 FBX(对齐 GUI 导出默认: binary/cm/脚落地),照抄 9_send_to_editor。"""
    exp = importlib.import_module('9_export_fbx')
    mh2fbx = importlib.import_module('9_export_fbx.mh2fbx')
    cfg = exp.FbxConfig()
    cfg.setHuman(human)
    cfg.feetOnGround = True
    cfg.scale = 100.0          # 米→厘米,转换脚本会自动归一回米
    cfg.unit = 'centimeter'
    cfg.binary = True
    cfg.setupTexFolder(fbx_path)
    mh2fbx.exportFbx(fbx_path, cfg)


def _prepare_fbxs(human, want_nc, want_c):
    """【主线程】白膜(nc)= 卸发+脱衣导出再穿回;返回 (tmpdir, [(tag, fbx)])。"""
    tmpdir = tempfile.mkdtemp(prefix='ai_mcp_export_')
    jobs = []
    if want_nc:
        old_hair = human.getHairProxy()
        old_clothes = list(human.clothesProxies.items())
        try:
            if old_hair is not None:
                human.setHairProxy(None)
            for uuid, _px in old_clothes:
                human.removeClothesProxy(uuid)
            fbx = os.path.join(tmpdir, 'nc.fbx')
            _export_fbx(human, fbx)
        finally:
            if old_hair is not None:
                human.setHairProxy(old_hair)
            for uuid, px in old_clothes:
                human.addClothesProxy(px)
        jobs.append(('nc', fbx))
    if want_c:
        fbx = os.path.join(tmpdir, 'c.fbx')
        _export_fbx(human, fbx)
        jobs.append(('c', fbx))
    return tmpdir, jobs


def op_export_model(params):
    fmt = (params.get('format') or 'obj').lower()
    name = (params.get('name') or 'model').strip() or 'model'
    bad = '<>:"/\\|?*'
    name = ''.join('_' if ch in bad or ord(ch) < 32 else ch for ch in name)
    human = _human()
    if fmt == 'obj':
        out_dir = params.get('out_dir') or getpath.getPath('exports')
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)
        path = os.path.join(out_dir, name + '.obj')
        import wavefront
        wavefront.writeObjFile(path, human.mesh)
        return {'format': 'obj', 'files': [_file_entry(path)]}
    if fmt == 'fbx':
        out_dir = params.get('out_dir') or getpath.getPath('exports')
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)
        path = os.path.join(out_dir, name + '.fbx')
        _export_fbx(human, path)
        return {'format': 'fbx', 'files': [_file_entry(path)]}
    if fmt == 'glb':
        want_nc = bool(params.get('nc', False))
        want_c = bool(params.get('c', True))
        if not (want_nc or want_c):
            raise ValueError('nc 与 c 至少要一个 true(nc=白膜脱衣, c=带衣)')
        tmpdir, jobs = _prepare_fbxs(human, want_nc, want_c)
        # 返回特殊标记,由 server 在后台线程跑 Blender 转换(不碰 Qt)
        return {'_glb_phase': {'tmpdir': tmpdir, 'jobs': jobs, 'name': name,
                               'out_dir': params.get('out_dir')}}
    raise ValueError('format 必须是 obj | fbx | glb')


# ---------------------------------------------------------------------------
# 插件管理

def op_list_plugins(params):
    return {'plugins': sorted(G.app.getLoadedPlugins())}


def op_load_plugin(params):
    name = params.get('name')
    if not name:
        raise ValueError('需要 name(插件名,如 7_targets)')
    if name in G.app.getLoadedPlugins():
        return {'loaded': False, 'msg': '插件 %s 已加载' % name}
    location = None
    for base in (getpath.getSysPath('plugins'), getpath.getPath('plugins')):
        d = os.path.join(base, name)
        if os.path.isfile(os.path.join(d, '__init__.py')):
            location = os.path.join(d, '__init__.py')
            break
        f = os.path.join(base, name + '.py')
        if os.path.isfile(f):
            location = f
            break
    if location is None:
        raise ValueError('在插件目录里找不到 %s(支持 X_name.py 或 X_name\\__init__.py)'
                         % name)
    ok = G.app.loadPlugin(name, location)
    if not ok:
        raise RuntimeError('loadPlugin(%s) 失败(插件内部异常,详见 makehuman.log)' % name)
    return {'loaded': True, 'name': name,
            'plugins': sorted(G.app.getLoadedPlugins())}


# ---------------------------------------------------------------------------
# run_python 逃生舱(主线程执行,等价本地代码执行权限)

def op_run_python(params):
    import io
    import contextlib
    code = params.get('code')
    if not code:
        raise ValueError('需要 code(Python 语句或表达式)')
    env = {'G': G, 'mh': mh, 'gui3d': gui3d, 'app': G.app, 'human': _human(),
           'os': os, 'json': json, 'importlib': importlib, 'getpath': getpath,
           '__name__': 'ai_mcp_run_python'}
    buf_out, buf_err = io.StringIO(), io.StringIO()
    result = None
    err = None
    tb = None
    try:
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            try:
                result = eval(code, env)  # 单表达式 → 返回值
            except SyntaxError:
                exec(compile(code, '<ai_mcp>', 'exec'), env)
    except Exception as e:
        err = '%s: %s' % (type(e).__name__, e)
        tb = traceback.format_exc()
    if err is None and params.get('redraw', True):
        mh.redraw()
    out = {'result': None if result is None else state.jsonable(result),
           'stdout': buf_out.getvalue(), 'stderr': buf_err.getvalue()}
    if err is not None:
        out['error'] = err
        out['traceback'] = tb
    return out


# ---------------------------------------------------------------------------
# op 表:名字 -> (handler, 超时秒)

OPS = {
    'ping': (op_ping, 10),
    'get_status': (op_get_status, 15),

    'list_modifiers': (op_list_modifiers, 20),
    'get_modifier': (op_get_modifier, 10),
    'set_modifiers': (op_set_modifiers, 60),
    'set_macro': (op_set_macro, 60),
    'reset_modifiers': (op_reset_modifiers, 60),
    'symmetry': (op_symmetry, 60),

    'set_camera': (op_set_camera, 10),
    'camera_preset': (op_camera_preset, 10),
    'get_camera': (op_get_camera, 10),

    'screenshot': (op_screenshot, 60),

    'list_assets': (op_list_assets, 30),
    'wear_asset': (op_wear_asset, 60),
    'remove_asset': (op_remove_asset, 60),
    'get_outfit': (op_get_outfit, 10),

    'save_model': (op_save_model, 60),
    'load_model': (op_load_model, 60),
    'list_models': (op_list_models, 10),

    'export_model': (op_export_model, 180),   # obj/fbx 主线程段;glb 转换段见 server
    'list_plugins': (op_list_plugins, 10),
    'load_plugin': (op_load_plugin, 30),
    'run_python': (op_run_python, 120),
}
