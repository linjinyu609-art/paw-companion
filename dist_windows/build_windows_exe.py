#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_windows_exe.py
在 macOS 开发机上使用本机 Mono `mcs` + 官方锁定版 `Microsoft.Web.WebView2 (1.0.2903.40)` 交叉编译：
  - 自动下载并 SHA256 严格校验官方 NuGet 包 `Microsoft.Web.WebView2 1.0.2903.40` 中的 3 个组件：
      * lib/net462/Microsoft.Web.WebView2.Core.dll
      * lib/net462/Microsoft.Web.WebView2.WinForms.dll
      * runtimes/win-x64/native/WebView2Loader.dll
  - 生成高清多尺寸 Windows 原生图标 `PawCompanion.ico`（16/32/48/64/256px）
  - 调用 `/Library/Frameworks/Mono.framework/Versions/Current/Commands/mcs -target:winexe -platform:x64 -optimize+`
    生成原生 `PE32+ executable (GUI) x86-64` 可执行程序 `喵爪桌伴.exe`（面向 Windows 10/11 系统自带 .NET Framework 4.x）
  - 编译完成后立即调用 `mono 喵爪桌伴.exe --self-test` 实测 SaveStore 原子读写/损坏恢复、4 档高分屏 DPI 坐标与内置 HTTP 服务 200 OK！
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from PIL import Image

DIST_WIN_DIR = Path(__file__).resolve().parent
PAW_ROOT = DIST_WIN_DIR.parent
DIST_MAC_DIR = PAW_ROOT / "dist_macos"
sys.path.insert(0, str(DIST_MAC_DIR))
from build_macos_app import render_master_paw_icon  # noqa: E402

MCS_BIN = Path("/Library/Frameworks/Mono.framework/Versions/Current/Commands/mcs")
MONO_BIN = Path("/Library/Frameworks/Mono.framework/Versions/Current/Commands/mono")

WEBVIEW2_VERSION = "1.0.2903.40"
WEBVIEW2_NUPKG_URL = (
    f"https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
    f"{WEBVIEW2_VERSION}/microsoft.web.webview2.{WEBVIEW2_VERSION}.nupkg"
)
EXPECTED_NUPKG_SHA256 = "ef128016dd1e51c59178c827ed5b8aa3322c57afa8675d930f8109505542ad74"
EXPECTED_DLLS = {
    "lib/net462/Microsoft.Web.WebView2.Core.dll": (
        "Microsoft.Web.WebView2.Core.dll",
        "88a3b62f45225a811cdb85df6dfd95c2bff9a0e43e3b04f813b125eaca56cc9f",
    ),
    "lib/net462/Microsoft.Web.WebView2.WinForms.dll": (
        "Microsoft.Web.WebView2.WinForms.dll",
        "29fc954c3fde1749817d158f3dd5ebe9efd3b3ce9708d86092fb1e9f023a1cb0",
    ),
    "runtimes/win-x64/native/WebView2Loader.dll": (
        "WebView2Loader.dll",
        "462b36fd1be6ca9f7563466a89e57c41ef4a4def3e0a84fa885d203aea4a3aaf",
    ),
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ensure_webview2_sdk_dlls(vendor_dir: Path) -> dict[str, dict]:
    vendor_dir.mkdir(parents=True, exist_ok=True)
    all_cached = True
    for _entry, (out_name, exp_sha) in EXPECTED_DLLS.items():
        fp = vendor_dir / out_name
        if not fp.is_file() or sha256_bytes(fp.read_bytes()) != exp_sha:
            all_cached = False
            break

    if not all_cached:
        print(f"[1/4] Fetching & verifying official NuGet Microsoft.Web.WebView2 ({WEBVIEW2_VERSION})...")
        req = urllib.request.Request(WEBVIEW2_NUPKG_URL, headers={"User-Agent": "PawCompanionBuilder/1.2.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            nupkg_bytes = resp.read()
        actual_pkg_sha = sha256_bytes(nupkg_bytes)
        if actual_pkg_sha != EXPECTED_NUPKG_SHA256:
            raise RuntimeError(
                f"NuGet package SHA256 mismatch: expected {EXPECTED_NUPKG_SHA256}, got {actual_pkg_sha}"
            )
        with zipfile.ZipFile(io.BytesIO(nupkg_bytes)) as zf:
            for z_entry, (out_name, exp_sha) in EXPECTED_DLLS.items():
                dll_bytes = zf.read(z_entry)
                actual_sha = sha256_bytes(dll_bytes)
                if actual_sha != exp_sha:
                    raise RuntimeError(f"DLL SHA256 mismatch for {out_name}: expected {exp_sha}, got {actual_sha}")
                (vendor_dir / out_name).write_bytes(dll_bytes)
    else:
        print(f"[1/4] Verified cached Microsoft.Web.WebView2 ({WEBVIEW2_VERSION}) SDK DLLs (SHA256 match).")

    meta: dict[str, dict] = {}
    for _entry, (out_name, exp_sha) in EXPECTED_DLLS.items():
        fp = vendor_dir / out_name
        meta[out_name] = {
            "version": WEBVIEW2_VERSION,
            "size_kb": round(fp.stat().st_size / 1024.0, 1),
            "sha256": exp_sha,
        }
    (vendor_dir / "dependencies_lock.json").write_text(
        json.dumps(
            {
                "package": "Microsoft.Web.WebView2",
                "version": WEBVIEW2_VERSION,
                "nupkg_sha256": EXPECTED_NUPKG_SHA256,
                "files": meta,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return meta


def build_multi_size_ico(out_ico: Path) -> None:
    master = render_master_paw_icon(512)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(out_ico, format="ICO", sizes=sizes)


def build_windows_client(out_dir: Path | None = None) -> dict:
    target_dir = (out_dir or DIST_WIN_DIR).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    vendor_dir = DIST_WIN_DIR / "webview2_sdk"
    dll_meta = ensure_webview2_sdk_dlls(vendor_dir)

    ico_path = DIST_WIN_DIR / "PawCompanion.ico"
    print(f"[2/4] Generating multi-size Windows icon -> {ico_path.name}...")
    build_multi_size_ico(ico_path)

    cs_path = DIST_WIN_DIR / "PawCompanionWin.cs"
    exe_path = target_dir / "喵爪桌伴.exe"

    # Copy the 3 WebView2 DLLs alongside 喵爪桌伴.exe so compilation & Mono execution resolve cleanly
    for dll_name in ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll"):
        src_dll = vendor_dir / dll_name
        dst_dll = target_dir / dll_name
        if src_dll.resolve() != dst_dll.resolve():
            shutil.copy2(src_dll, dst_dll)

    print(f"[3/4] Cross-compiling PE32+ x86-64 Windows GUI executable via Mono mcs -> {exe_path.name}...")
    cmd = [
        str(MCS_BIN),
        "-target:winexe",
        "-platform:x64",
        "-optimize+",
        "-debug-",
        "-codepage:65001",
        f"-win32icon:{ico_path}",
        "-r:System.dll",
        "-r:System.Core.dll",
        "-r:System.Drawing.dll",
        "-r:System.Windows.Forms.dll",
        "-r:System.Web.Extensions.dll",
        f"-r:{vendor_dir / 'Microsoft.Web.WebView2.Core.dll'}",
        f"-r:{vendor_dir / 'Microsoft.Web.WebView2.WinForms.dll'}",
        f"-out:{exe_path}",
        str(cs_path),
    ]
    subprocess.run(cmd, check=True)

    file_exe = subprocess.check_output(["/usr/bin/file", str(exe_path)], text=True).strip()
    file_loader = subprocess.check_output(["/usr/bin/file", str(target_dir / "WebView2Loader.dll")], text=True).strip()
    if "PE32+" not in file_exe or "x86-64" not in file_exe:
        raise RuntimeError(f"Expected PE32+ x86-64 Windows executable, got: {file_exe}")
    if "PE32+" not in file_loader or "x86-64" not in file_loader:
        raise RuntimeError(f"Expected PE32+ x86-64 WebView2Loader.dll, got: {file_loader}")

    print("[4/4] Running headless cross-platform verification: mono 喵爪桌伴.exe --self-test ...")
    st_proc = subprocess.run(
        [str(MONO_BIN), str(exe_path), "--self-test"],
        capture_output=True,
        text=True,
        check=False,
    )
    if st_proc.returncode != 0 or "SELF_TEST_VERDICT: PASS" not in st_proc.stdout:
        raise RuntimeError(
            f"mono 喵爪桌伴.exe --self-test failed (rc={st_proc.returncode}):\n"
            f"STDOUT:\n{st_proc.stdout}\nSTDERR:\n{st_proc.stderr}"
        )

    exe_kb = round(exe_path.stat().st_size / 1024.0, 1)
    print(f"OK: Built {exe_path} ({exe_kb} KB, {file_exe}) & passed Mono --self-test!")
    return {
        "exe_path": str(exe_path),
        "exe_size_kb": exe_kb,
        "exe_file_info": file_exe,
        "loader_file_info": file_loader,
        "webview2_dlls": dll_meta,
    }


if __name__ == "__main__":
    build_windows_client()
