# AGENTS.md — 喵爪桌伴 (PAW COMPANION) AI 辅助协同开发总纲

本仓库支持团队成员使用 Antigravity、Cursor、Claude Code、Codex 等 AI 编程助手协同研发。AI 助手在修改代码前请遵守以下架构约定：

1. **零写冲突沙盒分工**：
   - 新增或修改单款棋牌/麻将/微游戏时，**仅在 `minigames/<game_id>/` 目录与 `minigames/registry.json` 内工作**，无需修改宿主 `game_c_paw_companion.html`。
   - 新建小游戏前请先阅读：
     - [.agents/skills/minigame-plug-and-play-sdk/SKILL.md](.agents/skills/minigame-plug-and-play-sdk/SKILL.md)（`PawMiniGameBridge/v1` 单次握手幂等协议与安全限幅结算）
     - [.agents/skills/minigame-juice-audio-qa/SKILL.md](.agents/skills/minigame-juice-audio-qa/SKILL.md)（零版权 WebAudio 程序化音效合成与万局蒙特卡洛数值验平）
2. **一核多端（严禁在 `game_core.mjs` 引用 DOM）**：
   - 每款游戏的 `game_core.mjs` 必须保持 100% 纯 JavaScript 状态机（不得调用 `window`、`document`、`HTMLElement`、`localStorage`），确保同一套规则引擎可由 `build_wechat_miniprogram.py` 直接编译为原生微信小程序 CommonJS 模块。
3. **微信小程序包体与原生铁律**：
   - `dist_wechat_miniprogram/` 严禁使用 `<web-view>`、严禁外链远程脚本或音频 MP3；
   - 主包总体积必须 **`<= 1.80 MB`**（便于微信开发者工具免云端直接生成真机预览二维码），总包 `<= 25.0 MB`。
4. **安全与提交前自检**：
   - 严禁在任何文件中写入 API Key、Token 或硬编码服务器 IP；
   - 每次交付或提交前请运行 `python3 scripts/verify_collab_ci.py`，确认输出 `COLLAB_CI_VERDICT: PASS`。
5. **长程自驱动与跨模型验收闭环**：
   - 遵循 [.agents/skills/self-drive-harness/SKILL.md](.agents/skills/self-drive-harness/SKILL.md)：锁死只读考卷（如 `scripts/verify_collab_ci.py`、`verify_balance_mc.py`）哈希防篡改、执行 `Default-FAIL` 自测闭环与跨家族交叉验证（规划 `Carbon + Opus 5.5`；执行 `简单=gpt-6.1-sol / 高难=gpt-6.3-astra`；汇报 `Carbon / Neon`；Survey 强制先查系统当前日期）。
   - **R3 接管注记（2026-12-27）**：PawAuto R3 由 DeepSeek Harness 主控会话（`lead`）+ Agent Teams 接手，契约见工作区 `mailbox/specs/paw/loop_contract_deepseek_r3.json`，状态见 `mailbox/infra/paw_auto/deepseek_r3_state.json`。修改任何代码前仍须遵守上述写作用域与提交前 `python3 scripts/verify_collab_ci.py` 门禁。
