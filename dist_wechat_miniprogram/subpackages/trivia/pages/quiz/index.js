"use strict";

const TRIVIA_BANK = require("../../data/trivia_bank.js");
const saveStore = require("../../../../shared/save_store.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    totalCount: TRIVIA_BANK.length,
    unlockedCount: 0,
    coins: 0,
    combo: 0,
    qIndex: 0,
    question: TRIVIA_BANK[0],
    answered: false,
    picked: -1
  },
  onLoad() {
    this.pickSmartQuestion();
  },
  pickSmartQuestion() {
    const st = saveStore.loadState();
    const seen = new Set(st.answeredQuizIndices || []);
    let nextIdx = 0;
    for (let i = 0; i < TRIVIA_BANK.length; i++) {
      if (!seen.has(i)) {
        nextIdx = i;
        break;
      }
    }
    this.setData({
      qIndex: nextIdx,
      question: TRIVIA_BANK[nextIdx],
      answered: false,
      picked: -1,
      coins: st.coins,
      combo: st.quizCombo || 0,
      unlockedCount: seen.size
    });
  },
  onAnswer(e) {
    if (this.data.answered) return;
    const idx = Number(e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.idx);
    if (!Number.isInteger(idx)) return;
    const st = saveStore.loadState();
    const q = this.data.question;
    const correct = idx === q.ans;
    if (!Array.isArray(st.answeredQuizIndices)) st.answeredQuizIndices = [];
    if (!st.answeredQuizIndices.includes(this.data.qIndex)) {
      st.answeredQuizIndices.push(this.data.qIndex);
    }
    st.coins += correct ? 12 : 4;
    st.quizCombo = correct ? (Number(st.quizCombo || 0) + 1) : 0;
    saveStore.addLove(st, correct ? 5 : 2);
    saveStore.unlockSticker("stk_trivia_scholar");
    saveStore.saveState(st);
    if (correct) wxAudio.playWinChord();
    else wxAudio.playTap();
    this.setData({
      answered: true,
      picked: idx,
      coins: st.coins,
      combo: st.quizCombo,
      unlockedCount: st.answeredQuizIndices.length
    });
  },
  onNext() {
    wxAudio.playTap();
    this.pickSmartQuestion();
  }
});
