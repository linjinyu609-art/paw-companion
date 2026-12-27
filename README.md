# 🐾 喵爪桌伴 PAW COMPANION（v1.7.0：20 款小游戏 + 局域网同桌五子棋 + 8 项日常陪伴系统 + 9 款水彩秋千 + 三角色桌宠 + 一核多端）

零内购、零涉赌、零远程服务器依赖的治愈系跨端单机作品集：**三位吉卜力水彩动物萌娘（🐳汐汐 / 🐱奶橘 / 🦊雪团）透明桌面陪伴 + Apple 级柔雾香槟金轻奢流光 UI（黑曜石鎏金猫爪徽章、全定制线性 SVG 微标、圆形微缩水彩头像、深曜石珍珠对话气泡）+ Live2D 级灵动坐秋千系统（9 款季节/本命色系坐秋千 + 5 款可开关角落小地景）+「你好汐汐」本地离线语音唤醒与桌面快捷助手 + 温馨小窝插花养鱼 + 后花园种花垂钓 + 253 道动物科学冷知识 + 20 款地方扑克/麻将/棋类/解谜微游戏 + 8 项陪伴与效率系统 + 同 Wi-Fi 局域网双人五子棋「喵爪同桌」**，一套纯逻辑内核同时驱动 **Web / macOS 右下角透明挂件 / Windows 10·11 透明托盘挂件 / 原生微信小程序 / 手机触屏 H5**。

---

## 一、 v1.7.0 本版亮点

- **20 款小游戏全量上线**：在 v1.6.0 的 19 款基础上新增第 20 款 **《萌爪算数屋·二十四点》（`paw_twentyfour`）**——4 张 1–10 奶油数字牌各用一次，仅用 `+ − × ÷` 与括号、精确有理数凑出 24；108 道三档去重题库（入门 / 进阶 / 巧思各 36 道），支持两数合并、无限撤销/重做、后继仍可解的提示、换题与三档切换。
- **局域网同桌 · 同 Wi-Fi 双人五子棋（PAW-219 首期）**：把「同一 Wi-Fi 下手机访问本机静态 H5」升级为真正可互相落子的双人公开棋盘。首期仅《萌爪竹庭·五子棋》9×9（横/竖/斜 ≥5 连珠胜，81 格下满平局，黑方先手）；房主在电脑运行启动器开房，另一台手机/浏览器输入 6 位房码或打开本地链接入座；纯 Python 3 标准库 `room_server.py`，**零外网、零云服务器、零新增第三方依赖、默认不监听、不落盘房间数据**。**R2 精修**：新增「同桌小记」连续对弈天数与竹庭同桌徽章、一键复制邀请、以及胜/负/平各 4 条温暖结局文案。
- **诚实的多端矩阵**：桌面端 / 手机 H5 / 双端绿色包 = **20/20 款全量可玩**；原生微信小程序 = **11/20 款原生可玩**（其余 9 款——像素数织、斗地主、六九数独、猫车华容道、五子棋、扫雷寻花、十六张跑得快、六十步合果、二十四点——请打开手机 H5 或桌面端体验；小程序不再展示点不开的入口，只保留一行静态提示）。
- **局域网同桌安全边界**：仅限同一可信 Wi-Fi 的公开棋盘；仅 2 个席位（房主 / 来宾）；不含聊天、语音、观战、排行、积分、押注、账号、AI 托管与公网穿透；红十 / 麻将 / 斗地主等隐藏手牌游戏**不参与**局域网联机；不修改防火墙、不做 UPnP 端口映射；房主离开或关闭页面即结束房间。
- **发版产物实测（v1.7.0）**：
  - 手机 H5 掌上版约 **`5.77 MiB`**（20 款全量 + `lan_room/` 运行时含 `lan_notes.mjs` + 顶层三启动器）；
  - 原生微信小程序主包 **`303,582 B`（约 `0.30 MB`，硬限 `<= 1.80 MB`）**、总包 **`962,539 B`（约 `0.96 MB`，硬限 `<= 25 MB`）**；17/17 声明页全跑通、11/11 原生游戏结算、16/16 贴纸、0 web-view / 0 远程 URL / 0 SVG / 0 MP3；
  - macOS / Windows 免安装绿色包约 **`23.50 MB` / `22.74 MB`**（均 `<= 30 MB`），内含 20/20 小游戏与 `web/lan_room/`；
  - `scripts/verify_r3_release.py --with-ci` 139 项检查全过（含源码↔dist↔zip 逐文件 sha256 parity），`verify_collab_ci.py` 输出 `COLLAB_CI_VERDICT: PASS`。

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

### 五种本地运行与调试方式

| 运行端 | 启动方式 | 适用场景 |
| :--- | :--- | :--- |
| **1. 电脑浏览器实时开发预览** | `python3 no_cache_http_server.py` 后访问 `http://localhost:8972/game_c_paw_companion.html` | 调试主窝/花园、语音助手意图面板或单独打开 `minigames/<game_id>/index.html` 调新游戏 |
| **2. 微信小程序真机扫码玩** | 打开「微信开发者工具」→ 导入 `dist_wechat_miniprogram` 目录（AppID 选**测试号**）→ 点顶部「预览」扫码 | 自己或同事手机微信直接扫码玩原生可玩的 11 款与桌宠/小窝/花园/题库（主包仅 `0.30 MB`） |
| **3. 手机触屏 H5 局域网直玩（20 款全量）** | `bash dist_mobile_h5/手机局域网扫码即玩启动器.sh` | 同一 Wi-Fi 下手机浏览器或微信链接直开，支持全部 20 款小游戏与完整陪伴系统 |
| **4. 局域网同桌 · 同 Wi-Fi 双人五子棋** | `bash dist_mobile_h5/局域网同桌房间启动器.sh`（macOS 可双击 `.command`；Windows 双击 `dist_mobile_h5\局域网同桌房间启动器.bat`）；或 `python3 lan_room/room_server.py --root .` | 电脑开房、手机同 Wi-Fi 输入 6 位房码或打开终端 banner 地址对弈（默认 8977，占用自动 8978–8985；仅公开棋盘、默认不监听、需本机 Python 3） |
| **5. macOS / Windows 纯透明桌面挂件与语音助手** | Mac 跑 `bash dist_macos/launch_paw_companion.sh --rebuild`（`Option+Space` 唤出助手）；Windows 双击 `dist_windows\build_and_run_windows.bat` 一键原生编译启动（`Alt+Space` 唤出助手）；重打双端绿色包跑 `python3 dist_portable/build_portable_all.py` | 右下角纯透明穿透陪伴 + 喊“你好汐汐，打开QQ音乐”本地离线唤醒 + 一键切换三角色 + 20 款小游戏全量游玩；绿色包内 `web/lan_room/` 也可用本机 Python 3 开房 |

> **局域网同桌怎么玩**：在解压后的 `dist_mobile_h5/` 里运行 `局域网同桌房间启动器`（或直接 `python3 lan_room/room_server.py --root .`），终端会打印 `http://<本机局域网IP>:<端口>/lan_room/index.html`；电脑打开该地址点「开一间房」，手机连同一 Wi-Fi 后输入 6 位房码加入（或打开带 `?room=房码` 的本地链接，仅预填不自动加入）。仅限同一可信 Wi-Fi，明文 HTTP，请勿在公共 Wi-Fi 开放；房主离开/关闭页面即结束。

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
│   ├── registry.json                # 20 款已上线游戏注册清单（宿主与 H5/桌面/小程序动态读取）
│   ├── shared/                      # PawMiniGameBridge/v1 沙盒通信 SDK、离线合成音效、软萌麻将渲染器
│   ├── _template/                   # 新建小游戏的开箱样板
│   ├── paw_northeast_hongshi/       # ♥️ 萌爪东北红十·亮牌找朋友
│   ├── paw_sichuan_mahjong/         # 🀄 萌爪川麻·血战血流
│   ├── paw_shanxi_koudian/          # 🀅 晋韵萌爪·山西硬扣点
│   ├── paw_hunan_paodekuai/         # 🃏 萌爪湘味·十六张跑得快
│   ├── paw_doudizhu/                # 🎴 萌爪粮仓·经典斗地主
│   ├── paw_reversi/                 # ♟️ 萌爪森林·翻转棋
│   ├── paw_bamboo_gomoku/           # 🎋 萌爪竹庭·五子棋（亦为局域网同桌首期试点）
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
│   ├── paw_garden_tea/              # 🫖 花园午后·双杯花果茶
│   └── paw_twentyfour/              # 🧮 萌爪算数屋·二十四点（第 20 款，H5/桌面可玩）
├── lan_room/                        # 📡 喵爪同桌 · 同 Wi-Fi 双人五子棋（PAW-219 首期）
│   ├── room_server.py               #    Python 3 标准库 HTTP 房间服务 + 权威裁判 + 静态文件（默认不监听）
│   ├── index.html / lan_client.mjs  #    原生 HTML/CSS/ES Module 前端（开房/6 位房码/9×9 棋盘/重连/再来一局）
│   ├── assets/                      #    复用竹庭五子棋水彩精灵与音频模块（零外部下载资源）
│   ├── tests/                       #    服务端单测与双浏览器 E2E（不进入 H5/绿色包发行物）
│   └── 局域网同桌房间启动器.sh/.command/.bat  # 一键启动器（macOS / Linux / Windows）
├── build_wechat_miniprogram.py      # 一键把纯内核编译进原生微信小程序（11/20 原生页面 + 无 DOM 沙盒自检）
├── dist_wechat_miniprogram/         # 原生微信小程序工程包（含 verify_wechat_miniprogram.py 验收器）
├── build_mobile_h5.py               # 一键生成手机触屏自适应 H5 掌上版（20 款全量 + lan_room + 顶层启动器）
├── dist_mobile_h5/                  # 手机触屏 H5 静态发行包（含 lan_room/ 与局域网同桌房间启动器）
├── dist_macos/                      # macOS 原生透明 NSPanel + WKWebView 挂件源码 (PawCompanionApp.swift)
├── dist_windows/                    # Windows 10/11 原生 WebView2 + NotifyIcon 托盘挂件源码 (PawCompanionWin.cs)
├── dist_portable/                   # 双系统 <=30MB 免安装绿色压缩包构建与沙盒验收脚本（含 web/lan_room/）
├── scripts/verify_r3_release.py     # v1.7.0 发行物只读验收器（H5 20/20、微信 11/20、绿色包 20/20、LAN、负例）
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

v1.7.0 发版另有一键只读验收器（在最终重编后执行；可加 `--with-ci` 串联 CI，默认含悬空路由负例）：

```bash
python3 scripts/verify_r3_release.py --with-ci
```

输出 `R3_RELEASE_VERDICT: PASS` 即代表：H5 注册表/目录/入口 20/20 且 `lan_room/` 运行时、三顶层启动器齐备；`lan_room/` 源码与 H5 `dist_mobile_h5/lan_room/` 及双 zip 内 `web/lan_room/` 逐文件 sha256 parity 一致（含 `lan_notes.mjs`、不含 `tests/`）；微信小程序 catalog 11 款原生全部有真实页面且无死链（`h5_only=9`、`11/20`）；Mac/Win 绿色包 `minigames` 20/20、`web/lan_room/` 齐备、体积 `<=30 MB`、SHA256 与 manifest/SHA256SUMS 一致；并可拦截注入的悬空 `wxRoute` 假 PASS。

> 新增或修改单款小游戏请只在 `minigames/<game_id>/` 与 `minigames/registry.json` 内工作，核心规则必须放在 100% 无 DOM 的 `game_core.mjs`；详细分工见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [AGENTS.md](AGENTS.md)。微信小程序本轮定位为“兼容维护 + 11 款原生可玩”（全量 20 款中 11/20 原生，9 款仅 H5/桌面），棋牌正式上架审批风险较高，不纳入 v1.7.0 交付前提。局域网同桌首期仅覆盖公开棋盘五子棋，隐藏手牌类游戏联机另行立项。
