# -*- coding: utf-8 -*-
"""MakeHuman AI 桥客户端:NDJSON over TCP(与 MakeHuman 插件 9_ai_mcp 同协议)。

懒连接(首次调用才 connect)、断线自动重连、按 op 级超时;请求
{"id","op","params"} → 响应 {"id","ok":true,"data"} / {"id","ok":false,"error"}。
"""
import os
import json
import socket
import threading
import itertools

DEFAULT_HOST = os.environ.get('MH_MCP_HOST', '127.0.0.1')
DEFAULT_PORT = int(os.environ.get('MH_MCP_PORT', '12346'))

HINT = ('无法连接 MakeHuman AI 服务(%s:%s)。可能原因:MakeHuman 未启动;'
        '插件 9_ai_mcp 未安装到安装目录 plugins\\,或 ai_mcp.cfg 里 enabled=false;'
        '端口被改。解决:调用 mh_start_makehuman,或手动启动 MakeHuman 看日志关键字 ai_mcp。'
        % (DEFAULT_HOST, DEFAULT_PORT))

MAX_RESPONSE_BYTES = 64 * 1024 * 1024


class MHError(RuntimeError):
    """MakeHuman 侧返回的业务错误(op 执行失败)。"""


class MHConnectionError(MHError):
    """连接层错误(未启动/断线/超时)。"""


class MHClient(object):
    def __init__(self, host=None, port=None, connect_timeout=3.0):
        # Re-read env at instantiation so changing MH_MCP_HOST/MH_MCP_PORT (or
        # tests) does not require re-importing the module.
        env_port = os.environ.get('MH_MCP_PORT')
        self.host = host if host is not None else os.environ.get('MH_MCP_HOST', DEFAULT_HOST)
        if port is not None:
            self.port = int(port)
        elif env_port:
            self.port = int(env_port)
        else:
            self.port = DEFAULT_PORT
        self.connect_timeout = connect_timeout
        self._sock = None
        self._buf = b''
        self._lock = threading.Lock()
        self._ids = itertools.count(1)

    # -- 连接管理 ---------------------------------------------------------

    def _connect(self):
        try:
            s = socket.create_connection((self.host, self.port),
                                         timeout=self.connect_timeout)
        except OSError as e:
            raise MHConnectionError('%s (细节: %s)' % (HINT, e))
        self._sock = s
        self._buf = b''

    def _drop(self):
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None
        self._buf = b''

    # -- 协议 -------------------------------------------------------------

    def request(self, op, params=None, timeout=30.0):
        """发一个 op 并等响应;返回 data 或抛 MHError/MHConnectionError。"""
        with self._lock:
            rid = next(self._ids)
            line = json.dumps({'id': rid, 'op': op, 'params': params or {}}) \
                .encode('utf-8') + b'\n'
            if self._sock is None:
                self._connect()
            try:
                self._sock.settimeout(timeout + 5.0)
                self._sock.sendall(line)
                resp = self._read_line()
            except MHConnectionError:
                raise
            except (OSError, ValueError) as e:
                self._drop()  # 帧中途失败无法恢复,重置连接下次重连
                raise MHConnectionError('通信失败(%s): %s;连接已重置,请重试'
                                        % (op, e))
            if resp.get('id') != rid:
                self._drop()
                raise MHConnectionError('响应 id 不匹配(协议错乱),连接已重置')
            if not resp.get('ok'):
                msg = str(resp.get('error', 'unknown error'))
                tb = resp.get('traceback')
                raise MHError(msg + (('\n--- MakeHuman 侧 traceback ---\n' + tb)
                                     if tb else ''))
            return resp.get('data')

    def _read_line(self):
        while True:
            nl = self._buf.find(b'\n')
            if nl >= 0:
                line, self._buf = self._buf[:nl], self._buf[nl + 1:]
                return json.loads(line.decode('utf-8'))
            chunk = self._sock.recv(65536)
            if not chunk:
                raise OSError('connection closed by MakeHuman')
            self._buf += chunk
            if len(self._buf) > MAX_RESPONSE_BYTES:
                raise ValueError('response too large')


# 模块级单例,tools.py 共用
client = MHClient()
