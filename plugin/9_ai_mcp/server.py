#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================================
# 9_ai_mcp TCP 服务器线程(NDJSON: 单行 UTF-8 JSON + \n)。
# 单客户端串行处理(请求之间不会交错);所有触碰 Qt/网格/GL 的操作经
# mh.callAsyncThread 投递主线程执行,工作线程 Event 同步等待(带超时,
# 迟到的执行结果按 cancelled 标记丢弃)。glb 的 Blender 转换是纯 subprocess,
# 留在服务器线程跑,主线程保持响应。线程范式参考 8_server_socket 与
# 9_send_to_editor(threading.Thread + G.app.callAsync)。
# ============================================================================
import os
import socket
import json
import shutil
import subprocess
import threading
import traceback

import mh
import log

from . import state
from .ops import OPS

MAX_REQUEST_BYTES = 10 * 1024 * 1024  # 单请求上限(run_python 长代码)
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
SOCKET_IDLE_TIMEOUT = 600.0           # 连接空闲超时(秒)


def run_on_main(func, timeout):
    """在工作线程中调用:把 func 投到 Qt 主线程执行并同步等结果。

    返回 {'ok': True, 'data': ...} 或 {'ok': False, 'error': ...[, 'traceback': ...]}。
    """
    box = {'cancelled': False}
    done = threading.Event()

    def wrapper():
        if box['cancelled']:
            return  # 调用方已超时作废,丢弃迟到结果
        try:
            box['data'] = func()
        except Exception as e:
            box['error'] = '%s: %s' % (type(e).__name__, e)
            box['traceback'] = traceback.format_exc()
        finally:
            done.set()

    mh.callAsyncThread(wrapper)
    if not done.wait(timeout):
        box['cancelled'] = True
        return {'ok': False,
                'error': 'timeout after %ss(主线程忙或操作过重;可稍后重试或减小批量)' % timeout}
    if 'error' in box:
        return {'ok': False, 'error': box['error'],
                'traceback': box.get('traceback')}
    return {'ok': True, 'data': box.get('data')}


def convert_glbs(phase):
    """【服务器线程】Blender 无头转换 FBX→GLB(纯 subprocess,不碰 Qt)。
    phase = {'tmpdir', 'jobs': [(tag, fbx)], 'name', 'out_dir'};完事清临时目录。
    """
    paths = state.resolve_export_paths()
    blender = paths['blender']
    converter = paths['converter']
    out_root = phase.get('out_dir') or paths['glb_out_root']
    if not blender:
        configured = state.CFG.get('blender')
        detail = (' (configured blender not found: %s)' % configured) if configured else ''
        raise RuntimeError('找不到 Blender%s: 请在 ai_mcp.cfg 设置 blender 或环境变量 '
                           'MH_MCP_BLENDER,或把 Blender 装到默认目录' % detail)
    if not converter:
        raise RuntimeError('找不到转换脚本: 请在 ai_mcp.cfg 设置 converter,'
                           '或重新运行 `makehuman-mcp install` 部署自带的 '
                           'fbx2glb_makehuman.py')
    files = []
    try:
        for tag, fbx in phase['jobs']:
            outdir = os.path.join(out_root, phase['name'], tag)
            if not os.path.isdir(outdir):
                os.makedirs(outdir)
            glb = os.path.join(outdir, '%s.glb' % tag)
            r = subprocess.call(
                [blender, '--background', '--python', converter, '--', fbx, glb],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r != 0 or not os.path.isfile(glb):
                raise RuntimeError('%s 的 GLB 转换失败(blender exit=%s;'
                                   '详见 makehuman.log 或手跑转换脚本看报错)' % (tag, r))
            files.append({'path': glb,
                          'size_mb': round(os.path.getsize(glb) / 1048576.0, 2)})
    finally:
        shutil.rmtree(phase['tmpdir'], ignore_errors=True)
    return {'format': 'glb', 'files': files}


class AiServer(threading.Thread):
    def __init__(self, host, port):
        threading.Thread.__init__(self, name='ai_mcp_server')
        self.daemon = True
        self.host = host
        self.port = port
        self.exiting = False
        self.listening = False
        self.sock = None
        self.conn = None

    def run(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((self.host, self.port))
            self.sock.listen(1)
        except socket.error as e:
            self.sock = None
            log.error('ai_mcp: 监听 %s:%s 失败: %s', self.host, self.port, e)
            try:
                mh.callAsyncThread(lambda: _status(
                    'AI MCP 端口 %s 被占用,插件未监听(见 makehuman.log)' % self.port))
            except Exception:
                pass
            return
        self.listening = True
        log.message('ai_mcp: listening on %s:%s', self.host, self.port)

        while not self.exiting:
            try:
                conn, addr = self.sock.accept()
            except (socket.error, OSError):
                break  # 外部关闭(unload)
            log.message('ai_mcp: connection from %s:%s', addr[0], addr[1])
            try:
                self.serve_connection(conn)
            except Exception:
                log.error('ai_mcp: 连接处理异常', exc_info=True)
            finally:
                self.conn = None
                try:
                    conn.close()
                except (socket.error, OSError):
                    pass
        self.listening = False
        log.message('ai_mcp: server thread exit')

    def serve_connection(self, conn):
        conn.settimeout(SOCKET_IDLE_TIMEOUT)
        self.conn = conn
        buf = b''
        while not self.exiting:
            try:
                chunk = conn.recv(65536)
            except socket.timeout:
                log.message('ai_mcp: 连接空闲超时,断开')
                return
            except (socket.error, OSError):
                return
            if not chunk:
                return  # 对端正常关闭
            buf += chunk
            while True:
                nl = buf.find(b'\n')
                if nl < 0:
                    if len(buf) > MAX_REQUEST_BYTES:
                        self.send(conn, {'id': None, 'ok': False,
                                         'error': 'request too large (>%d bytes)'
                                         % MAX_REQUEST_BYTES})
                        return
                    break
                line, buf = buf[:nl], buf[nl + 1:]
                if not line.strip():
                    continue
                if not self.handle_line(conn, line):
                    return

    def handle_line(self, conn, line):
        """处理一条请求并回一行响应;返回 False 表示连接应关闭。"""
        try:
            req = json.loads(line.decode('utf-8'))
            if not isinstance(req, dict):
                raise ValueError('not a json object')
        except Exception as e:
            self.send(conn, {'id': None, 'ok': False, 'error': 'bad json: %s' % e})
            return True
        rid = req.get('id')
        op = req.get('op')
        params = req.get('params')
        if not isinstance(params, dict):
            params = {}
        entry = OPS.get(op)
        if entry is None:
            self.send(conn, {'id': rid, 'ok': False,
                             'error': 'unknown op %r(可用: %s)'
                             % (op, ', '.join(sorted(OPS.keys())))})
            return True
        handler, timeout = entry
        log.message('ai_mcp: op %s', op)
        try:
            result = run_on_main(lambda: handler(params), timeout)
        except Exception as e:  # 投递本身失败(如 app 已退出)
            log.error('ai_mcp: dispatch %s 失败', op, exc_info=True)
            self.send(conn, {'id': rid, 'ok': False,
                             'error': 'dispatch failed: %s' % e})
            return True
        resp = {'id': rid, 'ok': result.get('ok', False)}
        if resp['ok']:
            data = result.get('data')
            # glb 两段式:主线程段导出 FBX 后,转换留给服务器线程(不占主线程)
            if isinstance(data, dict) and '_glb_phase' in data:
                try:
                    data = convert_glbs(data['_glb_phase'])
                    resp['ok'] = True
                except Exception as e:
                    log.error('ai_mcp: glb 转换失败', exc_info=True)
                    resp['ok'] = False
                    resp['error'] = '%s: %s' % (type(e).__name__, e)
                    resp['traceback'] = traceback.format_exc()
                    self.send(conn, resp)
                    return True
            resp['data'] = state.jsonable(data)
        else:
            resp['error'] = str(result.get('error', 'unknown error'))
            if result.get('traceback'):
                resp['traceback'] = result['traceback']
            log.error('ai_mcp: op %s 失败: %s', op, resp['error'])
        self.send(conn, resp)
        return True

    def send(self, conn, obj):
        try:
            payload = json.dumps(state.jsonable(obj)).encode('utf-8') + b'\n'
            if len(payload) > MAX_RESPONSE_BYTES:
                payload = json.dumps(state.jsonable(
                    {'id': obj.get('id'), 'ok': False,
                     'error': 'response too large'})).encode('utf-8') + b'\n'
            conn.sendall(payload)
        except (socket.error, OSError):
            pass

    def stop(self):
        self.exiting = True
        for s in (self.conn, self.sock):
            if s is not None:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except (socket.error, OSError):
                    pass
                try:
                    s.close()
                except (socket.error, OSError):
                    pass


def _status(msg):
    try:
        from core import G
        G.app.statusPersist(msg)
    except Exception:
        pass
