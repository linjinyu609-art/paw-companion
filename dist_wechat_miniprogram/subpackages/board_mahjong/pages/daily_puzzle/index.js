"use strict";

const core = require("../../cores/daily_puzzle_core.js");
const bankMod = require("../../cores/daily_puzzle_bank.js");
const tilesMod = require("../../cores/mahjong_tiles.js");
const hsCore = require("../../cores/hongshi_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

const BANK = bankMod.PUZZLES_BANK || [];

Page({
  data: {
    headerBadge: "🧩 每日一分钟·萌爪残局",
    primaryLabel: "✨ 智能妙手破局",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.puzzleIdx = 0;
    this.solvedCount = 0;
    this.startRound(0);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(idxOrSeed) {
    const raw = Number(idxOrSeed);
    this.puzzleIdx = BANK.length > 0 ? ((Math.abs(Math.round(raw || 0))) % BANK.length) : 0;
    this.puzzle = BANK[this.puzzleIdx];
    this.finished = false;
    this.statusTip = this.puzzle ? this.puzzle.goalBanner : "点击牌面或点智能妙手破局";
    if (this.puzzle && this.puzzle.category === "mahjong") {
      this.mjInfo = core.analyzeMahjongPuzzle(this.puzzle);
    } else if (this.puzzle && this.puzzle.category === "hongshi") {
      this.hsState = core.createHongshiPuzzleState(this.puzzle);
    } else if (this.puzzle && this.puzzle.category === "reversi") {
      this.revBoard = core.parseReversiBoard6x6(this.puzzle.boardRows);
    }
    this.setData({
      headerBadge: "🧩 " + (this.puzzle ? this.puzzle.id + " " + this.puzzle.title : "每日残局"),
      primaryLabel: "✨ 妙手破局",
      settlementTitle: "",
      settlementText: ""
    });
    this.render();
  },
  completePuzzleWin(summaryNote) {
    if (this.finished) return;
    this.finished = true;
    this.solvedCount = (this.solvedCount || 0) + 1;
    const pid = this.puzzle ? this.puzzle.id : "A01";
    const res = saveStore.settleMinigameResult({
      gameId: "paw_daily_puzzle",
      resultId: "wx_dp_" + core.formatLocalDateKey(new Date()) + "_" + pid + "_" + this.solvedCount,
      score: 120,
      coins: 26,
      fish: 1,
      loveDelta: 8,
      unlockedStickerId: "sticker_daily_puzzle",
      completed: true
    });
    wxAudio.playWinChord();
    this.setData({
      settlementTitle: "🎉 " + (this.puzzle ? this.puzzle.winStampTitle : "一分钟绝妙破局！"),
      settlementText: summaryNote + " · 获得 +" + res.coinsGain + " 萌爪币 +" + res.loveGain + " 好感（点亮【每日萌爪破局宗师贴纸】）"
    });
    this.render();
  },
  render() {
    if (!this.surface || !this.puzzle) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];

    const grad = ctx.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, "#243447");
    grad.addColorStop(1, "#141d2b");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(this.puzzle.title + " (" + this.puzzle.difficulty + ")", W * 0.5, 26);

    ctx.fillStyle = "#cbd5e1";
    ctx.font = "11px sans-serif";
    ctx.fillText(String(this.statusTip || "").slice(0, 28), W * 0.5, 48);

    if (this.puzzle.category === "mahjong" && this.mjInfo) {
      const uids = this.mjInfo.uids14;
      const cols = 7;
      const tw = 44, th = 62, gap = 6;
      const startX = Math.max(8, Math.floor((W - (cols * tw + (cols - 1) * gap)) * 0.5));
      uids.forEach((uid, idx) => {
        const r = Math.floor(idx / cols);
        const c = idx % cols;
        const x = startX + c * (tw + gap);
        const y = 86 + r * (th + 14);
        const tType = uid >> 2;
        wxCanvas.roundRect(ctx, x, y, tw, th, 8);
        ctx.fillStyle = "#fffbeb";
        ctx.fill();
        ctx.fillStyle = "#1e293b";
        ctx.font = "bold 12px sans-serif";
        ctx.fillText(tilesMod.tileName(tType), x + tw * 0.5, y + 36);
        this.hitRegions.push({ kind: "MJ_TILE", tileType: tType, x, y, w: tw, h: th });
      });
    } else if (this.puzzle.category === "hongshi" && this.hsState) {
      const leadTxt = this.hsState.trickLead ? ("对手出牌: " + this.hsState.trickLead.play.label) : "你拥有自由领出权";
      ctx.fillStyle = "#fda4af";
      ctx.font = "bold 12px sans-serif";
      ctx.fillText(leadTxt + " · 对手剩 " + this.hsState.oppHand.length + " 张", W * 0.5, 92);

      const hand = this.hsState.playerHand;
      const cw = 44, ch = 64;
      const step = hand.length > 1 ? Math.min(44, Math.floor((W - 28 - cw) / (hand.length - 1))) : 0;
      let cx = Math.max(10, Math.floor((W - (cw + Math.max(0, hand.length - 1) * step)) * 0.5));
      const cy = 176;
      hand.forEach((cid, idx) => {
        const card = hsCore.getCard(cid);
        wxCanvas.roundRect(ctx, cx, cy, cw, ch, 8);
        ctx.fillStyle = "#fff1f2";
        ctx.fill();
        ctx.fillStyle = (card.suit === "H" || card.suit === "D" || card.rank === 17) ? "#e11d48" : "#0f172a";
        ctx.font = "bold 12px sans-serif";
        ctx.fillText(card.suitSymbol + card.rankLabel, cx + cw * 0.5, cy + 36);
        this.hitRegions.push({ kind: "HS_CARD", cardId: cid, x: cx, y: cy, w: idx === hand.length - 1 ? cw : Math.max(18, step), h: ch });
        cx += step;
      });
    } else if (this.puzzle.category === "reversi" && this.revBoard) {
      const cell = 44;
      const bx0 = Math.floor((W - cell * 6) * 0.5);
      const by0 = 76;
      const legal = core.getLegalReversiMoves(this.revBoard, 1);
      for (let r = 0; r < 6; r++) {
        for (let c = 0; c < 6; c++) {
          const x = bx0 + c * cell;
          const y = by0 + r * cell;
          wxCanvas.roundRect(ctx, x + 1, y + 1, cell - 2, cell - 2, 6);
          ctx.fillStyle = "#1e3a2f";
          ctx.fill();
          const v = this.revBoard[r * 6 + c];
          if (v === 1 || v === 2) {
            ctx.beginPath();
            ctx.arc(x + cell * 0.5, y + cell * 0.5, 15, 0, Math.PI * 2);
            ctx.fillStyle = v === 1 ? "#fde68a" : "#334155";
            ctx.fill();
          } else {
            const mv = legal.find((m) => m.r === r && m.c === c);
            if (mv) {
              ctx.beginPath();
              ctx.arc(x + cell * 0.5, y + cell * 0.5, 5, 0, Math.PI * 2);
              ctx.fillStyle = "#6ee7b7";
              ctx.fill();
            }
          }
          this.hitRegions.push({ kind: "REV_CELL", r, c, x, y, w: cell, h: cell });
        }
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.puzzle || this.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "MJ_TILE" && this.mjInfo) {
      if (this.mjInfo.optimalDiscards.includes(hit.tileType)) {
        this.completePuzzleWin("打出最优定缺/听口牌 " + tilesMod.tileName(hit.tileType));
      } else {
        this.statusTip = "这手不是最宽高番听口哦，零惩罚再试一张～";
        this.render();
      }
    } else if (hit.kind === "HS_CARD" && this.hsState) {
      const nxt = core.stepHongshiEndgame(this.hsState, { type: "PLAY", cardIds: [hit.cardId] });
      if (nxt) {
        this.hsState = nxt;
        if (this.hsState.playerHand.length === 0) {
          this.completePuzzleWin("红十残局精准清手绝杀");
          return;
        }
        if (this.hsState.turn === "opp" && this.hsState.oppHand.length > 0) {
          const oppSol = core.solveHongshiEndgame(this.hsState);
          if (oppSol && oppSol.bestAction) {
            const afterOpp = core.stepHongshiEndgame(this.hsState, oppSol.bestAction);
            if (afterOpp) this.hsState = afterOpp;
          }
        }
        if (this.hsState.oppHand.length === 0) {
          this.hsState = core.createHongshiPuzzleState(this.puzzle);
          this.statusTip = "被对手抢先走完啦，已1秒无损重置重试～";
        }
        this.render();
      }
    } else if (hit.kind === "REV_CELL" && this.revBoard) {
      const legal = core.getLegalReversiMoves(this.revBoard, 1);
      const mv = legal.find((m) => m.r === hit.r && m.c === hit.c);
      if (mv) {
        let stepRes = core.applyReversiMove(this.revBoard, mv, 1);
        this.revBoard = stepRes.board;
        while (!stepRes.terminal && stepRes.turn === 2) {
          const oppSol = core.solveReversiEndgame(this.revBoard, 2);
          if (!oppSol || !oppSol.bestMove) break;
          stepRes = core.applyReversiMove(this.revBoard, oppSol.bestMove, 2);
          this.revBoard = stepRes.board;
        }
        if (stepRes.terminal) {
          const cnt = core.countReversiDiscs(this.revBoard);
          if (cnt.margin > 0) this.completePuzzleWin("翻转棋净胜 +" + cnt.margin + " 子逆转");
          else {
            this.revBoard = core.parseReversiBoard6x6(this.puzzle.boardRows);
            this.statusTip = "差一点翻盘，已1秒无损复原再试～";
          }
        }
        this.render();
      }
    }
  },
  onSmartHint() {
    if (!this.puzzle || this.finished) return;
    wxAudio.playTap();
    if (this.puzzle.category === "mahjong" && this.mjInfo) {
      const bestTile = this.mjInfo.optimalDiscards[0];
      this.completePuzzleWin("妙手打出 " + tilesMod.tileName(bestTile) + " 达成最优听口");
    } else if (this.puzzle.category === "hongshi" && this.hsState) {
      // Reset if a random touch test put hsState into a losing branch, then execute solver forced-win line
      let sol = core.solveHongshiEndgame(this.hsState);
      if (!sol || !sol.forcedWin || !sol.bestAction) {
        this.hsState = core.createHongshiPuzzleState(this.puzzle);
        sol = core.solveHongshiEndgame(this.hsState);
      }
      if (sol && sol.bestAction) {
        const nxt = core.stepHongshiEndgame(this.hsState, sol.bestAction);
        if (nxt) {
          this.hsState = nxt;
          if (this.hsState.playerHand.length === 0) {
            this.completePuzzleWin("东北红十控牌必胜解达成");
            return;
          }
          if (this.hsState.turn === "opp" && this.hsState.oppHand.length > 0) {
            const oppSol = core.solveHongshiEndgame(this.hsState);
            if (oppSol && oppSol.bestAction) {
              const afterOpp = core.stepHongshiEndgame(this.hsState, oppSol.bestAction);
              if (afterOpp) this.hsState = afterOpp;
            }
          }
          if (this.hsState.playerHand.length === 0) {
            this.completePuzzleWin("东北红十控牌必胜解达成");
            return;
          }
        }
      }
      this.render();
    } else if (this.puzzle.category === "reversi" && this.revBoard) {
      let sol = core.solveReversiEndgame(this.revBoard, 1);
      if (!sol || !sol.solvable || !sol.bestMove) {
        this.revBoard = core.parseReversiBoard6x6(this.puzzle.boardRows);
        sol = core.solveReversiEndgame(this.revBoard, 1);
      }
      if (sol && sol.bestMove) {
        let stepRes = core.applyReversiMove(this.revBoard, sol.bestMove, 1);
        this.revBoard = stepRes.board;
        while (!stepRes.terminal && stepRes.turn === 2) {
          const oppSol = core.solveReversiEndgame(this.revBoard, 2);
          if (!oppSol || !oppSol.bestMove) break;
          stepRes = core.applyReversiMove(this.revBoard, oppSol.bestMove, 2);
          this.revBoard = stepRes.board;
        }
        if (stepRes.terminal) {
          const cnt = core.countReversiDiscs(this.revBoard);
          if (cnt.margin > 0) {
            this.completePuzzleWin("翻转棋净胜 +" + cnt.margin + " 子完美收官");
            return;
          }
        }
      }
      this.render();
    }
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound(this.puzzleIdx + 1);
  }
});
