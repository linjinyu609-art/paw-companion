"use strict";
/**
 * shared/mahjong/tiles.mjs
 * 共享无 DOM 麻将牌种 (0..33) 与物理实体牌 UID (0..135) 双层编码内核
 * - 供《萌爪川麻·血战血流》(108张: 0..107) 与《晋韵萌爪·山西硬扣点》(136张: 0..135) 共用
 * - 物理实体牌 uid 与牌种 type 满足: type = uid >> 2, copy = uid & 3
 */

const SUIT_WAN = 0;   // 万子 0..8
const SUIT_TONG = 1;  // 筒子 9..17
const SUIT_TIAO = 2;  // 条子 18..26
const SUIT_WIND = 3;  // 风牌 27..30 (东南西北)
const SUIT_DRAGON = 4;// 箭牌 31..33 (中发白)

const SUIT_META = Object.freeze([
  { id: 0, key: "wan", short: "万", name: "万子", color: "#be123c", ink: "#9f1239", softBg: "#ffe4e6", apricotBg: "#fed7aa" },
  { id: 1, key: "tong", short: "筒", name: "筒子", color: "#1d4ed8", ink: "#1e40af", softBg: "#dbeafe", apricotBg: "#fed7aa" },
  { id: 2, key: "tiao", short: "条", name: "条子", color: "#0f766e", ink: "#115e59", softBg: "#ccfbf1", apricotBg: "#fed7aa" },
  { id: 3, key: "wind", short: "风", name: "风字", color: "#334155", ink: "#1e293b", softBg: "#e2e8f0", apricotBg: "#fed7aa" },
  { id: 4, key: "dragon", short: "箭", name: "三元", color: "#b91c1c", ink: "#991b1b", softBg: "#fee2e2", apricotBg: "#fed7aa" },
]);

const CN_NUMERALS = Object.freeze(["", "一", "二", "三", "四", "五", "六", "七", "八", "九"]);
const WIND_CHARS = Object.freeze(["东", "南", "西", "北"]);
const WIND_NAMES = Object.freeze(["东风", "南风", "西风", "北风"]);
const DRAGON_CHARS = Object.freeze(["中", "发", "白"]);
const DRAGON_NAMES = Object.freeze(["红中", "发财", "白板"]);

function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 20261223;
  return function nextRand() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function uidToType(uid) {
  if (!Number.isInteger(uid) || uid < 0 || uid >= 136) {
    throw new RangeError(`非法物理实体牌 UID: ${uid}`);
  }
  return uid >> 2;
}

function uidToCopy(uid) {
  if (!Number.isInteger(uid) || uid < 0 || uid >= 136) {
    throw new RangeError(`非法物理实体牌 UID: ${uid}`);
  }
  return uid & 3;
}

function isValidTileType(type, maxTypes = 34) {
  return Number.isInteger(type) && type >= 0 && type < maxTypes;
}

function isNumberTile(type) {
  return Number.isInteger(type) && type >= 0 && type < 27;
}

function typeToSuit(type) {
  if (!Number.isInteger(type) || type < 0 || type >= 34) {
    throw new RangeError(`非法牌种编码: ${type}`);
  }
  if (type < 9) return SUIT_WAN;
  if (type < 18) return SUIT_TONG;
  if (type < 27) return SUIT_TIAO;
  if (type < 31) return SUIT_WIND;
  return SUIT_DRAGON;
}

function typeToRank(type) {
  if (type < 0 || type >= 27) return 0;
  return (type % 9) + 1;
}

/**
 * 山西硬扣点牌面点数: 万筒条 1..9 为 1..9 点，东南西北中发白统一为 10 点
 */
function getKoudianPoints(type) {
  if (!Number.isInteger(type) || type < 0 || type >= 34) {
    throw new RangeError(`非法牌种编码: ${type}`);
  }
  return type >= 27 ? 10 : (type % 9) + 1;
}

function getKoudianPermission(type) {
  const points = getKoudianPoints(type);
  return {
    points,
    canSelfDraw: points >= 3,
    canDiscardWin: points >= 6,
  };
}

function tileName(type) {
  if (!Number.isInteger(type) || type < 0 || type >= 34) return "未知";
  if (type < 9) return `${CN_NUMERALS[type + 1]}万`;
  if (type < 18) return `${CN_NUMERALS[type - 8]}筒`;
  if (type < 27) return `${CN_NUMERALS[type - 17]}条`;
  if (type < 31) return WIND_NAMES[type - 27];
  return DRAGON_NAMES[type - 31];
}

function tileShortGlyph(type) {
  if (type < 9) return { main: CN_NUMERALS[type + 1], sub: "万", num: String(type + 1), suit: SUIT_WAN };
  if (type < 18) return { main: String(type - 8), sub: "筒", num: String(type - 8), suit: SUIT_TONG };
  if (type < 27) return { main: String(type - 17), sub: "条", num: String(type - 17), suit: SUIT_TIAO };
  if (type < 31) return { main: WIND_CHARS[type - 27], sub: "风", num: WIND_CHARS[type - 27], suit: SUIT_WIND };
  return { main: DRAGON_CHARS[type - 31], sub: "", num: DRAGON_CHARS[type - 31], suit: SUIT_DRAGON };
}

/**
 * 构建洗混后的物理牌墙 (川麻 totalTiles=108 -> UIDs 0..107; 山西扣点 totalTiles=136 -> UIDs 0..135)
 */
function createShuffledWall(totalTiles = 108, rng = Math.random) {
  if (totalTiles !== 108 && totalTiles !== 136) {
    throw new Error(`不支持的牌墙张数: ${totalTiles}`);
  }
  const wall = new Array(totalTiles);
  for (let i = 0; i < totalTiles; i++) wall[i] = i;
  for (let i = totalTiles - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = wall[i];
    wall[i] = wall[j];
    wall[j] = tmp;
  }
  return wall;
}

/**
 * 手牌排序：正常花色按牌种升序排左侧，定缺花色 (missingSuit in 0..2) 自动归拢到最右侧醒目位置
 */
function sortHandUids(uids, missingSuit = -1) {
  return [...uids].sort((a, b) => {
    const ta = a >> 2;
    const tb = b >> 2;
    if (missingSuit >= 0) {
      const ma = typeToSuit(ta) === missingSuit ? 1 : 0;
      const mb = typeToSuit(tb) === missingSuit ? 1 : 0;
      if (ma !== mb) return ma - mb;
    }
    if (ta !== tb) return ta - tb;
    return a - b;
  });
}

function countsFromUids(uids, out = new Int8Array(34)) {
  out.fill(0);
  for (let i = 0; i < uids.length; i++) {
    out[uids[i] >> 2]++;
  }
  return out;
}

function countSelfOwnedTiles(concealedUids, melds, out = new Int8Array(34)) {
  countsFromUids(concealedUids, out);
  for (let i = 0; i < melds.length; i++) {
    const m = melds[i];
    if (Array.isArray(m.uids)) {
      for (let j = 0; j < m.uids.length; j++) {
        out[m.uids[j] >> 2]++;
      }
    } else if (Number.isInteger(m.tileType)) {
      const cnt = (m.kind === "kong_direct" || m.kind === "kong_added" || m.kind === "kong_concealed") ? 4 : 3;
      out[m.tileType] += cnt;
    }
  }
  return out;
}

module.exports = Object.assign(module.exports || {}, {
  SUIT_WAN,
  SUIT_TONG,
  SUIT_TIAO,
  SUIT_WIND,
  SUIT_DRAGON,
  SUIT_META,
  CN_NUMERALS,
  WIND_CHARS,
  WIND_NAMES,
  DRAGON_CHARS,
  DRAGON_NAMES,
  mulberry32,
  uidToType,
  uidToCopy,
  isValidTileType,
  isNumberTile,
  typeToSuit,
  typeToRank,
  getKoudianPoints,
  getKoudianPermission,
  tileName,
  tileShortGlyph,
  createShuffledWall,
  sortHandUids,
  countsFromUids,
  countSelfOwnedTiles
});
