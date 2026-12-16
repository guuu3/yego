/*
 * 帳票ページの描画（SVG）。帳票定義の罫線・固定文字をそのまま描き、欄を重ねる。
 * 座標は帳票定義と同じ PDF の座標（pt、原点は左下）。SVG では y を反転する。
 * ここで描くのは入力とプレビューのための表現。成果物の PDF は formkit が帳票定義から再生成する（design v2 §1）。
 */
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const FONT = "'IPAGothic', 'IPAゴシック', 'Noto Sans JP', 'Hiragino Kaku Gothic ProN', 'Yu Gothic', sans-serif";

  function el(name, attrs, parent) {
    const e = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  }

  /** 罫線と固定文字（様式そのもの）を描いた SVG を返す */
  function pageSvg(form) {
    const [W, H] = form.page_size;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "page", "font-family": FONT });
    el("rect", { x: 0, y: 0, width: W, height: H, class: "paper" }, svg);
    const g = el("g", { class: "lines" }, svg);
    // 線の太さは線ごとに違うので、太さごとにまとめて描く
    const byW = {};
    for (const [o, c, a, b, w] of form.lines) {
      const k = (w || 0.5).toFixed(2);
      byW[k] = (byW[k] || "") + (o === "h" ? `M${a} ${H - c}H${b}` : `M${c} ${H - a}V${H - b}`);
    }
    for (const [w, path] of Object.entries(byW)) el("path", { d: path, "stroke-width": w, class: "rule" }, g);
    const t = el("g", { class: "fixed" }, svg);
    for (const ch of form.chars) {
      const e = el("text", { x: ch.x, y: H - ch.y, "font-size": ch.size }, t);
      e.textContent = ch.t;
    }
    return svg;
  }

  /** 値を、formkit と同じ置き方（欄内の印字の間・下段・○）で描く */
  function drawValue(svg, form, font, field, value, cls) {
    const H = form.page_size[1];
    const plan = YegoCore.planField(font, field, value);
    const g = el("g", { class: "value " + (cls || "") }, svg);
    const size = YegoCore.fsize(field);
    for (const e of plan.ellipses) {
      if (e[0] === "E") el("ellipse", { cx: e[1], cy: H - e[2], rx: e[3], ry: e[4], class: "mark", style: `stroke-width:${e[5]}` }, g);   // 記号の円
      else if (e[0] === "L") el("line", { x1: e[1], y1: H - e[2], x2: e[3], y2: H - e[4], class: "mark", style: `stroke-width:${e[5]}` }, g);   // 記号の斜線
      else el("ellipse", { cx: e[0], cy: H - e[1], rx: e[2], ry: e[3], class: "mark" }, g);
    }
    for (const dr of plan.draws) {
      if (!dr.text) continue;
      const [x0, y0, x1, y1] = dr.rect;
      const pad = dr.pad === null || dr.pad === undefined ? YegoCore.fpad(field) : dr.pad;
      const align = dr.align || field.align || (field.input_type === "記号" ? "center" : "left");
      const lines = String(dr.text).split("\n");
      const lead = YegoCore.flead(field);
      const h = y1 - y0;
      const valign = field.valign || (field.multiline ? "top" : "middle");
      const block = lead * (lines.length - 1) + size;
      lines.forEach((line, i) => {
        const tw = font.width(line, size);
        const tx = { left: pad, center: (x1 - x0 - tw) / 2, right: x1 - x0 - pad - tw }[align];
        let ty;
        if (dr.baseline !== null && dr.baseline !== undefined && lines.length === 1) ty = dr.baseline - y0;
        else if (valign === "top") ty = h - pad - size * 0.88 - i * lead;
        else ty = (h + block) / 2 - size - i * lead + size * 0.12;
        // 端末のフォントで描くので、字幅は formkit の字幅（IPAゴシック）に合わせて伸縮させる
        const attrs = { x: x0 + tx, y: H - (y0 + ty), "font-size": size };
        if (tw > 0) Object.assign(attrs, { textLength: tw, lengthAdjust: "spacingAndGlyphs" });
        el("text", attrs, g).textContent = line;
      });
    }
    return plan;
  }

  /** 入力用の欄の枠（押せる範囲）。状態ごとに色とクラスを分ける */
  function fieldBoxes(svg, form, states, onPick) {
    const H = form.page_size[1];
    const g = el("g", { class: "boxes" }, svg);
    const map = {};
    for (const f of form.fields) {
      if (!f.rect || f.coord_status !== "確定") continue;
      const [x0, y0, x1, y1] = f.rect;
      const r = el("rect", { x: x0, y: H - y1, width: x1 - x0, height: y1 - y0, class: "box st-" + (states[f.id] || "none"),
        "data-id": f.id, role: "button", "aria-label": f.label || f.id }, g);
      r.addEventListener("click", (ev) => { ev.stopPropagation(); onPick(f.id); });
      map[f.id] = r;
    }
    return map;
  }

  root.YegoRender = { pageSvg, drawValue, fieldBoxes, el };
})(globalThis);
