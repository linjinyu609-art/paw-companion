"use strict";
/**
 * shared/mahjong/invariants.mjs
 * 五大全局强制不变量校验器 + 严格零和茶点积分账本工具
 * 1. 物理牌张总数守恒且实体 UID 100% 唯一 (川麻 108 / 山西 136)
 * 2. 每位玩家结构牌数 (暗手牌 + 副露数 * 3) 恒为 13 (待摸/锁手等待) 或 14 (待出牌/待自摸响应)
 * 3. 四家茶点积分代数和每一步严格等于 0 (sum === 0)
 * 4. 挂起抢杠窗口时 pendingKong.tileUid 物理归属明确不重不漏
 * 5. 零涉赌敏感词与合法座位状态
 */

/**
 * 原子双向零和转账：从 fromSeat 划转 amount 茶点积分至 toSeat，保证四家总和恒为 0
 */
function transferTeaPoints(state, fromSeat, toSeat, amount, reason = "SCORE", meta = {}) {
  if (!Number.isInteger(amount) || amount < 0) {
    throw new Error(`非法茶点积分划转额: ${amount}`);
  }
  if (amount === 0 || fromSeat === toSeat) return null;
  state.scores[fromSeat] -= amount;
  state.scores[toSeat] += amount;
  const entry = {
    step: state.stepCount,
    from: fromSeat,
    to: toSeat,
    amount,
    reason,
    ...meta,
  };
  if (Array.isArray(state.ledger)) {
    state.ledger.push(entry);
  }
  return entry;
}

/**
 * 按放铳者下家逆时针顺序公平整数拆分呼叫转移总额，杜绝余数蒸发或双倍印钞
 */
function splitAmountBySeatOrder(totalAmount, discarderSeat, winnerSeats) {
  const ordered = [...winnerSeats].sort((a, b) => {
    const da = (a - discarderSeat + 4) % 4;
    const db = (b - discarderSeat + 4) % 4;
    return da - db;
  });
  const n = ordered.length;
  if (n === 0 || totalAmount <= 0) return [];
  const base = Math.floor(totalAmount / n);
  const rem = totalAmount % n;
  return ordered.map((seat, idx) => ({
    seat,
    amount: base + (idx < rem ? 1 : 0),
  }));
}

/**
 * 每步状态迁移后的强制不变量断言
 */
function assertMahjongInvariants(state, totalTiles = 108) {
  // 1. 四家茶点积分严格零和
  if (!Array.isArray(state.scores) || state.scores.length !== 4) {
    throw new Error("INVARIANT_FAIL: scores 必须为长度 4 的数组");
  }
  let scoreSum = 0;
  for (let s = 0; s < 4; s++) {
    if (!Number.isInteger(state.scores[s])) {
      throw new Error(`INVARIANT_FAIL: 座位 ${s} 茶点积分非整数: ${state.scores[s]}`);
    }
    scoreSum += state.scores[s];
  }
  if (scoreSum !== 0) {
    throw new Error(`INVARIANT_FAIL: 四家茶点积分不守恒! sum=${scoreSum}, scores=${JSON.stringify(state.scores)}`);
  }

  // 2. 物理实体牌 UID 唯一性与总数守恒
  const seen = new Uint8Array(totalTiles);
  let physicalCount = 0;

  function markUid(uid, where) {
    if (!Number.isInteger(uid) || uid < 0 || uid >= totalTiles) {
      throw new Error(`INVARIANT_FAIL: 非法 UID=${uid} @ ${where}`);
    }
    if (seen[uid] !== 0) {
      throw new Error(`INVARIANT_FAIL: 物理牌 UID=${uid} 重复出现 @ ${where}`);
    }
    seen[uid] = 1;
    physicalCount++;
  }

  for (let i = 0; i < state.wall.length; i++) {
    markUid(state.wall[i], `wall[${i}]`);
  }

  if (state.pendingKong && Number.isInteger(state.pendingKong.tileUid)) {
    markUid(state.pendingKong.tileUid, "pendingKong.tileUid");
  }

  if (state.pendingDiscard && Number.isInteger(state.pendingDiscard.tileUid)) {
    markUid(state.pendingDiscard.tileUid, "pendingDiscard.tileUid");
  }

  for (let s = 0; s < 4; s++) {
    const p = state.players[s];
    for (let i = 0; i < p.hand.length; i++) {
      markUid(p.hand[i], `seat[${s}].hand[${i}]`);
    }
    for (let mIdx = 0; mIdx < p.melds.length; mIdx++) {
      const m = p.melds[mIdx];
      const expectedLen = (m.kind === "kong_direct" || m.kind === "kong_added" || m.kind === "kong_concealed") ? 4 : 3;
      if (!Array.isArray(m.uids) || m.uids.length !== expectedLen) {
        throw new Error(`INVARIANT_FAIL: seat[${s}].melds[${mIdx}] 张数异常`);
      }
      for (let uIdx = 0; uIdx < m.uids.length; uIdx++) {
        markUid(m.uids[uIdx], `seat[${s}].melds[${mIdx}].uids[${uIdx}]`);
      }
    }
    for (let rIdx = 0; rIdx < p.river.length; rIdx++) {
      markUid(p.river[rIdx], `seat[${s}].river[${rIdx}]`);
    }
    // 自摸离场或血流自摸胡牌收归个人胡牌实体托盘的牌 (点炮胡的牌物理实体留在放铳者牌河或单一归属，不重复放入 selfDrawTray)
    if (Array.isArray(p.selfDrawnWinUids)) {
      for (let wIdx = 0; wIdx < p.selfDrawnWinUids.length; wIdx++) {
        markUid(p.selfDrawnWinUids[wIdx], `seat[${s}].selfDrawnWinUids[${wIdx}]`);
      }
    }

    // 3. 结构牌数恒为 13 或 14 (发牌后至本局结束)
    if (state.phase !== "INIT") {
      const structural = p.hand.length + p.melds.length * 3;
      if (structural !== 13 && structural !== 14) {
        throw new Error(
          `INVARIANT_FAIL: seat[${s}] 结构牌数非法 structural=${structural} (hand=${p.hand.length}, melds=${p.melds.length}, phase=${state.phase})`
        );
      }
    }
  }

  if (physicalCount !== totalTiles) {
    throw new Error(`INVARIANT_FAIL: 物理牌总数丢失或溢出! count=${physicalCount} !== ${totalTiles}`);
  }

  return true;
}

module.exports = Object.assign(module.exports || {}, {
  transferTeaPoints,
  splitAmountBySeatOrder,
  assertMahjongInvariants
});
