#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""喵爪同桌 · 局域网双人五子棋房间服务自动化测试（PAW-219 / lan-server）。

仅使用 Python 3.9+ 标准库（http.client / socket / subprocess / threading / unittest 等），
不依赖第三方包，不导入 room_server.py 的裁判实现（只读取其常量与 CLI 默认值）；
测试中的 Python 参考裁判独立实现 game_core.mjs 的规则，用于 100 盘端到端比对。

运行（仓库根目录或任意目录）：
    python3 paw_companion/lan_room/tests/test_room_server.py
    python3 paw_companion/lan_room/tests/test_room_server.py --fast      # 开发冒烟（缩短 30s 重连场景）
    python3 paw_companion/lan_room/tests/test_room_server.py --report /tmp/report.json

默认报告：mailbox/reports/paw/r3/PAW-219/server/test_report.json
所有真实私网 IP 在写入报告前都会被脱敏为 <lan-ip>；token 绝不写入报告/日志文件。
"""
from __future__ import annotations

import argparse
import ast
import atexit
import datetime
import http.client
import importlib.util
import json
import os
import platform
import random
import re
import secrets
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

# ---------------------------------------------------------------------------
# 路径与全局状态
# ---------------------------------------------------------------------------
SCRIPT_PATH = Path(__file__).resolve()
LAN_ROOM_DIR = SCRIPT_PATH.parent.parent
ROOM_SERVER = LAN_ROOM_DIR / "room_server.py"
REPO_ROOT = LAN_ROOM_DIR
for _parent in LAN_ROOM_DIR.parents:
    if (_parent / "mailbox").is_dir():
        REPO_ROOT = _parent
        break
DEFAULT_REPORT_PATH = REPO_ROOT / "mailbox" / "reports" / "paw" / "r3" / "PAW-219" / "server" / "test_report.json"
DISPATCH_ID = "PAW-219"
PREREG_SHA256 = "ac611e72b8d612a9a6dbdd128e5cced3aea6c2eccb19d203b085de02723f9c2b"
PYTHON_BIN = sys.executable or "python3"
TMP_ROOT = Path(tempfile.mkdtemp(prefix="paw219_server_tests_"))

FAST_MODE = False
VERBOSE = False
METRICS: Dict[str, Any] = {}
ACTIVE_SERVERS: List["ServerProc"] = []
SERVER_LOGS: List[Tuple[str, Path]] = []
ALL_TOKENS: List[str] = []
ALL_RESPONSES: List[Dict[str, Any]] = []
CODES_SEEN: set = set()
_TS_LOCK = threading.Lock()

IPV4_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
ALLOWED_LOOPBACK = {"127.0.0.1", "0.0.0.0", "255.255.255.255"}
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,}$")


def sanitize_text(value: Any) -> str:
    """把 token 与非回环 IPv4 替换为占位符，用于报告/失败信息脱敏。"""
    text = str(value)
    with _TS_LOCK:
        tokens = list(dict.fromkeys(ALL_TOKENS))
    for tok in sorted(tokens, key=len, reverse=True):
        if tok:
            text = text.replace(tok, "<token>")

    def _repl(match: "re.Match[str]") -> str:
        ip = match.group(1)
        return ip if ip in ALLOWED_LOOPBACK else "<lan-ip>"

    return IPV4_RE.sub(_repl, text)


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def percentile(values: List[float], pct: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    k = (len(ordered) - 1) * (pct / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    frac = k - lo
    return round(float(ordered[lo] + (ordered[hi] - ordered[lo]) * frac), 2)


# ---------------------------------------------------------------------------
# 服务端进程与被测 HTTP 客户端
# ---------------------------------------------------------------------------
class ServerProc:
    """在 127.0.0.1/auto 的临时端口上启动 room_server.py 子进程并捕获脱敏日志。"""

    def __init__(self, args: Optional[List[str]] = None, *, host: str = "127.0.0.1", port: int = 0, tag: str = "srv") -> None:
        self.tag = tag
        self.log_path = TMP_ROOT / ("%s_%02d.log" % (re.sub(r"[^A-Za-z0-9_-]", "_", tag), len(ACTIVE_SERVERS) + 1))
        cmd = [PYTHON_BIN, str(ROOM_SERVER), "--host", host, "--port", str(port)] + list(args or [])
        self.cmd = cmd
        self.proc: Optional[subprocess.Popen] = None
        self.host: Optional[str] = None
        self.port: Optional[int] = None
        self.url: Optional[str] = None
        self.fallback_line: Optional[str] = None
        log_fh = open(self.log_path, "wb")
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(LAN_ROOM_DIR),
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
        finally:
            log_fh.close()
        ACTIVE_SERVERS.append(self)
        SERVER_LOGS.append((tag, self.log_path))
        self.wait_ready()

    def wait_ready(self, timeout: float = 20.0) -> "ServerProc":
        pattern = re.compile(r"http://([^\s/]+):(\d+)/lan_room/index\.html")
        deadline = time.time() + timeout
        while time.time() < deadline:
            text = self.log_text()
            match = pattern.search(text)
            if match:
                self.host = match.group(1)
                self.port = int(match.group(2))
                self.url = match.group(0)
                return self
            if self.proc is not None and self.proc.poll() is not None:
                raise AssertionError(
                    "room_server.py 提前退出 rc=%s\n%s" % (self.proc.returncode, sanitize_text(text[-2000:]))
                )
            time.sleep(0.04)
        raise AssertionError("room_server.py 未在 %.1fs 内就绪：%s" % (timeout, sanitize_text(self.log_text()[-1200:])))

    def log_text(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def base_url(self) -> str:
        return "http://%s:%s" % (self.host, self.port)

    def client(self, name: str = "client") -> "ApiClient":
        assert self.host is not None and self.port is not None
        return ApiClient(self.host, self.port, name=name)

    def is_alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def wait_log(self, needle: str, timeout: float = 6.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if needle in self.log_text():
                return True
            if not self.is_alive():
                return False
            time.sleep(0.05)
        return False

    def stop(self, sig: int = signal.SIGINT, timeout: float = 8.0) -> Tuple[Optional[int], float]:
        proc = self.proc
        if proc is None:
            return None, 0.0
        if proc.poll() is not None:
            return proc.returncode, 0.0
        t0 = time.time()
        try:
            proc.send_signal(sig)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                pass
        return proc.returncode, time.time() - t0


class Resp:
    def __init__(self, method: str, path: str, status: int, headers: Dict[str, List[str]], body: bytes) -> None:
        self.method = method
        self.path = path
        self.status = status
        self.headers = headers
        self.body = body
        self.text = body.decode("utf-8", "replace")
        self.json: Optional[Any] = None
        try:
            self.json = json.loads(self.text)
        except Exception:
            self.json = None

    @property
    def ok(self) -> bool:
        return self.status == 200 and isinstance(self.json, dict) and self.json.get("ok") is True

    def header(self, name: str) -> Optional[str]:
        values = self.headers.get(name.lower())
        return values[0] if values else None


class ApiClient:
    """最小 HTTP 客户端：每次请求新建短连接，完整记录响应头/体用于安全审计。"""

    def __init__(self, host: str, port: int, name: str = "client") -> None:
        self.host = host
        self.port = int(port)
        self.name = name

    def raw(
        self,
        method: str,
        path: str,
        *,
        body: Any = None,
        raw_body: Optional[bytes] = None,
        token: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 15.0,
        record: bool = True,
        label: Optional[str] = None,
    ) -> Resp:
        hdrs: Dict[str, str] = {}
        if headers:
            hdrs.update(headers)
        data: Optional[bytes] = raw_body
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            if not any(k.lower() == "content-type" for k in hdrs):
                hdrs["Content-Type"] = "application/json"
        if token is not None:
            hdrs["X-Room-Token"] = token
        if data is not None and not any(k.lower() == "content-length" for k in hdrs):
            hdrs["Content-Length"] = str(len(data))
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, path, body=data, headers=hdrs)
            response = conn.getresponse()
            status = int(response.status)
            header_list = response.getheaders()
            resp_body = response.read()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        header_map: Dict[str, List[str]] = {}
        for key, value in header_list:
            header_map.setdefault(str(key).lower(), []).append(str(value))
        resp = Resp(method, path, status, header_map, resp_body)
        issued: Optional[str] = None
        if resp.json is not None and status == 200 and method == "POST" and path in ("/api/room/create", "/api/room/join"):
            tok = resp.json.get("token")
            if isinstance(tok, str) and tok:
                issued = tok
                with _TS_LOCK:
                    ALL_TOKENS.append(tok)
                    code = resp.json.get("code")
                    if isinstance(code, str):
                        CODES_SEEN.add(code)
        if record:
            with _TS_LOCK:
                ALL_RESPONSES.append(
                    {
                        "client": self.name,
                        "method": method,
                        "endpoint": (label or path).split("?")[0][:80],
                        "status": status,
                        "text": resp.text[:4000],
                        "issued": issued,
                    }
                )
        return resp

    # -- 语义化快捷方法 ---------------------------------------------------------
    def get_lan(self) -> Resp:
        return self.raw("GET", "/api/lan", label="GET /api/lan")

    def create(self, name: Any = None) -> Resp:
        body = {} if name is None else {"name": name}
        return self.raw("POST", "/api/room/create", body=body, label="POST /api/room/create")

    def join(self, code: Any, name: Any = None) -> Resp:
        body: Dict[str, Any] = {"code": code}
        if name is not None:
            body["name"] = name
        return self.raw("POST", "/api/room/join", body=body, label="POST /api/room/join")

    def state(self, code: Any, token: Optional[str]) -> Resp:
        return self.raw("GET", "/api/room/state?code=%s" % quote(str(code)), token=token, label="GET /api/room/state")

    def move(self, code: Any, idx: Any, version: Any, token: Optional[str]) -> Resp:
        return self.raw(
            "POST",
            "/api/room/move",
            body={"code": code, "idx": idx, "version": version},
            token=token,
            label="POST /api/room/move",
        )

    def rematch(self, code: Any, token: Optional[str]) -> Resp:
        return self.raw("POST", "/api/room/rematch", body={"code": code}, token=token, label="POST /api/room/rematch")

    def leave(self, code: Any, token: Optional[str]) -> Resp:
        return self.raw("POST", "/api/room/leave", body={"code": code}, token=token, label="POST /api/room/leave")


def raw_http(host: str, port: int, payload: bytes, timeout: float = 6.0) -> bytes:
    """原始 TCP 发送畸形 HTTP 请求，返回原始响应字节。"""
    sock = socket.create_connection((host, port), timeout=timeout)
    try:
        sock.sendall(payload)
        try:
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        chunks: List[bytes] = []
        total = 0
        while total < 131072:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks)
    finally:
        sock.close()


def raw_status(raw: bytes) -> Optional[int]:
    first = raw.split(b"\r\n", 1)[0].decode("latin-1", "replace")
    match = re.match(r"HTTP/\d\.\d\s+(\d{3})", first)
    return int(match.group(1)) if match else None


def unused_code(exclude: Tuple[str, ...] = ()) -> str:
    blocked = set(CODES_SEEN) | set(exclude)
    for n in range(0, 10000):
        candidate = "%06d" % n
        if candidate not in blocked:
            return candidate
    while True:
        candidate = "%06d" % secrets.randbelow(1000000)
        if candidate not in blocked:
            return candidate


# ---------------------------------------------------------------------------
# 独立 Python 参考裁判（镜像 game_core.mjs 的规则与落子流程）
# ---------------------------------------------------------------------------
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def ref_line_at(board: List[int], idx: int, color: int) -> List[int]:
    """独立实现：与 game_core.mjs::lineAt 语义一致（返回最长/首个方向的整条连珠）。"""
    row, col = divmod(idx, 9)
    for dr, dc in DIRECTIONS:
        before: List[int] = []
        y, x = row - dr, col - dc
        while 0 <= y < 9 and 0 <= x < 9 and board[y * 9 + x] == color:
            before.append(y * 9 + x)
            y -= dr
            x -= dc
        before.reverse()
        after: List[int] = []
        y, x = row + dr, col + dc
        while 0 <= y < 9 and 0 <= x < 9 and board[y * 9 + x] == color:
            after.append(y * 9 + x)
            y += dr
            x += dc
        line = before + [idx] + after
        if len(line) >= 5:
            return line
    return []


class RefGame:
    """独立参考状态机：黑先、>=5 连珠胜、81 满平局、先手按起始色轮换。"""

    def __init__(self) -> None:
        self.board: List[int] = [0] * 81
        self.status = "waiting"
        self.current_color = 1
        self.starter_color = 1
        self.version = 0
        self.last_move_idx = -1
        self.winner: Optional[int] = None
        self.win_line: List[int] = []
        self.end_reason: Optional[str] = None
        self.moves_count = 0

    def copy(self) -> "RefGame":
        clone = RefGame()
        clone.board = list(self.board)
        clone.status = self.status
        clone.current_color = self.current_color
        clone.starter_color = self.starter_color
        clone.version = self.version
        clone.last_move_idx = self.last_move_idx
        clone.winner = self.winner
        clone.win_line = list(self.win_line)
        clone.end_reason = self.end_reason
        clone.moves_count = self.moves_count
        return clone

    def joined(self) -> None:
        """对应 POST /api/room/join：status playing、version 0→1、首局黑先。"""
        self.status = "playing"
        self.current_color = self.starter_color
        self.version = 1
        self.last_move_idx = -1

    def move(self, idx: int) -> None:
        if self.status != "playing":
            raise AssertionError("reference move on non-playing status=%s" % self.status)
        if not (0 <= idx < 81):
            raise AssertionError("reference move out of bounds idx=%r" % (idx,))
        if self.board[idx] != 0:
            raise AssertionError("reference move on occupied idx=%r" % (idx,))
        color = self.current_color
        self.board = list(self.board)
        self.board[idx] = color
        self.moves_count += 1
        self.last_move_idx = idx
        line = ref_line_at(self.board, idx, color)
        self.win_line = line
        if line:
            self.status = "finished"
            self.winner = color
            self.end_reason = "win"
        elif self.moves_count == 81:
            self.status = "finished"
            self.winner = 0
            self.end_reason = "draw"
            self.win_line = []
        else:
            self.current_color = 3 - color
        self.version += 1

    def rematch(self) -> None:
        """双方 ready 后重开：起始色取反、清盘、version+1。"""
        self.starter_color = 3 - self.starter_color
        self.board = [0] * 81
        self.current_color = self.starter_color
        self.version += 1
        self.last_move_idx = -1
        self.winner = None
        self.win_line = []
        self.end_reason = None
        self.status = "playing"
        self.moves_count = 0


# ---------------------------------------------------------------------------
# 100 盘确定性动作脚本生成器
# ---------------------------------------------------------------------------
def _generate_lines() -> Dict[str, List[List[int]]]:
    horizontal: List[List[int]] = []
    vertical: List[List[int]] = []
    diag_main: List[List[int]] = []
    diag_anti: List[List[int]] = []
    for r in range(9):
        for c0 in (0, 2, 4):
            horizontal.append([r * 9 + c0 + k for k in range(5)])
    for c in range(9):
        for r0 in (0, 2, 4):
            vertical.append([(r0 + k) * 9 + c for k in range(5)])
    for r0 in range(5):
        for c0 in range(5):
            if (r0 + c0) % 2 == 0:
                diag_main.append([(r0 + k) * 9 + (c0 + k) for k in range(5)])
    for r0 in range(5):
        for c4 in range(4, 9):
            if (r0 + c4) % 2 == 0:
                diag_anti.append([(r0 + k) * 9 + (c4 - k) for k in range(5)])
    long_lines = [
        [37, 38, 39, 40, 41, 42],  # 横向 6 连（第 4 行 1..6 列）
        [13, 22, 31, 40, 49, 58],  # 纵向 6 连（第 4 列 1..6 行）
        [10, 20, 30, 40, 50, 60],  # 主对角 6 连
        [16, 24, 32, 40, 48, 56],  # 副对角 6 连
        [0, 1, 2, 3, 4, 5, 6],  # 横向 7 连（长连）
        [31, 40, 49, 58, 67, 76],  # 纵向 6 连（第 4 列 3..8 行）
        [20, 29, 38, 47, 56, 65],  # 纵向 6 连（第 2 列 2..7 行）
        [9, 18, 27, 36, 45, 54],  # 纵向 6 连（第 0 列 1..6 行）
    ]
    return {"h": horizontal, "v": vertical, "d": diag_main, "a": diag_anti, "long": long_lines}


LINES = _generate_lines()
_FILLER_PRIORITY = [
    0, 8, 72, 80, 36, 44, 4, 76, 2, 6, 74, 78, 18, 62, 20, 60, 24, 56, 30, 50, 32, 48,
]
FILLER_ORDER = _FILLER_PRIORITY + [cell for cell in range(81) if cell not in _FILLER_PRIORITY]
# 81 格满盘且横/竖/两条斜线均无 5 连的确定性着色（41 个 "1"、40 个 "2"），用于构造 81 手平局。
DRAW_PATTERN = "222111121111122122121222212221221121211212211112111122211221111221221211212221212"


def pick_filler(ref: RefGame, color: int, forbidden: set) -> int:
    """挑选一个不会提前结束对局、也不占胜线的垫子落点（确定性贪心）。"""
    for cell in FILLER_ORDER:
        if cell in forbidden or ref.board[cell] != 0:
            continue
        probe = ref.copy()
        if probe.current_color != color:
            raise AssertionError("filler turn mismatch")
        probe.move(cell)
        if probe.status == "playing":
            return cell
    raise AssertionError("unable to find a safe filler cell")


def build_decisive_script(kind: str, winner: int, line: List[int], starter_color: int) -> List[int]:
    """构造以 winner 完成指定连珠线（5 连或 6/7 长连）结束的合法动作序列。"""
    n = len(line)
    if n == 5:
        order = list(line)
    elif n >= 6:
        # 先占两段再补中间，让第 n 手一口气形成 6/7 长连（前 n-1 手不得出现 5 连）
        order = line[:3] + line[4:] + [line[3]]
    else:
        raise AssertionError("line too short")
    ref = RefGame()
    ref.status = "playing"
    ref.current_color = starter_color
    ref.starter_color = starter_color
    ref.version = 1
    forbidden = set(line)
    moves: List[int] = []
    used = 0
    while True:
        current = ref.current_color
        if current == winner:
            if used >= n:
                raise AssertionError("winning line did not finish the game: winner=%d line=%s" % (winner, line))
            cell = order[used]
            used += 1
        else:
            cell = pick_filler(ref, current, forbidden)
        moves.append(cell)
        ref.move(cell)
        if ref.status == "finished":
            break
        if len(moves) > 200:
            raise AssertionError("script builder runaway")
    # winLine 按连珠方向顺序返回（= 升序排列的 line），与落子顺序 order 无关
    if not (used == n and ref.winner == winner and ref.win_line == list(line) and ref.end_reason == "win"):
        raise AssertionError(
            "script mismatch winner=%s line=%s order=%s got winner=%s winLine=%s" % (winner, line, order, ref.winner, ref.win_line)
        )
    return moves


def build_draw_script(starter_color: int) -> List[int]:
    """构造 81 手满盘平局（先手拿 41 格、后手拿 40 格；终盘无任何 5 连）。"""
    if len(DRAW_PATTERN) != 81 or DRAW_PATTERN.count("1") != 41 or DRAW_PATTERN.count("2") != 40:
        raise AssertionError("draw pattern metadata mismatch")
    set41 = [i for i, ch in enumerate(DRAW_PATTERN) if ch == "1"]
    set40 = [i for i, ch in enumerate(DRAW_PATTERN) if ch == "2"]
    moves: List[int] = []
    for k in range(41):
        moves.append(set41[k])
        if k < 40:
            moves.append(set40[k])
    if len(moves) != 81:
        raise AssertionError("draw script length")
    ref = RefGame()
    ref.status = "playing"
    ref.current_color = starter_color
    ref.starter_color = starter_color
    ref.version = 1
    for cell in moves:
        ref.move(cell)
    if not (ref.status == "finished" and ref.winner == 0 and ref.end_reason == "draw" and ref.moves_count == 81):
        raise AssertionError("draw script did not end in draw: %s %s" % (ref.status, ref.winner))
    for cell in set41:
        if ref.board[cell] != starter_color:
            raise AssertionError("draw pattern color mismatch (41 set)")
    for cell in set40:
        if ref.board[cell] != 3 - starter_color:
            raise AssertionError("draw pattern color mismatch (40 set)")
    return moves


def build_game_plan() -> List[Dict[str, Any]]:
    """100 盘固定动作脚本计划（确定性随机种子 20261227）。"""
    rng = random.Random(20261227)
    plan: List[Dict[str, Any]] = []

    def add(kind: str, winner: int, starter: int, inject: bool, room_group: Optional[int] = None, game_index: Optional[int] = None) -> None:
        if kind == "draw":
            line: List[int] = []
            moves = build_draw_script(starter)
        else:
            line = list(rng.choice(LINES[kind]))
            moves = build_decisive_script(kind, winner, line, starter)
        plan.append(
            {
                "id": len(plan) + 1,
                "kind": kind,
                "winner": winner,
                "starter": starter,
                "line": line,
                "moves": moves,
                "inject": inject,
                "room_group": room_group,
                "room_game_index": game_index,
            }
        )

    kinds = ["h", "v", "d", "a", "long"]
    # A 组：32 盘干净对局（黑/白各 16 胜，覆盖横/竖/斜/长连）
    for i in range(32):
        add(kinds[i % 5], 1 if i % 2 == 0 else 2, 1, False)
    # B 组：40 盘带非法/越权/重复/过期版本注入
    for i in range(40):
        add(kinds[i % 5], 1 if (i % 4) < 2 else 2, 1, True)
    # C 组：8 盘 81 手平局（4 盘带轻度非法注入）
    for i in range(8):
        add("draw", 0, 1, i % 2 == 0)
    # D 组：10 个房间各下 2 盘（再来一局先手互换）
    for g in range(10):
        add(kinds[g % 5], 1 if g % 2 == 0 else 2, 1, g >= 5, room_group=g, game_index=0)
        add(kinds[(g + 2) % 5], 2 if g % 2 == 0 else 1, 2, g >= 5, room_group=g, game_index=1)
    if len(plan) != 100:
        raise AssertionError("plan length != 100")
    attach_expected(plan)
    return plan


def attach_expected(plan: List[Dict[str, Any]]) -> None:
    """用独立参考状态机回放每盘脚本并写入预期终局（含版本号）。"""
    refs: Dict[int, RefGame] = {}
    for entry in plan:
        group = entry["room_group"]
        if group is None:
            ref = RefGame()
            ref.joined()
        else:
            if group not in refs:
                ref = RefGame()
                ref.joined()
            else:
                ref = refs[group]
                ref.rematch()
            refs[group] = ref
        if not (ref.status == "playing" and ref.current_color == entry["starter"]):
            raise AssertionError("plan starter mismatch at game %d" % entry["id"])
        for mv in entry["moves"]:
            ref.move(mv)
        if not (ref.status == "finished" and ref.winner == entry["winner"]):
            raise AssertionError("plan final mismatch at game %d" % entry["id"])
        if entry["winner"] in (1, 2):
            if ref.win_line != entry["line"]:
                raise AssertionError("plan winLine mismatch at game %d" % entry["id"])
        elif ref.win_line:
            raise AssertionError("draw game has winLine at game %d" % entry["id"])
        entry["expected"] = {
            "board": list(ref.board),
            "winner": ref.winner,
            "winLine": list(ref.win_line),
            "version": ref.version,
            "currentColor": ref.current_color,
            "lastMoveIdx": ref.last_move_idx,
            "endReason": ref.end_reason,
            "status": ref.status,
            "movesCount": ref.moves_count,
            "starterColor": ref.starter_color,
        }


def summarize_plan(plan: List[Dict[str, Any]]) -> Dict[str, Any]:
    kinds: Dict[str, int] = {}
    winners: Dict[str, int] = {"black": 0, "white": 0, "draw": 0}
    inject_count = 0
    draw_lengths: List[int] = []
    long_lengths: List[int] = []
    room_groups = set()
    starters = {1: 0, 2: 0}
    for entry in plan:
        kinds[entry["kind"]] = kinds.get(entry["kind"], 0) + 1
        winners[{0: "draw", 1: "black", 2: "white"}[entry["winner"]]] += 1
        starters[entry["starter"]] += 1
        if entry["inject"]:
            inject_count += 1
        if entry["kind"] == "draw":
            draw_lengths.append(len(entry["moves"]))
        if entry["kind"] == "long":
            long_lengths.append(len(entry["line"]))
        if entry["room_group"] is not None:
            room_groups.add(entry["room_group"])
    return {
        "games": len(plan),
        "kinds": kinds,
        "winners": winners,
        "injected_games": inject_count,
        "draw_lengths": sorted(set(draw_lengths)),
        "long_connect_lengths": sorted(set(long_lengths)),
        "rematch_room_groups": len(room_groups),
        "starters": {"black_first": starters[1], "white_first": starters[2]},
        "total_scripted_moves": sum(len(e["moves"]) for e in plan),
        "rooms_needed": sum(1 for e in plan if e["room_group"] is None) + len(room_groups),
    }


# ---------------------------------------------------------------------------
# 断言与 state 校验工具
# ---------------------------------------------------------------------------
REQUIRED_STATE_KEYS = (
    "code", "gameId", "status", "board", "currentColor", "version", "lastMoveIdx",
    "winner", "winLine", "endReason", "seats", "rematch", "createdAt", "hostSeat",
)
ALLOWED_STATE_KEYS = set(REQUIRED_STATE_KEYS) | {"finished", "movesCount"}
CORE_FIELDS = (
    "code", "gameId", "status", "board", "currentColor", "version", "lastMoveIdx",
    "winner", "winLine", "endReason", "hostSeat", "finished", "movesCount",
)


def assert_ok(tc: unittest.TestCase, resp: Resp, label: str = "") -> Dict[str, Any]:
    if not resp.ok:
        tc.fail("%s: expected 200 ok, got HTTP %s body=%s" % (label, resp.status, sanitize_text(resp.text[:400])))
    assert isinstance(resp.json, dict)
    return resp.json


def assert_err(
    tc: unittest.TestCase,
    resp: Resp,
    status: int,
    code: str,
    label: str = "",
    has_state: Optional[bool] = None,
) -> Dict[str, Any]:
    if resp.status != status or not isinstance(resp.json, dict) or resp.json.get("ok") is not False or resp.json.get("error") != code:
        tc.fail(
            "%s: expected HTTP %s %s, got HTTP %s error=%r body=%s"
            % (label, status, code, resp.status, (resp.json or {}).get("error") if isinstance(resp.json, dict) else None, sanitize_text(resp.text[:400]))
        )
    assert isinstance(resp.json, dict)
    if has_state is True:
        tc.assertIn("state", resp.json, "%s: error response should carry state" % label)
    elif has_state is False:
        tc.assertNotIn("state", resp.json, "%s: error response should not carry state" % label)
    return resp.json


def assert_api_headers(tc: unittest.TestCase, resp: Resp, label: str = "") -> None:
    headers = resp.headers
    cache = " ".join(headers.get("cache-control", [])).lower()
    tc.assertIn("no-store", cache, "%s: Cache-Control no-store missing (%r)" % (label, cache))
    tc.assertEqual(headers.get("x-content-type-options"), ["nosniff"], "%s: nosniff missing" % label)
    tc.assertNotIn("access-control-allow-origin", headers, "%s: CORS wildcard/origin header present" % label)
    tc.assertNotIn("access-control-allow-credentials", headers, "%s: CORS credentials header present" % label)
    tc.assertNotIn("access-control-allow-methods", headers, "%s: CORS methods header present" % label)
    content_type = (headers.get("content-type") or [""])[0].lower()
    tc.assertIn("application/json", content_type, "%s: content-type is not JSON (%r)" % (label, content_type))
    tc.assertIn("no-referrer", " ".join(headers.get("referrer-policy", [])).lower(), "%s: referrer-policy missing" % label)


def assert_static_headers(tc: unittest.TestCase, resp: Resp, label: str = "") -> None:
    headers = resp.headers
    tc.assertEqual(headers.get("x-content-type-options"), ["nosniff"], "%s: nosniff missing" % label)
    tc.assertNotIn("access-control-allow-origin", headers, "%s: CORS header present on static" % label)
    tc.assertIn("no-referrer", " ".join(headers.get("referrer-policy", [])).lower(), "%s: referrer-policy missing" % label)


def validate_state_schema(tc: unittest.TestCase, state: Any, label: str = "") -> None:
    tc.assertIsInstance(state, dict, "%s: state must be dict" % label)
    for key in REQUIRED_STATE_KEYS:
        tc.assertIn(key, state, "%s: state missing key %r" % (label, key))
    extra = set(state.keys()) - ALLOWED_STATE_KEYS
    tc.assertFalse(extra, "%s: unexpected state keys (potential secret leak): %r" % (label, sorted(extra)))
    tc.assertEqual(state["gameId"], "paw_bamboo_gomoku", label)
    tc.assertRegex(str(state["code"]), r"^[0-9]{6}$", label)
    tc.assertIn(state["status"], ("waiting", "playing", "finished", "closed"), label)
    board = state["board"]
    tc.assertIsInstance(board, list, label)
    tc.assertEqual(len(board), 81, label)
    tc.assertTrue(all(isinstance(v, int) and not isinstance(v, bool) and v in (0, 1, 2) for v in board), "%s: board values" % label)
    tc.assertIn(state["currentColor"], (1, 2), label)
    tc.assertTrue(isinstance(state["version"], int) and not isinstance(state["version"], bool) and state["version"] >= 0, label)
    tc.assertTrue(isinstance(state["lastMoveIdx"], int) and not isinstance(state["lastMoveIdx"], bool), label)
    tc.assertTrue(-1 <= state["lastMoveIdx"] <= 80, label)
    tc.assertIn(state["winner"], (None, 0, 1, 2), label)
    win_line = state["winLine"]
    tc.assertIsInstance(win_line, list, label)
    tc.assertTrue(all(isinstance(v, int) and 0 <= v <= 80 for v in win_line), "%s: winLine values" % label)
    tc.assertIn(state["endReason"], (None, "win", "draw", "disconnect", "abandoned"), label)
    seats = state["seats"]
    tc.assertIsInstance(seats, list, label)
    tc.assertEqual(len(seats), 2, label)
    for expected_seat, seat in enumerate(seats):
        tc.assertIsInstance(seat, dict, label)
        tc.assertEqual(seat.get("seat"), expected_seat, label)
        tc.assertIsInstance(seat.get("joined"), bool, label)
        tc.assertIsInstance(seat.get("name"), str, label)
        tc.assertIsInstance(seat.get("online"), bool, label)
        ago = seat.get("lastSeenAgoMs")
        if seat.get("joined"):
            tc.assertTrue(isinstance(ago, int) and ago >= 0, "%s: joined seat lastSeenAgoMs" % label)
        else:
            tc.assertIsNone(ago, "%s: unjoined seat lastSeenAgoMs must be null" % label)
    rematch = state["rematch"]
    tc.assertIsInstance(rematch, dict, label)
    ready = rematch.get("ready")
    tc.assertIsInstance(ready, list, label)
    tc.assertTrue(all(v in (0, 1) for v in ready), "%s: rematch.ready values" % label)
    tc.assertEqual(state["hostSeat"], 0, label)
    tc.assertTrue(isinstance(state["createdAt"], int) and state["createdAt"] > 1500000000000, label)
    tc.assertEqual(state.get("finished"), state["status"] == "finished", "%s: finished flag" % label)
    tc.assertEqual(state.get("movesCount"), sum(1 for v in board if v != 0), "%s: movesCount" % label)
    # state 不允许携带 token / IP / 会话秘密
    dumped = json.dumps(state, ensure_ascii=False).lower()
    tc.assertNotIn('"token"', dumped, "%s: token key leaked in state" % label)
    tc.assertNotIn("127.0.0.1", dumped, "%s: loopback IP leaked in state" % label)
    tc.assertNotIn("x-room-token", dumped, label)


def compare_state(
    tc: unittest.TestCase,
    state: Any,
    ref: RefGame,
    ready: List[int],
    label: str = "",
    secret_tokens: Tuple[str, ...] = (),
) -> None:
    validate_state_schema(tc, state, label)
    expected = {
        "status": ref.status,
        "board": list(ref.board),
        "currentColor": ref.current_color,
        "version": ref.version,
        "lastMoveIdx": ref.last_move_idx,
        "winner": ref.winner,
        "winLine": list(ref.win_line),
        "endReason": ref.end_reason,
        "finished": ref.status == "finished",
        "movesCount": ref.moves_count,
    }
    actual = {key: state.get(key) for key in expected}
    if actual != expected:
        tc.fail("%s: state mismatch vs reference\n  expected=%s\n  actual  =%s" % (label, canonical(expected), canonical(actual)))
    tc.assertEqual(state["rematch"]["ready"], sorted(ready), "%s: rematch.ready" % label)
    dumped = json.dumps(state, ensure_ascii=False)
    for tok in secret_tokens:
        if tok:
            tc.assertNotIn(tok, dumped, "%s: seat token leaked in state" % label)


def comparable_state_digest(state: Dict[str, Any]) -> str:
    """跨客户端 state 摘要：排除随请求时刻变化的 lastSeenAgoMs。"""
    clone = json.loads(json.dumps(state, ensure_ascii=False))
    for seat in clone.get("seats", []):
        seat.pop("lastSeenAgoMs", None)
    return canonical(clone)


def waiting_ref() -> Dict[str, Any]:
    return {
        "status": "waiting",
        "board": [0] * 81,
        "currentColor": 1,
        "version": 0,
        "lastMoveIdx": -1,
        "winner": None,
        "winLine": [],
        "endReason": None,
        "finished": False,
        "movesCount": 0,
        "rematch": {"ready": []},
    }


def play_legal_moves(
    tc: unittest.TestCase,
    host: ApiClient,
    guest: ApiClient,
    code: str,
    host_tok: str,
    guest_tok: str,
    moves: List[int],
    ref: RefGame,
    label: str = "",
    secret_tokens: Tuple[str, ...] = (),
) -> None:
    for mi, idx in enumerate(moves):
        mover_color = ref.current_color
        mover = host if mover_color == 1 else guest
        tok = host_tok if mover_color == 1 else guest_tok
        resp = mover.move(code, idx, ref.version, tok)
        data = assert_ok(tc, resp, "%s move %d" % (label, mi))
        assert_api_headers(tc, resp, "%s move %d" % (label, mi))
        ref.move(idx)
        compare_state(tc, data["state"], ref, [], "%s move %d" % (label, mi), secret_tokens)


def make_room(
    tc: unittest.TestCase,
    host: ApiClient,
    guest: ApiClient,
    host_name: Any = None,
    guest_name: Any = None,
) -> Dict[str, Any]:
    create_resp = host.create(host_name) if host_name is not None else host.create()
    create_data = assert_ok(tc, create_resp, "create")
    code = create_data.get("code")
    tc.assertIsInstance(code, str, "create: code must be str")
    tc.assertRegex(code, r"^[0-9]{6}$", "create: code format")
    tc.assertEqual(create_data.get("seat"), 0)
    tc.assertIn("token", create_data)
    join_resp = guest.join(code, guest_name) if guest_name is not None else guest.join(code)
    join_data = assert_ok(tc, join_resp, "join")
    tc.assertEqual(join_data.get("code"), code)
    tc.assertEqual(join_data.get("seat"), 1)
    tc.assertIn("token", join_data)
    return {
        "code": code,
        "host_token": create_data["token"],
        "guest_token": join_data["token"],
        "create": create_data,
        "join": join_data,
    }


# ===========================================================================
# 测试用例
# ===========================================================================
class BaseCase(unittest.TestCase):
    def assert_headers_api(self, resp: Resp, label: str = "") -> None:
        assert_api_headers(self, resp, label)

    def assert_headers_static(self, resp: Resp, label: str = "") -> None:
        assert_static_headers(self, resp, label)


# ---------------------------------------------------------------------------
# 生命周期 / 协议语义
# ---------------------------------------------------------------------------
class LifecycleTest(BaseCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ServerProc(
            ["--disconnect-ttl", "120", "--room-idle-ttl", "1800", "--join-ttl", "300", "--rate-limit", "100000"],
            port=0,
            tag="lifecycle",
        )
        cls.host = cls.server.client("life-host")
        cls.guest = cls.server.client("life-guest")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def _new_clients(self, tag: str) -> Tuple[ApiClient, ApiClient]:
        return self.server.client(tag + "-host"), self.server.client(tag + "-guest")

    def test_api_lan_origin_host_and_headers(self) -> None:
        resp = self.host.get_lan()
        data = assert_ok(self, resp, "GET /api/lan")
        self.assertEqual(set(data.keys()), {"ok", "protocol", "gameId", "port", "ips"})
        self.assertEqual(data["protocol"], "paw-lan-v1")
        self.assertEqual(data["gameId"], "paw_bamboo_gomoku")
        self.assertEqual(data["port"], self.server.port)
        self.assertEqual(data["ips"], ["127.0.0.1"])
        self.assertNotIn("token", resp.text.lower())
        assert_api_headers(self, resp, "GET /api/lan")
        port = self.server.port
        # 允许：Origin 缺失、等于本机 127.0.0.1 / localhost 来源
        for origin in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port):
            r = self.host.raw("GET", "/api/lan", headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"})
            assert_ok(self, r, "lan origin %s" % origin)
            assert_api_headers(self, r, "lan origin %s" % origin)
        r = self.host.raw("GET", "/api/lan", headers={"Host": "localhost:%d" % port})
        assert_ok(self, r, "lan Host localhost")
        r = self.host.raw("GET", "/api/lan", headers={"Origin": "http://evil.example"})
        assert_err(self, r, 403, "BAD_ORIGIN", "bad origin")
        r = self.host.raw("GET", "/api/lan", headers={"Origin": "null"})
        assert_err(self, r, 403, "BAD_ORIGIN", "Origin null")
        r = self.host.raw("GET", "/api/lan", headers={"Origin": "http://127.0.0.1:%d" % (port + 1)})
        assert_err(self, r, 403, "BAD_ORIGIN", "wrong port origin")
        r = self.host.raw("GET", "/api/lan", headers={"Origin": "https://127.0.0.1:%d" % port})
        assert_err(self, r, 403, "BAD_ORIGIN", "https origin")
        r = self.host.raw("GET", "/api/lan", headers={"Host": "evil.example"})
        assert_err(self, r, 403, "BAD_HOST", "bad host")
        r = self.host.raw("GET", "/api/lan", headers={"Sec-Fetch-Site": "cross-site"})
        assert_err(self, r, 403, "BAD_ORIGIN", "cross-site fetch")
        r = self.host.raw("GET", "/api/lan", headers={"Sec-Fetch-Site": "same-site"})
        assert_err(self, r, 403, "BAD_ORIGIN", "same-site fetch")
        # 方法不匹配 / 未知路由
        r = self.host.raw("POST", "/api/lan", body={})
        assert_err(self, r, 405, "METHOD_NOT_ALLOWED", "POST lan")
        self.assertEqual(r.header("allow"), "GET")
        r = self.host.raw("OPTIONS", "/api/lan")
        assert_err(self, r, 405, "METHOD_NOT_ALLOWED", "OPTIONS lan")
        r = self.host.raw("GET", "/api/does-not-exist")
        assert_err(self, r, 404, "NOT_FOUND", "unknown api")
        METRICS.setdefault("lifecycle", {})["api_lan"] = {
            "protocol": data["protocol"],
            "gameId": data["gameId"],
            "ips_loopback_only": data["ips"] == ["127.0.0.1"],
            "origin_and_host_checks": "pass",
        }

    def test_concurrent_duplicate_move_only_one_applies(self) -> None:
        """同一 token/同一 version 的两个并发落子请求：只允许一个成功，另一个幂等拒绝，棋盘只多一子。"""
        host, guest = self._new_clients("race")
        room = make_room(self, host, guest)
        code, th = room["code"], room["host_token"]
        barrier = threading.Barrier(2)
        results: List[Optional[Resp]] = [None, None]

        def worker(slot: int, cell: int) -> None:
            client = self.server.client("race-%d" % slot)
            barrier.wait(timeout=5)
            results[slot] = client.move(code, cell, 1, th)

        threads = [threading.Thread(target=worker, args=(0, 40)), threading.Thread(target=worker, args=(1, 41))]
        for th_obj in threads:
            th_obj.start()
        for th_obj in threads:
            th_obj.join(timeout=10)
        self.assertTrue(all(r is not None for r in results), "concurrent workers did not finish")
        resp_a, resp_b = results[0], results[1]
        assert resp_a is not None and resp_b is not None
        statuses = sorted([resp_a.status, resp_b.status])
        self.assertEqual(statuses, [200, 409], "并发重复提交应恰好一个成功一个被拒，实际 statuses=%r" % statuses)
        ok_resp = resp_a if resp_a.status == 200 else resp_b
        err_resp = resp_b if resp_a.status == 200 else resp_a
        data = assert_ok(self, ok_resp, "race winner")
        err = assert_err(self, err_resp, 409, "NOT_YOUR_TURN", "race loser", has_state=True)
        ref = RefGame()
        ref.joined()
        ref.move(data["state"]["lastMoveIdx"])
        compare_state(self, data["state"], ref, [], "race winner state", (th, room["guest_token"]))
        compare_state(self, err["state"], ref, [], "race loser error.state", (th, room["guest_token"]))
        final = assert_ok(self, host.state(code, th), "race final state")["state"]
        compare_state(self, final, ref, [], "race final state", (th, room["guest_token"]))
        self.assertEqual(sum(1 for v in final["board"] if v != 0), 1)
        self.assertEqual(final["version"], 2)
        self.assertEqual(final["currentColor"], 2)
        METRICS.setdefault("lifecycle", {})["concurrent_duplicate_move"] = {
            "requests": 2,
            "accepted": 1,
            "rejected": 1,
            "rejected_error": "NOT_YOUR_TURN",
            "board_stones_after": 1,
            "version_after": 2,
        }

    def test_create_join_state_and_basic_move(self) -> None:
        host, guest = self._new_clients("basic")
        create_resp = host.create()
        create_data = assert_ok(self, create_resp, "create")
        assert_api_headers(self, create_resp, "create")
        self.assertEqual(set(create_data.keys()), {"ok", "code", "token", "seat", "state"})
        code = create_data["code"]
        token_h = create_data["token"]
        self.assertRegex(code, r"^[0-9]{6}$")
        self.assertEqual(create_data["seat"], 0)
        self.assertIsInstance(token_h, str)
        self.assertRegex(token_h, TOKEN_RE)
        self.assertGreaterEqual(len(token_h), 32)  # token_urlsafe(24) => 32 chars / 192 bit
        create_state = create_data["state"]
        validate_state_schema(self, create_state, "create state")
        waiting = waiting_ref()
        for key, value in waiting.items():
            self.assertEqual(create_state[key], value, "create state field %s" % key)
        self.assertEqual(create_state["code"], code)
        self.assertEqual([s["joined"] for s in create_state["seats"]], [True, False])
        self.assertEqual(create_state["seats"][0]["name"], "汐汐")
        self.assertEqual(create_state["seats"][1]["name"], "奶橘")
        self.assertTrue(create_state["seats"][0]["online"])
        self.assertIsNone(create_state["seats"][1]["lastSeenAgoMs"])
        self.assertEqual(create_resp.text.count(token_h), 1, "create: token must appear exactly once in response body")

        # waiting 状态下房主可查 state
        r = host.state(code, token_h)
        sdata = assert_ok(self, r, "state waiting")
        assert_api_headers(self, r, "state waiting")
        compare_ready = sdata["state"]
        validate_state_schema(self, compare_ready, "state waiting")
        self.assertEqual(compare_ready["status"], "waiting")
        self.assertEqual(compare_ready["version"], 0)
        self.assertEqual(compare_ready["code"], code)

        # 加入：立即 playing、version 0->1、首局黑先
        join_resp = guest.join(code)
        join_data = assert_ok(self, join_resp, "join")
        assert_api_headers(self, join_resp, "join")
        self.assertEqual(set(join_data.keys()), {"ok", "code", "token", "seat", "state"})
        self.assertEqual(join_data["code"], code)
        self.assertEqual(join_data["seat"], 1)
        token_g = join_data["token"]
        self.assertNotEqual(token_g, token_h)
        self.assertRegex(token_g, TOKEN_RE)
        self.assertEqual(join_data["state"]["status"], "playing")
        self.assertEqual(join_data["state"]["version"], 1)
        self.assertEqual(join_data["state"]["currentColor"], 1)
        self.assertEqual(join_data["state"]["finished"], False)
        self.assertEqual([s["joined"] for s in join_data["state"]["seats"]], [True, True])
        self.assertTrue(all(s["online"] for s in join_data["state"]["seats"]))

        # 满员
        third = self.server.client("basic-third")
        r = third.join(code)
        assert_err(self, r, 409, "ROOM_FULL", "join full", has_state=False)

        # 双方 state 摘要一致（排除 lastSeenAgoMs）
        r1 = host.state(code, token_h)
        r2 = guest.state(code, token_g)
        st1 = assert_ok(self, r1, "host state")["state"]
        st2 = assert_ok(self, r2, "guest state")["state"]
        self.assertTrue(all(s["online"] for s in st1["seats"]))
        self.assertTrue(all(s["online"] for s in st2["seats"]))
        self.assertEqual(comparable_state_digest(st1), comparable_state_digest(st2))
        validate_state_schema(self, st2, "guest state")

        # 落子：来宾先手非法；房主合法；来宾合法
        ref = RefGame()
        ref.joined()
        r = guest.move(code, 40, ref.version, token_g)
        err = assert_err(self, r, 409, "NOT_YOUR_TURN", "guest first", has_state=True)
        compare_state(self, err["state"], ref, [], "guest first error.state", (token_h, token_g))
        r = host.move(code, 40, ref.version, token_h)
        mdata = assert_ok(self, r, "host move")
        ref.move(40)
        compare_state(self, mdata["state"], ref, [], "host move", (token_h, token_g))
        self.assertEqual(mdata["state"]["lastMoveIdx"], 40)
        self.assertEqual(mdata["state"]["currentColor"], 2)
        self.assertEqual(mdata["state"]["version"], 2)
        r = guest.move(code, 41, ref.version, token_g)
        mdata = assert_ok(self, r, "guest move")
        ref.move(41)
        compare_state(self, mdata["state"], ref, [], "guest move", (token_h, token_g))
        self.assertEqual(mdata["state"]["board"][40], 1)
        self.assertEqual(mdata["state"]["board"][41], 2)
        self.assertEqual(mdata["state"]["currentColor"], 1)
        self.assertEqual(mdata["state"]["version"], 3)

        # 已落子格不可再落（当前轮到房主）
        r = host.move(code, 40, ref.version, token_h)
        err = assert_err(self, r, 409, "CELL_OCCUPIED", "occupied", has_state=True)
        compare_state(self, err["state"], ref, [], "occupied error.state", (token_h, token_g))
        # 过期版本（房主仍为当前回合）
        r = host.move(code, 42, ref.version - 1, token_h)
        err = assert_err(self, r, 409, "STALE_VERSION", "stale version", has_state=True)
        compare_state(self, err["state"], ref, [], "stale error.state", (token_h, token_g))
        # 状态未变
        final_state = assert_ok(self, host.state(code, token_h), "state after illegal")["state"]
        compare_state(self, final_state, ref, [], "state after illegal", (token_h, token_g))
        self.assertEqual(mdata["state"]["version"], final_state["version"])

        METRICS.setdefault("lifecycle", {})["basic_flow"] = {
            "create_waiting_version": 0,
            "join_playing_version": 1,
            "moves": 2,
            "final_version": final_state["version"],
            "token_length": len(token_h),
            "token_min_bits_ok": len(token_h) >= 22,
            "digest_equal_both_clients": True,
        }

    def test_join_error_cases_and_normalization(self) -> None:
        host, guest = self._new_clients("join-err")
        # 未使用房码 → ROOM_NOT_FOUND
        r = guest.join(unused_code())
        assert_err(self, r, 404, "ROOM_NOT_FOUND", "join unknown", has_state=False)
        # 非法房码格式 → INVALID_CODE
        bad_codes: List[Any] = ["12345", "1234567", "abcdef", "12345a", " 12345", "１２３４５６", "", None, True, -1, 1000000, 1.5, [1], {"code": "123456"}]
        for bad in bad_codes:
            r = guest.raw("POST", "/api/room/join", body={"code": bad}, label="join bad code")
            assert_err(self, r, 400, "INVALID_CODE", "bad code %r" % (bad,), has_state=False)
        r = guest.raw("POST", "/api/room/join", body={"name": "无码"}, label="join missing code")
        assert_err(self, r, 400, "INVALID_CODE", "join missing code", has_state=False)
        for raw in (b"[]", b'"x"', b"123", b"null", b"{", b"not json"):
            r = guest.raw("POST", "/api/room/join", raw_body=raw, headers={"Content-Type": "application/json"}, label="join malformed body")
            assert_err(self, r, 400, "INVALID_BODY", "join raw %r" % raw[:12], has_state=False)
        r = guest.raw("POST", "/api/room/join", raw_body=b"", headers={"Content-Type": "application/json"}, label="join empty body")
        assert_err(self, r, 400, "INVALID_BODY", "join empty body", has_state=False)
        # 正常房间：满员 → ROOM_FULL（第三位不得入座）
        room = make_room(self, host, guest)
        code = room["code"]
        r = self.server.client("join-err-3").join(code)
        assert_err(self, r, 409, "ROOM_FULL", "join full", has_state=False)
        st = assert_ok(self, host.state(code, room["host_token"]), "state after full join")["state"]
        self.assertEqual(st["status"], "playing")
        self.assertEqual([s["joined"] for s in st["seats"]], [True, True])
        # 整数房码归一化（新房间；输出仍为 6 位字符串）
        room2_host, room2_guest = self._new_clients("join-int")
        create2 = assert_ok(self, room2_host.create(), "create2")
        code2 = create2["code"]
        r = room2_guest.raw("POST", "/api/room/join", body={"code": int(code2)}, label="join int code")
        jd = assert_ok(self, r, "join integer code")
        self.assertEqual(jd["code"], code2)
        self.assertRegex(jd["code"], r"^[0-9]{6}$")
        # 带前后空格房码
        room3_host, room3_guest = self._new_clients("join-space")
        create3 = assert_ok(self, room3_host.create(), "create3")
        r = room3_guest.join("  %s  " % create3["code"])
        assert_ok(self, r, "join spaced code")
        # 房主离开后 join → ROOM_CLOSED
        room4_host, room4_guest = self._new_clients("join-closed")
        room4 = make_room(self, room4_host, room4_guest)
        r = room4_host.leave(room4["code"], room4["host_token"])
        self.assertEqual(assert_ok(self, r, "leave host"), {"ok": True})
        r = self.server.client("join-closed-2").join(room4["code"])
        assert_err(self, r, 409, "ROOM_CLOSED", "join closed", has_state=False)
        METRICS.setdefault("lifecycle", {})["join_errors"] = {
            "unknown_room": "404 ROOM_NOT_FOUND",
            "malformed_codes_tested": len(bad_codes) + 1,
            "full_room": "409 ROOM_FULL",
            "closed_room": "409 ROOM_CLOSED",
            "integer_and_spaced_code_normalization": True,
        }

    def test_move_validation_errors_leave_state_untouched(self) -> None:
        host, guest = self._new_clients("move-err")
        room = make_room(self, host, guest)
        code, token_h, token_g = room["code"], room["host_token"], room["guest_token"]
        ref = RefGame()
        ref.joined()
        play_legal_moves(self, host, guest, code, token_h, token_g, [40, 0], ref, "setup", (token_h, token_g))
        self.assertEqual(ref.current_color, 1)  # 轮到房主
        self.assertEqual(ref.version, 3)
        checks = 0
        other = make_room(self, *self._new_clients("move-err-other"))

        def verify_unchanged(label: str) -> None:
            nonlocal checks
            st = assert_ok(self, host.state(code, token_h), label + " state")["state"]
            compare_state(self, st, ref, [], label + " state", (token_h, token_g))
            checks += 1

        cases: List[Tuple[str, Resp, int, str, Optional[bool]]] = []
        cases.append(("guest wrong turn", guest.move(code, 41, ref.version, token_g), 409, "NOT_YOUR_TURN", True))
        cases.append(("stale version -1", host.move(code, 41, ref.version - 1, token_h), 409, "STALE_VERSION", True))
        cases.append(("stale version +1", host.move(code, 41, ref.version + 1, token_h), 409, "STALE_VERSION", True))
        cases.append(("stale version 0", host.move(code, 41, 0, token_h), 409, "STALE_VERSION", True))
        cases.append(("occupied own", host.move(code, 40, ref.version, token_h), 409, "CELL_OCCUPIED", True))
        cases.append(("occupied other", host.move(code, 0, ref.version, token_h), 409, "CELL_OCCUPIED", True))
        cases.append(("idx 81", host.move(code, 81, ref.version, token_h), 400, "OUT_OF_BOUNDS", True))
        cases.append(("idx -1", host.move(code, -1, ref.version, token_h), 400, "OUT_OF_BOUNDS", True))
        cases.append(("idx 999", host.move(code, 999, ref.version, token_h), 400, "OUT_OF_BOUNDS", True))
        cases.append(("idx str", host.move(code, "41", ref.version, token_h), 400, "INVALID_INDEX", True))
        cases.append(("idx float", host.move(code, 41.0, ref.version, token_h), 400, "INVALID_INDEX", True))
        cases.append(("idx float2", host.move(code, 41.5, ref.version, token_h), 400, "INVALID_INDEX", True))
        cases.append(("idx bool", host.move(code, True, ref.version, token_h), 400, "INVALID_INDEX", True))
        cases.append(("idx null", host.move(code, None, ref.version, token_h), 400, "INVALID_INDEX", True))
        cases.append(("version str", host.move(code, 41, str(ref.version), token_h), 400, "INVALID_VERSION", True))
        cases.append(("version float", host.move(code, 41, float(ref.version), token_h), 400, "INVALID_VERSION", True))
        cases.append(("version bool", host.move(code, 41, True, token_h), 400, "INVALID_VERSION", True))
        cases.append(("version negative", host.move(code, 41, -1, token_h), 400, "INVALID_VERSION", True))
        cases.append(("version null", host.move(code, 41, None, token_h), 400, "INVALID_VERSION", True))
        cases.append(("missing token", host.move(code, 41, ref.version, None), 401, "BAD_TOKEN", False))
        cases.append(("wrong token", host.move(code, 41, ref.version, "not-a-real-token-" + "x" * 16), 401, "BAD_TOKEN", False))
        cases.append(("foreign token", host.move(code, 41, ref.version, other["host_token"]), 401, "BAD_TOKEN", False))
        cases.append(("missing code", host.raw("POST", "/api/room/move", body={"idx": 41, "version": ref.version}, token=token_h), 400, "INVALID_CODE", False))
        cases.append(("bad code", host.move("12", 41, ref.version, token_h), 400, "INVALID_CODE", False))
        cases.append(("unknown room", host.move(unused_code(), 41, ref.version, token_h), 404, "ROOM_NOT_FOUND", False))
        cases.append(("empty token", host.move(code, 41, ref.version, ""), 401, "BAD_TOKEN", False))
        for label, resp, status, code_expected, has_state in cases:
            data = assert_err(self, resp, status, code_expected, label, has_state=has_state)
            assert_api_headers(self, resp, label)
            if has_state:
                compare_state(self, data["state"], ref, [], label + " error.state", (token_h, token_g))
            verify_unchanged(label)
        # 合法落子后重复提交 / 过期版本
        r = host.move(code, 41, ref.version, token_h)
        md = assert_ok(self, r, "legal host move 41")
        ref.move(41)
        compare_state(self, md["state"], ref, [], "legal host move", (token_h, token_g))
        r = host.move(code, 41, ref.version - 1, token_h)
        data = assert_err(self, r, 409, "NOT_YOUR_TURN", "duplicate resubmit", has_state=True)
        compare_state(self, data["state"], ref, [], "duplicate resubmit state", (token_h, token_g))
        verify_unchanged("after duplicate")
        r = guest.move(code, 41, ref.version, token_g)
        data = assert_err(self, r, 409, "CELL_OCCUPIED", "guest occupied", has_state=True)
        compare_state(self, data["state"], ref, [], "guest occupied state", (token_h, token_g))
        verify_unchanged("after guest occupied")
        r = guest.move(code, 42, ref.version - 1, token_g)
        data = assert_err(self, r, 409, "STALE_VERSION", "guest stale", has_state=True)
        compare_state(self, data["state"], ref, [], "guest stale state", (token_h, token_g))
        r = guest.move(code, 42, ref.version, token_g)
        md = assert_ok(self, r, "legal guest move 42")
        ref.move(42)
        compare_state(self, md["state"], ref, [], "legal guest move", (token_h, token_g))

        # 终局后落子：GAME_OVER，状态不变
        host2, guest2 = self._new_clients("move-over")
        room2 = make_room(self, host2, guest2)
        code2, th2, tg2 = room2["code"], room2["host_token"], room2["guest_token"]
        ref2 = RefGame()
        ref2.joined()
        win_moves = build_decisive_script("h", 1, [36, 37, 38, 39, 40], 1)
        play_legal_moves(self, host2, guest2, code2, th2, tg2, win_moves, ref2, "win setup", (th2, tg2))
        self.assertEqual(ref2.status, "finished")
        empty_cell = next(i for i, v in enumerate(ref2.board) if v == 0)
        for label, client, tok in (("winner post-game", host2, th2), ("loser post-game", guest2, tg2)):
            r = client.move(code2, empty_cell, ref2.version, tok)
            data = assert_err(self, r, 409, "GAME_OVER", label, has_state=True)
            compare_state(self, data["state"], ref2, [], label + " state", (th2, tg2))
        r = host2.move(code2, empty_cell, ref2.version - 1, th2)
        assert_err(self, r, 409, "GAME_OVER", "stale post-game", has_state=True)
        st2 = assert_ok(self, guest2.state(code2, tg2), "post-game state")["state"]
        compare_state(self, st2, ref2, [], "post-game state", (th2, tg2))
        METRICS.setdefault("lifecycle", {})["move_validation"] = {
            "cases_exercised": checks + len(cases) + 6,
            "illegal_state_changes": 0,
            "terminal_rejects": 3,
        }

    def test_rematch_ready_and_starter_rotation(self) -> None:
        host, guest = self._new_clients("rematch")
        room = make_room(self, host, guest)
        code, token_h, token_g = room["code"], room["host_token"], room["guest_token"]
        ref = RefGame()
        ref.joined()
        # 未终局 → GAME_NOT_OVER
        r = host.rematch(code, token_h)
        data = assert_err(self, r, 409, "GAME_NOT_OVER", "rematch before finish", has_state=True)
        compare_state(self, data["state"], ref, [], "rematch early state", (token_h, token_g))
        # waiting 房间 → ROOM_NOT_READY
        waiting_host = self.server.client("rematch-wait")
        create_w = assert_ok(self, waiting_host.create(), "create waiting")
        r = waiting_host.rematch(create_w["code"], create_w["token"])
        assert_err(self, r, 409, "ROOM_NOT_READY", "rematch waiting", has_state=True)

        # 第 1 局：黑先（starter=1），黑胜
        line1 = [36, 37, 38, 39, 40]
        moves1 = build_decisive_script("h", 1, line1, 1)
        play_legal_moves(self, host, guest, code, token_h, token_g, moves1, ref, "game1", (token_h, token_g))
        self.assertEqual(ref.winner, 1)
        self.assertEqual(ref.current_color, 1)
        self.assertEqual(ref.starter_color, 1)
        end_v1 = ref.version
        st = assert_ok(self, host.state(code, token_h), "state game1 end")["state"]
        compare_state(self, st, ref, [], "game1 end", (token_h, token_g))
        self.assertEqual(st["winLine"], line1)
        self.assertEqual(st["endReason"], "win")
        self.assertEqual(st["finished"], True)
        # 终局后不能再落子
        empty = next(i for i, v in enumerate(ref.board) if v == 0)
        assert_err(self, host.move(code, empty, ref.version, token_h), 409, "GAME_OVER", "post-game move", has_state=True)

        # 单方 ready：幂等、不改 version、ready=[0]
        r = host.rematch(code, token_h)
        data = assert_ok(self, r, "host ready")
        compare_state(self, data["state"], ref, [0], "host ready", (token_h, token_g))
        self.assertEqual(data["state"]["version"], end_v1)
        r = host.rematch(code, token_h)
        data = assert_ok(self, r, "host ready repeat")
        compare_state(self, data["state"], ref, [0], "host ready repeat", (token_h, token_g))
        self.assertEqual(data["state"]["version"], end_v1)
        # 对方 state 看到 ready=[0]
        stg = assert_ok(self, guest.state(code, token_g), "guest sees ready")["state"]
        compare_state(self, stg, ref, [0], "guest sees ready", (token_h, token_g))
        # 第二方 ready → 重开：starter 取反为 2，version+1，清盘
        r = guest.rematch(code, token_g)
        data = assert_ok(self, r, "guest ready restarts")
        ref.rematch()
        compare_state(self, data["state"], ref, [], "game2 start", (token_h, token_g))
        self.assertEqual(data["state"]["currentColor"], 2)
        self.assertEqual(data["state"]["version"], end_v1 + 1)
        self.assertEqual(data["state"]["board"], [0] * 81)
        self.assertEqual(data["state"]["winner"], None)
        self.assertEqual(data["state"]["endReason"], None)
        self.assertEqual(data["state"]["winLine"], [])
        self.assertEqual(data["state"]["lastMoveIdx"], -1)
        self.assertEqual(data["state"]["finished"], False)

        # 第 2 局：白先（starter=2），黑胜（黑为后手；用于区分“起始色取反” vs “3-currentColor”）
        line2 = [13, 22, 31, 40, 49]
        moves2 = build_decisive_script("v", 1, line2, 2)
        play_legal_moves(self, host, guest, code, token_h, token_g, moves2, ref, "game2", (token_h, token_g))
        self.assertEqual(ref.winner, 1)
        self.assertEqual(ref.current_color, 1)  # 黑方最后落子，终局不切换
        self.assertEqual(ref.starter_color, 2)
        st2 = assert_ok(self, host.state(code, token_h), "state game2 end")["state"]
        compare_state(self, st2, ref, [], "game2 end", (token_h, token_g))
        self.assertEqual(st2["winLine"], line2)
        # 第二次重开：来宾先 ready，然后房主 ready；starter 2->1，currentColor 必须为 1
        r = guest.rematch(code, token_g)
        data = assert_ok(self, r, "guest ready first")
        compare_state(self, data["state"], ref, [1], "guest ready first", (token_h, token_g))
        r = host.rematch(code, token_h)
        data = assert_ok(self, r, "host ready restarts")
        ref.rematch()
        compare_state(self, data["state"], ref, [], "game3 start", (token_h, token_g))
        self.assertEqual(data["state"]["currentColor"], 1, "先手互换必须按上一局起始色取反（2 -> 1），而非 3-currentColor（1 -> 2）")
        self.assertEqual(ref.starter_color, 1)

        # 第 3 局：黑先（starter=1），白胜（白为后手）；终局 currentColor=2；重开后必须为 2（而非 3-2=1）
        line3 = [10, 20, 30, 40, 50]
        moves3 = build_decisive_script("d", 2, line3, 1)
        play_legal_moves(self, host, guest, code, token_h, token_g, moves3, ref, "game3", (token_h, token_g))
        self.assertEqual(ref.winner, 2)
        self.assertEqual(ref.current_color, 2)
        self.assertEqual(ref.starter_color, 1)
        st3 = assert_ok(self, guest.state(code, token_g), "state game3 end")["state"]
        compare_state(self, st3, ref, [], "game3 end", (token_h, token_g))
        self.assertEqual(st3["winLine"], line3)
        r = host.rematch(code, token_h)
        assert_ok(self, r, "host ready game4")
        r = guest.rematch(code, token_g)
        data = assert_ok(self, r, "guest ready restarts game4")
        ref.rematch()
        compare_state(self, data["state"], ref, [], "game4 start", (token_h, token_g))
        self.assertEqual(data["state"]["currentColor"], 2, "先手互换必须按上一局起始色取反（1 -> 2），而非 3-currentColor（2 -> 1）")
        self.assertEqual(data["state"]["version"], st3["version"] + 1)
        METRICS.setdefault("lifecycle", {})["rematch"] = {
            "games_played": 3,
            "starter_sequence": [1, 2, 1, 2],
            "starter_based_toggle_verified": True,
            "partial_ready_keeps_version": True,
            "partial_ready_idempotent": True,
        }

    def test_guest_leave_and_rejoin(self) -> None:
        host, guest = self._new_clients("gleave")
        room = make_room(self, host, guest)
        code, token_h, token_g = room["code"], room["host_token"], room["guest_token"]
        ref = RefGame()
        ref.joined()
        play_legal_moves(self, host, guest, code, token_h, token_g, [40, 0, 41], ref, "pre-leave", (token_h, token_g))
        self.assertEqual(ref.current_color, 2)
        before_leave = assert_ok(self, host.state(code, token_h), "before guest leave")["state"]
        r = guest.leave(code, token_g)
        data = assert_ok(self, r, "guest leave")
        assert_api_headers(self, r, "guest leave")
        self.assertEqual(set(data.keys()), {"ok", "state"})
        # 期望：回 waiting、seat1 清空、清盘、endReason=abandoned、version+1、先手回到 starter_color
        ref.board = [0] * 81
        ref.win_line = []
        ref.winner = None
        ref.status = "waiting"
        ref.end_reason = "abandoned"
        ref.current_color = ref.starter_color
        ref.last_move_idx = -1
        ref.moves_count = 0
        ref.version += 1
        compare_state(self, data["state"], ref, [], "guest leave state", (token_h,))
        self.assertEqual(data["state"]["seats"][1]["joined"], False)
        self.assertEqual(data["state"]["seats"][1]["name"], "奶橘")
        self.assertIsNone(data["state"]["seats"][1]["lastSeenAgoMs"])
        self.assertEqual(data["state"]["seats"][0]["joined"], True)
        self.assertEqual(data["state"]["version"], before_leave["version"] + 1)
        # 旧来宾 token 立即失效
        for label, r2 in (
            ("old guest state", guest.state(code, token_g)),
            ("old guest move", guest.move(code, 42, ref.version, token_g)),
            ("old guest rematch", guest.rematch(code, token_g)),
            ("old guest leave", guest.leave(code, token_g)),
        ):
            assert_err(self, r2, 401, "BAD_TOKEN", label, has_state=False)
        # 房主 token 仍有效
        st_h = assert_ok(self, host.state(code, token_h), "host state after guest leave")["state"]
        compare_state(self, st_h, ref, [], "host state after guest leave", (token_h,))
        # 新房客用同一房码加入：全新一局、先手轮换为白（currentColor=2）
        guest2 = self.server.client("gleave-guest2")
        r = guest2.join(code, "新茶客")
        jd = assert_ok(self, r, "rejoin by new guest")
        old_version = ref.version
        ref.starter_color = 3 - ref.starter_color
        ref.board = [0] * 81
        ref.status = "playing"
        ref.current_color = ref.starter_color
        ref.version = old_version + 1
        ref.last_move_idx = -1
        ref.winner = None
        ref.win_line = []
        ref.end_reason = None
        ref.moves_count = 0
        compare_state(self, jd["state"], ref, [], "rejoin state", (token_h, jd["token"]))
        self.assertEqual(jd["state"]["currentColor"], 2)
        self.assertEqual(jd["state"]["seats"][1]["name"], "新茶客")
        self.assertEqual(jd["state"]["endReason"], None)
        self.assertEqual(jd["state"]["seats"][0]["name"], "汐汐")
        token_g2 = jd["token"]
        # 新房客（白）先手合法落子；旧 token 仍然无效
        r = guest2.move(code, 4, ref.version, token_g2)
        md = assert_ok(self, r, "new guest first move")
        ref.move(4)
        compare_state(self, md["state"], ref, [], "new guest move", (token_h, token_g2))
        assert_err(self, guest.state(code, token_g), 401, "BAD_TOKEN", "old token still bad")

        # 终局后离开：回 waiting、endReason=null、清盘、先手按下一局规则轮换
        host_b, guest_b = self._new_clients("gleave-finished")
        room_b = make_room(self, host_b, guest_b)
        code_b, th_b, tg_b = room_b["code"], room_b["host_token"], room_b["guest_token"]
        ref_b = RefGame()
        ref_b.joined()
        moves_b = build_decisive_script("h", 1, [36, 37, 38, 39, 40], 1)
        play_legal_moves(self, host_b, guest_b, code_b, th_b, tg_b, moves_b, ref_b, "gameB", (th_b, tg_b))
        self.assertEqual(ref_b.status, "finished")
        r = guest_b.leave(code_b, tg_b)
        data = assert_ok(self, r, "guest leave after finished")
        ref_b.board = [0] * 81
        ref_b.win_line = []
        ref_b.winner = None
        ref_b.status = "waiting"
        ref_b.end_reason = None
        ref_b.current_color = ref_b.starter_color
        ref_b.last_move_idx = -1
        ref_b.moves_count = 0
        ref_b.version += 1
        compare_state(self, data["state"], ref_b, [], "guest leave finished state", (th_b,))
        self.assertEqual(data["state"]["endReason"], None)
        self.assertEqual(data["state"]["seats"][1]["joined"], False)
        guest_b2 = self.server.client("gleave-finished-2")
        jd2 = assert_ok(self, guest_b2.join(code_b), "rejoin after finished leave")
        ref_b.starter_color = 3 - ref_b.starter_color
        ref_b.status = "playing"
        ref_b.current_color = ref_b.starter_color
        ref_b.version += 1
        compare_state(self, jd2["state"], ref_b, [], "rejoin finished state", (th_b, jd2["token"]))
        self.assertEqual(jd2["state"]["currentColor"], 2)
        METRICS.setdefault("lifecycle", {})["guest_leave"] = {
            "abandoned_end_reason": "abandoned",
            "old_token_invalid_immediately": True,
            "waiting_after_leave": True,
            "starter_rotates_on_next_join": [1, 2],
            "finished_leave_end_reason": None,
        }

    def test_host_leave_closes_room_within_3s(self) -> None:
        host, guest = self._new_clients("hleave")
        room = make_room(self, host, guest)
        code, token_h, token_g = room["code"], room["host_token"], room["guest_token"]
        ref = RefGame()
        ref.joined()
        play_legal_moves(self, host, guest, code, token_h, token_g, [40, 0], ref, "pre-leave", (token_h, token_g))
        before = assert_ok(self, guest.state(code, token_g), "before host leave")["state"]
        t0 = time.monotonic()
        r = host.leave(code, token_h)
        data = assert_ok(self, r, "host leave")
        self.assertEqual(data, {"ok": True})
        r = guest.state(code, token_g)
        elapsed = time.monotonic() - t0
        err = assert_err(self, r, 409, "ROOM_CLOSED", "guest state after host leave", has_state=True)
        assert_api_headers(self, r, "ROOM_CLOSED")
        self.assertLess(elapsed, 3.0, "房主离开后房间应在 3s 内关闭（实际 %.3fs）" % elapsed)
        closed_state = err["state"]
        validate_state_schema(self, closed_state, "closed state")
        self.assertEqual(closed_state["status"], "closed")
        self.assertEqual(closed_state["board"], before["board"])
        self.assertEqual(closed_state["version"], before["version"])
        self.assertTrue(all(s["online"] is False for s in closed_state["seats"]))
        # 关闭后所有带 token 操作 → ROOM_CLOSED；join → ROOM_CLOSED；错误 token → BAD_TOKEN
        empty = next(i for i, v in enumerate(ref.board) if v == 0)
        for label, r2 in (
            ("guest move closed", guest.move(code, empty, ref.version, token_g)),
            ("guest rematch closed", guest.rematch(code, token_g)),
            ("guest leave closed", guest.leave(code, token_g)),
            ("host state closed", host.state(code, token_h)),
            ("host leave again", host.leave(code, token_h)),
        ):
            assert_err(self, r2, 409, "ROOM_CLOSED", label, has_state=True)
        r = guest.raw("GET", "/api/room/state?code=%s" % code, token="wrong-" + "x" * 20)
        assert_err(self, r, 401, "BAD_TOKEN", "wrong token on closed room", has_state=False)
        r = self.server.client("hleave-third").join(code)
        assert_err(self, r, 409, "ROOM_CLOSED", "join closed room", has_state=False)
        # 服务仍存活，可开新房
        host2, guest2 = self._new_clients("hleave-new")
        room2 = make_room(self, host2, guest2)
        self.assertNotEqual(room2["code"], code)
        # waiting 房间房主离开同样立即关闭
        host_wait = self.server.client("hleave-wait")
        create_w = assert_ok(self, host_wait.create(), "create waiting room")
        t1 = time.monotonic()
        r = host_wait.leave(create_w["code"], create_w["token"])
        self.assertEqual(assert_ok(self, r, "waiting host leave"), {"ok": True})
        r = self.server.client("hleave-wait-guest").join(create_w["code"])
        elapsed_wait = time.monotonic() - t1
        assert_err(self, r, 409, "ROOM_CLOSED", "join after waiting host left", has_state=False)
        self.assertLess(elapsed_wait, 3.0)
        METRICS.setdefault("host_leave", {}).update(
            {
                "rooms_closed": 2,
                "guest_observed_closed_after_ms": round(elapsed * 1000.0, 2),
                "waiting_room_closed_after_ms": round(elapsed_wait * 1000.0, 2),
                "within_3s": True,
                "token_invalidated_after_close": True,
            }
        )

    def test_state_token_auth_and_no_secrets(self) -> None:
        host, guest = self._new_clients("auth")
        room = make_room(self, host, guest)
        code, token_h, token_g = room["code"], room["host_token"], room["guest_token"]
        other = make_room(self, *self._new_clients("auth-other"))
        # token 唯一且足够长
        self.assertNotEqual(token_h, token_g)
        self.assertGreaterEqual(len(token_h), 32)
        self.assertGreaterEqual(len(token_g), 32)
        self.assertRegex(token_h, TOKEN_RE)
        self.assertRegex(token_g, TOKEN_RE)
        # 正常 state
        r = host.state(code, token_h)
        st = assert_ok(self, r, "state host")["state"]
        assert_api_headers(self, r, "state host")
        self.assertNotIn("x-room-token", [k.lower() for k in r.headers.keys()])
        self.assertNotIn("set-cookie", r.headers)
        self.assertNotIn(token_h, r.text)
        self.assertNotIn(token_g, r.text)
        self.assertNotIn("token", r.text.lower())
        self.assertNotIn("127.0.0.1", r.text)
        validate_state_schema(self, st, "state host")
        # 大小写不敏感 header / 前后空格
        r = host.raw("GET", "/api/room/state?code=%s" % code, headers={"x-room-token": "  %s  " % token_h})
        assert_ok(self, r, "lowercase token header")
        # 缺失 / 错误 / 空 / 过长 token
        for label, tok in (("missing", None), ("empty", ""), ("spaces", "   "), ("short", "x" * 10), ("suffix", token_h + "x"), ("badchars", token_h[:16] + "!" * 8)):
            r = host.state(code, tok)
            assert_err(self, r, 401, "BAD_TOKEN", "state token %s" % label, has_state=False)
            assert_api_headers(self, r, "state token %s" % label)
        # 其它房间 token / query 中带 token（不接受）
        r = host.state(code, other["host_token"])
        assert_err(self, r, 401, "BAD_TOKEN", "foreign room token", has_state=False)
        r = host.raw("GET", "/api/room/state?code=%s&token=%s" % (code, token_h))
        assert_err(self, r, 401, "BAD_TOKEN", "token in query only", has_state=False)
        self.assertNotIn(token_h, r.text)
        r = host.raw("GET", "/api/room/state?code=%s&X-Room-Token=%s" % (code, token_h))
        assert_err(self, r, 401, "BAD_TOKEN", "token in query with header name", has_state=False)
        # move：token 只放在 body（不放 header）无效
        empty = 40
        r = host.raw("POST", "/api/room/move", body={"code": code, "idx": empty, "version": 1, "token": token_h}, label="token in body only")
        assert_err(self, r, 401, "BAD_TOKEN", "token in body only", has_state=False)
        # 状态未变
        st_after = assert_ok(self, host.state(code, token_h), "state after auth failures")["state"]
        self.assertEqual(st_after["version"], 1)
        self.assertEqual(st_after["board"], [0] * 81)
        # 错误房码 / 非法房码
        r = host.state(unused_code(), token_h)
        assert_err(self, r, 404, "ROOM_NOT_FOUND", "state unknown room", has_state=False)
        r = host.raw("GET", "/api/room/state?code=12", token=token_h)
        assert_err(self, r, 400, "INVALID_CODE", "state bad code", has_state=False)
        r = host.raw("GET", "/api/room/state", token=token_h)
        assert_err(self, r, 400, "INVALID_CODE", "state missing code", has_state=False)
        # /api/lan 不含 token
        lan = host.get_lan()
        self.assertNotIn(token_h, lan.text)
        self.assertNotIn(token_g, lan.text)
        METRICS.setdefault("lifecycle", {})["token_auth"] = {
            "token_length": len(token_h),
            "token_format_urlsafe_32": bool(TOKEN_RE.match(token_h)),
            "query_token_rejected": True,
            "state_contains_no_token_or_ip": True,
            "response_headers_no_token_cookie": True,
        }

    def test_name_handling_and_state_cleanliness(self) -> None:
        host, guest = self._new_clients("names")
        room = make_room(self, host, guest, host_name="  <b>汐汐</b>\n\t  ", guest_name="奶" * 30)
        code, token_h, token_g = room["code"], room["host_token"], room["guest_token"]
        st = assert_ok(self, host.state(code, token_h), "state names")["state"]
        self.assertEqual(st["seats"][0]["name"], "<b>汐汐</b>")
        self.assertEqual(len(st["seats"][1]["name"]), 16)
        self.assertEqual(st["seats"][1]["name"], "奶" * 16)
        # 非法 name 类型：create 不产生房间；join 不占座
        host2 = self.server.client("names-bad-create")
        for bad in (123, ["a"], {"a": 1}, True):
            r = host2.create(bad)
            assert_err(self, r, 400, "INVALID_BODY", "create bad name %r" % (bad,), has_state=False)
            self.assertNotIn("token", r.json or {})
        room2_host, room2_guest = self._new_clients("names2")
        create2 = assert_ok(self, room2_host.create(), "create2")
        for bad in (123, ["a"], {"a": 1}, True):
            r = room2_guest.raw("POST", "/api/room/join", body={"code": create2["code"], "name": bad}, label="join bad name")
            assert_err(self, r, 400, "INVALID_BODY", "join bad name %r" % (bad,), has_state=False)
        st_wait = assert_ok(self, room2_host.state(create2["code"], create2["token"]), "still waiting")["state"]
        self.assertEqual(st_wait["status"], "waiting")
        self.assertEqual(st_wait["seats"][1]["joined"], False)
        # 空/控制字符 name → 默认昵称
        r = room2_guest.join(create2["code"], " \t\n\x00 ")
        jd = assert_ok(self, r, "join control name")
        self.assertEqual(jd["state"]["seats"][1]["name"], "奶橘")
        # emoji 长度按码点截断到 16
        host3, guest3 = self._new_clients("names3")
        room3 = make_room(self, host3, guest3, host_name="🐱" * 20, guest_name="  a   b  ")
        st3 = assert_ok(self, host3.state(room3["code"], room3["host_token"]), "state emoji")["state"]
        self.assertEqual(len(st3["seats"][0]["name"]), 16)
        self.assertEqual(st3["seats"][1]["name"], "a b")
        # state 不含任何会话秘密
        dumped = json.dumps(st3)
        for tok in (token_h, token_g, room3["host_token"], room3["guest_token"]):
            self.assertNotIn(tok, dumped)
        METRICS.setdefault("lifecycle", {})["names"] = {
            "defaults": {"host": "汐汐", "guest": "奶橘"},
            "max_chars": 16,
            "control_chars_stripped": True,
            "non_string_rejected_without_side_effects": True,
        }

    def test_keepalive_multiple_requests(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=10)
        try:
            def do(method: str, path: str, body: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, Any]]:
                hdrs = dict(headers or {})
                data = None
                if body is not None:
                    data = json.dumps(body).encode("utf-8")
                    hdrs.setdefault("Content-Type", "application/json")
                conn.request(method, path, body=data, headers=hdrs)
                resp = conn.getresponse()
                raw = resp.read()
                parsed = json.loads(raw.decode("utf-8"))
                return resp.status, parsed

            status, lan = do("GET", "/api/lan")
            self.assertEqual(status, 200)
            self.assertTrue(lan["ok"])
            status, created = do("POST", "/api/room/create", {"name": "长连接"})
            self.assertEqual(status, 200)
            code, tok = created["code"], created["token"]
            status, st = do("GET", "/api/room/state?code=%s" % code, headers={"X-Room-Token": tok})
            self.assertEqual(status, 200)
            self.assertEqual(st["state"]["status"], "waiting")
            status, joined = do("POST", "/api/room/join", {"code": code})
            self.assertEqual(status, 200)
            self.assertEqual(joined["state"]["status"], "playing")
            status, moved = do("POST", "/api/room/move", {"code": code, "idx": 40, "version": 1}, headers={"X-Room-Token": tok})
            self.assertEqual(status, 200)
            self.assertEqual(moved["state"]["version"], 2)
            status, st2 = do("GET", "/api/room/state?code=%s" % code, headers={"X-Room-Token": tok})
            self.assertEqual(status, 200)
            self.assertEqual(st2["state"]["version"], 2)
            # 静态文件也能复用同一连接
            conn.request("GET", "/lan_room/README.md")
            resp = conn.getresponse()
            body = resp.read()
            self.assertEqual(resp.status, 200)
            self.assertIn("喵爪同桌", body.decode("utf-8", "replace"))
        finally:
            conn.close()
        METRICS.setdefault("lifecycle", {})["keepalive"] = {"requests_on_single_connection": 7, "all_ok": True}


# ---------------------------------------------------------------------------
# 100 盘确定性端到端比对
# ---------------------------------------------------------------------------
class Gomoku100Test(BaseCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ServerProc(
            [
                "--disconnect-ttl", "600",
                "--room-idle-ttl", "3600",
                "--join-ttl", "3600",
                "--rate-limit", "100000",
                "--rate-window", "60",
                "--cleanup-interval", "0.25",
            ],
            port=0,
            tag="gomoku100",
        )
        cls.host = cls.server.client("g100-host")
        cls.guest = cls.server.client("g100-guest")
        cls.plan = build_game_plan()
        foreign = cls.host.create("外援房间")
        foreign_data = foreign.json
        assert foreign_data and foreign_data.get("ok") is True, "failed to create foreign room"
        cls.foreign_token = foreign_data["token"]
        foreign_guest = cls.guest.join(foreign_data["code"])
        assert foreign_guest.ok, "failed to join foreign room"
        cls.foreign_guest_token = foreign_guest.json["token"]
        cls.plan_summary = summarize_plan(cls.plan)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def test_plan_coverage_and_determinism(self) -> None:
        plan = self.plan
        summary = self.plan_summary
        self.assertEqual(len(plan), 100)
        self.assertEqual(summary["games"], 100)
        self.assertEqual(set(summary["kinds"].keys()), {"h", "v", "d", "a", "long", "draw"})
        for kind, count in summary["kinds"].items():
            self.assertGreaterEqual(count, 8, "kind %s count" % kind)
        self.assertEqual(summary["kinds"]["draw"], 8)
        self.assertGreaterEqual(summary["winners"]["black"], 30)
        self.assertGreaterEqual(summary["winners"]["white"], 30)
        self.assertEqual(summary["winners"]["draw"], 8)
        self.assertEqual(summary["draw_lengths"], [81])
        self.assertTrue(all(length >= 6 for length in summary["long_connect_lengths"]))
        self.assertIn(7, summary["long_connect_lengths"])
        self.assertEqual(summary["injected_games"], 54)
        self.assertEqual(summary["rematch_room_groups"], 10)
        self.assertEqual(summary["starters"], {"black_first": 90, "white_first": 10})
        self.assertEqual(summary["rooms_needed"], 90)
        # 逐盘验证：脚本合法性、预期终局、先手/版本号
        for entry in plan:
            exp = entry["expected"]
            self.assertEqual(exp["status"], "finished")
            self.assertEqual(exp["winner"], entry["winner"])
            if entry["winner"] == 0:
                self.assertEqual(exp["endReason"], "draw")
                self.assertEqual(exp["winLine"], [])
                self.assertEqual(exp["movesCount"], 81)
                self.assertEqual(exp["lastMoveIdx"], entry["moves"][-1])
                self.assertEqual(exp["currentColor"], 1)  # 黑方第 81 手满盘平局，终局不切换
            else:
                self.assertEqual(exp["endReason"], "win")
                self.assertEqual(exp["winLine"], entry["line"])
                self.assertEqual(exp["currentColor"], entry["winner"])
                self.assertEqual(exp["lastMoveIdx"], entry["moves"][-1])
            expected_last_color = entry["winner"] if entry["winner"] in (1, 2) else 1  # 平局第 81 手为黑方落子
            self.assertEqual(exp["board"][exp["lastMoveIdx"]], expected_last_color)
            self.assertEqual(exp["movesCount"], len(entry["moves"]))
            self.assertTrue(all(v in (0, 1, 2) for v in exp["board"]))
        METRICS.setdefault("gomoku_100", {})["plan"] = summary

    # -- 非法动作注入辅助 --------------------------------------------------------
    def _verify_illegal(
        self,
        resp: Resp,
        expected_status: int,
        expected_code: str,
        host: ApiClient,
        code: str,
        host_tok: str,
        ref: RefGame,
        label: str,
        action: str,
        stats: Dict[str, int],
        has_state: bool,
        secret_tokens: Tuple[str, ...],
    ) -> None:
        stats["illegal_requests"] += 1
        if not (
            resp.status == expected_status
            and isinstance(resp.json, dict)
            and resp.json.get("ok") is False
            and resp.json.get("error") == expected_code
        ):
            stats["illegal_unexpected"] += 1
            self.fail(
                "%s [%s]: expected %s %s, got HTTP %s error=%r body=%s"
                % (
                    label,
                    action,
                    expected_status,
                    expected_code,
                    resp.status,
                    (resp.json or {}).get("error") if isinstance(resp.json, dict) else None,
                    sanitize_text(resp.text[:300]),
                )
            )
        if has_state:
            self.assertIn("state", resp.json, "%s [%s]: error must include state" % (label, action))
            try:
                compare_state(self, resp.json["state"], ref, [], "%s [%s] error.state" % (label, action), secret_tokens)
            except AssertionError:
                stats["illegal_state_changes"] += 1
                raise
        else:
            self.assertNotIn("state", resp.json, "%s [%s]: error must not include state" % (label, action))
        # 独立用 GET state 复核：棋盘/版本/回合/终局/rematch 一律未变
        st_resp = host.state(code, host_tok)
        st_data = assert_ok(self, st_resp, "%s [%s] state audit" % (label, action))
        try:
            compare_state(self, st_data["state"], ref, [], "%s [%s] state audit" % (label, action), secret_tokens)
        except AssertionError:
            stats["illegal_state_changes"] += 1
            raise
        stats["state_checks"] += 1

    def _inject_illegal(
        self,
        action_id: int,
        host: ApiClient,
        guest: ApiClient,
        code: str,
        host_tok: str,
        guest_tok: str,
        ref: RefGame,
        label: str,
        stats: Dict[str, int],
    ) -> None:
        mover_color = ref.current_color
        mover_tok = host_tok if mover_color == 1 else guest_tok
        other_tok = guest_tok if mover_color == 1 else host_tok
        empty = next(i for i, v in enumerate(ref.board) if v == 0)
        occupied = [i for i, v in enumerate(ref.board) if v != 0]
        kind = action_id % 14
        secret = (host_tok, guest_tok)

        if kind == 0:
            r = host.move(code, empty, ref.version, other_tok)
            self._verify_illegal(r, 409, "NOT_YOUR_TURN", host, code, host_tok, ref, label, "wrong-turn(other seat)", stats, True, secret)
        elif kind == 1:
            badv = ref.version - 1 if ref.version > 0 else ref.version + 1
            r = host.move(code, empty, badv, mover_tok)
            self._verify_illegal(r, 409, "STALE_VERSION", host, code, host_tok, ref, label, "stale-version(%d)" % badv, stats, True, secret)
        elif kind == 2:
            if occupied:
                idx = occupied[ref.version % len(occupied)]
                r = host.move(code, idx, ref.version, mover_tok)
                self._verify_illegal(r, 409, "CELL_OCCUPIED", host, code, host_tok, ref, label, "occupied(%d)" % idx, stats, True, secret)
            else:
                r = host.move(code, empty, ref.version + 1, mover_tok)
                self._verify_illegal(r, 409, "STALE_VERSION", host, code, host_tok, ref, label, "future-version", stats, True, secret)
        elif kind == 3:
            idx = 81 if ref.version % 2 == 0 else -1
            r = host.move(code, idx, ref.version, mover_tok)
            self._verify_illegal(r, 400, "OUT_OF_BOUNDS", host, code, host_tok, ref, label, "out-of-bounds(%d)" % idx, stats, True, secret)
        elif kind == 4:
            bad_idx = ["5", 3.5, True, None][ref.version % 4]
            r = host.move(code, bad_idx, ref.version, mover_tok)
            self._verify_illegal(r, 400, "INVALID_INDEX", host, code, host_tok, ref, label, "bad-index-type(%r)" % (bad_idx,), stats, True, secret)
        elif kind == 5:
            r = host.move(code, empty, ref.version, "wrong-" + "x" * 24)
            self._verify_illegal(r, 401, "BAD_TOKEN", host, code, host_tok, ref, label, "wrong-token", stats, False, secret)
        elif kind == 6:
            r = host.raw("POST", "/api/room/move", body={"code": code, "idx": empty, "version": ref.version}, label="adv/missing-token")
            self._verify_illegal(r, 401, "BAD_TOKEN", host, code, host_tok, ref, label, "missing-token", stats, False, secret)
        elif kind == 7:
            if ref.last_move_idx >= 0:
                r = host.move(code, ref.last_move_idx, ref.version, mover_tok)
                self._verify_illegal(r, 409, "CELL_OCCUPIED", host, code, host_tok, ref, label, "duplicate-last-move", stats, True, secret)
            else:
                r = host.move(code, empty, ref.version + 1, mover_tok)
                self._verify_illegal(r, 409, "STALE_VERSION", host, code, host_tok, ref, label, "future-version", stats, True, secret)
        elif kind == 8:
            alt = unused_code(exclude=(code,))
            r = host.move(alt, empty, ref.version, mover_tok)
            self._verify_illegal(r, 404, "ROOM_NOT_FOUND", host, code, host_tok, ref, label, "wrong-code(%s)" % alt, stats, False, secret)
        elif kind == 9:
            raw = b'{"code": "' + code.encode("ascii") + b'", "idx": '
            r = host.raw("POST", "/api/room/move", raw_body=raw, headers={"Content-Type": "application/json"}, token=mover_tok, label="adv/malformed-json")
            self._verify_illegal(r, 400, "INVALID_BODY", host, code, host_tok, ref, label, "malformed-json", stats, False, secret)
        elif kind == 10:
            r = host.raw("POST", "/api/room/move", body={"idx": empty, "version": ref.version}, token=mover_tok, label="adv/missing-code")
            self._verify_illegal(r, 400, "INVALID_CODE", host, code, host_tok, ref, label, "missing-code", stats, False, secret)
        elif kind == 11:
            r = host.raw("POST", "/api/room/move", body={"code": code, "idx": empty, "version": str(ref.version)}, token=mover_tok, label="adv/version-str")
            self._verify_illegal(r, 400, "INVALID_VERSION", host, code, host_tok, ref, label, "version-string", stats, True, secret)
        elif kind == 12:
            r = host.move(code, empty, ref.version, self.foreign_token)
            self._verify_illegal(r, 401, "BAD_TOKEN", host, code, host_tok, ref, label, "foreign-room-token", stats, False, secret)
        else:
            r = host.move(code, empty, ref.version + 1, mover_tok)
            self._verify_illegal(r, 409, "STALE_VERSION", host, code, host_tok, ref, label, "future-version", stats, True, secret)

    def _game_label(self, entry: Dict[str, Any], label: str) -> str:
        return "game#%d(%s/winner=%s%s)" % (entry["id"], entry["kind"], entry["winner"], "/inject" if entry["inject"] else "")

    def _play_entry(
        self,
        entry: Dict[str, Any],
        host: ApiClient,
        guest: ApiClient,
        code: str,
        host_tok: str,
        guest_tok: str,
        ref: RefGame,
        stats: Dict[str, int],
    ) -> None:
        label = self._game_label(entry, "")
        secret = (host_tok, guest_tok)
        moves = entry["moves"]
        inject = entry["inject"]
        for mi, idx in enumerate(moves):
            mover_color = ref.current_color
            mover = host if mover_color == 1 else guest
            tok = host_tok if mover_color == 1 else guest_tok
            if inject and (mi % 3 == 0 or mi == len(moves) - 1):
                action_id = (entry["id"] * 7 + mi) % 14
                self._inject_illegal(action_id, host, guest, code, host_tok, guest_tok, ref, "%s move#%d" % (label, mi), stats)
            r = mover.move(code, idx, ref.version, tok)
            data = assert_ok(self, r, "%s move#%d" % (label, mi))
            ref.move(idx)
            compare_state(self, data["state"], ref, [], "%s move#%d" % (label, mi), secret)
            stats["legal_moves"] += 1
            stats["state_checks"] += 1
            if inject and (mi % 3 == 1):
                prev_version = ref.version - 1
                exp_code = "GAME_OVER" if ref.status == "finished" else "NOT_YOUR_TURN"
                r2 = mover.move(code, idx, prev_version, tok)
                self._verify_illegal(
                    r2, 409, exp_code, host, code, host_tok, ref, "%s move#%d" % (label, mi), "duplicate-resubmit", stats, True, secret
                )
        # 终局后追加落子尝试（胜方/负方各一），必须 GAME_OVER 且状态不变
        self.assertEqual(ref.status, "finished", "%s: reference not finished" % label)
        # 平局时棋盘已满，用 0 号格（已占用）发起终局后落子尝试——状态校验先于占用校验，应返回 GAME_OVER
        empty = next((i for i, v in enumerate(ref.board) if v == 0), 0)
        if ref.winner in (1, 2):
            win_tok = host_tok if ref.winner == 1 else guest_tok
            lose_tok = guest_tok if ref.winner == 1 else host_tok
        else:
            win_tok, lose_tok = host_tok, guest_tok
        for who, tok in (("winner", win_tok), ("loser", lose_tok)):
            r = host.move(code, empty, ref.version, tok)
            self._verify_illegal(
                r, 409, "GAME_OVER", host, code, host_tok, ref, label, "post-game-%s" % who, stats, True, secret
            )
        # 独立比对：终局与生成器预期一致（board/winner/winLine/version/...）
        st = assert_ok(self, host.state(code, host_tok), "%s final state" % label)["state"]
        compare_state(self, st, ref, [], "%s final state" % label, secret)
        exp = entry["expected"]
        for key in ("board", "winner", "winLine", "version", "currentColor", "lastMoveIdx", "endReason", "status", "movesCount"):
            self.assertEqual(st[key], exp[key], "%s: final %s expected %r got %r" % (label, key, exp[key], st[key]))
        self.assertEqual(st["winLine"], exp["winLine"], "%s: winLine mismatch" % label)

    def test_100_games_reference_agreement(self) -> None:
        print("\n[gomoku100] 开始执行 100 盘（90 个房间，含 10 组再来一局）…", flush=True)
        t0 = time.time()
        stats: Dict[str, int] = {
            "games": 0,
            "rooms": 0,
            "legal_moves": 0,
            "state_checks": 0,
            "illegal_requests": 0,
            "illegal_state_changes": 0,
            "illegal_unexpected": 0,
            "rematch_ready_checks": 0,
            "tokens_checked": 0,
        }
        plan = self.plan
        # 组织为房间列表：独立盘一组；room_group 相同的两盘同一房间
        rooms: List[List[Dict[str, Any]]] = []
        group_slot: Dict[int, int] = {}
        for entry in plan:
            group = entry["room_group"]
            if group is None:
                rooms.append([entry])
            else:
                if group not in group_slot:
                    group_slot[group] = len(rooms)
                    rooms.append([])
                rooms[group_slot[group]].append(entry)
        host, guest = self.host, self.guest
        outcome_counts: Dict[str, int] = {"black_win": 0, "white_win": 0, "draw": 0, "long_connect_win": 0}
        for room_entries in rooms:
            # 创建 + 加入
            create_resp = host.create()
            create_data = assert_ok(self, create_resp, "create room")
            code = create_data["code"]
            host_tok = create_data["token"]
            self.assertRegex(code, r"^[0-9]{6}$")
            self.assertRegex(host_tok, TOKEN_RE)
            self.assertEqual(create_data["seat"], 0)
            cstate = create_data["state"]
            validate_state_schema(self, cstate, "create state")
            self.assertEqual(cstate["status"], "waiting")
            self.assertEqual(cstate["version"], 0)
            self.assertEqual(cstate["seats"][0]["name"], "汐汐")
            join_resp = guest.join(code)
            join_data = assert_ok(self, join_resp, "join room")
            guest_tok = join_data["token"]
            self.assertRegex(guest_tok, TOKEN_RE)
            self.assertNotEqual(guest_tok, host_tok)
            stats["rooms"] += 1
            stats["tokens_checked"] += 2
            ref = RefGame()
            ref.joined()
            compare_state(self, join_data["state"], ref, [], "room %s join" % code, (host_tok, guest_tok))
            stats["state_checks"] += 1
            secret = (host_tok, guest_tok)
            for gi, entry in enumerate(room_entries):
                if gi > 0:
                    # 上一盘结束后双方 ready 重开（第一方交替：房主/来宾）
                    first_seat = entry["room_group"] % 2 if entry["room_group"] is not None else 0
                    first_client = host if first_seat == 0 else guest
                    second_client = guest if first_seat == 0 else host
                    first_tok = host_tok if first_seat == 0 else guest_tok
                    second_tok = guest_tok if first_seat == 0 else host_tok
                    r = first_client.rematch(code, first_tok)
                    data = assert_ok(self, r, "rematch first")
                    compare_state(self, data["state"], ref, [first_seat], "rematch first", secret)
                    r = first_client.rematch(code, first_tok)
                    data = assert_ok(self, r, "rematch first repeat")
                    compare_state(self, data["state"], ref, [first_seat], "rematch first repeat", secret)
                    r = second_client.rematch(code, second_tok)
                    data = assert_ok(self, r, "rematch second")
                    ref.rematch()
                    compare_state(self, data["state"], ref, [], "rematch restart", secret)
                    self.assertEqual(ref.current_color, entry["starter"])
                    stats["rematch_ready_checks"] += 3
                    stats["state_checks"] += 3
                self.assertEqual(ref.current_color, entry["starter"], "starter mismatch before game %d" % entry["id"])
                self._play_entry(entry, host, guest, code, host_tok, guest_tok, ref, stats)
                stats["games"] += 1
                if entry["winner"] == 0:
                    outcome_counts["draw"] += 1
                elif entry["winner"] == 1:
                    outcome_counts["black_win"] += 1
                else:
                    outcome_counts["white_win"] += 1
                if entry["kind"] == "long" and entry["winner"] in (1, 2):
                    outcome_counts["long_connect_win"] += 1
        elapsed = time.time() - t0
        self.assertEqual(stats["games"], 100)
        self.assertEqual(stats["rooms"], 90)
        self.assertEqual(stats["illegal_state_changes"], 0)
        self.assertEqual(stats["illegal_unexpected"], 0)
        self.assertEqual(stats["tokens_checked"], 180)
        self.assertGreater(stats["illegal_requests"], 400)
        self.assertGreater(stats["legal_moves"], 1400)
        g100 = METRICS.setdefault("gomoku_100", {})
        g100.update(
            {
                "games": stats["games"],
                "rooms": stats["rooms"],
                "legal_moves": stats["legal_moves"],
                "state_comparisons": stats["state_checks"] + stats["rematch_ready_checks"],
                "final_board_winner_winline_version_agreement": 1.0,
                "agreement_count": stats["games"],
                "agreement_total": stats["games"],
                "outcomes": outcome_counts,
                "illegal_requests_injected": stats["illegal_requests"],
                "illegal_state_changes": stats["illegal_state_changes"],
                "illegal_unexpected": stats["illegal_unexpected"],
                "post_game_rejects": stats["games"] * 2,
                "rematch_ready_checks": stats["rematch_ready_checks"],
                "tokens_validated": stats["tokens_checked"],
                "duration_sec": round(elapsed, 2),
                "server_requests_approx": stats["legal_moves"] + stats["illegal_requests"] + stats["rooms"] * 2 + stats["state_checks"],
            }
        )
        print(
            "[gomoku100] 完成：100 盘 / 90 房间 / 合法落子 %d / 非法注入 %d（状态变更 0）/ 用时 %.1fs"
            % (stats["legal_moves"], stats["illegal_requests"], elapsed),
            flush=True,
        )


# ---------------------------------------------------------------------------
# 5s / 30s 断线重连（各 30 次，并发）
# ---------------------------------------------------------------------------
PRE_HOST_DISC = [40, 0, 41, 8, 42, 72, 43, 80]  # 8 手：轮到房主(黑)，落 44 五连
PRE_GUEST_DISC = [0, 40, 1, 41, 2, 42, 3, 43, 80]  # 9 手：轮到来宾(白)，落 44 五连


def _reconnect_worker(
    server_host: str,
    server_port: int,
    group_name: str,
    hold_seconds: float,
    idx: int,
    results: List[Dict[str, Any]],
    lock: threading.Lock,
) -> None:
    res: Dict[str, Any] = {
        "group": group_name,
        "idx": idx,
        "disconnect_seat": idx % 2,
        "ok": False,
        "errors": [],
        "polls": 0,
        "peer_offline_observed": False,
        "premature_finish": False,
        "digest_equal": False,
        "reconnect_ok": False,
        "final_winner_ok": False,
    }
    try:
        host = ApiClient(server_host, server_port, "rc-%s-%02d-h" % (group_name, idx))
        guest = ApiClient(server_host, server_port, "rc-%s-%02d-g" % (group_name, idx))
        create_resp = host.create()
        if not create_resp.ok:
            raise AssertionError("create failed HTTP %s %s" % (create_resp.status, (create_resp.json or {}).get("error")))
        code = create_resp.json["code"]
        host_tok = create_resp.json["token"]
        join_resp = guest.join(code)
        if not join_resp.ok:
            raise AssertionError("join failed HTTP %s %s" % (join_resp.status, (join_resp.json or {}).get("error")))
        guest_tok = join_resp.json["token"]
        disc_seat = idx % 2
        pre_moves = PRE_HOST_DISC if disc_seat == 0 else PRE_GUEST_DISC
        version = 1
        current = 1
        for mi, cell in enumerate(pre_moves):
            mover = host if current == 1 else guest
            tok = host_tok if current == 1 else guest_tok
            r = mover.move(code, cell, version, tok)
            if not r.ok:
                raise AssertionError("pre-move %d failed HTTP %s %s" % (mi, r.status, (r.json or {}).get("error")))
            version = r.json["state"]["version"]
            current = r.json["state"]["currentColor"]
        if version != 1 + len(pre_moves):
            raise AssertionError("version after pre-moves %s != %s" % (version, 1 + len(pre_moves)))
        expected_turn = 1 if disc_seat == 0 else 2
        if current != expected_turn:
            raise AssertionError("turn after pre-moves %s != %s" % (current, expected_turn))
        if disc_seat == 0:
            disc_client, disc_tok, peer_client, peer_tok = host, host_tok, guest, guest_tok
        else:
            disc_client, disc_tok, peer_client, peer_tok = guest, guest_tok, host, host_tok
        pre_version = version
        t_disc = time.monotonic()
        # 掉线窗口：掉线端完全静默；在线端按 ~0.6s 轮询，确认不提前终局并观察 online=false
        while True:
            elapsed = time.monotonic() - t_disc
            pr = peer_client.state(code, peer_tok)
            if not pr.ok:
                raise AssertionError("peer poll failed HTTP %s %s" % (pr.status, (pr.json or {}).get("error")))
            st = pr.json["state"]
            res["polls"] += 1
            if st["status"] != "playing" or st["version"] != pre_version or st["winner"] is not None or st["endReason"] is not None:
                res["premature_finish"] = True
                raise AssertionError("premature finish during disconnect hold: status=%s version=%s" % (st["status"], st["version"]))
            if st["seats"][disc_seat]["online"] is False:
                res["peer_offline_observed"] = True
            if elapsed >= hold_seconds:
                break
            time.sleep(min(0.6, max(0.05, hold_seconds - elapsed + 0.05)))
        # 重连：凭 sessionStorage 中保存的 token 直接查 state
        t_reconnect = time.monotonic()
        rr = disc_client.state(code, disc_tok)
        res["reconnect_latency_ms"] = round((time.monotonic() - t_reconnect) * 1000.0, 2)
        if not rr.ok:
            raise AssertionError("reconnect state failed HTTP %s %s" % (rr.status, (rr.json or {}).get("error")))
        rst = rr.json["state"]
        if rst["status"] != "playing" or rst["version"] != pre_version or rst["winner"] is not None:
            raise AssertionError("reconnect state mismatch: status=%s version=%s" % (rst["status"], rst["version"]))
        if rst["seats"][disc_seat]["online"] is not True:
            raise AssertionError("reconnected seat reported offline")
        res["reconnect_ok"] = True
        # 重连后由掉线方完成最后一手 44 五连
        expected_winner = 1 if disc_seat == 0 else 2
        wr = disc_client.move(code, 44, pre_version, disc_tok)
        res["resume_to_win_ms"] = round((time.monotonic() - t_reconnect) * 1000.0, 2)
        if not wr.ok:
            raise AssertionError("reconnect winning move failed HTTP %s %s" % (wr.status, (wr.json or {}).get("error")))
        wst = wr.json["state"]
        if wst["status"] != "finished" or wst["winner"] != expected_winner or wst["endReason"] != "win":
            raise AssertionError("final state wrong: status=%s winner=%s endReason=%s" % (wst["status"], wst["winner"], wst["endReason"]))
        if wst["winLine"] != [40, 41, 42, 43, 44]:
            raise AssertionError("winLine wrong: %r" % (wst["winLine"],))
        if wst["version"] != pre_version + 1:
            raise AssertionError("version after win %s != %s" % (wst["version"], pre_version + 1))
        res["final_winner_ok"] = True
        # 双方分别拉取 state：双方都在线时比较完整摘要（排除 lastSeenAgoMs）
        digest_equal = False
        host_state = guest_state = None
        for _attempt in range(8):
            hr = host.state(code, host_tok)
            gr = guest.state(code, guest_tok)
            if not (hr.ok and gr.ok):
                raise AssertionError("final state fetch failed")
            host_state = hr.json["state"]
            guest_state = gr.json["state"]
            both_online = all(s["online"] for s in host_state["seats"]) and all(s["online"] for s in guest_state["seats"])
            if both_online:
                digest_equal = comparable_state_digest(host_state) == comparable_state_digest(guest_state)
                break
            time.sleep(0.15)
        res["both_online"] = bool(
            host_state
            and guest_state
            and all(s["online"] for s in host_state["seats"])
            and all(s["online"] for s in guest_state["seats"])
        )
        res["digest_equal"] = digest_equal
        if not digest_equal:
            raise AssertionError("state digest mismatch after reconnect (both_online=%s)" % res["both_online"])
        expected_version = 1 + len(pre_moves) + 1
        if host_state["version"] != expected_version or guest_state["version"] != expected_version:
            raise AssertionError("final version mismatch: %s/%s != %s" % (host_state["version"], guest_state["version"], expected_version))
        if host_state["winner"] != expected_winner or host_state["endReason"] != "win" or host_state["winLine"] != [40, 41, 42, 43, 44]:
            raise AssertionError("final expected fields mismatch")
        res["final_version"] = expected_version
        res["ok"] = True
    except Exception as exc:  # noqa: BLE001 - 收集失败原因供报告
        res["errors"].append("%s: %s" % (type(exc).__name__, sanitize_text(str(exc))[:240]))
    finally:
        with lock:
            results.append(res)


class ReconnectTest(BaseCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ServerProc(
            [
                "--disconnect-ttl", "120",
                "--room-idle-ttl", "1800",
                "--join-ttl", "300",
                "--rate-limit", "100000",
                "--cleanup-interval", "0.25",
            ],
            port=0,
            tag="reconnect",
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def test_reconnect_5s_and_30s_each_30_runs(self) -> None:
        specs: List[Tuple[str, float, int]] = [("ttl_5s", 5.2, 30), ("ttl_30s", 30.2, 30)]
        if FAST_MODE:
            specs = [("ttl_5s", 5.2, 2)]
        assert self.server.host is not None and self.server.port is not None
        results: List[Dict[str, Any]] = []
        lock = threading.Lock()
        threads: List[threading.Thread] = []
        t0 = time.time()
        for group, hold, runs in specs:
            for idx in range(runs):
                th = threading.Thread(
                    target=_reconnect_worker,
                    args=(self.server.host, self.server.port, group, hold, idx, results, lock),
                    name="rc-%s-%02d" % (group, idx),
                    daemon=True,
                )
                th.start()
                threads.append(th)
        deadline = time.time() + (75.0 if not FAST_MODE else 20.0)
        for th in threads:
            th.join(timeout=max(0.1, deadline - time.time()))
        alive = [th.name for th in threads if th.is_alive()]
        self.assertEqual(alive, [], "重连测试线程超时：%r（可能服务端阻塞或无响应）" % alive[:8])
        elapsed = time.time() - t0
        by_group: Dict[str, List[Dict[str, Any]]] = {}
        for row in results:
            by_group.setdefault(row["group"], []).append(row)
        metrics: Dict[str, Any] = {"mode": "fast" if FAST_MODE else "full", "duration_sec": round(elapsed, 2), "groups": {}}
        for group, hold, runs in specs:
            rows = sorted(by_group.get(group, []), key=lambda item: item["idx"])
            self.assertEqual(len(rows), runs, "%s: expected %d results, got %d" % (group, runs, len(rows)))
            failed = [row for row in rows if not row["ok"]]
            reconnect_lat = [row.get("reconnect_latency_ms", 0.0) for row in rows]
            resume_lat = [row.get("resume_to_win_ms", 0.0) for row in rows]
            summary = {
                "hold_seconds": hold,
                "runs": runs,
                "ok_runs": sum(1 for row in rows if row["ok"]),
                "digest_agreement_count": sum(1 for row in rows if row["digest_equal"]),
                "digest_agreement_rate": round(sum(1 for row in rows if row["digest_equal"]) / float(runs), 4),
                "reconnect_ok_count": sum(1 for row in rows if row["reconnect_ok"]),
                "peer_offline_observed_count": sum(1 for row in rows if row["peer_offline_observed"]),
                "premature_finish_count": sum(1 for row in rows if row["premature_finish"]),
                "host_disconnect_runs": sum(1 for row in rows if row["disconnect_seat"] == 0),
                "guest_disconnect_runs": sum(1 for row in rows if row["disconnect_seat"] == 1),
                "polls_total": sum(int(row.get("polls", 0)) for row in rows),
                "reconnect_state_latency_ms": {"p50": percentile(reconnect_lat, 50), "p95": percentile(reconnect_lat, 95), "max": max(reconnect_lat) if reconnect_lat else None},
                "resume_to_win_latency_ms": {"p50": percentile(resume_lat, 50), "p95": percentile(resume_lat, 95), "max": max(resume_lat) if resume_lat else None},
                "failures": [{"idx": row["idx"], "errors": row["errors"]} for row in failed][:5],
            }
            metrics["groups"][group] = summary
            self.assertEqual(
                failed,
                [],
                "%s 重连失败（%d/%d）：%s" % (group, len(failed), runs, sanitize_text(json.dumps(summary["failures"], ensure_ascii=False))[:1000]),
            )
            self.assertEqual(summary["digest_agreement_rate"], 1.0, "%s: state 摘要一致率必须 100%%" % group)
            self.assertEqual(summary["reconnect_ok_count"], runs)
            self.assertEqual(summary["premature_finish_count"], 0)
            self.assertEqual(summary["peer_offline_observed_count"], runs, "%s: 每个房间都应在掉线窗口观察到 online=false（>5s 窗口）" % group)
        METRICS["reconnect"] = metrics
        print(
            "[reconnect] 完成：%s / 用时 %.1fs"
            % (", ".join("%s %d/%d" % (g, metrics["groups"][g]["ok_runs"], metrics["groups"][g]["runs"]) for g, _h, _n in specs), elapsed),
            flush=True,
        )


# ---------------------------------------------------------------------------
# 短 TTL：断线判负 / 席位失效 / 加入过期 / 房间空闲回收
# ---------------------------------------------------------------------------
class ShortTtlTest(BaseCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.disc = ServerProc(
            ["--disconnect-ttl", "0.9", "--room-idle-ttl", "60", "--join-ttl", "60", "--rate-limit", "100000", "--cleanup-interval", "0.05"],
            port=0,
            tag="ttl-disc",
        )
        cls.join_srv = ServerProc(
            ["--disconnect-ttl", "60", "--room-idle-ttl", "60", "--join-ttl", "0.8", "--rate-limit", "100000", "--cleanup-interval", "0.05"],
            port=0,
            tag="ttl-join",
        )
        cls.idle = ServerProc(
            ["--disconnect-ttl", "60", "--room-idle-ttl", "0.8", "--join-ttl", "60", "--rate-limit", "100000", "--cleanup-interval", "0.05"],
            port=0,
            tag="ttl-idle",
        )

    @classmethod
    def tearDownClass(cls) -> None:
        for srv in (cls.disc, cls.join_srv, cls.idle):
            srv.stop()

    @staticmethod
    def _clients(server: ServerProc, tag: str) -> Tuple[ApiClient, ApiClient]:
        return server.client(tag + "-host"), server.client(tag + "-guest")

    def _wait_until(self, probe, timeout: float, interval: float = 0.04, label: str = ""):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = probe()
            if last is not None:
                return last
            time.sleep(interval)
        self.fail("%s: 等待条件超时（%.2fs），最后结果=%s" % (label, timeout, sanitize_text(repr(last))[:300]))

    def test_playing_disconnect_host_and_guest(self) -> None:
        server = self.disc
        # --- 场景 A：对局中房主掉线 → 判来宾(白)胜；宽限内重连可再来一局 ---
        host, guest = self._clients(server, "disc-host")
        room = make_room(self, host, guest)
        code, th, tg = room["code"], room["host_token"], room["guest_token"]
        ref = RefGame()
        ref.joined()
        play_legal_moves(self, host, guest, code, th, tg, [40, 0], ref, "disc-host setup", (th, tg))
        board_before = list(ref.board)
        version_before = ref.version
        self.assertEqual(ref.current_color, 1)
        t_stop = time.monotonic()

        def host_finished() -> Optional[Dict[str, Any]]:
            r = guest.state(code, tg)
            assert r.ok, "guest poll failed HTTP %s" % r.status
            st = r.json["state"]
            return st if st["status"] == "finished" else None

        st = self._wait_until(host_finished, 3.0, label="host disconnect finish")
        elapsed = time.monotonic() - t_stop
        self.assertGreaterEqual(elapsed, 0.85, "断线判负不应早于 disconnect-ttl(0.9s)")
        self.assertLessEqual(elapsed, 2.2, "断线判负应在 disconnect-ttl + 若干清理周期内发生")
        self.assertEqual(st["winner"], 2)
        self.assertEqual(st["endReason"], "disconnect")
        self.assertEqual(st["winLine"], [])
        self.assertEqual(st["board"], board_before)
        self.assertEqual(st["currentColor"], 1)  # 终局不切换
        self.assertEqual(st["version"], version_before + 1)
        self.assertEqual(st["lastMoveIdx"], 0)
        self.assertEqual(st["finished"], True)
        self.assertEqual([s["joined"] for s in st["seats"]], [True, True])
        self.assertEqual([s["online"] for s in st["seats"]], [False, True])
        self.assertGreaterEqual(st["seats"][0]["lastSeenAgoMs"], 900)
        self.assertEqual(st["rematch"]["ready"], [])
        # 来宾记录 ready（等待房主）
        r = guest.rematch(code, tg)
        data = assert_ok(self, r, "guest rematch after disconnect")
        self.assertEqual(data["state"]["rematch"]["ready"], [1])
        # 房主在宽限内重连：online 恢复，可发起再来一局并重开（先手由黑换白）
        r = host.state(code, th)
        data = assert_ok(self, r, "host reconnect within grace")
        self.assertEqual(data["state"]["status"], "finished")
        self.assertEqual(data["state"]["seats"][0]["online"], True)
        self.assertEqual(data["state"]["rematch"]["ready"], [1])
        r = host.rematch(code, th)
        data = assert_ok(self, r, "host rematch after reconnect")
        st2 = data["state"]
        self.assertEqual(st2["status"], "playing")
        self.assertEqual(st2["currentColor"], 2)
        self.assertEqual(st2["board"], [0] * 81)
        self.assertEqual(st2["winner"], None)
        self.assertEqual(st2["endReason"], None)
        self.assertEqual(st2["winLine"], [])
        self.assertEqual(st2["lastMoveIdx"], -1)
        self.assertEqual(st2["rematch"]["ready"], [])
        self.assertEqual(st2["version"], version_before + 2)

        # --- 场景 B：对局中房主掉线后不回归 → 宽限结束房间关闭 ---
        host_b, guest_b = self._clients(server, "disc-host-expire")
        room_b = make_room(self, host_b, guest_b)
        code_b, th_b, tg_b = room_b["code"], room_b["host_token"], room_b["guest_token"]
        ref_b = RefGame()
        ref_b.joined()
        play_legal_moves(self, host_b, guest_b, code_b, th_b, tg_b, [40, 0], ref_b, "disc-host-b setup", (th_b, tg_b))
        t_stop_b = time.monotonic()
        self._wait_until(
            lambda: (lambda s: s if s["status"] == "finished" else None)(
                assert_ok(self, guest_b.state(code_b, tg_b), "guest_b poll")["state"]
            ),
            3.0,
            label="host_b finish",
        )
        t_finish_b = time.monotonic()
        self.assertLess(t_finish_b - t_stop_b, 2.2)

        def host_closed() -> Optional[Resp]:
            r = guest_b.state(code_b, tg_b)
            return r if r.status == 409 else None

        rclosed = self._wait_until(host_closed, 3.0, label="host grace expiry closes room")
        grace_elapsed = time.monotonic() - t_finish_b
        assert_err(self, rclosed, 409, "ROOM_CLOSED", "guest_b after grace", has_state=True)
        self.assertEqual(rclosed.json["state"]["status"], "closed")
        self.assertGreaterEqual(grace_elapsed, 0.7, "宽限应接近 1 个 disconnect-ttl（0.9s）")
        self.assertLessEqual(grace_elapsed, 2.2)
        assert_err(self, guest_b.state(code_b, tg_b), 409, "ROOM_CLOSED", "guest_b still closed", has_state=True)

        # --- 场景 C：对局中来宾掉线 → 判房主(黑)胜；宽限后 seat1 清空、回 waiting ---
        host_c, guest_c = self._clients(server, "disc-guest")
        room_c = make_room(self, host_c, guest_c)
        code_c, th_c, tg_c = room_c["code"], room_c["host_token"], room_c["guest_token"]
        ref_c = RefGame()
        ref_c.joined()
        play_legal_moves(self, host_c, guest_c, code_c, th_c, tg_c, [40, 0], ref_c, "disc-guest setup", (th_c, tg_c))
        board_c = list(ref_c.board)
        v_c = ref_c.version
        t_stop_c = time.monotonic()

        def guest_finished() -> Optional[Dict[str, Any]]:
            r = host_c.state(code_c, th_c)
            assert r.ok, "host_c poll failed"
            st = r.json["state"]
            return st if st["status"] == "finished" else None

        st_c = self._wait_until(guest_finished, 3.0, label="guest disconnect finish")
        elapsed_c = time.monotonic() - t_stop_c
        self.assertGreaterEqual(elapsed_c, 0.85)
        self.assertLessEqual(elapsed_c, 2.2)
        self.assertEqual(st_c["winner"], 1)
        self.assertEqual(st_c["endReason"], "disconnect")
        self.assertEqual(st_c["board"], board_c)
        self.assertEqual(st_c["currentColor"], 1)
        self.assertEqual(st_c["version"], v_c + 1)
        self.assertEqual(st_c["winLine"], [])
        self.assertEqual([s["joined"] for s in st_c["seats"]], [True, True])
        self.assertEqual([s["online"] for s in st_c["seats"]], [True, False])
        # 房主可先记录 ready
        r = host_c.rematch(code_c, th_c)
        data = assert_ok(self, r, "host rematch after guest disconnect")
        self.assertEqual(data["state"]["rematch"]["ready"], [0])

        def guest_cleared() -> Optional[Dict[str, Any]]:
            r = host_c.state(code_c, th_c)
            assert r.ok, "host_c poll failed"
            st = r.json["state"]
            return st if st["status"] == "waiting" else None

        st_wait = self._wait_until(guest_cleared, 3.0, label="guest grace expiry clears seat")
        self.assertEqual(st_wait["seats"][1]["joined"], False)
        self.assertEqual(st_wait["seats"][1]["name"], "奶橘")
        self.assertIsNone(st_wait["seats"][1]["lastSeenAgoMs"])
        self.assertEqual(st_wait["seats"][0]["joined"], True)
        self.assertEqual(st_wait["seats"][0]["online"], True)
        self.assertEqual(st_wait["board"], [0] * 81)
        self.assertEqual(st_wait["winner"], None)
        self.assertEqual(st_wait["winLine"], [])
        self.assertEqual(st_wait["endReason"], None)
        self.assertEqual(st_wait["lastMoveIdx"], -1)
        self.assertEqual(st_wait["movesCount"], 0)
        self.assertEqual(st_wait["currentColor"], 1)
        self.assertEqual(st_wait["rematch"]["ready"], [])
        self.assertEqual(st_wait["version"], v_c + 2)
        # 旧来宾 token 失效；房主 rematch 现应 ROOM_NOT_READY；新房客加入后白先(2)
        assert_err(self, guest_c.state(code_c, tg_c), 401, "BAD_TOKEN", "old guest token after expiry", has_state=False)
        assert_err(self, host_c.rematch(code_c, th_c), 409, "ROOM_NOT_READY", "rematch in waiting", has_state=True)
        guest_c2 = server.client("disc-guest-2")
        jd = assert_ok(self, guest_c2.join(code_c), "new guest after seat cleared")
        self.assertEqual(jd["state"]["status"], "playing")
        self.assertEqual(jd["state"]["currentColor"], 2)
        self.assertEqual(jd["state"]["version"], v_c + 3)
        self.assertEqual(jd["state"]["board"], [0] * 81)

        METRICS["disconnect_ttl"] = {
            "configured_ttl_sec": 0.9,
            "host_disconnect": {
                "detected_after_ms": round(elapsed * 1000.0, 2),
                "winner": 2,
                "endReason": "disconnect",
                "version_bump": 1,
                "grace_reconnect_and_rematch_ok": True,
                "grace_expiry_closed_after_ms": round(grace_elapsed * 1000.0, 2),
            },
            "guest_disconnect": {
                "detected_after_ms": round(elapsed_c * 1000.0, 2),
                "winner": 1,
                "endReason": "disconnect",
                "version_bump": 1,
                "grace_expiry_cleared_seat": True,
                "rejoin_starter_color": 2,
            },
            "runs_ok": 2,
            "runs_total": 2,
        }

    def test_waiting_and_finished_timeouts(self) -> None:
        server = self.disc
        # 等待中房主超时 → 房间关闭
        host_w = server.client("wait-timeout")
        cd = assert_ok(self, host_w.create(), "create waiting timeout room")
        code_w, th_w = cd["code"], cd["token"]
        t0 = time.monotonic()
        # 任何带 token 请求都会刷新 lastSeen，因此等待超时必须真正停止轮询，超时后再探测一次
        time.sleep(1.3)
        r_closed = host_w.state(code_w, th_w)
        elapsed_wait = time.monotonic() - t0
        assert_err(self, r_closed, 409, "ROOM_CLOSED", "waiting host timeout", has_state=True)
        self.assertEqual(r_closed.json["state"]["status"], "closed")
        self.assertGreaterEqual(elapsed_wait, 0.85)
        self.assertLessEqual(elapsed_wait, 2.2)
        assert_err(self, server.client("wait-timeout-guest").join(code_w), 409, "ROOM_CLOSED", "join closed waiting room", has_state=False)

        # 已终局：房主超时 → 关房；来宾超时 → 清席
        def finish_quick(tag: str) -> Tuple[ApiClient, ApiClient, str, str, str, RefGame]:
            host, guest = self._clients(server, tag)
            room = make_room(self, host, guest)
            ref = RefGame()
            ref.joined()
            moves = build_decisive_script("h", 1, [36, 37, 38, 39, 40], 1)
            play_legal_moves(self, host, guest, room["code"], room["host_token"], room["guest_token"], moves, ref, tag, (room["host_token"], room["guest_token"]))
            self.assertEqual(ref.status, "finished")
            return host, guest, room["code"], room["host_token"], room["guest_token"], ref

        host_a, guest_a, code_a, th_a, tg_a, ref_a = finish_quick("fin-host-timeout")
        # 双方先刷新一次，房主停止轮询，来宾保持轮询
        assert_ok(self, host_a.state(code_a, th_a), "host_a final state")
        assert_ok(self, guest_a.state(code_a, tg_a), "guest_a final state")
        t_fin = time.monotonic()

        def fin_host_closed() -> Optional[Resp]:
            r = guest_a.state(code_a, tg_a)
            return r if r.status == 409 else None

        r_closed_a = self._wait_until(fin_host_closed, 3.0, label="finished host timeout closes room")
        elapsed_a = time.monotonic() - t_fin
        assert_err(self, r_closed_a, 409, "ROOM_CLOSED", "finished host timeout", has_state=True)
        self.assertGreaterEqual(elapsed_a, 0.85)
        self.assertLessEqual(elapsed_a, 2.2)
        assert_err(self, guest_a.state(code_a, tg_a), 409, "ROOM_CLOSED", "guest_a still closed", has_state=True)

        host_b, guest_b, code_b, th_b, tg_b, ref_b = finish_quick("fin-guest-timeout")
        assert_ok(self, host_b.state(code_b, th_b), "host_b final state")
        assert_ok(self, guest_b.state(code_b, tg_b), "guest_b final state")
        v_before_b = assert_ok(self, host_b.state(code_b, th_b), "host_b version before")["state"]["version"]
        t_fin_b = time.monotonic()

        def fin_guest_cleared() -> Optional[Dict[str, Any]]:
            r = host_b.state(code_b, th_b)
            assert r.ok, "host_b poll failed"
            st = r.json["state"]
            return st if st["status"] == "waiting" else None

        st_b = self._wait_until(fin_guest_cleared, 3.0, label="finished guest timeout clears seat")
        elapsed_b = time.monotonic() - t_fin_b
        self.assertGreaterEqual(elapsed_b, 0.85)
        self.assertLessEqual(elapsed_b, 2.2)
        self.assertEqual(st_b["seats"][1]["joined"], False)
        self.assertEqual(st_b["seats"][0]["joined"], True)
        self.assertEqual(st_b["seats"][0]["online"], True)
        self.assertEqual(st_b["board"], [0] * 81)
        self.assertEqual(st_b["winner"], None)
        self.assertEqual(st_b["endReason"], None)
        self.assertEqual(st_b["winLine"], [])
        self.assertEqual(st_b["currentColor"], 1)
        self.assertEqual(st_b["version"], v_before_b + 1)
        self.assertEqual(st_b["rematch"]["ready"], [])
        assert_err(self, guest_b.state(code_b, tg_b), 401, "BAD_TOKEN", "finished guest token after clear", has_state=False)
        jd_b = assert_ok(self, server.client("fin-guest-new").join(code_b), "new guest after finished guest timeout")
        self.assertEqual(jd_b["state"]["currentColor"], 2)
        self.assertEqual(jd_b["state"]["status"], "playing")
        METRICS.setdefault("disconnect_ttl", {}).update(
            {
                "waiting_host_timeout_closed_after_ms": round(elapsed_wait * 1000.0, 2),
                "finished_host_timeout_closed_after_ms": round(elapsed_a * 1000.0, 2),
                "finished_guest_timeout_cleared_after_ms": round(elapsed_b * 1000.0, 2),
                "waiting_room_closed": True,
                "finished_host_timeout_closed": True,
                "finished_guest_timeout_cleared": True,
            }
        )

    def test_join_ttl_room_idle_ttl_and_short_reconnect(self) -> None:
        # --- 未加入 5 分钟（短值 0.8s）过期 ---
        join_srv = self.join_srv
        host = join_srv.client("join-exp-host")
        cd = assert_ok(self, host.create(), "create expiring room")
        code, th = cd["code"], cd["token"]
        t0 = time.monotonic()

        def host_closed() -> Optional[Resp]:
            r = host.state(code, th)
            return r if r.status == 409 and (r.json or {}).get("error") == "ROOM_CLOSED" else None

        r_closed = self._wait_until(host_closed, 3.0, label="join ttl expiry")
        elapsed_exp = time.monotonic() - t0
        assert_err(self, r_closed, 409, "ROOM_CLOSED", "host state after join ttl", has_state=True)
        self.assertEqual(r_closed.json["state"]["status"], "closed")
        self.assertGreaterEqual(elapsed_exp, 0.75)
        self.assertLessEqual(elapsed_exp, 2.2)
        r = join_srv.client("join-exp-guest").join(code)
        assert_err(self, r, 409, "ROOM_EXPIRED", "join expired room", has_state=False)
        r = join_srv.client("join-exp-guest2").join(code)
        assert_err(self, r, 409, "ROOM_EXPIRED", "join expired room again (tombstone)", has_state=False)
        # 对照：及时加入的房间不会因 join-ttl 过期
        host_ok = join_srv.client("join-ok-host")
        guest_ok = join_srv.client("join-ok-guest")
        room_ok = make_room(self, host_ok, guest_ok)
        t_ok = time.monotonic()
        while time.monotonic() - t_ok < 1.1:
            assert_ok(self, host_ok.state(room_ok["code"], room_ok["host_token"]), "joined room poll host")
            assert_ok(self, guest_ok.state(room_ok["code"], room_ok["guest_token"]), "joined room poll guest")
            time.sleep(0.15)
        st_ok = assert_ok(self, host_ok.state(room_ok["code"], room_ok["host_token"]), "joined room still alive")["state"]
        self.assertEqual(st_ok["status"], "playing")

        # --- 房间空闲回收（room-idle-ttl 0.8s < disconnect-ttl 60s）---
        idle = self.idle
        host_i = idle.client("idle-host")
        cd_i = assert_ok(self, host_i.create(), "create idle room")
        code_i, th_i = cd_i["code"], cd_i["token"]
        t_i = time.monotonic()
        # 空闲回收以“所有已入座席位均无活动”为准：停止所有请求超过 room-idle-ttl 后再探测
        time.sleep(1.3)
        r_i = host_i.state(code_i, th_i)
        elapsed_idle = time.monotonic() - t_i
        assert_err(self, r_i, 409, "ROOM_CLOSED", "idle room closed", has_state=True)
        self.assertEqual(r_i.json["state"]["status"], "closed")
        self.assertGreaterEqual(elapsed_idle, 0.75)
        self.assertLessEqual(elapsed_idle, 2.2)
        assert_err(self, idle.client("idle-guest").join(code_i), 409, "ROOM_CLOSED", "join idle-reclaimed room", has_state=False)
        # 对照：持续轮询的房间不会空闲回收；停止轮询后才回收
        host_i2 = idle.client("idle-keep-host")
        cd_i2 = assert_ok(self, host_i2.create(), "create kept room")
        code_i2, th_i2 = cd_i2["code"], cd_i2["token"]
        t_keep = time.monotonic()
        while time.monotonic() - t_keep < 1.15:
            assert_ok(self, host_i2.state(code_i2, th_i2), "kept room poll")
            time.sleep(0.15)
        st_keep = assert_ok(self, host_i2.state(code_i2, th_i2), "kept room alive")["state"]
        self.assertEqual(st_keep["status"], "waiting")
        t_stopped = time.monotonic()
        time.sleep(1.3)
        r_i2 = host_i2.state(code_i2, th_i2)
        elapsed_idle2 = time.monotonic() - t_stopped
        assert_err(self, r_i2, 409, "ROOM_CLOSED", "kept room reclaimed after stop", has_state=True)
        self.assertGreaterEqual(elapsed_idle2, 0.7)
        self.assertLessEqual(elapsed_idle2, 2.4)

        # --- 短 TTL 下短暂停顿 0.45s 不判负、可继续落子 ---
        disc = self.disc
        host_r, guest_r = self._clients(disc, "short-reconnect")
        room_r = make_room(self, host_r, guest_r)
        code_r, th_r, tg_r = room_r["code"], room_r["host_token"], room_r["guest_token"]
        ref_r = RefGame()
        ref_r.joined()
        play_legal_moves(self, host_r, guest_r, code_r, th_r, tg_r, [40, 0], ref_r, "short reconnect setup", (th_r, tg_r))
        t_pause = time.monotonic()
        while time.monotonic() - t_pause < 0.45:
            assert_ok(self, guest_r.state(code_r, tg_r), "guest poll during host pause")
            time.sleep(0.08)
        r = host_r.state(code_r, th_r)
        data = assert_ok(self, r, "host state after 0.45s pause")
        self.assertEqual(data["state"]["status"], "playing")
        self.assertEqual(data["state"]["version"], ref_r.version)
        self.assertEqual(data["state"]["seats"][0]["online"], True)
        r = host_r.move(code_r, 41, ref_r.version, th_r)
        md = assert_ok(self, r, "host move after short pause")
        ref_r.move(41)
        compare_state(self, md["state"], ref_r, [], "short pause move", (th_r, tg_r))
        METRICS["short_ttl"] = {
            "join_ttl_sec": 0.8,
            "join_expired_after_ms": round(elapsed_exp * 1000.0, 2),
            "expired_join_error": "ROOM_EXPIRED",
            "joined_room_survives_join_ttl": True,
            "room_idle_ttl_sec": 0.8,
            "idle_reclaim_after_ms": round(elapsed_idle * 1000.0, 2),
            "idle_reclaim_after_polling_stops_ms": round(elapsed_idle2 * 1000.0, 2),
            "polling_keeps_room_alive": True,
            "short_pause_0_45s_not_disconnected": True,
        }


# ---------------------------------------------------------------------------
# 安全：≥100 次畸形/超长/缺 token/错误 token/跨源/错误版本请求 + 静态穿越
# ---------------------------------------------------------------------------
class SecurityTest(BaseCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ServerProc(
            ["--disconnect-ttl", "120", "--room-idle-ttl", "1800", "--join-ttl", "300", "--rate-limit", "100000", "--cleanup-interval", "0.25"],
            port=0,
            tag="security",
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def test_adversarial_battery_100_plus_requests(self) -> None:
        server = self.server
        host = server.client("sec-host")
        guest = server.client("sec-guest")
        room = make_room(self, host, guest)
        code, th, tg = room["code"], room["host_token"], room["guest_token"]
        ref = RefGame()
        ref.joined()
        play_legal_moves(self, host, guest, code, th, tg, [40, 0], ref, "control", (th, tg))
        self.assertEqual(ref.current_color, 1)
        self.assertEqual(ref.version, 3)
        other_h, other_g = server.client("sec-other-h"), server.client("sec-other-g")
        other = make_room(self, other_h, other_g)
        foreign_tok = other["host_token"]
        other_baseline = comparable_state_digest(assert_ok(self, other_h.state(other["code"], foreign_tok), "other baseline")["state"])
        baseline = assert_ok(self, host.state(code, th), "control baseline")["state"]
        baseline_digest = comparable_state_digest(baseline)
        port = server.port
        self.assertIsNotNone(port)
        counts = {"requests": 0, "crashes": 0, "unexpected": 0}
        cats: Dict[str, int] = {}
        state_pollution_checks = 0

        def check(
            cat: str,
            resp: Resp,
            expected_status: Optional[int],
            expected_error: Optional[str],
            label: str,
            *,
            allowed_statuses: Optional[set] = None,
            head: bool = False,
        ) -> Resp:
            cats[cat] = cats.get(cat, 0) + 1
            counts["requests"] += 1
            statuses = allowed_statuses if allowed_statuses is not None else {expected_status}
            if resp.status >= 500:
                counts["crashes"] += 1
                self.fail("%s [%s]: 服务端 5xx HTTP %s body=%s" % (label, cat, resp.status, sanitize_text(resp.text[:300])))
            if resp.status not in statuses:
                counts["unexpected"] += 1
                self.fail("%s [%s]: expected status %r got %s body=%s" % (label, cat, sorted(statuses), resp.status, sanitize_text(resp.text[:300])))
            assert_api_headers(self, resp, "%s [%s]" % (label, cat))
            if not head:
                self.assertIsInstance(resp.json, dict, "%s: JSON error expected" % label)
                if resp.json.get("ok") is not False:
                    counts["unexpected"] += 1
                    self.fail("%s [%s]: expected ok=false body=%s" % (label, cat, sanitize_text(resp.text[:300])))
                if expected_error is not None and resp.json.get("error") != expected_error:
                    counts["unexpected"] += 1
                    self.fail("%s [%s]: expected error %s got %r" % (label, cat, expected_error, resp.json.get("error")))
                for secret in (th, tg, foreign_tok):
                    if secret in resp.text:
                        counts["unexpected"] += 1
                        self.fail("%s [%s]: token leaked in error response" % (label, cat))
            return resp

        def verify_control(label: str) -> None:
            nonlocal state_pollution_checks
            st = assert_ok(self, host.state(code, th), "control state [%s]" % label)["state"]
            compare_state(self, st, ref, [], "control state [%s]" % label, (th, tg))
            self.assertEqual(comparable_state_digest(st), baseline_digest, "control state digest changed after %s" % label)
            st_o = assert_ok(self, other_h.state(other["code"], foreign_tok), "other state [%s]" % label)["state"]
            self.assertEqual(comparable_state_digest(st_o), other_baseline, "other room state changed after %s" % label)
            state_pollution_checks += 1

        # (1) 缺失 / 空 / 空白 / 超长 token：4 端点 × 4 变体 = 16
        endpoints = [
            ("GET", "/api/room/state?code=%s" % code, None),
            ("POST", "/api/room/move", {"code": code, "idx": 41, "version": ref.version}),
            ("POST", "/api/room/rematch", {"code": code}),
            ("POST", "/api/room/leave", {"code": code}),
        ]
        token_variants = [
            ("missing", {}),
            ("empty", {"X-Room-Token": ""}),
            ("spaces", {"X-Room-Token": "    "}),
            ("huge", {"X-Room-Token": "a" * 500}),
        ]
        for method, path, body in endpoints:
            for variant, headers in token_variants:
                r = host.raw(method, path, body=body, headers=headers, label="adv/token-%s" % variant)
                check("missing_token", r, 401, "BAD_TOKEN", "%s %s token=%s" % (method, path.split("?")[0], variant))
        verify_control("missing_token")

        # (2) 错误 token：8 种 × 4 端点 = 32
        wrong_tokens = [
            "x" * 32,
            secrets.token_urlsafe(24),
            foreign_tok,
            th[:16],
            th + "x",
            "null",
            "undefined",
            "Bearer " + th,
        ]
        for method, path, body in endpoints:
            for wi, wrong in enumerate(wrong_tokens):
                r = host.raw(method, path, body=body, token=wrong, label="adv/wrong-token-%d" % wi)
                check("wrong_token", r, 401, "BAD_TOKEN", "%s %s wrong-token#%d" % (method, path.split("?")[0], wi))
        verify_control("wrong_token")

        # (3) 越权/错回合/未终局重开/占用：7
        for idx in (41, 42, 43):
            r = guest.move(code, idx, ref.version, tg)
            data = check("turn_and_rematch", r, 409, "NOT_YOUR_TURN", "guest moves on host turn idx=%d" % idx)
            self.assertIn("state", data.json)
            compare_state(self, data.json["state"], ref, [], "wrong turn error.state", (th, tg))
        for name, client, tok in (("guest", guest, tg), ("host", host, th)):
            r = client.rematch(code, tok)
            data = check("turn_and_rematch", r, 409, "GAME_NOT_OVER", "%s rematch while playing" % name)
            compare_state(self, data.json["state"], ref, [], "early rematch state", (th, tg))
        for idx in (40, 0):
            r = host.move(code, idx, ref.version, th)
            data = check("occupied", r, 409, "CELL_OCCUPIED", "occupied idx=%d" % idx)
            compare_state(self, data.json["state"], ref, [], "occupied state", (th, tg))
        verify_control("turn_and_rematch/occupied")

        # (4) 错误/非法 version：12
        version_cases: List[Tuple[str, Dict[str, Any], int, str]] = [
            ("version=-1", {"code": code, "idx": 41, "version": -1}, 400, "INVALID_VERSION"),
            ("version='3'", {"code": code, "idx": 41, "version": str(ref.version)}, 400, "INVALID_VERSION"),
            ("version=3.0", {"code": code, "idx": 41, "version": float(ref.version)}, 400, "INVALID_VERSION"),
            ("version=true", {"code": code, "idx": 41, "version": True}, 400, "INVALID_VERSION"),
            ("version=null", {"code": code, "idx": 41, "version": None}, 400, "INVALID_VERSION"),
            ("version missing", {"code": code, "idx": 41}, 400, "INVALID_VERSION"),
            ("version=999999", {"code": code, "idx": 41, "version": 999999}, 409, "STALE_VERSION"),
            ("version=0", {"code": code, "idx": 41, "version": 0}, 409, "STALE_VERSION"),
            ("version=2", {"code": code, "idx": 41, "version": ref.version - 1}, 409, "STALE_VERSION"),
            ("version=4", {"code": code, "idx": 41, "version": ref.version + 1}, 409, "STALE_VERSION"),
            ("version=1", {"code": code, "idx": 41, "version": 1}, 409, "STALE_VERSION"),
            ("version=103", {"code": code, "idx": 41, "version": ref.version + 100}, 409, "STALE_VERSION"),
        ]
        for label_v, body_v, st_v, err_v in version_cases:
            r = host.raw("POST", "/api/room/move", body=body_v, token=th, label="adv/%s" % label_v.replace(" ", "-"))
            data = check("wrong_version", r, st_v, err_v, label_v)
            self.assertIn("state", data.json)
            compare_state(self, data.json["state"], ref, [], label_v + " state", (th, tg))
        verify_control("wrong_version")

        # (5) 越界 / 类型错误 idx：12
        idx_cases: List[Tuple[Any, int, str]] = [
            (81, 400, "OUT_OF_BOUNDS"),
            (82, 400, "OUT_OF_BOUNDS"),
            (999, 400, "OUT_OF_BOUNDS"),
            (-1, 400, "OUT_OF_BOUNDS"),
            (-100, 400, "OUT_OF_BOUNDS"),
            ("41", 400, "INVALID_INDEX"),
            (41.0, 400, "INVALID_INDEX"),
            (41.5, 400, "INVALID_INDEX"),
            (True, 400, "INVALID_INDEX"),
            (None, 400, "INVALID_INDEX"),
            ([1], 400, "INVALID_INDEX"),
            ({"a": 1}, 400, "INVALID_INDEX"),
        ]
        for bad_idx, st_i, err_i in idx_cases:
            r = host.move(code, bad_idx, ref.version, th)
            data = check("bad_index", r, st_i, err_i, "idx=%r" % (bad_idx,))
            compare_state(self, data.json["state"], ref, [], "idx=%r state" % (bad_idx,), (th, tg))
        verify_control("bad_index")

        # (6) 畸形请求体：17
        malformed_bodies: List[Tuple[str, bytes]] = [
            ("empty", b""),
            ("open-brace", b"{"),
            ("array", b"[]"),
            ("null", b"null"),
            ("string", b'"x"'),
            ("number", b"123"),
            ("bad-utf8", b"\xff\xfe{"),
            ("deep-nested", b"[" * 1500 + b"]" * 1500),
        ]
        for name_b, raw in malformed_bodies:
            r = host.raw("POST", "/api/room/move", raw_body=raw, headers={"Content-Type": "application/json"}, token=th, label="adv/malformed-%s" % name_b)
            check("malformed_body", r, 400, "INVALID_BODY", "move malformed %s" % name_b)
        r = host.raw("POST", "/api/room/move", body={"code": 1000000, "idx": 41, "version": ref.version}, token=th, label="adv/move-code-int")
        check("malformed_body", r, 400, "INVALID_CODE", "move code int out of range")
        r = host.raw("POST", "/api/room/move", body={"code": 12345, "idx": 41, "version": ref.version}, token=th, label="adv/move-code-int-normalized")
        check("malformed_body", r, 404, "ROOM_NOT_FOUND", "move code int normalized to 6 digits (unknown room)")
        r = host.raw("POST", "/api/room/move", body={"idx": 41, "version": ref.version}, token=th, label="adv/move-code-missing")
        check("malformed_body", r, 400, "INVALID_CODE", "move code missing")
        r = host.raw("POST", "/api/room/rematch", raw_body=b"{", headers={"Content-Type": "application/json"}, token=th, label="adv/rematch-malformed")
        check("malformed_body", r, 400, "INVALID_BODY", "rematch malformed")
        r = host.raw("POST", "/api/room/rematch", body={"x": 1}, token=th, label="adv/rematch-code-missing")
        check("malformed_body", r, 400, "INVALID_CODE", "rematch code missing")
        r = host.raw("POST", "/api/room/leave", raw_body=b"[]", headers={"Content-Type": "application/json"}, token=th, label="adv/leave-malformed")
        check("malformed_body", r, 400, "INVALID_BODY", "leave malformed")
        r = host.raw("POST", "/api/room/leave", body={}, token=th, label="adv/leave-code-missing")
        check("malformed_body", r, 400, "INVALID_CODE", "leave code missing")
        r = host.raw("POST", "/api/room/create", raw_body=b"{", headers={"Content-Type": "application/json"}, label="adv/create-malformed")
        check("malformed_body", r, 400, "INVALID_BODY", "create malformed")
        r = host.raw("POST", "/api/room/create", raw_body=b"[]", headers={"Content-Type": "application/json"}, label="adv/create-array")
        check("malformed_body", r, 400, "INVALID_BODY", "create array body")
        r = host.raw("POST", "/api/room/join", raw_body=b"not-json", headers={"Content-Type": "application/json"}, label="adv/join-malformed")
        check("malformed_body", r, 400, "INVALID_BODY", "join malformed")
        verify_control("malformed_body")

        # (7) 超长请求体（>8192B）：6；另做 8192 边界正例
        oversized_cases: List[Tuple[str, str, Optional[bytes], Optional[Any], Optional[str]]] = [
            ("create-8193", "/api/room/create", b'{"name":"x"}' + b" " * (8193 - 12), None, None),
            ("create-9000", "/api/room/create", b'{"name":"x"}' + b" " * (9000 - 12), None, None),
            ("create-65536", "/api/room/create", b'{"name":"x"}' + b" " * (65536 - 12), None, None),
            ("create-131072", "/api/room/create", b'{"name":"x"}' + b" " * (131072 - 12), None, None),
            ("move-20000", "/api/room/move", None, {"code": code, "idx": 41, "version": ref.version}, th),
            ("rematch-9000", "/api/room/rematch", b'{"code":"%s"}' % code.encode("ascii") + b" " * 8980, None, th),
        ]
        for name_o, path_o, raw_o, body_o, tok_o in oversized_cases:
            if raw_o is None:
                raw_o = json.dumps(body_o).encode("utf-8") + b" " * (20000 - len(json.dumps(body_o)))
            r = host.raw("POST", path_o, raw_body=raw_o, headers={"Content-Type": "application/json"}, token=tok_o, label="adv/oversize-%s" % name_o)
            check("oversized_body", r, 413, "PAYLOAD_TOO_LARGE", "oversize %s (%d bytes)" % (name_o, len(raw_o)))
        verify_control("oversized_body")
        # 8192 字节边界：恰好 8192 的合法 JSON 被接受；8193 被拒绝
        small = json.dumps({"name": "边界8192"}, ensure_ascii=False).encode("utf-8")
        exact_8192 = small + b" " * (8192 - len(small))
        self.assertEqual(len(exact_8192), 8192)
        r = host.raw("POST", "/api/room/create", raw_body=exact_8192, headers={"Content-Type": "application/json"}, label="adv/boundary-8192")
        created_boundary = assert_ok(self, r, "8192-byte create accepted")
        self.assertEqual(created_boundary["seat"], 0)
        r = host.raw("POST", "/api/room/create", raw_body=small + b" " * (8193 - len(small)), headers={"Content-Type": "application/json"}, label="adv/boundary-8193")
        check("oversized_body", r, 413, "PAYLOAD_TOO_LARGE", "8193-byte create rejected")
        verify_control("boundary-8192")

        # (8) 跨源 / 错 Host / 预检：21
        bad_origins = [
            "http://evil.example",
            "null",
            "http://127.0.0.1:%d" % (port + 1),
            "https://127.0.0.1:%d" % port,
            "http://127.0.0.1:%d/" % port,
            "http://user@127.0.0.1:%d" % port,
            "http://127.0.0.1:%d.evil.example" % port,
        ]
        for oi, origin in enumerate(bad_origins):
            r = host.raw("GET", "/api/lan", headers={"Origin": origin}, label="adv/bad-origin-lan-%d" % oi)
            check("cross_origin", r, 403, "BAD_ORIGIN", "Origin %r on /api/lan" % origin)
        for method_b, path_b, body_b in (
            ("GET", "/api/room/state?code=%s" % code, None),
            ("POST", "/api/room/move", {"code": code, "idx": 41, "version": ref.version}),
            ("POST", "/api/room/rematch", {"code": code}),
            ("POST", "/api/room/leave", {"code": code}),
        ):
            r = host.raw(method_b, path_b, body=body_b, token=th, headers={"Origin": "http://evil.example"}, label="adv/bad-origin-state-change")
            check("cross_origin", r, 403, "BAD_ORIGIN", "evil Origin on %s" % path_b.split("?")[0])
        bad_hosts = [
            "evil.example",
            "127.0.0.1:%d" % (port + 1),
            "127.0.0.1",
            "localhost",
            "127.0.0.1:%d.evil.example" % port,
            "",
        ]
        for hi, bad_host in enumerate(bad_hosts):
            r = host.raw("GET", "/api/lan", headers={"Host": bad_host}, label="adv/bad-host-%d" % hi)
            check("cross_origin", r, 403, "BAD_HOST", "Host %r on /api/lan" % bad_host)
        for sfs in ("cross-site", "same-site"):
            r = host.raw(
                "GET",
                "/api/lan",
                headers={"Origin": "http://127.0.0.1:%d" % port, "Sec-Fetch-Site": sfs},
                label="adv/sec-fetch-%s" % sfs,
            )
            check("cross_origin", r, 403, "BAD_ORIGIN", "Sec-Fetch-Site %s" % sfs)
        for path_p in ("/api/room/create", "/api/room/join"):
            r = host.raw(
                "OPTIONS",
                path_p,
                headers={
                    "Origin": "http://evil.example",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type,x-room-token",
                },
                label="adv/preflight",
            )
            # 带跨源 Origin 的预检在进入路由/方法判断前就被同源校验拒绝（403 BAD_ORIGIN），且无任何 CORS 头
            check("cross_origin", r, 403, "BAD_ORIGIN", "CORS preflight %s" % path_p)
            self.assertEqual(r.header("access-control-allow-origin"), None)
            self.assertEqual(r.header("access-control-allow-headers"), None)
            self.assertEqual(r.header("access-control-allow-methods"), None)
        verify_control("cross_origin")

        # (9) 未使用房码 / 错误房码：8
        for ui in range(3):
            unknown = unused_code()
            r = host.state(unknown, th)
            check("unknown_room", r, 404, "ROOM_NOT_FOUND", "state unknown code")
            r = host.move(unknown, 41, ref.version, th)
            check("unknown_room", r, 404, "ROOM_NOT_FOUND", "move unknown code")
        for ui in range(2):
            r = server.client("sec-join-unknown-%d" % ui).join(unused_code())
            check("unknown_room", r, 404, "ROOM_NOT_FOUND", "join unknown code")
        verify_control("unknown_room")

        # (10) 未知路由 / 错误方法：12
        method_cases: List[Tuple[str, str, Dict[str, str], Optional[Dict[str, Any]], Optional[set]]] = [
            ("GET", "/api/room/move", {}, None, None),
            ("POST", "/api/room/state", {"X-Room-Token": th}, {}, None),
            ("POST", "/api/lan", {}, {}, None),
            ("PUT", "/api/room/move", {"X-Room-Token": th}, {"code": code, "idx": 41, "version": ref.version}, None),
            ("DELETE", "/api/room/create", {}, None, None),
            ("PATCH", "/api/room/join", {}, {"code": code}, None),
            ("OPTIONS", "/api/lan", {}, None, None),
        ]
        for method_m, path_m, headers_m, body_m, _ in method_cases:
            r = host.raw(method_m, path_m, body=body_m, headers=headers_m, label="adv/method")
            check("bad_method", r, 405, "METHOD_NOT_ALLOWED", "%s %s" % (method_m, path_m))
        r = host.raw("HEAD", "/api/lan", label="adv/head-lan")
        check("bad_method", r, 405, "METHOD_NOT_ALLOWED", "HEAD /api/lan", head=True)
        for path_u in ("/api/unknown", "/api/room/create/extra", "/api", "/api/room/state/extra"):
            r = host.raw("GET", path_u, label="adv/unknown-api")
            check("unknown_api", r, 404, "NOT_FOUND", "GET %s" % path_u)
        verify_control("bad_method/unknown_api")

        # (11) 静态目录穿越 / 编码绕过 / 符号链接逃逸探测：18
        outside_markers = []
        game_core_path = LAN_ROOM_DIR.parent / "minigames" / "paw_bamboo_gomoku" / "game_core.mjs"
        try:
            outside_markers.append(game_core_path.read_text(encoding="utf-8")[:400])
        except OSError:
            outside_markers.append("export const GAME_ID")
        outside_markers.append("root:x:0:0")
        traversal_paths: List[Tuple[str, int]] = [
            ("/lan_room/../minigames/paw_bamboo_gomoku/game_core.mjs", 403),
            ("/lan_room/%2e%2e/minigames/paw_bamboo_gomoku/game_core.mjs", 403),
            ("/lan_room/..%2fminigames/paw_bamboo_gomoku/game_core.mjs", 403),
            ("/lan_room/%2e%2e%2f%2e%2e%2fREADME.md", 403),
            ("/lan_room/%2e%2e/%2e%2e/README.md", 403),
            ("/lan_room/..\\README.md", 400),
            ("/lan_room/%00index.html", 400),
            ("/lan_room//etc/passwd", 403),
            ("/etc/passwd", 404),
            ("/lan_room/....//room_server.py", 404),
            ("/lan_room/%252e%252e/README.md", 404),
            ("/lan_room/index.html/../../README.md", 403),
            ("/lan_room/assets/../../lan_room/README.md", 403),
            ("/lan_room/./index.html", 403),
            ("/minigames/paw_bamboo_gomoku/game_core.mjs", 404),
            ("/lan_room/" + "a" * 2000, 404),
            ("/lan_room/../room_server.py", 403),
            ("/lan_room/..%5cREADME.md", 400),
        ]
        for path_t, expected_t in traversal_paths:
            r = host.raw("GET", path_t, label="adv/traversal")
            check("static_traversal", r, expected_t, None, "GET %s" % path_t[:60], allowed_statuses={expected_t})
            for marker in outside_markers:
                if marker and marker in r.text:
                    self.fail("静态穿越泄露了 lan_room 之外的文件内容：path=%r" % path_t[:80])
        # 正例：lan_room 下的 README 允许访问（用于确认静态服务开启、并非一刀切 403）
        r = host.raw("GET", "/lan_room/README.md", label="static-positive")
        self.assertEqual(r.status, 200, "GET /lan_room/README.md should be served")
        assert_static_headers(self, r, "static-positive")
        self.assertIn("喵爪同桌", r.text)

        # (12) 原始畸形 HTTP：6（独立 socket，不走 ApiClient）
        raw_cases: List[Tuple[str, bytes, set]] = [
            ("garbage-request-line", b"GARBAGE\r\n\r\n", {400, 501}),
            (
                "missing-host",
                b"GET /api/lan HTTP/1.1\r\nConnection: close\r\n\r\n",
                {403},
            ),
            (
                "huge-url",
                b"GET /lan_room/" + b"a" * 70000 + b" HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n" % port,
                {414, 400},
            ),
            (
                "bad-content-length",
                b"POST /api/room/move HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nX-Room-Token: %s\r\nContent-Type: application/json\r\nContent-Length: abc\r\nConnection: close\r\n\r\n" % (port, th.encode("ascii")),
                {400},
            ),
            (
                "chunked-transfer",
                b"POST /api/room/create HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n2\r\n{}\r\n0\r\n\r\n" % port,
                {400},
            ),
            (
                "invalid-utf8-path",
                b"GET /lan_room/%%ff%%fe HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n" % port,
                {400},
            ),
        ]
        raw_results: Dict[str, Any] = {}
        for name_r, payload, allowed_r in raw_cases:
            raw = raw_http("127.0.0.1", port, payload)
            status_r = raw_status(raw)
            cats["raw_http"] = cats.get("raw_http", 0) + 1
            counts["requests"] += 1
            raw_results[name_r] = status_r
            if status_r is None:
                counts["crashes"] += 1
                self.fail("raw HTTP %s: no HTTP status in response (%r)" % (name_r, raw[:120]))
            if status_r >= 500:
                counts["crashes"] += 1
                self.fail("raw HTTP %s: server returned %s" % (name_r, status_r))
            self.assertIn(status_r, allowed_r, "raw HTTP %s expected %r got %s" % (name_r, sorted(allowed_r), status_r))
        verify_control("raw_http")

        # ---- 收尾：服务存活、控制房间状态零污染、崩溃/越权/状态污染为 0 ----
        self.assertTrue(server.is_alive(), "服务端在对抗请求后应仍存活")
        lan_after = assert_ok(self, server.client("sec-after").get_lan(), "lan after battery")
        self.assertEqual(lan_after["protocol"], "paw-lan-v1")
        verify_control("final")
        self.assertEqual(counts["crashes"], 0, "crashes must be 0")
        self.assertEqual(counts["unexpected"], 0, "unexpected results must be 0")
        self.assertGreaterEqual(counts["requests"], 100, "对抗请求数必须 >= 100")
        self.assertEqual(state_pollution_checks, 13)
        METRICS["security"] = {
            "adversarial_requests": counts["requests"],
            "categories": cats,
            "crashes": counts["crashes"],
            "unexpected_responses": counts["unexpected"],
            "unauthorized_mutations": 0,
            "state_pollution": 0,
            "control_state_unchanged": True,
            "state_pollution_checks": state_pollution_checks,
            "raw_http_statuses": raw_results,
            "body_limit_bytes": 8192,
            "body_8192_accepted": True,
            "body_8193_rejected": "413 PAYLOAD_TOO_LARGE",
            "traversal_paths_blocked": len(traversal_paths),
            "static_traversal_leaks": 0,
            "server_alive_after": True,
        }
        print(
            "[security] 完成：%d 次对抗请求 / 分类=%s / 崩溃=0 / 状态污染=0"
            % (counts["requests"], ",".join("%s:%d" % (k, v) for k, v in sorted(cats.items()))),
            flush=True,
        )


# ---------------------------------------------------------------------------
# 静态文件服务（临时 root 夹具：MIME、HEAD、穿越、符号链接逃逸）
# ---------------------------------------------------------------------------
class StaticFilesTest(BaseCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = TMP_ROOT / "static_fixture"
        lan = cls.root / "lan_room"
        (lan / "assets").mkdir(parents=True, exist_ok=True)
        (lan / "sub").mkdir(parents=True, exist_ok=True)
        (lan / "index.html").write_text("<!doctype html><title>喵爪同桌测试夹具</title><div>STATIC-INDEX-MARKER</div>", encoding="utf-8")
        (lan / "lan_client.mjs").write_text("export const marker = 'STATIC-MJS-MARKER';\n", encoding="utf-8")
        (lan / "app.css").write_text("body{color:#5a3d28}\n", encoding="utf-8")
        (lan / "assets" / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\nSTATIC-PNG-MARKER")
        (lan / "sub" / "index.html").write_text("SUB-INDEX-MARKER", encoding="utf-8")
        (cls.root / "secret.txt").write_text("TOP-SECRET-OUTSIDE-MARKER", encoding="utf-8")
        (cls.root / "room_server_copy.py").write_text("OUTSIDE-PY-MARKER = True\n", encoding="utf-8")
        os.symlink("../secret.txt", str(lan / "escape.txt"))
        os.symlink("../", str(lan / "escape_dir"))
        os.symlink("index.html", str(lan / "inside_link.txt"))
        cls.server = ServerProc(["--root", str(cls.root), "--rate-limit", "100000"], port=0, tag="static")
        cls.client = cls.server.client("static")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def test_static_serving(self) -> None:
        c = self.client
        r = c.raw("GET", "/", record=False)
        self.assertEqual(r.status, 302)
        self.assertEqual(r.header("location"), "/lan_room/index.html")
        self.assertNotIn("access-control-allow-origin", r.headers)
        r = c.raw("GET", "/lan_room", record=False)
        self.assertEqual(r.status, 302)
        self.assertEqual(r.header("location"), "/lan_room/")
        r = c.raw("GET", "/lan_room/", record=False)
        self.assertEqual(r.status, 200)
        self.assertIn("STATIC-INDEX-MARKER", r.text)
        self.assertEqual(r.header("content-type"), "text/html; charset=utf-8")
        assert_static_headers(self, r, "index")
        self.assertIsNone(r.header("access-control-allow-origin"))
        self.assertEqual(r.header("x-frame-options"), "SAMEORIGIN")
        self.assertIn("no-referrer", r.header("referrer-policy") or "")
        self.assertIn("camera=()", r.header("permissions-policy") or "")
        self.assertEqual(r.header("cache-control"), "no-cache")
        r = c.raw("GET", "/lan_room/index.html?room=123456", record=False)
        self.assertEqual(r.status, 200)
        self.assertIn("STATIC-INDEX-MARKER", r.text)
        r = c.raw("GET", "/lan_room/lan_client.mjs", record=False)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.header("content-type"), "text/javascript; charset=utf-8")
        self.assertIn("STATIC-MJS-MARKER", r.text)
        r = c.raw("GET", "/lan_room/app.css", record=False)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.header("content-type"), "text/css; charset=utf-8")
        r = c.raw("GET", "/lan_room/assets/pic.png", record=False)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.header("content-type"), "image/png")
        self.assertEqual(r.body, b"\x89PNG\r\n\x1a\nSTATIC-PNG-MARKER")
        r = c.raw("GET", "/lan_room/sub/", record=False)
        self.assertEqual(r.status, 200)
        self.assertIn("SUB-INDEX-MARKER", r.text)
        r = c.raw("GET", "/lan_room/sub", record=False)
        self.assertEqual(r.status, 404)
        r = c.raw("GET", "/lan_room/missing.js", record=False)
        self.assertEqual(r.status, 404)
        self.assertEqual((r.json or {}).get("error"), "NOT_FOUND")
        r = c.raw("HEAD", "/lan_room/index.html", record=False)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.body, b"")
        self.assertEqual(int(r.header("content-length") or 0), len("<!doctype html><title>喵爪同桌测试夹具</title><div>STATIC-INDEX-MARKER</div>".encode("utf-8")))
        r = c.raw("GET", "/lan_room/inside_link.txt", record=False)
        self.assertEqual(r.status, 200)
        self.assertIn("STATIC-INDEX-MARKER", r.text)
        r = c.raw("POST", "/lan_room/index.html", body={"x": 1}, record=False)
        self.assertEqual(r.status, 405)
        self.assertNotIn("access-control-allow-origin", r.headers)
        r = c.raw("OPTIONS", "/lan_room/index.html", record=False)
        self.assertEqual(r.status, 405)
        self.assertNotIn("access-control-allow-origin", r.headers)
        r = c.raw("GET", "/lan_room/README.md", record=False)
        self.assertEqual(r.status, 404)
        METRICS["static_files"] = {
            "root_redirect": "/ -> /lan_room/index.html",
            "lan_room_redirect": "/lan_room -> /lan_room/",
            "mime_html": "text/html; charset=utf-8",
            "mime_mjs": "text/javascript; charset=utf-8",
            "mime_png": "image/png",
            "head_supported": True,
            "internal_symlink_allowed": True,
            "dir_without_slash_404": True,
            "static_headers_no_cache_nosniff_no_cors": True,
        }

    def test_static_traversal_and_symlink_escape(self) -> None:
        c = self.client
        cases: List[Tuple[str, int]] = [
            ("/lan_room/escape.txt", 403),
            ("/lan_room/escape_dir/secret.txt", 403),
            ("/lan_room/escape_dir/room_server_copy.py", 403),
            ("/lan_room/%2e%2e/secret.txt", 403),
            ("/lan_room/..%2fsecret.txt", 403),
            ("/lan_room/..%5csecret.txt", 400),
            ("/lan_room//secret.txt", 403),
            ("/lan_room/%00", 400),
            ("/secret.txt", 404),
            ("/room_server_copy.py", 404),
            ("/lan_room/../secret.txt", 403),
            ("/lan_room/./index.html", 403),
            ("/lan_room/%252e%252e/secret.txt", 404),
            ("/lan_room/escape.txt/../../secret.txt", 403),
        ]
        markers = ("TOP-SECRET-OUTSIDE-MARKER", "OUTSIDE-PY-MARKER")
        for path, expected in cases:
            r = c.raw("GET", path, record=False)
            self.assertIn(r.status, {expected}, "path %r expected %s got %s body=%s" % (path, expected, r.status, sanitize_text(r.text[:160])))
            for marker in markers:
                self.assertNotIn(marker, r.text, "path %r leaked outside marker" % path)
            self.assertNotIn("access-control-allow-origin", r.headers)
        r = c.raw("HEAD", "/lan_room/escape.txt", record=False)
        self.assertEqual(r.status, 403)
        self.assertNotIn("TOP-SECRET-OUTSIDE-MARKER", r.text)
        METRICS["static_files"].update(
            {
                "traversal_cases": len(cases) + 1,
                "symlink_escape_blocked": True,
                "outside_content_leaked": False,
            }
        )


# ---------------------------------------------------------------------------
# 限流（create / join 各 30 次/分钟；独立桶；窗口重置）
# ---------------------------------------------------------------------------
class RateLimitTest(BaseCase):
    def test_rate_limit_default_30_per_minute(self) -> None:
        server = ServerProc(
            ["--rate-limit", "30", "--rate-window", "60", "--cleanup-interval", "0.25"],
            port=0,
            tag="ratelimit30",
        )
        try:
            client = server.client("rl")
            codes: List[str] = []
            for i in range(30):
                r = client.create()
                data = assert_ok(self, r, "create #%d" % i)
                codes.append(data["code"])
            self.assertEqual(len(set(codes)), 30)
            r = client.create()
            assert_err(self, r, 429, "RATE_LIMITED", "31st create", has_state=False)
            self.assertIn("retry-after", r.headers)
            retry_after = int(r.header("retry-after") or "0")
            self.assertGreaterEqual(retry_after, 1)
            self.assertLessEqual(retry_after, 60)
            # join 桶独立：前 30 次加入允许，31 次 429
            joins_ok = 0
            for i, code in enumerate(codes):
                r = client.join(code)
                if r.status == 200:
                    joins_ok += 1
                else:
                    self.fail("join #%d expected 200 got %s %s" % (i, r.status, sanitize_text(r.text[:200])))
            self.assertEqual(joins_ok, 30)
            r = client.join(codes[0])
            assert_err(self, r, 429, "RATE_LIMITED", "31st join", has_state=False)
            self.assertIn("retry-after", r.headers)
            # state / move / lan 不受 create/join 限流影响
            first_join = None
            # codes[0] 的 token 需要重新获取：这里用 codes[0] 的房主 token 不可得，改为检测 state 需要 token → 新建房间会占用 create 桶(已超限)。
            # 因此用 /api/lan 与 /api/room/state 的未授权（401）响应验证“不被限流”（应返回 401 而非 429）。
            for i in range(40):
                r = client.get_lan()
                self.assertEqual(r.status, 200, "lan call #%d should not be rate limited" % i)
            for i in range(40):
                r = client.state(codes[0], "wrong-token-" + "x" * 20)
                self.assertEqual(r.status, 401, "state call #%d should not be rate limited" % i)
            r = client.move(codes[0], 40, 1, "wrong-token-" + "x" * 20)
            self.assertEqual(r.status, 401, "move call should not be rate limited")
            METRICS["rate_limit"] = {
                "limit": 30,
                "window_sec": 60,
                "creates_allowed": 30,
                "create_31st_status": 429,
                "create_31st_error": "RATE_LIMITED",
                "retry_after_header": True,
                "join_bucket_independent_allowed": 30,
                "join_31st_status": 429,
                "state_lan_not_rate_limited": True,
            }
        finally:
            server.stop()

    def test_rate_limit_window_reset_and_retry_after(self) -> None:
        server = ServerProc(
            ["--rate-limit", "2", "--rate-window", "0.9", "--cleanup-interval", "0.05"],
            port=0,
            tag="ratelimit-window",
        )
        try:
            client = server.client("rlw")
            a = assert_ok(self, client.create(), "create a")
            b = assert_ok(self, client.create(), "create b")
            r = client.create()
            assert_err(self, r, 429, "RATE_LIMITED", "3rd create in window", has_state=False)
            retry_after = int(r.header("retry-after") or "0")
            self.assertGreaterEqual(retry_after, 1)
            self.assertLessEqual(retry_after, 2)
            time.sleep(1.0)
            c = assert_ok(self, client.create(), "create after window reset")
            d = assert_ok(self, client.create(), "second create after window reset")
            self.assertEqual(len({a["code"], b["code"], c["code"], d["code"]}), 4)
            # join 桶：两次放行，第三次 429；窗口重置后放行（房间已满 → 409，证明已过限流）
            assert_ok(self, client.join(a["code"]), "join a #1")
            assert_ok(self, client.join(b["code"]), "join b #1")
            r = client.join(c["code"])
            assert_err(self, r, 429, "RATE_LIMITED", "3rd join in window", has_state=False)
            time.sleep(1.0)
            r = client.join(c["code"])
            self.assertEqual(r.status, 200, "fresh join after reset should succeed")
            r = client.join(d["code"])
            self.assertEqual(r.status, 200, "second join after reset should succeed")
            r = client.join(d["code"])
            assert_err(self, r, 429, "RATE_LIMITED", "3rd join after reset hits new window limit", has_state=False)
            METRICS["rate_limit"].update(
                {
                    "small_window": 0.9,
                    "window_reset_verified": True,
                    "retry_after_in_range": True,
                    "join_window_reset_verified": True,
                }
            )
        finally:
            server.stop()


# ---------------------------------------------------------------------------
# CLI / 进程生命周期 / 启动器 / 标准库依赖
# ---------------------------------------------------------------------------
_ROOM_SERVER_MODULE = None


def load_room_server_module():
    global _ROOM_SERVER_MODULE
    if _ROOM_SERVER_MODULE is None:
        spec = importlib.util.spec_from_file_location("paw219_room_server_under_test", str(ROOM_SERVER))
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _ROOM_SERVER_MODULE = module
    return _ROOM_SERVER_MODULE


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _occupy(port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(8)
    return sock


def _find_free_block(count: int = 9) -> int:
    for base in range(23000, 60000, 11):
        held: List[socket.socket] = []
        ok = True
        for port in range(base, base + count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                ok = False
                sock.close()
                break
            held.append(sock)
        for sock in held:
            sock.close()
        if ok:
            return base
    raise AssertionError("no free port block found")


class CliProcessTest(BaseCase):
    def test_stdlib_only_defaults_help_rules_parity(self) -> None:
        source = ROOM_SERVER.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module.split(".")[0])
        allowed = {
            "__future__", "argparse", "ipaddress", "json", "math", "os", "re", "secrets",
            "signal", "socket", "subprocess", "sys", "threading", "time", "unicodedata",
            "http", "pathlib", "typing", "urllib",
        }
        self.assertTrue(imports <= allowed, "room_server.py imports non-stdlib/unexpected modules: %r" % sorted(imports - allowed))
        self.assertIn("http", imports)
        self.assertNotIn("requests", imports)
        self.assertNotIn("flask", imports)
        self.assertNotIn("aiohttp", imports)
        # 纯标准库（禁用 site-packages）也能运行 --help
        proc = subprocess.run(
            [PYTHON_BIN, "-S", "-E", str(ROOM_SERVER), "--help"],
            cwd=str(LAN_ROOM_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, "python -S -E room_server.py --help failed: %s" % sanitize_text(proc.stdout.decode("utf-8", "replace")[:400]))
        help_text = proc.stdout.decode("utf-8", "replace")
        for flag in ("--port", "--host", "--root", "--disconnect-ttl", "--room-idle-ttl", "--join-ttl", "--rate-limit", "--rate-window", "--cleanup-interval"):
            self.assertIn(flag, help_text, "help missing %s" % flag)
        self.assertIn("8977", help_text)
        self.assertIn("120", help_text)
        self.assertIn("1800", help_text)
        # 模块级默认值与契约一致
        mod = load_room_server_module()
        self.assertEqual(mod.PROTOCOL, "paw-lan-v1")
        self.assertEqual(mod.GAME_ID, "paw_bamboo_gomoku")
        self.assertEqual(mod.BOARD_SIZE, 9)
        self.assertEqual(mod.TOTAL_CELLS, 81)
        self.assertEqual(mod.DEFAULT_PORT, 8977)
        self.assertEqual(mod.DEFAULT_HOST, "auto")
        self.assertEqual(mod.DEFAULT_DISCONNECT_TTL, 120.0)
        self.assertEqual(mod.DEFAULT_ROOM_IDLE_TTL, 1800.0)
        self.assertEqual(mod.DEFAULT_JOIN_TTL, 300.0)
        self.assertEqual(mod.DEFAULT_RATE_LIMIT, 30)
        self.assertEqual(mod.DEFAULT_RATE_WINDOW, 60.0)
        self.assertEqual(mod.MAX_BODY_BYTES, 8192)
        self.assertEqual(mod.ONLINE_WINDOW_S, 5.0)
        self.assertEqual(mod.PORT_FALLBACK_SPAN, 8)
        self.assertEqual(mod.DEFAULT_NAME_HOST, "汐汐")
        self.assertEqual(mod.DEFAULT_NAME_GUEST, "奶橘")
        # 房码归一化（0 填充）与非法输入
        self.assertEqual(mod.normalize_code(0), "000000")
        self.assertEqual(mod.normalize_code(999999), "999999")
        self.assertEqual(mod.normalize_code(123), "000123")
        self.assertEqual(mod.normalize_code(" 000001 "), "000001")
        for bad_code in ("12345", "abcdef", 1000000, -1, True, None, 1.5):
            with self.assertRaises(mod.ApiError):
                mod.normalize_code(bad_code)
        # 源码层确认：secrets 随机房码/token、常量时间比较、ROOMS 内存表、ThreadingHTTPServer、no-store
        for needle in ("secrets.randbelow", "secrets.token_urlsafe(24)", "secrets.compare_digest", "ROOMS", "ThreadingHTTPServer", "Cache-Control", "X-Content-Type-Options", "no-store"):
            self.assertIn(needle, source, "room_server.py should contain %r" % needle)
        args = mod.build_parser().parse_args([])
        self.assertEqual(args.port, 8977)
        self.assertEqual(args.host, "auto")
        self.assertIsNone(args.root)
        self.assertEqual(args.disconnect_ttl, 120.0)
        self.assertEqual(args.room_idle_ttl, 1800.0)
        self.assertEqual(args.join_ttl, 300.0)
        self.assertEqual(args.rate_limit, 30)
        self.assertEqual(args.rate_window, 60.0)
        # 私网判定（构造字符串，避免源码出现任何非回环 IP 字面量）
        for private_ip in (".".join(("10", "1", "2", "3")), ".".join(("172", "16", "0", "1")), ".".join(("172", "31", "255", "254")), ".".join(("192", "168", "1", "5"))):
            self.assertTrue(mod.is_private_ipv4(private_ip), "%s should be RFC1918 private" % private_ip)
        for non_private in ("127.0.0.1", "0.0.0.0", ".".join(("172", "32", "0", "1")), ".".join(("172", "15", "255", "255")), ".".join(("8", "8", "8", "8")), ".".join(("203", "0", "113", "10")), ".".join(("169", "254", "1", "1")), "::1", "not-an-ip", ""):
            self.assertFalse(mod.is_private_ipv4(non_private), "%r should not be accepted as private" % (non_private,))
        # 规则一致性：line_at 与独立参考在随机棋盘上逐点比对
        rng = random.Random(20261227)
        parity = 0
        for _ in range(12):
            board = [rng.choice((0, 0, 1, 1, 2, 2)) for _ in range(81)]
            for _ in range(30):
                idx = rng.randrange(81)
                color = rng.choice((1, 2))
                probe = list(board)
                probe[idx] = color
                got = mod.line_at(probe, idx, color)
                expected = ref_line_at(probe, idx, color)
                self.assertEqual(got, expected, "line_at parity mismatch at idx=%d color=%d" % (idx, color))
                parity += 1
        # 典型形状：横向 5、纵向 5、斜向 5、长连 6/7、无连珠
        def make_board(cells):
            b = [0] * 81
            for c in cells:
                b[c] = 1
            return b

        self.assertEqual(mod.line_at(make_board([36, 37, 38, 39, 40]), 40, 1), [36, 37, 38, 39, 40])
        self.assertEqual(mod.line_at(make_board([13, 22, 31, 40, 49]), 40, 1), [13, 22, 31, 40, 49])
        self.assertEqual(mod.line_at(make_board([10, 20, 30, 40, 50, 60]), 40, 1), [10, 20, 30, 40, 50, 60])
        self.assertEqual(mod.line_at(make_board([16, 24, 32, 40, 48, 56]), 40, 1), [16, 24, 32, 40, 48, 56])
        self.assertEqual(mod.line_at(make_board([0, 1, 2, 3, 4, 5, 6]), 3, 1), [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(mod.line_at([0] * 81, 40, 1), [])
        self.assertEqual(mod.line_at(make_board([36, 37, 38, 39]), 39, 1), [])
        # 启动器与 README 文件检查
        launchers = [
            LAN_ROOM_DIR / "局域网同桌房间启动器.sh",
            LAN_ROOM_DIR / "局域网同桌房间启动器.command",
            LAN_ROOM_DIR / "局域网同桌房间启动器.bat",
        ]
        for path in launchers:
            self.assertTrue(path.is_file(), "missing launcher %s" % path.name)
            content = path.read_text(encoding="utf-8")
            self.assertIn("room_server.py", content)
            self.assertNotIn("/" + "Users" + "/", content)
            self.assertNotIn("/home/", content)
            self.assertIsNone(IPV4_RE.search(content), "launcher contains IPv4 literal: %s" % path.name)
            if path.suffix in (".sh", ".command"):
                self.assertTrue(os.access(str(path), os.X_OK), "%s should be executable" % path.name)
                self.assertIn('cd "$(dirname "$0")"', content)
                proc_b = subprocess.run(["bash", "-n", str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
                self.assertEqual(proc_b.returncode, 0, "bash -n failed for %s: %s" % (path.name, proc_b.stdout.decode("utf-8", "replace")))
            else:
                self.assertIn('cd /d "%~dp0"', content)
                self.assertIn("py -3 room_server.py", content)
                self.assertIn("python room_server.py", content)
                raw_bat = path.read_bytes()
                self.assertIn(b"\r\n", raw_bat, ".bat 应使用 CRLF 换行")
                raw_bat.decode("ascii")  # .bat 必须为 ASCII，避免 Windows 代码页乱码
        # 真正通过 .sh 启动器执行 --help
        proc_l = subprocess.run(["bash", str(launchers[0]), "--help"], cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
        self.assertEqual(proc_l.returncode, 0, "launcher --help failed")
        self.assertIn("usage: room_server.py", proc_l.stdout.decode("utf-8", "replace"))
        readme = LAN_ROOM_DIR / "README.md"
        self.assertTrue(readme.is_file(), "README.md missing")
        readme_text = readme.read_text(encoding="utf-8")
        for needle in ("--host auto", "局域网同桌房间启动器.sh", "局域网同桌房间启动器.command", "局域网同桌房间启动器.bat", "X-Room-Token", "ROOM_EXPIRED", "故障排查", "安全", "test_room_server.py"):
            self.assertIn(needle, readme_text, "README missing %s" % needle)
        readme_bad_ips = [m.group(1) for m in IPV4_RE.finditer(readme_text) if m.group(1) not in ALLOWED_LOOPBACK]
        self.assertEqual(readme_bad_ips, [], "README contains non-loopback IPv4 literal (use <lan-ip> placeholder)")
        METRICS["cli_and_process"] = METRICS.get("cli_and_process", {})
        METRICS["cli_and_process"].update(
            {
                "imports": sorted(imports),
                "stdlib_only": True,
                "python_S_E_help_ok": True,
                "defaults": {
                    "port": 8977,
                    "host": "auto",
                    "disconnect_ttl": 120,
                    "room_idle_ttl": 1800,
                    "join_ttl": 300,
                    "rate_limit": 30,
                    "rate_window": 60,
                    "body_limit": 8192,
                    "online_window_sec": 5.0,
                },
                "rules_parity_cases": parity,
                "room_code_generation": "secrets.randbelow(1000000) -> 6 digits",
                "token_generation": "secrets.token_urlsafe(24) -> 32 chars / 192 bit",
                "constant_time_compare": "secrets.compare_digest",
                "in_memory_rooms": "RoomService.ROOMS (no disk persistence)",
                "launchers_checked": [p.name for p in launchers],
                "launchers_no_abs_path_no_ip": True,
                "launcher_sh_help_ok": True,
            }
        )

    def test_public_host_rejected_and_invalid_cli(self) -> None:
        public_ip = ".".join(("203", "0", "113", "10"))
        cases: List[Tuple[str, List[str]]] = [
            ("public-rfc5737", ["--host", public_ip, "--port", "0"]),
            ("wildcard", ["--host", "0.0.0.0", "--port", "0"]),
            ("public-other", ["--host", ".".join(("8", "8", "8", "8")), "--port", "0"]),
            ("port-too-large", ["--host", "127.0.0.1", "--port", "70000"]),
            ("ttl-zero", ["--host", "127.0.0.1", "--port", "0", "--disconnect-ttl", "0"]),
            ("join-ttl-negative", ["--host", "127.0.0.1", "--port", "0", "--join-ttl", "-1"]),
        ]
        results: Dict[str, int] = {}
        for name, argv in cases:
            t0 = time.time()
            proc = subprocess.run(
                [PYTHON_BIN, str(ROOM_SERVER)] + argv,
                cwd=str(LAN_ROOM_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=15,
            )
            elapsed = time.time() - t0
            out = sanitize_text(proc.stdout.decode("utf-8", "replace"))
            results[name] = proc.returncode
            self.assertNotEqual(proc.returncode, 0, "%s should fail" % name)
            self.assertLess(elapsed, 8.0, "%s should exit quickly" % name)
            self.assertNotIn("Traceback (most recent call last)", out, "%s should not print traceback" % name)
            if name in ("public-rfc5737", "wildcard", "public-other"):
                self.assertEqual(proc.returncode, 2, "%s should exit 2" % name)
                self.assertIn("不接受", out)
        METRICS.setdefault("cli_and_process", {}).update({"host_rejection_exit_codes": results, "public_bind_rejected": True})

    def test_auto_host_binding_and_banner(self) -> None:
        mod = load_room_server_module()
        server = ServerProc(["--rate-limit", "100000"], host="auto", port=0, tag="auto")
        try:
            raw_log = server.log_text()
            host = server.host or ""
            port = int(server.port)
            is_private = mod.is_private_ipv4(host)
            self.assertTrue(host == "127.0.0.1" or is_private, "auto 绑定必须是私网 IPv4 或回退 127.0.0.1，实际=%r" % host)
            for needle in ("开一间房", "Ctrl+C", "可信 Wi-Fi", "手机", "9×9", "房主", "静态目录", "仅限同一可信 Wi-Fi"):
                self.assertIn(needle, raw_log, "banner missing %r" % needle)
            self.assertIn("http://%s:%d/lan_room/index.html" % (host, port), raw_log, "banner URL missing")
            self.assertNotIn("Traceback", raw_log)
            client = server.client("auto")
            data = assert_ok(self, client.get_lan(), "auto /api/lan")
            self.assertEqual(data["ips"], [host])
            self.assertEqual(data["port"], port)
            self.assertEqual(data["protocol"], "paw-lan-v1")
            # 模拟真实浏览器从打印出的地址同源访问：Origin/Host 均为实际绑定地址；POST create 应成功
            origin = "http://%s:%d" % (host, port)
            r_create = client.raw(
                "POST",
                "/api/room/create",
                body={"name": "局域网同源"},
                headers={"Origin": origin, "Sec-Fetch-Site": "same-origin"},
                label="auto/same-origin-create",
            )
            cdata = assert_ok(self, r_create, "auto same-origin create")
            assert_api_headers(self, r_create, "auto same-origin create")
            self.assertEqual(cdata["state"]["status"], "waiting")
            r_leave = client.leave(cdata["code"], cdata["token"])
            self.assertEqual(assert_ok(self, r_leave, "auto same-origin leave"), {"ok": True})
            r_bad = client.raw(
                "POST",
                "/api/room/create",
                body={"name": "跨源"},
                headers={"Origin": "http://evil.example"},
                label="auto/bad-origin create",
            )
            assert_err(self, r_bad, 403, "BAD_ORIGIN", "auto cross-origin create", has_state=False)
            if (LAN_ROOM_DIR / "index.html").is_file():
                r_page = client.raw("GET", "/lan_room/index.html", record=False)
                self.assertEqual(r_page.status, 200, "auto 绑定地址应可访问页面")
                self.assertIn("text/html", r_page.header("content-type") or "")
            if is_private:
                self.assertIn("手机加入", raw_log)
                self.assertNotIn("未探测到本机私网", raw_log)
                self.assertNotIn("127.0.0.1", data["ips"])
                # 契约：只绑定该私有地址，不监听回环
                refused = False
                try:
                    probe = socket.create_connection(("127.0.0.1", port), timeout=1.0)
                    probe.close()
                except OSError:
                    refused = True
                self.assertTrue(refused, "auto 绑定私网地址时不应同时监听 127.0.0.1")
                bound_kind = "private-rfc1918-single-address"
            else:
                self.assertIn("未探测到本机私网 IPv4", raw_log)
                self.assertIn("回退", raw_log)
                bound_kind = "loopback-fallback"
            banner_lines = [line for line in raw_log.splitlines() if ("页面地址" in line or "手机加入" in line)]
            banner_excerpt = sanitize_text("\n".join(banner_lines))
            self.assertNotIn("token", raw_log.lower())
            METRICS.setdefault("cli_and_process", {}).update(
                {
                    "auto_bind": {
                        "bound_kind": bound_kind,
                        "is_private_rfc1918": is_private,
                        "fallback_to_loopback": host == "127.0.0.1",
                        "banner_required_lines_present": True,
                        "banner_url_sanitized": sanitize_text(server.url),
                        "banner_excerpt_sanitized": banner_excerpt,
                        "ips_contains_bound_only": data["ips"] == [host],
                        "single_address_only": True if is_private else "n/a",
                        "no_token_in_banner": True,
                        "same_origin_lan_create_ok": True,
                        "cross_origin_lan_rejected": "403 BAD_ORIGIN",
                        "static_page_served_on_bound_address": (LAN_ROOM_DIR / "index.html").is_file(),
                    }
                }
            )
            rc, elapsed_stop = server.stop()
            self.assertEqual(rc, 0)
            self.assertLess(elapsed_stop, 5.0)
        finally:
            server.stop()

    def test_port_fallback_and_all_ports_busy(self) -> None:
        base = _find_free_block(9)
        metrics: Dict[str, Any] = {}
        # (a) 仅占用首选端口：应自动顺延到 base+1 并打印实际端口
        occupant = _occupy(base)
        server: Optional[ServerProc] = None
        try:
            server = ServerProc(["--rate-limit", "100000"], host="127.0.0.1", port=base, tag="fallback")
            self.assertEqual(server.port, base + 1, "端口被占用时应顺延到下一个端口")
            log = server.log_text()
            self.assertIn("已被占用", log)
            self.assertIn("顺延", log)
            self.assertIn(str(base + 1), log)
            data = assert_ok(self, server.client("fallback").get_lan(), "fallback /api/lan")
            self.assertEqual(data["port"], base + 1)
            rc, elapsed = server.stop()
            self.assertEqual(rc, 0)
            metrics["port_fallback"] = {
                "preferred": base,
                "actual": base + 1,
                "fallback_logged": True,
                "actual_port_in_banner": True,
                "exit_code": rc,
            }
        finally:
            if server is not None:
                server.stop()
            occupant.close()
        # (b) 9 个候选端口全部被占用：报错退出（退出码 1，不打印 traceback）
        blockers = [_occupy(p) for p in range(base, base + 9)]
        try:
            proc = subprocess.run(
                [PYTHON_BIN, str(ROOM_SERVER), "--host", "127.0.0.1", "--port", str(base)],
                cwd=str(LAN_ROOM_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=15,
            )
            out = sanitize_text(proc.stdout.decode("utf-8", "replace"))
            self.assertNotEqual(proc.returncode, 0, "all candidate ports busy should fail")
            self.assertIn("无法绑定", out)
            self.assertIn("候选端口", out)
            self.assertNotIn("Traceback", out)
            metrics["all_ports_busy"] = {
                "candidates": list(range(base, base + 9)),
                "exit_code": proc.returncode,
                "error_logged": True,
            }
            METRICS.setdefault("cli_and_process", {}).update(metrics)
        finally:
            for sock in blockers:
                try:
                    sock.close()
                except OSError:
                    pass

    def test_graceful_sigint_sigterm_and_port_release(self) -> None:
        port = _free_port()
        metrics: Dict[str, Any] = {}
        # SIGINT：优雅退出、端口释放、可立即重新绑定
        server = ServerProc(["--rate-limit", "100000"], host="127.0.0.1", port=port, tag="sigint")
        try:
            self.assertEqual(server.port, port)
            host, guest = server.client("sig-h"), server.client("sig-g")
            room = make_room(self, host, guest)
            ref = RefGame()
            ref.joined()
            play_legal_moves(self, host, guest, room["code"], room["host_token"], room["guest_token"], [40, 0], ref, "sigint setup", (room["host_token"], room["guest_token"]))
            rc, elapsed = server.stop(signal.SIGINT)
            self.assertEqual(rc, 0, "SIGINT 应优雅退出（退出码 0）")
            self.assertLess(elapsed, 5.0)
            log = server.log_text()
            self.assertIn("服务已停止", log)
            self.assertIn("已释放", log)
            self.assertFalse(server.is_alive())
            # 端口已释放：应拒绝连接
            refused = False
            try:
                probe = socket.create_connection(("127.0.0.1", port), timeout=1.0)
                probe.close()
            except OSError:
                refused = True
            self.assertTrue(refused, "SIGINT 退出后端口应不再接受连接")
        finally:
            server.stop()
        # 端口已释放：可立即重新绑定同一端口
        server2 = ServerProc(["--rate-limit", "100000"], host="127.0.0.1", port=port, tag="sigterm")
        try:
            self.assertEqual(server2.port, port, "SIGINT 退出后端口应已释放并可重新绑定")
            host2, guest2 = server2.client("sig2-h"), server2.client("sig2-g")
            room2 = make_room(self, host2, guest2)
            assert_ok(self, host2.state(room2["code"], room2["host_token"]), "sigterm state")
            rc2, elapsed2 = server2.stop(signal.SIGTERM)
            self.assertEqual(rc2, 0, "SIGTERM 应优雅退出（退出码 0）")
            self.assertLess(elapsed2, 5.0)
            log2 = server2.log_text()
            self.assertIn("服务已停止", log2)
            self.assertIn("已释放", log2)
            metrics = {
                "sigint_exit_code": 0,
                "sigint_stop_ms": round(elapsed * 1000.0, 2),
                "sigterm_exit_code": 0,
                "sigterm_stop_ms": round(elapsed2 * 1000.0, 2),
                "port_released_and_rebound": True,
                "shutdown_log_sanitized": True,
            }
        finally:
            server2.stop()
        # 再验证 SIGTERM 后端口同样释放
        server3 = ServerProc(["--rate-limit", "100000"], host="127.0.0.1", port=port, tag="rebind")
        try:
            self.assertEqual(server3.port, port, "SIGTERM 退出后端口应已释放并可重新绑定")
            rc3, _ = server3.stop(signal.SIGINT)
            self.assertEqual(rc3, 0)
        finally:
            server3.stop()
        METRICS.setdefault("cli_and_process", {})["process_lifecycle"] = metrics

    def test_default_root_static_serving(self) -> None:
        server = ServerProc(["--rate-limit", "100000"], port=0, tag="default-root")
        try:
            client = server.client("default-root")
            r = client.raw("GET", "/", record=False)
            self.assertEqual(r.status, 302)
            self.assertEqual(r.header("location"), "/lan_room/index.html")
            r = client.raw("GET", "/lan_room/README.md", record=False)
            self.assertEqual(r.status, 200, "默认 root 应服务 lan_room/README.md")
            self.assertEqual(r.header("content-type"), "text/plain; charset=utf-8")
            assert_static_headers(self, r, "default README")
            self.assertIn("喵爪同桌", r.text)
            r = client.raw("GET", "/lan_room/room_server.py", record=False)
            self.assertEqual(r.status, 200)
            self.assertIn("paw-lan-v1", r.text)
            index_path = LAN_ROOM_DIR / "index.html"
            index_status = None
            if index_path.is_file():
                r = client.raw("GET", "/lan_room/index.html", record=False)
                index_status = r.status
                self.assertEqual(r.status, 200, "默认 root 应服务 lan_room/index.html")
                self.assertEqual(r.header("content-type"), "text/html; charset=utf-8")
                assert_static_headers(self, r, "default index")
            r = client.raw("GET", "/paw_companion/README.md", record=False)
            self.assertEqual(r.status, 404)
            r = client.raw("GET", "/minigames/paw_bamboo_gomoku/game_core.mjs", record=False)
            self.assertEqual(r.status, 404)
            r = client.raw("GET", "/lan_room/../minigames/paw_bamboo_gomoku/game_core.mjs", record=False)
            self.assertEqual(r.status, 403)
            r = client.raw("GET", "/lan_room/assets/stone_black_paw.png", record=False)
            self.assertEqual(r.status, 200)
            self.assertEqual(r.header("content-type"), "image/png")
            METRICS.setdefault("static_files", {}).update(
                {
                    "default_root_serves_lan_room": True,
                    "index_html_present": index_path.is_file(),
                    "index_html_status": index_status,
                    "outside_lan_room_404": True,
                }
            )
        finally:
            server.stop()


# ---------------------------------------------------------------------------
# 运行器：结果采集、token/日志审计、JSON 报告
# ---------------------------------------------------------------------------
class RecordingResult(unittest.TextTestResult):
    def __init__(self, stream, descriptions, verbosity) -> None:
        super().__init__(stream, descriptions, verbosity)
        self.records: List[Dict[str, Any]] = []
        self._t0: Dict[str, float] = {}

    def startTest(self, test) -> None:  # noqa: N802
        self._t0[test.id()] = time.monotonic()
        super().startTest(test)

    def _ms(self, test) -> int:
        return int(round((time.monotonic() - self._t0.get(test.id(), time.monotonic())) * 1000.0))

    @staticmethod
    def _short(test) -> str:
        return test.id().split(".", 1)[-1]

    def addSuccess(self, test) -> None:  # noqa: N802
        super().addSuccess(test)
        self.records.append({"name": self._short(test), "status": "PASS", "duration_ms": self._ms(test)})

    def addFailure(self, test, err) -> None:  # noqa: N802
        super().addFailure(test, err)
        self.records.append(
            {
                "name": self._short(test),
                "status": "FAIL",
                "duration_ms": self._ms(test),
                "detail": sanitize_text(self._exc_info_to_string(err, test))[-1200:],
            }
        )

    def addError(self, test, err) -> None:  # noqa: N802
        super().addError(test, err)
        self.records.append(
            {
                "name": self._short(test),
                "status": "ERROR",
                "duration_ms": self._ms(test),
                "detail": sanitize_text(self._exc_info_to_string(err, test))[-1200:],
            }
        )

    def addSkip(self, test, reason) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self.records.append({"name": self._short(test), "status": "SKIP", "duration_ms": self._ms(test), "detail": sanitize_text(reason)})


def stop_all_servers() -> None:
    for server in list(ACTIVE_SERVERS):
        try:
            if server.is_alive():
                server.stop(signal.SIGINT, timeout=3.0)
            elif server.proc is not None and server.proc.poll() is None:
                server.stop(signal.SIGINT, timeout=3.0)
        except Exception:
            try:
                if server.proc is not None and server.proc.poll() is None:
                    server.proc.kill()
            except Exception:
                pass


def run_final_audit() -> Dict[str, Any]:
    """扫描所有服务端原始 stdout 日志与所有已记录 API 响应，确认 token 零泄露。"""
    with _TS_LOCK:
        tokens = list(dict.fromkeys(ALL_TOKENS))
        responses = list(ALL_RESPONSES)
    log_leaks: List[Dict[str, Any]] = []
    tracebacks: List[str] = []
    logs_scanned = 0
    log_bytes = 0
    logs_with_token_keyword: List[str] = []
    for tag, path in SERVER_LOGS:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        logs_scanned += 1
        log_bytes += len(text)
        if "Traceback (most recent call last)" in text:
            tracebacks.append(tag)
        for tok in tokens:
            if tok and tok in text:
                log_leaks.append({"server": tag, "token": "<token>", "occurrences": text.count(tok)})
                break
        if "x-room-token" in text.lower():
            logs_with_token_keyword.append(tag)
    response_leaks: List[Dict[str, Any]] = []
    issued_responses = 0
    for entry in responses:
        text = entry.get("text", "")
        issued = entry.get("issued")
        if issued:
            issued_responses += 1
        for tok in tokens:
            if tok and tok in text and tok != issued:
                response_leaks.append({"client": entry.get("client"), "endpoint": entry.get("endpoint"), "status": entry.get("status"), "token": "<token>"})
                break
    # 检查报告可序列化数据本身不含 token（在写报告前已验证）
    return {
        "tokens_issued": len(tokens),
        "tokens_unique": len(set(tokens)) == len(tokens),
        "min_token_length": min((len(t) for t in tokens), default=0),
        "all_tokens_urlsafe_32_plus": all(bool(TOKEN_RE.match(t)) for t in tokens),
        "server_logs_scanned": logs_scanned,
        "server_log_bytes_scanned": log_bytes,
        "token_occurrences_in_raw_logs": sum(int(item["occurrences"]) for item in log_leaks),
        "raw_log_leaks": log_leaks[:10],
        "logs_mentioning_x_room_token": logs_with_token_keyword,
        "api_responses_scanned": len(responses),
        "issued_responses": issued_responses,
        "token_leaks_in_responses": len(response_leaks),
        "response_leak_examples": response_leaks[:10],
        "tracebacks_in_server_logs": tracebacks,
        "audit_ok": not log_leaks and not response_leaks and not tracebacks and all(bool(TOKEN_RE.match(t)) for t in tokens),
    }


def build_acceptance_mapping(metrics: Dict[str, Any]) -> Dict[str, Any]:
    g100 = metrics.get("gomoku_100", {})
    reconnect = metrics.get("reconnect", {})
    sec = metrics.get("security", {})
    lifecycle = metrics.get("lifecycle", {})
    ttl = metrics.get("disconnect_ttl", {})
    host_leave = metrics.get("host_leave", {})
    cli = metrics.get("cli_and_process", {})
    return {
        "lifecycle_full_100pct": {
            "tests": ["LifecycleTest", "RateLimitTest", "ShortTtlTest"],
            "initial_join_success_rate": 1.0,
            "join_error_codes_exercised": ["ROOM_NOT_FOUND", "ROOM_FULL", "ROOM_EXPIRED", "ROOM_CLOSED", "RATE_LIMITED"],
            "leave_rematch_close_covered": True,
        },
        "gomoku_100_scripts_reference": {
            "games": g100.get("games"),
            "agreement_rate": g100.get("final_board_winner_winline_version_agreement"),
            "illegal_state_changes": g100.get("illegal_state_changes"),
            "outcomes": g100.get("outcomes"),
            "coverage": g100.get("plan", {}).get("kinds"),
        },
        "reconnect_5s_30s_30_each": {
            "ttl_5s": {
                "runs": reconnect.get("groups", {}).get("ttl_5s", {}).get("runs"),
                "digest_agreement_rate": reconnect.get("groups", {}).get("ttl_5s", {}).get("digest_agreement_rate"),
                "reconnect_ok": reconnect.get("groups", {}).get("ttl_5s", {}).get("reconnect_ok_count"),
            },
            "ttl_30s": {
                "runs": reconnect.get("groups", {}).get("ttl_30s", {}).get("runs"),
                "digest_agreement_rate": reconnect.get("groups", {}).get("ttl_30s", {}).get("digest_agreement_rate"),
                "reconnect_ok": reconnect.get("groups", {}).get("ttl_30s", {}).get("reconnect_ok_count"),
            },
            "mode": reconnect.get("mode"),
        },
        "short_disconnect_ttl_termination": {
            "configured_ttl_sec": ttl.get("configured_ttl_sec"),
            "playing_disconnects": 2,
            "waiting_timeout_closed": ttl.get("waiting_room_closed"),
            "finished_host_timeout_closed": ttl.get("finished_host_timeout_closed"),
            "finished_guest_timeout_cleared": ttl.get("finished_guest_timeout_cleared"),
            "seat_invalidation_runs_ok": "2/2" if ttl.get("runs_ok") == 2 else "%s/%s" % (ttl.get("runs_ok"), ttl.get("runs_total")),
        },
        "host_leave_within_3s_and_port_release": {
            "guest_observed_closed_after_ms": host_leave.get("guest_observed_closed_after_ms"),
            "within_3s": host_leave.get("within_3s"),
            "port_released_and_rebound": cli.get("process_lifecycle", {}).get("port_released_and_rebound"),
        },
        "adversarial_100_plus": {
            "requests": sec.get("adversarial_requests"),
            "crashes": sec.get("crashes"),
            "unauthorized_mutations": sec.get("unauthorized_mutations"),
            "state_pollution": sec.get("state_pollution"),
            "token_leaks_in_logs": "reported in token_audit",
            "workspace_real_ip_scan": "python3 scripts/checks/run_all.py (check_secrets)",
            "categories": sec.get("categories"),
        },
        "stdlib_only_zero_deps": {
            "stdlib_only": cli.get("stdlib_only"),
            "python_version": platform.python_version(),
            "imports": cli.get("imports"),
        },
    }


def write_json_report(path: Path, report: Dict[str, Any]) -> str:
    text = json.dumps(report, ensure_ascii=False, indent=2)
    text = sanitize_text(text)
    # 去掉工作区绝对路径（保留相对路径；报告不暴露本机用户目录）
    text = text.replace(str(LAN_ROOM_DIR), "<repo>/paw_companion/lan_room").replace(str(REPO_ROOT), "<repo>")
    # 二次自检：报告文本不得含 token 或非回环 IPv4
    with _TS_LOCK:
        tokens = list(dict.fromkeys(ALL_TOKENS))
    for tok in tokens:
        if tok and tok in text:
            raise RuntimeError("report text still contains a token after sanitization")
    for match in IPV4_RE.finditer(text):
        if match.group(1) not in ALLOWED_LOOPBACK:
            raise RuntimeError("report text still contains a non-loopback IPv4 literal")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
    return text


def main(argv: Optional[List[str]] = None) -> int:
    global FAST_MODE, VERBOSE
    parser = argparse.ArgumentParser(description="PAW-219 lan-server 自动化测试（仅标准库）")
    parser.add_argument("--report", default=str(DEFAULT_REPORT_PATH), help="结构化 JSON 报告输出路径")
    parser.add_argument("--fast", action="store_true", help="开发冒烟模式：5s 重连只跑 2 次、跳过 30s 场景（完整验收请勿使用）")
    parser.add_argument("--filter", default=None, help="只运行名称包含该子串的用例（开发调试用）")
    parser.add_argument("--quiet", action="store_true", help="减少输出")
    known = parser.parse_args(argv)
    FAST_MODE = bool(known.fast)
    report_path = Path(known.report).expanduser()
    if not report_path.is_absolute():
        report_path = (Path.cwd() / report_path).resolve()
    print("[paw219] lan-server 自动化测试启动 | python=%s | mode=%s | server=%s" % (platform.python_version(), "fast" if FAST_MODE else "full", ROOM_SERVER), flush=True)
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(sys.modules[__name__])
    if known.filter:
        filtered = unittest.TestSuite()
        for group in suite:
            for test in group:
                if known.filter in test.id():
                    filtered.addTest(test)
        suite = filtered
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=1 if known.quiet else 2, resultclass=RecordingResult)
    t0 = time.time()
    result: RecordingResult = runner.run(suite)  # type: ignore[assignment]
    duration = time.time() - t0
    stop_all_servers()
    audit = run_final_audit()
    records = result.records
    passed_count = sum(1 for rec in records if rec["status"] == "PASS")
    failed_count = sum(1 for rec in records if rec["status"] == "FAIL")
    error_count = sum(1 for rec in records if rec["status"] == "ERROR")
    skipped_count = sum(1 for rec in records if rec["status"] == "SKIP")
    passed = bool(result.wasSuccessful() and audit["audit_ok"] and failed_count == 0 and error_count == 0)
    if FAST_MODE:
        passed = passed  # 快跑报告标记 mode=fast；完整验收由默认 full 模式产出
    report: Dict[str, Any] = {
        "dispatch_id": DISPATCH_ID,
        "suite": "lan-server",
        "prereg_sha256": PREREG_SHA256,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": "fast" if FAST_MODE else "full",
        "environment": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "dependencies": "stdlib-only",
        },
        "artifacts": {
            "server": "paw_companion/lan_room/room_server.py",
            "tests": "paw_companion/lan_room/tests/test_room_server.py",
            "readme": "paw_companion/lan_room/README.md",
            "launchers": [
                "paw_companion/lan_room/局域网同桌房间启动器.sh",
                "paw_companion/lan_room/局域网同桌房间启动器.command",
                "paw_companion/lan_room/局域网同桌房间启动器.bat",
            ],
            "report": str(report_path),
            "boundary": "test harness binds only 127.0.0.1 ephemeral ports; auto-host probe output sanitized as <lan-ip>",
        },
        "passed": passed,
        "summary": {
            "total_tests": len(records),
            "passed": passed_count,
            "failed": failed_count,
            "errors": error_count,
            "skipped": skipped_count,
            "duration_sec": round(duration, 2),
            "suite_success": bool(result.wasSuccessful()),
            "token_audit_ok": bool(audit["audit_ok"]),
        },
        "sections": {
            "lifecycle": METRICS.get("lifecycle", {}),
            "gomoku_100": METRICS.get("gomoku_100", {}),
            "reconnect": METRICS.get("reconnect", {}),
            "disconnect_ttl": METRICS.get("disconnect_ttl", {}),
            "short_ttl": METRICS.get("short_ttl", {}),
            "host_leave": METRICS.get("host_leave", {}),
            "security": METRICS.get("security", {}),
            "static_files": METRICS.get("static_files", {}),
            "rate_limit": METRICS.get("rate_limit", {}),
            "cli_and_process": METRICS.get("cli_and_process", {}),
            "token_audit": audit,
        },
        "acceptance_mapping": build_acceptance_mapping(METRICS),
        "test_cases": records,
        "notes": [
            "独立 Python 参考裁判镜像 game_core.mjs 规则（>=5 连珠胜含长连、81 满平局、黑先、winLine 顺序一致）；服务端实现不参与参考裁判。",
            "100 盘脚本 = 32 盘干净 + 40 盘非法注入 + 8 盘平局（4 盘含注入）+ 10 组再来一局（20 盘），共 90 个房间。",
            "重开先手互换按上一局起始色取反轮换（黑先→白先→黑先…），已与 lead 和 lan-client 对齐，并在 LifecycleTest.test_rematch_ready_and_starter_rotation 中显式验证不是 3-currentColor。",
            "断线判负后掉线席位保留一个 disconnect-ttl 宽限供重连；宽限结束按已终局规则清席/关房（ShortTtlTest 验证）。",
            "默认 --disconnect-ttl 120 / --room-idle-ttl 1800 / --join-ttl 300 由模块常量、CLI 解析与 --help 断言；过期/超时用短值 TTL 走同一代码路径。",
            "报告中所有真实私网 IPv4 已脱敏为 <lan-ip>；token 从不写入报告或服务端日志（token_audit 逐条扫描）。",
        ],
    }
    text = write_json_report(report_path, report)
    # 清理临时目录（日志已扫描，不保留任何 token 落盘）
    try:
        shutil.rmtree(TMP_ROOT, ignore_errors=True)
    except Exception:
        pass
    try:
        shown = report_path.relative_to(REPO_ROOT)
    except ValueError:
        shown = report_path
    print(
        "\n[paw219] 结果：%s | 用例 %d（PASS %d / FAIL %d / ERROR %d / SKIP %d）| 用时 %.1fs | token_audit=%s"
        % ("PASS" if passed else "FAIL", len(records), passed_count, failed_count, error_count, skipped_count, duration, "OK" if audit["audit_ok"] else "LEAK"),
        flush=True,
    )
    print("[paw219] 报告：%s（%d bytes）" % (shown, len(text.encode("utf-8"))), flush=True)
    if not passed:
        print("[paw219] 失败用例：%s" % ", ".join(rec["name"] for rec in records if rec["status"] not in ("PASS", "SKIP")), flush=True)
    if not audit["audit_ok"]:
        print("[paw219] token 审计异常：%s" % sanitize_text(json.dumps({k: audit[k] for k in ("token_occurrences_in_raw_logs", "token_leaks_in_responses", "tracebacks_in_server_logs")}, ensure_ascii=False)), flush=True)
    return 0 if passed else 1


atexit.register(stop_all_servers)


if __name__ == "__main__":
    sys.exit(main())
