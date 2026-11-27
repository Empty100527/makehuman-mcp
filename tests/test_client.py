# -*- coding: utf-8 -*-
"""MHClient 协议单测:用一个实现同协议的假 TCP 服务器验证
懒连接 / NDJSON 分帧(半包+粘包) / 大响应 / 错误传递 / 断线重连 / 超时 / 连接拒绝提示。
"""
import json
import socket
import threading
import time

import pytest

from makehuman_mcp.client import MHClient, MHError, MHConnectionError, HINT


class FakeServer(threading.Thread):
    """按 op 决定行为的假 MakeHuman AI 桥。"""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(4)
        self.exiting = False
        self.reply_chunks = 1  # >1 时把响应拆成多片发送(测半包)

    def run(self):
        while not self.exiting:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        buf = b''
        try:
            while True:
                while True:
                    nl = buf.find(b'\n')
                    if nl >= 0:
                        break
                    d = conn.recv(65536)
                    if not d:
                        return
                    buf += d
                line, buf = buf[:nl], buf[nl + 1:]
                if not line.strip():
                    continue
                req = json.loads(line)
                self.respond(conn, req)
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def respond(self, conn, req):
        op = req.get('op')
        rid = req.get('id')
        if op == 'close':
            conn.close()  # 不回包直接断(测重连)
            return
        if op == 'slow':
            time.sleep(30.0)  # 超过客户端 timeout+5s 的 socket 窗口
            self.send(conn, {'id': rid, 'ok': True, 'data': {}})
            return
        if op == 'ping':
            self.send(conn, {'id': rid, 'ok': True, 'data': {'pong': True}})
            return
        if op == 'err':
            self.send(conn, {'id': rid, 'ok': False, 'error': 'boom: bad thing'})
            return
        if op == 'big':
            self.send(conn, {'id': rid, 'ok': True,
                             'data': {'blob': 'x' * (5 * 1024 * 1024)}},
                      chunks=self.reply_chunks)
            return
        # 粘包场景:把两条请求的响应一次性连发
        self.send(conn, {'id': rid, 'ok': True, 'data': {'echo': req.get('params')}})

    def send(self, conn, obj, chunks=1):
        data = json.dumps(obj).encode('utf-8') + b'\n'
        if chunks <= 1:
            conn.sendall(data)
            return
        n = max(1, len(data) // chunks)
        for i in range(0, len(data), n):
            conn.sendall(data[i:i + n])
            time.sleep(0.01)

    def stop(self):
        self.exiting = True
        try:
            self.sock.close()
        except OSError:
            pass


@pytest.fixture()
def server():
    srv = FakeServer()
    srv.start()
    time.sleep(0.05)
    yield srv
    srv.stop()


def test_ping_roundtrip(server):
    c = MHClient(port=server.port)
    assert c.request('ping', timeout=5) == {'pong': True}


def test_params_echo(server):
    c = MHClient(port=server.port)
    data = c.request('anything', {'a': 1, 'b': ['x', 2]}, timeout=5)
    assert data == {'echo': {'a': 1, 'b': ['x', 2]}}


def test_split_response(server):
    """响应被拆成 8 片到达,按 \\n 分帧应完整收到。"""
    server.reply_chunks = 8
    c = MHClient(port=server.port)
    data = c.request('big', timeout=20)
    assert len(data['blob']) == 5 * 1024 * 1024


def test_pipelined_requests(server):
    """两条请求一次发出(粘包),按序各得响应。"""
    c = MHClient(port=server.port)
    s = c._sock if c._sock else None
    c.request('ping', timeout=5)  # 建立连接
    line1 = json.dumps({'id': 100, 'op': 'x'}).encode() + b'\n'
    line2 = json.dumps({'id': 101, 'op': 'y'}).encode() + b'\n'
    c._sock.sendall(line1 + line2)
    r1 = c._read_line()
    r2 = c._read_line()
    assert r1['id'] == 100 and r2['id'] == 101


def test_error_propagation(server):
    c = MHClient(port=server.port)
    with pytest.raises(MHError) as ei:
        c.request('err', timeout=5)
    assert 'boom' in str(ei.value)


def test_reconnect_after_drop(server):
    c = MHClient(port=server.port)
    c.request('ping', timeout=5)
    with pytest.raises(MHConnectionError):
        c.request('close', timeout=5)
    # 断线后下次调用自动重连
    assert c.request('ping', timeout=5) == {'pong': True}


def test_timeout_then_reconnect(server):
    c = MHClient(port=server.port)
    with pytest.raises(MHError):
        c.request('slow', timeout=0.5)  # socket 窗口 5.5s 后超时
    assert c.request('ping', timeout=5) == {'pong': True}


def test_connection_refused_hint():
    """MakeHuman 未启动:报错要带中文指引。"""
    # 找一个大概率没人的端口
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    free_port = s.getsockname()[1]
    s.close()
    c = MHClient(port=free_port, connect_timeout=1.0)
    with pytest.raises(MHConnectionError) as ei:
        c.request('ping', timeout=3)
    assert 'MakeHuman' in str(ei.value) and 'mh_start_makehuman' in HINT
