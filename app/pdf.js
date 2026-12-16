/*
 * 端末の中で編集可能な PDF を作る（formkit.generate と package.assemble の写し）。
 *
 * 正本は tools/formkit/formkit.py・package.py。同じ定義・同じ値から、同じ欄（名前・矩形・フラグ・値）と
 * 同じ外観（/AP の描画命令）を作る。一致は tools/formkit/app_pdf_check.py が package.py の出力と突き合わせて確かめる。
 *
 * - 罫線・固定文字はページの描画として、値は AcroForm の欄（外観つき）として入れる（原本は使わない・上書きしない）
 * - 字は IPAゴシック（app/vendor/ipag.ttf.gz）から使う字だけを埋め込む（グリフ番号は元のまま＝formkit と同じ）
 * - 入れられない値（許容外・欄に入らない・保留）は入れずに記録する（黙って縮小しない）
 */
(function (root) {
  "use strict";
  const C = root.YegoCore || (typeof require === "function" ? require("./core.js") : null);

  // ================================================================ TrueType（読み取りと部分化）
  function parseTTF(bytes) {
    const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const n = dv.getUint16(4);
    const tables = {};
    for (let i = 0; i < n; i++) {
      const o = 12 + i * 16;
      const tag = String.fromCharCode(bytes[o], bytes[o + 1], bytes[o + 2], bytes[o + 3]);
      tables[tag] = { off: dv.getUint32(o + 8), len: dv.getUint32(o + 12) };
    }
    const T = (tag) => bytes.subarray(tables[tag].off, tables[tag].off + tables[tag].len);
    const head = tables.head.off, hhea = tables.hhea.off;
    const upm = dv.getUint16(head + 18);
    const locLong = dv.getInt16(head + 50) === 1;
    const numGlyphs = dv.getUint16(tables.maxp.off + 4);
    const nhm = dv.getUint16(hhea + 34);
    const ascent = dv.getInt16(hhea + 4), descent = dv.getInt16(hhea + 6);
    const bbox = [dv.getInt16(head + 36), dv.getInt16(head + 38), dv.getInt16(head + 40), dv.getInt16(head + 42)];
    const advOf = (g) => dv.getUint16(tables.hmtx.off + 4 * Math.min(g, nhm - 1));
    const loca = (g) => (locLong ? dv.getUint32(tables.loca.off + 4 * g) : dv.getUint16(tables.loca.off + 2 * g) * 2);
    // cmap（3,10 の形式12 を優先、無ければ 3,1 の形式4）
    const cmap = new Map();
    const cm = tables.cmap.off;
    const recs = [];
    for (let i = 0; i < dv.getUint16(cm + 2); i++) {
      const r = cm + 4 + i * 8;
      recs.push({ pid: dv.getUint16(r), eid: dv.getUint16(r + 2), off: cm + dv.getUint32(r + 4) });
    }
    const pick = recs.find((r) => r.pid === 3 && r.eid === 10 && dv.getUint16(r.off) === 12)
      || recs.find((r) => r.pid === 3 && r.eid === 1 && dv.getUint16(r.off) === 4);
    if (pick && dv.getUint16(pick.off) === 12) {
      const ng = dv.getUint32(pick.off + 12);
      for (let i = 0; i < ng; i++) {
        const o = pick.off + 16 + i * 12;
        const s = dv.getUint32(o), e = dv.getUint32(o + 4), g = dv.getUint32(o + 8);
        for (let c = s; c <= e; c++) cmap.set(c, g + c - s);
      }
    } else if (pick) {
      const o = pick.off, seg = dv.getUint16(o + 6) / 2;
      const ends = o + 14, starts = ends + seg * 2 + 2, deltas = starts + seg * 2, ranges = deltas + seg * 2;
      for (let i = 0; i < seg; i++) {
        const e = dv.getUint16(ends + 2 * i), s = dv.getUint16(starts + 2 * i);
        const d = dv.getInt16(deltas + 2 * i), ro = dv.getUint16(ranges + 2 * i);
        for (let c = s; c <= e && c !== 0xffff; c++) {
          let g;
          if (ro === 0) g = (c + d) & 0xffff;
          else {
            g = dv.getUint16(ranges + 2 * i + ro + 2 * (c - s));
            if (g) g = (g + d) & 0xffff;
          }
          if (g) cmap.set(c, g);
        }
      }
    }
    // PostScript 名（name ID 6）
    let psName = "Font";
    const nm = tables.name.off, cnt = dv.getUint16(nm + 2), so = nm + dv.getUint16(nm + 4);
    for (let i = 0; i < cnt; i++) {
      const r = nm + 6 + i * 12;
      if (dv.getUint16(r + 6) !== 6) continue;
      const pid = dv.getUint16(r), len = dv.getUint16(r + 8), off = so + dv.getUint16(r + 10);
      let s = "";
      if (pid === 3 || pid === 0) for (let k = 0; k < len; k += 2) s += String.fromCharCode(dv.getUint16(off + k));
      else for (let k = 0; k < len; k++) s += String.fromCharCode(bytes[off + k]);
      psName = s;
      if (pid === 3) break;
    }
    return { bytes, dv, tables, T, upm, numGlyphs, ascent, descent, bbox, advOf, loca, cmap, psName };
  }

  function u32sum(b) {
    let s = 0;
    const pad = new Uint8Array((b.length + 3) & ~3);
    pad.set(b);
    const dv = new DataView(pad.buffer);
    for (let i = 0; i < pad.length; i += 4) s = (s + dv.getUint32(i)) >>> 0;
    return s;
  }

  /** 使う字だけのフォント（グリフ番号は元のまま。formkit の fontTools retain_gids と同じ考え方） */
  function subsetTTF(ttf, gidsIn) {
    const keep = new Set([0, ...gidsIn]);
    const glyf = ttf.T("glyf");
    const gdv = new DataView(glyf.buffer, glyf.byteOffset, glyf.byteLength);
    // 複合グリフの部品も含める
    const stack = [...keep];
    while (stack.length) {
      const g = stack.pop();
      const a = ttf.loca(g), b = ttf.loca(g + 1);
      if (b <= a || gdv.getInt16(a) >= 0) continue;
      let o = a + 10, more = true;
      while (more) {
        const flags = gdv.getUint16(o), comp = gdv.getUint16(o + 2);
        if (!keep.has(comp)) { keep.add(comp); stack.push(comp); }
        o += 4 + (flags & 1 ? 4 : 2) + (flags & 8 ? 2 : flags & 0x40 ? 4 : flags & 0x80 ? 8 : 0);
        more = !!(flags & 0x20);
      }
    }
    const parts = [];
    const locaOut = new DataView(new ArrayBuffer(4 * (ttf.numGlyphs + 1)));
    let pos = 0;
    for (let g = 0; g < ttf.numGlyphs; g++) {
      locaOut.setUint32(4 * g, pos);
      if (!keep.has(g)) continue;
      const a = ttf.loca(g), b = ttf.loca(g + 1);
      if (b > a) {
        const len = (b - a + 3) & ~3;
        const piece = new Uint8Array(len);
        piece.set(glyf.subarray(a, b));
        parts.push(piece);
        pos += len;
      }
    }
    locaOut.setUint32(4 * ttf.numGlyphs, pos);
    const glyfOut = new Uint8Array(pos);
    let p = 0;
    for (const x of parts) { glyfOut.set(x, p); p += x.length; }
    // cmap（形式12。使う字だけ）
    const pairs = [...ttf.cmap.entries()].filter(([, g]) => keep.has(g) && g !== 0).sort((a, b) => a[0] - b[0]);
    const cm = new DataView(new ArrayBuffer(12 + 16 + pairs.length * 12));
    cm.setUint16(0, 0); cm.setUint16(2, 1); cm.setUint16(4, 3); cm.setUint16(6, 10); cm.setUint32(8, 12);
    cm.setUint16(12, 12); cm.setUint16(14, 0); cm.setUint32(16, 16 + pairs.length * 12); cm.setUint32(20, 0);
    cm.setUint32(24, pairs.length);
    pairs.forEach(([c, g], i) => { cm.setUint32(28 + i * 12, c); cm.setUint32(32 + i * 12, c); cm.setUint32(36 + i * 12, g); });
    const head = ttf.T("head").slice();
    const hdv = new DataView(head.buffer);
    hdv.setUint32(8, 0);
    hdv.setInt16(50, 1);
    const post = ttf.T("post").slice(0, 32);
    new DataView(post.buffer).setUint32(0, 0x00030000);
    const out = { head, cmap: new Uint8Array(cm.buffer), loca: new Uint8Array(locaOut.buffer), glyf: glyfOut, post };
    for (const t of ["OS/2", "cvt ", "fpgm", "gasp", "hhea", "hmtx", "maxp", "name", "prep"]) if (ttf.tables[t]) out[t] = ttf.T(t);
    const tags = Object.keys(out).sort();
    const nt = tags.length;
    let es = 0;
    while (1 << (es + 1) <= nt) es++;
    let size = 12 + 16 * nt;
    const offs = {};
    for (const t of tags) { offs[t] = size; size += (out[t].length + 3) & ~3; }
    const buf = new Uint8Array(size);
    const dv = new DataView(buf.buffer);
    dv.setUint32(0, 0x00010000); dv.setUint16(4, nt); dv.setUint16(6, 16 << es); dv.setUint16(8, es); dv.setUint16(10, nt * 16 - (16 << es));
    tags.forEach((t, i) => {
      const r = 12 + i * 16;
      for (let k = 0; k < 4; k++) buf[r + k] = t.charCodeAt(k);
      dv.setUint32(r + 4, u32sum(out[t])); dv.setUint32(r + 8, offs[t]); dv.setUint32(r + 12, out[t].length);
      buf.set(out[t], offs[t]);
    });
    dv.setUint32(offs.head + 8, (0xb1b0afba - u32sum(buf)) >>> 0);
    return buf;
  }

  // ================================================================ PDF の部品
  class Name { constructor(n) { this.n = n; } }
  class Ref { constructor(i) { this.i = i; } }
  class Str { constructor(s) { this.s = s; } }
  class Raw { constructor(s) { this.s = s; } }
  const N = (n) => new Name(n);
  const S = (s) => new Str(s);

  function num(x) {
    if (Number.isInteger(x)) return String(x);
    let s = x.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
    return s === "-0" ? "0" : s;
  }
  /** Python の f"{x:g}"（6桁）と同じ表記 */
  const g6 = (x) => String(Number(x.toPrecision(6)));
  const f3 = (x) => x.toFixed(3);

  function textString(s) {
    if (/^[\x20-\x7e]*$/.test(s)) return "(" + s.replace(/[\\()]/g, (m) => "\\" + m) + ")";
    let h = "FEFF";
    for (let i = 0; i < s.length; i++) h += s.charCodeAt(i).toString(16).toUpperCase().padStart(4, "0");
    return "<" + h + ">";
  }

  function ser(v) {
    if (v instanceof Name) return "/" + v.n;
    if (v instanceof Ref) return `${v.i} 0 R`;
    if (v instanceof Str) return textString(v.s);
    if (v instanceof Raw) return v.s;
    if (typeof v === "number") return num(v);
    if (typeof v === "boolean") return v ? "true" : "false";
    if (v === null) return "null";
    if (Array.isArray(v)) return "[" + v.map(ser).join(" ") + "]";
    return "<<" + Object.entries(v).map(([k, x]) => "/" + k + " " + ser(x)).join(" ") + ">>";
  }

  const enc = (s) => { const b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i) & 0xff; return b; };

  async function deflate(bytes) {
    if (typeof CompressionStream === "undefined") return null;
    const st = new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate"));
    return new Uint8Array(await new Response(st).arrayBuffer());
  }

  class Doc {
    constructor() { this.objs = [null]; }
    reserve() { this.objs.push(undefined); return new Ref(this.objs.length - 1); }
    set(ref, v) { this.objs[ref.i] = v; return ref; }
    add(v) { return this.set(this.reserve(), v); }
    stream(dict, data, compress = true) { return this.add({ __stream: true, dict, data: typeof data === "string" ? enc(data) : data, compress }); }
    async bytes(rootRef, infoRef) {
      const chunks = [];
      let len = 0;
      const push = (b) => { chunks.push(b); len += b.length; };
      push(enc("%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"));
      const xref = [];
      for (let i = 1; i < this.objs.length; i++) {
        const o = this.objs[i];
        xref[i] = len;
        if (o && o.__stream) {
          let data = o.data;
          const dict = { ...o.dict };
          if (o.compress) {
            const z = await deflate(data);
            if (z) { data = z; dict.Filter = N("FlateDecode"); }
          }
          dict.Length = data.length;
          push(enc(`${i} 0 obj\n${ser(dict)}\nstream\n`));
          push(data);
          push(enc("\nendstream\nendobj\n"));
        } else {
          push(enc(`${i} 0 obj\n${ser(o === undefined ? null : o)}\nendobj\n`));
        }
      }
      const xo = len;
      let x = `xref\n0 ${this.objs.length}\n0000000000 65535 f \n`;
      for (let i = 1; i < this.objs.length; i++) x += String(xref[i]).padStart(10, "0") + " 00000 n \n";
      x += `trailer\n${ser({ Size: this.objs.length, Root: rootRef, Info: infoRef })}\nstartxref\n${xo}\n%%EOF\n`;
      push(enc(x));
      const out = new Uint8Array(len);
      let p = 0;
      for (const c of chunks) { out.set(c, p); p += c.length; }
      return out;
    }
  }

  // ================================================================ 埋め込みフォント（formkit.EmbeddedFont と同じ）
  function embeddedFont(doc, ttf, text) {
    const cps = [...new Set(Array.from(text + " "))].filter((c) => c !== "\n" && c !== "\r")
      .sort((a, b) => a.codePointAt(0) - b.codePointAt(0));
    const gid = new Map(), adv = new Map(), missing = [];
    for (const c of cps) {
      const g = ttf.cmap.get(c.codePointAt(0));
      if (g === undefined) { missing.push(c); continue; }
      gid.set(c, g);
      adv.set(c, (ttf.advOf(g) * 1000) / ttf.upm);
    }
    const sc = (v) => Math.round((v * 1000) / ttf.upm);
    const base = "YEGOAA+" + ttf.psName;
    const sub = subsetTTF(ttf, gid.values());
    const ff = doc.stream({ Length1: sub.length }, sub);
    const desc = doc.add({ Type: N("FontDescriptor"), FontName: N(base), Flags: 4, FontBBox: ttf.bbox.map(sc), ItalicAngle: 0,
      Ascent: sc(ttf.ascent), Descent: sc(ttf.descent), CapHeight: sc(ttf.ascent), StemV: 80, FontFile2: ff });
    const W = [];
    for (const [c, g] of [...gid.entries()].sort((a, b) => a[1] - b[1])) W.push(g, [Math.round(adv.get(c))]);
    const cid = doc.add({ Type: N("Font"), Subtype: N("CIDFontType2"), BaseFont: N(base),
      CIDSystemInfo: { Registry: S("Adobe"), Ordering: S("Identity"), Supplement: 0 },
      FontDescriptor: desc, CIDToGIDMap: N("Identity"), DW: 1000, W });
    const u16 = (c) => { let h = ""; for (let i = 0; i < c.length; i++) h += c.charCodeAt(i).toString(16).toUpperCase().padStart(4, "0"); return h; };
    const bf = [...gid.entries()].map(([c, g]) => `<${g.toString(16).toUpperCase().padStart(4, "0")}> <${u16(c)}>`).join("\n");
    const cmap = "/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CIDSystemInfo << /Registry (Adobe) " +
      "/Ordering (UCS) /Supplement 0 >> def /CMapName /Adobe-Identity-UCS def /CMapType 2 def " +
      "1 begincodespacerange <0000> <FFFF> endcodespacerange\n" +
      `${gid.size} beginbfchar\n${bf}\nendbfchar\nendcmap CMapName currentdict /CMap defineresource pop end end`;
    const tu = doc.stream({}, cmap);
    const ref = doc.add({ Type: N("Font"), Subtype: N("Type0"), BaseFont: N(base), Encoding: N("Identity-H"), DescendantFonts: [cid], ToUnicode: tu });
    return {
      ref, missing, base,
      ascent: ttf.ascent / ttf.upm, descent: ttf.descent / ttf.upm,
      width(s, size) { let w = 0; for (const c of Array.from(s)) w += adv.has(c) ? adv.get(c) : 1000; return (w * size) / 1000; },
      hex(s) { return Array.from(s).map((c) => (gid.get(c) || 0).toString(16).toUpperCase().padStart(4, "0")).join(""); },
    };
  }

  /** 編集時用（/DA）の日本語 CID フォント。非埋め込み（formkit._cid_font と同じ） */
  function cidFont(doc) {
    const FJ = "HeiseiKakuGo-W5";
    const desc = doc.add({ Type: N("FontDescriptor"), FontName: N(FJ), Flags: 4, FontBBox: [-92, -250, 1010, 922], ItalicAngle: 0,
      Ascent: 752, Descent: -221, CapHeight: 737, StemV: 114 });
    const cid = doc.add({ Type: N("Font"), Subtype: N("CIDFontType0"), BaseFont: N(FJ),
      CIDSystemInfo: { Registry: S("Adobe"), Ordering: S("Japan1"), Supplement: 2 }, FontDescriptor: desc, DW: 1000 });
    return doc.add({ Type: N("Font"), Subtype: N("Type0"), BaseFont: N(FJ), Encoding: N("UniJIS-UCS2-H"), DescendantFonts: [cid] });
  }

  // ================================================================ 欄の外観（formkit._appearance と同じ）
  function ellipseOps(cx, cy, rx, ry) {
    const k = 0.5523;
    return [`${f3(cx + rx)} ${f3(cy)} m`,
      `${f3(cx + rx)} ${f3(cy + k * ry)} ${f3(cx + k * rx)} ${f3(cy + ry)} ${f3(cx)} ${f3(cy + ry)} c`,
      `${f3(cx - k * rx)} ${f3(cy + ry)} ${f3(cx - rx)} ${f3(cy + k * ry)} ${f3(cx - rx)} ${f3(cy)} c`,
      `${f3(cx - rx)} ${f3(cy - k * ry)} ${f3(cx - k * rx)} ${f3(cy - ry)} ${f3(cx)} ${f3(cy - ry)} c`,
      `${f3(cx + k * rx)} ${f3(cy - ry)} ${f3(cx + rx)} ${f3(cy - k * ry)} ${f3(cx + rx)} ${f3(cy)} c`, "S"];
  }

  function appearanceOps(field, value, ef, boxes, rect, align, ellipses, pad, baseline) {
    const [x0, y0, x1, y1] = rect || field.rect;
    const w = x1 - x0, h = y1 - y0;
    const size = C.fsize(field);
    pad = pad === null || pad === undefined ? C.fpad(field) : pad;
    const ops = ["/Tx BMC", "q"];
    if (ellipses && ellipses.length) {
      ops.push("0 G", "0.6 w");
      for (const e of ellipses) {
        if (e[0] === "E") ops.push(`${g6(e[5])} w`, ...ellipseOps(e[1] - x0, e[2] - y0, e[3], e[4]));   // 記号の円
        else if (e[0] === "L") ops.push(`${g6(e[5])} w`, `${f3(e[1] - x0)} ${f3(e[2] - y0)} m`, `${f3(e[3] - x0)} ${f3(e[4] - y0)} l`, "S");   // 記号の斜線
        else ops.push(...ellipseOps(e[0] - x0, e[1] - y0, e[2], e[3]));   // 印字の選択肢を囲む楕円
      }
      value = "";
    }
    const lines = value ? value.split("\n") : [];
    const lead = C.flead(field);
    const valign = field.valign || (C.isMultiline(field, rect) ? "top" : "middle");
    align = align || field.align || (field.input_type === "記号" ? "center" : "left");
    const block = lead * (lines.length - 1) + size;
    lines.forEach((line, i) => {
      const tw = ef.width(line, size);
      const tx = { left: pad, center: (w - tw) / 2, right: w - pad - tw }[align];
      let ty;
      if (baseline !== null && baseline !== undefined && lines.length === 1) ty = baseline - y0;
      else if (valign === "top") ty = h - pad - size * 0.88 - i * lead;
      else ty = (h + block) / 2 - size - i * lead + size * 0.12;
      ops.push("BT", `/FE ${g6(size)} Tf`, "0 g", `${f3(tx)} ${f3(ty)} Td`, `<${ef.hex(line)}> Tj`, "ET");
      if (boxes && line.trim()) {
        const a = Array.from(line);
        let ls = 0;
        while (ls < a.length && (a[ls] === " " || a[ls] === "　")) ls++;
        let te = a.length;
        while (te > 0 && (a[te - 1] === " " || a[te - 1] === "　")) te--;
        const bx0 = x0 + tx + ef.width(a.slice(0, ls).join(""), size);
        const bx1 = x0 + tx + ef.width(a.slice(0, te).join(""), size);
        const by0 = Math.max(y0, y0 + ty + ef.descent * size);
        const by1 = Math.min(y1, y0 + ty + ef.ascent * size);
        const r3 = (v) => Math.round(v * 1000) / 1000;
        boxes.push([r3(Math.max(x0, bx0)), r3(by0), r3(Math.min(x1, bx1)), r3(by1)]);
      }
    });
    ops.push("Q", "EMC");
    return { ops: ops.join("\n"), w, h };
  }

  // ================================================================ 1枚分（formkit.generate と同じ欄の作り方）
  const INPUT_TYPES = ["記号", "数値", "文字", "日付", "選択式", "固定・自動"];
  const PART_LABEL = { year: "年", month: "月", day: "日" };

  function sheetValues(form, data) {
    const values = {}, raw = {};
    for (const f of form.fields) {
      let v = data[f.id];
      if (v === undefined) v = "";
      raw[f.id] = v;
      if (v && typeof v === "object" && f.parts) v = f.parts.map((p) => String(v[p] === undefined ? "" : v[p]) + (PART_LABEL[p] || "")).join("");
      values[f.id] = v === null ? "" : String(v);
    }
    const given = { ...values };   // ルールの評価は渡された値で行う
    for (const [k, v] of Object.entries(C.computedValues(form, values).values)) { values[k] = v; raw[k] = v; }   // 自動集計の欄
    return { values, raw, given };
  }

  /** formkit.plan_field と同じ。描く単位 [{name, rect, value, align, ellipses, slot}] と理由 */
  function planSpecs(font, f, value, rawValue, name) {
    const lay = f.layout || { kind: "plain" };
    let specs = [], issues = [];
    if (lay.kind === "slots" && lay.slots[0].part && rawValue && typeof rawValue === "object") {
      // dict の日付（{year,month,day}）は部分ごとにそのまま
      const pv = lay.slots.map((s) => String(rawValue[s.part] === undefined ? "" : rawValue[s.part]));
      lay.slots.forEach((s, i) => {
        for (const x of C.checkValue(font, f, pv[i], s.rect, s.pad)) issues.push({ ...x, part: s.part });
        specs.push({ name: `${name}.${s.part}`, rect: s.rect, value: pv[i], align: s.align, ellipses: null, slot: s });
      });
    } else {
      const pl = C.planField(font, f, value);
      issues = pl.issues;
      if (lay.kind === "options") {
        specs.push({ name, rect: f.rect, value, align: null, ellipses: pl.ellipses.length ? pl.ellipses : null, slot: null });
      } else if (lay.kind === "slots" && lay.slots[0].part) {
        // 値を分けた結果（分けられなければ空）
        const sp = value ? C.splitParts(value, lay.slots.map((s) => s.part)) : null;
        lay.slots.forEach((s, i) => specs.push({ name: `${name}.${s.part}`, rect: s.rect, value: sp ? sp[i] : "", align: s.align, ellipses: null, slot: s }));
      } else {
        const d = pl.draws[0];
        const s = lay.kind === "slots" ? lay.slots[0] : null;
        specs.push({ name, rect: d.rect, value, align: d.align, ellipses: pl.ellipses.length ? pl.ellipses : null, slot: s });   // 記号の図形（3(c)）
      }
    }
    if (issues.length) specs = specs.map((x) => ({ ...x, value: "", ellipses: null }));
    return { specs, issues, kind: lay.kind };
  }

  function buildSheet(doc, ctx, form, data, prefix, pageRef, extraChars) {
    const { values, raw, given } = sheetValues(form, data);
    const ef = ctx.ef;
    const annots = [], fields = [];
    const report = { fields_created: 0, fields_skipped: [], value_issues: [], holds: [], text_boxes: {}, text_lines: {}, layouts: {}, layout_warnings: [] };
    // ページの描画（罫線・固定文字）
    const W = form.page_size[0], H = form.page_size[1];
    const content = [];
    const style = form.line_style || "stroke";
    content.push("0 g 0 G");
    for (const [o, cc, a, b, w0] of form.lines) {
      if (style === "thin_rect") {
        const w = Math.max(w0, 0.1);
        if (o === "h") content.push(`${num(a)} ${num(cc - w / 2)} ${num(b - a)} ${num(w)} re f`);
        else content.push(`${num(cc - w / 2)} ${num(a)} ${num(w)} ${num(b - a)} re f`);
      } else {
        const w = w0 || 0.5;
        content.push(`${num(w)} w 2 J`);
        if (o === "h") content.push(`${num(a)} ${num(cc)} m ${num(b)} ${num(cc)} l S`);
        else content.push(`${num(cc)} ${num(a)} m ${num(cc)} ${num(b)} l S`);
      }
    }
    for (const ch of [...(form.chars || []), ...extraChars]) {
      content.push(`BT /FE ${num(ch.size)} Tf 1 0 0 1 ${num(ch.x)} ${num(ch.y)} Tm <${ef.hex(ch.t)}> Tj ET`);
    }

    const makeWidget = (f, name, rect, value, align, ellipses, boxes, slot) => {
      const t = f.input_type;
      let flags = 0;
      if (f.lock) flags |= 1;
      if (C.isMultiline(f, rect)) flags |= 1 << 12;
      const wd = { Type: N("Annot"), Subtype: N("Widget"), T: S(name), TU: S(f.label || ""), Rect: rect.slice(), F: 4, P: pageRef,
        DA: S(`/FJ ${g6(C.fsize(f))} Tf 0 g`), V: S(value), MK: {} };
      if (align === "center" || align === "right") wd.Q = align === "center" ? 1 : 2;
      const partNames = (f.parts || []).map((p) => "." + p);
      if ((t === "記号" || t === "選択式") && !partNames.some((s) => name.endsWith(s))) {
        wd.FT = N("Ch");
        flags |= 1 << 17;
        if (f.allowed_count) flags |= 1 << 18;
        wd.Opt = ["", ...(f.allowed || [])].map(S);
      } else {
        wd.FT = N("Tx");
        if (C.fcap(f).max_chars && !ellipses) wd.MaxLen = C.fcap(f).max_chars;
      }
      wd.Ff = flags;
      const ap = appearanceOps(f, value, ef, boxes, rect, align, ellipses, slot ? slot.pad : null, slot ? slot.baseline : null);
      const st = doc.stream({ Type: N("XObject"), Subtype: N("Form"), BBox: [0, 0, ap.w, ap.h], Resources: { Font: { FE: ef.ref } } }, ap.ops, false);
      wd.AP = { N: st };
      const ref = doc.add(wd);
      annots.push(ref);
      fields.push(ref);
      ctx.widgets[name] = { rect, readonly: !!(flags & 1), ap: ap.ops };
    };

    for (const f of form.fields) {
      if (!INPUT_TYPES.includes(f.input_type)) {
        report.fields_skipped.push({ id: f.id, reason: `未知の入力形式 ${f.input_type}` });
        continue;
      }
      if (f.coord_status !== "確定" || !f.rect) {
        report.fields_skipped.push({ id: f.id, reason: "座標未確定のためフィールドを作らない（編集禁止）" });
        continue;
      }
      const name = prefix + f.id;
      const lay = f.layout || { kind: "plain" };
      report.layouts[f.id] = lay.kind;
      if (lay.warning) report.layout_warnings.push({ id: f.id, warning: lay.warning });
      const { specs, issues } = planSpecs(ctx.font, f, values[f.id], raw[f.id], name);
      if (issues.length && issues[0].kind === "判定保留") report.holds.push({ id: f.id, reason: issues[0].msg });
      else if (issues.length) report.value_issues.push({ id: f.id, value_len: Array.from(values[f.id]).length, issues: issues.map((i) => (i.part ? `${i.part}: ` : "") + i.msg) });
      for (const s of specs) {
        const boxes = lay.kind === "plain" ? [] : null;
        makeWidget(f, s.name, s.rect, s.value, s.align, s.ellipses, boxes, s.slot);
        if (boxes && boxes.length) {
          report.text_boxes[f.id] = boxes;
          report.text_lines[f.id] = String(s.value).split("\n").filter((l) => l.trim()).map((l) => l.trim());   // formkit と同じ
        }
      }
      report.fields_created += 1;
    }
    const ev = C.evaluateRules(form, given);
    Object.assign(report, ev);
    report.finalizable = !(report.holds.length || ev.rule_issues.length || report.value_issues.length || report.fields_skipped.length);
    const contents = doc.stream({}, content.join("\n"));
    return { report, annots, fields, contents, W, H };
  }

  // ================================================================ パッケージ（package.assemble と同じ）
  function plan(spec) {
    const keys = spec.sheets.map((s) => s.key);
    const dup = [...new Set(keys.filter((k, i) => keys.indexOf(k) !== i))].sort();
    if (dup.length) throw new Error(`シートの key が重複している: ${dup.join(", ")}`);
    const total = {}, seen = {};
    for (const s of spec.sheets) if (s.series) total[s.series] = (total[s.series] || 0) + 1;
    const pages = spec.sheets.map((s, i) => {
      let counter = null;
      if (s.series) { seen[s.series] = (seen[s.series] || 0) + 1; counter = [seen[s.series], total[s.series]]; }
      return { key: s.key, page: i, equipment: s.equipment || null, series: s.series || null, counter };
    });
    const first = {};
    for (const pg of pages) if (pg.equipment && !(pg.equipment in first)) first[pg.equipment] = pg.page;
    return { pages, equipment_first_page: first };
  }

  /**
   * spec: { package_id, sheets: [{key, form, data, equipment, series}], links: [{from, field, to_equipment}] }
   *   form は app/data/forms.json の様式（欄の配置つき）。fontBytes は IPAゴシックの TTF。
   * 戻り値: { pdf: Uint8Array, report }（report は package.assemble と同じ形）
   */
  async function assemble(spec, fontBytes) {
    const ttf = parseTTF(fontBytes);
    const pl = plan(spec);
    // 台帳（点検者台帳）。形が確かめられなければ止める（package.py と同じ）
    const ledgers = spec.ledgers || {};
    for (const [k, led] of Object.entries(ledgers)) {
      const errs = k === "inspectors" ? C.validateLedger(led) : [`知らない台帳 ${k}`];
      if (errs.length) throw new Error(`台帳 ${k} を使えない: ${errs.slice(0, 5).join(" / ")}`);
    }
    const applied = spec.sheets.map((s) => {
      const data = Object.fromEntries(Object.entries(s.data || {}).filter(([k]) => !String(k).startsWith("$")));
      return C.applyLedgers(s.form, data, ledgers);
    });
    spec = { ...spec, sheets: spec.sheets.map((s, i) => ({ ...s, form: applied[i].form, data: applied[i].data })) };
    const report = { package_id: spec.package_id, pages: pl.pages.length, sheets: [], counters: [], links: [] };
    const doc = new Doc();
    // 枚数表示（i/n）と、埋め込む字の全体
    const extra = {};
    let text = "";
    const fw = (s, size) => { let w = 0; for (const c of Array.from(s)) { const g = ttf.cmap.get(c.codePointAt(0)); w += g === undefined ? 1000 : (ttf.advOf(g) * 1000) / ttf.upm; } return (w * size) / 1000; };
    spec.sheets.forEach((s, i) => {
      const pg = pl.pages[i];
      extra[s.key] = [];
      if (pg.counter) {
        const [ci, cn] = pg.counter;
        const sc = s.form.sheet_counter;
        const t = ((sc && sc.format) || "（{i}/{n}）").replace("{i}", ci).replace("{n}", cn);
        if (sc && sc.coord_status === "確定") {
          const size = sc.size || 9;
          extra[s.key].push({ t, x: Math.round((sc.x_right - fw(t, size)) * 1000) / 1000, y: sc.y, size });
          report.counters.push({ key: s.key, text: t, status: "描画" });
        } else report.counters.push({ key: s.key, text: t, status: "未描画（枚数表示の座標が未確定）" });
      }
      text += (s.form.chars || []).map((c) => c.t).join("") + extra[s.key].map((c) => c.t).join("");
      text += Object.values(sheetValues(s.form, s.data || {}).values).join("");
    });
    // 値の確かめ用（formkit の check_value と同じく、フォントの字の有無と字幅で見る）
    const font = { has: (c) => ttf.cmap.has(c.codePointAt(0)), width: fw };
    const ctx = { ef: embeddedFont(doc, ttf, text), font, widgets: {} };
    const pagesRef = doc.reserve();
    const pageRefs = spec.sheets.map(() => doc.reserve());
    const built = [];
    const textBoxes = {}, textLines = {};
    spec.sheets.forEach((s, i) => {
      const b = buildSheet(doc, ctx, s.form, s.data || {}, `${s.key}.`, pageRefs[i], extra[s.key]);
      built.push(b);
      textBoxes[s.key] = b.report.text_boxes;
      textLines[s.key] = b.report.text_lines;
      report.sheets.push({ key: s.key, page: i + 1, form_id: s.form.form_id, version: s.form.version, fields_created: b.report.fields_created,
        fields_skipped: b.report.fields_skipped.length, value_issues: b.report.value_issues, holds: b.report.holds,
        rule_issues: b.report.rule_issues, judgments: b.report.judgments,
        ledger_filled: applied[i].info.filled.length, ledger_differs: applied[i].info.differs });
    });
    const keyPage = Object.fromEntries(pl.pages.map((p) => [p.key, p.page]));
    const addLink = (pno, rect, target) => {
      // リンクは欄の上（注釈の最後）。押しても見た目を変えない（/H /N）
      built[pno].annots.push(doc.add({ Type: N("Annot"), Subtype: N("Link"), Rect: rect, Border: [0, 0, 0], H: N("N"), Dest: [pageRefs[target], N("Fit")] }));
    };
    const r3 = (v) => Math.round(v * 1000) / 1000;
    for (const ln of spec.links || []) {
      const name = `${ln.from}.${ln.field}`;
      const byRow = !!ln.by_row;
      const row = { from: ln.from, field: ln.field, to_equipment: byRow ? "（行ごと）" : ln.to_equipment };
      const target = byRow ? undefined : pl.equipment_first_page[ln.to_equipment];
      const bx = (textBoxes[ln.from] || {})[ln.field];
      if (!(ln.from in keyPage)) row.status = "未解決（リンク元のシートが無い）";
      else if (!ctx.widgets[name]) row.status = "未解決（リンク元の欄が無い。座標未確定の可能性）";
      else if (!byRow && target === undefined) row.status = "未解決（リンク先の設備がパッケージに無い）";
      else if (!bx) row.status = "未解決（設備名の文字が無い。リンク領域＝文字本体の範囲を決められない）";
      else if (byRow) {
        // 複数行の設備リスト：行ごとに、その行の設備名の文字本体から、その設備の先頭ページへ（package.py と同じ）
        const pno = keyPage[ln.from];
        const readonly = ctx.widgets[name].readonly;
        textLines[ln.from][ln.field].forEach((txt, i) => {
          if (i >= bx.length) return;
          const r = { from: ln.from, field: ln.field, row: i + 1, to_equipment: txt };
          const tg = pl.equipment_first_page[txt];
          if (tg === undefined) r.status = "未解決（その行の設備がパッケージに無い。設備名は帳票の設備名と同じ書き方で照合）";
          else {
            addLink(pno, bx[i], tg);
            Object.assign(r, { status: "作成", from_page: pno + 1, to_page: tg + 1, rect: bx[i].map(r3), field_editable: !readonly });
          }
          report.links.push(r);
        });
        continue;
      } else {
        const pno = keyPage[ln.from];
        const readonly = ctx.widgets[name].readonly;
        const rect = [Math.min(...bx.map((b) => b[0])), Math.min(...bx.map((b) => b[1])), Math.max(...bx.map((b) => b[2])), Math.max(...bx.map((b) => b[3]))];
        addLink(pno, rect, target);
        Object.assign(row, { status: "作成", from_page: pno + 1, to_page: target + 1, rect: rect.map(r3),
          field_editable: !readonly, note: readonly ? null : "欄は編集可能。文字の上はリンク、欄の空白部分か Tab で編集" });
      }
      report.links.push(row);
    }
    built.forEach((b, i) => {
      doc.set(pageRefs[i], { Type: N("Page"), Parent: pagesRef, MediaBox: [0, 0, b.W, b.H], Resources: { Font: { FE: ctx.ef.ref } },
        Contents: b.contents, Annots: b.annots });
    });
    doc.set(pagesRef, { Type: N("Pages"), Kids: pageRefs, Count: pageRefs.length });
    const allFields = built.flatMap((b) => b.fields);
    const fj = cidFont(doc);
    const acro = doc.add({ Fields: allFields, DR: { Font: { FJ: fj, FE: ctx.ef.ref } }, DA: S("/FJ 9 Tf 0 g"), NeedAppearances: false });
    const rootRef = doc.add({ Type: N("Catalog"), Pages: pagesRef, AcroForm: acro });
    const info = doc.add({ Title: S(spec.package_id || ""), Subject: S("yEgo package: " + report.sheets.map((x) => `${x.key}=${x.form_id} v${x.version}`).join(", ")),
      Producer: S("yEgo app (app/pdf.js)") });
    report.fields_total = allFields.length;
    report.missing_glyphs = ctx.ef.missing;
    report.finalizable = report.sheets.every((x) => !x.value_issues.length && !x.holds.length && !x.rule_issues.length && !x.fields_skipped);
    const pdf = await doc.bytes(rootRef, info);
    return { pdf, report };
  }

  /** ブラウザ：同梱の IPAゴシック（gzip）を読み込む。配信側が展開して渡した場合（Content-Encoding）はそのまま使う */
  async function loadFont(url = "vendor/ipag.ttf.gz") {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`フォントを読み込めません（${res.status}）`);
    const raw = new Uint8Array(await res.arrayBuffer());
    if (raw[0] !== 0x1f || raw[1] !== 0x8b) return raw;
    const st = new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Uint8Array(await new Response(st).arrayBuffer());
  }

  const api = { assemble, plan, loadFont, parseTTF, subsetTTF };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.YegoPdf = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
