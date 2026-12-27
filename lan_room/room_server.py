#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""喵爪同桌 · 同 Wi-Fi 双人五子棋 —— 局域网房间服务（PAW-219 / paw-lan-v1）。

仅使用 Python 3.9+ 标准库，零第三方依赖；只在内存中保存房间/席位/棋局状态，
不落盘任何房间、玩家或 token 数据，不访问外网；仅用于同一可信 Wi-Fi 的公开棋盘。

用法：
    python3 room_server.py [--port 8977] [--host auto|127.0.0.1|<lan-ip>]
                           [--root <dir>] [--disconnect-ttl 120] [--room-idle-ttl 1800]

协议总览（HTTP 短轮询，JSON）：
    GET  /api/lan                       服务信息
    POST /api/room/create               {name?}          -> {ok, code, token, seat:0, state}
    POST /api/room/join                 {code, name?}    -> {ok, code, token, seat:1, state}
    GET  /api/room/state?code=XXXXXX    X-Room-Token     -> {ok, state}
    POST /api/room/move                 {code, idx, version} + X-Room-Token
    POST /api/room/rematch              {code} + X-Room-Token
    POST /api/room/leave                {code} + X-Room-Token
静态文件只服务 <root>/lan_room/ 下的文件（默认 root 为 lan_room/ 的父目录）。

安全边界：明文 HTTP，仅公开棋盘；不含聊天/账号/隐藏手牌；不开放 CORS；
同源校验（Host/Origin/Sec-Fetch-Site）；请求体上限 8 KB；create/join 按 IP 限流；
房码 secrets 随机 6 位数字；token = secrets.token_urlsafe(24)（192 bit），
只在 create/join 响应体返回，不写日志、不落盘、不回显在 state 中。
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import math
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
PROTOCOL = "paw-lan-v1"
GAME_ID = "paw_bamboo_gomoku"
BOARD_SIZE = 9
TOTAL_CELLS = 81

DEFAULT_PORT = 8977
PORT_FALLBACK_SPAN = 8  # 8977 被占用时依次尝试 8978..8985
DEFAULT_HOST = "auto"
DEFAULT_DISCONNECT_TTL = 120.0
DEFAULT_ROOM_IDLE_TTL = 1800.0
DEFAULT_JOIN_TTL = 300.0  # 创建后 5 分钟无人加入即失效
DEFAULT_RATE_LIMIT = 30
DEFAULT_RATE_WINDOW = 60.0
DEFAULT_CLEANUP_INTERVAL = 0.25

MAX_BODY_BYTES = 8192
MAX_DRAIN_BYTES = 262144  # 413 时最多顺手读掉这么多，避免客户端写阻塞/重置
ONLINE_WINDOW_S = 5.0  # seats[].online：最近 5 秒内有带 token 的请求
TOMBSTONE_TTL_S = 600.0  # 已关闭房间保留 tombstone，便于返回 ROOM_CLOSED
MAX_NAME_CHARS = 16

DEFAULT_NAME_HOST = "汐汐"
DEFAULT_NAME_GUEST = "奶橘"

CODE_RE = re.compile(r"^[0-9]{6}$")


def _rfc1918_network(octets: Tuple[int, int, int, int], prefix: int):
    """用整数八位组拼出网段，避免在源码/文档中出现任何真实或示例 IP 字面量。"""
    text = ".".join(str(part) for part in octets) + "/%d" % prefix
    return ipaddress.ip_network(text)


# 契约口径：仅 192.168/16、10/8、172.16–31/12 视为私网（不含 127/8、169.254/16）。
PRIVATE_NETWORKS = (
    _rfc1918_network((10, 0, 0, 0), 8),
    _rfc1918_network((172, 16, 0, 0), 12),
    _rfc1918_network((192, 168, 0, 0), 16),
)
# UDP connect 只用于查询本机默认路由出口地址（不会发送数据包）；同样不写 IP 字面量。
_UDP_PROBE_TARGETS = tuple(
    ".".join(str(part) for part in octets)
    for octets in ((10, 255, 255, 255), (172, 31, 255, 255), (192, 168, 255, 255))
)

STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".wasm": "application/wasm",
}

ERROR_MESSAGES = {
    "ROOM_NOT_FOUND": "房间不存在，请核对 6 位房码",
    "ROOM_FULL": "房间已满（已有两位玩家入座）",
    "ROOM_EXPIRED": "房码已过期（创建后 5 分钟内无人加入）",
    "ROOM_CLOSED": "房间已关闭，请返回首页重新开房",
    "ROOM_NOT_READY": "对手尚未入座，对局还未开始",
    "GAME_OVER": "本局已结束，请等待双方再来一局",
    "GAME_NOT_OVER": "本局尚未结束，无法发起再来一局",
    "NOT_YOUR_TURN": "还没轮到你落子",
    "STALE_VERSION": "棋局状态已更新，已为你同步最新棋盘",
    "CELL_OCCUPIED": "这个格子已经有棋子了",
    "OUT_OF_BOUNDS": "落子位置超出棋盘范围",
    "INVALID_INDEX": "落子位置格式不正确",
    "INVALID_VERSION": "棋局版本号格式不正确",
    "INVALID_CODE": "房码必须是 6 位数字",
    "INVALID_BODY": "请求格式不正确",
    "BAD_TOKEN": "房间凭证无效或已失效，请重新加入",
    "BAD_ORIGIN": "跨源请求已被拒绝",
    "BAD_HOST": "请求地址不是本机局域网地址",
    "PAYLOAD_TOO_LARGE": "请求体超过 8 KB 上限",
    "RATE_LIMITED": "操作过于频繁，请稍后再试",
    "METHOD_NOT_ALLOWED": "不支持该请求方法",
    "NOT_FOUND": "未找到该接口或页面",
    "FORBIDDEN": "禁止访问该路径",
    "BAD_REQUEST": "请求格式错误",
    "URI_TOO_LONG": "请求地址过长",
    "INTERNAL": "服务器内部错误，请稍后重试",
}

HOST_LEAVE_REASON_LABELS = {
    "host_left": "房主离开",
    "host_timeout": "房主离线超时",
    "expired_unjoined": "创建后 5 分钟无人加入",
    "idle": "长时间无在线席位，自动回收",
}


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
class ApiError(Exception):
    """携带 HTTP 状态码 / 业务错误码 / 可选 state 的 API 异常（不携带任何秘密）。"""

    def __init__(
        self,
        status: int,
        code: str,
        message: Optional[str] = None,
        state: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        close: bool = False,
        log_reject: bool = True,
    ) -> None:
        super().__init__(code)
        self.status = int(status)
        self.code = code
        self.message = message or ERROR_MESSAGES.get(code, code)
        self.state = state
        self.headers = headers or {}
        self.close = close
        self.log_reject = log_reject


def is_private_ipv4(value: Any) -> bool:
    """仅认可 RFC1918 私网 IPv4（10/8、172.16/12、192.168/16）。"""
    try:
        addr = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return False
    if not isinstance(addr, ipaddress.IPv4Address):
        return False
    return any(addr in net for net in PRIVATE_NETWORKS)


def normalize_code(value: Any) -> str:
    """把房码规范成 6 位 ASCII 数字字符串；非法输入抛 INVALID_CODE(400)。"""
    if isinstance(value, bool):
        raise ApiError(400, "INVALID_CODE")
    if isinstance(value, int):
        if 0 <= value <= 999999:
            return "%06d" % value
        raise ApiError(400, "INVALID_CODE")
    if isinstance(value, str):
        text = value.strip()
        if CODE_RE.match(text):
            return text
    raise ApiError(400, "INVALID_CODE")


def sanitize_name(value: Any, default: str) -> str:
    """可选昵称：去控制字符/压缩空白/最多 16 字符，空则用默认昵称。"""
    if value is None:
        return default
    if not isinstance(value, str):
        raise ApiError(400, "INVALID_BODY", "name 必须是字符串")
    kept = []
    for ch in value:
        try:
            cat = unicodedata.category(ch)
        except TypeError:
            cat = "Cc"
        if cat and cat[0] == "C":
            continue
        kept.append(ch)
    cleaned = re.sub(r"\s+", " ", "".join(kept)).strip()
    if not cleaned:
        return default
    if len(cleaned) > MAX_NAME_CHARS:
        cleaned = cleaned[:MAX_NAME_CHARS].strip()
    return cleaned or default


def new_token() -> str:
    """192 bit 随机 token（secrets.token_urlsafe(24) -> 32 个 URL-safe 字符）。"""
    return secrets.token_urlsafe(24)


def line_at(board: List[int], idx: int, color: int) -> List[int]:
    """与 minigames/paw_bamboo_gomoku/game_core.mjs::lineAt 完全一致的连珠检测。

    横/竖/两条斜线任一方向连成 >=5 即胜（长连也算胜）；返回按棋子顺序排列的
    所有连珠格下标（含落子点 idx），无连珠返回 []。
    """
    r = idx // BOARD_SIZE
    c = idx % BOARD_SIZE
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        before = []
        after = []
        for k in range(1, BOARD_SIZE):
            y = r - dr * k
            x = c - dc * k
            if y < 0 or y > BOARD_SIZE - 1 or x < 0 or x > BOARD_SIZE - 1:
                break
            if board[y * BOARD_SIZE + x] != color:
                break
            before.append(y * BOARD_SIZE + x)
        for k in range(1, BOARD_SIZE):
            y = r + dr * k
            x = c + dc * k
            if y < 0 or y > BOARD_SIZE - 1 or x < 0 or x > BOARD_SIZE - 1:
                break
            if board[y * BOARD_SIZE + x] != color:
                break
            after.append(y * BOARD_SIZE + x)
        line = list(reversed(before)) + [idx] + after
        if len(line) >= 5:
            return line
    return []


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# 本机私网 IPv4 自动探测
# ---------------------------------------------------------------------------
def _udp_route_ip(target: str) -> Optional[str]:
    """UDP connect 只做本机路由表查询，不发送任何数据包。"""
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.2)
        sock.connect((target, 9))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


def _parse_inet_addresses(text: str) -> List[str]:
    found: List[str] = []
    for m in re.finditer(r"\binet\s+(?:addr:)?(\d{1,3}(?:\.\d{1,3}){3})", text):
        found.append(m.group(1))
    return found


def _interface_ipv4_addresses() -> List[str]:
    """读取系统网络配置（不读取其它文件、不访问外网），收集本机 IPv4。"""
    found: List[str] = []
    if os.name == "nt":
        commands = [["ipconfig"]]
    else:
        commands = [["ifconfig"], ["ip", "-4", "-o", "addr", "show"]]
    for cmd in commands:
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
                check=False,
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        raw = proc.stdout or b""
        if not raw:
            continue
        text = raw.decode("utf-8", "replace")
        parsed = _parse_inet_addresses(text)
        if not parsed and os.name == "nt":
            parsed = re.findall(r"(\d{1,3}(?:\.\d{1,3}){3})", text)
        for ip in parsed:
            found.append(ip)
        if found:
            break
    if not found:
        try:
            infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
            for info in infos:
                try:
                    found.append(str(info[4][0]))
                except (IndexError, TypeError):
                    continue
        except OSError:
            pass
    return found


def detect_lan_ipv4() -> Optional[str]:
    """返回首个探测到的本机私网 IPv4；探测不到返回 None（调用方回退 127.0.0.1）。"""
    candidates: List[str] = []
    for target in _UDP_PROBE_TARGETS:
        ip = _udp_route_ip(target)
        if ip:
            candidates.append(ip)
    candidates.extend(_interface_ipv4_addresses())
    seen = set()
    for ip in candidates:
        if ip in seen:
            continue
        seen.add(ip)
        if is_private_ipv4(ip):
            return ip
    return None


def resolve_bind_host(host_arg: Optional[str]) -> Tuple[str, bool, List[str]]:
    """解析 --host。返回 (bind_ip, is_lan_ip, warnings)。

    只允许：auto（自动私网 IPv4，探测不到回退 127.0.0.1）、127.0.0.1/localhost、
    或明确的 RFC1918 私网 IPv4；公网地址 / 0.0.0.0 通配 / IPv6 一律拒绝。
    """
    raw = (host_arg if host_arg is not None else DEFAULT_HOST).strip()
    lowered = raw.lower()
    if lowered in ("", "auto"):
        ip = detect_lan_ipv4()
        if ip:
            return ip, True, []
        return (
            "127.0.0.1",
            False,
            [
                "未探测到本机私网 IPv4 地址，已回退只绑定 127.0.0.1（仅本机可访问）。",
                "如需手机在同一 Wi-Fi 下加入，请用 --host <lan-ip> 明确指定本机局域网地址。",
            ],
        )
    if lowered in ("127.0.0.1", "localhost"):
        return "127.0.0.1", False, []
    if is_private_ipv4(raw):
        return raw, True, []
    safe = "".join(ch for ch in raw if 32 <= ord(ch) < 127)[:64]
    raise ValueError(
        "不接受公网/通配/IPv6 地址作为绑定地址：%r。仅允许 auto、127.0.0.1 或本机私网 IPv4"
        "（10.x.x.x / 172.16-31.x.x / 192.168.x.x）。" % (safe,)
    )


# ---------------------------------------------------------------------------
# 房间数据模型
# ---------------------------------------------------------------------------
class Seat:
    __slots__ = ("seat", "joined", "name", "token", "last_seen", "expire_at", "timed_out")

    def __init__(self, seat: int, name: str) -> None:
        self.seat = seat
        self.joined = False
        self.name = name
        self.token: Optional[str] = None
        self.last_seen = 0.0  # time.monotonic()
        self.expire_at = 0.0  # time.monotonic()，超过即视为断线
        self.timed_out = False  # 对局中因断线被判负后为 True，直到重新连接


class Room:
    def __init__(self, code: str, created_wall_ms: int, created_mono: float) -> None:
        self.code = code
        self.created_at_ms = created_wall_ms
        self.created_mono = created_mono
        self.ever_joined = False
        self.status = "waiting"  # waiting | playing | finished | closed
        self.closed_reason: Optional[str] = None
        self.closed_mono: Optional[float] = None
        self.closed_wall_ms: Optional[int] = None
        self.board: List[int] = [0] * TOTAL_CELLS
        self.current_color = 1
        self.starter_color = 1  # 当前/上一局先手颜色；重开按此取反轮换
        self.version = 0
        self.last_move_idx = -1
        self.winner: Optional[int] = None
        self.win_line: List[int] = []
        self.end_reason: Optional[str] = None
        self.moves_count = 0
        self.games_started = 0
        self.rematch_ready: set = set()
        self.seats: List[Seat] = [Seat(0, DEFAULT_NAME_HOST), Seat(1, DEFAULT_NAME_GUEST)]

    def seat_by_token(self, token: Optional[str]) -> Optional[Seat]:
        if not token or not isinstance(token, str):
            return None
        candidate = token.strip()
        if not candidate or len(candidate) > 128:
            return None
        matched: Optional[Seat] = None
        for s in self.seats:
            if s.joined and s.token and secrets.compare_digest(candidate, s.token):
                matched = s
        return matched

    def touch(self, seat: Seat, now_mono: float, ttl: float) -> None:
        seat.last_seen = now_mono
        seat.expire_at = now_mono + ttl
        seat.timed_out = False

    def reset_table(self, end_reason: Optional[str], current_color: int) -> None:
        """清空棋盘（等待新对手/新一局）。"""
        self.board = [0] * TOTAL_CELLS
        self.win_line = []
        self.winner = None
        self.last_move_idx = -1
        self.moves_count = 0
        self.end_reason = end_reason
        self.current_color = current_color
        self.rematch_ready.clear()

    def start_new_game(self, toggle_starter: bool) -> None:
        if toggle_starter:
            self.starter_color = 3 - self.starter_color
        self.reset_table(None, self.starter_color)
        self.status = "playing"
        self.games_started += 1
        self.version += 1


# ---------------------------------------------------------------------------
# 房间服务（内存状态 + 后台清理 + 限流）
# ---------------------------------------------------------------------------
class RoomService:
    def __init__(self, cfg: argparse.Namespace, static_root: Path) -> None:
        self.cfg = cfg
        self.static_root = static_root
        self.ROOMS: Dict[str, Room] = {}
        self.rate_buckets: Dict[Tuple[str, str], Tuple[float, int]] = {}
        self.lock = threading.RLock()
        self.bound_ip = "127.0.0.1"
        self.port = int(getattr(cfg, "port", DEFAULT_PORT) or 0)
        self.tombstone_ttl_s = TOMBSTONE_TTL_S
        self._stop_event = threading.Event()
        self._cleanup_thread: Optional[threading.Thread] = None
        self._log_lock = threading.Lock()
        self._log_count = 0
        self._log_limit = 2000  # 防止异常刷屏；正常使用远达不到

    # -- 日志（脱敏：不打印 token / 查询串 / 请求体 / 客户端 IP） ----------------
    def log(self, message: str) -> None:
        with self._log_lock:
            if self._log_count >= self._log_limit:
                return
            self._log_count += 1
            try:
                print("[paw-lan] " + message, flush=True)
            except Exception:
                pass

    # -- 限流 ------------------------------------------------------------------
    def check_rate_limit(self, ip: str, action: str, now_mono: float) -> Optional[float]:
        """固定窗口限流；返回 None 表示放行，否则返回建议重试等待秒数。"""
        limit = int(self.cfg.rate_limit)
        if limit <= 0:
            return None
        window = float(self.cfg.rate_window)
        key = (str(ip), action)
        with self.lock:
            started, count = self.rate_buckets.get(key, (0.0, 0))
            if started <= 0.0 or now_mono - started >= window:
                started, count = now_mono, 0
            if count >= limit:
                self.rate_buckets[key] = (started, count)
                return max(0.0, window - (now_mono - started))
            self.rate_buckets[key] = (started, count + 1)
        return None

    # -- 状态序列化（不含 token / IP / 任何会话秘密） ---------------------------
    def build_state(self, room: Room, now_mono: float) -> Dict[str, Any]:
        seats_payload = []
        for s in room.seats:
            if s.joined:
                ago_ms = max(0, int((now_mono - s.last_seen) * 1000.0))
                online = (
                    room.status != "closed"
                    and not s.timed_out
                    and (now_mono - s.last_seen) <= ONLINE_WINDOW_S
                )
                seats_payload.append(
                    {
                        "seat": s.seat,
                        "joined": True,
                        "name": s.name,
                        "online": bool(online),
                        "lastSeenAgoMs": ago_ms,
                    }
                )
            else:
                seats_payload.append(
                    {
                        "seat": s.seat,
                        "joined": False,
                        "name": s.name,
                        "online": False,
                        "lastSeenAgoMs": None,
                    }
                )
        return {
            "code": room.code,
            "gameId": GAME_ID,
            "status": room.status,
            "board": list(room.board),
            "currentColor": room.current_color,
            "version": room.version,
            "lastMoveIdx": room.last_move_idx,
            "winner": room.winner,
            "winLine": list(room.win_line),
            "endReason": room.end_reason,
            "seats": seats_payload,
            "rematch": {"ready": sorted(int(x) for x in room.rematch_ready)},
            "createdAt": room.created_at_ms,
            "hostSeat": 0,
            # 以下为契约允许的便捷派生字段
            "finished": room.status == "finished",
            "movesCount": room.moves_count,
        }

    # -- 房码 ------------------------------------------------------------------
    def _new_code(self) -> str:
        for _ in range(64):
            code = "%06d" % secrets.randbelow(1000000)
            if code not in self.ROOMS:
                return code
        raise RuntimeError("无法生成不冲突的 6 位房码")

    # -- 关闭/失效 --------------------------------------------------------------
    def _close_room(self, room: Room, reason: str, now_mono: float) -> None:
        if room.status == "closed":
            return
        room.status = "closed"
        room.closed_reason = reason
        room.closed_mono = now_mono
        room.closed_wall_ms = int(time.time() * 1000)
        room.rematch_ready.clear()
        label = HOST_LEAVE_REASON_LABELS.get(reason, reason)
        self.log("房间已关闭 code=%s（%s）" % (room.code, label))

    def _clear_guest(self, room: Room, now_mono: float, label: str) -> None:
        """嘉宾席位失效/离开：seat1 清空、回到 waiting、清盘。"""
        was_playing = room.status == "playing"
        guest = room.seats[1]
        guest.joined = False
        guest.token = None
        guest.name = DEFAULT_NAME_GUEST
        guest.timed_out = False
        guest.last_seen = 0.0
        guest.expire_at = 0.0
        room.status = "waiting"
        room.reset_table("abandoned" if was_playing else None, room.starter_color)
        room.version += 1
        self.log("来宾席位已清空 code=%s（%s），房间回到等待状态" % (room.code, label))

    def _expire_room(self, room: Room, now_mono: float) -> None:
        """对一个活跃房间执行一次时间相关回收（后台线程与请求路径共用）。"""
        if room.status == "closed":
            return
        # 1) 创建后 join_ttl（默认 5 分钟）内无人加入 -> 过期失效
        if not room.ever_joined and (now_mono - room.created_mono) > float(self.cfg.join_ttl):
            self._close_room(room, "expired_unjoined", now_mono)
            return
        # 2) 无任何在线席位超过 room-idle-ttl -> 关闭回收
        joined_seats = [s for s in room.seats if s.joined]
        newest_seen = max([s.last_seen for s in joined_seats] or [room.created_mono])
        if (now_mono - newest_seen) > float(self.cfg.room_idle_ttl):
            self._close_room(room, "idle", now_mono)
            return
        # 3) 席位断线超时
        ttl = float(self.cfg.disconnect_ttl)
        if room.status == "waiting":
            for s in room.seats:
                if not s.joined:
                    continue
                if now_mono > s.expire_at:
                    if s.seat == 0:
                        self._close_room(room, "host_timeout", now_mono)
                    else:
                        self._clear_guest(room, now_mono, "等待中离线超时")
                    break
        elif room.status == "playing":
            stale = [s for s in room.seats if s.joined and now_mono > s.expire_at]
            if stale:
                # 取“最早掉线”的席位判负；另一席位留待下一轮按已终局规则处理
                victim = min(stale, key=lambda s: (s.last_seen, s.seat))
                room.status = "finished"
                room.winner = 3 - (victim.seat + 1)
                room.win_line = []
                room.end_reason = "disconnect"
                room.rematch_ready.clear()
                room.version += 1
                victim.timed_out = True
                # 给掉线席位额外一个 disconnect-ttl 的重连宽限，再按终局规则清席/关房
                victim.expire_at = now_mono + ttl
                self.log(
                    "对局因座位 %d 断线超时结束 code=%s：winner=%d endReason=disconnect"
                    % (victim.seat, room.code, room.winner)
                )
        elif room.status == "finished":
            for s in room.seats:
                if not s.joined:
                    continue
                if now_mono > s.expire_at:
                    if s.seat == 0:
                        self._close_room(room, "host_timeout", now_mono)
                    else:
                        self._clear_guest(room, now_mono, "终局后离线超时")
                    break

    def _cleanup_loop(self) -> None:
        interval = float(self.cfg.cleanup_interval)
        while not self._stop_event.wait(interval):
            try:
                self.cleanup_once()
            except Exception as exc:  # noqa: BLE001 - 清理线程不允许因单次异常退出
                self.log("清理线程异常：%s" % type(exc).__name__)

    def cleanup_once(self, now_mono: Optional[float] = None) -> None:
        now = time.monotonic() if now_mono is None else float(now_mono)
        with self.lock:
            for code, room in list(self.ROOMS.items()):
                if room.status == "closed":
                    closed_at = room.closed_mono if room.closed_mono is not None else 0.0
                    if now - closed_at > self.tombstone_ttl_s:
                        self.ROOMS.pop(code, None)
                    continue
                self._expire_room(room, now)
            window = float(self.cfg.rate_window)
            for key in list(self.rate_buckets.keys()):
                started, _count = self.rate_buckets[key]
                if now - started >= window:
                    self.rate_buckets.pop(key, None)

    def start(self) -> None:
        self._stop_event.clear()
        self._cleanup_thread = threading.Thread(
            target=self._cleanup_loop, name="paw-lan-cleanup", daemon=True
        )
        self._cleanup_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._cleanup_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)
        self._cleanup_thread = None

    # -- 业务 API（全部在锁内完成，任一失败不修改棋局状态） ----------------------
    def api_lan(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "protocol": PROTOCOL,
            "gameId": GAME_ID,
            "port": int(self.port),
            "ips": [self.bound_ip],
        }

    def create_room(self, name: Any) -> Dict[str, Any]:
        now_mono = time.monotonic()
        with self.lock:
            host_name = sanitize_name(name, DEFAULT_NAME_HOST)
            code = self._new_code()
            room = Room(code, int(time.time() * 1000), now_mono)
            host = room.seats[0]
            host.joined = True
            host.name = host_name
            token = new_token()
            host.token = token
            room.touch(host, now_mono, float(self.cfg.disconnect_ttl))
            self.ROOMS[code] = room
            self.log("房间已创建 code=%s（等待对手加入；5 分钟内无人加入将过期）" % code)
            return {
                "ok": True,
                "code": code,
                "token": token,
                "seat": 0,
                "state": self.build_state(room, now_mono),
            }

    def join_room(self, raw_code: Any, name: Any) -> Dict[str, Any]:
        code = normalize_code(raw_code)
        now_mono = time.monotonic()
        with self.lock:
            room = self.ROOMS.get(code)
            if room is None:
                raise ApiError(404, "ROOM_NOT_FOUND")
            self._expire_room(room, now_mono)
            if room.status == "closed":
                if room.closed_reason == "expired_unjoined":
                    raise ApiError(409, "ROOM_EXPIRED")
                raise ApiError(409, "ROOM_CLOSED")
            guest = room.seats[1]
            if guest.joined:
                raise ApiError(409, "ROOM_FULL")
            guest_name = sanitize_name(name, DEFAULT_NAME_GUEST)
            token = new_token()
            guest.joined = True
            guest.name = guest_name
            guest.token = token
            guest.timed_out = False
            room.touch(guest, now_mono, float(self.cfg.disconnect_ttl))
            room.ever_joined = True
            # 双方入座即开始新一局（首局黑先；若此前已有对局则先手轮换）
            room.start_new_game(toggle_starter=(room.games_started > 0))
            self.log("来宾已加入 code=%s（seat=1）；对局开始，currentColor=%d" % (code, room.current_color))
            return {
                "ok": True,
                "code": room.code,
                "token": token,
                "seat": 1,
                "state": self.build_state(room, now_mono),
            }

    def _authorize(
        self, code: str, token: Optional[str], now_mono: float
    ) -> Tuple[Room, Seat]:
        """校验房码 + token；返回 (room, seat)。关闭房间用合法 token 访问抛 ROOM_CLOSED。"""
        room = self.ROOMS.get(code)
        if room is None:
            raise ApiError(404, "ROOM_NOT_FOUND")
        self._expire_room(room, now_mono)
        seat = room.seat_by_token(token)
        if seat is None:
            raise ApiError(401, "BAD_TOKEN")
        if room.status == "closed":
            raise ApiError(409, "ROOM_CLOSED", state=self.build_state(room, now_mono))
        room.touch(seat, now_mono, float(self.cfg.disconnect_ttl))
        return room, seat

    def get_state(self, raw_code: Any, token: Optional[str]) -> Dict[str, Any]:
        code = normalize_code(raw_code)
        now_mono = time.monotonic()
        with self.lock:
            room, _seat = self._authorize(code, token, now_mono)
            return {"ok": True, "state": self.build_state(room, now_mono)}

    def apply_move(self, body: Dict[str, Any], token: Optional[str]) -> Dict[str, Any]:
        code = normalize_code(body.get("code"))
        idx = body.get("idx")
        version = body.get("version")
        now_mono = time.monotonic()
        with self.lock:
            room, seat = self._authorize(code, token, now_mono)

            def err_state() -> Dict[str, Any]:
                return self.build_state(room, now_mono)

            # 1) 双方已入座（对局已开始）
            if not (room.seats[0].joined and room.seats[1].joined):
                raise ApiError(409, "ROOM_NOT_READY", state=err_state())
            # 2) 未终局 & 状态 playing
            if room.status == "finished":
                raise ApiError(409, "GAME_OVER", state=err_state())
            if room.status != "playing":
                raise ApiError(409, "ROOM_NOT_READY", state=err_state())
            # 3) 当前轮到该席位（seat0=颜色1，seat1=颜色2）
            my_color = seat.seat + 1
            if room.current_color != my_color:
                raise ApiError(409, "NOT_YOUR_TURN", state=err_state())
            # 4) 版本号校验（重复提交/过期版本在这里幂等拒绝）
            if isinstance(version, bool) or not isinstance(version, int) or version < 0:
                raise ApiError(400, "INVALID_VERSION", state=err_state())
            if version != room.version:
                raise ApiError(409, "STALE_VERSION", state=err_state())
            # 5) 落子坐标校验
            if isinstance(idx, bool) or not isinstance(idx, int):
                raise ApiError(400, "INVALID_INDEX", state=err_state())
            if idx < 0 or idx >= TOTAL_CELLS:
                raise ApiError(400, "OUT_OF_BOUNDS", state=err_state())
            # 6) 格子必须为空
            if room.board[idx] != 0:
                raise ApiError(409, "CELL_OCCUPIED", state=err_state())

            # ---- 以上校验全部通过后才修改状态 ----
            room.board[idx] = my_color
            room.moves_count += 1
            room.last_move_idx = idx
            line = line_at(room.board, idx, my_color)
            room.win_line = line
            if line:
                room.status = "finished"
                room.winner = my_color
                room.end_reason = "win"
            elif room.moves_count == TOTAL_CELLS:
                room.status = "finished"
                room.winner = 0
                room.end_reason = "draw"
                room.win_line = []
            else:
                room.current_color = 3 - my_color
            room.version += 1
            room.rematch_ready.clear()
            return {"ok": True, "state": self.build_state(room, now_mono)}

    def request_rematch(self, body: Dict[str, Any], token: Optional[str]) -> Dict[str, Any]:
        code = normalize_code(body.get("code"))
        now_mono = time.monotonic()
        with self.lock:
            room, seat = self._authorize(code, token, now_mono)

            def err_state() -> Dict[str, Any]:
                return self.build_state(room, now_mono)

            if room.status == "waiting":
                raise ApiError(409, "ROOM_NOT_READY", state=err_state())
            if room.status != "finished":
                raise ApiError(409, "GAME_NOT_OVER", state=err_state())
            if not (room.seats[0].joined and room.seats[1].joined):
                raise ApiError(409, "ROOM_NOT_READY", state=err_state())
            if seat.seat in room.rematch_ready:
                # 幂等：已记录 ready，不重复改状态
                return {"ok": True, "state": err_state()}
            room.rematch_ready.add(seat.seat)
            if room.rematch_ready >= {0, 1}:
                # 双方都 ready：清盘重开，先手按上一局起始色取反（黑先 -> 白先 -> 黑先）
                room.start_new_game(toggle_starter=True)
                self.log(
                    "双方确认再来一局 code=%s：新一局 currentColor=%d version=%d"
                    % (room.code, room.current_color, room.version)
                )
            return {"ok": True, "state": self.build_state(room, now_mono)}

    def leave_room(self, body: Dict[str, Any], token: Optional[str]) -> Dict[str, Any]:
        code = normalize_code(body.get("code"))
        now_mono = time.monotonic()
        with self.lock:
            room, seat = self._authorize(code, token, now_mono)
            if seat.seat == 0:
                self._close_room(room, "host_left", now_mono)
                return {"ok": True}
            self._clear_guest(room, now_mono, "来宾主动离开")
            return {"ok": True, "state": self.build_state(room, now_mono)}


# ---------------------------------------------------------------------------
# HTTP 服务
# ---------------------------------------------------------------------------
class LanHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, server_address, handler_cls, service: RoomService) -> None:
        self.service = service
        self.bound_ip = server_address[0]
        super().__init__(server_address, handler_cls)

    def handle_error(self, request, client_address) -> None:  # noqa: D401 - 脱敏
        exc = sys.exc_info()[1]
        name = type(exc).__name__ if exc is not None else "Unknown"
        self.service.log("请求处理异常：%s" % name)

    # 屏蔽默认 stderr 请求日志（避免打印 URL / 查询串 / 客户端地址）
    def log_message(self, format, *args) -> None:  # noqa: A002
        return


class RoomRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "PawLanRoom/1.0"
    sys_version = ""
    timeout = 15

    # -- 日志：完全静默 BaseHTTPRequestHandler 默认访问日志 ----------------------
    def log_message(self, format, *args) -> None:  # noqa: A002
        return

    def log_error(self, format, *args) -> None:  # noqa: A002
        return

    def version_string(self) -> str:
        return self.server_version

    # -- 统一错误出口（BaseHTTPRequestHandler 对畸形请求/414/431/505 等也会走到这里） --
    def send_error(self, code, message=None, explain=None) -> None:
        self.close_connection = True
        # 请求行畸形时 BaseHTTPRequestHandler 会停留在 HTTP/0.9 语义（不输出状态行/响应头）；
        # 这里强制按 HTTP/1.1 输出 JSON 错误，便于客户端识别状态码且绝不输出 HTML/堆栈。
        try:
            self.request_version = "HTTP/1.1"
        except Exception:
            pass
        status = int(code)
        mapping = {
            400: "BAD_REQUEST",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            408: "BAD_REQUEST",
            413: "PAYLOAD_TOO_LARGE",
            414: "URI_TOO_LONG",
            431: "BAD_REQUEST",
            501: "METHOD_NOT_ALLOWED",
            505: "BAD_REQUEST",
        }
        err = mapping.get(status, "BAD_REQUEST" if status < 500 else "INTERNAL")
        try:
            self._send_json(
                status,
                {"ok": False, "error": err, "message": ERROR_MESSAGES.get(err, "请求格式错误")},
                close=True,
            )
        except Exception:
            pass

    # -- 响应工具 ---------------------------------------------------------------
    def _common_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        )

    def _send_json(
        self,
        status: int,
        payload: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
        close: bool = False,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._common_headers()
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                self.close_connection = True

    def _send_redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self._common_headers()
        self.end_headers()

    # -- 同源校验 ---------------------------------------------------------------
    def _allowed_authorities(self) -> set:
        port = int(self.server.server_port)
        hosts = {str(self.server.bound_ip), "127.0.0.1", "localhost"}
        out = set()
        for h in hosts:
            out.add(("%s:%d" % (h, port)).lower())
            if port == 80:
                out.add(h.lower())
        return out

    def _check_same_origin(self, endpoint: str) -> None:
        allowed = self._allowed_authorities()
        host = (self.headers.get("Host") or "").strip().lower()
        if not host or host not in allowed:
            raise ApiError(403, "BAD_HOST")
        origin = self.headers.get("Origin")
        if origin is not None:
            origin_l = origin.strip().lower()
            allowed_origins = {"http://" + a for a in allowed}
            if origin_l not in allowed_origins:
                raise ApiError(403, "BAD_ORIGIN")
        fetch_site = self.headers.get("Sec-Fetch-Site")
        if fetch_site is not None and fetch_site.strip().lower() not in ("same-origin", "none"):
            raise ApiError(403, "BAD_ORIGIN")

    # -- 请求体读取（上限 8 KB） -------------------------------------------------
    def _drain(self, count: int) -> None:
        remaining = min(int(count), MAX_DRAIN_BYTES)
        try:
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
        except (OSError, ValueError):
            pass

    def _read_json_body(self, allow_empty: bool) -> Dict[str, Any]:
        if self.headers.get("Transfer-Encoding"):
            raise ApiError(400, "INVALID_BODY", "不支持分块传输的请求体", close=True)
        content_length_raw = self.headers.get("Content-Length")
        if content_length_raw is None:
            if allow_empty:
                return {}
            raise ApiError(400, "INVALID_BODY", "缺少请求体")
        try:
            content_length = int(str(content_length_raw).strip())
        except (TypeError, ValueError):
            raise ApiError(400, "INVALID_BODY", "Content-Length 非法", close=True)
        if content_length < 0:
            raise ApiError(400, "INVALID_BODY", "Content-Length 非法", close=True)
        if content_length > MAX_BODY_BYTES:
            self._drain(content_length)
            raise ApiError(
                413, "PAYLOAD_TOO_LARGE", close=True
            )
        raw = b""
        if content_length:
            try:
                raw = self.rfile.read(content_length)
            except (socket.timeout, OSError):
                raise ApiError(400, "INVALID_BODY", close=True)
            if len(raw) != content_length:
                raise ApiError(400, "INVALID_BODY", "请求体不完整", close=True)
        if not raw:
            if allow_empty:
                return {}
            raise ApiError(400, "INVALID_BODY", "请求体为空")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise ApiError(400, "INVALID_BODY", "请求体不是有效的 JSON")
        if not isinstance(data, dict):
            raise ApiError(400, "INVALID_BODY", "请求体必须是 JSON 对象")
        return data

    def _token_header(self) -> Optional[str]:
        value = self.headers.get("X-Room-Token")
        if value is None:
            return None
        return value.strip()

    # -- 路由 -------------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch("HEAD")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._dispatch("OPTIONS")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def do_PATCH(self) -> None:  # noqa: N802
        self._dispatch("PATCH")

    def _route_label(self, method: str, path: str) -> str:
        clean = path.rstrip("/") or "/"
        table = {
            ("GET", "/api/lan"): "GET /api/lan",
            ("POST", "/api/room/create"): "POST /api/room/create",
            ("POST", "/api/room/join"): "POST /api/room/join",
            ("GET", "/api/room/state"): "GET /api/room/state",
            ("POST", "/api/room/move"): "POST /api/room/move",
            ("POST", "/api/room/rematch"): "POST /api/room/rematch",
            ("POST", "/api/room/leave"): "POST /api/room/leave",
        }
        label = table.get((method, clean))
        if label:
            return label
        if clean.startswith("/api/"):
            return "%s /api/*" % method
        return "%s 静态资源" % method

    def _dispatch(self, method: str) -> None:
        endpoint = "%s 未知" % method
        is_api = False
        log_reject = True
        try:
            try:
                parsed = urlsplit(self.path)
            except ValueError:
                raise ApiError(400, "BAD_REQUEST", close=True)
            raw_path = parsed.path or "/"
            is_api = raw_path == "/api" or raw_path.startswith("/api/")
            endpoint = self._route_label(method, raw_path)
            if is_api:
                self._handle_api(method, parsed, raw_path)
            else:
                log_reject = False
                self._handle_static(method, parsed, raw_path)
        except ApiError as err:
            if err.log_reject and log_reject:
                self.server.service.log("[拒绝] %s -> HTTP %d %s" % (endpoint, err.status, err.code))
            payload: Dict[str, Any] = {"ok": False, "error": err.code, "message": err.message}
            if err.state is not None:
                payload["state"] = err.state
            try:
                self._send_json(err.status, payload, err.headers, close=err.close or err.status in (400, 405, 413))
            except Exception:
                pass
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001 - 绝不把异常细节/请求内容打给客户端或日志
            self.server.service.log("[异常] %s：%s" % (endpoint, type(exc).__name__))
            try:
                self._send_json(
                    500,
                    {"ok": False, "error": "INTERNAL", "message": ERROR_MESSAGES["INTERNAL"]},
                    close=True,
                )
            except Exception:
                pass

    def _handle_api(self, method: str, parsed, raw_path: str) -> None:
        path = raw_path.rstrip("/") or "/"
        self._check_same_origin(path)
        service: RoomService = self.server.service
        token = self._token_header()

        if path == "/api/lan":
            if method != "GET":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "GET"})
            self._send_json(200, service.api_lan())
            return

        if path == "/api/room/create":
            if method != "POST":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "POST"})
            retry = self._rate_limit_guard("create")
            if retry is not None:
                raise ApiError(429, "RATE_LIMITED", headers={"Retry-After": str(retry)})
            body = self._read_json_body(allow_empty=True)
            payload = service.create_room(body.get("name"))
            self._send_json(200, payload)
            return

        if path == "/api/room/join":
            if method != "POST":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "POST"})
            retry = self._rate_limit_guard("join")
            if retry is not None:
                raise ApiError(429, "RATE_LIMITED", headers={"Retry-After": str(retry)})
            body = self._read_json_body(allow_empty=False)
            payload = service.join_room(body.get("code"), body.get("name"))
            self._send_json(200, payload)
            return

        if path == "/api/room/state":
            if method != "GET":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "GET"})
            query = parse_qs(parsed.query, keep_blank_values=True)
            code_values = query.get("code") or []
            payload = service.get_state(code_values[0] if code_values else None, token)
            self._send_json(200, payload)
            return

        if path == "/api/room/move":
            if method != "POST":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "POST"})
            body = self._read_json_body(allow_empty=False)
            payload = service.apply_move(body, token)
            self._send_json(200, payload)
            return

        if path == "/api/room/rematch":
            if method != "POST":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "POST"})
            body = self._read_json_body(allow_empty=False)
            payload = service.request_rematch(body, token)
            self._send_json(200, payload)
            return

        if path == "/api/room/leave":
            if method != "POST":
                raise ApiError(405, "METHOD_NOT_ALLOWED", headers={"Allow": "POST"})
            body = self._read_json_body(allow_empty=False)
            payload = service.leave_room(body, token)
            self._send_json(200, payload)
            return

        raise ApiError(404, "NOT_FOUND")

    def _rate_limit_guard(self, action: str) -> Optional[int]:
        try:
            client_ip = str(self.client_address[0]) if self.client_address else "unknown"
        except Exception:
            client_ip = "unknown"
        retry_after = self.server.service.check_rate_limit(client_ip, action, time.monotonic())
        if retry_after is None:
            return None
        return max(1, int(math.ceil(retry_after)))

    # -- 静态文件 ---------------------------------------------------------------
    def _handle_static(self, method: str, parsed, raw_path: str) -> None:
        if method not in ("GET", "HEAD"):
            raise ApiError(
                405, "METHOD_NOT_ALLOWED", headers={"Allow": "GET, HEAD"}, log_reject=False
            )
        if "\x00" in raw_path:
            raise ApiError(400, "BAD_REQUEST", log_reject=False)
        try:
            decoded = unquote(raw_path, encoding="utf-8", errors="strict")
        except UnicodeDecodeError:
            raise ApiError(400, "BAD_REQUEST", log_reject=False)
        if "\x00" in decoded or "\\" in decoded:
            raise ApiError(400, "BAD_REQUEST", log_reject=False)
        if decoded == "/":
            self._send_redirect("/lan_room/index.html")
            return
        if decoded == "/lan_room":
            self._send_redirect("/lan_room/")
            return
        if not decoded.startswith("/lan_room/"):
            raise ApiError(404, "NOT_FOUND", "页面不存在", log_reject=False)
        # 拆成路径段并直接拒绝 . / ..（同时包含 URL 编码解码后的 ..）
        rel = decoded[len("/lan_room/"):]
        segments = rel.split("/")
        if any(seg in (".", "..") for seg in segments):
            raise ApiError(403, "FORBIDDEN", "禁止访问该路径", log_reject=False)
        static_root: Path = self.server.service.static_root
        try:
            root_resolved = static_root.resolve()
            if not root_resolved.is_dir():
                raise ApiError(404, "NOT_FOUND", "页面不存在", log_reject=False)
            target = root_resolved / rel
            resolved = target.resolve(strict=False)
            # 符号链接逃逸 / .. 逃逸：resolve 后必须仍位于 <root>/lan_room 内
            if not _is_within(resolved, root_resolved):
                raise ApiError(403, "FORBIDDEN", "禁止访问该路径", log_reject=False)
            if resolved.is_dir():
                if (rel == "" or rel.endswith("/")) and (resolved / "index.html").is_file():
                    resolved = (resolved / "index.html").resolve()
                    if not _is_within(resolved, root_resolved):
                        raise ApiError(403, "FORBIDDEN", "禁止访问该路径", log_reject=False)
                else:
                    raise ApiError(404, "NOT_FOUND", "页面不存在", log_reject=False)
            if not resolved.is_file():
                raise ApiError(404, "NOT_FOUND", "页面不存在", log_reject=False)
            data = resolved.read_bytes()
        except ApiError:
            raise
        except (OSError, RuntimeError, ValueError):
            # 超长路径（ENAMETOOLONG）、非法文件名、竞态删除等一律按 404 处理，不暴露 500
            raise ApiError(404, "NOT_FOUND", "页面不存在", log_reject=False)
        suffix = resolved.suffix.lower()
        content_type = STATIC_MIME.get(suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        )
        self.end_headers()
        if method != "HEAD":
            try:
                self.wfile.write(data)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                self.close_connection = True


# ---------------------------------------------------------------------------
# CLI / 启动
# ---------------------------------------------------------------------------
DEFAULT_ROOT = str(Path(__file__).resolve().parent.parent)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="room_server.py",
        description="喵爪同桌 · 同 Wi-Fi 双人五子棋局域网房间服务（Python 标准库，零第三方依赖）",
        epilog=(
            "示例：python3 room_server.py --host auto --port 8977\n"
            "安全提醒：仅限同一可信 Wi-Fi 的公开棋盘；默认不监听，需显式运行本脚本；"
            "不修改防火墙、不做 UPnP、不访问外网。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help="监听端口（默认 8977；被占用时自动顺延尝试 8978–8985；0 表示由系统分配临时端口，测试用）",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="绑定地址：auto（默认，自动探测私网 IPv4，探测不到回退 127.0.0.1）/ 127.0.0.1 / <lan-ip>（私网 IPv4）；不接受公网地址",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="静态文件根目录（默认 lan_room/ 的父目录；只服务其中 lan_room/ 下的静态文件与 /api）",
    )
    parser.add_argument(
        "--disconnect-ttl",
        type=float,
        default=DEFAULT_DISCONNECT_TTL,
        help="席位断线超时秒数（默认 120；对局中一方超时判对方胜，endReason=disconnect）",
    )
    parser.add_argument(
        "--room-idle-ttl",
        type=float,
        default=DEFAULT_ROOM_IDLE_TTL,
        help="房间无任何在线席位并超过该秒数后关闭回收（默认 1800）",
    )
    parser.add_argument(
        "--join-ttl",
        type=float,
        default=DEFAULT_JOIN_TTL,
        help="创建后等待对手加入的最长秒数（默认 300，即 5 分钟；超时后加入返回 ROOM_EXPIRED）",
    )
    parser.add_argument(
        "--rate-limit",
        type=int,
        default=DEFAULT_RATE_LIMIT,
        help="每个 IP 在限流窗口内允许的 create/join 次数（默认 30；0 表示关闭，仅测试用）",
    )
    parser.add_argument(
        "--rate-window",
        type=float,
        default=DEFAULT_RATE_WINDOW,
        help="限流窗口秒数（默认 60）",
    )
    parser.add_argument(
        "--cleanup-interval",
        type=float,
        default=DEFAULT_CLEANUP_INTERVAL,
        help="后台清理线程扫描间隔秒数（默认 0.25）",
    )
    return parser


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (0 <= args.port <= 65535):
        parser.error("--port 必须在 0–65535 之间")
    if args.disconnect_ttl <= 0:
        parser.error("--disconnect-ttl 必须大于 0")
    if args.room_idle_ttl <= 0:
        parser.error("--room-idle-ttl 必须大于 0")
    if args.join_ttl <= 0:
        parser.error("--join-ttl 必须大于 0")
    if args.rate_limit < 0:
        parser.error("--rate-limit 不能为负数")
    if args.rate_window <= 0:
        parser.error("--rate-window 必须大于 0")
    if args.cleanup_interval < 0.02:
        parser.error("--cleanup-interval 不能小于 0.02 秒")
    return args


def bind_server(
    service: RoomService, bind_ip: str, preferred_port: int
) -> Tuple[LanHTTPServer, int, List[int]]:
    """尝试绑定 preferred_port；被占用时顺延最多 PORT_FALLBACK_SPAN 个端口。"""
    if preferred_port == 0:
        candidates = [0]
    else:
        last = min(65535, preferred_port + PORT_FALLBACK_SPAN)
        candidates = list(range(preferred_port, last + 1))
    last_error: Optional[OSError] = None
    for port in candidates:
        try:
            httpd = LanHTTPServer((bind_ip, port), RoomRequestHandler, service)
        except OSError as exc:
            last_error = exc
            continue
        return httpd, int(httpd.server_port), candidates
    raise OSError(
        "无法绑定 %s 的候选端口 %s：%s"
        % (bind_ip, candidates, last_error if last_error is not None else "未知错误")
    )


def build_banner(
    bind_ip: str,
    port: int,
    url: str,
    is_lan: bool,
    fallback_from: Optional[int],
    static_root: Path,
) -> str:
    lines = ["=" * 64]
    lines.append("🐾 喵爪同桌 · 同 Wi-Fi 双人五子棋（竹庭五子棋 9×9）")
    lines.append("-" * 64)
    lines.append("页面地址   : %s" % url)
    if is_lan:
        lines.append("手机加入   : 手机连接与电脑相同的 Wi-Fi → 浏览器打开上面地址")
        lines.append("             或由房主开房后，在手机输入 6 位房码加入（无需扫码）")
    else:
        lines.append("手机加入   : 当前只绑定了本机回环地址，手机暂时无法访问；")
        lines.append("             请在同一 Wi-Fi 下用 --host auto 或 --host <lan-ip> 重启")
    lines.append("房主操作   : 电脑打开上面地址 → 点「开一间房」→ 把 6 位房码告诉对方")
    lines.append("             对方输入房码加入后，房主执黑先手，双方轮流落子实时同步")
    lines.append("对局规则   : 9×9 棋盘；横/竖/斜连成 ≥5 子即胜（长连也算胜）；下满 81 格平局")
    lines.append("再来一局   : 终局后双方都点「再来一局」即重开，先手互换（黑先→白先→黑先…）")
    lines.append("停止服务   : 在此终端按 Ctrl+C（或关闭终端窗口）即可停止并释放端口")
    lines.append("安全提醒   : 仅限同一可信 Wi-Fi 的公开棋盘；不含聊天与隐私数据；")
    lines.append("             明文 HTTP，请勿在公共 Wi-Fi / 不可信网络开放本服务；")
    lines.append("             房主离开或关闭页面即结束房间；请勿修改系统防火墙或做端口映射。")
    if fallback_from is not None and fallback_from != port:
        lines.append("端口提示   : 端口 %d 已被占用，已自动顺延使用 %d。" % (fallback_from, port))
    lines.append("静态目录   : %s" % static_root)
    lines.append("=" * 64)
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    script_dir = Path(__file__).resolve().parent
    root_arg = args.root if args.root else str(script_dir.parent)
    root_path = Path(root_arg).expanduser().resolve()
    static_root = (root_path / "lan_room").resolve()

    try:
        bind_ip, is_lan, warnings = resolve_bind_host(args.host)
    except ValueError as exc:
        print("[错误] %s" % exc, file=sys.stderr, flush=True)
        return 2

    service = RoomService(args, static_root)
    service.bound_ip = bind_ip
    try:
        httpd, actual_port, candidates = bind_server(service, bind_ip, int(args.port))
    except OSError as exc:
        print("[错误] %s" % exc, file=sys.stderr, flush=True)
        return 1

    service.port = actual_port
    service.bound_ip = bind_ip
    scheme_host = bind_ip
    url = "http://%s:%d/lan_room/index.html" % (scheme_host, actual_port)
    fallback_from = int(args.port) if int(args.port) not in (0, actual_port) else None

    service.log(build_banner(bind_ip, actual_port, url, is_lan, fallback_from, static_root))
    for warning in warnings:
        service.log("[提示] " + warning)
    if args.host.strip().lower() == "127.0.0.1":
        service.log("[提示] 已按 --host 127.0.0.1 仅绑定本机回环地址，仅本机浏览器可访问。")
    if not static_root.is_dir():
        service.log("[提示] 静态目录 %s 不存在：API 正常，但页面会 404（请检查 --root）。" % static_root)
    elif not (static_root / "index.html").is_file():
        service.log("[提示] 未找到 %s/index.html：API 正常，前端页面文件可能尚未就绪。" % static_root)

    stop_requested = threading.Event()

    def _request_stop(signum, frame) -> None:  # noqa: ARG001
        if stop_requested.is_set():
            return
        stop_requested.set()
        try:
            threading.Thread(target=httpd.shutdown, name="paw-lan-shutdown", daemon=True).start()
        except Exception:
            pass

    installed = []
    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is None:
            continue
        try:
            installed.append((sig, signal.signal(sig, _request_stop)))
        except (ValueError, OSError):
            continue

    service.start()
    try:
        httpd.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        try:
            httpd.server_close()
        except Exception:
            pass
        service.log("服务已停止，端口 %d 已释放。感谢使用喵爪同桌，下次再会～" % actual_port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
