#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_r3_release.py
PawAuto R3 / v1.7.0 发行物只读验证器（不修改任何产品文件；不触碰锁定考卷）。

覆盖：
  1. 源 registry（默认期望 20 款，含 paw_twentyfour / paw_pixel_nonogram）与全部入口资产；
     lan_room/ 运行时核心文件（index.html / lan_client.mjs / room_server.py / assets / README / 启动器）。
  2. H5：20/20 小游戏目录+入口+封面+贴纸；lan_room/ 运行时（无 tests/__pycache__）；
     顶层 局域网同桌房间启动器 .sh/.command/.bat（可执行、无硬编码 IP）；
     首页与游戏页 LAN 入口、使用说明 txt 的 20 款与局域网同桌说明。
  3. 微信小程序：执行 verify_wechat_miniprogram.py 并要求 PASS；静态核对 catalog=11、registry=20、
     H5-only=9（含 paw_twentyfour）、11 条原生路由四件套齐全、提示动态绑定、无死链；
     并在 /tmp 副本注入悬空 wxRoute 做反例（应 FAIL）。
  4. 双端绿色包：manifest minigame_ids=20 与 registry 一致；双 zip <=30MB、SHA256 与 manifest/SHA256SUMS 一致；
     zip 内 20 个 paw_* 目录（index.html + game_core.mjs）、registry=20、web/lan_room/ 运行时齐备，
     无 tests/__pycache__；Mac/Win 说明含局域网同桌与 Python 3 提示。
  5. 可选 --with-ci：串联 scripts/verify_collab_ci.py 并要求 COLLAB_CI_VERDICT: PASS。

用法（推荐在最终重编后执行）：
  python3 scripts/verify_r3_release.py --with-ci \
      --output-json ../mailbox/reports/paw/build/PAW-R3-REL/r3_release_verification.json
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _find_workspace(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "mailbox").is_dir() and (p / "paw_companion").exists():
            return p
    return start.parents[1]


WORKSPACE = _find_workspace(REPO)
REPORT_DIR = WORKSPACE / "mailbox" / "reports" / "paw" / "build" / "PAW-R3-REL"

EXPECTED_REGISTRY_GAMES_DEFAULT = 20
EXPECTED_NATIVE_GAME_COUNT = 11
WX_NATIVE_GAME_IDS = (
    "paw_northeast_hongshi",
    "paw_sichuan_mahjong",
    "paw_shanxi_koudian",
    "paw_daily_puzzle",
    "paw_reversi",
    "paw_solitaire",
    "paw_color_cards",
    "paw_shell_post",
    "paw_cloud_hop",
    "paw_garden_tea",
    "paw_pastry_link",
)
WX_NATIVE_ROUTES = frozenset({
    "subpackages/board_mahjong/pages/hongshi/index",
    "subpackages/board_mahjong/pages/sichuan/index",
    "subpackages/board_mahjong/pages/shanxi/index",
    "subpackages/board_mahjong/pages/daily_puzzle/index",
    "subpackages/board_mahjong/pages/reversi/index",
    "subpackages/board_mahjong/pages/solitaire/index",
    "subpackages/board_mahjong/pages/color_cards/index",
    "subpackages/cozy_island/pages/shell_post/index",
    "subpackages/cozy_island/pages/cloud_hop/index",
    "subpackages/cozy_island/pages/garden_tea/index",
    "subpackages/cozy_island/pages/pastry_link/index",
})
EXPECTED_DECLARED_PAGES = 17
EXPECTED_NEW_GAMES = ("paw_twentyfour", "paw_pixel_nonogram")
LAN_CORE_FILES = ("index.html", "lan_client.mjs", "lan_notes.mjs", "room_server.py")
LAN_README = "README.md"
LAN_EXCLUDE_DIRS = {"tests", "__pycache__", "screenshots", "reports", "node_modules", ".git"}
LAN_EXCLUDE_PREFIXES = ("test_", "verify_", "e2e_", "simulate_", "build_", "qa_", "raw_sheet_")
LAN_RUNTIME_EXTS = {
    ".html", ".htm", ".mjs", ".js", ".css", ".json",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg",
    ".py", ".md", ".txt", ".sh", ".command", ".bat",
    ".wav", ".ogg", ".mp3", ".woff", ".woff2", ".ttf",
}
H5_LAN_LAUNCHER_NAMES = ("局域网同桌房间启动器.sh", "局域网同桌房间启动器.command", "局域网同桌房间启动器.bat")
IPV4_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
ALLOWED_IP_LITERALS = {"127.0.0.1", "0.0.0.0"}


def sanitize_text(text: str) -> str:
    """Strip workspace/absolute temp paths from report details (no personal paths or real IPs in reports)."""
    s = str(text)
    for root in (str(WORKSPACE), str(REPO)):
        s = s.replace(root + os.sep, "").replace(root, ".")
    s = re.sub(r"/private/var/folders/[^\s'\"]+", "<tmp>", s)
    s = re.sub(r"/var/folders/[^\s'\"]+", "<tmp>", s)
    s = re.sub(r"/tmp/[^\s'\"]+", "<tmp>", s)
    return s


class Audit:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.checks: dict[str, dict] = {}
        self.metrics: dict = {}
        self.failures_obj: list[dict] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        ok = bool(ok)
        detail_s = sanitize_text(detail)
        self.checks[name] = {"ok": ok, "detail": detail_s}
        if not ok:
            self.failures.append(f"{name}: {detail_s}")
            self.failures_obj.append({"check": name, "detail": detail_s})
        return ok


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _lan_file_is_runtime(rel: Path) -> bool:
    if any(part in LAN_EXCLUDE_DIRS or part.startswith(".") for part in rel.parts):
        return False
    if any(rel.name.startswith(prefix) or rel.name == prefix for prefix in LAN_EXCLUDE_PREFIXES):
        return False
    if rel.name == "mc_balance_report.json" or rel.suffix.lower() not in LAN_RUNTIME_EXTS:
        return False
    return True


def lan_room_runtime_map(root: Path) -> dict[str, str]:
    """Per-file sha256 map of the lan_room runtime (mirrors builder exclusions: tests/__pycache__/dev files excluded)."""
    out: dict[str, str] = {}
    if not root.is_dir():
        return out
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(root)
        if not _lan_file_is_runtime(rel):
            continue
        out[rel.as_posix()] = sha256_file(f)
    return out


def compare_lan_maps(expected: dict[str, str], actual: dict[str, str]) -> dict:
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    mismatch = sorted(k for k in (set(expected) & set(actual)) if expected[k] != actual[k])
    return {
        "ok": not missing and not extra and not mismatch,
        "expected_files": len(expected),
        "actual_files": len(actual),
        "missing": missing,
        "extra": extra,
        "mismatch": mismatch,
    }


def lan_room_zip_map(zf: zipfile.ZipFile, raw_names: list[str], dec_names: list[str], web_prefix: str) -> dict[str, str]:
    """Per-file sha256 map for <web_prefix>lan_room/ inside a zip (macOS __MACOSX metadata excluded)."""
    out: dict[str, str] = {}
    base = web_prefix + "lan_room/"
    for raw, dec in zip(raw_names, dec_names):
        if dec.startswith("__MACOSX") or not dec.startswith(base) or dec.endswith("/"):
            continue
        rel = dec[len(base):]
        if not rel:
            continue
        rel_path = Path(rel)
        if not _lan_file_is_runtime(rel_path):
            continue
        try:
            out[rel] = hashlib.sha256(zf.read(raw)).hexdigest()
        except Exception:
            out[rel] = "<unreadable>"
    return out


def decode_zip_name(name: str) -> str:
    """ditto (macOS zip) stores UTF-8 names without the UTF-8 flag; recover them; Windows/UTF-8 names pass through."""
    if name.startswith("__MACOSX/"):
        return name
    try:
        return name.encode("cp437").decode("utf-8")
    except Exception:
        return name


def ip_literals(text: str) -> list[str]:
    return sorted({ip for ip in IPV4_RE.findall(text) if ip not in ALLOWED_IP_LITERALS})


def read_zip_text(zf: zipfile.ZipFile, raw_names: list[str], dec_names: list[str], decoded_target: str) -> str | None:
    try:
        idx = dec_names.index(decoded_target)
    except ValueError:
        return None
    try:
        return zf.read(raw_names[idx]).decode("utf-8", errors="replace")
    except Exception:
        return None


def parse_registry(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    games = data.get("games") or []
    out: list[dict] = []
    for g in games:
        out.append({
            "gameId": str(g.get("gameId", "")),
            "title": str(g.get("title", "")),
            "entryUrl": str(g.get("entryUrl", "")),
            "coverIcon": str(g.get("coverIcon", "")),
            "stickerIcon": str(g.get("stickerIcon", "")),
        })
    return out


def verify_source(a: Audit, expect_total: int) -> tuple[list[dict], list[str]]:
    reg_path = REPO / "minigames" / "registry.json"
    if not a.check("source.registry_exists", reg_path.is_file(), str(reg_path)):
        return [], []
    games = parse_registry(reg_path)
    ids = [g["gameId"] for g in games]
    a.check("source.registry_total", len(games) == expect_total, f"expected {expect_total}, got {len(games)}")
    a.check("source.registry_unique_ids", len(set(ids)) == len(ids), f"duplicates={len(ids) - len(set(ids))}")
    for gid in EXPECTED_NEW_GAMES:
        a.check(f"source.new_game.{gid}", gid in ids, f"{gid} in registry")
    missing_assets: list[str] = []
    for g in games:
        for key in ("entryUrl", "coverIcon", "stickerIcon"):
            rel = g[key].lstrip("./")
            if not rel or not (REPO / rel).is_file():
                missing_assets.append(f"{g['gameId']}.{key}={g[key]}")
    a.check("source.registry_entry_assets", not missing_assets, f"missing={missing_assets[:10]}")

    lan = REPO / "lan_room"
    missing_lan = [n for n in LAN_CORE_FILES if not (lan / n).is_file()]
    a.check("source.lan_room_core", lan.is_dir() and not missing_lan, f"dir={lan.is_dir()} missing={missing_lan}")
    a.check("source.lan_room_readme", (lan / LAN_README).is_file(), LAN_README)
    a.check("source.lan_room_assets", (lan / "assets").is_dir(), "assets/")
    lan_launchers = sorted(p.name for p in lan.glob("*") if p.suffix.lower() in {".sh", ".command", ".bat"})
    a.check("source.lan_room_launchers", len(lan_launchers) >= 1, f"launchers={lan_launchers}")
    src_lan_map = lan_room_runtime_map(lan)
    a.check("source.lan_room_notes", "lan_notes.mjs" in src_lan_map, "lan_notes.mjs in source runtime")
    a.check("source.lan_room_runtime_files", len(src_lan_map) >= 16, f"runtime files={len(src_lan_map)}")

    a.metrics["source"] = {
        "registry_count": len(games),
        "registry_ids": ids,
        "paw_twentyfour_registered": "paw_twentyfour" in ids,
        "lan_room_present": lan.is_dir(),
        "lan_room_core_files": sorted(p.name for p in lan.iterdir() if p.is_file()) if lan.is_dir() else [],
        "lan_room_runtime_files": len(src_lan_map),
        "lan_room_runtime_file_list": sorted(src_lan_map),
        "lan_room_sha256": src_lan_map,
    }
    return games, ids


def verify_h5(a: Audit, reg_games: list[dict], reg_ids: list[str], expect_total: int) -> None:
    h5 = REPO / "dist_mobile_h5"
    if not a.check("h5.exists", h5.is_dir(), str(h5)):
        a.metrics["h5"] = {"exists": False}
        return
    h5_reg_path = h5 / "minigames" / "registry.json"
    a.check("h5.registry_exists", h5_reg_path.is_file(), str(h5_reg_path))
    h5_games = parse_registry(h5_reg_path) if h5_reg_path.is_file() else []
    h5_ids = [g["gameId"] for g in h5_games]
    a.check("h5.registry_total", len(h5_games) == expect_total, f"expected {expect_total}, got {len(h5_games)}")
    a.check("h5.registry_ids_match_source", h5_ids == reg_ids, f"h5={len(h5_ids)} source={len(reg_ids)}")
    paw_dirs = sorted(p.name for p in (h5 / "minigames").iterdir() if p.is_dir() and p.name.startswith("paw_")) if (h5 / "minigames").is_dir() else []
    a.check("h5.paw_dirs_total", len(paw_dirs) == expect_total, f"expected {expect_total}, got {len(paw_dirs)}")
    a.check("h5.paw_dirs_match_registry", set(paw_dirs) == set(reg_ids), f"missing={sorted(set(reg_ids) - set(paw_dirs))} extra={sorted(set(paw_dirs) - set(reg_ids))}")
    missing_assets: list[str] = []
    for g in h5_games:
        for key in ("entryUrl", "coverIcon", "stickerIcon"):
            rel = g[key].lstrip("./")
            if not rel or not (h5 / rel).is_file():
                missing_assets.append(f"{g['gameId']}.{key}={g[key]}")
    a.check("h5.entry_cover_sticker_assets", not missing_assets, f"missing={missing_assets[:10]}")
    for gid in EXPECTED_NEW_GAMES:
        gdir = h5 / "minigames" / gid
        a.check(f"h5.game.{gid}.files", (gdir / "index.html").is_file() and (gdir / "game_core.mjs").is_file(), f"{gid} index/core present")

    # LAN room runtime in H5
    lan_dir = h5 / "lan_room"
    missing_lan = [n for n in LAN_CORE_FILES if not (lan_dir / n).is_file()]
    a.check("h5.lan_room_viewer_server", lan_dir.is_dir() and not missing_lan, f"dir={lan_dir.is_dir()} missing={missing_lan}")
    a.check("h5.lan_room_readme", (lan_dir / LAN_README).is_file(), LAN_README)
    a.check("h5.lan_room_assets", (lan_dir / "assets").is_dir(), "assets/")
    lan_files = [p for p in lan_dir.rglob("*") if p.is_file()] if lan_dir.is_dir() else []
    lan_bad_dirs = [str(p.relative_to(lan_dir)) for p in lan_files if "tests" in p.parts or "__pycache__" in p.parts]
    a.check("h5.lan_room_no_tests_cache", not lan_bad_dirs, f"excluded files present: {lan_bad_dirs[:10]}")
    lan_launchers = sorted(p.name for p in lan_dir.iterdir() if p.suffix.lower() in {".sh", ".command", ".bat"}) if lan_dir.is_dir() else []
    a.check("h5.lan_room_launchers", len(lan_launchers) >= 1, f"launchers={lan_launchers}")
    # Source <-> H5 dist per-file sha256 parity for the whole lan_room runtime (incl. new lan_notes.mjs).
    src_lan_map = lan_room_runtime_map(REPO / "lan_room")
    h5_lan_map = lan_room_runtime_map(lan_dir)
    h5_parity = compare_lan_maps(src_lan_map, h5_lan_map)
    a.check(
        "h5.lan_room_sha256_parity",
        h5_parity["ok"],
        f"source={h5_parity['expected_files']} dist={h5_parity['actual_files']} missing={h5_parity['missing']} extra={h5_parity['extra']} mismatch={h5_parity['mismatch']}",
    )
    a.check("h5.lan_room_notes_present", "lan_notes.mjs" in h5_lan_map, "lan_notes.mjs in dist H5")
    a.check("h5.lan_room_parity_file_count", len(h5_lan_map) == len(src_lan_map), f"source={len(src_lan_map)} dist={len(h5_lan_map)}")

    # Syntax check runtime sources
    room_py = lan_dir / "room_server.py"
    if room_py.is_file():
        try:
            ast.parse(room_py.read_text(encoding="utf-8"))
            a.check("h5.lan_room.room_server_py_syntax", True, "ast.parse OK")
        except Exception as exc:
            a.check("h5.lan_room.room_server_py_syntax", False, str(exc))
    client_mjs = lan_dir / "lan_client.mjs"
    node_bin = shutil.which("node")
    if client_mjs.is_file() and node_bin:
        proc = subprocess.run([node_bin, "--check", str(client_mjs)], capture_output=True, text=True)
        a.check("h5.lan_room.lan_client_syntax", proc.returncode == 0, (proc.stderr or "node --check OK")[:300])
    notes_mjs = lan_dir / "lan_notes.mjs"
    if notes_mjs.is_file() and node_bin:
        proc = subprocess.run([node_bin, "--check", str(notes_mjs)], capture_output=True, text=True)
        a.check("h5.lan_room.lan_notes_syntax", proc.returncode == 0, (proc.stderr or "node --check OK")[:300])

    # Top-level H5 LAN launchers
    launcher_ips: list[str] = []
    for name in H5_LAN_LAUNCHER_NAMES:
        p = h5 / name
        exists = a.check(f"h5.launcher.{name}", p.is_file(), str(p))
        if not exists:
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        a.check(f"h5.launcher.{name}.room_server_ref", "room_server.py" in txt and "lan_room" in txt, "references lan_room/room_server.py")
        launcher_ips.extend(ip_literals(txt))
        if name.endswith((".sh", ".command")):
            a.check(f"h5.launcher.{name}.executable", os.access(p, os.X_OK), "executable bit")
            a.check(f"h5.launcher.{name}.root_arg", "--root" in txt, "--root passed to room_server.py")
    a.check("h5.launchers.no_hardcoded_ip", not launcher_ips, f"IP literals={sorted(set(launcher_ips))}")

    # H5 homepage + games tab + guide
    index_html = (h5 / "index.html").read_text(encoding="utf-8", errors="replace") if (h5 / "index.html").is_file() else ""
    a.check("h5.index.lan_entry", "局域网同桌" in index_html and "lan_room/index.html" in index_html, "home LAN card + link")
    a.check("h5.index.lan_safety_hint", "仅限同一可信 Wi-Fi" in index_html and "公开棋盘" in index_html, "LAN safety hint")
    a.check("h5.index.lan_default_port_route", "getLanRoomHref" in index_html and ":8977/lan_room/index.html" in index_html, "H5 link routes to room_server default port 8977")
    guide_path = h5 / "《手机触屏H5掌上版使用说明.txt》"
    guide_txt = guide_path.read_text(encoding="utf-8", errors="replace") if guide_path.is_file() else ""
    a.check("h5.guide.lan_section", "局域网同桌" in guide_txt and "room_server.py" in guide_txt and "6 位房码" in guide_txt, "LAN guide section")
    a.check("h5.guide.lan_default_port", "8977" in guide_txt, "guide mentions default port 8977")
    a.check("h5.guide.game_count", f"{expect_total} 款" in guide_txt, f"mentions {expect_total} 款")
    a.check("h5.guide.python3_requirement", "Python 3" in guide_txt, "mentions Python 3")

    h5_files = [p for p in h5.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in h5_files)
    a.metrics["h5"] = {
        "registry_games": len(h5_games),
        "registry_ids": h5_ids,
        "paw_dirs_count": len(paw_dirs),
        "paw_dirs": paw_dirs,
        "entry_cover_sticker_missing": missing_assets,
        "files": len(h5_files),
        "total_bytes": total_bytes,
        "total_mib": round(total_bytes / 1048576, 3),
        "lan_room_files": len(lan_files),
        "lan_room_bytes": sum(p.stat().st_size for p in lan_files),
        "lan_room_runtime_files": len(h5_lan_map),
        "lan_room_parity": h5_parity,
        "lan_room_sha256": h5_lan_map,
        "lan_room_launchers": lan_launchers,
        "top_launchers": list(H5_LAN_LAUNCHER_NAMES),
        "paw_twentyfour_included": "paw_twentyfour" in h5_ids and (h5 / "minigames" / "paw_twentyfour" / "index.html").is_file(),
    }


def verify_wechat(a: Audit, reg_games: list[dict], reg_ids: list[str], expect_total: int, run_negative: bool) -> None:
    wx = REPO / "dist_wechat_miniprogram"
    if not a.check("wx.exists", wx.is_dir(), str(wx)):
        a.metrics["wechat"] = {"exists": False}
        return
    app_json_path = wx / "app.json"
    app_json = json.loads(app_json_path.read_text(encoding="utf-8")) if app_json_path.is_file() else {}
    declared: list[str] = list(app_json.get("pages") or [])
    for sd in app_json.get("subpackages") or []:
        root_prefix = str(sd.get("root", "")).strip("/")
        for sp in sd.get("pages") or []:
            declared.append(f"{root_prefix}/{sp}")
    a.check("wx.declared_pages", len(declared) == EXPECTED_DECLARED_PAGES, f"expected {EXPECTED_DECLARED_PAGES}, got {len(declared)}")
    missing_page_files: list[str] = []
    for pg in declared:
        for ext in (".js", ".json", ".wxml", ".wxss"):
            if not (wx / f"{pg}{ext}").is_file():
                missing_page_files.append(f"{pg}{ext}")
    a.check("wx.declared_pages_files", not missing_page_files, f"missing={missing_page_files[:10]}")

    catalog_path = wx / "shared" / "catalog.js"
    catalog_txt = catalog_path.read_text(encoding="utf-8", errors="replace") if catalog_path.is_file() else ""
    cat_ids = re.findall(r'"gameId":\s*"([^"]+)"', catalog_txt)
    a.check("wx.catalog_games_count", len(cat_ids) == EXPECTED_NATIVE_GAME_COUNT, f"expected {EXPECTED_NATIVE_GAME_COUNT}, got {len(cat_ids)}")
    a.check("wx.catalog_native_ids", set(cat_ids) == set(WX_NATIVE_GAME_IDS), f"missing={sorted(set(WX_NATIVE_GAME_IDS) - set(cat_ids))} extra={sorted(set(cat_ids) - set(WX_NATIVE_GAME_IDS))}")
    a.check("wx.catalog_excludes_twentyfour", "paw_twentyfour" not in cat_ids, "paw_twentyfour must not be in native catalog")
    a.check("wx.catalog_excludes_pixel_nonogram", "paw_pixel_nonogram" not in cat_ids, "paw_pixel_nonogram must not be in native catalog")
    m_native = re.search(r"const\s+NATIVE_GAME_COUNT\s*=\s*(\d+)\s*;", catalog_txt)
    m_total = re.search(r"const\s+REGISTRY_TOTAL_GAMES\s*=\s*(\d+)\s*;", catalog_txt)
    m_h5only = re.search(r"const\s+H5_ONLY_GAME_COUNT\s*=\s*(\d+)\s*;", catalog_txt)
    a.check("wx.catalog_native_count_const", bool(m_native) and int(m_native.group(1)) == EXPECTED_NATIVE_GAME_COUNT, f"value={m_native.group(1) if m_native else None}")
    a.check("wx.catalog_registry_total_const", bool(m_total) and int(m_total.group(1)) == expect_total, f"value={m_total.group(1) if m_total else None}")
    a.check("wx.catalog_h5_only_count_const", bool(m_h5only) and int(m_h5only.group(1)) == expect_total - EXPECTED_NATIVE_GAME_COUNT, f"value={m_h5only.group(1) if m_h5only else None}")
    cat_routes = re.findall(r'"wxRoute":\s*"([^"]+)"', catalog_txt)
    a.check("wx.catalog_routes_set", set(r.lstrip("/") for r in cat_routes) == set(WX_NATIVE_ROUTES), f"routes={len(cat_routes)}")

    games_wxml = (wx / "pages" / "games" / "index.wxml").read_text(encoding="utf-8", errors="replace") if (wx / "pages" / "games" / "index.wxml").is_file() else ""
    a.check("wx.games_hint_present", "请打开手机 H5 / 电脑版畅玩" in games_wxml, "H5/desktop hint")
    a.check("wx.games_hint_dynamic", "{{h5OnlyCount}}" in games_wxml and "{{registryTotal}}" in games_wxml and "{{h5OnlyExample}}" in games_wxml, "dynamic {{h5OnlyCount}}/{{registryTotal}}/{{h5OnlyExample}} bindings")
    a.check("wx.games_no_hardcoded_8", "更多 8 款" not in games_wxml, "no hardcoded 更多 8 款")
    guide_path = wx / "《微信开发者工具3步扫码真机玩说明.txt》"
    guide_txt = guide_path.read_text(encoding="utf-8", errors="replace") if guide_path.is_file() else ""
    h5_only_expected = expect_total - EXPECTED_NATIVE_GAME_COUNT
    a.check("wx.guide.dynamic_h5_only_count", f"另有 {h5_only_expected} 款" in guide_txt, f"mentions 另有 {h5_only_expected} 款")
    a.check("wx.guide.twentyfour_h5_only", "二十四点" in guide_txt, "guide lists 二十四点 as H5/desktop-only")
    a.check("wx.guide.native_11", f"原生可玩 {EXPECTED_NATIVE_GAME_COUNT} 款" in guide_txt, f"mentions 原生可玩 {EXPECTED_NATIVE_GAME_COUNT} 款")
    codex_wxml = (wx / "pages" / "codex" / "index.wxml").read_text(encoding="utf-8", errors="replace") if (wx / "pages" / "codex" / "index.wxml").is_file() else ""
    a.check("wx.codex_native_count_dynamic", "{{nativeCount}} 款原生游戏" in codex_wxml, "codex patchwork hint dynamic")

    # Run the strengthened WX verifier
    wx_verify = wx / "verify_wechat_miniprogram.py"
    a.check("wx.verifier_exists", wx_verify.is_file(), str(wx_verify))
    wx_report: dict = {}
    if wx_verify.is_file():
        with tempfile.TemporaryDirectory(prefix="paw_r3_wxverify_") as td:
            out_json = Path(td) / "wx_verify.json"
            proc = subprocess.run(
                [sys.executable, str(wx_verify), "--output-json", str(out_json)],
                capture_output=True, text=True, timeout=180,
            )
            a.check("wx.verifier_exit_zero", proc.returncode == 0, f"exit={proc.returncode}; stderr={(proc.stderr or '')[-500:]}")
            if out_json.is_file():
                wx_report = json.loads(out_json.read_text(encoding="utf-8"))
    a.check("wx.verifier_passed", bool(wx_report.get("passed")), f"failures={wx_report.get('failures')}")
    a.check("wx.verifier_native_games", wx_report.get("native_games") == f"{EXPECTED_NATIVE_GAME_COUNT}/{expect_total}", f"native_games={wx_report.get('native_games')}")
    scope = wx_report.get("scope") or {}
    a.check("wx.verifier_registry_total", int(scope.get("registry_total_games", -1)) == expect_total, f"registry_total={scope.get('registry_total_games')}")
    a.check("wx.verifier_h5_only_count", int(scope.get("h5_only_games_count", -1)) == h5_only_expected, f"h5_only={scope.get('h5_only_games_count')}")
    a.check("wx.verifier_twentyfour_h5_only", "paw_twentyfour" in (scope.get("h5_only_games") or []), f"h5_only_games={(scope.get('h5_only_games') or [])}")
    a.check("wx.verifier_route_integrity", scope.get("catalog_route_integrity") == "PASS", f"catalog_route_integrity={scope.get('catalog_route_integrity')}")
    a.check("wx.verifier_totals_match_registry", scope.get("catalog_totals_match_registry") == "PASS", f"catalog_totals_match_registry={scope.get('catalog_totals_match_registry')}")
    budgets = wx_report.get("budgets") or {}
    a.check("wx.verifier_main_budget", int(budgets.get("main_package_runtime_bytes", 10**9)) <= 1_800_000, f"main={budgets.get('main_package_runtime_bytes')}")
    a.check("wx.verifier_total_budget", int(budgets.get("total_runtime_bytes", 10**9)) <= 25_000_000, f"total={budgets.get('total_runtime_bytes')}")
    va = wx_report.get("static_audit") or {}
    a.check("wx.verifier_zero_webview_remote_svg_mp3", int(va.get("webview_count", 1)) == 0 and int(va.get("remote_url_count", 1)) == 0 and int(va.get("svg_files_count", 1)) == 0 and int(va.get("svg_refs_count", 1)) == 0 and int(va.get("mp3_count", 1)) == 0, f"static={va}")
    a.check("wx.verifier_zero_dev_paths", int(va.get("dev_path_leaks_count", 1)) == 0, f"dev_path_leaks={va.get('dev_path_leaks_count')}")
    vm = wx_report.get("zero_dom_vm_runtime") or {}
    a.check("wx.verifier_pages_executed", int(vm.get("totalPagesExecuted", 0)) == EXPECTED_DECLARED_PAGES, f"executed={vm.get('totalPagesExecuted')}")
    a.check("wx.verifier_native_settled", int(vm.get("nativeGamesSettledCount", 0)) == EXPECTED_NATIVE_GAME_COUNT, f"settled={vm.get('nativeGamesSettledCount')}")
    a.check("wx.verifier_stickers_16", int(vm.get("finalStickersUnlocked", 0)) == 16, f"stickers={vm.get('finalStickersUnlocked')}")

    # Negative control: inject a dangling wxRoute into a /tmp copy and expect FAIL.
    neg: dict = {"ran": False}
    if run_negative and wx_verify.is_file() and catalog_path.is_file():
        with tempfile.TemporaryDirectory(prefix="paw_r3_negctl_") as td:
            sand = Path(td) / "dist_wechat_miniprogram"
            shutil.copytree(wx, sand)
            (Path(td) / "minigames").mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / "minigames" / "registry.json", Path(td) / "minigames" / "registry.json")
            sand_cat = sand / "shared" / "catalog.js"
            txt = sand_cat.read_text(encoding="utf-8")
            mutated, n = re.subn(
                r'("wxRoute"\s*:\s*")[^"]+(")',
                r"\1/subpackages/cozy_island/pages/paw_r3_missing_route/index\2",
                txt,
                count=1,
            )
            if n == 1:
                sand_cat.write_text(mutated, encoding="utf-8")
                neg_out = Path(td) / "neg.json"
                proc = subprocess.run(
                    [sys.executable, str(sand / "verify_wechat_miniprogram.py"), "--output-json", str(neg_out)],
                    capture_output=True, text=True, timeout=180,
                )
                neg = {
                    "ran": True,
                    "exit": proc.returncode,
                    "passed": None,
                    "detected": proc.returncode != 0,
                }
                if neg_out.is_file():
                    nd = json.loads(neg_out.read_text(encoding="utf-8"))
                    neg["passed"] = nd.get("passed")
                    neg["failures"] = [sanitize_text(str(x))[:500] for x in (nd.get("failures") or [])[:5]]
                a.check("wx.negative_control_dangling_route", neg["detected"] and neg.get("passed") is False, f"negative control result={neg}")
            else:
                a.check("wx.negative_control_dangling_route", False, "could not find wxRoute to mutate in sandbox catalog")
    else:
        neg = {"ran": False, "reason": "negative control disabled or verifier/catalog missing"}

    a.metrics["wechat"] = {
        "catalog_games": len(cat_ids),
        "catalog_ids": cat_ids,
        "registry_total": len(reg_ids),
        "h5_only_expected": h5_only_expected,
        "declared_pages": len(declared),
        "verifier_passed": bool(wx_report.get("passed")),
        "native_games": wx_report.get("native_games"),
        "budgets": budgets,
        "static_audit": va,
        "vm_summary": {k: v for k, v in vm.items() if k not in ("pageReports", "catalogGames", "catalogRoutes")},
        "negative_control": neg,
    }


def verify_portable(a: Audit, reg_games: list[dict], reg_ids: list[str], expect_total: int) -> None:
    pd = REPO / "dist_portable"
    manifest_path = pd / "portable_build_manifest.json"
    sums_path = pd / "SHA256SUMS.txt"
    a.check("portable.manifest_exists", manifest_path.is_file(), str(manifest_path))
    a.check("portable.sums_exists", sums_path.is_file(), str(sums_path))
    if not (manifest_path.is_file() and sums_path.is_file()):
        a.metrics["portable"] = {"exists": False}
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sums: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            sums[name.strip()] = h
    shared = manifest.get("shared_web_payload") or {}
    mids = shared.get("minigame_ids") or []
    src_lan_map = lan_room_runtime_map(REPO / "lan_room")
    a.check("portable.manifest_minigame_ids_count", len(mids) == expect_total, f"expected {expect_total}, got {len(mids)}")
    a.check("portable.manifest_minigame_ids_match_registry", set(mids) == set(reg_ids), f"missing={sorted(set(reg_ids) - set(mids))} extra={sorted(set(mids) - set(reg_ids))}")
    a.check("portable.manifest_lan_room_included", bool(shared.get("lan_room_included")) and int(shared.get("lan_room_files", 0)) > 0, f"lan_room_included={shared.get('lan_room_included')} files={shared.get('lan_room_files')}")
    a.check("portable.manifest_lan_room_files_match_source", int(shared.get("lan_room_files", -1)) == len(src_lan_map), f"manifest={shared.get('lan_room_files')} source={len(src_lan_map)}")
    a.check("portable.manifest_twentyfour", "paw_twentyfour" in mids, "paw_twentyfour in manifest")

    zips_info: list[dict] = []
    for zip_name, key in (
        ("喵爪桌伴_macOS_免安装绿色版.zip", "macos_package"),
        ("喵爪桌伴_Windows_免安装绿色版.zip", "windows_package"),
    ):
        zp = pd / zip_name
        info: dict = {"zip": zip_name, "exists": zp.is_file()}
        if not a.check(f"portable.zip.{key}.exists", zp.is_file(), str(zp)):
            zips_info.append(info)
            continue
        actual_sha = sha256_file(zp)
        size_bytes = zp.stat().st_size
        size_mib = round(size_bytes / 1048576, 3)
        pkg = manifest.get(key) or {}
        info.update({"bytes": size_bytes, "mib": size_mib, "sha256": actual_sha})
        a.check(f"portable.zip.{key}.within_30mb", size_bytes <= 30 * 1024 * 1024, f"size={size_mib} MiB")
        a.check(f"portable.zip.{key}.sha_matches_manifest", actual_sha == pkg.get("sha256"), f"manifest={pkg.get('sha256')}")
        a.check(f"portable.zip.{key}.sha_matches_sums", sums.get(zip_name) == actual_sha, f"sums={sums.get(zip_name)}")
        with zipfile.ZipFile(zp) as zf:
            raw_names = zf.namelist()
            dec_names = [decode_zip_name(n) for n in raw_names]
            bad = zf.testzip()
            a.check(f"portable.zip.{key}.crc", bad is None, f"testzip bad={bad}")
            info["entries"] = len(raw_names)
            # locate web root prefix via minigames/registry.json
            reg_candidates = [n for n in dec_names if n.endswith("/minigames/registry.json") and not n.startswith("__MACOSX")]
            if not a.check(f"portable.zip.{key}.web_prefix", len(reg_candidates) >= 1, f"candidates={reg_candidates}"):
                zips_info.append(info)
                continue
            reg_name = reg_candidates[0]
            prefix = reg_name[: -len("minigames/registry.json")]
            info["web_prefix"] = prefix
            zreg = json.loads(zf.read(raw_names[dec_names.index(reg_name)]).decode("utf-8"))
            zids = [str(g["gameId"]) for g in zreg.get("games", [])]
            a.check(f"portable.zip.{key}.registry_count", len(zids) == expect_total and set(zids) == set(reg_ids), f"zip registry={len(zids)}")
            mg_dirs: set[str] = set()
            for n in dec_names:
                if n.startswith("__MACOSX"):
                    continue
                if f"{prefix}minigames/" in n:
                    rest = n[len(prefix) + len("minigames/"):]
                    first = rest.split("/", 1)[0]
                    if first.startswith("paw_"):
                        mg_dirs.add(first)
            a.check(f"portable.zip.{key}.minigame_dirs", mg_dirs == set(reg_ids), f"dirs={len(mg_dirs)} missing={sorted(set(reg_ids) - mg_dirs)} extra={sorted(mg_dirs - set(reg_ids))}")
            missing_entry = [gid for gid in reg_ids if f"{prefix}minigames/{gid}/index.html" not in dec_names]
            missing_core = [gid for gid in reg_ids if f"{prefix}minigames/{gid}/game_core.mjs" not in dec_names]
            a.check(f"portable.zip.{key}.all_index_html", not missing_entry, f"missing={missing_entry}")
            a.check(f"portable.zip.{key}.all_game_core", not missing_core, f"missing={missing_core}")
            for gid in EXPECTED_NEW_GAMES:
                a.check(f"portable.zip.{key}.game.{gid}", f"{prefix}minigames/{gid}/index.html" in dec_names and f"{prefix}minigames/{gid}/game_core.mjs" in dec_names, f"{gid}")
            # LAN room runtime under web/lan_room/
            lan_missing = [n for n in LAN_CORE_FILES if f"{prefix}lan_room/{n}" not in dec_names]
            a.check(f"portable.zip.{key}.lan_room_core", not lan_missing, f"missing={lan_missing}")
            a.check(f"portable.zip.{key}.lan_room_readme", f"{prefix}lan_room/{LAN_README}" in dec_names, "README.md")
            lan_assets = [n for n in dec_names if n.startswith(f"{prefix}lan_room/assets/") and not n.startswith("__MACOSX")]
            a.check(f"portable.zip.{key}.lan_room_assets", len(lan_assets) >= 1, f"assets files={len(lan_assets)}")
            lan_launchers = [n for n in dec_names if n.startswith(f"{prefix}lan_room/") and n.rsplit(".", 1)[-1].lower() in {"sh", "command", "bat"}]
            a.check(f"portable.zip.{key}.lan_room_launchers", len(lan_launchers) >= 1, f"launchers={[n.rsplit('/', 1)[-1] for n in lan_launchers]}")
            bad_lan = [n for n in dec_names if "/lan_room/" in n and ("/tests/" in n or "__pycache__" in n)]
            a.check(f"portable.zip.{key}.lan_room_no_tests_cache", not bad_lan, f"unwanted={bad_lan[:10]}")
            # Source <-> zip per-file sha256 parity for web/lan_room/ (including lan_notes.mjs).
            zip_lan_map = lan_room_zip_map(zf, raw_names, dec_names, prefix)
            zip_parity = compare_lan_maps(src_lan_map, zip_lan_map)
            a.check(
                f"portable.zip.{key}.lan_room_sha256_parity",
                zip_parity["ok"],
                f"source={zip_parity['expected_files']} zip={zip_parity['actual_files']} missing={zip_parity['missing']} extra={zip_parity['extra']} mismatch={zip_parity['mismatch']}",
            )
            a.check(f"portable.zip.{key}.lan_room_notes_present", "lan_notes.mjs" in zip_lan_map, "lan_notes.mjs in zip web/lan_room")
            # readme mentions
            readme_name = None
            for cand in dec_names:
                if cand.startswith("__MACOSX"):
                    continue
                if cand.endswith("首次打开说明(Mac).txt") or cand.endswith("使用说明(Windows).txt"):
                    readme_name = cand
                    break
            if a.check(f"portable.zip.{key}.readme_exists", readme_name is not None, f"readme={readme_name}"):
                rtxt = None
                try:
                    rtxt = zf.read(raw_names[dec_names.index(readme_name)]).decode("utf-8", errors="replace")
                except Exception:
                    rtxt = None
                a.check(f"portable.zip.{key}.readme_lan", bool(rtxt) and "局域网同桌" in rtxt and "Python 3" in rtxt, "readme mentions 局域网同桌 + Python 3")
                a.check(f"portable.zip.{key}.readme_game_count", bool(rtxt) and f"{expect_total} 款" in rtxt, f"readme mentions {expect_total} 款")
            info.update({
                "registry_in_zip_count": len(zids),
                "minigame_dirs": len(mg_dirs),
                "lan_room_core_ok": not lan_missing,
                "lan_room_runtime_files": len(zip_lan_map),
                "lan_room_sha256_parity": zip_parity,
                "missing_entry": missing_entry,
                "missing_core": missing_core,
            })
        zips_info.append(info)
    a.metrics["portable"] = {
        "manifest": manifest,
        "sums": sums,
        "lan_room_source_files": sorted(src_lan_map),
        "lan_room_source_sha256": src_lan_map,
        "zips": zips_info,
    }


def run_ci(a: Audit) -> None:
    ci_script = REPO / "scripts" / "verify_collab_ci.py"
    if not a.check("ci.script_exists", ci_script.is_file(), str(ci_script)):
        a.metrics["ci"] = {"ran": False}
        return
    proc = subprocess.run([sys.executable, str(ci_script)], cwd=str(REPO), capture_output=True, text=True, timeout=600)
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    verdict_line = ""
    for line in out.splitlines():
        if "COLLAB_CI_VERDICT" in line:
            verdict_line = line.strip()
    a.check("ci.exit_zero", proc.returncode == 0, f"exit={proc.returncode}; tail={out[-500:]}")
    a.check("ci.verdict_pass", "COLLAB_CI_VERDICT: PASS" in out, verdict_line or out[-300:])
    a.metrics["ci"] = {"ran": True, "exit": proc.returncode, "verdict_line": verdict_line}


def main() -> int:
    ap = argparse.ArgumentParser(description="PawAuto R3 / v1.7.0 release verification (read-only)")
    ap.add_argument("--output-json", default="", help="Write verification JSON report")
    ap.add_argument("--with-ci", action="store_true", help="Also run scripts/verify_collab_ci.py")
    ap.add_argument("--skip-negative-control", action="store_true", help="Skip the dangling wxRoute negative-control run")
    ap.add_argument("--expected-registry-games", type=int, default=EXPECTED_REGISTRY_GAMES_DEFAULT, help="Expected registry game count (default 20)")
    args = ap.parse_args()

    a = Audit()
    a.metrics["environment"] = {
        "workspace": "<workspace>",
        "repo": "paw_companion",
        "expected_registry_games": args.expected_registry_games,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
    }
    reg_games, reg_ids = verify_source(a, args.expected_registry_games)
    verify_h5(a, reg_games, reg_ids, args.expected_registry_games)
    verify_wechat(a, reg_games, reg_ids, args.expected_registry_games, run_negative=not args.skip_negative_control)
    verify_portable(a, reg_games, reg_ids, args.expected_registry_games)
    if args.with_ci:
        run_ci(a)
    else:
        a.metrics["ci"] = {"ran": False, "reason": "pass --with-ci to run scripts/verify_collab_ci.py"}

    result = {
        "dispatch_id": "PAW-R3-REL",
        "version": "v1.7.0",
        "passed": len(a.failures) == 0,
        "failures": a.failures,
        "failures_detail": a.failures_obj,
        "checks_count": len(a.checks),
        "checks": a.checks,
        "metrics": a.metrics,
    }
    if args.output_json:
        out_p = Path(args.output_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "dispatch_id": result["dispatch_id"],
        "version": result["version"],
        "passed": result["passed"],
        "checks_count": result["checks_count"],
        "failed_checks": len(a.failures),
        "failures": a.failures[:30],
        "h5_registry": (a.metrics.get("h5") or {}).get("registry_games"),
        "wx_native": (a.metrics.get("wechat") or {}).get("native_games"),
        "portable_zips": [{"zip": z.get("zip"), "mib": z.get("mib"), "sha256": z.get("sha256")} for z in ((a.metrics.get("portable") or {}).get("zips") or [])],
        "negative_control": (a.metrics.get("wechat") or {}).get("negative_control"),
        "ci": (a.metrics.get("ci") or {}).get("verdict_line") or a.metrics.get("ci"),
    }, ensure_ascii=False, indent=2))
    print(f"R3_RELEASE_VERDICT: {'PASS' if result['passed'] else 'FAIL'} ({len(a.failures)} issues)")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
