/**
 * paw_audio_juice.mjs
 * 零版权离线 WebAudio 程序化合成音效引擎 + 2D 治愈微反馈套件 (Juice Kit)
 * - 0 外部音频文件、0 CDN 请求、自动响应静音开关
 * - 预置木琴 (Marimba)、气泡音 (Bubble)、C 大调五声音阶连击 (Pentatonic Combo)、星光闪烁、温暖结算和弦与轻柔碰撞音
 */

const PENTATONIC_SCALE_HZ = [
  523.25, // C5
  587.33, // D5
  659.25, // E5
  783.99, // G5
  880.0,  // A5
  1046.5, // C6
  1174.66,// D6
  1318.51,// E6
  1567.98,// G6
];

export class PawSynthAudio {
  constructor(initialMuted = false) {
    this.muted = Boolean(initialMuted);
    this.ctx = null;
    this.masterGain = null;
  }

  ensureContext() {
    if (this.muted || typeof window === "undefined") return null;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    if (!this.ctx) {
      this.ctx = new AudioCtx();
      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = 0.24;
      this.masterGain.connect(this.ctx.destination);
    }
    if (this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  setMuted(flag) {
    this.muted = Boolean(flag);
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setValueAtTime(this.muted ? 0.0001 : 0.24, this.ctx.currentTime);
    }
  }

  playMarimba(freq = 587.33, volume = 0.7) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const t0 = ctx.currentTime;

    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    const env = ctx.createGain();

    osc1.type = "sine";
    osc1.frequency.setValueAtTime(freq, t0);
    osc2.type = "triangle";
    osc2.frequency.setValueAtTime(freq * 2, t0);

    const g2 = ctx.createGain();
    g2.gain.setValueAtTime(0.18, t0);

    env.gain.setValueAtTime(0.0001, t0);
    env.gain.linearRampToValueAtTime(volume, t0 + 0.005);
    env.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.17);

    osc1.connect(env);
    osc2.connect(g2);
    g2.connect(env);
    env.connect(this.masterGain);

    osc1.start(t0);
    osc2.start(t0);
    osc1.stop(t0 + 0.18);
    osc2.stop(t0 + 0.18);
  }

  playBubble(baseFreq = 380, volume = 0.62) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const t0 = ctx.currentTime;
    const osc = ctx.createOscillator();
    const env = ctx.createGain();

    osc.type = "sine";
    osc.frequency.setValueAtTime(baseFreq, t0);
    osc.frequency.exponentialRampToValueAtTime(baseFreq * 2.15, t0 + 0.095);

    env.gain.setValueAtTime(0.0001, t0);
    env.gain.linearRampToValueAtTime(volume, t0 + 0.012);
    env.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.105);

    osc.connect(env);
    env.connect(this.masterGain);
    osc.start(t0);
    osc.stop(t0 + 0.11);
  }

  playComboNote(comboIndex = 0) {
    const idx = Math.max(0, Math.min(PENTATONIC_SCALE_HZ.length - 1, Math.floor(comboIndex)));
    const freq = PENTATONIC_SCALE_HZ[idx];
    this.playMarimba(freq, 0.68);
  }

  playSparkle() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const notes = [1318.51, 1760.0];
    notes.forEach((hz, i) => {
      const t0 = ctx.currentTime + i * 0.045;
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(hz, t0);
      env.gain.setValueAtTime(0.0001, t0);
      env.gain.linearRampToValueAtTime(0.42, t0 + 0.006);
      env.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.18);
      osc.connect(env);
      env.connect(this.masterGain);
      osc.start(t0);
      osc.stop(t0 + 0.19);
    });
  }

  playVictoryChord() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const chord = [523.25, 659.25, 783.99, 987.77, 1046.5];
    chord.forEach((hz, i) => {
      const t0 = ctx.currentTime + i * 0.055;
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(hz, t0);
      env.gain.setValueAtTime(0.0001, t0);
      env.gain.linearRampToValueAtTime(0.36, t0 + 0.01);
      env.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.42);
      osc.connect(env);
      env.connect(this.masterGain);
      osc.start(t0);
      osc.stop(t0 + 0.44);
    });
  }

  playSoftBump() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const t0 = ctx.currentTime;
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(195, t0);
    osc.frequency.exponentialRampToValueAtTime(125, t0 + 0.11);
    env.gain.setValueAtTime(0.0001, t0);
    env.gain.linearRampToValueAtTime(0.38, t0 + 0.008);
    env.gain.exponentialRampToValueAtTime(0.0008, t0 + 0.12);
    osc.connect(env);
    env.connect(this.masterGain);
    osc.start(t0);
    osc.stop(t0 + 0.125);
  }
}

export class SpringValue {
  constructor(initial = 1, stiffness = 240, damping = 18) {
    this.value = initial;
    this.target = initial;
    this.vel = 0;
    this.stiffness = stiffness;
    this.damping = damping;
  }

  impulse(deltaVelocity) {
    this.vel += deltaVelocity;
  }

  update(dt) {
    const force = (this.target - this.value) * this.stiffness;
    this.vel = (this.vel + force * dt) * Math.exp(-this.damping * dt);
    this.value += this.vel * dt;
    return this.value;
  }
}

export class ParticlePool {
  constructor(capacity = 96) {
    this.items = Array.from({ length: capacity }, () => ({
      active: false,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      radius: 4,
      color: "#fff",
      life: 0,
      maxLife: 0.6,
    }));
  }

  burst(x, y, color = "#38bdf8", count = 10, randFn = Math.random) {
    let spawned = 0;
    for (const p of this.items) {
      if (!p.active) {
        const ang = randFn() * Math.PI * 2;
        const spd = 45 + randFn() * 130;
        p.active = true;
        p.x = x;
        p.y = y;
        p.vx = Math.cos(ang) * spd;
        p.vy = Math.sin(ang) * spd - 35;
        p.radius = 2.8 + randFn() * 3.6;
        p.color = color;
        p.maxLife = 0.35 + randFn() * 0.35;
        p.life = p.maxLife;
        if (++spawned >= count) break;
      }
    }
  }

  updateAndDraw(ctx, dt) {
    for (const p of this.items) {
      if (!p.active) continue;
      p.life -= dt;
      if (p.life <= 0) {
        p.active = false;
        continue;
      }
      p.vy += 180 * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      const alpha = Math.max(0, p.life / p.maxLife);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.radius * (0.5 + 0.5 * alpha), 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }
}

export class FloatingTextPool {
  constructor(capacity = 24) {
    this.items = Array.from({ length: capacity }, () => ({
      active: false,
      x: 0,
      y: 0,
      text: "",
      color: "#fef08a",
      life: 0,
      maxLife: 0.75,
    }));
  }

  spawn(x, y, text, color = "#fef08a") {
    for (const item of this.items) {
      if (!item.active) {
        item.active = true;
        item.x = x;
        item.y = y;
        item.text = text;
        item.color = color;
        item.maxLife = 0.75;
        item.life = 0.75;
        break;
      }
    }
  }

  updateAndDraw(ctx, dt) {
    for (const item of this.items) {
      if (!item.active) continue;
      item.life -= dt;
      if (item.life <= 0) {
        item.active = false;
        continue;
      }
      item.y -= 42 * dt;
      const alpha = Math.min(1, (item.life / item.maxLife) * 1.3);
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.font = "700 15px -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif";
      ctx.textAlign = "center";
      ctx.fillStyle = item.color;
      ctx.fillText(item.text, item.x, item.y);
      ctx.restore();
    }
  }
}
