# 萌爪算数屋·二十四点（`paw_twentyfour`）

《喵爪桌伴 PAW COMPANION》第 20 款独立小游戏（H5 / 桌面版）。暖色水彩治愈风 24 点算术屋：4 张 1–10 的奶油数字牌，每张恰好用一次，只用 `+ − × ÷` 与括号，精确凑出 24。零内购、零涉赌、纯单机离线可玩。

## 一、玩法与交互

- **规则**：4 张 1–10 整数牌（可重复）各用一次；中间结果允许分数（如 `3 ÷ 4 = 3/4`），必须用精确有理数判定；除零非法；最后一张牌恰为 24 即通关。
- **两数合并交互**：先点第一张牌（左操作数，徽标 ①），再点第二张牌（右操作数，徽标 ②），然后点 `＋ − × ÷` 合体成一张带公式的新牌；牌数 4 → 3 → 2 → 1，3 步完成。再点已选牌可取消；点第三张牌会替换第二张。
- **撤销 / 重做 / 清空 / 提示 / 换题 / 档位切换**：无限撤销与重做；清空恢复 4 张初始牌（保留尝试与提示计数）；提示给出「后继仍可解」的下一步（高亮先/后两张牌与对应运算符；同一局面再按一次提示显示完整思路；走进无解分支时只建议撤销，不产生无解后继）；换题优先切到本档未解过的题；三档随时切换。
- **零挫败**：选错、除零、终局非 24 均不扣分、不锁死，温柔提示 + 可撤销/清空/换题；失败不结算，完成后才发 `PAW_MINIGAME_RESULT`。
- **结算**：`score = coins × 10`；`coins = clamp(14 + 档位(0/6/12) + 用时(≤20s:18 / ≤40s:12 / ≤70s:7 / ≤120s:3 / 否则 0) + 提示(0:14 / 1:8 / 2:3 / ≥3:0) + 干净尝试(≤3:6 / ≤5:3 / 否则 0), 5, 80)` → 实际区间 **14–64**；`fish = clamp(1 + 零提示(1) + 用时≤45s(1) + 巧思档(1), 0, 5)` → 实际 **1–4**；`loveDelta = clamp(5 + floor(coins/12), 1, 25)` → **6–10**；完成即发贴纸 `sticker_paw_twentyfour`（奶油算数屋·二十四点贴纸）。
- **三档分层（确定性可复核）**：108 道题、三档各 36 道、四数组合两两不重复。
  - 入门 `starter`：存在整数中间值解，且规范解数 ≥ 5（多种思路热身）；
  - 进阶 `advanced`：存在整数中间值解，且规范解数 2–4（解法精炼、需一步巧思）；
  - 巧思 `clever`：规范解数 = 1（唯一解法，含全部 **10** 道必须使用分数中间值的题）。
- **穷举事实（写入 `BANK_META`）**：715 种无序可重复 1–10 四数组合中，**可解 566**、有整数中间值解 **556**、**必须使用分数中间值 10**（`1,3,4,6` / `1,4,5,6` / `1,5,5,5` / `1,6,6,8` / `2,4,10,10` / `2,5,5,10` / `2,7,7,10` / `3,3,7,7` / `3,3,8,8` / `4,4,7,7`）、无解 149。因“必用分数”仅 10 组，无法单独支撑 36 题一档，故进阶=整数解且规范解数 2–4，巧思=规范解数 1（含全部 10 道必用分数题）；该口径已获派单方 PAW-MG-222 确认并写入题库元数据、README、报告与 G0–G4。
- **规范解定义**：把 4 张牌合并为表达式二叉树（+ − × ÷，− 与 / 按左右有序）；+ 与 × 做结合律展平、按规范键字典序排序后左结合重建（交换律+结合律规范化）；− 与 / 保留有序。规范键为 S 表达式（如 `(/ 6 (- 1 (/ 3 4)))`），`solutionCount` 为去重后精确等于 24 的规范表达式个数。

## 二、界面与多端

- **暖色水彩治愈风**：奶油/蜜桃/抹茶/竹青配色、圆润数字牌、猫爪纸纹、三萌娘头像陪伴（汐汐/奶橘/雪团，随 `PAW_HOST_INIT.charId` 切换）、蜜桃雪兔与抹茶猫爪水彩小摆件、胜利彩屑与参考解法。
- **视口**：600×448 宽桌、380×420 紧凑浮窗、390×844 手机竖屏均零横向滚动、零裁切；数字牌/运算符/撤销/重做/清空/提示/换题/档位/静音/弹窗按钮触控热区均 ≥44×44 CSS px，零遮挡；关键文字实测最低对比度 5.61:1。
- **桥接**：`../shared/paw_bridge_sdk.mjs` 的 `createPawBridge({ gameId:"paw_twentyfour", version:"1.0.0", title:"萌爪算数屋·二十四点" })`；首次握手 + 重复 `PAW_HOST_INIT` 幂等（不重发 READY、不重发牌）；`Tab` 老板键收起并暂停计时；`muted:true` 时 0 振荡器启动。
- **离线音效**：复用 `../shared/paw_audio_juice.mjs` 的 `PawSynthAudio`（木琴选牌、五声音阶合并、气泡撤销/换题、星光提示、胜利和弦），零外部音频/CDN/字体/图片请求。
- **合规**：0 抢焦点、0 alert、0 window.open、0 外部请求、0 内购/涉赌词；本地存档仅保存本游戏 `solvedIds / bestScore / stickerUnlocked / lastTier` 四个小字段。

## 三、文件说明

| 文件 | 说明 |
| :--- | :--- |
| `game_core.mjs` | 100% 纯逻辑零 DOM：精确有理数 `{n,d}`、规范解枚举、表达式递归下降解析/验证、两数合并状态机（撤销/重做/清空/提示）、计分与安全限幅、状态序列化；零第三方依赖 |
| `puzzles_bank.mjs` | 自动生成的 108 道题库 + `BANK_META`（715/566/556/10/149、分层口径、抽样规则）+ 全部规范解 |
| `build_bank.mjs` | 题库确定性生成器（穷举 715 组合 → 按分层判据均匀抽样 → 校验唯一性） |
| `core_probe.mjs` | JSON stdin/stdout 探针，供独立 Python 验证器与比选脚本调用核心（只做确定性函数调用与状态回放） |
| `verify_solver.py` | 独立 Python `fractions.Fraction` 验证器（不复制 JS 逻辑）：715 组合对拍、题库全量、非法表达式拒绝、200 随机题、500 组操作序列/4874 步状态对拍、奖励公式、10,000 次延迟压测；输出 `solver_report.json` 与 `python_oracle_715.json` |
| `simulate_mc.mjs` | 固定种子 20261227 的 10,000 局 × 4 策略模拟（求解器内心推理 / 求解器+提示 / 随机合法 / 随机+撤销重试）：得分比、可恢复卡壳、死局、规则违例、奖励帽与提示延迟；输出 `mc_report.json` 与 `mc_balance_report.json` |
| `build_twentyfour_sprites.py` | 4× 超采样水彩精灵构建：新绘封面 `twentyfour_cream_house_cover.png`、贴纸 `sticker_paw_twentyfour.png`；复用既有头像与两枚和菓子并明示来源；输出暗底 `#181c24` 质检拼图与逐精灵绿溢 JSON（实测 0.000%） |
| `verify_e2e_play.mjs` | 无头 Chrome 真实点击 E2E：600×448 / 380×420 / 390×844 三视口审计、桥接幂等、除零拒绝、撤销/重做/清空、提示真实点击完成两局并结算、静音合规、Tab 老板键、巧思档分数题提示；输出 `e2e_ux_telemetry.json` 与截图 |
| `index.html` + `assets/` | 独立可玩入口与水彩精灵（7 枚 PNG，全部相对 `./assets/...` 自包含） |
| `README.md` | 本文件 |

## 四、自检命令与结果（北京时间 2026-12-27）

```bash
cd paw_companion/minigames/paw_twentyfour
node --check game_core.mjs && node --check puzzles_bank.mjs && node --check core_probe.mjs && node --check simulate_mc.mjs && node --check verify_e2e_play.mjs
python3 verify_solver.py     # PASS
node simulate_mc.mjs         # PASS
node verify_e2e_play.mjs     # PASS
python3 build_twentyfour_sprites.py  # 7 精灵绿溢 0.000%
# 官方门禁（仓库根目录）
python3 scripts/checks/paw_verify_gate.py --mode minigame --game-id paw_twentyfour --require-compact-380x420 --require-wide-600x448 --dispatch-id PAW-MG-222 --ready-json mailbox/reports/minigames/r3/PAW-MG-222/READY.json --output-json mailbox/reports/minigames/r3/PAW-MG-222/gate_audit.json
python3 scripts/checks/run_all.py
```

- **求解/验证**：715 组合 JS↔Python 一致 **715/715**（可解 566 / 整数 556 / 必用分数 10 / 无解 149；规范解键 digest 相同）；题库 108 题 469/469 条解全过、0 结构错误；非法表达式 32 例（26 非法）0 误收；200 随机题一致 200/200、200 非法扰动 0 误收；500 组操作序列 4874 步状态逐步一致、undo 恢复错误 0、提示无解后继 0、重做/清空/序列化往返/奖励公式 0 失配；10,000 次求解 P95 **0.54ms**、提示 P95 **0.52ms**（目标 ≤100ms）。
- **万局模拟**：4 策略各 10,000 局、同一出题计划；求解器内心推理完成率 **100%**、均分 **513.67**；随机合法完成率 **0.48%**、均分 2.664 → 得分比 **192.82x**（目标 ≥2.0x）；求解器+提示均分 397.57 → **149.24x**；对随机+撤销重试（完成率 5.84%）仍 **18.12x**；已结算 coins 32–64、未完成不结算（可撤销/换题，可恢复卡壳如实计为 `recoverableDeadEndRounds`）；**死局 0、规则违例 0**；提示调用 P95 0.33ms（60,000 次）。
- **E2E**：0 运行时异常 / 0 控制台错误 / 0 404 / 0 外部请求 / 0 非 GET / 0 IAP 涉赌词 / 0 抢焦点 / 0 alert / 0 window.open；`duplicateReadySpam=0`、`handPreserved=true`（100 次重复 `PAW_HOST_INIT`）；真实点击提示解完入门 `(1,1,3,6)` 与进阶 `(1,1,4,9)` 两局并各结算一次（coins 35 / 44，贴纸 `sticker_paw_twentyfour`）；巧思 `(1,3,4,6)` 提示为分数步 `3 ÷ 4 = 3/4` 且不改牌面；静音期间 0 振荡器、取消静音后音效可用、再静音恢复 0；Tab 收起期间计时暂停 0ms；三视口滚动尺寸=视口、触控最小 44×44、零重叠/零裁切、最低对比度 5.61:1；输入反馈 P95 1.3ms、提示计算 P95 1.3ms。
- **精灵**：7 枚 PNG（2 新绘 + 3 头像复用 + 2 和菓子复用）暗底 `#181c24` 绿溢 0 像素（0.000%）。
- **算法比选**：`mailbox/bakeoffs/paw_twentyfour_solver_r3/` 完成 G0–G4 文档 + 8 方法 × 715 组合同源实测；`bakeoff_gate.py check --stage G4` 全过（G0–G4 PASS，DECISIONS.md 主题已由 lead 追加）。
- **官方门禁**：`paw_verify_gate.py --mode minigame --game-id paw_twentyfour --require-compact-380x420 --require-wide-600x448 --dispatch-id PAW-MG-222 --ready-json ... --output-json ...` → **VERDICT: PASS**（0 异常/0 404/0 IAP、`duplicateReadySpam=0`、`handPreserved=true`、双视口 `fitsWithoutHorizontalClip=true`、`run_all.py PASS`）；四合一技能门禁 `verify_minigame_gate.py --mode game` → **MINIGAME_GATE_VERDICT: PASS**（7/7 精灵绿溢 0.000%）。
- **待 lead 集成复跑**：`verify_collab_ci.py` 全量当前仅因 `dist_wechat_miniprogram/` 仍是旧 19 款构建（registry 已 20 款，微信按契约保持 11 款原生、不新增第 20 款原生页）而报 catalog/计数不匹配；需 lead 重编微信/H5/双端绿色包后复跑。本游戏目录自身语法、零 DOM、密钥/个人路径扫描 0 问题。

## 五、已知边界与说明

- 用时/奖励采用确定性公式；单局中位时长约 26–30s（万局模拟声明的人类思考时间模型），供心流与奖励档位校准，非真实玩家采样。
- 题库存档只记已解题目 id，重玩旧题仍可正常结算；经济防刷由宿主侧统一处理。
- 微信小程序不新增第 20 款原生页（保持 11/19 诚实范围），本作作为 H5/桌面第 20 款由 registry 动态发现；未修改主 HTML、构建脚本、其他 19 款游戏与 `dist_*`。
- 精灵复用来源：`avatar_whale/cat/fox.png` 来自 `paw_study_sudoku`（同源于 `paw_bamboo_gomoku`）；`decor_matcha_paw.png` / `decor_peach_bunny.png` 来自 `paw_pastry_link` 的 `pastry_02_matcha_paw.png` / `pastry_10_peach_bunny.png`；新绘两枚为 `twentyfour_cream_house_cover.png` 与 `sticker_paw_twentyfour.png`，均通过暗底绿溢质检。
