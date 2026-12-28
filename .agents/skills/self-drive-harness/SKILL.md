---
name: self-drive-harness
description: >-
  Benchmark 与验收结果导向的通用 Agent 自驱动框架（Harness Engineering）。适用于科研论文与工程项目的长程自主推进，
  最大化减少人机沟通成本，同时通过不可篡改考卷哈希锁、Default-FAIL 自测闭环、多模型跨家族交叉验证、
  实时日期锚定调研与硬停机门禁，确保自驱动安全、防刷分、可追溯。
---

# 自驱动驾驭框架（`self-drive-harness`）

本技能吸收 Anthropic Harness（极简宪法 + `verify` 自测闭环 + 定期规则瘦身）、OpenAI Harness（规则下沉到脚本硬门禁）、Karpathy `autoresearch`（考卷只读 + Git 原子留存/回滚 + 完整分母）与 METR 反刷分实证，确立**“目标对齐一次 → 内部全自动闭环 → 交叉验证放行 → 仅红线中断人”**的工作模式。

---

## 一、 四层模型路由与交叉验证矩阵

| 职责层级 | 适用任务 | 指定模型 / 组合 | 硬约束 |
| :--- | :--- | :--- | :--- |
| **规划与决策层** | 总目标拆解、架构设计、验收/Benchmark 制定、重大方向拍板 | **Carbon + Opus 5.5** 共同决策（重大节点加 **gpt-6.3-astra** 三家族盲评） | 各自独立读中性简报，互不看草稿；显式要求“独立思考，不盲从其他 Agent 的警告” |
| **验收与裁判层** | 里程碑验收、防刷分核查、论文/代码终审、放行下一阶段 | **多 Agent 交叉验证**：`Carbon`、`Opus 5.5`、`gpt-6.3-astra` 中至少 **2 个异构家族**（重大节点 **3 家族**） | **谁干活谁不审**；**Default-FAIL**，必须对照只读验收脚本或逐条原始数据独立重算；任一 `BLOCK` 即打回重修（最多 2 轮，仍分歧则停机报人） |
| **执行层（按难度分流）** | 编码实现、实验运行、数据清洗、修 Bug、自测闭环 | • **明确且简单** → `gpt-6.1-sol`<br>• **明确但高难度**（核心算法/硬核优化/复杂 Bug）→ `gpt-6.3-astra` | 严禁修改锁定考卷；每次提交必须通过 `verify` 自测闭环；变好 commit、变差回滚，成功与失败/OOM 全部记账 |
| **调研与汇报层** | 前沿 Survey、阶段汇总、对人汇报与拍板简报 | • **对人汇报** → `Carbon` 或 `Neon`<br>• **Survey 调研** → **强制先调工具查系统当前日期** | 调研必须锚定当前日期检索近 12–24 个月最新工作；汇报先给结论、再列待拍板、最后附带样本量与区间的证据 |

> **模型 ID 适配注记**：若底层调用脚本（如 `scripts/agents/call_gpt.py`）当前白名单尚为 `gpt-6-astra`，先核验接口可用模型 ID 后平滑升级为 `gpt-6.3-astra`；规则层按能力档位路由，不绑死过期版本号。

---

## 二、 自驱动五条宪法红线（脚本硬执行，不只靠 Prompt）

所有门禁统一由零依赖脚本 [harness_gate.py](./scripts/harness_gate.py) 落盘校验（状态目录 `mailbox/self_drive/<run_id>/`）：

1. **考卷不可篡改（Immutable Oracle）**
   - 启动时用 `harness_gate.py init` 锁死评估脚本、Benchmark、单元测试或盲测清单的 SHA-256 哈希。
   - 每次迭代验收前运行 `harness_gate.py check-oracle`；执行层擅改考卷或降低阈值即判违规阻断。
2. **默认失败 + 自破坏式 `verify` 闭环（Default-FAIL）**
   - 严禁凭口头声称“已完成”。每轮必须跑端到端验证命令，且主动构造边界/异常/重复运行等“试图搞坏它”的用例。
   - `harness_gate.py record-iter` 拒绝在 `verify_exit_code != 0` 或考卷哈希失配时记为 `keep`。
3. **版本原子化与完整分母（Keep/Revert + Full Denominator）**
   - 指标提升且通过自测 → 原子 `git commit` 记 `keep`；退化、无提升或崩溃 → 自动回滚记 `discard` / `crash`。
   - 所有尝试（含失败、超时、OOM）必须保留在 `iterations.jsonl`，严禁删失败行虚报均值。
4. **硬预算与硬停机（仅 4 类情形打断人）**
   - 启动时锁死 `max_rounds`、`max_consecutive_no_gain`、`max_gpu_hours`。触发上限或连续无进展自动输出 `STOP_AND_ESCALATE`。
   - **平时全自动推进，只在 4 类情形打断负责人**：① 需修改最终目标/验收标准；② 触及预算上限；③ 不可逆删除、外发或敏感权限；④ 交叉验证 2 轮仍阻断或连续卡死。
5. **Survey 实时日期锚定 + 规则定期瘦身（Date Anchor & Doctor）**
   - 任何文献/技术 Survey 启动前**必须先执行系统日期命令**（如 `date "+%Y-%m-%d"`），写入报告头部并据此限定近 12–24 个月检索窗口。
   - 定期运行 `harness_gate.py doctor` 体检规则文件与技能目录：清理针对旧模型的保姆式零碎补丁，只保留顶层原则、硬红线与可执行自测闭环。

---

## 三、 标准自驱主循环（科研与工程通用）

1. **一次对齐与锁卷**：确认目标、验收命令、预算上限与只读考卷路径 → 运行 `harness_gate.py init`（自动抓取实时日期与考卷 SHA-256）。
2. **调研锚定（如涉及新方案）**：先查实时日期，衔接 `method-survey-bakeoff` 完成跨范式调研与现有场景比选。
3. **规划盲评**：`Carbon + Opus 5.5`（重大方向加 `gpt-6.3-astra`）独立出方案并合并执行计划。
4. **自治执行环**：按难度派发 `gpt-6.1-sol` 或 `gpt-6.3-astra` 循环执行：
   `改解法区 → 跑 verify 自测（含边界找茬） → check-oracle 核验考卷 → record-iter 记账 → 升则 commit / 降则 rollback`，直至达标或触发硬停机。
5. **跨家族交叉验收**：执行方以外的 `≥ 2` 个异构家族（重大节点 3 家族）盲审并独立重算原始数据 → `harness_gate.py check-votes` 通过即自动放行；若 `BLOCK`，打回自动修复（≤ 2 轮）。
6. **汇报交付**：由 `Carbon` 或 `Neon` 输出简明大白话终局汇报（结论、关键指标与区间、改动与验证证据、待拍板项）。

---

## 四、 常用门禁命令

```bash
# 1. 初始化自驱任务并锁死只读考卷与系统当前日期
python3 .agents/skills/self-drive-harness/scripts/harness_gate.py init \
  --run-id <run_id> --goal "<量化目标>" --oracle <eval_script_or_test_path> \
  --max-rounds 12 --max-no-gain 3 --max-gpu-hours 4.0

# 2. 核验考卷未被篡改（防 Reward Hacking）
python3 .agents/skills/self-drive-harness/scripts/harness_gate.py check-oracle --run-id <run_id>

# 3. 记账单轮迭代并判定是否触发硬停机
python3 .agents/skills/self-drive-harness/scripts/harness_gate.py record-iter \
  --run-id <run_id> --round 1 --executor-model gpt-6.1-sol --status keep \
  --metric 0.842 --verify-cmd "pytest -q" --verify-exit-code 0 --commit abc1234 --note "baseline fix"

# 4. 校验多 Agent 跨家族交叉验证票决（做审分离 + 独立重算 + 零阻断）
python3 .agents/skills/self-drive-harness/scripts/harness_gate.py check-votes \
  --run-id <run_id> --votes-file mailbox/self_drive/<run_id>/votes.json --tier standard

# 5. 定期体检项目规则与 Skill 膨胀度（Rule Pruning）
python3 .agents/skills/self-drive-harness/scripts/harness_gate.py doctor
```
