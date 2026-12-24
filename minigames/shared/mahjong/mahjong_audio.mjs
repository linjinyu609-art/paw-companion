/**
 * shared/mahjong/mahjong_audio.mjs
 * 零版权离线 WebAudio 程序化搓麻音效合成器
 * - 严格跟随 PAW_HOST_INIT.payload.muted 状态，默认静音时 0 发声
 * - 合成温润玉石麻将落桌木石咔哒声、开局理牌轻响、碰牌双清音、杠牌气泡泛音与胡牌五声音阶欢快和弦
 */

import { PawSynthAudio } from "../paw_audio_juice.mjs";

export class MahjongSynthAudio extends PawSynthAudio {
  constructor(initialMuted = false) {
    super(initialMuted);
  }

  /**
   * 温润木石麻将牌落桌 / 选牌清脆咔哒声
   */
  playTileClick(pitchScale = 1.0) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const t0 = ctx.currentTime;

    // 玉石瞬态高频敲击 + 温木短共鸣
    const oscBody = ctx.createOscillator();
    const oscClick = ctx.createOscillator();
    const envBody = ctx.createGain();
    const envClick = ctx.createGain();

    oscBody.type = "triangle";
    oscBody.frequency.setValueAtTime(340 * pitchScale, t0);
    oscBody.frequency.exponentialRampToValueAtTime(165 * pitchScale, t0 + 0.055);

    oscClick.type = "sine";
    oscClick.frequency.setValueAtTime(1420 * pitchScale, t0);
    oscClick.frequency.exponentialRampToValueAtTime(620 * pitchScale, t0 + 0.024);

    envBody.gain.setValueAtTime(0.0001, t0);
    envBody.gain.linearRampToValueAtTime(0.45, t0 + 0.003);
    envBody.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.062);

    envClick.gain.setValueAtTime(0.0001, t0);
    envClick.gain.linearRampToValueAtTime(0.28, t0 + 0.0015);
    envClick.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.026);

    oscBody.connect(envBody);
    oscClick.connect(envClick);
    envBody.connect(this.masterGain);
    envClick.connect(this.masterGain);

    oscBody.start(t0);
    oscClick.start(t0);
    oscBody.stop(t0 + 0.068);
    oscClick.stop(t0 + 0.03);
  }

  /**
   * 开局洗牌理牌四连玉石轻响
   */
  playShuffle() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const pitches = [0.92, 1.04, 0.98, 1.12, 1.2];
    pitches.forEach((p, idx) => {
      setTimeout(() => {
        if (!this.muted) this.playTileClick(p);
      }, idx * 36);
    });
  }

  /**
   * 碰牌清脆双木琴泛音
   */
  playPeng() {
    this.playTileClick(1.12);
    this.playMarimba(659.25, 0.52);
    setTimeout(() => {
      if (!this.muted) this.playMarimba(783.99, 0.56);
    }, 55);
  }

  /**
   * 杠牌 ("刮风下雨") 气泡上扬 + 玉磬清音
   */
  playKong() {
    this.playBubble(420, 0.58);
    setTimeout(() => {
      if (!this.muted) {
        this.playMarimba(880.0, 0.58);
        this.playSparkle();
      }
    }, 65);
  }

  /**
   * 胡牌 / 自摸 五声音阶欢快绽放和弦
   */
  playHu(isBigFan = false) {
    this.playVictoryChord();
    if (isBigFan) {
      setTimeout(() => {
        if (!this.muted) this.playSparkle();
      }, 160);
    }
  }
}
