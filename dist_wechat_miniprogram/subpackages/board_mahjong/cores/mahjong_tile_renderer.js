"use strict";
/**
 * shared/mahjong/tile_renderer.mjs
 * 第五期 (Cycle 5) 全套萌化软萌果冻玉方砖 + 三档 LOD (LOD-A / LOD-B / LOD-C) 高辨识度牌面渲染器
 * - 三层奶油果冻玉石圆润方砖：草莓粉玉立体底座 (#E58392 + #B55B6D) + 蜜桃果冻夹层 (#FFC6BD) + 暖奶霜釉面 (#FFFDF8 -> #F7EBDD)
 * - 蜜桃粉玉猫爪绗缝牌背 (drawTileBack)：与浅奶白正面形成鲜明明度反差
 * - 三档逻辑牌宽 LOD 防糊团：
 *   - LOD-A (w >= 32px): 完整软萌细节 (肉垫趾豆、胖竹笋双嫩叶芽、水彩五瓣樱花印、猫耳相框与招财金铃章)
 *   - LOD-B (22 <= w < 32px): 副露与宽屏牌河，保留圆润造型与糖霜色块，收敛细碎趾豆与叶脉
 *   - LOD-C (w < 22px): 紧凑牌河，高对比圆润糖豆/胖笋几何，相邻元素净间距 >= 1px，7/8/9 点一眼秒认
 */

const { CN_NUMERALS, WIND_CHARS, typeToSuit, typeToRank } = require("./mahjong_tiles.js");

function roundRectPath(ctx, x, y, w, h, r) {
  const rad = Math.max(0, Math.min(r, w * 0.5, h * 0.5));
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

function getTileLod(w) {
  if (w >= 32) return "A";
  if (w >= 22) return "B";
  return "C";
}

function drawSparkleStar(ctx, cx, cy, r, color = "#FFFDF8") {
  ctx.save();
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(cx, cy - r);
  ctx.quadraticCurveTo(cx, cy, cx + r, cy);
  ctx.quadraticCurveTo(cx, cy, cx, cy + r);
  ctx.quadraticCurveTo(cx, cy, cx - r, cy);
  ctx.quadraticCurveTo(cx, cy, cx, cy - r);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

/**
 * 绘制软萌猫爪印章 (通用矢量辅助：掌心微凹心形肉垫 + 3~4 颗圆润趾豆)
 */
function drawCutePawStamp(ctx, cx, cy, radius, fill, toeCount = 4, alpha = 1) {
  ctx.save();
  ctx.globalAlpha *= alpha;
  ctx.fillStyle = fill;

  // 掌心饱满扁圆肉垫
  const padW = radius * 0.62;
  const padH = radius * 0.48;
  const padY = cy + radius * 0.18;
  ctx.beginPath();
  ctx.ellipse(cx, padY, padW, padH, 0, 0, Math.PI * 2);
  ctx.fill();

  // 趾豆弧线排布
  if (toeCount === 4) {
    const angles = [-0.88, -0.30, 0.30, 0.88];
    const dist = radius * 0.66;
    const tr = radius * 0.22;
    for (let i = 0; i < 4; i++) {
      const tx = cx + Math.sin(angles[i]) * dist;
      const ty = cy + radius * 0.12 - Math.cos(angles[i]) * dist * 0.88;
      ctx.beginPath();
      ctx.arc(tx, ty, tr, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (toeCount === 3) {
    const angles = [-0.68, 0, 0.68];
    const dist = radius * 0.62;
    const tr = radius * 0.23;
    for (let i = 0; i < 3; i++) {
      const tx = cx + Math.sin(angles[i]) * dist;
      const ty = cy + radius * 0.12 - Math.cos(angles[i]) * dist * 0.85;
      ctx.beginPath();
      ctx.arc(tx, ty, tr, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.restore();
}

/**
 * 绘制蜜桃樱花粉玉猫爪绗缝牌背 (暗杠盖牌 / 对手立牌 / 余牌装饰)
 * - 保持外框 (x, y, w, h) 零偏移
 */
function drawTileBack(ctx, x, y, w, h, sprites = {}, opts = {}) {
  const lod = getTileLod(w);
  const r = lod === "A" ? Math.min(10.5, w * 0.23) : Math.min(5.0, w * 0.19);
  const baseH = lod === "A" ? Math.max(3.6, h * 0.088) : Math.max(1.6, h * 0.07);
  const faceH = h - baseH * 0.62;

  ctx.save();

  // 1. 接触暗影 (禁用粉色发光，采用沉稳莓棕接触影)
  ctx.fillStyle = "rgba(46, 20, 31, 0.28)";
  roundRectPath(ctx, x + (lod === "A" ? 0.9 : 0.5), y + (lod === "A" ? 2.2 : 1.1), w, h - 0.5, r);
  ctx.fill();

  // 2. 底层奶霜粉玉底座包边
  ctx.fillStyle = "#FCEAE3";
  roundRectPath(ctx, x, y + baseH * 0.55, w, h - baseH * 0.55, r);
  ctx.fill();
  ctx.strokeStyle = "#9E4760";
  ctx.lineWidth = lod === "A" ? 1.1 : 0.85;
  ctx.stroke();

  // 3. 蜜桃樱花粉玉牌背主面
  roundRectPath(ctx, x, y, w, faceH, r);
  ctx.save();
  ctx.clip();

  const backSprite = sprites.tileBackPeach || null;
  if (lod === "A" && backSprite && backSprite.complete && backSprite.naturalWidth > 0) {
    ctx.drawImage(backSprite, x - 1.5, y - 1.5, w + 3, faceH + 3);
  } else {
    const grad = ctx.createLinearGradient(x, y, x, y + faceH);
    grad.addColorStop(0, opts.tintTop || "#F5A3AE");
    grad.addColorStop(0.52, "#E1768B");
    grad.addColorStop(1, opts.tintBottom || "#C25771");
    ctx.fillStyle = grad;
    ctx.fillRect(x, y, w, faceH);

    // LOD-A 菱形绗缝柔纹
    if (lod === "A") {
      ctx.strokeStyle = "rgba(255, 240, 232, 0.22)";
      ctx.lineWidth = 0.8;
      const step = Math.max(7, w * 0.24);
      for (let d = -faceH; d < w + faceH; d += step) {
        ctx.beginPath();
        ctx.moveTo(x + d, y);
        ctx.lineTo(x + d + faceH * 0.65, y + faceH);
        ctx.moveTo(x + d, y + faceH);
        ctx.lineTo(x + d + faceH * 0.65, y);
        ctx.stroke();
      }
    }

    // 暖金奶白内框
    if (lod !== "C") {
      const inset = lod === "A" ? 3.2 : 2.0;
      ctx.strokeStyle = "rgba(255, 236, 214, 0.72)";
      ctx.lineWidth = lod === "A" ? 1.1 : 0.8;
      roundRectPath(ctx, x + inset, y + inset, w - inset * 2, faceH - inset * 2, Math.max(2, r - 2));
      ctx.stroke();
    }

    // 中心圆润奶油猫爪压纹
    const cx = x + w * 0.5;
    const cy = y + faceH * 0.52;
    drawCutePawStamp(ctx, cx, cy, Math.min(w, faceH) * (lod === "C" ? 0.30 : 0.28), "rgba(255, 241, 226, 0.88)", lod === "C" ? 3 : 4);
    if (lod === "A") {
      drawSparkleStar(ctx, x + 6, y + 6, 2.2, "rgba(255, 245, 235, 0.8)");
      drawSparkleStar(ctx, x + w - 6, y + faceH - 6, 2.2, "rgba(255, 245, 235, 0.8)");
    }
  }
  ctx.restore();

  // 外轮廓线
  ctx.strokeStyle = "#A44A63";
  ctx.lineWidth = lod === "A" ? 1.1 : 0.9;
  roundRectPath(ctx, x + 0.45, y + 0.45, w - 0.9, faceH - 0.9, r);
  ctx.stroke();

  ctx.restore();
}

/**
 * 绘制三层奶油蜜桃果冻玉石圆润方砖正面 + 三档 LOD 全萌化牌面
 * - 严格保持传入外框 (x, y, w, h) 不变，确保点击热区 0 漂移
 */
function drawTileFace(ctx, x, y, w, h, tileType, sprites = {}, opts = {}) {
  const lod = getTileLod(w);
  const r = lod === "A" ? Math.min(10.5, w * 0.235) : (lod === "B" ? Math.min(5.2, w * 0.19) : Math.min(3.6, w * 0.18));
  const selected = Boolean(opts.selected);
  const isMissingSuit = Boolean(opts.isMissingSuit);
  const dimmed = Boolean(opts.dimmed);
  const highlightWin = Boolean(opts.highlightWin);
  const isLocked = Boolean(opts.isLocked);
  const pointsBadge = opts.pointsBadge || null;

  const baseTotalH = lod === "A" ? Math.max(4.6, h * 0.098) : (lod === "B" ? Math.max(2.4, h * 0.08) : Math.max(1.6, h * 0.07));
  const jellyMidH = lod === "A" ? Math.max(2.0, baseTotalH * 0.44) : Math.max(0.9, baseTotalH * 0.42);
  const faceH = h - baseTotalH * 0.72;

  ctx.save();

  // 01. 环境接触投影 (沉稳莓棕阴影，选中/胡牌时叠加暖金星芒外环)
  if (selected) {
    ctx.fillStyle = "rgba(236, 72, 153, 0.30)";
    roundRectPath(ctx, x - 2, y - 2, w + 4, h + 3.5, r + 2);
    ctx.fill();
  } else if (highlightWin) {
    ctx.fillStyle = "rgba(245, 158, 11, 0.34)";
    roundRectPath(ctx, x - 2, y - 2, w + 4, h + 3.5, r + 2);
    ctx.fill();
  } else {
    ctx.fillStyle = "rgba(45, 20, 31, 0.28)";
    roundRectPath(ctx, x + (lod === "A" ? 0.8 : 0.4), y + (lod === "A" ? 2.3 : 1.1), w, h - 0.4, r);
    ctx.fill();
  }

  // 02 & 03. 底层草莓粉玉立体底座 (#E88693 + #B55B6D 结构暗缘)
  ctx.fillStyle = isMissingSuit ? "#DF8B57" : "#E88693";
  roundRectPath(ctx, x, y + baseTotalH * 0.32, w, h - baseTotalH * 0.32, r);
  ctx.fill();
  ctx.strokeStyle = isMissingSuit ? "#9F5228" : "#B55B6D";
  ctx.lineWidth = lod === "A" ? 1.15 : 0.9;
  ctx.stroke();

  // 04. 中层蜜桃果冻夹层 (#FFC6BD)
  ctx.fillStyle = isMissingSuit ? "#FFD3AF" : "#FFC6BD";
  roundRectPath(ctx, x, y + jellyMidH * 0.45, w, faceH + jellyMidH * 0.55, r);
  ctx.fill();

  // 05. 上层暖奶霜柔光釉面 (高明度 Y >= 0.91，与暖豆沙桌面对比度 >= 5.5:1)
  roundRectPath(ctx, x, y, w, faceH, r);
  ctx.save();
  ctx.clip();
  const glaze = ctx.createLinearGradient(x, y, x, y + faceH);
  if (isMissingSuit) {
    glaze.addColorStop(0.0, "#FFFBF5");
    glaze.addColorStop(0.55, "#FFF3E4");
    glaze.addColorStop(1.0, "#FCE2C8");
  } else if (highlightWin) {
    glaze.addColorStop(0.0, "#FFFDF7");
    glaze.addColorStop(0.6, "#FFF8E4");
    glaze.addColorStop(1.0, "#FDECC8");
  } else {
    glaze.addColorStop(0.00, "#FFFDF8");
    glaze.addColorStop(0.38, "#FFF9F0");
    glaze.addColorStop(0.82, "#FFF6EA");
    glaze.addColorStop(1.00, "#F7EADC");
  }
  ctx.fillStyle = glaze;
  ctx.fillRect(x, y, w, faceH);

  // 06. 顶部圆弧釉面柔白高光 (严禁横穿中央图案)
  if (lod !== "C") {
    ctx.strokeStyle = "rgba(255, 255, 255, 0.88)";
    ctx.lineWidth = lod === "A" ? 1.5 : 1.0;
    roundRectPath(ctx, x + 1.2, y + 1.1, w - 2.4, faceH - 2.2, Math.max(2, r - 1));
    ctx.stroke();
  }
  ctx.restore();

  // 07. 牌面核心萌化花纹绘制 (LOD-A / LOD-B / LOD-C)
  drawKawaiiTileGlyph(ctx, x, y, w, faceH, tileType, lod, sprites);

  // 08. 左上角迷你速读角标 (仅在 LOD-A w >= 32px 且为序数牌时绘制，字体圆润清晰)
  if (lod === "A" && tileType < 27) {
    const rank = typeToRank(tileType);
    const suit = typeToSuit(tileType);
    ctx.font = `800 ${Math.max(8.5, Math.round(w * 0.215))}px "PingFang SC", "Hiragino Maru Gothic ProN", -apple-system, sans-serif`;
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillStyle = suit === 0 ? "#B8294B" : suit === 1 ? "#35569B" : "#187063";
    ctx.fillText(String(rank), x + 3.6, y + 2.4);
  }

  // 09. 锁手状态底部蓝青细锁条 (山西报听锁手 / 川麻血流锁手)
  if (isLocked && lod !== "C") {
    ctx.fillStyle = "rgba(40, 111, 135, 0.82)";
    roundRectPath(ctx, x + w * 0.22, y + faceH - 3.2, w * 0.56, 2.0, 1);
    ctx.fill();
  }

  // 10. 压暗遮罩 (川麻非优先出牌采用暖灰紫半透明柔雾，绝不使用整牌透明以防透出桌布)
  if (dimmed) {
    ctx.fillStyle = "rgba(88, 72, 98, 0.27)";
    roundRectPath(ctx, x, y, w, faceH, r);
    ctx.fill();
  }

  // 11. 外轮廓与选中/胡牌状态描边
  ctx.strokeStyle = selected
    ? "#C83267"
    : highlightWin
    ? "#D97706"
    : isMissingSuit
    ? "#D96B27"
    : "#BC8A85";
  ctx.lineWidth = selected || highlightWin ? 1.9 : (lod === "A" ? 1.15 : 0.95);
  roundRectPath(ctx, x + 0.5, y + 0.5, w - 1, faceH - 1, r);
  ctx.stroke();

  if (selected && lod === "A") {
    drawSparkleStar(ctx, x + w - 4.5, y + 4.5, 3.2, "#F59E0B");
  }

  // 12. 规则角标 (仅在 w >= 26px 时绘制文字角标，防止挤占小牌河牌面)
  if (w >= 26) {
    if (isMissingSuit) {
      const bw = Math.max(12, Math.round(w * 0.33));
      const bh = Math.max(11, Math.round(w * 0.29));
      ctx.fillStyle = "#C2410C";
      roundRectPath(ctx, x + w - bw - 1.8, y + 1.8, bw, bh, 4);
      ctx.fill();
      ctx.fillStyle = "#FFFDF8";
      ctx.font = `800 ${Math.max(8, Math.round(bh * 0.72))}px -apple-system, "PingFang SC", sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("缺", x + w - bw * 0.5 - 1.8, y + 1.8 + bh * 0.52);
    } else if (pointsBadge) {
      const isTwoDigits = String(pointsBadge.text).length >= 2;
      const bw = Math.max(isTwoDigits ? 14 : 12, Math.round(w * (isTwoDigits ? 0.37 : 0.32)));
      const bh = Math.max(11, Math.round(w * 0.28));
      ctx.fillStyle = pointsBadge.bg || "#8D304B";
      roundRectPath(ctx, x + w - bw - 1.8, y + 1.8, bw, bh, 4);
      ctx.fill();
      ctx.fillStyle = "#FFFDF8";
      ctx.font = `800 ${Math.max(7.5, Math.round(bh * 0.72))}px -apple-system, "PingFang SC", sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(pointsBadge.text, x + w - bw * 0.5 - 1.8, y + 1.8 + bh * 0.53);
    }
  }

  ctx.restore();
}

// ==================== 全 34 种萌化牌面三档 LOD 核心绘制 ====================

function drawKawaiiTileGlyph(ctx, x, y, w, h, tileType, lod, sprites) {
  const cx = x + w * 0.5;
  const cy = y + h * 0.52;

  // 一、万子 (0..8): 水彩五瓣樱花+粉肉垫浅底纹 + 圆润深藏青一~九 + 珊瑚朱砂红「万」
  if (tileType >= 0 && tileType < 9) {
    const rank = tileType + 1;
    if (lod !== "C") {
      drawSakuraWatermark(ctx, cx, y + h * 0.54, Math.min(w, h) * 0.33);
    }
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#23314C";
    ctx.font = `900 ${Math.round(w * (lod === "C" ? 0.48 : 0.43))}px "Hiragino Maru Gothic ProN", "Yuanti SC", "STKaiti", "PingFang SC", sans-serif`;
    ctx.fillText(CN_NUMERALS[rank], cx, y + h * 0.34);

    ctx.fillStyle = "#D43652";
    ctx.font = `900 ${Math.round(w * (lod === "C" ? 0.50 : 0.45))}px "Hiragino Maru Gothic ProN", "Yuanti SC", "STKaiti", "PingFang SC", sans-serif`;
    ctx.fillText("万", cx, y + h * 0.73);
    return;
  }

  // 二、筒子 (9..17): 草莓粉肉垫 / 海盐蓝莓豆 / 薄荷青梅豆 三色糖霜体系
  if (tileType >= 9 && tileType < 18) {
    const rank = tileType - 8;
    drawKawaiiTong(ctx, x, y, w, h, rank, lod, sprites);
    return;
  }

  // 三、条子 (18..26): 1条腮红肥啾团雀 + 2..9条圆头胖竹笋嫩叶
  if (tileType >= 18 && tileType < 27) {
    const rank = tileType - 17;
    if (rank === 1) {
      drawOneBambooBird(ctx, x, y, w, h, lod, sprites);
      return;
    }
    drawKawaiiBambooShoots(ctx, x, y, w, h, rank, lod);
    return;
  }

  // 四、风牌 (27..30: 东南西北): 暖杏樱云猫爪小角印软框 + 圆润浓墨大字
  if (tileType >= 27 && tileType < 31) {
    const ch = WIND_CHARS[tileType - 27];
    if (lod === "A") {
      ctx.strokeStyle = "rgba(225, 112, 134, 0.34)";
      ctx.lineWidth = 1.1;
      roundRectPath(ctx, x + w * 0.14, y + h * 0.15, w * 0.72, h * 0.70, 5);
      ctx.stroke();
      drawCutePawStamp(ctx, x + w * 0.24, y + h * 0.75, w * 0.085, "rgba(225, 91, 126, 0.24)", 3);
    }
    ctx.fillStyle = "#232C43";
    ctx.font = `900 ${Math.round(w * (lod === "C" ? 0.62 : 0.55))}px "Hiragino Maru Gothic ProN", "Yuanti SC", "STKaiti", "PingFang SC", sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(ch, cx, cy + 1);
    return;
  }

  // 五、三元牌 (31: 红中招财金铃爱心章, 32: 发财金铃四叶草章, 33: 白板粉蓝双猫耳肉垫相框)
  if (tileType === 31) {
    const sp = sprites.kawaiiZhong || sprites.sealZhong;
    if (lod !== "C" && sp && sp.complete && sp.naturalWidth > 0) {
      const s = Math.min(w * 0.82, h * 0.76);
      ctx.drawImage(sp, cx - s * 0.5, cy - s * 0.5, s, s);
    } else {
      if (lod !== "C") {
        // 矢量爱心金铃红中底座回退
        ctx.fillStyle = "rgba(225, 91, 126, 0.16)";
        ctx.beginPath();
        ctx.arc(cx, cy, w * 0.33, 0, Math.PI * 2);
        ctx.fill();
        drawGoldenBellTiny(ctx, cx, y + h * 0.20, w * 0.09);
      }
      ctx.fillStyle = "#CE2847";
      ctx.font = `900 ${Math.round(w * (lod === "C" ? 0.62 : 0.54))}px "Hiragino Maru Gothic ProN", "STKaiti", "PingFang SC", sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("中", cx, cy + (lod === "C" ? 1 : 2));
    }
    return;
  }

  if (tileType === 32) {
    const sp = sprites.kawaiiFa || sprites.sealFa;
    if (lod !== "C" && sp && sp.complete && sp.naturalWidth > 0) {
      const s = Math.min(w * 0.82, h * 0.76);
      ctx.drawImage(sp, cx - s * 0.5, cy - s * 0.5, s, s);
    } else {
      if (lod !== "C") {
        ctx.fillStyle = "rgba(21, 102, 91, 0.15)";
        ctx.beginPath();
        ctx.arc(cx, cy, w * 0.33, 0, Math.PI * 2);
        ctx.fill();
        drawGoldenBellTiny(ctx, cx, y + h * 0.20, w * 0.09);
      }
      ctx.fillStyle = "#116B62";
      ctx.font = `900 ${Math.round(w * (lod === "C" ? 0.60 : 0.52))}px "Hiragino Maru Gothic ProN", "STKaiti", "PingFang SC", sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("发", cx, cy + (lod === "C" ? 1 : 2));
    }
    return;
  }

  if (tileType === 33) {
    const sp = sprites.kawaiiBai || sprites.sealBai;
    if (lod !== "C" && sp && sp.complete && sp.naturalWidth > 0) {
      const fw = w * 0.78;
      const fh = h * 0.75;
      ctx.drawImage(sp, cx - fw * 0.5, cy - fh * 0.5, fw, fh);
    } else {
      drawCatEarWhiteDragonFrame(ctx, x, y, w, h, lod);
    }
  }
}

function drawSakuraWatermark(ctx, cx, cy, r) {
  ctx.save();
  ctx.fillStyle = "rgba(236, 114, 152, 0.16)";
  for (let i = 0; i < 5; i++) {
    const ang = (i * Math.PI * 2) / 5 - Math.PI * 0.5;
    const px = cx + Math.cos(ang) * r * 0.55;
    const py = cy + Math.sin(ang) * r * 0.55;
    ctx.beginPath();
    ctx.ellipse(px, py, r * 0.42, r * 0.27, ang, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "rgba(251, 191, 36, 0.22)";
  ctx.beginPath();
  ctx.arc(cx, cy, r * 0.18, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawGoldenBellTiny(ctx, cx, cy, r) {
  ctx.save();
  ctx.fillStyle = "#F59E0B";
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#78350F";
  ctx.beginPath();
  ctx.arc(cx, cy + r * 0.25, r * 0.28, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawCatEarWhiteDragonFrame(ctx, x, y, w, h, lod) {
  ctx.save();
  const fx = x + w * 0.19;
  const fy = y + h * 0.23;
  const fw = w * 0.62;
  const fh = h * 0.58;

  // 顶部左右两只软萌小猫耳
  ctx.fillStyle = "#6286CE";
  // 左耳
  ctx.beginPath();
  ctx.moveTo(fx + 1, fy + 3);
  ctx.lineTo(fx + fw * 0.16, fy - h * 0.09);
  ctx.lineTo(fx + fw * 0.36, fy + 2);
  ctx.closePath();
  ctx.fill();
  // 右耳
  ctx.beginPath();
  ctx.moveTo(fx + fw - 1, fy + 3);
  ctx.lineTo(fx + fw * 0.84, fy - h * 0.09);
  ctx.lineTo(fx + fw * 0.64, fy + 2);
  ctx.closePath();
  ctx.fill();

  if (lod !== "C") {
    ctx.fillStyle = "#F9A8BC";
    ctx.beginPath();
    ctx.moveTo(fx + fw * 0.08, fy + 2);
    ctx.lineTo(fx + fw * 0.17, fy - h * 0.045);
    ctx.lineTo(fx + fw * 0.28, fy + 2);
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(fx + fw * 0.92, fy + 2);
    ctx.lineTo(fx + fw * 0.83, fy - h * 0.045);
    ctx.lineTo(fx + fw * 0.72, fy + 2);
    ctx.closePath();
    ctx.fill();
  }

  // 双层粉蓝相框
  ctx.strokeStyle = "#4F77C4";
  ctx.lineWidth = Math.max(1.5, w * 0.062);
  roundRectPath(ctx, fx, fy, fw, fh, Math.max(2.5, w * 0.1));
  ctx.stroke();

  if (lod !== "C") {
    ctx.strokeStyle = "#F28BA8";
    ctx.lineWidth = Math.max(1.0, w * 0.032);
    roundRectPath(ctx, fx + 2.2, fy + 2.2, fw - 4.4, fh - 4.4, Math.max(1.8, w * 0.07));
    ctx.stroke();
    drawCutePawStamp(ctx, x + w * 0.5, fy + fh * 0.54, w * 0.12, "rgba(225, 91, 126, 0.25)", 3);
  }
  ctx.restore();
}

// ==================== 筒子：草莓粉肉垫 / 蓝莓豆 / 青梅豆 ====================

const TONG_PALETTES = {
  berry: { rim: "#A72F52", body: "#E15B7E", light: "#FFC4D0" },
  blue:  { rim: "#2E4C8C", body: "#4F77C4", light: "#C5DDF8" },
  plum:  { rim: "#15665B", body: "#2E937C", light: "#B2E8D4" },
};

const TONG_KAWAII_LAYOUTS = {
  1: [[0.50, 0.54, "berry", 1.76]],
  2: [[0.50, 0.35, "blue", 1.15], [0.50, 0.73, "plum", 1.15]],
  3: [[0.31, 0.31, "blue", 1.00], [0.50, 0.53, "berry", 1.02], [0.69, 0.75, "plum", 1.00]],
  4: [
    [0.33, 0.35, "blue", 0.97], [0.67, 0.35, "plum", 0.97],
    [0.33, 0.73, "plum", 0.97], [0.67, 0.73, "blue", 0.97],
  ],
  5: [
    [0.32, 0.33, "blue", 0.89], [0.68, 0.33, "plum", 0.89],
    [0.50, 0.54, "berry", 0.93],
    [0.32, 0.74, "plum", 0.89], [0.68, 0.74, "blue", 0.89],
  ],
  6: [
    [0.33, 0.30, "plum", 0.84], [0.67, 0.30, "plum", 0.84],
    [0.33, 0.54, "berry", 0.84], [0.67, 0.54, "berry", 0.84],
    [0.33, 0.77, "berry", 0.84], [0.67, 0.77, "berry", 0.84],
  ],
  7: [
    [0.28, 0.26, "plum", 0.72], [0.50, 0.32, "plum", 0.72], [0.72, 0.38, "plum", 0.72],
    [0.34, 0.59, "berry", 0.78], [0.66, 0.59, "berry", 0.78],
    [0.34, 0.80, "berry", 0.78], [0.66, 0.80, "berry", 0.78],
  ],
  8: [
    [0.34, 0.25, "blue", 0.70], [0.66, 0.25, "blue", 0.70],
    [0.34, 0.44, "blue", 0.70], [0.66, 0.44, "blue", 0.70],
    [0.34, 0.63, "blue", 0.70], [0.66, 0.63, "blue", 0.70],
    [0.34, 0.82, "blue", 0.70], [0.66, 0.82, "blue", 0.70],
  ],
  9: [
    [0.25, 0.30, "blue", 0.68],  [0.50, 0.30, "blue", 0.68],  [0.75, 0.30, "blue", 0.68],
    [0.25, 0.55, "berry", 0.68], [0.50, 0.55, "berry", 0.68], [0.75, 0.55, "berry", 0.68],
    [0.25, 0.80, "plum", 0.68],  [0.50, 0.80, "plum", 0.68],  [0.75, 0.80, "plum", 0.68],
  ],
};

function drawKawaiiTong(ctx, x, y, w, h, rank, lod, sprites) {
  // 1 筒：特大粉樱猫爪肉垫水彩圆章
  if (rank === 1) {
    const cx = x + w * 0.5;
    const cy = y + h * 0.55;
    const sp = sprites.tongOnePaw;
    if (lod === "A" && sp && sp.complete && sp.naturalWidth > 0) {
      const s = Math.min(w * 0.78, h * 0.72);
      ctx.drawImage(sp, cx - s * 0.5, cy - s * 0.5, s, s);
      return;
    }
    const r = Math.min(w, h) * (lod === "C" ? 0.25 : 0.27);
    const pal = TONG_PALETTES.berry;
    ctx.save();
    // 暖金花边外圈
    if (lod !== "C") {
      ctx.fillStyle = "#F59E0B";
      ctx.beginPath();
      ctx.arc(cx, cy, r * 1.16, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = pal.rim;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = pal.body;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.84, 0, Math.PI * 2);
    ctx.fill();

    if (lod !== "C") {
      drawCutePawStamp(ctx, cx, cy, r * 0.72, "#FFF5F7", lod === "A" ? 4 : 3);
    } else {
      ctx.fillStyle = "#FFFDF8";
      ctx.beginPath();
      ctx.arc(cx, cy, r * 0.36, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
    return;
  }

  const baseR = Math.min(w, h) * 0.124;
  const pts = TONG_KAWAII_LAYOUTS[rank] || TONG_KAWAII_LAYOUTS[2];

  for (let i = 0; i < pts.length; i++) {
    const [nx, ny, palKey, scale] = pts[i];
    const pal = TONG_PALETTES[palKey];
    const cx = x + w * nx;
    const cy = y + h * ny;
    const r = baseR * scale;

    ctx.save();
    // 深色糖霜轮廓圆 (确保在任何尺寸下粒粒分明)
    ctx.fillStyle = pal.rim;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();

    // 饱满果冻主体
    ctx.fillStyle = pal.body;
    ctx.beginPath();
    ctx.arc(cx, cy, r * (lod === "C" ? 0.72 : 0.80), 0, Math.PI * 2);
    ctx.fill();

    if (lod === "A") {
      if (rank <= 6) {
        // 2~6 筒 LOD-A：内嵌可爱三趾小肉垫
        drawCutePawStamp(ctx, cx, cy, r * 0.72, pal.light, 3);
      } else {
        // 7~9 筒 LOD-A：饱满微凹果冻小肉垫掌心 + 单点晶莹高光 (绝不拆成 5 个碎点)
        ctx.fillStyle = pal.light;
        ctx.beginPath();
        ctx.ellipse(cx, cy + r * 0.12, r * 0.44, r * 0.33, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "#FFFFFF";
        ctx.beginPath();
        ctx.arc(cx - r * 0.24, cy - r * 0.26, Math.max(0.8, r * 0.16), 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (lod === "B") {
      // LOD-B：清爽糖霜亮芯点
      ctx.fillStyle = pal.light;
      ctx.beginPath();
      ctx.arc(cx, cy, r * 0.36, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }
}

// ==================== 条子：1条腮红肥啾团雀 + 2~9条圆头胖竹笋嫩叶 ====================

function drawOneBambooBird(ctx, x, y, w, h, lod, sprites) {
  const cx = x + w * 0.5;
  const cy = y + h * 0.54;
  const sp = sprites.birdChubby || sprites.birdOne;
  if (lod !== "C" && sp && sp.complete && sp.naturalWidth > 0) {
    const s = Math.min(w * 0.80, h * 0.72);
    ctx.drawImage(sp, cx - s * 0.5, cy - s * 0.48, s, s);
    return;
  }
  // 软萌圆滚滚腮红肥啾矢量造型 (同时服务 LOD-C 极小牌河)
  const r = Math.min(w, h) * 0.25;
  ctx.save();
  ctx.fillStyle = "#E07A5F";
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#FFF5EB";
  ctx.beginPath();
  ctx.ellipse(cx, cy + r * 0.22, r * 0.72, r * 0.55, 0, 0, Math.PI * 2);
  ctx.fill();
  // 腮红与小豆眼
  ctx.fillStyle = "#F43F5E";
  ctx.beginPath();
  ctx.arc(cx - r * 0.42, cy + r * 0.02, r * 0.18, 0, Math.PI * 2);
  ctx.arc(cx + r * 0.42, cy + r * 0.02, r * 0.18, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#1E293B";
  ctx.beginPath();
  ctx.arc(cx - r * 0.28, cy - r * 0.16, Math.max(0.9, r * 0.13), 0, Math.PI * 2);
  ctx.arc(cx + r * 0.28, cy - r * 0.16, Math.max(0.9, r * 0.13), 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

const SHOOT_PALETTES = {
  mint:  { rim: "#146356", body: "#2B947B", belly: "#A6E8D2", leaf: "#38B28B" },
  blue:  { rim: "#2E4C8C", body: "#4F78C4", belly: "#C4DCF8", leaf: "#60A5FA" },
  peach: { rim: "#A72F52", body: "#E45D80", belly: "#FFC7D4", leaf: "#FB7185" },
};

const BAMBOO_SHOOT_LAYOUTS = {
  2: [[0.50, 0.36, "blue"], [0.50, 0.72, "mint"]],
  3: [[0.50, 0.33, "blue"], [0.34, 0.72, "mint"], [0.66, 0.72, "mint"]],
  4: [
    [0.35, 0.36, "blue"], [0.65, 0.36, "mint"],
    [0.35, 0.72, "mint"], [0.65, 0.72, "blue"],
  ],
  5: [
    [0.30, 0.36, "mint"], [0.70, 0.36, "blue"],
    [0.50, 0.54, "peach"],
    [0.30, 0.72, "blue"], [0.70, 0.72, "mint"],
  ],
  6: [
    [0.30, 0.36, "mint"], [0.50, 0.36, "mint"], [0.70, 0.36, "mint"],
    [0.30, 0.72, "blue"], [0.50, 0.72, "blue"], [0.70, 0.72, "blue"],
  ],
  7: [
    [0.50, 0.25, "peach"],
    [0.30, 0.51, "mint"], [0.50, 0.51, "blue"], [0.70, 0.51, "mint"],
    [0.30, 0.78, "mint"], [0.50, 0.78, "blue"], [0.70, 0.78, "mint"],
  ],
  8: [
    [0.26, 0.36, "mint"], [0.42, 0.36, "mint"], [0.58, 0.36, "mint"], [0.74, 0.36, "mint"],
    [0.26, 0.72, "blue"], [0.42, 0.72, "blue"], [0.58, 0.72, "blue"], [0.74, 0.72, "blue"],
  ],
  9: [
    [0.29, 0.27, "blue"], [0.50, 0.27, "peach"], [0.71, 0.27, "mint"],
    [0.29, 0.54, "blue"], [0.50, 0.54, "peach"], [0.71, 0.54, "mint"],
    [0.29, 0.81, "blue"], [0.50, 0.81, "peach"], [0.71, 0.81, "mint"],
  ],
};

function drawSingleBambooShoot(ctx, cx, cy, sw, sh, pal, lod, dense) {
  ctx.save();

  // LOD-C 极小牌河：高对比上窄下圆胖胶囊笋，杜绝粘连
  if (lod === "C") {
    ctx.fillStyle = pal.rim;
    roundRectPath(ctx, cx - sw * 0.5, cy - sh * 0.5, sw, sh, sw * 0.48);
    ctx.fill();
    ctx.fillStyle = pal.body;
    roundRectPath(ctx, cx - sw * 0.36, cy - sh * 0.38, sw * 0.72, sh * 0.76, sw * 0.36);
    ctx.fill();
    ctx.restore();
    return;
  }

  // LOD-A 顶部软萌嫩芽小叶尖
  if (lod === "A") {
    ctx.fillStyle = pal.leaf;
    if (!dense) {
      // 2~6 条：双小嫩叶耳朵
      ctx.beginPath();
      ctx.ellipse(cx - sw * 0.22, cy - sh * 0.50, sw * 0.20, sh * 0.13, -0.5, 0, Math.PI * 2);
      ctx.ellipse(cx + sw * 0.22, cy - sh * 0.50, sw * 0.20, sh * 0.13, 0.5, 0, Math.PI * 2);
      ctx.fill();
    } else {
      // 7~9 条：单颗圆润小芽尖
      ctx.beginPath();
      ctx.arc(cx, cy - sh * 0.50, sw * 0.20, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // 上尖圆润、下腹胖乎乎的水滴胖竹笋轮廓
  const topY = cy - sh * 0.48;
  const botY = cy + sh * 0.50;
  const halfW = sw * 0.54;

  function shootPath(scale = 1) {
    const hw = halfW * scale;
    const ty = cy - sh * 0.46 * scale;
    const by = cy + sh * 0.48 * scale;
    ctx.beginPath();
    ctx.moveTo(cx, ty);
    ctx.bezierCurveTo(cx + hw * 0.85, ty + sh * 0.22 * scale, cx + hw * 1.08, by - sh * 0.18 * scale, cx + hw * 0.75, by - sh * 0.04 * scale);
    ctx.quadraticCurveTo(cx, by + sh * 0.08 * scale, cx - hw * 0.75, by - sh * 0.04 * scale);
    ctx.bezierCurveTo(cx - hw * 1.08, by - sh * 0.18 * scale, cx - hw * 0.85, ty + sh * 0.22 * scale, cx, ty);
    ctx.closePath();
  }

  ctx.fillStyle = pal.rim;
  shootPath(1.0);
  ctx.fill();

  ctx.fillStyle = pal.body;
  shootPath(0.80);
  ctx.fill();

  // 胖肚肚浅色柔光与奶白圆弧笋衣节纹
  if (lod === "A") {
    ctx.fillStyle = pal.belly;
    ctx.beginPath();
    ctx.ellipse(cx, botY - sh * 0.22, halfW * 0.42, sh * 0.15, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.strokeStyle = "rgba(255, 253, 248, 0.88)";
  ctx.lineWidth = Math.max(0.9, sh * 0.09);
  ctx.beginPath();
  ctx.arc(cx, cy + sh * 0.04, halfW * 0.52, 0.2 * Math.PI, 0.8 * Math.PI);
  ctx.stroke();

  ctx.restore();
}

function drawKawaiiBambooShoots(ctx, x, y, w, h, rank, lod) {
  const pts = BAMBOO_SHOOT_LAYOUTS[rank] || BAMBOO_SHOOT_LAYOUTS[2];
  const dense = rank >= 7;
  const sw = Math.max(lod === "C" ? 2.6 : 3.6, w * (rank === 8 ? 0.122 : dense ? 0.138 : 0.165));
  const sh = h * (dense ? 0.205 : 0.255);
  for (let i = 0; i < pts.length; i++) {
    const [nx, ny, palKey] = pts[i];
    drawSingleBambooShoot(ctx, x + w * nx, y + h * ny, sw, sh, SHOOT_PALETTES[palKey], lod, dense);
  }
}

/**
 * 绘制温馨治愈「暖樱木外框 + 低明度暖豆沙猫爪茶席桌垫」(保证牌面对比度 >= 5:1，核心牌河区局部对比 <= 1.07:1)
 */
function drawWarmKawaiiTeaTable(ctx, W, H, theme = "berry") {
  ctx.save();

  // 1. 暖樱桃木茶案外框
  const woodGrad = ctx.createLinearGradient(0, 0, 0, H);
  woodGrad.addColorStop(0, "#7C4D4B");
  woodGrad.addColorStop(0.5, "#633B3A");
  woodGrad.addColorStop(1, "#4C2B2B");
  ctx.fillStyle = woodGrad;
  ctx.fillRect(0, 0, W, H);

  // 2. 内嵌沉稳暖豆沙莓茶绒面桌垫 (相对亮度 Y ~ 0.07 <= 0.33，烘托高明度奶霜果冻牌)
  const pad = 5;
  const matGrad = ctx.createRadialGradient(W * 0.5, H * 0.44, 18, W * 0.5, H * 0.48, Math.max(W, H) * 0.68);
  if (theme === "shanxi") {
    // 晋韵暖枣泥豆沙粉茶绒
    matGrad.addColorStop(0, "#633B48");
    matGrad.addColorStop(0.62, "#4B2B36");
    matGrad.addColorStop(1, "#351D26");
  } else {
    // 川麻暖焙茶莓果绒
    matGrad.addColorStop(0, "#5E3B49");
    matGrad.addColorStop(0.62, "#472B37");
    matGrad.addColorStop(1, "#321D26");
  }
  ctx.fillStyle = matGrad;
  roundRectPath(ctx, pad, pad, W - pad * 2, H - pad * 2, 13);
  ctx.fill();

  // 暖香槟金内嵌丝线
  ctx.strokeStyle = "rgba(255, 214, 202, 0.28)";
  ctx.lineWidth = 1.3;
  roundRectPath(ctx, pad + 1.5, pad + 1.5, W - (pad + 1.5) * 2, H - (pad + 1.5) * 2, 11.5);
  ctx.stroke();

  // 3. 外围四角轻柔散落樱花瓣 (绝不进入中央牌河与手牌核心识别区!)
  const corners = [
    [20, 18, 0.3],
    [W - 22, 20, -0.5],
    [18, H - 16, 1.1],
    [W - 20, H - 16, -1.0],
  ];
  ctx.fillStyle = "rgba(255, 196, 210, 0.16)";
  for (const [px, py, rot] of corners) {
    ctx.beginPath();
    ctx.ellipse(px, py, 6.5, 3.8, rot, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.ellipse(px + 7, py + 4, 4.5, 2.6, rot + 0.7, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.restore();
}

module.exports = Object.assign(module.exports || {}, {
  roundRectPath,
  getTileLod,
  drawCutePawStamp,
  drawTileBack,
  drawTileFace,
  drawWarmKawaiiTeaTable
});
