# 🤝 同事多人协同开发指南（CONTRIBUTING.md）

欢迎一起开发《喵爪桌伴 PAW COMPANION》！为了让大家多人同时改代码**几乎不遇到 Git 合并冲突**，并能直接用 Cursor / Antigravity / Claude Code 等 AI 工具高效加新玩法，项目采用了**物理目录隔离 + 纯逻辑内核双端复用**架构。

---

## 一、 三条零冲突并行分工赛道

### 赛道 A：开发新棋牌 / 地方麻将 / 治愈小游戏（最推荐 · 100% 零冲突）
每个人新增一款游戏只需在 `minigames/` 下新建自己的专属文件夹 `minigames/paw_<新游戏英文名>/`，**完全不需要改主程序 `game_c_paw_companion.html`**：

1. **复制模板**：
   ```bash
   cp -R minigames/_template minigames/paw_guandan
   ```
2. **核心代码分层（一核多端）**：
   - 把发牌、规则判定、AI 决策与计分全部写进纯逻辑文件 **`game_core.mjs`**（**不要在 `game_core.mjs` 里写 `window` / `document` / `localStorage`**，这样同一个 `game_core.mjs` 既能跑网页和桌面版，也能被 `build_wechat_miniprogram.py` 一键编译进微信小程序！）；
   - 在 `index.html` 中调用 `../shared/paw_bridge_sdk.mjs` 的 `createPawBridge({ gameId, version, title, onInit })` 与 `../shared/paw_audio_juice.mjs` 的离线 WebAudio 合成音效；
   - 如果是四人牌桌/麻将，在 `registry.json` 中加上 `"category": "mahjong", "preferredPopoverSize": "wide"`，桌面右下角挂件点开时会自动舒展为 `620×496`（内嵌 `600×448`）宽牌桌！
3. **注册上线**：
   - 在 `minigames/registry.json` 的 `games` 数组追加一项元数据（桌面端、手机 H5 大厅会自动发现并挂载新游戏与新贴纸）。
4. **数值验平与自检**：
   - 编写 `simulate_mc.mjs` 跑 `>= 5,000` 局蒙特卡洛对局，确认 `0` 死锁、四人牌局零和（`sum === 0`）、单局奖励落在 `5 ~ 80` 萌爪币安全区间；
   - 若同步装入微信小程序与手机 H5，运行：
     ```bash
     python3 build_wechat_miniprogram.py
     python3 build_mobile_h5.py
     python3 scripts/verify_collab_ci.py
     ```

### 赛道 B：扩展萌娘互动、小窝家具、花园作物或冷知识题库
- **扩充动物冷知识题库**：编辑 `trivia_verified.json`（每题含 `q`, 3 个 `opts`, `ans` 索引 `0..2`, `fun` 科普解析, `tag` 分类），运行 `python3 build_wechat_miniprogram.py && python3 build_mobile_h5.py` 自动同步到小程序和手机版。
- **新增水彩头饰/花卉/游鱼**：透明 PNG 放入 `assets_nest_garden/`，确认深色底 `#181c24` 下边缘无绿幕杂边。

### 赛道 C：微信小程序 / 手机触屏 UI / Mac & Windows 客户端外壳优化
- **微信小程序构建器**：修改 `build_wechat_miniprogram.py` 后运行该脚本重新生成 `dist_wechat_miniprogram/`，并用 `python3 dist_wechat_miniprogram/verify_wechat_miniprogram.py` 验证主包 **`<= 1.80 MB`** 且无 `<web-view>` 与浏览器 DOM 残留。
- **桌面原生外壳**：Mac 端改 `dist_macos/PawCompanionApp.swift`，Windows 端改 `dist_windows/PawCompanionWin.cs`，测试通过后运行 `python3 dist_portable/build_portable_all.py` 即可生成双系统免安装 `.zip` 绿色包。

---

## 二、 Git 分支与合并约定

1. **首次克隆后必跑一次钩子安装**：
   ```bash
   bash scripts/setup_git_collab.sh
   ```
2. **分支命名建议**：
   - 新游戏/新功能：`feat/game-doudizhu`、`feat/hongshi-custom-rules`、`feat/wechat-lan-room`
   - 界面与手感优化：`polish/mahjong-sound`、`polish/mobile-landscape`
   - 问题修复：`fix/shanxi-baoting-tip`
3. **三条工程红线（由 pre-commit 与 CI 自动守护）**：
   - **零密钥入库**：严禁在代码、配置或文档里提交任何 API Key、Token、账号密码或硬编码私网/公网服务器 IP；
   - **零大体积二进制污染**：`.zip` 绿色发行包、`.app`、`.exe`、`.dll` 已列入 `.gitignore`，请通过 Release 附件或内网群分发打包成品，不要强行 `git add -f` 进仓库；
   - **纯粹买断单机体验**：界面与文案中不加内购充值或涉赌字眼，保持轻松治愈风格。
