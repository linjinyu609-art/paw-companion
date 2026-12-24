"use strict";

const saveStore = require("./save_store.js");

let audioCtx = null;

function ensureCtx() {
  const st = saveStore.loadState();
  if (st.muted) return null;
  if (!audioCtx && typeof wx !== "undefined" && typeof wx.createWebAudioContext === "function") {
    try {
      audioCtx = wx.createWebAudioContext();
    } catch (_) {
      audioCtx = null;
    }
  }
  return audioCtx;
}

function playTone(freqStart, freqEnd, durationSec, waveType, gainPeak) {
  const ctx = ensureCtx();
  if (!ctx) return false;
  try {
    const now = ctx.currentTime || 0;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = waveType || "sine";
    osc.frequency.setValueAtTime(freqStart || 523.25, now);
    if (freqEnd && freqEnd !== freqStart) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, freqEnd), now + (durationSec || 0.14));
    }
    gain.gain.setValueAtTime(gainPeak || 0.06, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + (durationSec || 0.14));
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + (durationSec || 0.14));
    return true;
  } catch (_) {
    return false;
  }
}

function playTap() {
  return playTone(587.33, 783.99, 0.09, "sine", 0.05);
}

function playCardTile() {
  return playTone(440, 659.25, 0.08, "triangle", 0.055);
}

function playWinChord() {
  const notes = [523.25, 659.25, 783.99, 1046.5];
  notes.forEach((n, idx) => {
    setTimeout(() => playTone(n, n * 1.01, 0.22, "sine", 0.05), idx * 55);
  });
  return true;
}

module.exports = {
  playTone,
  playTap,
  playCardTile,
  playWinChord
};
