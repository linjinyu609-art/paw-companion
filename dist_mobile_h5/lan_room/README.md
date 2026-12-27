# 喵爪同桌 · 同 Wi-Fi 双人五子棋（局域网房间服务）

> 《喵爪桌伴 PAW COMPANION》PAW-219 首期试点：把「同一 Wi-Fi 下手机访问本机静态 H5」升级为**真正能互相落子的双人公开棋盘对局**。
> 房主在电脑上一条命令开房，另一台手机/浏览器输入 6 位房码或打开本地链接入座；**零外网、零云服务器、零新增第三方依赖**。

本目录包含：

| 文件 | 说明 | 负责方 |
| --- | --- | --- |
| `room_server.py` | Python 3 标准库 HTTP 房间服务（协议 + 权威裁判 + 静态文件服务） | lan-server |
| `tests/test_room_server.py` | 标准库自动化测试（全生命周期、100 盘参考比对、重连、TTL、安全、CLI），输出 JSON 报告 | lan-server |
| `README.md` | 本文件（启动、手机加入、协议、安全边界、故障排查） | lan-server |
| `局域网同桌房间启动器.sh` / `.command` / `.bat` | 一键启动器（macOS / Linux / Windows） | lan-server |
| `index.html` / `lan_client.mjs` / `assets/` | 局域网同桌前端页面（ES Module，原生 HTML/CSS/JS） | lan-client |
| `tests/e2e_lan_gomoku.mjs` | 双浏览器上下文 E2E 测试 | lan-client |

只读参考（不修改）：`paw_companion/minigames/paw_bamboo_gomoku/game_core.mjs`（规则对齐来源）、`paw_companion/minigames/shared/paw_audio_juice.mjs`。

---

## 1. 环境要求

- **Python 3.9 及以上**（本机验证版本 3.9.18），**仅使用标准库**：`http.server`、`socketserver`、`secrets`、`ipaddress`、`subprocess`、`threading` 等，**零第三方依赖**（无 pip install 步骤）。
- 电脑与手机连接**同一个 Wi-Fi**（同一局域网、未开启 AP 隔离/访客网络隔离）。
- 不需要联网、不需要账号、不需要数据库；服务只在内存中保存房间状态，**不落盘任何房间/玩家/token 数据**。
- 默认**不监听**、不注册后台常驻服务、不修改系统防火墙、不做 UPnP 端口映射；只有显式运行启动器或 `room_server.py` 才会开启房间服务。

---

## 2. 快速开始

### 2.1 启动房间服务

三种方式任选其一（都在 `paw_companion/lan_room/` 或构建后的 `dist_mobile_h5/lan_room/` 目录下）：

```bash
# 方式 A：macOS 双击「局域网同桌房间启动器.command」，或终端执行：
bash 局域网同桌房间启动器.sh

# 方式 B：直接运行（推荐，可带参数）
python3 room_server.py
# 或：python3 room_server.py --host auto --port 8977

# 方式 C：Windows 双击「局域网同桌房间启动器.bat」（自动尝试 py -3，其次 python）
```

默认参数：`--host auto`、`--port 8977`、`--root <lan_room 的父目录>`、`--disconnect-ttl 120`、`--room-idle-ttl 1800`。

启动成功后终端会打印 banner（示例，`<lan-ip>` 为占位符，实际是自动探测到的本机私网 IPv4）：

```text
================================================================
🐾 喵爪同桌 · 同 Wi-Fi 双人五子棋（竹庭五子棋 9×9）
----------------------------------------------------------------
页面地址   : http://<lan-ip>:8977/lan_room/index.html
手机加入   : 手机连接与电脑相同的 Wi-Fi → 浏览器打开上面地址
             或由房主开房后，在手机输入 6 位房码加入（无需扫码）
房主操作   : 电脑打开上面地址 → 点「开一间房」→ 把 6 位房码告诉对方
             对方输入房码加入后，房主执黑先手，双方轮流落子实时同步
对局规则   : 9×9 棋盘；横/竖/斜连成 ≥5 子即胜（长连也算胜）；下满 81 格平局
再来一局   : 终局后双方都点「再来一局」即重开，先手互换（黑先→白先→黑先…）
停止服务   : 在此终端按 Ctrl+C（或关闭终端窗口）即可停止并释放端口
安全提醒   : 仅限同一可信 Wi-Fi 的公开棋盘；不含聊天与隐私数据；
             明文 HTTP，请勿在公共 Wi-Fi / 不可信网络开放本服务；
             房主离开或关闭页面即结束房间；请勿修改系统防火墙或做端口映射。
================================================================
```

- **房主**：在电脑浏览器打开 banner 里的「页面地址」→ 点「🏠 开一间房」→ 把 6 位房码告诉对方（或把带 `?room=房码` 的本地链接发给对方）。
- **手机/另一台电脑**：连接同一 Wi-Fi → 浏览器打开 banner 里的「页面地址」→ 输入 6 位房码 → 点「🚪 加入房间」。也可以直接打开房主复制给你的本地链接（`http://<lan-ip>:<port>/lan_room/index.html?room=房码`，页面只预填房码，不自动加入）。
- **停止**：在终端按 `Ctrl+C`（或关闭终端窗口）。服务会优雅退出并释放端口；房主点「离开房间」或关闭页面即结束房间。
- 如系统弹出防火墙询问，只允许「本地网络/专用网络」即可；本服务不会自行修改防火墙规则。

### 2.2 自动探测与绑定规则

- `--host auto`（默认）：按 RFC1918 私网口径（`192.168.*.*` / `10.*.*.*` / `172.16–31.*.*`）自动探测本机默认路由出口 IPv4，**只绑定该私有地址**；探测不到时**回退绑定 `127.0.0.1`** 并打印明确提示（此时仅本机可访问，手机无法加入）。
- 显式 `--host 127.0.0.1` / `--host localhost`：只绑定本机回环，仅供本机调试。
- 显式 `--host <lan-ip>`：仅接受私网 IPv4；**公网 IP、`0.0.0.0` 通配、IPv6 一律拒绝**（退出码 2，不会绑定）。
- `--port` 默认 8977；被占用时自动顺延尝试 `8978–8985`（共 9 个候选端口），并在 banner 打印实际端口与「端口已被占用，已自动顺延」提示；全部占用则报错退出（退出码 1）。
- 服务只监听单个 IPv4 地址；`/api/lan` 的 `ips` 返回实际绑定地址（仅用于展示/测试，不含敏感信息）。

---

## 3. 命令行参数

```text
python3 room_server.py [--port 8977] [--host auto|127.0.0.1|<lan-ip>] [--root <dir>]
                       [--disconnect-ttl 120] [--room-idle-ttl 1800]
                       [--join-ttl 300] [--rate-limit 30] [--rate-window 60]
                       [--cleanup-interval 0.25]
```

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--host` | `auto` | `auto` 自动探测私网 IPv4（失败回退 `127.0.0.1`）；`127.0.0.1`/`localhost`；或明确私网 IPv4。拒绝公网/通配/IPv6。 |
| `--port` | `8977` | 首选端口；占用时顺延 `+1..+8`（默认即 8978–8985）；`0` 表示系统分配临时端口（仅测试用）。 |
| `--root` | `lan_room/` 的父目录 | 静态文件根目录；只服务 `<root>/lan_room/` 下的文件。仓库里即 `paw_companion/`，构建产物里即 `dist_mobile_h5/`。 |
| `--disconnect-ttl` | `120` | 席位 `lastSeen` 超过该秒数视为断线（见 §5.4）。可调短用于测试。 |
| `--room-idle-ttl` | `1800` | 房间内所有已入座席位均超过该秒数无活动 → 关闭回收（兜底规则）。 |
| `--join-ttl` | `300` | 创建后等待对手加入的最长秒数（契约「5 分钟未加入失效」）；测试可调短以覆盖 `ROOM_EXPIRED`。 |
| `--rate-limit` | `30` | 每个 IP 在限流窗口内允许的 `create` / `join` 次数（两个动作各自计数）；`0` 关闭（仅测试用）。 |
| `--rate-window` | `60` | 限流窗口秒数。 |
| `--cleanup-interval` | `0.25` | 后台清理线程扫描间隔秒数（最小 0.02）。 |

> 测试专用参数（`--join-ttl` / `--rate-limit` / `--rate-window` / `--cleanup-interval` / `--port 0`）为契约参数的向后兼容扩展，默认值下行为与契约完全一致。

---

## 4. 对局规则（权威裁判在服务端）

与 `paw_companion/minigames/paw_bamboo_gomoku/game_core.mjs` **完全一致**：

- 棋盘 9×9 共 81 格，`idx = row * 9 + col`（`0..80`，左上角为 `0`）；`board[idx]` 取值 `0=空、1=黑、2=白`。
- **黑方（颜色 1）先手**：房主固定执黑（`seat 0`），来宾固定执白（`seat 1`）。
- 横、竖、两条斜线任一方向连成 **≥5 子即胜**（**长连（6/7/…）也算胜**，无禁手）。
- 下满 81 格且无人获胜 → **平局**（`winner=0`、`endReason="draw"`）。
- 终局后 `currentColor` 保持在最后落子方（不再切换）；非终局落子后切到对方颜色。
- `winLine` 为按连珠顺序排列的格下标数组（含落子点），无连珠为 `[]`；胜利时与 `game_core.mjs::lineAt` 完全一致。
- **再来一局**：终局后双方各自点「再来一局」（都 ready）才重开；**先手互换**按「上一局起始色取反」轮换：第 1 局黑先（`currentColor=1`）→ 第 2 局白先（`currentColor=2`）→ 第 3 局黑先……不是简单 `3 - currentColor`（避免白方获胜时先手不换）。
- 不做悔棋、AI 托管、观战、聊天、排行、积分、押注、第三人入座、隐藏手牌游戏。

---

## 5. 协议与接口（`paw-lan-v1`，HTTP 短轮询）

- 所有 `/api/*` 响应均为 JSON：成功 `{ok:true, ...}`，失败 `{ok:false, error:"<错误码>", message:"<中文提示>", state?}`。
- 所有 API 响应带 `Cache-Control: no-store`、`Pragma: no-cache`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`Permissions-Policy`；**从不返回 `Access-Control-Allow-Origin`**（不开放跨域读）。
- 请求体必须是 UTF-8 JSON 对象，**上限 8192 字节**（超过返回 `413 PAYLOAD_TOO_LARGE`）；服务端不强制校验 `Content-Type`，但 `X-Room-Token` 只能放在请求头，**不接受 query 里的 token**。
- 房码为 6 位 ASCII 数字字符串（`000000`–`999999`），由 `secrets.randbelow` 生成并避让现存/已关闭房间；`move/rematch/leave` 的 `body.code` 同时接受字符串或 `0..999999` 的整数（整数会补零为 6 位）。
- `token` 由 `secrets.token_urlsafe(24)` 生成（192 bit，32 个 URL-safe 字符），只出现在 `create`/`join` 的成功响应体里；`state`、错误响应、日志、磁盘均不包含 token。

### 5.1 接口一览

| 方法与路径 | 鉴权 | 请求 | 成功响应 |
| --- | --- | --- | --- |
| `GET /api/lan` | 无（仍需本机 Host/同源） | — | `{ok:true, protocol:"paw-lan-v1", gameId:"paw_bamboo_gomoku", port, ips:[boundIp]}` |
| `POST /api/room/create` | 无（按 IP 限流） | `{name?}`（可空 body） | `{ok:true, code, token, seat:0, state}`；新房间 `status:"waiting"`、`version:0`，房主执黑 |
| `POST /api/room/join` | 无（按 IP 限流） | `{code, name?}` | `{ok:true, code, token, seat:1, state}`；双方入座，`status:"playing"`、`version:1`、首局 `currentColor:1` |
| `GET /api/room/state?code=XXXXXX` | `X-Room-Token` | — | `{ok:true, state}`；刷新该席位 `lastSeen` |
| `POST /api/room/move` | `X-Room-Token` | `{code, idx, version}` | `{ok:true, state}`；落子并推进 `version` |
| `POST /api/room/rematch` | `X-Room-Token` | `{code}` | `{ok:true, state}`；记录该席位 ready；双方 ready 后重开 |
| `POST /api/room/leave` | `X-Room-Token` | `{code}` | 房主：`{ok:true}`（房间立即关闭）；来宾：`{ok:true, state}`（回 `waiting`） |

昵称 `name`：可选字符串，去除控制/格式字符、压缩空白后最多 16 字符；空/缺省用默认昵称（房主「汐汐」、来宾「奶橘」）；非字符串返回 `400 INVALID_BODY`；页面应以纯文本渲染，不要当 HTML 插入。

### 5.2 `state` 字段

```json
{
  "code": "123456",
  "gameId": "paw_bamboo_gomoku",
  "status": "playing",
  "board": [0, 0, "... 81 ints ..."],
  "currentColor": 1,
  "version": 3,
  "lastMoveIdx": 40,
  "winner": null,
  "winLine": [],
  "endReason": null,
  "seats": [
    {"seat": 0, "joined": true, "name": "汐汐", "online": true, "lastSeenAgoMs": 120},
    {"seat": 1, "joined": true, "name": "奶橘", "online": true, "lastSeenAgoMs": 95}
  ],
  "rematch": {"ready": []},
  "createdAt": 1767225600000,
  "hostSeat": 0,
  "finished": false,
  "movesCount": 1
}
```

- `status`：`"waiting"`（等待来宾/等待新一局）| `"playing"` | `"finished"` | `"closed"`。`closed` 只出现在「带合法 token 访问已关闭房间」的 `ROOM_CLOSED` 错误响应附带 `state` 中。
- `finished` 为派生便捷字段（`= status=="finished"`）；`movesCount` 为已落子数；`createdAt` 为服务器毫秒时间戳。
- `winner`：`null` 未终局/作废；`1` 黑（房主）；`2` 白（来宾）；`0` 平局。
- `endReason`：`null` | `"win"` | `"draw"` | `"disconnect"`（断线判负）| `"abandoned"`（对局中来宾离开，房间回 waiting）。
- `rematch.ready`：已确认再来一局的 `seat` 下标升序数组（`[0]`、`[1]`、`[0,1]`）。
- `seats[i].online`：已入座、未处于断线判负宽限、且最近 5 秒内有过带 token 的请求（`ONLINE_WINDOW_S=5s`）；客户端可见时请以 ≤1s 间隔轮询，隐藏页可降频。
- `seats[i].lastSeenAgoMs`：距最近一次带 token 请求的毫秒数；未入座时为 `null`。该字段随请求时刻变化，客户端比较两侧 state 摘要时应排除它。
- `state` **不含** token、IP、客户端地址或任何会话秘密；同一房间两个客户端拿到的 state 除 `lastSeenAgoMs` 外一致。

**`version` 递增规则（确定性）**：

| 事件 | version 变化 |
| --- | --- |
| 创建房间 | `0` |
| 来宾加入并开始新一局 | `+1`（首局后为 `1`） |
| 成功落子 | `+1` |
| 断线超时判负（`finished` + `disconnect`） | `+1` |
| 双方 ready 后重开 | `+1` |
| 来宾离开 / 席位失效（回 waiting） | `+1` |
| 单方 ready、非法请求、幂等重复 ready | **不变** |

### 5.3 落子校验顺序（任一失败都不改状态）

`POST /api/room/move` 依次校验：

1. 房码格式合法（`400 INVALID_CODE`）且房间存在（`404 ROOM_NOT_FOUND`）；
2. `X-Room-Token` 对应某个已入座席位（缺失/错误/已失效 → `401 BAD_TOKEN`）；房间已关闭 → `409 ROOM_CLOSED`；
3. 双方均已入座（否则 `409 ROOM_NOT_READY`）；
4. 房间未终局且 `status=="playing"`（已终局 → `409 GAME_OVER`；等待中 → `409 ROOM_NOT_READY`）；
5. 当前轮到该席位（`seat0=颜色1`、`seat1=颜色2`，否则 `409 NOT_YOUR_TURN`）；
6. `version` 为非负整数（否则 `400 INVALID_VERSION`）且等于 `state.version`（否则 `409 STALE_VERSION`）；
7. `idx` 为整数（否则 `400 INVALID_INDEX`）且在 `0..80`（否则 `400 OUT_OF_BOUNDS`）；
8. 目标格为空（否则 `409 CELL_OCCUPIED`）。

任一失败都**不改动** `board / version / currentColor / winner / winLine / endReason / lastMoveIdx / rematch`，并返回错误码；房间活跃且 token 有效时响应附带最新 `state` 供客户端重同步（客户端丢弃乐观落子即可）。重复提交/过期版本、终局后再落子、越权（用对方回合的 token）都会被幂等拒绝；带合法 token 的失败请求仍会刷新该席位 `lastSeen`（视为在线）。

`POST /api/room/rematch`：仅 `status=="finished"` 且双方均在座时可调用（否则 `409 GAME_NOT_OVER` / `409 ROOM_NOT_READY`）；重复调用幂等。第二位 ready 到达时立即重开：清空棋盘、`winner=null`、`winLine=[]`、`endReason=null`、`lastMoveIdx=-1`、`rematch.ready=[]`、先手按起始色取反轮换、`version+1`、`status="playing"`。

### 5.4 生命周期、重连与超时（默认值）

- 每次带合法 token 的请求（`state/move/rematch/leave`）都会刷新该席位 `lastSeen`；客户端在页面可见时轮询 `state`（建议 0.6–1.0s）。
- **断线超时**（`lastSeen` 超过 `--disconnect-ttl`，默认 120s；后台清理线程每 `--cleanup-interval` 检查一次，并在带 token 的请求进入时惰性检查）：
  - **对局中**：立即判定 `status="finished"`、`endReason="disconnect"`、`winner=对方颜色`、`winLine=[]`、`version+1`；掉线席位保留在座（`joined:true`、`online:false`）并获得额外一个 `disconnect-ttl` 的**重连宽限**——宽限内回来任意带 token 的请求即恢复在线，可查看结果/再来一局/离开。
  - **等待中或已终局**：席位失效；房主失效 → 房间立即关闭（`ROOM_CLOSED`）；来宾失效 → `seat1` 清空、清盘、回到 `waiting`（`endReason=null`、`version+1`）。上一段「对局中判负」的掉线席位在宽限结束后也按此规则处理：房主失效关房、来宾失效清席。
  - 同一时刻双方都超时：取最早掉线的一方判负；另一席位在后续扫描中按已终局规则处理（房主关房 / 来宾清席）。
- **创建后无人加入**：创建起 `--join-ttl`（默认 300s = 5 分钟）内没有来宾成功加入 → 房间失效。`join` 返回 `409 ROOM_EXPIRED`；房主带 token 访问返回 `409 ROOM_CLOSED`（附带 `status:"closed"` 的 state）。一旦有过来宾加入，此规则不再适用。
- **房间空闲回收**：房间内所有已入座席位超过 `--room-idle-ttl`（默认 1800s）都没有活动 → 关闭回收（`ROOM_CLOSED`）。默认 `room-idle-ttl > disconnect-ttl`，正常使用中由断线规则先行处理，此规则为兜底。
- **房主离开**：`POST /api/room/leave` 立即关闭房间并释放活跃资源（tombstone 仅保留 600s 用于返回 `ROOM_CLOSED`，到期彻底删除，之后查房码为 `404 ROOM_NOT_FOUND`）。来宾随后带原 token 请求 `state/move/rematch/leave` → `409 ROOM_CLOSED`（响应含 `state.status="closed"`）；`join` 该房码 → `409 ROOM_CLOSED`；错误/缺失 token → `401 BAD_TOKEN`。
- **来宾离开**：`seat1` 清空、token 立即失效（旧 token 后续请求 `401 BAD_TOKEN`）、棋盘清空、`rematch.ready=[]`、`status="waiting"`、`version+1`；若当时对局中则 `endReason="abandoned"`（`winner=null`、`finished=false`），若已终局则 `endReason=null`。房间保留等待新房客；新房客用同一 6 位房码加入后开始新的一局，先手轮换（第 1 局黑先 → 下一位来宾加入时白先 → 再下一位黑先…）。
- **再来一局**：双方都 ready 后先手互换（见 §4）；终局后若一方离开/超时，则不会重开。
- **进程退出**：`SIGINT`/`SIGTERM` 触发优雅退出（停止清理线程、关闭监听套接字、打印「服务已停止，端口已释放」），端口立即可被重新绑定。

### 5.5 错误码与 HTTP 状态

| HTTP | 错误码 | 典型场景 |
| --- | --- | --- |
| 400 | `INVALID_BODY` | 请求体不是 JSON 对象 / 字段类型错误 / 空 body / Content-Length 非法 / 分块传输 |
| 400 | `INVALID_CODE` | 房码不是 6 位数字（缺失、长度错误、含字母、越界整数等） |
| 400 | `INVALID_INDEX` | `idx` 非整数（字符串、小数、布尔、null 等） |
| 400 | `OUT_OF_BOUNDS` | `idx` 不在 `0..80` |
| 400 | `INVALID_VERSION` | `version` 非非负整数（字符串、小数、布尔、负数、缺失等） |
| 400 | `BAD_REQUEST` | 路径非法（NUL、反斜杠、畸形 URL/请求行） |
| 401 | `BAD_TOKEN` | 缺失/错误/已失效（离开后、房间关闭后宽限失效、其它房间）的 `X-Room-Token` |
| 403 | `BAD_ORIGIN` | `Origin` 存在但不等于本机 Origin，或 `Sec-Fetch-Site` 非 `same-origin`/`none` |
| 403 | `BAD_HOST` | `Host` 不是本机绑定地址/`127.0.0.1`/`localhost`（含端口） |
| 403 | `FORBIDDEN` | 静态路径试图通过 `..`、绝对路径、符号链接逃逸出 `<root>/lan_room/` |
| 404 | `ROOM_NOT_FOUND` | 房码格式正确但房间不存在（从未存在或 tombstone 已过期清理） |
| 404 | `NOT_FOUND` | 未知 `/api/*` 路由或静态文件不存在 |
| 405 | `METHOD_NOT_ALLOWED` | 方法不匹配（如 `GET /api/room/move`、`POST /api/room/state`、`OPTIONS` 预检） |
| 409 | `ROOM_FULL` | 已有两位玩家入座，第三位加入 |
| 409 | `ROOM_EXPIRED` | 房间创建后超过 `join-ttl` 仍无人加入（仅 `join` 返回） |
| 409 | `ROOM_CLOSED` | 房间已关闭（房主离开/超时、过期、空闲回收） |
| 409 | `ROOM_NOT_READY` | 对手尚未入座 / 等待中不能落子或重开 |
| 409 | `GAME_OVER` | 对局已终局仍尝试落子 |
| 409 | `GAME_NOT_OVER` | 对局尚未终局就调用 `rematch` |
| 409 | `NOT_YOUR_TURN` | 还没轮到该席位落子（含重复提交对方回合的旧动作） |
| 409 | `STALE_VERSION` | `version` 与 `state.version` 不一致（过期动作/重复提交） |
| 409 | `CELL_OCCUPIED` | 目标格已有棋子 |
| 413 | `PAYLOAD_TOO_LARGE` | 请求体超过 8192 字节 |
| 429 | `RATE_LIMITED` | 同一 IP 的 `create` 或 `join` 超过 `--rate-limit` 次/窗口；响应带 `Retry-After` 秒数 |
| 500 | `INTERNAL` | 预期外的服务端异常（不泄露细节；正常情况下不会出现） |

> 关闭房间后的 `state` 查询按契约返回 `409 ROOM_CLOSED`（不是 401）；`BAD_TOKEN` 仅用于真正无效/缺失的 token。`state` 查询缺少/非法 `code` 返回 `400 INVALID_CODE`。

### 5.6 静态文件服务

- 只服务 `<root>/lan_room/` 下的静态文件；`--root` 默认是 `lan_room/` 的父目录（仓库根 `paw_companion/` 或 `dist_mobile_h5/`）。
- `GET /` → `302` 到 `/lan_room/index.html`；`GET /lan_room` → `302` 到 `/lan_room/`；`GET /lan_room/` → `lan_room/index.html`。
- 其它任何路径（`/lan_room/../...`、`/minigames/...`、`/room_server.py`、根目录其它文件）一律拒绝；先对 URL 解码一次，再拒绝 `.`/`..` 段、NUL、反斜杠，最后用 `resolve()` 后的真实路径做包含校验（可拦截 `..` 与符号链接逃逸）。
- `.html` → `text/html; charset=utf-8`；`.mjs`/`.js` → `text/javascript; charset=utf-8`；`.css`、`.png`、`.svg`、`.mp3` 等按扩展名映射；未知扩展名 `application/octet-stream`。
- 静态响应带 `Cache-Control: no-cache`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: SAMEORIGIN`、`Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()`；不添加 CSP（避免限制前端内联样式/脚本）。
- 支持 `GET` 与 `HEAD`；不列目录、不提供目录索引、不支持 Range；POST 等其它方法返回 `405`。

---

## 6. 同源校验、限流与安全边界

### 6.1 同源 / Host 校验（仅 `/api/*`）

- `Host` 头必须属于：实际绑定地址、`127.0.0.1`、`localhost`（带实际端口，`:<port>`）；否则 `403 BAD_HOST`。
- `Origin` 头若存在，必须精确等于 `http://<上述之一>:<port>`；`Origin: null`、`https://`、其它端口/域名一律 `403 BAD_ORIGIN`；`Origin` 缺失（curl、同源 GET 等）允许。
- `Sec-Fetch-Site` 若存在只接受 `same-origin` / `none`，其它（`cross-site`、`same-site`）→ `403 BAD_ORIGIN`。
- 不返回任何 `Access-Control-Allow-Origin` / `Access-Control-Allow-Credentials` 头；`OPTIONS` 预检返回 `405`（无 CORS 头），浏览器跨域读/写均被拦截。
- `Sec-Fetch-*` / `Origin` 仅作为纵深防御；API 仍要求 `X-Room-Token` 才可操作房间，token 不出现在 URL 或日志中。

### 6.2 限流与请求大小

- `POST /api/room/create` 与 `POST /api/room/join` 按**对端 IP**（`client_address`，不信任 `X-Forwarded-For`）分别做固定窗口限流：默认每 60 秒各 30 次；超限 `429 RATE_LIMITED` + `Retry-After`。每次到达的请求（无论成功失败）都计数；窗口从该 IP 该动作的首次请求起算。
- `/api/room/state`、`/api/room/move`、`/api/room/rematch`、`/api/room/leave`、`/api/lan` 不参与 create/join 限流（轮询不会被误伤）。
- 请求体上限 8192 字节；`Content-Length` 缺失/非法/不完整、`Transfer-Encoding: chunked` 都会被拒绝；超限请求会先尽量读掉少量字节再回 `413` 并关闭连接，避免客户端写阻塞。

### 6.3 秘密、隐私与最小权限

- **房码**：`secrets.randbelow(1000000)` 生成 6 位数字，冲突自动重试；叠加 create/join 限流（30 次/分钟/IP），降低撞码与暴力枚举风险。仅 2 个席位、不泄露已存在房间列表。
- **token**：`secrets.token_urlsafe(24)` = 192 bit；只在 `create`/`join` 响应体返回；不写入任何日志、错误响应、state、URL、磁盘文件；比较使用 `secrets.compare_digest`。客户端应存 `sessionStorage`（刷新/短暂断网自动重连），不要放进 URL/书签/日志；离开房间或服务端返回 `ROOM_CLOSED` 后清空。
- **不落盘**：房间表 `RoomService.ROOMS` 仅在内存；无数据库、无日志文件、无遥测；进程退出即全部丢失。`tombstone` 仅在内存保留 600 秒（供 `ROOM_CLOSED`），随后删除。
- **stdout 脱敏**：只打印启动 banner、房间创建/关闭/过期/断线/拒绝（HTTP 状态 + 错误码 + 固定接口名）等生命周期信息；**不打印 token、请求体、完整 URL/查询串、客户端 IP、请求头**。HTTP 访问日志被关闭；异常只打印异常类型名，不打印 traceback/请求内容。
- **不访问外网 / 不读无关文件**：仅本机路由/网卡探测（`socket` UDP connect 路由查询与 `ifconfig`/`ip`/`ipconfig` 系统网络配置输出）与静态文件读取；无 DNS/HTTP 出站、无 UPnP、不改防火墙、不常驻。
- **公开棋盘**：不含聊天、账号、隐藏手牌、语音、观战、排行、积分、押注；页面带 `Permissions-Policy` 禁用摄像头/麦克风/定位等；仅建议在同一可信 Wi-Fi 使用，**明文 HTTP**，不要在公共 Wi-Fi/不可信网络开放，不要映射到公网。
- **服务端默认不监听**：只有用户显式运行启动器/`room_server.py` 才启动；`Ctrl+C`/关闭窗口即停止并释放端口。

> 明确的非目标/安全边界：本服务不是公网对战服务，不含 TLS/账号体系/防 DDoS/观战/跨网中继；同一局域网内拥有网络抓包能力的人可看到明文流量。请只在可信 Wi-Fi 下与认识的人对弈。

---

## 7. 故障排查

| 现象 | 原因与处理 |
| --- | --- |
| 启动提示「未探测到本机私网 IPv4 地址，已回退只绑定 127.0.0.1」 | 电脑未连 Wi-Fi/网线、只有回环/VPN 虚拟网卡，或网络被隔离。连上 Wi-Fi 后重试；或 `--host <lan-ip>` 明确指定已配置的私网地址（仅接受 192.168/10/172.16–31 私网 IPv4）。此时手机无法访问，属预期回退。 |
| 提示端口 8977 已被占用并顺延到 8978 等 | 正常行为：已自动尝试 8978–8985 并打印实际端口，用 banner 的实际端口访问即可。若 8977–8985 全被占用会报错退出，关闭占用程序或 `--port` 指定其它端口。 |
| 手机打不开页面 / 一直转圈 | ① 手机与电脑是否连的是**同一个 Wi-Fi**（不是访客网络/热点隔离）；② 路由器是否开启 **AP 隔离 / 客户端隔离**（关闭或换路由器）；③ 电脑防火墙是否拦截 Python（macOS 首次弹窗选「允许」；Windows 仅勾选「专用网络」）；④ 是否误用了 `127.0.0.1` 或旧 IP（电脑 Wi-Fi 重连后 IP 可能变化，重启服务看新 banner）；⑤ 公司/校园网常禁止设备互访。 |
| 房主能开房，但对方输入房码提示「房间不存在」 | 房码输错（应为 6 位数字）；或房主开了新房间、旧房码房间已被房主离开关闭/超时清理；或双方不在同一服务实例（确认地址与端口一致）。 |
| 加入提示「房码已过期」 | 房主开房后 **5 分钟**内无人加入，房间已失效（`ROOM_EXPIRED`）；让房主重新开一间房即可。 |
| 加入提示「房间已满」 | 该房间已有两位玩家（房主+一位来宾），仅支持 2 人；不支持观战/第三人入座。 |
| 提示「房间已关闭」/ 突然回到首页 | 房主点了离开/关闭页面/断线超时；或房间空闲超过 `--room-idle-ttl`。重新开房即可。 |
| 对局中一方切后台/锁屏后回来，显示对手获胜 | 页面隐藏/断网超过 `--disconnect-ttl`（默认 120s）会被服务端判负（`endReason="disconnect"`）。请保持页面在前台或缩短锁屏时间；短暂刷新/断网（<120s）内重进页面会凭 `sessionStorage` 的 token 自动恢复。 |
| 刷新页面后回不到房间 / 提示凭证失效 | token 只存在当前标签页的 `sessionStorage`：换标签页、无痕窗口、手动清除站点数据后无法恢复；来宾已离开或房间已关闭/宽限结束也会失效。回到首页重新加入/开房即可。 |
| 提示「操作过于频繁」 | 同一 IP 在 60 秒内 create/join 超过 30 次（`429 RATE_LIMITED`，带 `Retry-After`）。等窗口过后重试即可；正常开房/加入不会触发。 |
| 页面显示 404 或空白 | 确认 `index.html`/`lan_client.mjs` 位于 `<root>/lan_room/`，且 `--root` 指向其父目录（默认即 `room_server.py` 所在 `lan_room/` 的父目录）。banner 的「静态目录」会打印实际路径。 |
| 想只在本机验证 | `python3 room_server.py --host 127.0.0.1 --port 8977`；手机无法访问是预期行为。 |
| 测试时出现大量房间/端口占用 | 测试用 `--port 0` 或临时端口、`--rate-limit 10000`、短 TTL；测试结束会优雅退出并释放端口。 |

---

## 8. 自动化测试与验收对照

### 8.1 运行

```bash
# 在仓库根目录（或任意目录，脚本自行定位）运行完整测试；默认写出结构化报告
python3 paw_companion/lan_room/tests/test_room_server.py

# 开发时快速冒烟（缩短 30s 重连场景；完整验收请用默认 full 模式）
python3 paw_companion/lan_room/tests/test_room_server.py --fast

# 指定报告路径（默认：mailbox/reports/paw/r3/PAW-219/server/test_report.json）
python3 paw_companion/lan_room/tests/test_room_server.py --report /tmp/paw219_test_report.json

# 开发调试：只跑名字含某子串的用例 / 精简输出（不影响默认完整验收）
python3 paw_companion/lan_room/tests/test_room_server.py --filter LifecycleTest --quiet
```

- 测试只依赖 Python 3.9+ 标准库（`urllib`/`http.client`/`threading`/`subprocess`/`unittest` 等），自带独立 Python 参考裁判（镜像 `game_core.mjs` 规则），**不导入 `room_server.py` 的裁判逻辑**（仅读取其常量/CLI 默认值做断言）。
- 测试只绑定 `127.0.0.1` 临时端口；`--host auto` 测试捕获的日志在写入报告前会把真实私网 IP 脱敏为 `<lan-ip>`；工作区文件不写入任何真实 IP/token。
- 默认完整模式约 55 秒（含 5s/30s 重连各 30 次并发场景）；`--fast` 仅用于开发冒烟，不作为验收结果。

### 8.2 覆盖范围与契约验收映射

| 验收项（PAW-219 §五.1） | 测试覆盖 |
| --- | --- |
| 创建/加入/满员/错误房码/过期房码/限流/离开/重开/关闭 全生命周期 100% | `LifecycleTest`、`RateLimitTest`、`ShortTtlTest`（`--join-ttl` 短值覆盖 `ROOM_EXPIRED`） |
| 100 盘固定动作脚本（横/竖/斜/长连/平局/非法动作注入）端到端比对：`board/winner/winLine/version` 与独立参考一致率 100%，非法/越权/重复/过期版本状态变更 0 | `Gomoku100Test`：100 盘确定性脚本（每步与参考状态比对 + 终局比对），非法注入逐次校验状态零变更 |
| 断线 5s/30s 重连各 30 次恢复后 state 摘要一致率 100% | `ReconnectTest`：并发 60 房间（30×5s + 30×30s），掉线期间对方持续轮询，恢复后落子终局并比对双方 state 摘要 |
| `disconnect-ttl` 调短场景超时终止 / N 次席位失效 100% | `ShortTtlTest`：对局中房主/来宾超时判负（`finished`+`disconnect`+`winner` 对方+`version+1`）、等待中房主超时关房、终局后房主超时关房、终局后来宾超时清席、重连宽限与失效 |
| 房主离开 3s 内房间关闭且端口无残留（进程退出后端口释放） | `LifecycleTest.test_host_leave_closes_room_within_3s`、`CliProcessTest`（SIGINT/SIGTERM 优雅退出 + 端口可重新绑定） |
| 100 次畸形/超长/缺 token/错误 token/跨源/错误版本请求：0 崩溃、0 越权、0 状态污染；stdout/日志 token 出现 0 次；工作区无真实 IP | `SecurityTest`（≥120 次对抗请求 + 静态穿越/符号链接逃逸）；测试收尾统一审计全部服务端原始 stdout 与全部 API 响应中的 token；`scripts/checks/run_all.py` 扫描真实 IP |
| 仅标准库、零第三方依赖 | `CliProcessTest.test_stdlib_only_and_defaults` 静态检查 import + 测试环境仅用标准库 |

测试报告还包含：各分节指标（`sections`）、逐用例结果（`test_cases`）、token 审计（`token_audit`）、验收映射（`acceptance_mapping`）与复现命令。回执写入同目录 `READY.json`。

> 说明：按契约默认 `--disconnect-ttl 120`、`--room-idle-ttl 1800`、`--join-ttl 300`；为避免测试等待 5 分钟，过期/超时场景用短值 TTL 验证同一套代码路径，并在 `CliProcessTest` 中断言 `--help`/解析器默认值等于契约默认值。

---

## 9. 已知边界与说明

- 仅同一局域网可信环境；明文 HTTP；无 TLS、无公网穿透/中继、无 UPnP、无后台常驻服务；不修改系统防火墙。
- 仅 2 个固定席位；不做观战/聊天/语音/排行/积分/押注/账号/好友/AI 托管/第三人入座；不接入隐藏手牌游戏。
- 房码只有 6 位数字（契约要求），房码本身不是秘密（用于同 Wi-Fi 内快速入座）；真正的席位凭证是 192 bit token。
- 重开先手互换按「上一局起始色取反」轮换（第 1 局黑/房主先，第 2 局白/来宾先，第 3 局黑先……），这是对契约「先手互换（currentColor 取反）」的明确化，已与 lead 和 lan-client 对齐。
- 关闭后的房间在内存中保留 600 秒 tombstone 仅用于返回 `ROOM_CLOSED`；之后同房码请求为 `ROOM_NOT_FOUND`。房码不会在 tombstone 存续期间复用。
- 对局中断线判负后，掉线席位有额外一个 `disconnect-ttl` 的重连宽限；宽限内可返回查看结果/再来一局/离开，宽限结束按已终局规则清席或关房。这是对「对局中判负」与「已终局席位失效」两条规则的衔接说明。
- 若自行把 `--room-idle-ttl` 设得比 `--disconnect-ttl` 更短，房间会先被空闲规则关闭（回收优先于断线判负）；默认参数下不会发生。
- 静态目录中 `room_server.py`、`README.md`、`tests/` 也在 `<root>/lan_room/` 下，可被同源 GET 读取（源码与文档本身不含密钥）；不提供任何写入能力。
- 规则来源：`paw_companion/minigames/paw_bamboo_gomoku/game_core.mjs`（`lineAt` / `placeStone`），服务端 `line_at` 与其逐行等价；测试中的独立 Python 参考裁判另行实现并与之比对。
