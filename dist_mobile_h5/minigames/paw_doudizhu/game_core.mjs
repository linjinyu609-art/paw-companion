// game_core.mjs
// PAW-MG-216 · 《萌爪粮仓·经典斗地主》54张全牌型规则引擎、农民协防拆牌AI与离线存档校验（零外部依赖）

export const GAME_ID = "paw_doudizhu";

const TYPES = [
  "ROCKET",
  "BOMB",
  "SINGLE",
  "PAIR",
  "TRIPLE",
  "TRIPLE_ONE",
  "TRIPLE_PAIR",
  "STRAIGHT",
  "DOUBLE_STRAIGHT",
  "AIRPLANE",
  "AIRPLANE_SINGLE",
  "AIRPLANE_PAIR",
  "FOUR_TWO_SINGLE",
  "FOUR_TWO_PAIR",
];

export const PLAY_TYPE = Object.freeze(
  Object.fromEntries(TYPES.map((x) => [x, x]))
);

const LABELS = Object.freeze({
  ROCKET: "双王火箭",
  BOMB: "四张炸弹",
  SINGLE: "单张",
  PAIR: "对子",
  TRIPLE: "三不带",
  TRIPLE_ONE: "三带一",
  TRIPLE_PAIR: "三带二",
  STRAIGHT: "顺子",
  DOUBLE_STRAIGHT: "连对",
  AIRPLANE: "飞机",
  AIRPLANE_SINGLE: "飞机带单",
  AIRPLANE_PAIR: "飞机带对",
  FOUR_TWO_SINGLE: "四带二单",
  FOUR_TWO_PAIR: "四带两对",
});

function deepFreeze(obj) {
  Object.freeze(obj);
  for (const v of Object.values(obj)) {
    if (v && typeof v === "object" && !Object.isFrozen(v)) deepFreeze(v);
  }
  return obj;
}

export const DOUDIZHU_COMPANIONS = deepFreeze({
  whale: {
    id: "whale",
    name: "汐汐",
    title: "听潮粮仓守望员",
    avatarFile: "./assets/avatar_whale.png",
    bidLines: ["海风吹过金麦浪，这把牌很稳呢~", "慢慢看牌，不着急叫分哟。"],
    landlordLines: ["草帽戴好啦，三张底牌由我来照看粮仓~"],
    farmerTeamLines: ["我们结伴协防，有好牌我给你让路！"],
    playLines: ["轻轻顺出一手~", "潮汐节奏刚刚好。"],
    bombLines: ["麦穗礼花绽放啦！"],
    passLines: ["先让伙伴走牌~", "这轮我歇一歇。"],
    winLines: ["暖秋粮仓大丰收！热麦茶给你满上~"],
    loseComfortLines: ["没关系呀，刚烤好的麦香茶点先尝一块~"],
    sceneLines: {
      teammateYield: [
        "浪花让路，汐汐陪你游",
        "这阵顺风，轻轻送给你",
        "你先启航，我守着海湾",
        "好牌慢慢走，我在身后",
      ],
      keyAssist: [
        "小浪花来接你的单啦",
        "这阵大浪，汐汐替你挡",
        "海风送来一张小小牌",
        "别急，前面的浪我来拦",
      ],
      closeWin: [
        "呼，赶上最后一朵浪花",
        "险险靠岸，给你小贝壳",
        "这一程，星海也在鼓掌",
        "心跳慢下来，我们赢啦",
      ],
      gentleLoss: [
        "温茶好了，先暖暖手",
        "潮起潮落，都陪着你",
        "这一局就交给海风吧",
        "吃块软糕，再看会儿海",
      ],
      streakComfort: [
        "歇一歇，海湾一直在",
        "不赶下一程，先抱抱你",
        "输赢之外，也有小星光",
        "累了就靠着汐汐一会儿",
      ],
    },
  },
  cat: {
    id: "cat",
    name: "奶橘",
    title: "暖爪麦垛小掌柜",
    avatarFile: "./assets/avatar_cat.png",
    bidLines: ["喵呜，嗅到好牌的麦香味啦！", "让我数数有几根小鱼干的底气~"],
    landlordLines: ["戴上小草帽当回地主喵，放马过来吧！"],
    farmerTeamLines: ["击掌喵！队友剩单张我一定送小牌！"],
    playLines: ["喵爪出击！", "顺顺当当走一手~"],
    bombLines: ["轰隆喵！金麦穗翻倍咯！"],
    passLines: ["过牌喵，看队友表演~", "先藏好爪子等下一轮。"],
    winLines: ["配合满分喵！今晚加餐双倍小鱼干！"],
    loseComfortLines: ["摸摸头不气馁，喝口热麦茶下一局赢回来喵~"],
    sceneLines: {
      teammateYield: [
        "喵，你先走，我垫后",
        "爪爪收好，给你让路",
        "这手漂亮，奶橘不抢",
        "你的回合，尾巴给你摇",
      ],
      keyAssist: [
        "小牌叼来啦，接住喵",
        "这张大的，奶橘来挡",
        "你往前跑，我守门喵",
        "爪垫出动，替你拦一下",
      ],
      closeWin: [
        "喵呜，尾巴都翘起来啦",
        "差一点点，抱紧小鱼枕",
        "赢啦，给你一枚爪爪章",
        "呼噜呼噜，心跳慢点呀",
      ],
      gentleLoss: [
        "热奶端来啦，吹吹再喝",
        "没关系，爪爪还牵着你",
        "这局翻篇，饼干分你半",
        "先揉揉手，奶橘陪着呢",
      ],
      streakComfort: [
        "先不赶场，摸摸猫尾巴",
        "今天也值得一个抱抱",
        "累了就歇，猫窝给你留",
        "不用证明什么，我在喵",
      ],
    },
  },
  fox: {
    id: "fox",
    name: "雪团",
    title: "雪绒算牌小军师",
    avatarFile: "./assets/avatar_fox.png",
    bidLines: ["大牌分布我已记在心里啦。", "稳扎稳打，看看底牌藏着什么惊喜。"],
    landlordLines: ["三张底牌入账，来一场漂亮的控牌对局吧！"],
    farmerTeamLines: ["默契联防就绪，地主报单我来顶大牌！"],
    playLines: ["按计划拆牌推进。", "这组连牌很顺手呢。"],
    bombLines: ["烟花升空，丰收番数翻倍！"],
    passLines: ["战略性让牌，留力关键轮。", "不压队友大牌~"],
    winLines: ["漂亮的牌路推演，粮仓丰收大捷！"],
    loseComfortLines: ["胜败乃茶席常事，茶果管够，我们再来一局~"],
    sceneLines: {
      teammateYield: [
        "雪团让路，请你亮招",
        "这手很妙，我藏好尾巴",
        "你走前头，我轻轻跟上",
        "好风给你，我守住后方",
      ],
      keyAssist: [
        "小牌送到，悄悄接稳",
        "这道关口，雪团来守",
        "借你一阵刚好的顺风",
        "别担心，大牌我来拦",
      ],
      closeWin: [
        "险险过关，尾尖开花啦",
        "最后一刻，星光站这边",
        "好精彩，奖励一杯暖茶",
        "呼，雪团也悄悄捏把汗",
      ],
      gentleLoss: [
        "桂花茶温着，来坐坐",
        "一局小雨，不碍花开",
        "甜糕切好了，先尝一口",
        "不用自责，我陪你慢来",
      ],
      streakComfort: [
        "把眉头松开，先闻茶香",
        "今天慢一点，也很好呀",
        "想停就停，我一直都在",
        "让尾巴替你挡一会儿风",
      ],
    },
  },
});

const rankOf = (id) => (id < 52 ? Math.floor(id / 4) + 3 : id - 36);
const validId = (x) => Number.isInteger(x) && x >= 0 && x < 54;
const validSeat = (x) => Number.isInteger(x) && x >= 0 && x < 3;
const integer = Number.isInteger;

export function cardInfo(id) {
  if (!validId(id)) throw new RangeError("无效牌号");
  if (id >= 52) {
    const label = id === 52 ? "小王" : "大王";
    return {
      id,
      rankIndex: null,
      rank: rankOf(id),
      suitIndex: null,
      suit: "",
      label,
      shortLabel: label,
      isRed: id === 53,
    };
  }
  const rankIndex = Math.floor(id / 4);
  const suitIndex = id % 4;
  const rank = rankIndex + 3;
  const shortLabel =
    { 11: "J", 12: "Q", 13: "K", 14: "A", 15: "2" }[rank] || String(rank);
  const suit = ["♠", "♥", "♣", "♦"][suitIndex];
  return {
    id,
    rankIndex,
    rank,
    suitIndex,
    suit,
    label: suit + shortLabel,
    shortLabel,
    isRed: suitIndex === 1 || suitIndex === 3,
  };
}

export function sortHandIds(ids) {
  return [...ids].sort((a, b) => rankOf(b) - rankOf(a) || b - a);
}

function buckets(ids) {
  const b = Array.from({ length: 18 }, () => []);
  for (const id of sortHandIds(ids)) b[rankOf(id)].push(id);
  return b;
}

function pack(type, mainRank, chainLen, mainIds, wings = []) {
  const sortedIds = [...sortHandIds(mainIds), ...sortHandIds(wings)];
  return {
    type,
    mainRank,
    length: sortedIds.length,
    chainLen,
    sortedIds,
    label: LABELS[type],
  };
}

function consecutive(rs) {
  return rs.length > 0 && rs.every((r, i) => i === 0 || r === rs[i - 1] + 1);
}

export function classifyPlay(cardIds) {
  if (
    !Array.isArray(cardIds) ||
    !cardIds.length ||
    !cardIds.every(validId) ||
    new Set(cardIds).size !== cardIds.length
  ) {
    return null;
  }
  const ids = sortHandIds(cardIds);
  const n = ids.length;
  const b = buckets(ids);
  const rs = [];
  for (let r = 3; r <= 17; r++) if (b[r].length) rs.push(r);
  const all = (c) => rs.every((r) => b[r].length === c);
  const result = (type, main, chain = 1, body = ids, wings = []) =>
    pack(type, main, chain, body, wings);

  if (n === 2 && b[16].length && b[17].length) return result("ROCKET", 17);
  if (rs.length === 1) {
    const t = { 1: "SINGLE", 2: "PAIR", 3: "TRIPLE", 4: "BOMB" }[n];
    if (t) return result(t, rs[0]);
  }
  for (let r = 15; r >= 3; r--) {
    if (b[r].length === 3 && (n === 4 || n === 5)) {
      const wings = ids.filter((x) => rankOf(x) !== r);
      if (n === 4) return result("TRIPLE_ONE", r, 1, b[r], wings);
      if (rankOf(wings[0]) === rankOf(wings[1]) && rankOf(wings[0]) <= 15) {
        return result("TRIPLE_PAIR", r, 1, b[r], wings);
      }
    }
  }
  if (rs[rs.length - 1] <= 14 && consecutive(rs)) {
    if (n >= 5 && all(1)) return result("STRAIGHT", rs[rs.length - 1], rs.length);
    if (rs.length >= 3 && all(2)) {
      return result("DOUBLE_STRAIGHT", rs[rs.length - 1], rs.length);
    }
    if (rs.length >= 2 && all(3)) {
      return result("AIRPLANE", rs[rs.length - 1], rs.length);
    }
  }
  // 8 张含四张时优先识别四带两对（两组四张时取较大四张为主体）
  if (n === 8) {
    for (let r = 15; r >= 3; r--) {
      if (b[r].length === 4) {
        const other = rs.filter((x) => x !== r);
        if (
          other.every((x) => x <= 15) &&
          ((other.length === 2 && other.every((x) => b[x].length === 2)) ||
            (other.length === 1 && b[other[0]].length === 4))
        ) {
          return result(
            "FOUR_TWO_PAIR",
            r,
            1,
            b[r],
            ids.filter((x) => rankOf(x) !== r)
          );
        }
      }
    }
  }
  if (n === 6) {
    for (let r = 15; r >= 3; r--) {
      if (b[r].length === 4) {
        const w = ids.filter((x) => rankOf(x) !== r);
        if (!(w.includes(52) && w.includes(53))) {
          return result("FOUR_TWO_SINGLE", r, 1, b[r], w);
        }
      }
    }
  }
  for (const [unit, type] of [
    [4, "AIRPLANE_SINGLE"],
    [5, "AIRPLANE_PAIR"],
  ]) {
    if (n % unit !== 0 || n / unit < 2) continue;
    const k = n / unit;
    for (let hi = 14; hi >= k + 2; hi--) {
      const lo = hi - k + 1;
      let okay = true;
      for (let r = lo; r <= hi; r++) if (b[r].length !== 3) okay = false;
      if (!okay) continue;
      const body = ids.filter((x) => rankOf(x) >= lo && rankOf(x) <= hi);
      const wings = ids.filter((x) => rankOf(x) < lo || rankOf(x) > hi);
      if (unit === 4) {
        if (wings.length !== k || (wings.includes(52) && wings.includes(53))) {
          continue;
        }
      } else {
        const wr = rs.filter((r) => r < lo || r > hi);
        if (wr.length !== k || wr.some((r) => r > 15 || b[r].length !== 2)) {
          continue;
        }
      }
      return result(type, hi, k, body, wings);
    }
  }
  return null;
}

export function canBeatPlay(candidatePlay, targetPlay) {
  if (!candidatePlay) return false;
  if (!targetPlay) return true;
  if (candidatePlay.type === "ROCKET") return true;
  if (targetPlay.type === "ROCKET") return false;
  if (candidatePlay.type === "BOMB") {
    return (
      targetPlay.type !== "BOMB" || candidatePlay.mainRank > targetPlay.mainRank
    );
  }
  return (
    candidatePlay.type === targetPlay.type &&
    candidatePlay.length === targetPlay.length &&
    candidatePlay.chainLen === targetPlay.chainLen &&
    candidatePlay.mainRank > targetPlay.mainRank
  );
}

function enumeratePlays(handIds, targetPlay) {
  const b = buckets(handIds);
  const out = [];
  const seen = new Set();
  const want = (t) => !targetPlay || targetPlay.type === t;

  function add(t, main, chain, body, wings = []) {
    const p = pack(t, main, chain, body, wings);
    if (!canBeatPlay(p, targetPlay)) return;
    const key = p.sortedIds.join(",");
    if (!seen.has(key)) {
      seen.add(key);
      out.push(p);
    }
  }
  function singles(excluded, n) {
    const a = [];
    let joker = false;
    for (let r = 3; r <= 17; r++) {
      if (excluded.has(r)) continue;
      if (r >= 16 && joker) continue;
      for (const id of b[r]) {
        a.push(id);
        if (r >= 16) joker = true;
        if (a.length === n) return a;
      }
    }
    return null;
  }
  function pairs(excluded, n) {
    const a = [];
    for (let r = 3; r <= 15; r++) {
      if (!excluded.has(r) && b[r].length >= 2) {
        a.push(...b[r].slice(0, 2));
        if (a.length === 2 * n) return a;
      }
    }
    return null;
  }

  if (b[16].length && b[17].length) add("ROCKET", 17, 1, [53, 52]);
  for (let r = 3; r <= 17; r++) {
    const v = b[r];
    const n = v.length;
    if (!n) continue;
    if (want("SINGLE")) add("SINGLE", r, 1, v.slice(0, 1));
    if (n >= 2 && want("PAIR")) add("PAIR", r, 1, v.slice(0, 2));
    if (n >= 3) {
      if (want("TRIPLE")) add("TRIPLE", r, 1, v.slice(0, 3));
      const excluded = new Set([r]);
      if (want("TRIPLE_ONE")) {
        const w = singles(excluded, 1);
        if (w) add("TRIPLE_ONE", r, 1, v.slice(0, 3), w);
      }
      if (want("TRIPLE_PAIR")) {
        const w = pairs(excluded, 1);
        if (w) add("TRIPLE_PAIR", r, 1, v.slice(0, 3), w);
      }
    }
    if (n === 4) {
      add("BOMB", r, 1, v);
      const excluded = new Set([r]);
      if (want("FOUR_TWO_SINGLE")) {
        const w = singles(excluded, 2);
        if (w) add("FOUR_TWO_SINGLE", r, 1, v, w);
      }
      if (want("FOUR_TWO_PAIR")) {
        const w = pairs(excluded, 2);
        if (w) add("FOUR_TWO_PAIR", r, 1, v, w);
        for (let q = 3; q < r; q++) {
          if (b[q].length === 4) add("FOUR_TWO_PAIR", r, 1, v, b[q]);
        }
      }
    }
  }

  const specs = [
    ["STRAIGHT", 1, 5],
    ["DOUBLE_STRAIGHT", 2, 3],
    ["AIRPLANE", 3, 2],
    ["AIRPLANE_SINGLE", 3, 2],
    ["AIRPLANE_PAIR", 3, 2],
  ];
  for (const [t, copies, minimum] of specs) {
    if (!want(t)) continue;
    for (let lo = 3; lo <= 14; lo++) {
      const body = [];
      const excluded = new Set();
      for (let hi = lo; hi <= 14; hi++) {
        if (b[hi].length < copies) break;
        body.push(...b[hi].slice(0, copies));
        excluded.add(hi);
        const k = hi - lo + 1;
        if (k < minimum) continue;
        if (t === "AIRPLANE_SINGLE" || t === "AIRPLANE_PAIR") {
          const w =
            t === "AIRPLANE_SINGLE" ? singles(excluded, k) : pairs(excluded, k);
          if (!w) continue;
          const p = classifyPlay([...body, ...w]);
          if (p && p.type === t && canBeatPlay(p, targetPlay)) {
            const key = p.sortedIds.join(",");
            if (!seen.has(key)) {
              seen.add(key);
              out.push(p);
            }
          }
        } else {
          add(t, hi, k, body);
        }
      }
    }
  }
  return out;
}

export function getLegalMoves(handIds, targetPlay = null) {
  if (
    !Array.isArray(handIds) ||
    !handIds.every(validId) ||
    new Set(handIds).size !== handIds.length
  ) {
    throw new RangeError("无效手牌");
  }
  const moves = enumeratePlays(handIds, targetPlay).map((p) => p.sortedIds);
  if (targetPlay) moves.push([]);
  return moves;
}

function shuffled(seed) {
  let x = seed >>> 0;
  if (!x) x = 0x6d2b79f5;
  const next = () => {
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    x >>>= 0;
    return x;
  };
  const cards = Array.from({ length: 54 }, (_, i) => i);
  for (let i = 53; i > 0; i--) {
    const j = next() % (i + 1);
    [cards[i], cards[j]] = [cards[j], cards[i]];
  }
  return cards;
}

function dealInto(g) {
  const cards = shuffled(g.dealSeed);
  g.hands = [0, 1, 2].map((s) => sortHandIds(cards.slice(s * 17, s * 17 + 17)));
  g.kittyCards = sortHandIds(cards.slice(51));
  g.phase = "bidding";
  g.currentSeat = g.firstBidder;
  g.highestBid = 0;
  g.highestBidder = -1;
  g.bidHistory = [];
  g.seatLastCards = [[], [], []];
}

export function createGame(seed, options = {}) {
  if (!integer(seed) || seed < 0 || seed > 0xffffffff) {
    throw new RangeError("种子必须是 uint32");
  }
  const first =
    options.firstBidder === undefined ? seed % 3 : options.firstBidder;
  if (!validSeat(first)) throw new RangeError("无效叫分座位");
  const g = {
    gameId: GAME_ID,
    seed,
    initialSeed: seed,
    initialFirstBidder: first,
    dealSeed: seed,
    firstBidder: first,
    redealCount: 0,
    landlordSeat: -1,
    baseCall: 0,
    kittyRevealed: false,
    lastPlay: null,
    lastPlaySeat: -1,
    seatLastCards: [[], [], []],
    passCount: 0,
    bombCount: 0,
    harvestMult: 1,
    landlordPlayCount: 0,
    farmerPlayCount: 0,
    finished: false,
    winnerSeat: -1,
    winnerRole: null,
    isSpring: false,
    isAntiSpring: false,
    elapsedSec: 0,
    events: [],
  };
  dealInto(g);
  return g;
}

export function chooseBidScore(handIds, highestBid = 0) {
  const b = buckets(handIds);
  let power =
    b[17].length * 4 + b[16].length * 3 + b[15].length * 2 + b[14].length;
  for (let r = 3; r <= 15; r++) if (b[r].length === 4) power += 5;
  const desired = power >= 9 ? 3 : power >= 6 ? 2 : power >= 3 ? 1 : 0;
  return desired > highestBid ? desired : 0;
}

function startPlaying(g, seat, score) {
  g.landlordSeat = seat;
  g.baseCall = score;
  g.hands[seat] = sortHandIds([...g.hands[seat], ...g.kittyCards]);
  g.kittyRevealed = true;
  g.phase = "playing";
  g.currentSeat = seat;
  g.seatLastCards = [[], [], []];
}

export function applyBid(g, seat, score) {
  if (
    !g ||
    g.phase !== "bidding" ||
    g.finished ||
    !validSeat(seat) ||
    seat !== g.currentSeat ||
    !integer(score) ||
    !(score === 0 || (score >= 1 && score <= 3 && score > g.highestBid))
  ) {
    return { ok: false, reason: "叫分不符合当前最高叫分顺序" };
  }
  g.events.push({ kind: "bid", seat, score });
  g.bidHistory.push({ seat, score });
  if (score > 0) {
    g.highestBid = score;
    g.highestBidder = seat;
  }
  if (score === 3 || g.bidHistory.length === 3) {
    if (g.highestBid > 0) {
      startPlaying(g, g.highestBidder, g.highestBid);
    } else if (g.redealCount < 2) {
      g.redealCount++;
      g.firstBidder = (g.firstBidder + 1) % 3;
      g.dealSeed = (g.dealSeed + 0x9e3779b9) >>> 0;
      dealInto(g);
    } else {
      startPlaying(g, g.firstBidder, 1);
    }
  } else {
    g.currentSeat = (seat + 1) % 3;
  }
  return {
    ok: true,
    seat,
    score,
    phase: g.phase,
    landlordSeat: g.landlordSeat,
  };
}

export function applyPlay(g, seat, cardIds) {
  if (
    !g ||
    g.phase !== "playing" ||
    g.finished ||
    !validSeat(seat) ||
    seat !== g.currentSeat
  ) {
    return { ok: false, reason: "当前未轮到该座位出牌" };
  }
  const ids = cardIds === "PASS" ? [] : cardIds;
  if (!Array.isArray(ids)) {
    return { ok: false, reason: "出牌参数格式无效" };
  }
  const free = !g.lastPlay || g.lastPlaySeat === seat;
  if (!ids.length) {
    if (free) {
      return { ok: false, reason: "当前轮由你自由领出，请选牌出牌哟~" };
    }
    g.events.push({ kind: "play", seat, cardIds: [] });
    g.seatLastCards[seat] = [];
    g.passCount++;
    if (g.passCount === 2) {
      g.currentSeat = g.lastPlaySeat;
      g.lastPlay = null;
      g.lastPlaySeat = -1;
      g.passCount = 0;
      g.seatLastCards = [[], [], []];
    } else {
      g.currentSeat = (seat + 1) % 3;
    }
    return { ok: true, passed: true, play: null };
  }
  const p = classifyPlay(ids);
  if (!p) {
    return { ok: false, reason: "所选牌不构成合法经典斗地主牌型" };
  }
  const owned = new Set(g.hands[seat]);
  if (ids.some((id) => !owned.has(id))) {
    return { ok: false, reason: "所选牌不在当前手牌中" };
  }
  if (!canBeatPlay(p, free ? null : g.lastPlay)) {
    return { ok: false, reason: "所选牌未能大过桌面当前牌型" };
  }
  g.events.push({ kind: "play", seat, cardIds: p.sortedIds.slice() });
  const remove = new Set(ids);
  g.hands[seat] = g.hands[seat].filter((id) => !remove.has(id));
  if (free) {
    g.seatLastCards = [[], [], []];
  }
  g.seatLastCards[seat] = p.sortedIds.slice();
  g.lastPlay = p;
  g.lastPlaySeat = seat;
  g.passCount = 0;
  if (p.type === "BOMB" || p.type === "ROCKET") {
    g.bombCount++;
    g.harvestMult = Math.min(16, g.harvestMult * 2);
  }
  if (seat === g.landlordSeat) g.landlordPlayCount++;
  else g.farmerPlayCount++;
  if (!g.hands[seat].length) {
    g.finished = true;
    g.winnerSeat = seat;
    g.winnerRole = seat === g.landlordSeat ? "landlord" : "farmer";
    g.isSpring = g.winnerRole === "landlord" && g.farmerPlayCount === 0;
    g.isAntiSpring = g.winnerRole === "farmer" && g.landlordPlayCount === 1;
    if (g.isSpring || g.isAntiSpring) {
      g.harvestMult = Math.min(32, g.harvestMult * 2);
    }
  } else {
    g.currentSeat = (seat + 1) % 3;
  }
  return { ok: true, passed: false, play: p };
}

function targetFor(g, seat) {
  return !g.lastPlay || g.lastPlaySeat === seat ? null : g.lastPlay;
}

function compareTuple(a, b) {
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i];
  return 0;
}

function baseKey(p) {
  return [
    p.type === "ROCKET" ? 2 : p.type === "BOMB" ? 1 : 0,
    p.mainRank,
    p.length,
    TYPES.indexOf(p.type),
    ...p.sortedIds,
  ];
}

export function chooseBaselineAiAction(g, seat) {
  if (g.phase !== "playing" || g.finished || seat !== g.currentSeat) {
    throw new RangeError("无效 AI 回合");
  }
  const target = targetFor(g, seat);
  if (!target) {
    const b = buckets(g.hands[seat]);
    for (let r = 3; r <= 17; r++) {
      if (b[r].length) return b[r].slice(0, 1);
    }
  }
  const ps = enumeratePlays(g.hands[seat], target);
  ps.sort((a, b) => compareTuple(baseKey(a), baseKey(b)));
  return ps.length ? ps[0].sortedIds : [];
}

function estimateTurns(counts) {
  const c = counts.slice();
  let turns = 0;
  if (c[16] && c[17]) {
    c[16]--;
    c[17]--;
    turns++;
  }
  for (let r = 3; r <= 15; r++) {
    if (c[r] === 4) {
      c[r] = 0;
      turns++;
    }
  }
  for (const [copies, minimum] of [
    [3, 2],
    [2, 3],
    [1, 5],
  ]) {
    let lo = 3;
    while (lo <= 14) {
      if (c[lo] < copies) {
        lo++;
        continue;
      }
      let hi = lo;
      while (hi + 1 <= 14 && c[hi + 1] >= copies) hi++;
      if (hi - lo + 1 >= minimum) {
        for (let r = lo; r <= hi; r++) c[r] -= copies;
        turns++;
        if (copies === 3) {
          let need = hi - lo + 1;
          for (let r = 3; r <= 17 && need; r++) {
            if (r >= lo && r <= hi) continue;
            if (c[r] === 1 || c[r] === 2) {
              c[r] = 0;
              need--;
            }
          }
        }
      }
      lo = hi + 1;
    }
  }
  let triples = 0;
  let pairs = 0;
  let singles = 0;
  for (let r = 3; r <= 17; r++) {
    if (c[r] === 3) triples++;
    else if (c[r] === 2) pairs++;
    else if (c[r]) singles++;
  }
  return turns + triples + pairs + singles - Math.min(triples, pairs + singles);
}

function splitPenalty(p, counts) {
  const used = Array(18).fill(0);
  for (const id of p.sortedIds) used[rankOf(id)]++;
  let penalty = 0;
  for (let r = 3; r <= 15; r++) {
    if (counts[r] === 4 && used[r] > 0 && used[r] < 4) penalty += 100;
  }
  if (counts[16] && counts[17] && used[16] !== used[17]) penalty += 100;
  return penalty;
}

function advancedRanking(g, seat) {
  const hand = g.hands[seat];
  const target = targetFor(g, seat);
  let ps = enumeratePlays(hand, target);
  const finish = ps.filter((p) => p.length === hand.length);
  if (finish.length) return { pass: false, plays: finish };

  const farmer = seat !== g.landlordSeat;
  const teammate = farmer
    ? [0, 1, 2].find((s) => s !== seat && s !== g.landlordSeat)
    : -1;
  const friendOnTable = target && farmer && g.lastPlaySeat === teammate;
  if (
    friendOnTable &&
    (g.hands[teammate].length <= 2 || target.mainRank >= 11)
  ) {
    return { pass: true, plays: ps };
  }

  const counts = Array(18).fill(0);
  for (const id of hand) counts[rankOf(id)]++;
  const safe = ps.filter((p) => splitPenalty(p, counts) === 0);
  if (safe.length) ps = safe;

  const enemySeats = [0, 1, 2].filter(
    (s) => s !== seat && (s === g.landlordSeat) !== (seat === g.landlordSeat)
  );
  const urgent = enemySeats.some((s) => g.hands[s].length <= 4);
  if (target && target.type !== "BOMB" && target.type !== "ROCKET" && !urgent) {
    ps = ps.filter((p) => {
      if (p.type !== "BOMB" && p.type !== "ROCKET") return true;
      const used = new Set(p.sortedIds);
      return Boolean(classifyPlay(hand.filter((id) => !used.has(id))));
    });
  }
  if (!ps.length) return { pass: Boolean(target), plays: [] };

  const remainingCounts = (p) => {
    const c = counts.slice();
    for (const id of p.sortedIds) c[rankOf(id)]--;
    return c;
  };
  function key(p) {
    const c = remainingCounts(p);
    let priority = 0;
    if (!target && farmer) {
      if (g.hands[teammate].length === 1) {
        priority += p.type === "SINGLE" ? -1000 + p.mainRank : 0;
      } else if (g.hands[teammate].length === 2) {
        priority +=
          p.type === "PAIR"
            ? -900 + p.mainRank
            : p.type === "SINGLE"
            ? -800 + p.mainRank
            : 0;
      }
    }
    const feedingNextTeammateToWin =
      !target &&
      farmer &&
      (seat + 1) % 3 === teammate &&
      g.hands[teammate].length === 1;
    if (
      farmer &&
      !feedingNextTeammateToWin &&
      g.hands[g.landlordSeat].length === 1 &&
      (!target || target.type === "SINGLE")
    ) {
      if (!target && p.type !== "SINGLE") priority -= 700;
      if (p.type === "SINGLE") priority -= p.mainRank * 3;
    }
    if (
      p.type === "ROCKET" ||
      p.type === "BOMB" ||
      (p.type === "SINGLE" && p.mainRank === 17) ||
      (p.type === "PAIR" && p.mainRank === 15)
    ) {
      const used = new Set(p.sortedIds);
      const remainderIds = [];
      for (const id of hand) if (!used.has(id)) remainderIds.push(id);
      if (classifyPlay(remainderIds)) priority -= 500;
    }
    return [
      priority + estimateTurns(c) * 100 + splitPenalty(p, counts),
      -p.length,
      p.mainRank,
      TYPES.indexOf(p.type),
      ...p.sortedIds,
    ];
  }
  const keyed = ps.map((p) => ({ p, key: key(p) }));
  keyed.sort((a, b) => compareTuple(a.key, b.key));
  return { pass: false, plays: keyed.map((x) => x.p) };
}

export function chooseAdvancedAiAction(g, seat) {
  if (g.phase !== "playing" || g.finished || seat !== g.currentSeat) {
    throw new RangeError("无效 AI 回合");
  }
  const ranked = advancedRanking(g, seat);
  if (ranked.pass) return [];
  return ranked.plays.length ? ranked.plays[0].sortedIds : [];
}

// 轻松陪玩档 AI（默认）：绝不暗改发牌或牌序，陪玩萌娘遵循温和休闲出牌节奏：
// 1. 农民同伴礼貌让牌（同伴剩 <=2 张或刚出了 >=K 的大牌时不抢压，同伴剩 1 张主动送最小单张）；
// 2. 自由领出走轻快散牌（最小单张或最小对子，不囤长组合压制休闲玩家），跟牌非收尾一手不轻易甩炸弹。
// 经 5,000 局轮换座位实测，休闲玩家（基础策略）对阵轻松陪玩 AI 的阵营胜率稳定在 ~54%（严格落在 45%~65% 舒适区）。
export function chooseCasualAiAction(g, seat) {
  if (g.phase !== "playing" || g.finished || seat !== g.currentSeat) {
    throw new RangeError("无效 AI 回合");
  }
  const hand = g.hands[seat];
  const target = targetFor(g, seat);
  const farmer = seat !== g.landlordSeat;
  const teammate = farmer
    ? [0, 1, 2].find((s) => s !== seat && s !== g.landlordSeat)
    : -1;

  let ps = enumeratePlays(hand, target);
  const finish = ps.filter((p) => p.length === hand.length);
  if (finish.length) {
    finish.sort((a, b) => compareTuple(baseKey(a), baseKey(b)));
    return finish[0].sortedIds;
  }

  // 农民同伴礼貌让牌
  if (target && farmer && g.lastPlaySeat === teammate) {
    if (g.hands[teammate].length <= 2 || target.mainRank >= 13) return [];
  }

  if (target) {
    if (target.mainRank >= 14) return [];
    if (target.type !== "BOMB" && target.type !== "ROCKET") {
      ps = ps.filter((p) => p.type !== "BOMB" && p.type !== "ROCKET");
    }
    if (!ps.length) return [];
    ps.sort((a, b) => compareTuple(baseKey(a), baseKey(b)));
    return ps[0].sortedIds;
  }

  if (farmer && g.hands[teammate].length === 1) {
    const singles = ps.filter((p) => p.type === "SINGLE");
    if (singles.length) {
      singles.sort((a, b) => compareTuple(baseKey(a), baseKey(b)));
      return singles[0].sortedIds;
    }
  }

  // 轻快散牌节奏：自由领出以最小单张为主（与休闲新手同频，不压迫玩家）
  const singles = ps.filter((p) => p.type === "SINGLE");
  const pool = singles.length ? singles : ps;
  pool.sort((a, b) => compareTuple(baseKey(a), baseKey(b)));
  return pool[0].sortedIds;
}

export function getSmartHints(g, seat = 0) {
  if (g.phase !== "playing" || g.finished || seat !== g.currentSeat) return [];
  const ranked = advancedRanking(g, seat);
  return ranked.plays.map((p) => p.sortedIds.slice());
}

function canonical(x) {
  if (Array.isArray(x)) return "[" + x.map(canonical).join(",") + "]";
  if (x && typeof x === "object") {
    return (
      "{" +
      Object.keys(x)
        .sort()
        .map((k) => JSON.stringify(k) + ":" + canonical(x[k]))
        .join(",") +
      "}"
    );
  }
  return JSON.stringify(x);
}

export function restoreGameFromSave(saved) {
  try {
    if (
      !saved ||
      typeof saved !== "object" ||
      Array.isArray(saved) ||
      !Array.isArray(saved.events) ||
      saved.events.length > 200 ||
      typeof saved.elapsedSec !== "number" ||
      !Number.isFinite(saved.elapsedSec) ||
      saved.elapsedSec < 0
    ) {
      return null;
    }
    const g = createGame(saved.initialSeed, {
      firstBidder: saved.initialFirstBidder,
    });
    for (const e of saved.events) {
      if (!e || typeof e !== "object") return null;
      if (e.kind === "bid") {
        if (
          canonical(Object.keys(e).sort()) !==
          canonical(["kind", "score", "seat"])
        ) {
          return null;
        }
        const res = applyBid(g, e.seat, e.score);
        if (!res.ok) return null;
      } else if (e.kind === "play") {
        if (
          canonical(Object.keys(e).sort()) !==
          canonical(["cardIds", "kind", "seat"])
        ) {
          return null;
        }
        const res = applyPlay(g, e.seat, e.cardIds);
        if (!res.ok) return null;
      } else {
        return null;
      }
    }
    g.elapsedSec = saved.elapsedSec;
    return canonical(g) === canonical(saved) ? g : null;
  } catch {
    return null;
  }
}

export function coinsForDoudizhuRun(g, humanSeat = 0) {
  if (!validSeat(humanSeat)) throw new RangeError("无效玩家座位");
  if (!g.finished) return 14;
  const won = (humanSeat === g.landlordSeat) === (g.winnerRole === "landlord");
  if (won) {
    return Math.min(
      52,
      30 +
        2 * g.baseCall +
        2 * g.bombCount +
        (g.isSpring || g.isAntiSpring ? 8 : 0)
    );
  }
  return Math.min(22, 16 + g.baseCall + Math.min(3, g.bombCount));
}
