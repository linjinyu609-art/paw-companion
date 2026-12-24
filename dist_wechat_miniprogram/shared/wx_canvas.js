"use strict";

function getSystemMetrics() {
  let info = { windowWidth: 390, windowHeight: 844, pixelRatio: 2, safeArea: { top: 44, bottom: 810, left: 0, right: 390 } };
  try {
    if (typeof wx !== "undefined") {
      if (typeof wx.getWindowInfo === "function") {
        info = Object.assign(info, wx.getWindowInfo());
      } else if (typeof wx.getSystemInfoSync === "function") {
        info = Object.assign(info, wx.getSystemInfoSync());
      }
    }
  } catch (_) {}
  const dpr = Math.min(3, Math.max(1, Number(info.pixelRatio) || 2));
  const safeTop = (info.safeArea && Number(info.safeArea.top)) || 24;
  const safeBottomInset = Math.max(0, (Number(info.windowHeight) || 844) - ((info.safeArea && Number(info.safeArea.bottom)) || (Number(info.windowHeight) || 844)));
  return {
    windowWidth: Number(info.windowWidth) || 390,
    windowHeight: Number(info.windowHeight) || 844,
    dpr,
    safeTop,
    safeBottomInset
  };
}

function bindCanvas2D(page, selector, onReadyCallback) {
  const metrics = getSystemMetrics();
  const query = wx.createSelectorQuery().in(page);
  query
    .select(selector || "#gameCanvas")
    .fields({ node: true, size: true, rect: true })
    .exec((res) => {
      const hit = res && res[0];
      if (!hit || !hit.node) return;
      const canvas = hit.node;
      const cssW = Math.max(280, Math.round(Number(hit.width) || metrics.windowWidth - 16));
      const cssH = Math.max(280, Math.round(Number(hit.height) || 460));
      const dpr = metrics.dpr;
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
      const ctx = canvas.getContext("2d");
      if (ctx.setTransform) {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      } else if (ctx.scale) {
        ctx.scale(dpr, dpr);
      }
      onReadyCallback({
        canvas,
        ctx,
        width: cssW,
        height: cssH,
        dpr,
        rectLeft: Number(hit.left) || 0,
        rectTop: Number(hit.top) || 0,
        metrics
      });
    });
}

function loadCanvasImages(canvas, mapObj, onLoaded) {
  const out = {};
  const keys = Object.keys(mapObj || {});
  if (!canvas || typeof canvas.createImage !== "function" || keys.length === 0) {
    if (onLoaded) onLoaded(out);
    return out;
  }
  let pending = keys.length;
  for (const k of keys) {
    try {
      const img = canvas.createImage();
      img.onload = () => {
        img.complete = true;
        if (!img.naturalWidth) img.naturalWidth = img.width || 64;
        if (!img.naturalHeight) img.naturalHeight = img.height || 64;
        pending -= 1;
        if (pending <= 0 && onLoaded) onLoaded(out);
      };
      img.onerror = () => {
        pending -= 1;
        if (pending <= 0 && onLoaded) onLoaded(out);
      };
      img.src = mapObj[k];
      out[k] = img;
    } catch (_) {
      pending -= 1;
      if (pending <= 0 && onLoaded) onLoaded(out);
    }
  }
  return out;
}

function extractTouchPoint(ev, rectLeft, rectTop) {
  const t = (ev && ev.touches && ev.touches[0]) || (ev && ev.changedTouches && ev.changedTouches[0]) || (ev && ev.detail) || {};
  if (typeof t.x === "number" && typeof t.y === "number") {
    return { x: t.x, y: t.y };
  }
  const cx = Number(t.clientX || t.pageX || 0);
  const cy = Number(t.clientY || t.pageY || 0);
  return { x: cx - (rectLeft || 0), y: cy - (rectTop || 0) };
}

function hitTestRegions(regions, pt) {
  if (!Array.isArray(regions) || !pt) return null;
  for (let i = regions.length - 1; i >= 0; i--) {
    const r = regions[i];
    if (pt.x >= r.x - 1 && pt.x <= r.x + r.w + 1 && pt.y >= r.y - 1 && pt.y <= r.y + r.h + 1) {
      return r;
    }
  }
  return null;
}

function roundRect(ctx, x, y, w, h, r) {
  const rad = Math.max(0, Math.min(r, w * 0.5, h * 0.5));
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

module.exports = {
  getSystemMetrics,
  bindCanvas2D,
  loadCanvasImages,
  extractTouchPoint,
  hitTestRegions,
  roundRect
};
