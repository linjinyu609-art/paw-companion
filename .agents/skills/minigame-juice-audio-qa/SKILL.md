---
name: minigame-juice-audio-qa
description: >-
  为《喵爪桌伴》小游戏注入高治愈音画微反馈并执行自动化质量验证时使用本技能。涵盖零版权离线 WebAudio 合成音效（木琴、气泡、五声音阶连击、温暖收尾和弦）、Q 弹零热区漂移交互手感、万局蒙特卡洛策略验平、暗底 #181c24 零绿溢抠图检查与全栈 CI 门禁。
---

# 小游戏治愈音画手感与质量门禁技能（`minigame-juice-audio-qa`）

## 一、 零版权离线 WebAudio 合成音效（`minigames/shared/paw_audio_juice.mjs`）

严禁外链在线音频或打包大体积 MP3，统一使用 `PawSynthAudio` 程序化合成器（自动响应静音状态）：
- `playMarimba(freq)`：清脆木琴基频 + 高八度三角波泛音，用于落子、出牌与按钮点击；
- `playBubble(baseFreq)`：`95ms` 上滑气泡破水音，用于消除与技能反馈；
- `playComboNote(combo)`：C 大调五声音阶随连击递进，久听柔和不刺耳；
- `playVictoryChord()`：大七和弦琶音，用于胡牌、头游完局与贴纸点亮；
- `playSoftBump()`：低频柔和提示音，用于提示先打缺门牌或非法牌型（不用刺耳警报音）。

## 二、 交付前必过四道质量检查

1. **语法与零密钥检查**：运行 `python3 scripts/verify_collab_ci.py` 确认全部 HTML/JS/MJS 零语法错误且无私钥或个人绝对路径残留；
2. **万局蒙特卡洛验平**：四人棋牌/麻将需验证 `0` 死锁、四家积分严格零和（`sum === 0`），且熟练策略胜率显著高于随机出牌基线；
3. **高对比度软萌牌面与零绿溢抠图**：浅色奶油牌面与低明度暖色桌垫相对亮度对比度建议 `>= 2.8:1`，PNG 精灵半透明边缘绿溢比例 `< 0.5%`；
4. **多端同步校验**：若更新了 `game_core.mjs` 或 `registry.json`，运行 `python3 build_wechat_miniprogram.py && python3 build_mobile_h5.py && python3 scripts/verify_collab_ci.py` 确保微信小程序与手机触屏 H5 同步过门。
