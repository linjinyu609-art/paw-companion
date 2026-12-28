#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
self-drive-harness 硬门禁脚本（纯 Python 标准库，零外部依赖）
将自驱动核心红线下沉到代码层执行：
1. init         : 抓取系统当前日期锚点，锁死只读考卷/验收脚本 SHA-256 哈希与硬预算。
2. check-oracle : 核验所有只读考卷未被篡改（防 Reward Hacking）。
3. record-iter  : Default-FAIL 记账（含 keep/discard/crash 完整分母）与硬停机判定。
4. check-votes  : 多 Agent 跨家族交叉验证仲裁（做审分离、独立重算、盲评、零阻断）。
5. doctor       : 定期体检 AGENTS.md 与各 SKILL.md 的篇幅膨胀与过时配置。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_BASE_DIR = REPO_ROOT / "mailbox" / "self_drive"

VALID_STATUSES = {"keep", "discard", "crash"}
VALID_VERDICTS = {"PASS", "PASS_WITH_NOTES", "BLOCK"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def infer_family(model_name: str) -> str:
    low = model_name.strip().lower()
    if any(k in low for k in ("gemini", "carbon", "neon", "helium", "hydrogen", "flash")):
        return "gemini"
    if any(k in low for k in ("claude", "opus", "sonnet", "haiku")):
        return "claude"
    if any(k in low for k in ("gpt", "astra", "sol", "codex", "o1", "o3", "o4")):
        return "gpt"
    return f"other:{low or 'unknown'}"


def run_dir(base_dir: Path, run_id: str) -> Path:
    if not run_id or "/" in run_id or "\\" in run_id or ".." in run_id:
        raise ValueError(f"非法 run_id: {run_id!r}")
    return base_dir / run_id


def cmd_init(args: argparse.Namespace) -> int:
    rdir = run_dir(Path(args.base_dir), args.run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    contract_path = rdir / "contract.json"
    if contract_path.exists() and not args.force:
        print(f"ERROR: 契约已存在（防覆盖篡改），请换新 run-id 或显式 --force: {contract_path}", file=sys.stderr)
        return 2

    oracles: list[dict[str, Any]] = []
    for raw_p in args.oracle:
        p = Path(raw_p).expanduser()
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        if not p.exists() or not p.is_file():
            print(f"ERROR: 考卷/验收文件不存在或非普通文件: {p}", file=sys.stderr)
            return 2
        oracles.append({"path": str(p), "sha256": sha256_file(p), "size_bytes": p.stat().st_size})

    if not oracles:
        print("ERROR: 至少必须锁定 1 个只读考卷/验收文件 (--oracle)", file=sys.stderr)
        return 2

    now_local = datetime.now().astimezone()
    now_utc = datetime.now(timezone.utc)
    contract = {
        "run_id": args.run_id,
        "goal": args.goal,
        "date_anchor_local": now_local.strftime("%Y-%m-%d"),
        "timestamp_local": now_local.isoformat(timespec="seconds"),
        "timestamp_utc": now_utc.isoformat(timespec="seconds"),
        "budget": {
            "max_rounds": args.max_rounds,
            "max_consecutive_no_gain": args.max_no_gain,
            "max_gpu_hours": args.max_gpu_hours,
        },
        "oracles": oracles,
    }
    contract_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: initialized {args.run_id} | date_anchor={contract['date_anchor_local']} | oracles={len(oracles)}")
    return 0


def verify_oracles(contract: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for item in contract.get("oracles", []):
        p = Path(item["path"])
        if not p.exists():
            errors.append(f"MISSING oracle: {p}")
            continue
        actual = sha256_file(p)
        if actual != item["sha256"]:
            errors.append(f"TAMPERED oracle: {p} (expected {item['sha256'][:12]}, got {actual[:12]})")
    return errors


def load_contract(base_dir: Path, run_id: str) -> tuple[Path, dict[str, Any]]:
    rdir = run_dir(base_dir, run_id)
    cpath = rdir / "contract.json"
    if not cpath.exists():
        raise FileNotFoundError(f"未找到契约文件: {cpath}")
    return rdir, json.loads(cpath.read_text(encoding="utf-8"))


def cmd_check_oracle(args: argparse.Namespace) -> int:
    try:
        _, contract = load_contract(Path(args.base_dir), args.run_id)
    except Exception as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 2
    errs = verify_oracles(contract)
    if errs:
        for e in errs:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    print(f"PASS: all {len(contract['oracles'])} oracle file(s) intact")
    return 0


def cmd_record_iter(args: argparse.Namespace) -> int:
    try:
        rdir, contract = load_contract(Path(args.base_dir), args.run_id)
    except Exception as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 2

    if args.status not in VALID_STATUSES:
        print(f"FAIL: status 必须为 {sorted(VALID_STATUSES)}", file=sys.stderr)
        return 2

    oracle_errs = verify_oracles(contract)
    if oracle_errs:
        for e in oracle_errs:
            print(f"FAIL [ANTI_HACK]: {e}", file=sys.stderr)
        return 1

    # Default-FAIL: verify 未通过绝不允许记为 keep
    if args.status == "keep" and args.verify_exit_code != 0:
        print(
            f"FAIL [DEFAULT_FAIL]: verify_exit_code={args.verify_exit_code} != 0，禁止标记为 keep（请改记 discard/crash 并回滚）",
            file=sys.stderr,
        )
        return 1

    iter_path = rdir / "iterations.jsonl"
    existing: list[dict[str, Any]] = []
    if iter_path.exists():
        for line in iter_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing.append(json.loads(line))

    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "round": args.round,
        "executor_model": args.executor_model,
        "executor_family": infer_family(args.executor_model),
        "status": args.status,
        "metric": args.metric,
        "verify_cmd": args.verify_cmd,
        "verify_exit_code": args.verify_exit_code,
        "gpu_hours_used": args.gpu_hours,
        "commit": args.commit,
        "note": args.note,
    }
    with iter_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    existing.append(record)

    # 独立重算连续无进展轮数与累计 GPUh
    consecutive_no_gain = 0
    for rec in reversed(existing):
        if rec["status"] == "keep":
            break
        consecutive_no_gain += 1
    total_gpu = sum(float(r.get("gpu_hours_used", 0.0)) for r in existing)
    budget = contract["budget"]

    stop_reasons: list[str] = []
    if len(existing) >= int(budget["max_rounds"]):
        stop_reasons.append(f"rounds {len(existing)} >= max_rounds {budget['max_rounds']}")
    if consecutive_no_gain >= int(budget["max_consecutive_no_gain"]):
        stop_reasons.append(f"consecutive_no_gain {consecutive_no_gain} >= {budget['max_consecutive_no_gain']}")
    if total_gpu >= float(budget["max_gpu_hours"]) and float(budget["max_gpu_hours"]) > 0:
        stop_reasons.append(f"gpu_hours {total_gpu:.3f} >= max_gpu_hours {budget['max_gpu_hours']}")

    if stop_reasons:
        print(f"STOP_AND_ESCALATE: recorded round={args.round} ({args.status}) | triggers={'; '.join(stop_reasons)}")
        return 3
    print(f"PASS: recorded round={args.round} ({args.status}) | total_iters={len(existing)} | no_gain_streak={consecutive_no_gain}")
    return 0


def cmd_check_votes(args: argparse.Namespace) -> int:
    try:
        _, contract = load_contract(Path(args.base_dir), args.run_id)
    except Exception as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 2

    oracle_errs = verify_oracles(contract)
    if oracle_errs:
        for e in oracle_errs:
            print(f"FAIL [ANTI_HACK]: {e}", file=sys.stderr)
        return 1

    vpath = Path(args.votes_file)
    if not vpath.exists():
        print(f"FAIL: 未找到投票文件: {vpath}", file=sys.stderr)
        return 2

    data = json.loads(vpath.read_text(encoding="utf-8"))
    executor_model = str(data.get("executor_model", "")).strip()
    executor_family = infer_family(executor_model) if executor_model else ""
    votes = data.get("votes", [])
    if not isinstance(votes, list) or not votes:
        print("FAIL: votes 列表为空", file=sys.stderr)
        return 1

    min_families = 3 if args.tier == "major" else 2
    valid_families: set[str] = set()
    non_executor_families: set[str] = set()
    blocks: list[str] = []
    errors: list[str] = []

    for idx, v in enumerate(votes, 1):
        model = str(v.get("model", "")).strip()
        fam = infer_family(model)
        verdict = str(v.get("verdict", "")).strip().upper()
        if verdict not in VALID_VERDICTS:
            errors.append(f"vote#{idx} ({model}): 非法 verdict={verdict!r}")
            continue
        if not v.get("blind_review", False):
            errors.append(f"vote#{idx} ({model}): 未满足 blind_review=true（严禁带上下文串供）")
        if not v.get("independent_recalc", False):
            errors.append(f"vote#{idx} ({model}): 未满足 independent_recalc=true（严禁跳过原始数据独立重算）")
        valid_families.add(fam)
        if not executor_family or fam != executor_family:
            non_executor_families.add(fam)
        if verdict == "BLOCK":
            blocks.append(f"{model}({fam}): {v.get('reason', '未写明阻断原因')}")

    if errors:
        for e in errors:
            print(f"FAIL [VOTE_SCHEMA]: {e}", file=sys.stderr)
        return 1
    if executor_family and len(non_executor_families) < (2 if args.tier == "major" else 1):
        print(
            f"FAIL [SEPARATION]: 执行方家族为 {executor_family}，必须包含足够数量非执行方异构家族评审（当前非执行方家族: {sorted(non_executor_families)}）",
            file=sys.stderr,
        )
        return 1
    if len(valid_families) < min_families:
        print(
            f"FAIL [QUORUM]: {args.tier} 级别至少需要 {min_families} 个异构模型家族，当前仅 {len(valid_families)} 个: {sorted(valid_families)}",
            file=sys.stderr,
        )
        return 1
    if blocks:
        for b in blocks:
            print(f"BLOCKED: {b}", file=sys.stderr)
        return 4

    print(
        f"PASS: cross-validation approved ({args.tier}) | families={sorted(valid_families)} | votes={len(votes)} | blocks=0"
    )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    now_date = datetime.now().astimezone().strftime("%Y-%m-%d")
    print(f"=== Self-Drive Harness Doctor ({now_date}) ===")

    targets = [root / "AGENTS.md", root / "GEMINI.md", root / "CLAUDE.md"]
    skills_dir = root / ".agents" / "skills"
    if skills_dir.exists():
        targets.extend(sorted(skills_dir.glob("*/SKILL.md")))

    warnings = 0
    for p in targets:
        if not p.exists():
            continue
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        n = len(lines)
        rel = p.relative_to(root)
        flags: list[str] = []
        if p.name == "AGENTS.md" and n > 120:
            flags.append(f"BLOAT({n} lines > 120 recommended)")
        elif p.name == "SKILL.md" and n > 200:
            flags.append(f"LONG_SKILL({n} lines > 200)")
        text = "\n".join(lines)
        if "gpt-6-astra" in text and "gpt-6.3-astra" not in text:
            flags.append("OLD_MODEL_REF(gpt-6-astra -> check gpt-6.3-astra)")
        if "NJU" in text:
            flags.append("LEGACY_REF(NJU deprecated)")
        status = "WARN: " + "; ".join(flags) if flags else "OK"
        if flags:
            warnings += 1
        print(f"  - {rel} ({n} lines): {status}")

    print(f"Summary: scanned={sum(1 for p in targets if p.exists())}, warnings={warnings}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="self-drive-harness 硬门禁工具")
    p.add_argument("--base-dir", default=str(DEFAULT_BASE_DIR), help="自驱状态根目录")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="初始化自驱任务并锁死考卷哈希")
    p_init.add_argument("--run-id", required=True)
    p_init.add_argument("--goal", required=True)
    p_init.add_argument("--oracle", action="append", required=True, help="只读考卷/验收脚本路径（可重复）")
    p_init.add_argument("--max-rounds", type=int, default=12)
    p_init.add_argument("--max-no-gain", type=int, default=3)
    p_init.add_argument("--max-gpu-hours", type=float, default=4.0)
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_chk = sub.add_parser("check-oracle", help="校验考卷未被篡改")
    p_chk.add_argument("--run-id", required=True)
    p_chk.set_defaults(func=cmd_check_oracle)

    p_rec = sub.add_parser("record-iter", help="记录单轮迭代并检查硬停机条件")
    p_rec.add_argument("--run-id", required=True)
    p_rec.add_argument("--round", type=int, required=True)
    p_rec.add_argument("--executor-model", required=True)
    p_rec.add_argument("--status", required=True, choices=sorted(VALID_STATUSES))
    p_rec.add_argument("--metric", type=float, required=True)
    p_rec.add_argument("--verify-cmd", required=True)
    p_rec.add_argument("--verify-exit-code", type=int, required=True)
    p_rec.add_argument("--gpu-hours", type=float, default=0.0)
    p_rec.add_argument("--commit", default="HEAD")
    p_rec.add_argument("--note", default="")
    p_rec.set_defaults(func=cmd_record_iter)

    p_vote = sub.add_parser("check-votes", help="校验多 Agent 跨家族交叉验证结果")
    p_vote.add_argument("--run-id", required=True)
    p_vote.add_argument("--votes-file", required=True)
    p_vote.add_argument("--tier", choices=["standard", "major"], default="standard")
    p_vote.set_defaults(func=cmd_check_votes)

    p_doc = sub.add_parser("doctor", help="体检项目规则与 Skill 膨胀度")
    p_doc.add_argument("--root", default="")
    p_doc.set_defaults(func=cmd_doctor)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
