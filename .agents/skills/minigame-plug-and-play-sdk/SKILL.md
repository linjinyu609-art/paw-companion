---
name: minigame-plug-and-play-sdk
description: >-
  构建与《喵爪桌伴 PAW COMPANION》零写冲突对接的独立沙盒棋牌、地方麻将及治愈微游戏时使用本技能。规范 minigames/<game_id>/ 物理隔离目录、无 DOM 纯逻辑 game_core.mjs（供网页、桌面端与微信小程序同源复用）、宽牌桌 600x448 与紧凑 380x420 双视口自适应、失焦零绘制休眠、Tab 老板键，以及 PawMiniGameBridge/v1 单次幂等握手与安全限幅结算协议。
---

# 小游戏零冲突沙盒与跨端桥接 SDK 技能（`minigame-plug-and-play-sdk`）

## 一、 标准沙盒目录结构

所有扩展棋牌、麻将与小游戏统一放在仓库根目录下的 `minigames/<game_id>/`：

```text
minigames/
├── registry.json                 # 游戏注册表（桌面端、手机 H5、微信小程序统一读取）
├── shared/
│   ├── paw_bridge_sdk.mjs        # PawMiniGameBridge/v1 协议（含单次初始化幂等锁与安全限幅）
│   ├── paw_audio_juice.mjs       # 零版权离线 WebAudio 合成音效与粒子套件
│   └── mahjong/                  # 通用麻将牌墙、向听求解器、零和账本校验与软萌果冻牌面渲染器
├── _template/
│   └── index.html                # 开箱即用的最小新游戏样板
└── <game_id>/
    ├── game_core.mjs             # 【核心】100% 零 DOM 纯逻辑状态机与 AI（可直编进微信小程序！）
    ├── index.html                # H5 / 桌面端 Canvas 2D 自适应入口（0 外部 CDN、0 404）
    ├── simulate_mc.mjs           # >=5,000 局蒙特卡洛策略区分度与零死锁验平脚本
    ├── mc_balance_report.json    # 蒙特卡洛验平结果报告
    └── assets/                   # 该游戏专属精抠透明 PNG 精灵图
```

## 二、 `PawMiniGameBridge/v1` 双向通信协议

1. **宿主 → 小游戏初始化（`PAW_HOST_INIT`）**：
   - 载荷字段：`{ charId: "whale"|"cat"|"fox", muted: boolean, loveLv: number, highScore: number, seed: number }`；
   - `paw_bridge_sdk.mjs` 已内置**单次初始化幂等锁**：同一局只应用首次 `seed` 并回发 `{ ackHostInit: true }`，防止重复握手冲掉正在进行的牌局。
2. **小游戏 → 宿主单局结算（`PAW_MINIGAME_RESULT`）**：
   - 调用 `bridge.submitResult({ score, coins, fish, loveDelta, unlockedStickerId, durationSec, completed })`；
   - 安全限幅：完成对局保底 `coins >= 5`、单局上限 `coins <= 80`、`fish <= 5`、`loveDelta <= 25`。
3. **双视口与宽牌桌支持**：
   - 四人麻将与扑克在 `registry.json` 中设置 `"category": "mahjong", "preferredPopoverSize": "wide"`，在桌面挂件自动展开 `600×448` 宽牌桌，同时兼容手机竖屏 `380×420` 双排大字手牌零横向溢出。
