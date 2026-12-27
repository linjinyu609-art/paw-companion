# 🐾 喵爪桌伴 PAW COMPANION（v1.6.0：19 款小游戏 + 8 项日常陪伴系统 + 9 款水彩秋千 + 三角色桌宠 + 一核多端）

零内购、零涉赌、零远程服务器依赖的治愈系跨端单机作品集：**三位吉卜力水彩动物萌娘（🐳汐汐 / 🐱奶橘 / 🦊雪团）透明桌面陪伴 + Apple 级柔雾香槟金轻奢流光 UI（黑曜石鎏金猫爪徽章、全定制线性 SVG 微标、圆形微缩水彩头像、深曜石珍珠对话气泡）+ Live2D 级灵动坐秋千系统（9 款季节/本命色系坐秋千 + 5 款可开关角落小地景）+「你好汐汐」本地离线语音唤醒与桌面快捷助手 + 温馨小窝插花养鱼 + 后花园种花垂钓 + 253 道动物科学冷知识 + 19 款地方扑克/麻将/棋类/解谜微游戏 + 8 项陪伴与效率系统**，一套纯逻辑内核同时驱动 **Web / macOS 右下角透明挂件 / Windows 10·11 透明托盘挂件 / 原生微信小程序 / 手机触屏 H5**。

---

## 一、 v1.6.0 本版亮点

- **19 款小游戏全量上线**：在原有 9 款地方棋牌/休闲基础上新增 10 款——每日一分钟·萌爪残局、萌爪点心铺·午后连连看、萌爪果园·六十步合果、萌爪湘味·十六张跑得快、萌爪草甸·扫雷寻花、萌爪竹庭·五子棋、萌爪巷口·猫车华容道、萌爪书房·六九数独、萌爪粮仓·经典斗地主、萌爪画室·像素数织。
- **8 项日常陪伴与效率系统**：喵伴专注钟、温柔喝水与护眼提醒、离线花园小帮手、今日三件事与喵爪日结卡、氛围组合与 6 只隐藏访客、老友记忆簿、默契避让安静工位、喵爪四季拼布与共创手账。
- **多端矩阵诚实透明**：桌面端 / 手机 H5 / 双端绿色包 = **19/19 款全量可玩**；原生微信小程序 = **11/19 款原生可玩**（其余 8 款请打开桌面端或手机 H5 体验，小程序不再显示点不开的入口）。
- **发版产物**：H5 掌上版约 `4.94 MiB`；原生微信小程序主包约 `0.30 MB`（硬限 `<= 1.80 MB`）、总包约 `0.96 MB`；macOS / Windows 免安装绿色包约 `22.75 MB / 22.01 MB`（均 `<= 30 MB`）。

---

## 二、 同事首次拉取代码 30 秒极速上手

```bash
# 1. 克隆仓库并进入目录
git clone https://github.com/linjinyu609-art/paw-companion.git
cd paw-companion

# 2. 一键开启本地提交前防呆钩子（防密钥泄漏 + JS 语法自检）并跑通全栈自检
bash scripts/setup_git_collab.sh
```

> **想免编译直接下载最新双端绿色包试玩？** 直接前往本仓库右侧 [**Releases 下载页**](https://github.com/linjinyu609-art/paw-companion/releases/latest) 下载 `喵爪桌伴_Windows_免安装绿色版.zip` 或 `喵爪桌伴_macOS_免安装绿色版.zip`，完整解压后双击即可运行！

### 四种本地运行与调试方式

| 运行端 | 启动方式 | 适用场景 |
| :--- | :--- | :--- |
| **1. 电脑浏览器实时开发预览** | `python3 no_cache_http_server.py` 后访问 `http://localhost:8972/game_c_paw_companion.html` | 调试主窝/花园、语音助手意图面板或单独打开 `minigames/<game_id>/index.html` 调新游戏 |
| **2. 微信小程序真机扫码玩** | 打开「微信开发者工具」→ 导入 `dist_wechat_miniprogram` 目录（AppID 选**测试号**）→ 点顶部「预览」扫码 | 自己或同事手机微信直接扫码玩原生可玩的 11 款与桌宠/小窝/花园/题库（主包仅 `0.30 MB`） |
| **3. 手机触屏 H5 局域网直玩（19 款全量）** | `bash dist_mobile_h5/手机局域网扫码即玩启动器.sh` | 同一 Wi-Fi 下手机浏览器或微信链接直开，支持全部 19 款小游戏与完整陪伴系统 |
| **4. macOS / Windows 纯透明桌面挂件与语音助手** | Mac 跑 `bash dist_macos/launch_paw_companion.sh --rebuild`（`Option+Space` 唤出助手）；Windows 双击 `dist_windows\build_and_run_windows.bat` 一键原生编译启动（`Alt+Space` 唤出助手）；重打双端绿色包跑 `python3 dist_portable/build_portable_all.py` | 右下角纯透明穿透陪伴 + 喊“你好汐汐，打开QQ音乐”本地离线唤醒 + 一键切换三角色 + 19 款小游戏全量游玩 |

---

## 三、 仓库目录速览（物理隔离 · 多人并行零合并冲突）

```text
paw_companion/
├── game_c_paw_companion.html        # 桌面陪伴 + 8 项陪伴/效率系统 + 9 款坐秋千物理装扮 + 语音助手 + 温馨小窝 + 后花园 主程序
├── swings_clean/                    # 9 款手绘水彩角色坐秋千与 5 款主题角落小地景精抠 PNG 资产包
├── visitors_clean/                  # 6 只吉卜力水彩隐藏访客精灵
├── assistant_nlu.mjs                # 零依赖模糊拼音同音唤醒词匹配（西西/希希=汐汐）+ 零注入桌面意图槽位引擎
├── trivia_verified.json             # 253 道科学核查动物冷知识题库
├── minigames/                       # 【多人并行零冲突区】每款游戏独立一个子目录！
│   ├── registry.json                # 19 款已上线游戏注册清单（宿主与 H5/小程序动态读取）
│   ├── shared/                      # PawMiniGameBridge/v1 沙盒通信 SDK、离线合成音效、软萌麻将渲染器
│   ├── _template/                   # 新建小游戏的开箱样板
│   ├── paw_northeast_hongshi/       # ♥️ 萌爪东北红十·亮牌找朋友
│   ├── paw_sichuan_mahjong/         # 🀄 萌爪川麻·血战血流
│   ├── paw_shanxi_koudian/          # 🀅 晋韵萌爪·山西硬扣点
│   ├── paw_hunan_paodekuai/         # 🃏 萌爪湘味·十六张跑得快
│   ├── paw_doudizhu/                # 🎴 萌爪粮仓·经典斗地主
│   ├── paw_reversi/                 # ♟️ 萌爪森林·翻转棋
│   ├── paw_bamboo_gomoku/           # 🎋 萌爪竹庭·五子棋
│   ├── paw_study_sudoku/            # 🔢 萌爪书房·六九数独
│   ├── paw_pixel_nonogram/          # 🎨 萌爪画室·像素数织
│   ├── paw_cat_jam/                 # 🚗 萌爪巷口·猫车华容道
│   ├── paw_meadow_mines/            # 🌼 萌爪草甸·扫雷寻花
│   ├── paw_fruit_merge/             # 🍑 萌爪果园·六十步合果
│   ├── paw_pastry_link/             # 🍡 萌爪点心铺·午后连连看
│   ├── paw_daily_puzzle/            # ⏱️ 每日一分钟·萌爪残局
│   ├── paw_solitaire/               # 🌸 四季花园·花果纸牌接龙
│   ├── paw_color_cards/             # 🎴 小窝茶会·彩爪接龙牌
│   ├── paw_shell_post/              # 🐚 月光贝壳邮局
│   ├── paw_cloud_hop/               # ☁️ 云端星光跳跳岛
│   └── paw_garden_tea/              # 🫖 花园午后·双杯花果茶
├── build_wechat_miniprogram.py      # 一键把纯内核编译进原生微信小程序（11/19 原生页面 + 无 DOM 沙盒自检）
├── dist_wechat_miniprogram/         # 原生微信小程序工程包（含 verify_wechat_miniprogram.py 验收器）
├── build_mobile_h5.py               # 一键生成手机触屏自适应 H5 掌上版（19 款全量）
├── dist_mobile_h5/                  # 手机触屏 H5 静态发行包
├── dist_macos/                      # macOS 原生透明 NSPanel + WKWebView 挂件源码 (PawCompanionApp.swift)
├── dist_windows/                    # Windows 10/11 原生 WebView2 + NotifyIcon 托盘挂件源码 (PawCompanionWin.cs)
├── dist_portable/                   # 双系统 <=30MB 免安装绿色压缩包构建与沙盒验收脚本
├── .agents/skills/                  # AI 辅助开发技能规范（Cursor / Antigravity / Claude Code 自动识别）
├── CONTRIBUTING.md                  # 同事分工协作、新增小游戏步骤与分支 PR 指南
└── AGENTS.md                        # AI 辅助协同开发总纲
```

---

## 四、 提交代码前的一键自检命令

```bash
python3 scripts/verify_collab_ci.py
```

输出 `COLLAB_CI_VERDICT: PASS` 即代表：零密钥/个人路径泄漏、全部 HTML/JS 零语法错误、题库与注册表结构合法、且微信小程序无 DOM 沙盒页面与包体门禁全部跑通！

> 新增或修改单款小游戏请只在 `minigames/<game_id>/` 与 `minigames/registry.json` 内工作，核心规则必须放在 100% 无 DOM 的 `game_core.mjs`；详细分工见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [AGENTS.md](AGENTS.md)。微信小程序本轮定位为“兼容维护 + 11 款原生可玩”，棋牌正式上架审批风险较高，不纳入 v1.6.0 交付前提。
