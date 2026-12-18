#!/usr/bin/env python3
"""全設備への拡大（2026-12-18、Claude Code）：実際の点検ファイル1件（19頁）から、
未定義だった設備の点検票の定義 v0.2 を実測で組み立てる。

対象（様式番号は平成14年消防庁告示第14号の別記様式）:
  第14 非常警報器具及び設備（その1〜3）  → KOKUJI-14-1..3
  第15 避難器具（その1〜2）              → KOKUJI-15-1..2
  第16 誘導灯及び誘導標識（その1〜2）    → KOKUJI-16-1..2
  第17 消防用水                          → KOKUJI-17
  第20 連結送水管（その1〜3）            → KOKUJI-20-1..3

方式（自火報・消火器具と同じ §4 の考え方。違いは「座標源が1件だけ」であること）:
- 座標源のページ（formkit extract の出力 JSON）は原本と同じくリポジトリの外に置き、
  環境変数 YEGO_SETSUBI_WORK で場所を渡す（p{頁}.json）。リポジトリ内なら止まる。
- 座標源は Microsoft Print To PDF 系・配置B（全体が x −8.40pt）。配置A に揃えるため x に +8.40 を足す。
  （同じファイルの消火器具 その1・その2・管理票で、+8.40 後に既存定義の罫線・固定文字が全て一致した＝換算の検証）
- 判定欄（○×／）の中の短い罫線は記入の／なので罫線から除く。
- 固定文字 = 欄の外の文字。欄の中の文字は記入値（顧客情報を含む）として捨て、
  欄内の印字ラベル（単位・選択肢・年月日・氏名 等）だけを、下の RESTORE（語の一覧）で明示的に戻す。
  ホールドアウトが無いので「同位置・同文字の照合」はできない。戻した語は全て出力して目視で確認する。
出力: forms/definitions/<設備>/<form_id>.v0.2.json。原本の値は一切書かない。"""
import json, os, re, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "formkit"))
import formkit  # noqa: E402

WORK = os.environ.get("YEGO_SETSUBI_WORK")
if not WORK:
    sys.exit("YEGO_SETSUBI_WORK（座標源ページ JSON の置き場所。リポジトリの外）を指定してください")
if os.path.abspath(WORK).startswith(REPO + os.sep):
    sys.exit("座標源がリポジトリの中にあります。原本由来のデータはリポジトリの外に置いてください")
OUT = os.path.join(REPO, "forms", "definitions")
SH = 8.40
FONT = 10.08
DATE = "2026-12-18"
LINEAGE = ("Microsoft Print To PDF 系・配置B（全体が x −8.40pt 平行移動）の原本1件を、x +8.40 で配置A に換算した座標"
           "（枠左端 x=36.48、用紙 595.32×841.92）。換算の検証: 同じファイルの消火器具3型で、既存定義（配置A）と罫線・固定文字が全て一致")
GEOM = ("取得済み（2026-12-18、Claude Code。実際の点検ファイル1件の実測。§4 の手順のうちホールドアウト照合を除く）。"
        "座標源が1件だけのため、別物件での照合（罫線・印字の一致確認）は未実施。open_questions を参照")


def load(pg, src=None):
    s = json.load(open(os.path.join(WORK, src or f"p{pg}.json")))
    L = []
    for o, a, b, c, w in s["lines"]:
        if w <= 0:
            continue
        if o == "v":
            L.append(["v", round(a + SH, 2), b, c, w])
        else:
            L.append(["h", a, round(b + SH, 2), round(c + SH, 2), w])
    C = [dict(t=c["t"], x=round(c["x"] + SH, 3), y=c["y"], size=c["size"]) for c in s["chars"]]
    return s["page_size"], L, C


def body_rows(L, C, cols, ybot=None, ytop=None):
    """判定列の縦線がかかる行帯を、上から順に返す: [((y0,y1), [大項目..], 小項目)]"""
    cx, jx, dx, ax, rx = cols
    vj = [l for l in L if l[0] == "v" and abs(l[1] - jx) < 0.3]

    def covered(y):
        return any(l[2] - 0.3 <= y <= l[3] + 0.3 for l in vj)
    hs = sorted({round(l[1], 2) for l in L if l[0] == "h" and l[3] >= rx - 1.5 and l[2] <= cx + 0.5}, reverse=True)
    if ytop:
        hs = [y for y in hs if y <= ytop + 0.1]
    if ybot:
        hs = [y for y in hs if y >= ybot - 0.1]
    rows = []
    for a, b in zip(hs, hs[1:]):
        if a - b < 6 or not covered((a + b) / 2):
            continue
        y0, y1 = b, a

        def x0at(y):
            xs = [l[2] for l in L if l[0] == "h" and abs(l[1] - y) < 0.05 and l[3] >= cx - 1]
            return min(xs) if xs else 0
        itemx = max(x0at(y0), x0at(y1))
        item = "".join(c["t"] for c in sorted([c for c in C if y0 < c["y"] < y1 and itemx <= c["x"] < cx - 1],
                                              key=lambda c: (-c["y"], c["x"])))
        vx = sorted({round(l[1], 2) for l in L if l[0] == "v" and l[1] < itemx - 0.5 and l[2] <= y0 + 0.3 and l[3] >= y1 - 0.3})
        groups = []
        for k, x in enumerate(vx):
            nx = vx[k + 1] if k + 1 < len(vx) else itemx
            hy = [l[1] for l in L if l[0] == "h" and l[2] <= x + 0.5 and l[3] >= nx - 0.5]
            top = min([y for y in hy if y >= y1 - 0.05], default=y1)
            bot = max([y for y in hy if y <= y0 + 0.05], default=y0)
            t = "".join(c["t"] for c in sorted([c for c in C if bot < c["y"] < top and x <= c["x"] < nx - 1],
                                               key=lambda c: (-c["y"], c["x"])))
            if t:
                groups.append(t)
        rows.append(((round(y0, 2), round(y1, 2)), groups, item))
    return rows


def F(f):
    f.setdefault("font_size", FONT)
    f["coord_status"] = "確定"
    return f


def header_fields(h):
    """頭の部分（名称・所在・点検年月日・点検者）。h: 頁ごとの実測値"""
    nx0, nx1, mx0, top, r1, r2, r3, bot = h["name_x0"], 380.28, 422.04, 761.88, 739.56, 716.88, 699.60, h["bottom"]
    dx0, tilde, ix1, csplit = h["date_x0"], h["tilde_x"], h["insp_x1"], h["company_split"]
    return [
        {"id": "site_name", "label": "名称", "input_type": "文字", "layer": "L2", "source": "物件台帳",
         "capacity": {"max_lines": 1}, "rect": [nx0, r1, nx1, top]},
        {"id": "fire_manager", "label": "防火管理者", "input_type": "文字", "layer": "L2", "source": "物件台帳",
         "capacity": {"max_lines": 1}, "rect": [mx0, r1, 533.64, top]},
        {"id": "site_address", "label": "所在", "input_type": "文字", "layer": "L2", "source": "物件台帳",
         "capacity": {"max_lines": 1}, "rect": [nx0, r2, nx1, r1]},
        {"id": "witness", "label": "立会者", "input_type": "文字", "layer": "L3", "source": "点検ごとに入力",
         "capacity": {"max_lines": 1}, "rect": [mx0, r2, 533.64, r1]},
        {"id": "inspect_from", "label": "点検年月日（自）", "input_type": "日付", "layer": "L3", "source": "点検ごとに入力",
         "parts": ["year", "month", "day"], "capacity": {"max_lines": 1}, "rect": [dx0, r3, tilde, r2],
         "note": "「（値）年（値）月（値）日～」の固定スロット並び（自火報その1と同じ）。矩形は～の手前まで"},
        {"id": "inspect_to", "label": "点検年月日（至）", "input_type": "日付", "layer": "L3", "source": "点検ごとに入力",
         "parts": ["year", "month", "day"], "capacity": {"max_lines": 1}, "rect": [round(tilde + FONT, 2), r3, 533.64, r2],
         "note": "日付欄の～から後ろ"},
        {"id": "inspector_name", "label": "点検者 氏名", "input_type": "選択式", "layer": "L3", "allowed": [],
         "allowed_from": "inspectors.name", "source": "点検者台帳", "capacity": {"max_lines": 1},
         "rect": [nx0, bot, ix1, r3], "note": "選べる値は点検者台帳の在籍者の氏名（allowed_from）。欄の左上に「氏名」が印字されている"},
        {"id": "company_name_tel", "label": "点検者 所属会社 社名・TEL", "input_type": "固定・自動", "layer": "L2",
         "source": "自社情報", "from_ledger": "{company.name} TEL {company.tel}", "capacity": {"max_lines": 1},
         "rect": [dx0, csplit, 533.64, r3]},
        {"id": "company_address", "label": "点検者 所属会社 住所", "input_type": "固定・自動", "layer": "L2",
         "source": "自社情報", "from_ledger": "{company.address}", "capacity": {"max_lines": 1},
         "rect": [dx0, bot, 533.64, csplit]},
    ]


H_STD = dict(name_x0=87.24, date_x0=246.72, tilde_x=374.90, insp_x1=185.52, company_split=676.92, bottom=654.24)

JUDGE_NOTE = "様式の備考: 正常は○印、不良は×印。／は該当なし（実帳票では／が記入される）"


def judge_fields(key, label, y0, y1, cols, rules):
    cx, jx, dx, ax, rx = cols
    rules.append({"id": f"{key}-defect-required", "kind": "required_if",
                  "if": {"field": f"{key}_judge", "in": ["×"]}, "then": f"{key}_defect",
                  "reason": "判定が×（不良）のため、不良内容が必須（様式の備考）"})
    return [
        {"id": f"{key}_content", "label": f"{label} 内容", "input_type": "文字", "layer": "L3",
         "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [cx, y0, jx, y1]},
        {"id": f"{key}_judge", "label": f"{label} 判定", "input_type": "記号", "layer": "L3", "judgment": True,
         "allowed": ["○", "×", "／"], "capacity": {"max_lines": 1, "max_chars": 1}, "rect": [jx, y0, dx, y1], "note": JUDGE_NOTE},
        {"id": f"{key}_defect", "label": f"{label} 不良内容", "input_type": "文字", "layer": "L3",
         "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [dx, y0, ax, y1]},
        {"id": f"{key}_action", "label": f"{label} 措置内容", "input_type": "文字", "layer": "L3",
         "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [ax, y0, rx, y1]},
    ]


def multi_judge_fields(key, label, y0, y1, subcols, jx, dx, ax, rx, rules):
    """誘導灯: 種別・容量等の内容が 避難口・通路・客席 の3列に分かれる型"""
    fs = []
    for sk, sl, (a, b) in subcols:
        fs.append({"id": f"{key}_{sk}", "label": f"{label} 内容（{sl}）", "input_type": "文字", "layer": "L3",
                   "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [a, y0, b, y1]})
    rules.append({"id": f"{key}-defect-required", "kind": "required_if",
                  "if": {"field": f"{key}_judge", "in": ["×"]}, "then": f"{key}_defect",
                  "reason": "判定が×（不良）のため、不良内容が必須（様式の備考）"})
    fs += [
        {"id": f"{key}_judge", "label": f"{label} 判定", "input_type": "記号", "layer": "L3", "judgment": True,
         "allowed": ["○", "×", "／"], "capacity": {"max_lines": 1, "max_chars": 1}, "rect": [jx, y0, dx, y1], "note": JUDGE_NOTE},
        {"id": f"{key}_defect", "label": f"{label} 不良内容", "input_type": "文字", "layer": "L3",
         "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [dx, y0, ax, y1]},
        {"id": f"{key}_action", "label": f"{label} 措置内容", "input_type": "文字", "layer": "L3",
         "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [ax, y0, rx, y1]},
    ]
    return fs


def remarks_field(rect):
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    return {"id": "remarks", "label": "備考", "input_type": "文字", "layer": "L3", "source": "点検ごとに入力",
            "capacity": {"max_lines": int(h // 14.04), "max_chars_per_line": int((w - 8) // FONT)}, "rect": rect,
            "note": f"備考欄の実寸は {w:.2f}×{h:.2f}pt。容量は実寸から（10.08pt、行高14.04pt）"}


def meter_fields(L, x_left, top, bottom):
    """測定機器の表（見出し1行＋記入3行、左右2組×4列）。罫線から列と行を取る"""
    ys = sorted({round(l[1], 2) for l in L if l[0] == "h" and l[2] <= x_left + 0.6 and bottom - 0.1 <= l[1] <= top + 0.1}, reverse=True)
    xs = sorted({round(l[1], 2) for l in L if l[0] == "v" and x_left - 0.6 <= l[1] and l[2] <= bottom + 0.3 and l[3] >= top - 0.8})
    xs = [x for x in xs if x <= 540]
    assert len(ys) == 5, ("meter rows", ys)
    # 中央の二重線（例 294.6|295.68）: 左組の右端と右組の左端
    mid = [i for i in range(len(xs) - 1) if xs[i + 1] - xs[i] < 1.5]
    assert len(mid) == 1 and len(xs) == 10, ("meter cols", xs)
    left, right = xs[:5], xs[5:]
    fs = []
    names = [("name", "機器名"), ("model", "型式"), ("calib", "校正年月日"), ("maker", "製造者名")]
    for r in range(3):
        y1, y0 = ys[r + 1], ys[r + 2]
        for side, cx, sl in (("L", left, "左"), ("R", right, "右")):
            for k, (key, lab) in enumerate(names):
                fs.append({"id": f"meter{r + 1}{side}_{key}", "label": f"測定機器 {r + 1}行目{sl} {lab}", "input_type": "文字",
                           "layer": "L2", "source": "自社の測定機器台帳", "capacity": {"max_lines": 1},
                           "rect": [cx[k], y0, cx[k + 1], y1]})
    return fs


def seg_inside(seg, rects):
    o, a, b, c, w = seg
    for (x0, y0, x1, y1) in rects:
        if o == "h" and x0 - 0.5 <= b and c <= x1 + 0.5 and y0 + 0.5 < a < y1 - 0.5:
            return True
        if o == "v" and y0 - 0.5 <= b and c <= y1 + 0.5 and x0 + 0.5 < a < x1 - 0.5:
            return True
    return False


def inside(ch, r):
    return r[0] - 0.5 <= ch["x"] <= r[2] + 0.5 and r[1] - 0.5 <= ch["y"] <= r[3] + 0.5


def runs(chars):
    rows = defaultdict(list)
    for c in chars:
        rows[round(c["y"], 1)].append(c)
    out = []
    for y in sorted(rows, reverse=True):
        cs = sorted(rows[y], key=lambda c: c["x"])
        seg = [cs[0]]
        for c in cs[1:]:
            if c["x"] - seg[-1]["x"] > 16:
                out.append(seg)
                seg = [c]
            else:
                seg.append(c)
        out.append(seg)
    return out


DATE_CH = set("年月日～")  # ～ も印字（自火報その1で3物件一致）。欄の右端と同じ位置にあるので明示的に戻す


def build(spec):
    size, L, C = load(spec["page"], spec.get("src"))
    fields, rules, judge_rects = [], [], []
    if spec.get("header"):
        fields += header_fields(spec["header"])
    fields += spec.get("info", [])
    fields += spec.get("extra", [])
    for part in spec["bodies"]:
        rows = body_rows(L, C, part["cols"], part.get("ybot"), part.get("ytop"))
        n0 = part.get("start", 1)
        k = 0
        for (y0, y1), groups, item in rows:
            if item in part.get("skip", ()) or not item:
                continue
            ov = part.get("override", {})
            groups = [ov.get(g, g) for g in groups]
            item = ov.get(item, item)
            # 大項目の欄が縦に長く、行帯の検出で取りこぼした大項目を補う（例: 最下行の「加圧送水装置」）
            fix = part.get("fix_groups", {}).get(tuple(groups))
            if fix:
                groups = list(fix)
            if part.get("section"):
                groups = [part["section"]] + groups
            label = " ".join(groups + [item])
            key = f"{part.get('key', 'r')}{n0 + k:02d}"
            k += 1
            if part.get("subcols"):
                fs = multi_judge_fields(key, label, y0, y1, part["subcols"], *part["cols"][1:], rules)
            else:
                fs = judge_fields(key, label, y0, y1, part["cols"], rules)
            fields += fs
            judge_rects.append([f for f in fs if f["id"].endswith("_judge")][0]["rect"])
        if part.get("expect") is not None and k != part["expect"]:
            sys.exit(f"{spec['form_id']}: 行数 {k} が想定 {part['expect']} と違う")
    # 単位が2つ以上印字された内容欄は、印字の位置（実測）で値の欄を分ける。単位の文字は欄の外＝固定文字になる
    for fid, parts in spec.get("split", {}).items():
        i = next(k for k, f in enumerate(fields) if f["id"] == fid)
        base = fields[i]
        x0, y0, x1, y1 = base["rect"]
        new = []
        for key, lab, a, b, ya, yb in parts:
            new.append({"id": f"{fid}_{key}", "label": f"{base['label']}（{lab}）", "input_type": "文字", "layer": "L3",
                        "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "align": "right",
                        "rect": [a, ya if ya is not None else y0, b, yb if yb is not None else y1],
                        "note": "内容欄の中の印字（単位）の手前まで。左右の端は印字文字の実測位置（罫線ではない）"})
            if spec.get("split_padding") is not None:
                new[-1]["padding"] = spec["split_padding"]
        fields[i:i + 1] = new
    if spec.get("remarks"):
        fields.append(remarks_field(spec["remarks"]))
    if spec.get("meter"):
        fields += meter_fields(L, *spec["meter"])
    fields = [F(f) for f in fields]
    rects = [f["rect"] for f in fields]
    # 罫線: 判定欄の中の断片（記入の／）を除く
    lines = [l for l in L if not seg_inside(l, judge_rects)]
    dropped = len(L) - len(lines)
    # 欄の中の短い線（―・／ の記入。例: 誘導灯の内容欄の「―」）も記入値なので除く。長い線が欄内にあれば報告して止める
    other_inside = [l for l in lines if seg_inside(l, rects)]
    long_inside = [l for l in other_inside if l[3] - l[2] >= 20]
    if long_inside:
        sys.exit(f"{spec['form_id']}: 欄の中に長い罫線がある（欄の取り方を見直す）: {long_inside[:5]}")
    lines = [l for l in lines if l not in other_inside]
    dropped += len(other_inside)
    # 固定文字: 欄の外 + RESTORE に挙げた欄内の印字ラベル
    kept = [c for c in C if not any(inside(c, r) for r in rects)]
    restore = spec.get("restore", [])
    infield = [c for c in C if any(inside(c, r) for r in rects)]
    restored, dropped_runs = [], []
    date_rects = [f["rect"] for f in fields if f["input_type"] == "日付"]
    for seg in runs(infield):
        text = "".join(c["t"] for c in seg)
        take = []
        for pat in restore:          # (語, x のおよその位置, y のおよその位置)
            t, px, py = pat
            for i in range(len(seg) - len(t) + 1):
                cand = seg[i:i + len(t)]
                if "".join(c["t"] for c in cand) == t and abs(cand[0]["x"] - px) <= 2.0 and abs(cand[0]["y"] - py) <= 2.0:
                    take += cand
        # 日付欄の 年・月・日 は印字（自火報その1で3物件一致した並びと同じ）
        take += [c for c in seg if c["t"] in DATE_CH and any(inside(c, r) for r in date_rects)]
        ids = {id(c) for c in take}
        restored += [c for c in seg if id(c) in ids]
        rest = "".join(c["t"] for c in seg if id(c) not in ids)
        if rest:
            dropped_runs.append(rest)
    kept += restored
    # 欄内の印字が2行にわたり、値を書く位置が罫線から決まらない欄は座標未確定にする（編集禁止。計画書の原則）
    for f in fields:
        if f["id"] in spec.get("layouts", {}):
            f["layout"] = spec["layouts"][f["id"]]
        why = spec.get("undetermined", {}).get(f["id"])
        if why:
            f["rect"] = None
            f["coord_status"] = "未確定"
            f["note"] = why
    defn = {
        "form_id": spec["form_id"], "title": spec["title"],
        "legal_basis": f"平成14年消防庁告示第14号 {spec['basis']}", "family": "設備様式",
        "equipment": spec["equipment"], "links": [],
        "lineage": spec.get("lineage", LINEAGE), "geometry_status": GEOM,
        "$comment": f"{spec['title']}の帳票定義。v0.2：実際の点検ファイル1件の実測で座標を確定（配置B を配置A に換算）。別物件での照合は未実施",
        "fields": fields, "rules": rules,
        "not_fields": spec.get("not_fields", []),
        "open_questions": [
            "座標源が1件だけ（ホールドアウト照合が未実施）。別物件の同じ様式で罫線・印字の一致を確かめるまで、配置の取り違えに注意（議題 20261217）",
            "配置B の原本を +8.40pt で配置A に換算した。罫線は消火器具3型で完全一致を確認済みだが、この様式そのものの配置A 原本はまだ見ていない",
            "欄内の印字ラベル（単位・選択肢・年月日・氏名 等）は語の一覧で明示的に戻した（照合ではなく目視）。原本の版違いで印字が変わる場合は別版にする",
        ] + spec.get("open_questions", []),
        "changelog": [
            {"version": "0.2", "date": DATE, "change": "初版（全設備への拡大、Claude Code）。欄の意味・入力形式・判定ルールと座標を、実際の点検ファイル1件の実測から同時に作成（v0.1 相当の座標なし版は作らない）。点検者は台帳から（allowed_from）、所属会社は台帳の会社情報から（from_ledger）"},
        ],
        "version": "0.2",
        "page_size": size,
        "lines": lines,
        "chars": [{"t": c["t"], "x": c["x"], "y": c["y"], "size": c["size"]} for c in kept],
    }
    if spec.get("header") and spec["form_id"] != "KOKUJI-26":
        defn["changelog"].append({"version": "0.2", "date": DATE, "change": "点検年月日の「～」を固定文字に戻した（欄の右端と同じ位置にあり、記入値として落としていた。自火報その1では3物件で印字と確認済み）"})
    if spec.get("changelog_extra"):
        defn["changelog"] += spec["changelog_extra"]
    ho = HOLDOUT.get(spec["form_id"])
    if ho:
        # 別物件での照合（ホールドアウト）を済ませた様式: 状態を更新し、「照合が未実施」の未決事項を外す
        defn["geometry_status"] = ("取得済み・別物件で照合済み（2026-12-18、Claude Code）。" + ho)
        defn["$comment"] = f"{spec['title']}の帳票定義。v0.2：実際の点検ファイルの実測で座標を確定し、別物件の原本で罫線・印字の一致を確認済み"
        defn["open_questions"] = [q for q in defn["open_questions"]
                                  if not q.startswith("座標源が1件だけ") and not q.startswith("配置B の原本を +8.40pt")]
        defn["changelog"].append({"version": "0.2", "date": DATE, "change": "別物件での照合（ホールドアウト）の結果を記録。" + ho})
    rows = defaultdict(list)
    for ch in kept:
        rows[round(ch["y"])].append(ch)
    defn["fixed_text_vocabulary"] = ["".join(c["t"] for c in sorted(rows[y], key=lambda c: c["x"])) for y in sorted(rows, reverse=True)]
    errs = formkit.validate_definition(defn)
    lay_warn = []
    for f in fields:
        lay = formkit.field_layout(defn, f)
        if lay.get("warning"):
            lay_warn.append((f["id"], lay["warning"]))
    report = {"form_id": spec["form_id"], "fields": len(fields), "judge_rows": len(judge_rects), "rules": len(rules),
              "lines": len(lines), "line_fragments_dropped": dropped, "lines_inside_fields": len(other_inside),
              "chars_kept": len(kept), "restored": len(restored), "validate": errs or "OK", "layout_warnings": lay_warn}
    return defn, report, restored, dropped_runs, other_inside


# ---------------------------------------------------------------- 様式ごとの指定
C7 = (204.96, 313.32, 351.84, 440.76, 533.28)
C8 = (179.04, 355.80, 380.64, 457.32, 534.00)
C9 = (205.68, 314.40, 354.72, 443.64, 533.64)
C10 = (204.96, 315.84, 355.08, 432.48, 534.00)
C11 = (206.04, 316.20, 356.88, 434.28, 532.92)
C14 = (205.68, 316.20, 356.16, 435.00, 534.00)
C15 = (174.36, 354.72, 379.92, 454.44, 533.64)
C16 = (172.56, 354.72, 380.28, 453.72, 534.00)
C17 = (171.48, 354.72, 380.28, 453.00, 532.92)

C26 = (205.68, 316.20, 356.16, 435.00, 534.00)
C18 = (185.16, 356.16, 381.00, 456.96, 533.28)
YUDO_SUB = [("exit", "避難口", (185.16, 242.40)), ("passage", "通路", (242.40, 299.64)), ("seat", "客席", (299.64, 356.16))]

HDR_RESTORE = [("氏名", 93.7, 690.2), ("社名", 251.8, 690.2), ("ＴＥＬ", 409.4, 690.2), ("住所", 251.8, 667.6)]


# 別物件での照合（ホールドアウト、2026-12-18）。formkit.measure で、原本（配置B は +8.40 で換算）と生成した白紙を比べた結果
HOLDOUT = {
    "KOKUJI-14-1": "別物件2件（いずれも配置A の原本）で罫線 61/61・固定文字 381/381 が一致（位置の差 最大0.03pt）。欄内に戻した印字は照合の対象外。配置B→A の換算もこれで裏付けた",
    "KOKUJI-14-2": "別物件2件（配置A）で罫線 46/46・固定文字 439/439 が一致（位置の差 最大0.06pt）。欄内に戻した印字11字は照合の対象外",
    "KOKUJI-14-3": "別物件2件（配置A）で罫線 24/24・固定文字 230/230 が一致（位置の差 最大0.03pt）",
    "KOKUJI-16-1": "別物件4件（配置B 1件・配置A 3件）で罫線 51/51・固定文字 315/315 が一致（位置の差 最大0.03pt）。欄内に戻した印字は照合の対象外",
    "KOKUJI-26": "座標源（配置B）とは別の物件の原本2枚（配置A。設備名 自動火災報知設備・誘導灯及び誘導標識）で罫線 47/47・固定文字 277/277 が一致（位置の差 最大0.03pt）。記入値はすべて欄の中に入ることも確かめた",
    "KOKUJI-16-2": "別物件4件（配置B 1件・配置A 3件）で罫線 34/34・固定文字 498/498 が一致（位置の差 最大0.03pt）",
}


def info_pair(prefix, label, x0, x1, top, mid, bot):
    return [
        {"id": f"{prefix}_maker", "label": f"{label} 製造者名", "input_type": "文字", "layer": "L2", "source": "設備台帳",
         "capacity": {"max_lines": 1}, "rect": [x0, mid, x1, top], "note": "欄の左に「製造者名」が印字されている（仕切り線なし）"},
        {"id": f"{prefix}_model", "label": f"{label} 型式等", "input_type": "文字", "layer": "L2", "source": "設備台帳",
         "capacity": {"max_lines": 1}, "rect": [x0, bot, x1, mid], "note": "欄の左に「型式等」が印字されている（仕切り線なし）。型式・年製を1欄に連続記入する"},
    ]


SPECS = [
    {"dir": "haisen", "form_id": "KOKUJI-26", "page": 9, "src": "haisen_s2p9.json", "title": "配線点検票",
     "basis": "別記様式第26", "equipment": "配線",
     "lineage": ("Microsoft Print To PDF 系・配置B（全体が x −8.40pt 平行移動）の原本1件（別物件。全設備拡大の座標源とは別ファイル）を、"
                 "x +8.40 で配置A に換算した座標（枠左端 x=36.48、用紙 595.32×841.92）"),
     "header": dict(name_x0=88.32, date_x0=276.60, tilde_x=398.70, insp_x1=220.08, company_split=676.92, bottom=654.60),
     "extra": [{"id": "equipment_name", "label": "設備名", "input_type": "文字", "layer": "L3", "source": "点検ごとに入力",
                "capacity": {"max_lines": 1}, "rect": [303.00, 763.00, 396.50, 789.00], "font_size": 9.72,
                "note": "表題「配線点検票（設備名　　）」の括弧の中。配線を点検した設備の名前（例: 自動火災報知設備、誘導灯及び誘導標識）。"
                        "原本は 9.72pt で記入。上下は表題行の罫線、左右は「名」と「）」の印字位置（罫線ではない）"}],
     "bodies": [{"cols": C26, "skip": ("点検項目",), "section": "総合点検", "expect": 5}],
     "split": {"r04_content": [("normal", "常用 MΩ", 226.60, 244.28, None, None), ("emergency", "非常 MΩ", 281.40, 298.97, None, None)]},
     "split_padding": 0.5,
     "remarks": [57.00, 237.36, 534.00, 487.92], "meter": (57.00, 237.36, 153.12),
     "restore": [("氏名", 94.1, 690.2), ("社名", 282.0, 690.2), ("ＴＥＬ", 439.4, 690.2), ("住所", 282.0, 667.6)],
     "open_questions": ["1枚の様式を設備ごとに使う（表題の設備名で区別）。アプリでは設備「配線」として扱い、点検した設備の数だけ枚数を足す前提にした。設備ごとに紐づけるかは議題で決める",
                        "絶縁抵抗の内容欄は単位が2つ（常用 MΩ・非常 MΩ）。単位の手前に2欄を置いた（右寄せ）。欄が狭い（約17.7pt）ので余白を0.5pt にし、3桁（例 100）まで入る"],
     "not_fields": [{"label": "点検種別（総合）", "reason": "原本で「総合」と印字（この様式は総合点検のみ）。値として変動しない"}]},
    {"dir": "hijokeiho", "form_id": "KOKUJI-14-1", "page": 7, "title": "非常警報器具及び設備点検票（その１）",
     "basis": "別記様式第14（その1）", "equipment": "非常警報器具及び設備", "header": H_STD,
     "info": info_pair("console", "操作部・複合装置", 136.20, 314.04, 654.24, 636.96, 621.12)
     + info_pair("amp", "増幅器", 363.72, 533.64, 654.24, 636.96, 621.12),
     "bodies": [{"cols": C7, "skip": ("点検項目",), "expect": 25}],
     "restore": HDR_RESTORE + [("製造者名", 142.0, 642.2), ("型式等", 142.0, 625.4), ("製造者名", 369.5, 641.9), ("型式等", 369.5, 625.4),
                                  ("Ｖ", 298.5, 526.8), ("Ｖ", 298.5, 362.3), ("Ａ", 298.5, 329.2), ("一斉区分相互再鳴動", 210.3, 181.2)],
     "not_fields": [{"label": "点検種別（機器・総合）", "reason": "原本で印字（自火報その1と同じ扱い）。値として変動しない"},
                    {"label": "点検設備名（操作部・複合装置／増幅器）", "reason": "印字済みの見出し"}]},
    {"dir": "hijokeiho", "form_id": "KOKUJI-14-2", "page": 8, "title": "非常警報器具及び設備点検票（その２）",
     "basis": "別記様式第14（その2）", "equipment": "非常警報器具及び設備",
     "bodies": [{"cols": C8, "expect": 36,
                 "override": {"警ゴン鐘グ等・": "警鐘・ゴング等", "地震動予報等に係る放送切替※": "※地震動予報等に係る放送切替"}}],
     "restore": [("Ｖ", 341.1, 634.8), ("Ａ", 341.1, 580.8), ("一斉区分相互再鳴動", 219.0, 238.8)],
     "layouts": {"r31_content": "options"},
     "not_fields": [{"label": "頭の部分（名称・点検年月日等）", "reason": "その2 には無い。その1 にのみある（原本で確認）"}]},
    {"dir": "hijokeiho", "form_id": "KOKUJI-14-3", "page": 9, "title": "非常警報器具及び設備点検票（その３）",
     "basis": "別記様式第14（その3）", "equipment": "非常警報器具及び設備",
     "bodies": [{"cols": C9, "section": "総合点検", "expect": 2}],
     "remarks": [57.36, 244.20, 533.64, 727.32], "meter": (57.36, 244.20, 159.96),
     "restore": [], "not_fields": [{"label": "総合点検の見出し行", "reason": "表の中の見出し行。欄ではない"}]},
    {"dir": "hinan", "form_id": "KOKUJI-15-1", "page": 10, "title": "避難器具点検票（その１）",
     "basis": "別記様式第15（その1）", "equipment": "避難器具", "header": H_STD,
     "info": [{"id": "install_floor", "label": "設置階", "input_type": "文字", "layer": "L2", "source": "設備台帳",
               "capacity": {"max_lines": 1}, "rect": [136.20, 633.36, 533.64, 654.24]},
              {"id": "install_place", "label": "設置場所", "input_type": "文字", "layer": "L2", "source": "設備台帳",
               "capacity": {"max_lines": 1}, "rect": [136.20, 612.12, 533.64, 633.36]}],
     "bodies": [{"cols": C10, "expect": 26}],
     "restore": HDR_RESTORE,
     "not_fields": [{"label": "点検種別（機器・総合）", "reason": "原本で印字。値として変動しない"}]},
    {"dir": "hinan", "form_id": "KOKUJI-15-2", "page": 11, "title": "避難器具点検票（その２）",
     "basis": "別記様式第15（その2）", "equipment": "避難器具",
     "bodies": [{"cols": C11, "ybot": 406.0, "expect": 23},
                {"cols": C11, "ytop": 390.1, "section": "総合点検", "start": 24, "expect": 3}],
     "remarks": [57.00, 222.24, 532.92, 339.24], "meter": (57.00, 222.24, 153.12),
     "restore": [], "not_fields": [{"label": "総合点検の見出し行", "reason": "表の中の見出し行。欄ではない"}]},
    {"dir": "shobosui", "form_id": "KOKUJI-17", "page": 14, "title": "消防用水点検票",
     "basis": "別記様式第17", "equipment": "消防用水",
     "header": dict(H_STD, bottom=654.60),
     "bodies": [{"cols": C14, "skip": ("点検項目",), "expect": 9, "override": {"吸採管投水入孔・口": "吸管投入孔・採水口"}}],
     "remarks": [57.00, 245.28, 534.00, 424.20], "meter": (57.00, 245.28, 166.80),
     "restore": HDR_RESTORE,
     "not_fields": [{"label": "点検種別（機器）", "reason": "原本で「機器」と印字（この様式は機器点検のみ）。値として変動しない"}]},
    {"dir": "rensou", "form_id": "KOKUJI-20-1", "page": 15, "title": "連結送水管点検票（その１）",
     "basis": "別記様式第20（その1）", "equipment": "連結送水管", "header": H_STD,
     "info": info_pair("motor", "電動機", 136.20, 314.04, 654.24, 636.96, 620.04)
     + info_pair("pump", "ポンプ", 363.72, 533.64, 654.24, 636.96, 620.04),
     "bodies": [{"cols": C15, "skip": ("点検項目",), "expect": 25,
                 "fix_groups": {("電動機の制御装置",): ("加圧送水装置", "電動機の制御装置")}}],
     "split": {"r18_content": [("v", "電圧 Ｖ", 174.36, 253.60, None, None), ("a", "電流 Ａ", 265.18, 341.80, None, None)],
               "r08_content": [("hose_len", "ホース長さ ｍ", 174.36, 221.20, None, 449.00),
                               ("hose_n", "ホース本数 本", 242.90, 285.40, None, 449.00),
                               ("nozzle", "ノズル径 mm", 296.94, 341.10, None, 449.00)]},
     "open_questions": ["ホース・ノズル 外形・機能 の内容欄は印字が2行（ホース ｍ× 本／ノズル径 mm）。2行目の印字の手前に 長さ・本数・径 の3欄を置いた（左右の端は印字文字の位置、上端は1行目の印字の下）。別物件で位置を確かめる",
                        "電動機の制御装置 電圧計・電流計 の内容欄は単位が2つ（Ｖ・Ａ）。単位の手前に電圧・電流の2欄を置いた（右寄せ）。別物件で位置を確かめる",
                        "接地の内容欄の「種接地」は印字として扱った（種別の文字を前に記入する型と判断）。別物件で確認する"],
     "restore": [("氏名", 96.2, 687.0), ("社名", 251.8, 690.2), ("ＴＥＬ", 409.4, 690.2), ("住所", 251.8, 667.6),
                 ("製造者名", 142.0, 642.0), ("型式等", 142.0, 625.1), ("製造者名", 369.5, 641.7), ("型式等", 369.5, 625.1),
                 ("ホース", 197.0, 450.5), ("ノズル径", 304.3, 450.5), ("ｍ×", 222.2, 438.6), ("本", 286.4, 438.6), ("mm", 342.1, 438.6),
                 ("Ｖ", 254.6, 278.0), ("Ａ", 342.8, 278.0), ("Ａ", 342.8, 245.3), ("種接地", 325.9, 180.0)],
     "not_fields": [{"label": "点検種別（機器・総合）", "reason": "原本で印字。値として変動しない"},
                    {"label": "点検設備名（電動機／ポンプ）", "reason": "印字済みの見出し"}]},
    {"dir": "rensou", "form_id": "KOKUJI-20-2", "page": 16, "title": "連結送水管点検票（その２）",
     "basis": "別記様式第20（その2）", "equipment": "連結送水管",
     "bodies": [{"cols": C16, "expect": 35}],
     "restore": [("専用", 232.0, 652.8), ("兼用", 271.9, 652.8), ("ＭＰａ", 236.7, 455.2), ("L/ｍｉｎ", 325.5, 455.4)],
     "layouts": {"r08_content": "options"},
     "split": {"r19_content": [("mpa", "圧力 ＭＰａ", 172.56, 235.70, None, None), ("lmin", "流量 L/ｍｉｎ", 261.70, 324.50, None, None)]},
     "open_questions": ["ポンプ 性能 の内容欄は単位が2つ（ＭＰａ・L/ｍｉｎ）。単位の手前に圧力・流量の2欄を置いた（右寄せ）。別物件で位置を確かめる",
                        "遠隔操作部 機能 の内容欄の「専用・兼用」は選択肢（○で囲む）として扱った"], "not_fields": [{"label": "頭の部分（名称・点検年月日等）", "reason": "その2 には無い。その1 にのみある（原本で確認）"}]},
    {"dir": "rensou", "form_id": "KOKUJI-20-3", "page": 17, "title": "連結送水管点検票（その３）",
     "basis": "別記様式第20（その3）", "equipment": "連結送水管",
     "bodies": [{"cols": C17, "section": "総合点検", "expect": 3}],
     "remarks": [57.72, 244.20, 532.92, 707.16], "meter": (57.72, 244.20, 166.80),
     "restore": [("Ａ", 341.4, 734.9)], "not_fields": [{"label": "総合点検の見出し行", "reason": "表の中の見出し行。欄ではない"}]},
    {"dir": "yudoto", "form_id": "KOKUJI-16-1", "page": 18, "title": "誘導灯及び誘導標識点検票（その１）",
     "basis": "別記様式第16（その1）", "equipment": "誘導灯及び誘導標識",
     "header": dict(name_x0=88.68, date_x0=297.12, tilde_x=411.55, insp_x1=242.40, company_split=677.28, bottom=654.96),
     "bodies": [{"cols": C18, "subcols": YUDO_SUB, "expect": 14}],
     "restore": [("氏名", 94.4, 690.6), ("社名", 302.2, 690.6), ("ＴＥＬ", 460.5, 690.6), ("住所", 302.2, 667.9)],
     "not_fields": [{"label": "点検種別（機器）", "reason": "原本で「機器」と印字。値として変動しない"}],
     "open_questions": ["種別・容量等の内容は 避難口・通路・客席 の3列。台数や等級をどの列に書くかは記入要領に従う（欄は3つに分けた）",
                        "頭の部分の列位置がほかの様式と違う（氏名欄が広く、点検年月日・所属会社が x=297.12 から）。原本どおりに実測"]},
    {"dir": "yudoto", "form_id": "KOKUJI-16-2", "page": 19, "title": "誘導灯及び誘導標識点検票（その２）",
     "basis": "別記様式第16（その2）", "equipment": "誘導灯及び誘導標識",
     "bodies": [{"cols": C18, "subcols": YUDO_SUB, "expect": 10}],
     "remarks": [55.92, 281.28, 533.64, 495.84], "meter": (55.56, 281.28, 222.96),
     "restore": [],
     "not_fields": [{"label": "頭の部分（名称・点検年月日等）", "reason": "その2 には無い。その1 にのみある（原本で確認）"}],
     "open_questions": ["種別・容量等の内容は 避難口・通路・客席 の3列（その1と同じ）"]},
]


# ---------------------------------------------------------------- 避難器具設備記録表（社内様式・横向き）
KIROKU_COLS = [  # (key, 見出し, x0, x1, 入力形式)
    ("floor", "階", 27.36, 50.40, "文字"), ("room", "部屋番号", 50.40, 76.32, "文字"),
    ("place", "設置場所", 76.32, 126.54, "文字"), ("kind", "種別", 126.54, 175.86, "文字"),
    ("body", "器具本体", 175.86, 225.90, "文字"), ("support", "支持部材", 225.90, 267.48, "文字"),
    ("hook", "吊り下げ金具", 267.48, 308.52, "文字"), ("maker", "メーカー", 308.52, 357.48, "文字"),
    ("model", "型式番号", 357.48, 406.98, "文字"), ("made", "製造年", 406.98, 430.02, "文字"),
    ("length", "長さ（m）", 430.02, 463.50, "文字"), ("area", "操作面積（㎡以上）", 463.50, 487.08, "文字"),
    ("opening", "開口部（cm×cm）", 487.08, 527.94, "文字"), ("space", "避難空地", 527.94, 568.44, "文字"),
    ("box", "格納箱", 568.44, 609.30, "文字"), ("sign", "標識", 609.30, 625.68, "文字"),
    ("signboard", "説明標識板", 625.68, 640.80, "文字"),
]
KIROKU_JX = [640.80, 655.74, 670.86, 685.98, 700.92, 715.86, 731.16]
KIROKU_ROWS = [458.52, 439.44, 419.46, 399.66, 379.50, 359.88, 340.26, 320.64, 300.66, 281.58, 261.96,
               241.98, 222.36, 202.74, 184.74, 164.22, 143.70, 125.16, 105.54, 85.92, 65.58]


def build_kiroku():
    pg = 12
    s = json.load(open(os.path.join(WORK, f"p{pg}.json")))
    size = s["page_size"]
    L = [l for l in s["lines"] if l[4] > 0]          # 横向きの社内様式: 換算なし（配置の検証材料が無い）
    C = [dict(t=c["t"], x=c["x"], y=c["y"], size=c["size"]) for c in s["chars"]]
    fields = [{"id": "site_name", "label": "物件名", "input_type": "文字", "layer": "L2", "source": "物件台帳",
               "capacity": {"max_lines": 1}, "rect": [76.32, 497.04, 781.02, 523.50]}]
    for k in range(3):
        fields.append({"id": f"judge_year{k + 1}", "label": f"判定 {k + 1}組目 年", "input_type": "文字", "layer": "L3",
                       "source": "点検ごとに入力（点検の年）", "capacity": {"max_lines": 1},
                       "rect": [KIROKU_JX[2 * k], 472.56, KIROKU_JX[2 * k + 2], 484.08], "font_size": 9.0})
    for k in range(6):
        fields.append({"id": f"judge_month{k + 1}", "label": f"判定 {k + 1}列目 月", "input_type": "文字", "layer": "L3",
                       "source": "点検ごとに入力（点検の月）", "capacity": {"max_lines": 1},
                       "rect": [KIROKU_JX[k], 458.52, KIROKU_JX[k + 1], 472.56], "font_size": 9.0})
    judge_rects = []
    for i in range(20):
        y1, y0 = KIROKU_ROWS[i], KIROKU_ROWS[i + 1]
        for key, lab, x0, x1, typ in KIROKU_COLS:
            fields.append({"id": f"r{i + 1}_{key}", "label": f"{i + 1}行目 {lab}", "input_type": typ, "layer": "L3",
                           "source": "設備台帳（器具ごと）", "capacity": {"max_lines": 1}, "rect": [x0, y0, x1, y1]})
        for k in range(6):
            r = [KIROKU_JX[k], y0, KIROKU_JX[k + 1], y1]
            judge_rects.append(r)
            fields.append({"id": f"r{i + 1}_j{k + 1}", "label": f"{i + 1}行目 判定 {k + 1}列目", "input_type": "記号",
                           "layer": "L3", "judgment": True, "allowed": ["○", "×", "／"],
                           "capacity": {"max_lines": 1, "max_chars": 1}, "rect": r, "font_size": 9.0,
                           "note": "様式の注記: 良好は○、不良は×、措置済みには（記号）印。措置済みの印の字形は原本から取れていない（open_questions）。／は該当なしとして仮に許す"})
        fields.append({"id": f"r{i + 1}_note", "label": f"{i + 1}行目 備考", "input_type": "文字", "layer": "L3",
                       "source": "点検ごとに入力", "capacity": {"max_lines": 1}, "rect": [731.16, y0, 781.02, y1]})
    fields = [F(f) for f in fields]
    rects = [f["rect"] for f in fields]
    inside_l = [l for l in L if seg_inside(l, rects)]
    if any(l[3] - l[2] >= 20 for l in inside_l):
        sys.exit("HINAN-KIROKU: 欄の中に長い罫線")
    lines = [l for l in L if l not in inside_l]
    # 欄の外の文字のうち、枚番号の数字（Ｎｏ. の右）は記入値なので除く
    EXCL = [("1", 740.2, 532.0)]
    kept = [c for c in C if not any(inside(c, r) for r in rects)
            and not any(c["t"] == t and abs(c["x"] - x) < 2 and abs(c["y"] - y) < 2 for t, x, y in EXCL)]
    # 私用領域の文字（U+E000〜U+F8FF）は原本のフォントに依存し、同梱フォントで描けない。固定文字から外して記録する
    pua = [c for c in kept if any(0xE000 <= ord(ch) <= 0xF8FF for ch in c["t"])]
    kept = [c for c in kept if c not in pua]
    dropped_runs = ["".join(c["t"] for c in seg) for seg in runs([c for c in C if any(inside(c, r) for r in rects)])]
    defn = {
        "form_id": "HINAN-KIROKU", "title": "避難器具設備記録表（避難はしご）",
        "legal_basis": "法定様式ではない（避難器具点検票の別紙。業界・社内の様式）", "family": "台帳系（設備様式の別紙）",
        "equipment": "避難器具", "links": [],
        "lineage": "Microsoft Print To PDF 系（横向き 841.92×595.32、枠左端 x=27.36）。原本1件の2シートで罫線が一致（記入の短線を除く）。配置A/B の別は判断材料が無く、換算していない",
        "geometry_status": "取得済み（2026-12-18、Claude Code。実際の点検ファイル1件・2シートの実測）。別物件での照合は未実施。1シート20行",
        "$comment": "避難器具設備記録表（避難はしご）の帳票定義。台帳系（器具ごとに1行、シート数だけ増える）。v0.2：原本1件の実測で座標を確定",
        "repeat": {"rows_per_sheet": 20, "rows_defined": 20, "note": "実測: 1シート20行（行高 約19.6pt）。原本は2シート（20行＋1行）"},
        "sheet_counter": {"coord_status": "未確定", "x_right": None, "y": None, "size": None, "format": "{i}",
                          "note": "原本は右上の「Ｎｏ.」の下線の上に枚番号（1, 2 …）を記入（数字は x≈740 y≈532、10.1pt）。下線だけで欄の上端が罫線で決まらないため未確定"},
        "fields": fields, "rules": [],
        "not_fields": [{"label": "枚番号（Ｎｏ.）", "reason": "下線だけの記入位置。sheet_counter（未確定）で扱う"},
                       {"label": "判定の見出し（年・月）以外の見出し行", "reason": "印字済みの見出し"},
                       {"label": "注記中の措置済みの印（私用領域の文字 U+E04F、1字）", "reason": "原本のフォントに依存する字で、同梱フォント（IPAゴシック）に字形が無い。固定文字から外した（再生成の注記では印の部分が空く）"}],
        "open_questions": [
            "座標源が1件（2シート）だけ。別物件での照合が未実施",
            "判定の6列は点検回ごと（年2回×3年分）。年の欄は2列にまたがり、月の欄は1列ずつ。原本の記入（年・月）から判断した",
            "措置済みの印は、原本の注記では私用領域の文字（U+E04F、原本のフォント依存）で、字形が分からない。allowed に加えるのは確認後",
            "原本ではメーカーと型式番号を1続きで小さい字（9.2pt）で書き、2列にまたがっている。formkit は縮小しない方針なので、列ごとに分けて書く前提にした。原本どおりの書き方が要るなら欄の取り方を見直す",
            "器具本体・支持部材・吊り下げ金具・避難空地・格納箱・標識・説明標識板の列は、原本では空欄。文字の欄として置いたが、記号（○×）で書く列かは未確認",
        ],
        "changelog": [{"version": "0.2", "date": DATE, "change": "初版（全設備への拡大、Claude Code）。原本1件の実測から欄と座標を同時に作成"}],
        "version": "0.2", "page_size": size, "lines": lines,
        "chars": [{"t": c["t"], "x": c["x"], "y": c["y"], "size": c["size"]} for c in kept],
    }
    rows = defaultdict(list)
    for ch in kept:
        rows[round(ch["y"])].append(ch)
    defn["fixed_text_vocabulary"] = ["".join(c["t"] for c in sorted(rows[y], key=lambda c: c["x"])) for y in sorted(rows, reverse=True)]
    errs = formkit.validate_definition(defn)
    rep = {"form_id": "HINAN-KIROKU", "fields": len(fields), "lines": len(lines), "line_fragments_dropped": len(inside_l),
           "chars_kept": len(kept), "validate": errs or "OK"}
    return defn, rep, dropped_runs


def dummy_data(defn):
    """匿名のダミーデータ（実在の物件・人物ではない）。試験（app_pdf_check・見本）で値の描画を確かめる用"""
    d = {"$comment": "匿名のダミーデータ（実在の物件・人物ではない）。setsubi_v0_2.py が作る"}
    ids = [f["id"] for f in defn["fields"] if f.get("rect")]
    head = {"site_name": "試験ビル（ダミー）", "fire_manager": "試験 太郎", "site_address": "架空県架空市試験町1-2-3",
            "witness": "試験 花子", "inspect_from": "2026年12月18日", "inspect_to": "2026年12月18日",
            "inspector_name": "試験 太郎", "company_name_tel": "架空防災株式会社 TEL 000-0000-0000",
            "company_address": "架空県架空市試験町4-5-6", "install_floor": "1階～3階", "install_place": "各階ベランダ（ダミー）",
            "remarks": "ダミーの備考"}
    for k, v in head.items():
        if k in ids:
            d[k] = v
    for k in ids:
        if re.match(r"r\d+_", k):
            continue
        if k.endswith("_maker") and not k.startswith("meter"):
            d[k] = "架空防災"
        if k.endswith("_model") and not k.startswith("meter"):
            d[k] = "XX-000 2020年製"
    if "meter1L_name" in ids:
        d.update({"meter1L_name": "回路計", "meter1L_model": "XX-1", "meter1L_calib": "2026,4", "meter1L_maker": "架空計器"})
    judges = [f for f in defn["fields"] if f.get("judgment") and f.get("rect")]
    for i, f in enumerate(judges):
        d[f["id"]] = "○" if i % 7 else "／"
    if len(judges) > 2 and judges[1]["id"].endswith("_judge"):
        key = judges[1]["id"][:-6]
        d[judges[1]["id"]] = "×"
        d[key + "_defect"] = "ダミー不良"
        d[key + "_action"] = "ダミー措置"
    lay_vals = {"Ｖ": "24", "Ａ": "5", "種接地": "D"}
    for f in defn["fields"]:
        if not f.get("rect") or not f["id"].endswith("_content"):
            continue
        lay = formkit.field_layout(defn, f)
        if lay["kind"] == "options":
            d[f["id"]] = lay["tokens"][0]["text"]
        elif lay["kind"] == "slots":
            txt = "".join(c["t"] for c in formkit.chars_in_rect(defn, f))
            d[f["id"]] = lay_vals.get(txt, "1")
    if defn["form_id"] == "KOKUJI-26":
        d.update({"equipment_name": "自動火災報知設備", "r01_content": "1階分電盤", "r02_content": "MCCB 20A",
                  "r04_content_normal": "100"})
    if defn["form_id"] == "HINAN-KIROKU":
        d.update({"site_name": "試験ビル（ダミー）", "judge_year1": "2026", "judge_month1": "4", "judge_month2": "10",
                  "r1_floor": "2", "r1_room": "201", "r1_place": "ベランダ", "r1_kind": "ハッチ式", "r1_maker": "架空防災",
                  "r1_model": "第00-0号", "r1_made": "20", "r1_length": "2.0", "r1_j1": "○", "r1_j2": "○"})
        d = {k: v for k, v in d.items() if not re.match(r"r\d+_j[3-6]$|r([2-9]|1\d|20)_j", k)}
    return d


def main():
    only = set(sys.argv[1:])
    summary = []
    for spec in SPECS:
        if only and spec["form_id"] not in only:
            continue
        defn, rep, restored, dropped_runs, other_inside = build(spec)
        print(f"=== {spec['form_id']} {rep}")
        print("  RESTORED:", " / ".join(sorted({"".join(c["t"] for c in seg) for seg in runs(restored)})))
        print("  DROPPED (欄内=記入値として捨てた語の数):", len(dropped_runs))
        if os.environ.get("SHOW_DROPPED"):
            for t in dropped_runs:
                print("    -", t)
        for l in other_inside[:8]:
            print("  LINE-IN-FIELD:", l)
        if os.environ.get("SHOW_ROWS"):
            for f in defn["fields"]:
                if f["id"].endswith("_judge"):
                    print("   ", f["id"], f["label"])
        d = os.path.join(OUT, spec["dir"])
        os.makedirs(d, exist_ok=True)
        if not os.environ.get("DRY"):
            json.dump(defn, open(os.path.join(d, f"{spec['form_id']}.v0.2.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            json.dump(dummy_data(defn), open(os.path.join(REPO, "forms", "data", "test", f"{spec['form_id']}.dummy.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        summary.append(rep)
    if not only or "HINAN-KIROKU" in only:
        defn, rep, dropped_runs = build_kiroku()
        print(f"=== HINAN-KIROKU {rep}")
        print("  DROPPED (欄内=記入値として捨てた語の数):", len(dropped_runs))
        if os.environ.get("SHOW_DROPPED"):
            for t in dropped_runs:
                print("    -", t)
        if not os.environ.get("DRY"):
            json.dump(defn, open(os.path.join(OUT, "hinan", "HINAN-KIROKU.v0.2.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            json.dump(dummy_data(defn), open(os.path.join(REPO, "forms", "data", "test", "HINAN-KIROKU.dummy.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        summary.append(rep)
    return summary


if __name__ == "__main__":
    main()
