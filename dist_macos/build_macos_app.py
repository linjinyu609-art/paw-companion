#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_macos_app.py
构建标准双击可运行的 macOS 原生通用架构应用包（Apple Silicon arm64 + Intel x86_64 Universal Binary）：
  - 默认输出 dist_macos/PawCompanion.app（彻底移除 Info.plist 中任何开发机绝对路径 PawAssetRoot！）
  - 支持 --output-app <path.app> 与 --embed-web-dir <staging_web_dir> 直接产出完全自包含绿色版 `喵爪桌伴.app`
    （资源位于 Contents/Resources/web/，所有资源复制完毕后再执行 codesign --force --deep --sign -）
  - 强制门禁校验：lipo -verify_arch arm64 x86_64、otool -L 零非系统动态库依赖、codesign --verify --deep --strict
"""
from __future__ import annotations

import argparse
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

DIST_DIR = Path(__file__).resolve().parent
SWIFT_SRC = DIST_DIR / "PawCompanionApp.swift"
DEFAULT_APP_BUNDLE = DIST_DIR / "PawCompanion.app"


def render_master_paw_icon(size: int = 1024) -> Image.Image:
    """Renders a high-DPI pastel Ghibli-inspired rounded app icon with soft paw pads & starlight."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    pad = int(size * 0.08)
    r = int(size * 0.22)
    bg_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bg_layer)
    bd.rounded_rectangle([pad, pad, size - pad, size - pad], radius=r, fill=(18, 30, 56, 255))
    im.alpha_composite(bg_layer)

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(size * 0.16), int(size * 0.18), int(size * 0.84), int(size * 0.86)], fill=(56, 189, 248, 95))
    gd.ellipse([int(size * 0.26), int(size * 0.30), int(size * 0.74), int(size * 0.78)], fill=(244, 114, 182, 85))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=size * 0.06))
    im.alpha_composite(glow)

    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=r,
        outline=(125, 211, 252, 230),
        width=max(4, size // 64),
    )

    draw.ellipse(
        [int(size * 0.30), int(size * 0.46), int(size * 0.70), int(size * 0.77)],
        fill=(255, 247, 237, 250),
        outline=(251, 191, 36, 220),
        width=max(3, size // 96),
    )
    draw.ellipse(
        [int(size * 0.36), int(size * 0.52), int(size * 0.64), int(size * 0.73)],
        fill=(249, 168, 212, 235),
    )

    toes = [
        (0.20, 0.33, 0.34, 0.50),
        (0.34, 0.22, 0.48, 0.40),
        (0.52, 0.22, 0.66, 0.40),
        (0.66, 0.33, 0.80, 0.50),
    ]
    for x0, y0, x1, y1 in toes:
        bx0, by0, bx1, by1 = int(size * x0), int(size * y0), int(size * x1), int(size * y1)
        draw.ellipse([bx0, by0, bx1, by1], fill=(255, 247, 237, 250), outline=(125, 211, 252, 210), width=max(2, size // 110))
        ix0, iy0 = bx0 + int((bx1 - bx0) * 0.22), by0 + int((by1 - by0) * 0.24)
        ix1, iy1 = bx1 - int((bx1 - bx0) * 0.22), by1 - int((by1 - by0) * 0.20)
        draw.ellipse([ix0, iy0, ix1, iy1], fill=(244, 114, 182, 225))

    return im


def build_icns(out_icns: Path) -> None:
    master = render_master_paw_icon(1024)
    with tempfile.TemporaryDirectory(prefix="paw_iconset_") as td:
        iconset = Path(td) / "PawCompanion.iconset"
        iconset.mkdir(parents=True, exist_ok=True)
        specs = [
            ("icon_16x16.png", 16),
            ("icon_16x16@2x.png", 32),
            ("icon_32x32.png", 32),
            ("icon_32x32@2x.png", 64),
            ("icon_128x128.png", 128),
            ("icon_128x128@2x.png", 256),
            ("icon_256x256.png", 256),
            ("icon_256x256@2x.png", 512),
            ("icon_512x512.png", 512),
            ("icon_512x512@2x.png", 1024),
        ]
        for fname, px in specs:
            master.resize((px, px), Image.Resampling.LANCZOS).save(iconset / fname, "PNG")
        subprocess.run(["/usr/bin/iconutil", "-c", "icns", str(iconset), "-o", str(out_icns)], check=True)


def compile_universal_binary(out_bin: Path) -> dict:
    """Compiles arm64 + x86_64 Mach-O slices and merges via /usr/bin/lipo into a Universal Binary."""
    with tempfile.TemporaryDirectory(prefix="paw_univ_swift_") as td:
        td_p = Path(td)
        arm_bin = td_p / "PawCompanion.arm64"
        x64_bin = td_p / "PawCompanion.x86_64"

        common_flags = [
            "/usr/bin/swiftc",
            "-O",
            "-whole-module-optimization",
            str(SWIFT_SRC),
            "-framework",
            "AppKit",
            "-framework",
            "WebKit",
            "-framework",
            "AVFoundation",
            "-framework",
            "Speech",
            "-framework",
            "Carbon",
        ]
        subprocess.run([*common_flags, "-target", "arm64-apple-macosx13.0", "-o", str(arm_bin)], check=True)
        subprocess.run([*common_flags, "-target", "x86_64-apple-macosx13.0", "-o", str(x64_bin)], check=True)
        subprocess.run(["/usr/bin/lipo", "-create", str(arm_bin), str(x64_bin), "-output", str(out_bin)], check=True)

    out_bin.chmod(0o755)
    subprocess.run(["/usr/bin/lipo", str(out_bin), "-verify_arch", "arm64", "x86_64"], check=True)
    archs = subprocess.check_output(["/usr/bin/lipo", str(out_bin), "-archs"], text=True).strip()
    otool_out = subprocess.check_output(["/usr/bin/otool", "-L", str(out_bin)], text=True)
    for line in otool_out.splitlines()[1:]:
        dep = line.strip().split(" ", 1)[0]
        if dep.startswith(("/Users/", "/opt/", "/usr/local/")):
            raise RuntimeError(f"Non-system dylib dependency detected in Universal Binary: {dep}")
    return {
        "archs": archs,
        "size_kb": round(out_bin.stat().st_size / 1024.0, 1),
        "otool_clean": True,
    }


def build_macos_bundle(app_bundle: Path, embed_web_dir: Path | None = None) -> dict:
    if app_bundle.exists():
        shutil.rmtree(app_bundle)

    contents_dir = app_bundle / "Contents"
    macos_dir = contents_dir / "MacOS"
    res_dir = contents_dir / "Resources"
    macos_dir.mkdir(parents=True, exist_ok=True)
    res_dir.mkdir(parents=True, exist_ok=True)

    icns_path = res_dir / "PawCompanion.icns"
    print(f"[1/5] Generating high-DPI PawCompanion.icns -> {icns_path.name}...")
    build_icns(icns_path)

    bin_path = macos_dir / "PawCompanion"
    print("[2/5] Compiling Apple Silicon (arm64) + Intel (x86_64) Universal Binary...")
    bin_meta = compile_universal_binary(bin_path)

    if embed_web_dir is not None:
        target_web = res_dir / "web"
        print(f"[3/5] Embedding self-contained web runtime ({embed_web_dir}) -> Contents/Resources/web/...")
        shutil.copytree(embed_web_dir, target_web)
    else:
        print("[3/5] Skipping embedded web copy (lightweight dev bundle mode; uses relative parent or --asset-root)...")

    print("[4/5] Writing zero-absolute-path Info.plist & PkgInfo...")
    info_plist = {
        "CFBundleDevelopmentRegion": "zh_CN",
        "CFBundleDisplayName": "喵爪桌伴",
        "CFBundleName": "喵爪桌伴",
        "CFBundleExecutable": "PawCompanion",
        "CFBundleIconFile": "PawCompanion",
        "CFBundleIdentifier": "com.pawcompanion.desktop.macos",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.2.0",
        "CFBundleVersion": "23",
        "LSMinimumSystemVersion": "13.0",
        "LSUIElement": True,
        "NSHighResolutionCapable": True,
        "NSAppTransportSecurity": {
            "NSAllowsLocalNetworking": True,
        },
        "NSMicrophoneUsageDescription": "喵爪桌伴仅在您主动开启「本地语音唤醒」时使用麦克风，在本机离线识别“你好汐汐”等唤醒词与桌面快捷指令，绝不上传或保存任何录音。",
        "NSSpeechRecognitionUsageDescription": "喵爪桌伴使用 macOS 设备端本地离线语音识别唤醒词（如“你好汐汐，打开QQ音乐”），录音全程不出本机。",
    }
    with open(contents_dir / "Info.plist", "wb") as f:
        plistlib.dump(info_plist, f)
    (contents_dir / "PkgInfo").write_text("APPL????", encoding="utf-8")

    print("[5/5] Ad-hoc signing complete app bundle & verifying strict signature...")
    subprocess.run(
        ["/usr/bin/codesign", "--force", "--deep", "--sign", "-", "--timestamp=none", str(app_bundle)],
        check=True,
    )
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app_bundle)],
        check=True,
    )

    print(
        f"OK: Built {app_bundle} (archs=[{bin_meta['archs']}], bin={bin_meta['size_kb']} KB, "
        f"icns={round(icns_path.stat().st_size / 1024.0, 1)} KB, embedded_web={embed_web_dir is not None})"
    )
    return bin_meta


def main() -> int:
    ap = argparse.ArgumentParser(description="Build macOS Universal Binary PawCompanion.app / 喵爪桌伴.app")
    ap.add_argument("--output-app", default=str(DEFAULT_APP_BUNDLE), help="Output .app bundle path")
    ap.add_argument("--embed-web-dir", default="", help="Optional staging web/ directory to embed inside Contents/Resources/web")
    args = ap.parse_args()

    out_app = Path(args.output_app).resolve()
    web_dir = Path(args.embed_web_dir).resolve() if args.embed_web_dir else None
    if web_dir is not None and not (web_dir / "game_c_paw_companion.html").is_file():
        raise FileNotFoundError(f"Missing game_c_paw_companion.html in --embed-web-dir: {web_dir}")

    build_macos_bundle(out_app, embed_web_dir=web_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
