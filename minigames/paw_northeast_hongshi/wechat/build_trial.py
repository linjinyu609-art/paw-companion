"""生成独立的微信体验工程，不改写共享的单机发行目录。"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import build_wechat_miniprogram as base

BOARD = "subpackages/board_mahjong"
ROUTE = "pages/hongshi_room/index"
PROJECT = "paw-hongshi-trial"


def insert_before(path, needle, fragment):
    source = path.read_text(encoding="utf-8")
    if source.count(needle) != 1:
        raise ValueError(f"请核对上游入口模板 {path.name} 中的 {needle}")
    base.write_text(path, source.replace(needle, fragment + needle))


def config(path, values):
    base.write_text(path, "module.exports = " + json.dumps(values) + ";\n")


def verify_base(mp):
    # 上游沙盒逐页运行固定的原生目录，且需要相邻的真实游戏注册表。
    registry = mp.parent / "minigames" / "registry.json"
    registry.parent.mkdir()
    verify = mp / "verify_wechat_miniprogram.py"
    shutil.copyfile(ROOT / "minigames" / registry.name, registry)
    shutil.copyfile(ROOT / "dist_wechat_miniprogram" / verify.name, verify)
    subprocess.run([sys.executable, str(verify)], check=True)
    verify.unlink()
    registry.unlink()
    registry.parent.rmdir()


def verify_overlay(mp):
    # 新页面的真实 JS、生命周期与云函数由 verify_trial.mjs 在打包前运行。
    app = json.loads((mp / "app.json").read_text(encoding="utf-8"))
    board = next(pkg for pkg in app["subpackages"] if pkg["root"] == BOARD)
    if board["pages"].count(ROUTE) != 1:
        raise ValueError("好友房路由应注册一次")
    for ext in ("js", "json", "wxml", "wxss"):
        page = (mp / BOARD / ROUTE).with_suffix("." + ext)
        text = page.read_text(encoding="utf-8")
        if not text.strip() or re.search(r"<web-view\b|<script\b|https?://", text, re.I):
            raise ValueError(f"请检查好友房原生页面 {page.name}")
    for entry in ("pages/home/index.wxml", BOARD + "/pages/hongshi/index.wxml"):
        if f'url="/{BOARD}/{ROUTE}"' not in (mp / entry).read_text(encoding="utf-8"):
            raise ValueError(f"缺少好友房入口 {entry}")
    files = [p for p in mp.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    main = sum(p.stat().st_size for p in files if p.relative_to(mp).parts[0] != "subpackages")
    if main > 1_800_000 or total > 25_000_000:
        raise ValueError(f"微信体验包超限 main={main}, total={total}")
    print(f"微信体验包 main={main}, total={total}")


def build(project, appid, env):
    if not hasattr(base.Image, "Quantize"):
        raise SystemExit("微信构建器需要 Pillow 9.1 或更新版本，请使用安装了对应依赖的 python3.11。")
    mp = project / "miniprogram"
    base.OUT_MP = mp
    base.build_all()
    verify_base(mp)
    app = json.loads((mp / "app.json").read_text(encoding="utf-8"))
    board = next(pkg for pkg in app["subpackages"] if pkg["root"] == BOARD)
    board["pages"].append(ROUTE)
    base.write_json(mp / "app.json", app)
    page = mp / BOARD / "pages" / "hongshi_room"
    page.mkdir()
    for ext in ("js", "wxml", "wxss"):
        shutil.copyfile(HERE / ("render_table." + ext), page / ("index." + ext))
    base.write_json(page / "index.json", {"navigationBarTitleText": "东北红十 · 好友房"})
    config(page / "config.js", {"env": env})
    url = "/" + BOARD + "/" + ROUTE
    insert_before(mp / "pages/home/index.wxml", '<view class="quick-list">', f"""
    <navigator class="btn-rose" style="margin:18rpx 0" url="{url}">东北红十 · 好友房　2–4 人联机</navigator>
    """)
    insert_before(mp / BOARD / "pages/hongshi/index.wxml", '<view class="top-strip">', f"""
  <navigator class="btn-rose" style="margin-bottom:16rpx" url="{url}">和朋友玩 · 创建或加入房间</navigator>
  """)

    fn = project / "cloudfunctions" / "hongshiRoom"
    fn.mkdir(parents=True)
    shutil.copyfile(HERE / "build_function.js", fn / "index.js")
    for name in ("build_room.js", "build_service.js"):
        shutil.copyfile(HERE.parent / "multiplayer" / name, fn / name)
    shutil.copyfile(mp / BOARD / "cores" / "hongshi_core.js", fn / "hongshi_core.js")
    config(fn / "config.js", {"appId": appid})
    base.write_json(fn / "package.json", {
        "name": "paw-hongshi-room", "version": "1.0.0", "main": "index.js",
        "dependencies": {"wx-server-sdk": "4.0.3"}
    })

    # 沿用原工程对主包、分包、语法与单机页面的自检，再把开发工具配置移到工程根。
    (mp / "《微信开发者工具3步扫码真机玩说明.txt》").unlink()
    cfg = mp / "project.config.json"
    settings = json.loads(cfg.read_text(encoding="utf-8"))
    cfg.unlink()
    settings.update(appid=appid or "touristappid", projectname=PROJECT,
                    description="喵爪桌伴 · 东北红十好友房体验工程",
                    miniprogramRoot="miniprogram/", cloudfunctionRoot="cloudfunctions/")
    settings["setting"]["urlCheck"] = True
    base.write_json(project / cfg.name, settings)
    verify_overlay(mp)
    shutil.copyfile(HERE / "build_trial.md", project / "README.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--appid", default="", help="小程序 AppID，不填仅供本地查看")
    parser.add_argument("--env", default="", help="微信云开发环境 ID")
    args = parser.parse_args()
    if args.appid and not re.fullmatch("wx[0-9a-fA-F]{16}", args.appid):
        parser.error("请填小程序 AppID，不要填 AppSecret")
    if args.env and (not args.appid or not re.fullmatch("[a-zA-Z0-9_-]{1,80}", args.env)):
        parser.error("请同时提供有效的小程序 AppID 和云环境 ID")
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / PROJECT
        build(project, args.appid, args.env)
        subprocess.run(["node", str(HERE / "verify_trial.mjs"), str(project)], check=True)
        out = HERE / "build_trial.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(project.rglob("*")):
                if path.is_file():
                    bundle.write(path, path.relative_to(tmp))
    print("微信开发者工具导入解压后的工程根目录：", out)
    if not args.env:
        print("本次为未配置云环境的预览包，联机需补齐 --appid 和 --env。")


if __name__ == "__main__":
    main()
