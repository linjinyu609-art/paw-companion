"use strict";
/**
 * shared/mahjong/solver.mjs
 * 高速分花色五进制记忆化麻将胡牌 / 向听数 (Shanten) / 结构听口求解器
 * - 利用 9 种序数牌五进制编码 (0..5^9-1 = 1,953,124) + Int8Array/Int32Array 零分配缓存
 * - O(1) 花色模 3 余数预筛，支持标准胡 (4面子+1雀头) 与七对 (含龙七对/豪华七小对)
 * - 支持对对胡、清一色、金钩钓、一条龙、根数统计及血流/报听锁手暗杠听口恒等判定
 */

const { typeToSuit, isNumberTile, countSelfOwnedTiles } = require("./mahjong_tiles.js");

const SUIT_KEY_SPACE = 1953125; // 5^9
// 0 = 未计算, 1 = 不可组纯面子, 2 = 可组纯面子
const pureMeldCache = new Int8Array(SUIT_KEY_SPACE);
// 0 = 未计算, 1 = 不可组1雀头+面子, 2 = 可组1雀头+面子
const pairMeldCache = new Int8Array(SUIT_KEY_SPACE);
// 向听数分花色记忆表: 打包 5 档无雀头最大搭子数 (bits 0..14) + 5 档有雀头最大搭子数 (bits 15..29), bit 30 为已计算标记
const shantenSuitCache = new Int32Array(SUIT_KEY_SPACE);

const POW5 = new Int32Array([1, 5, 25, 125, 625, 3125, 15625, 78125, 390625]);

function encodeSuitKey(counts34, offset) {
  let key = 0;
  for (let i = 0; i < 9; i++) {
    key += counts34[offset + i] * POW5[i];
  }
  return key;
}

function decodeSuitKey(key, buf9) {
  let k = key;
  for (let i = 0; i < 9; i++) {
    buf9[i] = k % 5;
    k = (k / 5) | 0;
  }
}

function solvePureMeldsByKey(key) {
  if (key === 0) return true;
  const cached = pureMeldCache[key];
  if (cached !== 0) return cached === 2;

  const c = new Int8Array(9);
  decodeSuitKey(key, c);

  let first = -1;
  for (let i = 0; i < 9; i++) {
    if (c[i] > 0) {
      first = i;
      break;
    }
  }
  if (first < 0) {
    pureMeldCache[key] = 2;
    return true;
  }

  let ok = false;
  // 1. 尝试刻子
  if (c[first] >= 3) {
    ok = solvePureMeldsByKey(key - 3 * POW5[first]);
  }
  // 2. 尝试顺子
  if (!ok && first <= 6 && c[first + 1] > 0 && c[first + 2] > 0) {
    ok = solvePureMeldsByKey(key - POW5[first] - POW5[first + 1] - POW5[first + 2]);
  }

  pureMeldCache[key] = ok ? 2 : 1;
  return ok;
}

function solvePairAndMeldsByKey(key) {
  const cached = pairMeldCache[key];
  if (cached !== 0) return cached === 2;

  const c = new Int8Array(9);
  decodeSuitKey(key, c);

  let ok = false;
  for (let i = 0; i < 9; i++) {
    if (c[i] >= 2) {
      if (solvePureMeldsByKey(key - 2 * POW5[i])) {
        ok = true;
        break;
      }
    }
  }
  pairMeldCache[key] = ok ? 2 : 1;
  return ok;
}

function honorsPureMelds(counts34) {
  for (let t = 27; t < 34; t++) {
    const v = counts34[t];
    if (v !== 0 && v !== 3) return false;
  }
  return true;
}

function honorsPairAndMelds(counts34) {
  let pairCount = 0;
  for (let t = 27; t < 34; t++) {
    const v = counts34[t];
    if (v === 2) pairCount++;
    else if (v !== 0 && v !== 3) return false;
  }
  return pairCount === 1;
}

/**
 * 标准胡牌判定: (4 - meldCount) 组面子 + 1 对将牌
 */
function canWinStandardCounts(counts34, meldCount = 0) {
  let s0 = 0;
  let s1 = 0;
  let s2 = 0;
  let s3 = 0;
  for (let i = 0; i < 9; i++) {
    s0 += counts34[i];
    s1 += counts34[9 + i];
    s2 += counts34[18 + i];
  }
  for (let t = 27; t < 34; t++) s3 += counts34[t];

  const expected = (4 - meldCount) * 3 + 2;
  if (s0 + s1 + s2 + s3 !== expected) return false;

  const r0 = s0 % 3;
  const r1 = s1 % 3;
  const r2 = s2 % 3;
  const r3 = s3 % 3;

  // O(1) 模 3 预筛: 必须恰好一个花色组余 2，其余全部余 0
  let pairGroup = -1;
  if (r0 === 2 && r1 === 0 && r2 === 0 && r3 === 0) pairGroup = 0;
  else if (r1 === 2 && r0 === 0 && r2 === 0 && r3 === 0) pairGroup = 1;
  else if (r2 === 2 && r0 === 0 && r1 === 0 && r3 === 0) pairGroup = 2;
  else if (r3 === 2 && r0 === 0 && r1 === 0 && r2 === 0) pairGroup = 3;
  else return false;

  if (pairGroup === 3) {
    if (!honorsPairAndMelds(counts34)) return false;
  } else {
    if (!honorsPureMelds(counts34)) return false;
  }

  if (s0 > 0) {
    const k0 = encodeSuitKey(counts34, 0);
    const ok0 = pairGroup === 0 ? solvePairAndMeldsByKey(k0) : solvePureMeldsByKey(k0);
    if (!ok0) return false;
  }
  if (s1 > 0) {
    const k1 = encodeSuitKey(counts34, 9);
    const ok1 = pairGroup === 1 ? solvePairAndMeldsByKey(k1) : solvePureMeldsByKey(k1);
    if (!ok1) return false;
  }
  if (s2 > 0) {
    const k2 = encodeSuitKey(counts34, 18);
    const ok2 = pairGroup === 2 ? solvePairAndMeldsByKey(k2) : solvePureMeldsByKey(k2);
    if (!ok2) return false;
  }
  return true;
}

/**
 * 七对判定: 无副露，14 张暗手牌全部为 2 张或 4 张 (4张计两对，即龙七对/豪华七小对)
 */
function canWinSevenPairsCounts(counts34, meldCount = 0) {
  if (meldCount !== 0) return false;
  let total = 0;
  for (let t = 0; t < 34; t++) {
    const v = counts34[t];
    if (v === 0) continue;
    if (v !== 2 && v !== 4) return false;
    total += v;
  }
  return total === 14;
}

function canWinAnyCounts(counts34, meldCount = 0, allowSevenPairs = true) {
  if (allowSevenPairs && meldCount === 0 && canWinSevenPairsCounts(counts34, 0)) {
    return true;
  }
  return canWinStandardCounts(counts34, meldCount);
}

/**
 * 对对胡 (大对子) 判定: 全部副露均为碰/杠，且暗手去掉一对将后全为刻子
 */
function canWinAllTripletsCounts(counts34, melds = []) {
  for (let i = 0; i < melds.length; i++) {
    const k = melds[i].kind;
    if (k !== "peng" && k !== "kong_direct" && k !== "kong_added" && k !== "kong_concealed") {
      return false;
    }
  }
  let total = 0;
  for (let t = 0; t < 34; t++) total += counts34[t];
  if (total !== (4 - melds.length) * 3 + 2) return false;

  for (let p = 0; p < 34; p++) {
    if (counts34[p] >= 2) {
      let allTriplets = true;
      for (let t = 0; t < 34; t++) {
        const rem = t === p ? counts34[t] - 2 : counts34[t];
        if (rem !== 0 && rem !== 3) {
          allTriplets = false;
          break;
        }
      }
      if (allTriplets) return true;
    }
  }
  return false;
}

/**
 * 一条龙判定 (供山西硬扣点使用): 暗手牌中同一序数花色集齐 1..9 各一张，剩余牌仍满足标准胡牌拆解
 */
function canWinPureStraightCounts(counts34, meldCount = 0) {
  if (meldCount > 1) return false;
  for (let s = 0; s < 3; s++) {
    const base = s * 9;
    let hasAll9 = true;
    for (let r = 0; r < 9; r++) {
      if (counts34[base + r] < 1) {
        hasAll9 = false;
        break;
      }
    }
    if (!hasAll9) continue;
    for (let r = 0; r < 9; r++) counts34[base + r]--;
    const ok = canWinStandardCounts(counts34, meldCount + 3);
    for (let r = 0; r < 9; r++) counts34[base + r]++;
    if (ok) return true;
  }
  return false;
}

/**
 * 清一色判定: 暗手牌 + 副露全部属于同一门序数花色 (万 / 筒 / 条)，不含任何字牌
 */
function isPureFlushCounts(counts34, melds = []) {
  let targetSuit = -1;
  for (let t = 0; t < 34; t++) {
    if (counts34[t] > 0) {
      if (!isNumberTile(t)) return false;
      const s = typeToSuit(t);
      if (targetSuit === -1) targetSuit = s;
      else if (targetSuit !== s) return false;
    }
  }
  for (let i = 0; i < melds.length; i++) {
    const mt = melds[i].tileType;
    if (!isNumberTile(mt)) return false;
    const s = typeToSuit(mt);
    if (targetSuit === -1) targetSuit = s;
    else if (targetSuit !== s) return false;
  }
  return targetSuit !== -1;
}

/**
 * 统计整手牌 (14张状态: 暗手+副露+胡牌张) 中满 4 张同牌的“根”数
 */
function countRoots(counts34WithWinTile, melds = []) {
  const totalByType = new Int8Array(34);
  for (let t = 0; t < 34; t++) totalByType[t] = counts34WithWinTile[t];
  for (let i = 0; i < melds.length; i++) {
    const m = melds[i];
    const cnt = (m.kind === "kong_direct" || m.kind === "kong_added" || m.kind === "kong_concealed") ? 4 : 3;
    totalByType[m.tileType] += cnt;
  }
  let roots = 0;
  for (let t = 0; t < 34; t++) {
    if (totalByType[t] >= 4) roots++;
  }
  return roots;
}

/**
 * 分花色向听数辅助: 计算 9 张槽在 m (0..4) 个面子下最多可凑出的搭子数 t (0..4), 无效用 -1 (编码为 0, 有效值 +1 编码为 1..5)
 */
function getSuitShantenProfile(key) {
  const cached = shantenSuitCache[key];
  if ((cached & 0x40000000) !== 0) return cached;

  const c = new Int8Array(9);
  decodeSuitKey(key, c);

  const bestNoPair = new Int8Array([-1, -1, -1, -1, -1]);
  const bestWithPair = new Int8Array([-1, -1, -1, -1, -1]);

  function dfsMeldsAndTaatsu(idx, melds, taatsu, targetArr) {
    if (melds > 4) return;
    const cappedT = Math.min(4 - melds, taatsu);
    if (cappedT > targetArr[melds]) targetArr[melds] = cappedT;

    while (idx < 9 && c[idx] === 0) idx++;
    if (idx >= 9) return;

    // 1. 拆刻子
    if (c[idx] >= 3 && melds < 4) {
      c[idx] -= 3;
      dfsMeldsAndTaatsu(idx, melds + 1, taatsu, targetArr);
      c[idx] += 3;
    }
    // 2. 拆顺子
    if (idx <= 6 && c[idx + 1] > 0 && c[idx + 2] > 0 && melds < 4) {
      c[idx]--;
      c[idx + 1]--;
      c[idx + 2]--;
      dfsMeldsAndTaatsu(idx, melds + 1, taatsu, targetArr);
      c[idx]++;
      c[idx + 1]++;
      c[idx + 2]++;
    }
    // 3. 拆对子搭子
    if (c[idx] >= 2 && melds + taatsu < 4) {
      c[idx] -= 2;
      dfsMeldsAndTaatsu(idx, melds, taatsu + 1, targetArr);
      c[idx] += 2;
    }
    // 4. 拆两面/边张搭子
    if (idx <= 7 && c[idx + 1] > 0 && melds + taatsu < 4) {
      c[idx]--;
      c[idx + 1]--;
      dfsMeldsAndTaatsu(idx, melds, taatsu + 1, targetArr);
      c[idx]++;
      c[idx + 1]++;
    }
    // 5. 拆嵌张搭子
    if (idx <= 6 && c[idx + 2] > 0 && melds + taatsu < 4) {
      c[idx]--;
      c[idx + 2]--;
      dfsMeldsAndTaatsu(idx, melds, taatsu + 1, targetArr);
      c[idx]++;
      c[idx + 2]++;
    }
    // 6. 跳过当前第一张孤张
    const saved = c[idx];
    c[idx] = 0;
    dfsMeldsAndTaatsu(idx + 1, melds, taatsu, targetArr);
    c[idx] = saved;
  }

  dfsMeldsAndTaatsu(0, 0, 0, bestNoPair);

  for (let i = 0; i < 9; i++) {
    if (c[i] >= 2) {
      c[i] -= 2;
      dfsMeldsAndTaatsu(0, 0, 0, bestWithPair);
      c[i] += 2;
    }
  }

  let packed = 0x40000000;
  for (let m = 0; m < 5; m++) {
    packed |= ((bestNoPair[m] + 1) & 7) << (m * 3);
    packed |= ((bestWithPair[m] + 1) & 7) << (15 + m * 3);
  }
  shantenSuitCache[key] = packed;
  return packed;
}

/**
 * 精确向听数计算:
 * - -1 表示已胡牌 (14张态), 0 表示已听牌 (Tenpai), >=1 表示距听牌所需有效进张步数
 * - 若传入 missingSuit (0..2)，缺门花色的牌无法参与面子/雀头组合，每持有一张缺门牌至少抬高向听数
 */
function computeShanten(counts34, meldCount = 0, options = {}) {
  const missingSuit = options.missingSuit ?? -1;
  const allowSevenPairs = options.allowSevenPairs !== false;
  const maxTypes = options.maxTypes ?? 34;

  let missingCount = 0;
  if (missingSuit >= 0 && missingSuit <= 2) {
    const base = missingSuit * 9;
    for (let r = 0; r < 9; r++) missingCount += counts34[base + r];
  }

  const targetMelds = 4 - meldCount;
  // dpNo[m] / dpPair[m]: 累计 m 个暗面子时可获得的最大搭子数
  let dpNo = [-1, -1, -1, -1, -1];
  let dpPair = [-1, -1, -1, -1, -1];
  dpNo[0] = 0;

  for (let s = 0; s < 3; s++) {
    if (s === missingSuit) continue;
    const key = encodeSuitKey(counts34, s * 9);
    if (key === 0) continue;
    const prof = getSuitShantenProfile(key);

    const nextNo = [-1, -1, -1, -1, -1];
    const nextPair = [-1, -1, -1, -1, -1];

    for (let mPrev = 0; mPrev <= targetMelds; mPrev++) {
      const prevNoT = dpNo[mPrev];
      const prevPairT = dpPair[mPrev];
      if (prevNoT < 0 && prevPairT < 0) continue;

      for (let mAdd = 0; mPrev + mAdd <= targetMelds; mAdd++) {
        const tNo = ((prof >> (mAdd * 3)) & 7) - 1;
        const tPair = ((prof >> (15 + mAdd * 3)) & 7) - 1;
        const mNew = mPrev + mAdd;

        if (prevNoT >= 0 && tNo >= 0) {
          const v = Math.min(targetMelds - mNew, prevNoT + tNo);
          if (v > nextNo[mNew]) nextNo[mNew] = v;
        }
        if (prevPairT >= 0 && tNo >= 0) {
          const v = Math.min(targetMelds - mNew, prevPairT + tNo);
          if (v > nextPair[mNew]) nextPair[mNew] = v;
        }
        if (prevNoT >= 0 && tPair >= 0) {
          const v = Math.min(targetMelds - mNew, prevNoT + tPair);
          if (v > nextPair[mNew]) nextPair[mNew] = v;
        }
      }
    }
    dpNo = nextNo;
    dpPair = nextPair;
  }

  // 字牌组 (27..33)
  if (maxTypes > 27) {
    let hMelds = 0;
    let hPairs = 0;
    for (let t = 27; t < 34; t++) {
      const v = counts34[t];
      if (v >= 3) hMelds++;
      else if (v === 2) hPairs++;
    }
    if (hMelds > 0 || hPairs > 0) {
      const nextNo = [-1, -1, -1, -1, -1];
      const nextPair = [-1, -1, -1, -1, -1];
      for (let mPrev = 0; mPrev <= targetMelds; mPrev++) {
        const mNew = Math.min(targetMelds, mPrev + hMelds);
        if (dpNo[mPrev] >= 0) {
          const vNo = Math.min(targetMelds - mNew, dpNo[mPrev] + hPairs);
          if (vNo > nextNo[mNew]) nextNo[mNew] = vNo;
          if (hPairs >= 1) {
            const vPair = Math.min(targetMelds - mNew, dpNo[mPrev] + (hPairs - 1));
            if (vPair > nextPair[mNew]) nextPair[mNew] = vPair;
          }
        }
        if (dpPair[mPrev] >= 0) {
          const vPair = Math.min(targetMelds - mNew, dpPair[mPrev] + hPairs);
          if (vPair > nextPair[mNew]) nextPair[mNew] = vPair;
        }
      }
      dpNo = nextNo;
      dpPair = nextPair;
    }
  }

  let bestStandard = 8;
  for (let m = 0; m <= targetMelds; m++) {
    if (dpNo[m] >= 0) {
      const sh = 2 * (targetMelds - m) - dpNo[m];
      if (sh < bestStandard) bestStandard = sh;
    }
    if (dpPair[m] >= 0) {
      const sh = 2 * (targetMelds - m) - dpPair[m] - 1;
      if (sh < bestStandard) bestStandard = sh;
    }
  }

  let best = bestStandard;

  if (allowSevenPairs && meldCount === 0) {
    let pairs = 0;
    for (let t = 0; t < maxTypes; t++) {
      if (missingSuit >= 0 && t < 27 && typeToSuit(t) === missingSuit) continue;
      pairs += (counts34[t] >> 1);
    }
    const sh7 = 6 - Math.min(7, pairs);
    if (sh7 < best) best = sh7;
  }

  // 若尚持有缺门牌，不可能为已胡(-1)，且至少需要把缺门牌全部换出
  if (missingCount > 0) {
    return Math.max(best, missingCount);
  }
  return best;
}

/**
 * 计算 13 张结构基础态下的所有合法结构听口集合 (升序牌种数组)
 * - 严格剔除自己手里+副露已占满 4 张的“第五张伪听口”
 * - 若仍持有定缺花色牌，返回空数组 []
 */
function getStructuralWaits(concealedUids13, melds = [], options = {}) {
  const missingSuit = options.missingSuit ?? -1;
  const maxTypes = options.maxTypes ?? 27;
  const allowSevenPairs = options.allowSevenPairs !== false;

  const concealedCounts = new Int8Array(34);
  for (let i = 0; i < concealedUids13.length; i++) {
    const t = concealedUids13[i] >> 2;
    if (missingSuit >= 0 && t < 27 && typeToSuit(t) === missingSuit) {
      return [];
    }
    concealedCounts[t]++;
  }
  for (let i = 0; i < melds.length; i++) {
    if (missingSuit >= 0 && melds[i].tileType < 27 && typeToSuit(melds[i].tileType) === missingSuit) {
      return [];
    }
  }

  const selfOwned = countSelfOwnedTiles(concealedUids13, melds, new Int8Array(34));
  const waits = [];

  for (let t = 0; t < maxTypes; t++) {
    if (missingSuit >= 0 && t < 27 && typeToSuit(t) === missingSuit) continue;
    if (selfOwned[t] >= 4) continue; // 严禁第五张伪听口
    concealedCounts[t]++;
    const ok = canWinAnyCounts(concealedCounts, melds.length, allowSevenPairs);
    concealedCounts[t]--;
    if (ok) waits.push(t);
  }
  return waits;
}

function intArraysEqual(a, b) {
  if (a === b) return true;
  if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

/**
 * 血流成河 / 山西报听锁手后的暗杠合法性校验：
 * - 牌墙必须仍有补牌 (wallRemaining > 0)
 * - 暗手 14 张中存在 4 张 candidateType (默认为刚摸到的牌种 drawnType)
 * - 将这 4 张抽出转为暗杠副露后，剩余 10 张暗手 + 新副露计算出的结构听口集合与 lockedWaits 100% 恒等
 */
function canLockedConcealedKong({
  concealedUids14,
  melds,
  candidateType,
  lockedWaits,
  wallRemaining,
  options = {},
}) {
  if (wallRemaining <= 0) return false;
  if (!Array.isArray(lockedWaits) || lockedWaits.length === 0) return false;
  const missingSuit = options.missingSuit ?? -1;
  if (missingSuit >= 0 && candidateType < 27 && typeToSuit(candidateType) === missingSuit) {
    return false;
  }

  const remainingUids = [];
  const kongUids = [];
  for (let i = 0; i < concealedUids14.length; i++) {
    const u = concealedUids14[i];
    if ((u >> 2) === candidateType && kongUids.length < 4) {
      kongUids.push(u);
    } else {
      remainingUids.push(u);
    }
  }
  if (kongUids.length !== 4) return false;

  const nextMelds = [
    ...melds,
    { kind: "kong_concealed", tileType: candidateType, uids: kongUids },
  ];
  const postWaits = getStructuralWaits(remainingUids, nextMelds, options);
  if (!intArraysEqual(postWaits, lockedWaits)) return false;

  // 若传入自定义额外校验 (例如山西硬扣点需校验胡法标签一致性)，一并核验
  if (typeof options.extraValidator === "function") {
    return Boolean(options.extraValidator(remainingUids, nextMelds, postWaits));
  }
  return true;
}

module.exports = Object.assign(module.exports || {}, {
  encodeSuitKey,
  canWinStandardCounts,
  canWinSevenPairsCounts,
  canWinAnyCounts,
  canWinAllTripletsCounts,
  canWinPureStraightCounts,
  isPureFlushCounts,
  countRoots,
  computeShanten,
  getStructuralWaits,
  intArraysEqual,
  canLockedConcealedKong
});
