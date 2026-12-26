"""Package the exact browser allowlist plus the authoritative room and game modules."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MG = HERE.parent
HONGSHI = MG / "paw_northeast_hongshi"


def runtime_files():
    # The HTTP server and the zip builder must agree about the playable solo distribution.
    manifest = """
        import { fileURLToPath } from "node:url";
        import { app } from "./build_server.mjs";
        console.log(JSON.stringify([...app.files.values()].map(f => fileURLToPath(f))));
    """
    paths = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", manifest], cwd=HERE, text=True))
    files = {Path(p) for p in paths}
    for module in ["build_server", "build_match", "build_rooms", "build_duels", "build_mahjong"]:
        files.add(HERE / (module + ".mjs"))
    for game in ["northeast_hongshi", "sichuan_mahjong", "shanxi_koudian", "reversi", "color_cards", "garden_tea"]:
        files.add(MG / ("paw_" + game) / "game_core.mjs")
    for name in ["invariants", "solver", "tiles"]:
        files.add(MG / "shared/mahjong" / (name + ".mjs"))
    for name in ["multiplayer/build_room.js", "multiplayer/build_service.js", "h5/build_store.mjs", "h5/build_server.mjs"]:
        files.add(HONGSHI / name)
    return sorted(files)


def bundle(files, cloud):
    output = HERE / ("build_party_cloudbase.zip" if cloud else "build_party_local.zip")
    folder = "" if cloud else "paw-party/"
    entry = HERE / ("build_cloud.mjs" if cloud else "build_local.mjs")
    with ZipFile(output, "w", ZIP_DEFLATED) as dest:
        for f in [*files, entry]:
            dest.write(f, folder + f.relative_to(ROOT).as_posix())
        dest.write(HERE / "build_guide.md", folder + "README.md")
        dest.write(HONGSHI / "h5/build_notices.md", folder + "CREDITS.md")
        if not cloud:
            dest.write(HERE / "build_start.command", folder + "启动喵爪游戏厅.command")
        else:
            start = "node " + entry.relative_to(ROOT).as_posix()
            dest.writestr("package.json", json.dumps({
                "name": "paw-party-web", "private": True, "version": "1.0.0",
                "scripts": {"start": start}, "dependencies": {"@cloudbase/node-sdk": "4.2.4"}
            }, indent=2))
            script = ZipInfo("scf_bootstrap")
            script.create_system = 3
            script.external_attr = 0o100755 << 16
            dest.writestr(script, "#!/bin/bash\nexec " + start + "\n")
    with ZipFile(output) as z:
        assert z.testzip() is None
    print(output.name, output.stat().st_size, "bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--prepare", action="store_true", help="only install the offline QR library")
    args = cli.parse_args()
    runpy.run_path(str(HONGSHI / "h5/build_release.py"))["prepare_qr"]()
    if not args.prepare:
        subprocess.run(["node", "--test", "verify_party.mjs", "../paw_northeast_hongshi/h5/verify_h5.mjs"],
                       cwd=HERE, check=True)
        assets = runtime_files()
        bundle(assets, False)
        bundle(assets, True)
