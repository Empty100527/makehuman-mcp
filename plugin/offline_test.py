#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
# 9_ai_mcp 离线验证(不开 MakeHuman):
#   1) 桩掉 mh/log/getpath/core/gui3d 后按 MakeHuman 同款方式导入插件包
#   2) 真实 TCP 往返:ping / set_modifiers 钳位 / 未知op / 坏json / 半包+粘包
#   3) 纯逻辑: jsonable 消毒 / 截图降采样 / convert_glbs 前置检查 / run_python
# 运行: "<MakeHuman 安装目录>\Python\python.exe" plugin\offline_test.py  (需要 py3.7 兼容)
# ============================================================================
import os
import sys
import json
import time
import types
import socket
import shutil
import tempfile
import threading
import importlib.util
import traceback as tb_mod

import numpy as np

# 测试输出含中文;Windows CI 可能是 cp1252/GBK 控制台,统一用 UTF-8 避免打印崩溃
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

PASS = []
FAIL = []


def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print(('PASS  ' if cond else 'FAIL  ') + name + (('  | ' + str(detail)[:2000]) if detail and not cond else ''))


# ---------------------------------------------------------------------------
# 桩 MakeHuman 运行环境

TMP = tempfile.mkdtemp(prefix='ai_mcp_test_')

mh_stub = types.ModuleType('mh')
mh_stub.callAsyncThread = lambda fn, *a, **k: fn()   # 测试内同步执行
mh_stub.redraw = lambda: None
mh_stub.getVersionStr = lambda: '1.3.0 alpha (test)'


class FakeImg(object):
    def __init__(self, w, h):
        self.width, self.height = w, h
        self.saved_to = None

    def resized(self, w, h, filter=0):
        return FakeImg(w, h)

    def save(self, path):
        self.saved_to = path
        with open(path, 'wb') as f:
            f.write(b'FAKEPNGDATA')


mh_stub.grabScreen = lambda x, y, w, h, filename=None, productionRender=False: FakeImg(w, h)

log_stub = types.ModuleType('log')
for _n in ('message', 'error', 'warning', 'debug'):
    setattr(log_stub, _n, (lambda _n: lambda *a, **k: None)(_n))

getpath_stub = types.ModuleType('getpath')
getpath_stub.getPath = lambda sub='': os.path.join(TMP, 'user', sub) if sub else os.path.join(TMP, 'user')
getpath_stub.getDataPath = lambda sub='': os.path.join(TMP, 'data', sub) if sub else os.path.join(TMP, 'data')
getpath_stub.getSysDataPath = lambda sub='': os.path.join(TMP, 'sysdata', sub) if sub else os.path.join(TMP, 'sysdata')
getpath_stub.getSysPath = lambda sub='': os.path.join(TMP, 'sys', sub) if sub else os.path.join(TMP, 'sys')


class FakeModifier(object):
    def __init__(self, full, lo=0.0, hi=1.0, val=0.5):
        self.fullName = full
        self._lo, self._hi, self._val = lo, hi, val
        self.resets = 0

    def getLabel(self):
        return 'label of ' + self.fullName

    def getValue(self):
        return self._val

    def getMin(self):
        return self._lo

    def getMax(self):
        return self._hi

    def setValue(self, v, skipDependencies=False):
        self._val = max(self._lo, min(self._hi, float(v)))

    def resetValue(self):
        self._val = 0.5
        self.resets += 1


MODS = {
    'macrodetails/Gender': FakeModifier('macrodetails/Gender', 0.0, 1.0, 0.0),
    'macrodetails/Age': FakeModifier('macrodetails/Age', 0.0, 1.0, 0.5),
    'head/head-age-decr|incr': FakeModifier('head/head-age-decr|incr', -1.0, 1.0, 0.0),
    'nose/nose-width-incr': FakeModifier('nose/nose-width-incr', 0.0, 1.0, 0.3),
}


class FakeHuman(object):
    def __init__(self):
        self.applies = 0
        self.saved = []
        self.loaded = []
        self.hair = None
        self._mat = types.SimpleNamespace(filename='skins/default.mhmat', name='default')

    modifierNames = property(lambda self: list(MODS.keys()))
    modifierGroups = property(lambda self: sorted(set(m.split('/')[0] for m in MODS)))

    def getModifier(self, n):
        if n not in MODS:
            raise KeyError(n)
        return MODS[n]

    def getModifiersByGroup(self, g):
        return [m for m in MODS.values() if m.fullName.split('/')[0] == g]

    def applyAllTargets(self, update=True):
        self.applies += 1

    def getHeightCm(self):
        return 170.0

    def save(self, path):
        self.saved.append(path)

    def load(self, path, update=True):
        self.loaded.append(path)

    def getHairProxy(self):
        return self.hair

    def setHairProxy(self, p):
        self.hair = p

    def getEyesProxy(self):
        return None

    def getEyebrowsProxy(self):
        return None

    def getEyelashesProxy(self):
        return None

    def getTeethProxy(self):
        return None

    def getTongueProxy(self):
        return None

    @property
    def clothesProxies(self):
        return {}

    def isPosed(self):
        return False

    def setPosed(self, v):
        pass

    material = property(lambda self: self._mat, lambda self, v: setattr(self, '_mat', v))

    @property
    def meshData(self):
        # _face_anchor() 无眼球代理时的兜底:头部前上区质心
        return types.SimpleNamespace(coord=np.array([
            [0.0, 0.0, 0.0],
            [0.0, 1.2, 2.0],
            [0.0, 1.1, 1.8],
        ], dtype=float))


class FakeCam(object):
    def __init__(self):
        self.rot = [0.0, 0.0, 0.0]
        self.zoomFactor = 1.0
        self.translation = [0.0, 0.0, 0.0]
        self.limitInclination = True
        self.set_target_calls = []
        self.focus_calls = []

    def focusOn(self, coord, direction, zoom, animate=False):
        self.focus_calls.append((list(coord), direction, zoom, animate))

    def setRotation(self, r):
        self.rot[0], self.rot[1] = float(r[0]), float(r[1])

    def getRotation(self):
        return list(self.rot)

    def setZoomFactor(self, z):
        self.zoomFactor = max(0.25, min(15.0, float(z)))

    def setPosition(self, t):
        self.translation = [max(-1.0, min(1.0, float(x))) for x in t]

    def getPosition(self):
        return list(self.translation)


class FakeApp(object):
    def __init__(self):
        self.selectedHuman = FakeHuman()
        self.modelCamera = FakeCam()
        self.categories = {}
        self.mainwin = None

    def getLoadedPlugins(self):
        return ['9_ai_mcp', '1_mhapi']

    def statusPersist(self, msg):
        pass

    def setTargetCamera(self, vIdx, zoom=1.0, animate=True):
        self.modelCamera.set_target_calls.append((vIdx, zoom))


core_stub = types.ModuleType('core')


class G_(object):
    app = FakeApp()
    windowWidth = 2560
    windowHeight = 1377


core_stub.G = G_

gui3d_stub = types.ModuleType('gui3d')


# 9_export_fbx 桩(glb 导出主线程段依赖它)
class FakeFbxConfig(object):
    def setHuman(self, h):
        pass

    def setupTexFolder(self, fbx_path):
        pass


fbx_stub = types.ModuleType('9_export_fbx')
fbx_stub.FbxConfig = FakeFbxConfig
fbx_mh2fbx_stub = types.ModuleType('9_export_fbx.mh2fbx')
fbx_mh2fbx_stub.exportFbx = lambda path, cfg: open(path, 'wb').write(b'FAKEFBX')
fbx_stub.mh2fbx = fbx_mh2fbx_stub

for name, mod in (('mh', mh_stub), ('log', log_stub), ('getpath', getpath_stub),
                  ('core', core_stub), ('gui3d', gui3d_stub),
                  ('9_export_fbx', fbx_stub),
                  ('9_export_fbx.mh2fbx', fbx_mh2fbx_stub)):
    sys.modules[name] = mod

# ---------------------------------------------------------------------------
# 按 MakeHuman 的方式导入插件包(目录插件,相对 import 生效)

HERE = os.path.dirname(os.path.abspath(__file__))
init_path = os.path.join(HERE, '9_ai_mcp', '__init__.py')
spec = importlib.util.spec_from_file_location('9_ai_mcp', init_path)
pkg = importlib.util.module_from_spec(spec)
sys.modules['9_ai_mcp'] = pkg
spec.loader.exec_module(pkg)

state = sys.modules['9_ai_mcp.state']
ops_mod = sys.modules['9_ai_mcp.ops']
server_mod = sys.modules['9_ai_mcp.server']

# ---------------------------------------------------------------------------
# 1) 纯逻辑

j = state.jsonable
check('jsonable: 基本类型', j({'a': 1, 'b': [1.5, 'x'], 'c': (1, 2)}) == {'a': 1, 'b': [1.5, 'x'], 'c': [1, 2]})
check('jsonable: nan/inf', j(float('nan')) == 'nan' and j(float('inf')) == 'inf')
check('jsonable: bytes', j(b'\xe4\xbd\xa0') == '你')
check('jsonable: tolist 兜底', j(types.SimpleNamespace(tolist=lambda: [1, 2])) == [1, 2])
check('jsonable: 深层对象 str 兜底', isinstance(j({'k': object()})['k'], str))

# 配置生成(load_cfg 首次调用时自动写默认配置,真实环境由 __init__.load 触发)
state.load_cfg()
check('ai_mcp.cfg 自动生成', os.path.isfile(state.CFG_PATH), state.CFG_PATH)

# 0.2.0 导出路径解析:空配置自动解析(自带 converter / 默认输出根目录 / Blender 探测兜底)
_saved_auto = state._autodetect_blender
_saved_env_blender = os.environ.pop('MH_MCP_BLENDER', None)
fake_converter = os.path.join(TMP, 'fake_converter.py')
open(fake_converter, 'w').close()
fake_blender = os.path.join(TMP, 'blender.exe')
open(fake_blender, 'w').close()
try:
    state._autodetect_blender = lambda: ''
    paths = state.resolve_export_paths({'blender': '', 'converter': '', 'glb_out_root': ''})
    check('converter 默认使用插件自带脚本',
          paths['converter'] == state.BUNDLED_CONVERTER and os.path.isfile(state.BUNDLED_CONVERTER), paths)
    check('glb_out_root 默认在用户 exports/ai_mcp',
          paths['glb_out_root'] == os.path.join(TMP, 'user', 'exports', 'ai_mcp'), paths)
    check('空配置且无 Blender 时解析为空', paths['blender'] == '', paths)
    state._autodetect_blender = lambda: fake_blender
    check('blender 自动探测兜底', state.resolve_blender({'blender': ''}) == fake_blender)
    state._autodetect_blender = lambda: ''
    check('blender 有效配置优先于自动探测', state.resolve_blender({'blender': fake_blender}) == fake_blender)
    os.environ['MH_MCP_BLENDER'] = fake_blender
    check('MH_MCP_BLENDER 环境变量覆盖配置', state.resolve_blender({'blender': ''}) == fake_blender)
    os.environ.pop('MH_MCP_BLENDER', None)
    check('converter 有效配置优先',
          state.resolve_converter({'converter': fake_converter}) == fake_converter)
    check('glb_out_root 有效配置优先',
          state.resolve_glb_out_root({'glb_out_root': os.path.join(TMP, 'out')}) == os.path.join(TMP, 'out'))
    check('插件版本号存在', bool(state.PLUGIN_VERSION))
finally:
    state._autodetect_blender = _saved_auto
    if _saved_env_blender is not None:
        os.environ['MH_MCP_BLENDER'] = _saved_env_blender
    else:
        os.environ.pop('MH_MCP_BLENDER', None)

# ---------------------------------------------------------------------------
# 2) 起服务器,真实 TCP 往返

srv = server_mod.AiServer('127.0.0.1', 0)  # 端口 0 = 随机空闲端口
state.SERVER = srv  # 真实环境由 __init__.load() 赋值
srv.start()
# 手动等 listen 完成拿到真实端口
for _ in range(100):
    if srv.listening:
        break
    time.sleep(0.02)
PORT = srv.sock.getsockname()[1] if srv.sock else None
check('服务器监听(随机端口)', bool(PORT), PORT)


class TC(object):
    def __init__(self, port):
        self.s = socket.create_connection(('127.0.0.1', port), timeout=5)
        self.buf = b''

    def send_raw(self, data):
        self.s.sendall(data)

    def req(self, obj, chunks=1, delay=0.0):
        line = json.dumps(obj).encode('utf-8') + b'\n'
        if chunks == 1:
            self.s.sendall(line)
        else:
            size = max(1, len(line) // chunks)
            for i in range(0, len(line), size):
                self.s.sendall(line[i:i + size])
                if delay:
                    time.sleep(delay)
        return self.read_line()

    def read_line(self):
        while True:
            nl = self.buf.find(b'\n')
            if nl >= 0:
                line, self.buf = self.buf[:nl], self.buf[nl + 1:]
                return json.loads(line.decode('utf-8'))
            chunk = self.s.recv(65536)
            if not chunk:
                raise OSError('closed')
            self.buf += chunk

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


try:
    c = TC(PORT)
    r = c.req({'id': 1, 'op': 'ping'})
    check('ping', r.get('ok') and r['data'] == {'pong': True}, r)

    r = c.req({'id': 2, 'op': 'get_status'})
    check('get_status', r.get('ok') and r['data']['height_cm'] == 170.0
          and r['data']['ai_mcp']['listening'] is True
          and r['data']['ai_mcp'].get('version') == state.PLUGIN_VERSION,
          json.dumps(r, ensure_ascii=False)[:1500])

    # 半包:分 5 片发送 + 粘包:两条请求连发
    r1 = c.req({'id': 3, 'op': 'list_modifiers', 'params': {'limit': 2}}, chunks=5, delay=0.01)
    check('NDJSON 半包', r1.get('ok') and r1['id'] == 3
          and r1['data']['returned'] == 2 and r1['data']['truncated'] is True
          and 'head' in r1['data']['groups'], r1)

    c.send_raw(json.dumps({'id': 4, 'op': 'ping'}).encode() + b'\n'
               + json.dumps({'id': 5, 'op': 'ping'}).encode() + b'\n')
    r4, r5 = c.read_line(), c.read_line()
    check('NDJSON 粘包双请求', r4['id'] == 4 and r5['id'] == 5 and r4['ok'] and r5['ok'])

    r = c.req({'id': 6, 'op': 'no_such_op'})
    check('未知 op 报错', r.get('ok') is False and 'unknown op' in r.get('error', ''), r)

    c.send_raw(b'{this is not json}\n')
    r = c.read_line()
    check('坏 json 报错', r.get('ok') is False and 'bad json' in r.get('error', ''), r)

    # set_modifiers:钳位 + 批量一次 apply + 未知名不中断
    r = c.req({'id': 7, 'op': 'set_modifiers', 'params': {'values': {
        'macrodetails/Gender': 5.0,          # 应钳到 1.0
        'head/head-age-decr|incr': -9.0,     # 应钳到 -1.0
        'nose/nope': 0.5,                    # 不存在 → errors
    }}})
    d = r.get('data') or {}
    check('set_modifiers 钳位', r.get('ok') and
          abs(d['results']['macrodetails/Gender']['new'] - 1.0) < 1e-9 and
          abs(d['results']['head/head-age-decr|incr']['new'] + 1.0) < 1e-9, r)
    check('set_modifiers 未知名进 errors', 'nose/nope' in d.get('errors', {}), d)
    check('set_modifiers 批量只 apply 一次', G_.app.selectedHuman.applies == 1,
          G_.app.selectedHuman.applies)

    r = c.req({'id': 8, 'op': 'camera_preset', 'params': {'preset': 'face'}})
    focus_calls = G_.app.modelCamera.focus_calls
    check('camera face 走 focusOn(头部前上区锚点)',
          r.get('ok') and len(focus_calls) == 1
          and abs(focus_calls[0][2] - 8.7) < 1e-9
          and abs(focus_calls[0][0][1] - 1.15) < 1e-9
          and abs(focus_calls[0][0][2] - 1.9) < 1e-9,
          {'response': r, 'focus_calls': focus_calls})

    r = c.req({'id': 9, 'op': 'camera_preset', 'params': {'preset': 'top'}})
    check('camera top', r.get('ok') and abs(G_.app.modelCamera.rot[0] - 90.0) < 1e-9, r)

    r = c.req({'id': 10, 'op': 'camera_preset', 'params': {'preset': 'reset', 'zoom': 2.0}})
    check('camera reset+zoom', r.get('ok') and G_.app.modelCamera.rot[:2] == [0.0, 0.0]
          and abs(G_.app.modelCamera.zoomFactor - 2.0) < 1e-9, r)

    r = c.req({'id': 11, 'op': 'screenshot', 'params': {'max_width': 100}})
    d = r.get('data') or {}
    check('screenshot 截图+降采样+落盘', r.get('ok') and d.get('width') == 100
          and d.get('image_b64', '').startswith('RkFLRVBOR0RBVEE')  # base64(FAKEPNGDATA)
          and os.path.isfile(d.get('path', '')), r)

    r = c.req({'id': 12, 'op': 'run_python', 'params': {'code': 'human.getHeightCm()'}})
    check('run_python 表达式', r.get('ok') and r['data']['result'] == 170.0, r)

    r = c.req({'id': 13, 'op': 'run_python', 'params': {'code': 'print("hi"); x = 1+1'}})
    check('run_python 语句+stdout', r.get('ok') and r['data']['stdout'].strip() == 'hi'
          and 'error' not in r['data'], r)

    r = c.req({'id': 14, 'op': 'run_python', 'params': {'code': '1/0'}})
    check('run_python 异常带回 traceback', r.get('ok') and 'ZeroDivisionError' in r['data'].get('error', '')
          and 'Traceback' in r['data'].get('traceback', ''), r)

    r = c.req({'id': 15, 'op': 'save_model', 'params': {'name': 't1'}})
    expect = os.path.join(TMP, 'user', 'models', 't1.mhm')
    check('save_model 落 models 目录', r.get('ok') and r['data']['saved'].lower() == expect.lower()
          and expect.lower() in [p.lower() for p in G_.app.selectedHuman.saved], r)

    r = c.req({'id': 16, 'op': 'list_assets', 'params': {'type': 'pose'}})
    check('list_assets pose 空列表不炸', r.get('ok') and r['data']['count'] == 0, r)

    r = c.req({'id': 17, 'op': 'list_assets', 'params': {'type': 'bad'}})
    check('list_assets 非法 type 报错', r.get('ok') is False, r)

    r = c.req({'id': 18, 'op': 'export_model', 'params': {'format': 'glb', 'name': 'x',
                                                          'nc': False, 'c': False}})
    check('export glb 全 false 报错', r.get('ok') is False, r)

    saved_auto2 = state._autodetect_blender
    saved_env2 = os.environ.pop('MH_MCP_BLENDER', None)
    state._autodetect_blender = lambda: ''
    state.CFG['blender'] = os.path.join(TMP, 'no_such_blender.exe')
    r = c.req({'id': 19, 'op': 'export_model', 'params': {'format': 'glb', 'name': 'x', 'c': True}})
    check('convert_glbs 找不到 blender 报错', r.get('ok') is False and 'Blender' in r.get('error', ''), r)
    state._autodetect_blender = saved_auto2
    if saved_env2 is not None:
        os.environ['MH_MCP_BLENDER'] = saved_env2
    else:
        os.environ.pop('MH_MCP_BLENDER', None)

    c.close()
    time.sleep(0.1)  # 服务器回 accept 循环

    # 单客户端串行:client1 断开后,新连接立即可用(同一服务器实例)
    c2 = TC(PORT)
    r = c2.req({'id': 20, 'op': 'ping'})
    check('断开后同服务器可重连', r.get('ok'), r)
    c2.close()
    time.sleep(0.1)
    c3 = TC(PORT)
    r = c3.req({'id': 21, 'op': 'ping'})
    check('二次重连稳定', r.get('ok'), r)
    c3.close()
except Exception:
    check('TCP 往返套件无异常', False, tb_mod.format_exc())
finally:
    srv.stop()
    srv.join(timeout=3)

shutil.rmtree(TMP, ignore_errors=True)

print('\n%d passed, %d failed' % (len(PASS), len(FAIL)))
if FAIL:
    print('FAILED:', ', '.join(FAIL))
    sys.exit(1)
