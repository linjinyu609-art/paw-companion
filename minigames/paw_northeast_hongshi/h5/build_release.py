"""构建可直接本机启动的 H5 试玩包和独立的 CloudBase HTTP 云函数 V2 包。"""
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

HERE = Path(__file__).resolve().parent
GAME = HERE.parent

# 二维码完全在浏览器本地生成，不把房间号或内网地址交给第三方服务。
def prepare_qr():
    dest = HERE / "build_qr.mjs"
    if dest.exists():
        return
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["npm", "install", "--prefix", tmp, "--cache", str(Path(tmp) / "cache"),
                        "--no-audit", "--no-fund", "--ignore-scripts", "qrcode-generator@2.0.4"], check=True)
        copyfile(Path(tmp) / "node_modules/qrcode-generator/dist/qrcode.mjs", dest)


def bundle(cloud):
    out = HERE / ("build_cloudbase.zip" if cloud else "build_local.zip")
    root = "" if cloud else "paw-hongshi/"
    with ZipFile(out, "w", ZIP_DEFLATED) as dest:
        def add(file):
            dest.write(file, root + "hongshi/" + file.relative_to(GAME).as_posix())

        for file in ("game_core.mjs", "multiplayer/build_room.js", "multiplayer/build_service.js",
                     "h5/build_server.mjs", "h5/build_store.mjs", "h5/build_qr.mjs",
                     "h5/render_table.mjs", "h5/render_index.html", "h5/render_teahouse.webp",
                     "h5/render_table.css"):
            add(GAME / file)
        for name in ("avatar_cat", "avatar_fox", "avatar_whale", "joker_cat_king", "card_back_tanghulu_paw",
                     "red_ten_ruby_crown"):
            add(GAME / "assets" / (name + ".png"))
        dest.write(GAME.parent / "shared/paw_audio_juice.mjs", root + "shared/paw_audio_juice.mjs")
        dest.write(HERE / "build_guide.md", root + "README.md")
        dest.write(HERE / "build_notices.md", root + "CREDITS.md")

        if cloud:
            add(HERE / "build_cloud.mjs")
            dest.writestr("package.json", json.dumps({
                "name": "paw-hongshi-web", "private": True, "version": "1.0.0",
                "scripts": {"start": "node hongshi/h5/build_cloud.mjs"},
                "dependencies": {"@cloudbase/node-sdk": "4.2.4"}
            }, indent=2))
            entry = ZipInfo("scf_bootstrap")
            entry.create_system = 3
            entry.external_attr = 0o100755 << 16
            dest.writestr(entry, "#!/bin/bash\nexec node hongshi/h5/build_cloud.mjs\n")
        else:
            add(HERE / "build_local.mjs")
            dest.write(HERE / "build_start.command", root + "启动东北红十.command")
    with ZipFile(out) as z:
        assert z.testzip() is None
    print(out.name, out.stat().st_size, "bytes")


if __name__ == "__main__":
    prepare_qr()
    subprocess.run(["node", "--test", str(HERE / "verify_h5.mjs")], check=True)
    bundle(False)
    bundle(True)
