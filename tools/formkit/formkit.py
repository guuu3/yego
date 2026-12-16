#!/usr/bin/env python3
"""formkit — 帳票定義 → 書き込み可能 PDF の再生成と、原本との一致の実測。

サブコマンド:
  extract   PDF の1ページから罫線・文字の座標を取り出す（帳票定義の土台）
  generate  帳票定義＋データから、標準フォームフィールド付き PDF を作る
  measure   原本 PDF と再生成 PDF を比べ、罫線・文字・欄の誤差を数値で出す
  selftest  異常を仕込んだ試験（測定器が誤差・欠落・干渉を検出できるか）

座標系: 帳票定義はすべて PDF のユーザー空間（pt、原点は左下）で持つ。
原則: 座標が確定していない欄（coord_status != "確定"）はフィールドにしない。
      入りきらない値は黙って縮小しない（警告として記録し、フィールドの値は入れない）。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics
import sys
from dataclasses import dataclass, asdict

import pdfplumber
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject,
    StreamObject, TextStringObject, BooleanObject,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

INPUT_TYPES = ("記号", "数値", "文字", "日付", "選択式", "固定・自動")
THIN_RECT = 1.5      # これより細い塗り矩形は「線」とみなす（Print To PDF は線を細い矩形で描く）
MERGE_TOL = 0.05     # 同一直線とみなす座標差（pt）
MERGE_GAP = 0.6      # つながっているとみなす隙間（pt）
SEARCH_R = 5.0       # 対応する線を探す半径（pt）
CHAR_R = 6.0         # 対応する文字を探す半径（pt）
MM = 25.4 / 72

DEFAULT_TTF = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
FIELD_FONT = "HeiseiKakuGo-W5"   # フォーム欄の表示用（非埋め込み CID フォント。最終フォントは未決 J7）


# ---------------------------------------------------------------- extract
@dataclass
class Seg:
    o: str          # "h" or "v"
    c: float        # h: y,  v: x   （PDF 座標、原点左下）
    a: float        # 区間の始点（h: x0, v: y0）
    b: float        # 区間の終点
    w: float        # 線の太さ

    @property
    def length(self):
        return self.b - self.a


def _segments_from_page(page) -> tuple[list[Seg], dict]:
    H = float(page.height)
    raw: list[Seg] = []
    stats = {"lines": 0, "rects_thin": 0, "rects_box": 0, "curves_ignored": len(page.curves)}
    for ln in page.lines:
        stats["lines"] += 1
        x0, x1 = sorted((float(ln["x0"]), float(ln["x1"])))
        y0, y1 = sorted((H - float(ln["top"]), H - float(ln["bottom"])))
        w = float(ln.get("linewidth") or 0)
        if abs(y1 - y0) <= abs(x1 - x0):
            raw.append(Seg("h", (y0 + y1) / 2, x0, x1, w))
        else:
            raw.append(Seg("v", (x0 + x1) / 2, y0, y1, w))
    for r in page.rects:
        x0, x1 = float(r["x0"]), float(r["x1"])
        y0, y1 = H - float(r["bottom"]), H - float(r["top"])
        wdt, hgt = x1 - x0, y1 - y0
        if hgt < THIN_RECT and wdt >= hgt:
            stats["rects_thin"] += 1
            raw.append(Seg("h", (y0 + y1) / 2, x0, x1, hgt))
        elif wdt < THIN_RECT:
            stats["rects_thin"] += 1
            raw.append(Seg("v", (x0 + x1) / 2, y0, y1, wdt))
        else:
            stats["rects_box"] += 1
            w = float(r.get("linewidth") or 0)
            raw += [Seg("h", y0, x0, x1, w), Seg("h", y1, x0, x1, w),
                    Seg("v", x0, y0, y1, w), Seg("v", x1, y0, y1, w)]
    return merge_segments(raw), stats


def merge_segments(segs: list[Seg]) -> list[Seg]:
    out: list[Seg] = []
    for o in ("h", "v"):
        group = sorted((s for s in segs if s.o == o), key=lambda s: (round(s.c, 1), s.a))
        cur: Seg | None = None
        for s in group:
            if cur and abs(s.c - cur.c) <= MERGE_TOL and s.a <= cur.b + MERGE_GAP:
                cur.b = max(cur.b, s.b)
                cur.w = max(cur.w, s.w)
            else:
                if cur:
                    out.append(cur)
                cur = Seg(o, s.c, s.a, s.b, s.w)
        if cur:
            out.append(cur)
    return [s for s in out if s.length > 0.5]


def _chars_from_page(page) -> list[dict]:
    chars = []
    for ch in page.chars:
        if not ch["text"].strip():
            continue
        m = ch.get("matrix") or (0, 0, 0, 0, ch["x0"], float(page.height) - ch["bottom"])
        chars.append({"t": ch["text"], "x": round(float(m[4]), 3), "y": round(float(m[5]), 3),
                      "size": round(float(ch["size"]), 3), "font": ch.get("fontname", "")})
    return chars


def extract(pdf_path: str, page_no: int = 1) -> dict:
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_no - 1]
        segs, stats = _segments_from_page(page)
        return {
            "source": os.path.basename(pdf_path), "page": page_no,
            "page_size": [round(float(page.width), 3), round(float(page.height), 3)],
            "stats": stats,
            "lines": [[s.o, round(s.c, 3), round(s.a, 3), round(s.b, 3), round(s.w, 3)] for s in segs],
            "chars": _chars_from_page(page),
        }


def filter_chars_outside_fields(chars: list[dict], fields: list[dict]) -> tuple[list[dict], int]:
    """欄の枠の中にある文字は「記入」とみなして除く（顧客情報を定義に持ち込まない）。"""
    rects = [f["rect"] for f in fields if f.get("rect")]
    kept, dropped = [], 0
    for ch in chars:
        if any(r[0] - 0.5 <= ch["x"] <= r[2] + 0.5 and r[1] - 0.5 <= ch["y"] <= r[3] + 0.5 for r in rects):
            dropped += 1
        else:
            kept.append(ch)
    return kept, dropped


# ---------------------------------------------------------------- generate
_ttf_registered: dict[str, str] = {}


def _font(path: str) -> str:
    if path not in _ttf_registered:
        name = "F" + str(len(_ttf_registered))
        pdfmetrics.registerFont(TTFont(name, path))
        _ttf_registered[path] = name
    return _ttf_registered[path]


def circled_number(value: str) -> int | None:
    """丸数字 1 字（①〜⑳・㉑〜㉟・㊱〜㊿）を数にする。それ以外は None"""
    if not isinstance(value, str) or len(value) != 1:
        return None
    o = ord(value)
    for start, first, last in ((0x2460, 1, 20), (0x3251, 21, 35), (0x32B1, 36, 50)):
        if start <= o <= start + last - first:
            return first + o - start
    return None


def count_value(field: dict, value: str) -> int | None:
    """記号欄に記入された個数（不良個数など）。個数でなければ None。
    allowed_count.form: "digits"（既定。例：判定欄の「3」）／"circled"（丸数字。例：消火器具点検票の種別欄の「③」）"""
    ac = field.get("allowed_count")
    if not ac or value in (None, ""):
        return None
    if ac.get("form") == "circled":
        n = circled_number(str(value))
    else:
        # isdigit() は ③ なども真になるので半角数字だけを数として読む（③ を判定欄に入れると例外になっていた）
        n = int(value) if re.fullmatch(r"[0-9]+", str(value)) else None
    if n is None or not (ac.get("min", 1) <= n <= ac.get("max", 9999)):
        return None
    return n


def is_count(field: dict, value: str) -> bool:
    """記号欄で個数の記入を許すか（例：消火器具点検票の判定「不良の場合は不良個数を記入」）。"""
    return count_value(field, value) is not None


JUDGE_CLASS = {"○": "合格", "×": "不良", "／": "該当なし", "△": "要確認"}


# ---------------------------------------------------------------- 台帳（点検者台帳。バトン 3(b)、2026-12-16）
# 台帳は個人情報（氏名・住所・資格の番号）を含むので、リポジトリに入れない。試験には架空の台帳だけを使う。
LEDGER_QUALS = {
    **{q: ("issue_date", "issue_no", "governor", "course_ym") for q in ("g_tokurui", "g_o6", "g_o7")},
    **{f"g_k{i}": ("class", "issue_date", "issue_no", "governor", "course_ym") for i in range(1, 6)},
    **{q: ("issue_date", "issue_no", "expiry") for q in ("k_tokushu", "k_d1", "k_d2")},
}
LEDGER_PERSON_KEYS = ("id", "name", "address", "company", "tel", "note", "active", "qualifications")
PLACEHOLDER = re.compile(r"\{([a-z_]+(?:\.[a-z0-9_]+)*)\}")


def validate_ledger(ledger: dict) -> list[str]:
    """点検者台帳の形を確かめる。知らない項目・重複した氏名があれば止める（推測で読まない）。"""
    errs = []
    if ledger.get("ledger") != "inspectors":
        errs.append("ledger が inspectors でない")
    names, ids = set(), set()
    for i, p in enumerate(ledger.get("inspectors") or []):
        who = p.get("id") or f"{i + 1}人目"
        for k in p:
            if k not in LEDGER_PERSON_KEYS and not k.startswith("$"):
                errs.append(f"{who}: 知らない項目 {k}")
        if not p.get("id") or not p.get("name"):
            errs.append(f"{who}: id と name は必須")
        if p.get("id") in ids:
            errs.append(f"id の重複: {p.get('id')}")
        if p.get("name") in names:
            errs.append(f"氏名の重複: {p.get('name')}（氏名で選ぶため、同姓同名は区別の書き方を決める必要がある）")
        ids.add(p.get("id")); names.add(p.get("name"))
        for q, attrs in (p.get("qualifications") or {}).items():
            if q not in LEDGER_QUALS:
                errs.append(f"{who}: 知らない資格 {q}")
                continue
            for a in attrs:
                if a not in LEDGER_QUALS[q]:
                    errs.append(f"{who}: {q} の知らない項目 {a}")
    for k in (ledger.get("company") or {}):
        if k not in ("name", "tel", "address"):
            errs.append(f"company: 知らない項目 {k}")
    return errs


def _ledger_path(obj, path: str):
    for k in path.split("."):
        if not isinstance(obj, dict) or k not in obj:
            return None
        obj = obj[k]
    return obj


def ledger_template(template: str, ctx: dict) -> str:
    """{company.name} などを台帳の値で埋める。1つでも空なら全体を空にする（「TEL 」だけ残すなどの半端を書かない）"""
    out, ok = template, True
    for path in PLACEHOLDER.findall(template):
        v = _ledger_path(ctx, path)
        if v in (None, ""):
            ok = False
            break
        out = out.replace("{" + path + "}", str(v))
    return out if ok else ""


def apply_ledgers(defn: dict, data: dict, ledgers: dict | None) -> tuple[dict, dict, dict]:
    """台帳を定義と値に当てる。
    - `allowed_from: "inspectors.name"` の欄：選べる値＝台帳の在籍者（active が false でない人）の氏名。台帳が無ければ空（値は保留になる）
    - `from_ledger`（雛形）の欄：値が空なら台帳から入れる。`ledger_key` の欄で選んだ点検者の記録を {inspector.…} で参照する。
      値が渡されていて台帳と違えば、渡された値を使い、違いを記録する
    戻り値: (定義の写し, 値の写し, 記録 {filled, differs, ledger})"""
    import copy as _copy
    d2, v2 = _copy.deepcopy(defn), dict(data)
    led = (ledgers or {}).get("inspectors")
    info = {"ledger": bool(led), "filled": [], "differs": []}
    people = [p for p in ((led or {}).get("inspectors") or []) if p.get("active", True) is not False]
    by_name = {p["name"]: p for p in people}
    for f in d2["fields"]:
        if f.get("allowed_from") == "inspectors.name":
            f["allowed"] = [p["name"] for p in people]
    if not led:
        return d2, v2, info
    for f in d2["fields"]:
        tpl = f.get("from_ledger")
        if not tpl:
            continue
        ctx = {"company": led.get("company") or {}}
        if f.get("ledger_key"):
            rec = by_name.get(str(data.get(f["ledger_key"], "") or ""))
            if rec is None:
                continue
            ctx["inspector"] = rec
        v = ledger_template(tpl, ctx)
        cur = data.get(f["id"], "")
        cur = "" if cur is None else cur
        if v and cur in ("", None):
            v2[f["id"]] = v
            info["filled"].append(f["id"])
        elif v and str(cur) != v:
            info["differs"].append(f["id"])
    return d2, v2, info


def computed_values(defn: dict, values: dict) -> tuple[dict, list]:
    """自動集計の欄（ルール sum_of）の値と、集計できない理由（バトン 3(a)、2026-12-16）。

    合計＝各行の欄のうち、数（半角数字だけ）が入ったものの和。全部空欄なら合計も空欄（0 と書かない）。
    数でない値の行があれば、合計は空欄にしてその行に理由を付ける（推測で数えない）。
    合計の欄に値が渡されて計算と違えば、合計の欄に理由を付ける（描くのは計算した値。完了・共有には進めない）。
    """
    out, issues = {}, []
    for r in defn.get("rules", []):
        if r.get("kind") != "sum_of":
            continue
        nums, bad = [], []
        for x in r["of"]:
            v = values.get(x, "")
            v = "" if v is None else str(v)
            if v == "":
                continue
            if re.fullmatch(r"[0-9]+", v):
                nums.append(int(v))
            else:
                bad.append(x)
        given = values.get(r["field"], "")
        given = "" if given is None else str(given)
        if bad:
            out[r["field"]] = ""
            for x in bad:
                issues.append({"rule": r.get("id"), "field": x, "reason": f"{r['reason']}：数でない値があるため合計できない（{values.get(x)!s}）"})
            continue
        total = str(sum(nums)) if nums else ""
        out[r["field"]] = total
        if given and given != total:
            issues.append({"rule": r.get("id"), "field": r["field"],
                           "reason": f"{r['reason']}：渡された合計 {given} が各行の合計 {total or '空欄'} と違う"})
    return out, issues


def evaluate_rules(defn: dict, values: dict) -> dict:
    """連動ルールの評価と判定の集計（機能側。UI は結果と理由を表示するだけ：議題1 Q2 の合意）。

    判定の分類：○＝合格、×・不良個数＝不良、／＝該当なし、△＝要確認、
    空欄で未確認の印がある＝未確認、空欄＝未入力。未確認・未入力・要確認は合格に数えない。
    """
    issues, unconfirmed = [], set()
    fields = {f["id"]: f for f in defn["fields"]}
    issues += computed_values(defn, values)[1]
    for r in defn.get("rules", []):
        k = r["kind"]
        if k == "sum_of":
            continue   # computed_values で評価済み
        if k == "required_if":
            v = values.get(r["if"]["field"], "")
            hit = v in r["if"].get("in", []) or (r["if"].get("count") and is_count(fields[r["if"]["field"]], v))
            if hit and not values.get(r["then"], ""):
                issues.append({"rule": r.get("id"), "field": r["then"], "reason": r["reason"]})
        elif k == "unconfirmed_if":
            if r["contains"] in values.get(r["marker_field"], ""):
                unconfirmed.add(r["field"])
                if values.get(r["field"], ""):
                    issues.append({"rule": r.get("id"), "field": r["field"],
                                   "reason": r.get("conflict_reason", "未確認なのに判定が入っている")})
        elif k == "sum_equals":
            # 判定欄の不良個数＝種別欄の不良本数の合計（消火器具点検票。2026-11-13 ユーザー確認のルール）
            jf, jv = fields[r["field"]], values.get(r["field"], "")
            parts = [(x, count_value(fields[x], values.get(x, ""))) for x in r["of"]]
            total = sum(n for _, n in parts if n)
            jn = count_value(jf, jv)
            # 合計が判定の個数と違う、または種別に不良があるのに判定が個数でない（○・／・空欄）
            if (jn is not None and jn != total) or (jn is None and total > 0):
                issues.append({"rule": r.get("id"), "field": r["field"],
                               "reason": f"{r['reason']}（判定 {jv or '空欄'}、種別の合計 {total}）"})
        else:
            issues.append({"rule": r.get("id"), "field": None, "reason": f"未知のルール種別 {k!r}（評価できないため停止）"})
    counts = {c: 0 for c in ("合格", "不良", "該当なし", "要確認", "未確認", "未入力")}
    for f in defn["fields"]:
        if not f.get("judgment"):
            continue
        v = values.get(f["id"], "")
        if f["id"] in unconfirmed and not v:
            counts["未確認"] += 1
        elif not v:
            counts["未入力"] += 1
        elif is_count(f, v):
            counts["不良"] += 1
        else:
            counts[JUDGE_CLASS.get(v, "要確認")] += 1
    return {"rule_issues": issues, "judgments": counts}


# ---------------------------------------------------------------- field helpers
# 定義のキーが null でも落ちないよう、既定値の取り出しはここに集める（capacity null の TypeError の根本対応）
def fsize(f: dict) -> float:
    return f.get("font_size") or 9


def fpad(f: dict) -> float:
    v = f.get("padding")
    return 1.5 if v is None else v


def fcap(f: dict) -> dict:
    return {k: v for k, v in (f.get("capacity") or {}).items() if v is not None}


def flead(f: dict) -> float:
    """行送り（pt）。原本の行間を line_height で持てる（設備リストなど）。既定は字の大きさ×1.25"""
    return f.get("line_height") or fsize(f) * 1.25


def is_multiline(f: dict, rect: list | None = None) -> bool:
    """max_lines があればそれに従う。無ければ値を書く範囲の高さで決める（2行が入る高さなら複数行の欄）。
    rect: 値を書く範囲（欄内の見出しの下など）。省略時は欄の矩形"""
    ml = fcap(f).get("max_lines")
    if ml:
        return ml > 1
    r = rect or f.get("rect")
    return bool(r) and (r[3] - r[1]) >= fsize(f) + flead(f)


# ---------------------------------------------------------------- in-field labels（欄内の印字文字）
# 欄の矩形の中に固定文字（年・月・日、社名、第・号、良・不良 …）がある欄は、値を描く場所を
# 固定文字の座標から割り出す。種類は4つ（定義の layout で明示もできる）:
#   plain   … 欄内に固定文字が無い。矩形全体に描く
#   slots   … 固定文字の間に値を差し込む（点検年月日「（値）年（値）月（値）日」、「第（値）号」、「（値）Ｖ」）
#   below   … 上段に見出し、下段に値の2段構造（社名・TEL・住所・氏名）
#   options … 印字された選択肢に○を付す（良・不良、甲・乙種、機器点検・総合点検 …）
SEPARATORS = set("・()（）、,/／")
DATE_LABELS = {"年": "year", "月": "month", "日": "day"}
SLOT_PAD = 0.5   # 印字の間の値の余白（印字からは 0.5pt 離して区切るので、合わせて 1pt 空く）


def _char_w(ch: dict) -> float:
    o = ord(ch["t"])
    half = o < 0x2E80 or 0xFF61 <= o <= 0xFF9F
    return ch["size"] * (0.5 if half else 1.0)


def chars_in_rect(defn: dict, f: dict) -> list[dict]:
    x0, y0, x1, y1 = f["rect"]
    return [c for c in defn.get("chars", []) if x0 - 0.5 <= c["x"] < x1 - 0.01 and y0 - 0.5 <= c["y"] < y1]


def _lines_of(chars: list[dict]) -> list[list[dict]]:
    """固定文字を行（ベースライン）ごとにまとめる。上の行から"""
    rows: list[list[dict]] = []
    for c in sorted(chars, key=lambda c: (-c["y"], c["x"])):
        if rows and abs(rows[-1][0]["y"] - c["y"]) <= 1.0:
            rows[-1].append(c)
        else:
            rows.append([c])
    return [sorted(r, key=lambda c: c["x"]) for r in rows]


def _groups(row: list[dict]) -> list[list[dict]]:
    """1行の固定文字を、字間の空きで語（ラベルのまとまり）に分ける"""
    out: list[list[dict]] = []
    for c in row:
        if out:
            p = out[-1][-1]
            if c["x"] - (p["x"] + _char_w(p)) <= 0.3 * c["size"]:
                out[-1].append(c)
                continue
        out.append([c])
    return out


def _option_tokens(chars: list[dict]) -> list[dict]:
    """印字された選択肢の語。区切り（・ 括弧）か字間の空きで切る。行末が区切りでなければ次の行へ続く"""
    tokens, cur, prev = [], [], None
    for row in _lines_of(chars):
        for c in row:
            gap = prev is not None and abs(prev["y"] - c["y"]) <= 1.0 and c["x"] - (prev["x"] + _char_w(prev)) > 0.3 * c["size"]
            if c["t"] in SEPARATORS or gap:
                if cur:
                    tokens.append(cur)
                cur = []
            if c["t"] not in SEPARATORS:
                cur.append(c)
            prev = c
    if cur:
        tokens.append(cur)
    return [{"text": "".join(c["t"] for c in t), "chars": t} for t in tokens]


def _match_options(tokens: list[dict], value: str) -> list[dict] | None:
    """値（「・」区切りで複数可）を印字された語に対応付ける。完全一致を優先し、無ければ前方一致が1つだけの語"""
    hit = []
    for v in [s for s in value.replace("、", "・").split("・") if s.strip()]:
        v = v.strip().strip("（）()")
        exact = [t for t in tokens if t["text"] == v]
        pref = [t for t in tokens if t["text"].startswith(v)]
        if len(exact) == 1:
            hit.append(exact[0])
        elif not exact and len(pref) == 1:
            hit.append(pref[0])
        else:
            return None
    return hit or None


# ---------------------------------------------------------------- 記号の図形（バトン 3(c)、2026-12-16）
# 原本の判定「○」はベクタの円、「／」は斜線（results/shokaki・jihokai の report.md）。D7 の「記号は楕円・斜線をベクターで描く」。
# 定義の symbol_marks に形を書いた型だけ、記号欄の ○・／・× を文字でなく図形で描く。値（/V）は文字のまま。
# 大きさは欄の短い辺に対する割合で持つ（欄ごとに大きさが違うため）。原本からの測り方は marks_measure。
MARK_KINDS = {"circle": ("size", "line_width"), "slash": ("inset", "line_width"), "cross": ("inset", "line_width")}


def mark_shapes(spec: dict, rect: list) -> list:
    """形の指定 1つを、ページ座標の図形にする。["E", cx, cy, rx, ry, 線幅] か ["L", x0, y0, x1, y1, 線幅]"""
    x0, y0, x1, y1 = rect
    m = min(x1 - x0, y1 - y0)
    lw = spec["line_width"]
    r3 = lambda v: round(v, 3)
    if spec["kind"] == "circle":
        rad = spec["size"] * m / 2
        return [["E", r3((x0 + x1) / 2), r3((y0 + y1) / 2), r3(rad), r3(rad), lw]]
    i = spec["inset"] * m
    out = [["L", r3(x0 + i), r3(y0 + i), r3(x1 - i), r3(y1 - i), lw]]   # ／ は左下から右上
    if spec["kind"] == "cross":
        out.append(["L", r3(x0 + i), r3(y1 - i), r3(x1 - i), r3(y0 + i), lw])
    return out


def symbol_marks_of(defn: dict) -> dict | None:
    """座標確定の symbol_marks だけを使う（暫定なら文字で描く）"""
    sm = defn.get("symbol_marks")
    return sm["marks"] if sm and sm.get("coord_status") == "確定" else None


def field_layout(defn: dict, f: dict) -> dict:
    """欄の描画のしかた。{"kind", ...}。記号欄で symbol_marks があれば plain に marks（値→図形）を足す"""
    lay = _field_layout(defn, f)
    marks = symbol_marks_of(defn)
    if marks and lay["kind"] == "plain" and f.get("input_type") == "記号" and f.get("rect") and f.get("symbol_marks") is not False:
        got = {v: mark_shapes(marks[v], f["rect"]) for v in (f.get("allowed") or []) if v in marks}
        if got:
            lay = dict(lay, marks=got)
    return lay


def _field_layout(defn: dict, f: dict) -> dict:
    """欄の描画のしかた。{"kind", ...}。slots は [{"part", "rect", "align"}]"""
    if not f.get("rect"):
        return {"kind": "plain"}
    chars = chars_in_rect(defn, f) if f.get("layout") != "plain" else []
    want = f.get("layout")
    if not chars or want == "plain":
        return {"kind": "plain"}
    x0, y0, x1, y1 = f["rect"]
    size, pad = fsize(f), fpad(f)
    tokens = _option_tokens(chars)
    allowed = [a for a in (f.get("allowed") or [])]
    if want == "options" or (want is None and allowed and all(_match_options(tokens, a) for a in allowed)):
        return {"kind": "options", "tokens": tokens}
    rows = _lines_of(chars)
    top = max(c["y"] + c["size"] * 0.88 for c in rows[0])
    bottom = min(c["y"] - c["size"] * 0.12 for c in rows[-1])
    parts = f.get("parts")
    if not parts and f.get("input_type") == "日付" and len(rows) == 1 and all(c["t"] in DATE_LABELS for c in rows[0]):
        parts = [DATE_LABELS[c["t"]] for c in rows[0]]
    near_top = y1 - top <= 0.35 * size
    if want == "below" or (want is None and not parts and near_top and bottom - y0 >= size + 1):
        return {"kind": "below", "rect": [x0, y0, x1, round(bottom, 3)]}
    if len(rows) != 1:
        return {"kind": "plain", "warning": "欄内の固定文字が複数行で配置を決められない（layout で明示すること）"}
    base = round(statistics.median(c["y"] for c in rows[0]), 3)   # 値は印字と同じ基準線に置く
    # 日付は 年・月・日 を1字ずつのまとまりにする（「日～」のように隣の印字と続いていても切り分ける）
    groups = [[c] for c in rows[0]] if parts else _groups(rows[0])
    edges = [x0] + [e for g in groups for e in (g[0]["x"] - 0.5, g[-1]["x"] + _char_w(g[-1]) + 0.5)] + [x1]
    gaps = [(edges[2 * i], edges[2 * i + 1]) for i in range(len(groups) + 1)]  # gaps[i] は groups[i] の手前
    # 許容値の無い欄でも、印字の語が2つ以上あり、値を書く空きが無ければ「印字に○」の欄とみなす（差動・定温 …）
    if want is None and not parts and f.get("input_type") in ("文字", "選択式") and len(tokens) >= 2 \
            and max(b - a for a, b in gaps) - 2 * pad < 2 * size:
        return {"kind": "options", "tokens": tokens}
    if parts:
        labels = [g for g in groups if len(g) == 1 and g[0]["t"] in DATE_LABELS]
        if [DATE_LABELS[g[0]["t"]] for g in labels] != list(parts):
            return {"kind": "plain", "warning": f"日付のラベル {[g[0]['t'] for g in labels]} が parts {parts} と合わない"}
        slots = []
        for part, g in zip(parts, labels):
            i = groups.index(g)
            gx0, gx1 = gaps[i]
            slots.append({"part": part, "rect": [round(gx0, 3), y0, round(gx1, 3), y1], "align": "right", "pad": SLOT_PAD, "baseline": base})
        return {"kind": "slots", "slots": slots}
    i = max(range(len(gaps)), key=lambda k: gaps[k][1] - gaps[k][0])
    gx0, gx1 = gaps[i]
    if gx1 - gx0 - 2 * SLOT_PAD < size:
        return {"kind": "plain", "warning": "欄内の固定文字の間に値を書く余地が無い"}
    align = "right" if i < len(groups) and i == 0 else ("center" if 0 < i < len(groups) else "left")
    return {"kind": "slots", "slots": [{"part": None, "rect": [round(gx0, 3), y0, round(gx1, 3), y1], "align": align, "pad": SLOT_PAD, "baseline": base}]}


def split_parts(value, parts: list[str]) -> list[str] | None:
    """日付の値を部分に分ける。dict（{"year":..}）か文字列（2026年11月13日 / R8.11.13 / 2026-11-13）"""
    import re
    if isinstance(value, dict):
        return [str(value.get(p, "")) for p in parts]
    s = str(value).strip()
    bits = [b for b in re.split(r"[年月日/／.．\-－\s]+", s) if b]
    return bits if len(bits) == len(parts) else None


def check_value(field: dict, value: str, ef=None, rect: list | None = None, pad: float | None = None,
                size_check: bool = True) -> list[str]:
    """値が欄の容量・許容値に収まるか。収まらない場合は理由を返す（黙って縮小しない）。
    rect: 実際に値を描く範囲（欄内ラベルを避けた範囲）。省略時は欄の矩形。"""
    issues = []
    if value in (None, ""):
        return issues
    t = field["input_type"]
    allowed = field.get("allowed")
    if value in (field.get("allowed_pending") or []):
        return [f"判定保留: 表示値が暫定のため選べない（原本の書き方を確認）: {value!r}"]
    if field.get("allowed_from") and not allowed:
        return [f"判定保留: 選べる値の台帳（{field['allowed_from']}）が無いため確かめられない: {value!r}"]
    if t in ("記号", "選択式") and allowed and value not in allowed and not is_count(field, value):
        issues.append(f"許容値外: {value!r} not in {allowed}"
                      + (f" かつ個数 {field['allowed_count']} でもない" if field.get("allowed_count") else ""))
    cap = fcap(field)
    lines = str(value).split("\n")
    if cap.get("max_lines") and len(lines) > cap["max_lines"]:
        issues.append(f"行数超過: {len(lines)} > {cap['max_lines']}")
    if len(lines) > 1 and not is_multiline(field, rect):
        issues.append(f"1行の欄に改行を含む値（{len(lines)}行）")
    if cap.get("max_chars_per_line"):
        over = [len(l) for l in lines if len(l) > cap["max_chars_per_line"]]
        if over:
            issues.append(f"1行の文字数超過: {max(over)} > {cap['max_chars_per_line']}")
    if ef and any(c in ef.missing for c in value):
        issues.append(f"フォントに無い字: {sorted(set(c for c in value if c in ef.missing))}")
    # 実寸でも確かめる（欄幅 − 余白 にフォントサイズで収まるか）
    r = rect or field.get("rect")
    if r and t != "記号" and size_check:
        size = fsize(field)
        avail = r[2] - r[0] - 2 * (fpad(field) if pad is None else pad)
        widest = max((ef.width(l, size) if ef else pdfmetrics.stringWidth(l, FIELD_FONT, size)) for l in lines)
        need_h = flead(field) * (len(lines) - 1) + size
        if need_h > r[3] - r[1] + 0.01:
            issues.append(f"欄の高さ超過: {need_h:.1f}pt > {r[3] - r[1]:.1f}pt")
        if widest > avail + 0.01:
            issues.append(f"欄幅超過: {widest:.1f}pt > {avail:.1f}pt (size {size:g})")
    return issues


def _draw_static(defn: dict, out_path: str, ttf: str, flat_values: dict | None = None):
    """罫線と固定文字を描く。flat_values を渡すと記入値を文字として焼き込む（試験用の擬似原本）。"""
    W, H = defn["page_size"]
    c = canvas.Canvas(out_path, pagesize=(W, H))
    fname = _font(ttf)
    style = defn.get("line_style", "stroke")
    for o, cc, a, b, w in defn["lines"]:
        if style == "thin_rect":  # Print To PDF 風: 線を細い塗り矩形で描く
            w = max(w, 0.1)
            if o == "h":
                c.rect(a, cc - w / 2, b - a, w, stroke=0, fill=1)
            else:
                c.rect(cc - w / 2, a, w, b - a, stroke=0, fill=1)
        else:
            c.setLineWidth(w or 0.5)
            c.setLineCap(2)  # 角まで描く（端点の欠けを防ぐ）
            if o == "h":
                c.line(a - (w or 0.5) / 2 * 0, cc, b, cc)
            else:
                c.line(cc, a, cc, b)
    for ch in defn.get("chars", []):
        c.setFont(fname, ch["size"])
        c.drawString(ch["x"], ch["y"], ch["t"])
    if flat_values:
        for f in defn["fields"]:
            v = flat_values.get(f["id"])
            if v and f.get("rect"):
                size = fsize(f)
                c.setFont(fname, size)
                c.drawString(f["rect"][0] + fpad(f), f["rect"][1] + (f["rect"][3] - f["rect"][1] - size) / 2 + 1, str(v))
    c.showPage()
    c.save()


class EmbeddedFont:
    """欄の外観ストリーム用の埋め込みフォント（使う字だけの部分埋め込み、Identity-H）。

    外観（/AP）はこのフォントで描くので、閲覧ソフトにフォントが無くても値が表示される。
    利用者が後から欄を編集するときは /DA の標準 CID フォント名（非埋め込み）が使われる。
    """

    def __init__(self, writer: PdfWriter, ttf_path: str, text: str):
        from fontTools.ttLib import TTFont as FTFont
        from fontTools import subset
        import io
        self.font = FTFont(ttf_path)
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        chars = sorted((set(text) | {" "}) - {"\n", "\r"})   # 改行は字ではない（複数行の値が落ちていた原因）
        missing = [c for c in chars if ord(c) not in self.cmap]
        self.missing = missing
        opts = subset.Options(); opts.retain_gids = True; opts.notdef_outline = True
        opts.name_IDs = ["*"]; opts.drop_tables += ["GSUB", "GPOS", "GDEF"]
        sub = subset.Subsetter(opts); sub.populate(unicodes=[ord(c) for c in chars if ord(c) in self.cmap])
        f2 = FTFont(ttf_path); sub.subset(f2); buf = io.BytesIO(); f2.save(buf)
        hmtx = self.font["hmtx"]
        self.gid = {c: self.font.getGlyphID(self.cmap[ord(c)]) for c in chars if ord(c) in self.cmap}
        self.adv = {c: hmtx[self.cmap[ord(c)]][0] * 1000 / self.upm for c in self.gid}
        ff = StreamObject(); ff.set_data(buf.getvalue()); ff[NameObject("/Length1")] = NumberObject(len(buf.getvalue()))
        head, hhea = self.font["head"], self.font["hhea"]
        self.ascent, self.descent = hhea.ascent / self.upm, hhea.descent / self.upm  # 字の高さの範囲（em 比）
        sc = lambda v: NumberObject(int(round(v * 1000 / self.upm)))
        base = "/YEGOAA+" + self.font["name"].getDebugName(6)
        desc = DictionaryObject({
            NameObject("/Type"): NameObject("/FontDescriptor"), NameObject("/FontName"): NameObject(base),
            NameObject("/Flags"): NumberObject(4),
            NameObject("/FontBBox"): ArrayObject([sc(head.xMin), sc(head.yMin), sc(head.xMax), sc(head.yMax)]),
            NameObject("/ItalicAngle"): NumberObject(0), NameObject("/Ascent"): sc(hhea.ascent),
            NameObject("/Descent"): sc(hhea.descent), NameObject("/CapHeight"): sc(hhea.ascent),
            NameObject("/StemV"): NumberObject(80), NameObject("/FontFile2"): writer._add_object(ff),
        })
        w = ArrayObject()
        for c, g in sorted(self.gid.items(), key=lambda kv: kv[1]):
            w += [NumberObject(g), ArrayObject([NumberObject(int(round(self.adv[c])))])]
        cid = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/CIDFontType2"),
            NameObject("/BaseFont"): NameObject(base),
            NameObject("/CIDSystemInfo"): DictionaryObject({
                NameObject("/Registry"): TextStringObject("Adobe"), NameObject("/Ordering"): TextStringObject("Identity"),
                NameObject("/Supplement"): NumberObject(0)}),
            NameObject("/FontDescriptor"): writer._add_object(desc), NameObject("/CIDToGIDMap"): NameObject("/Identity"),
            NameObject("/DW"): NumberObject(1000), NameObject("/W"): w,
        })
        bf = "\n".join(f"<{g:04X}> <{c.encode('utf-16-be').hex().upper()}>" for c, g in self.gid.items())
        cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CIDSystemInfo << /Registry (Adobe) "
                "/Ordering (UCS) /Supplement 0 >> def /CMapName /Adobe-Identity-UCS def /CMapType 2 def "
                "1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                f"{len(self.gid)} beginbfchar\n{bf}\nendbfchar\nendcmap CMapName currentdict /CMap defineresource pop end end")
        tu = StreamObject(); tu.set_data(cmap.encode("ascii"))
        self.ref = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type0"),
            NameObject("/BaseFont"): NameObject(base), NameObject("/Encoding"): NameObject("/Identity-H"),
            NameObject("/DescendantFonts"): ArrayObject([writer._add_object(cid)]),
            NameObject("/ToUnicode"): writer._add_object(tu),
        }))

    def width(self, s: str, size: float) -> float:
        return sum(self.adv.get(c, 1000) for c in s) * size / 1000

    def hex(self, s: str) -> str:
        return "".join(f"{self.gid.get(c, 0):04X}" for c in s)


def _ellipse_ops(cx: float, cy: float, rx: float, ry: float) -> list[str]:
    k = 0.5523
    return [f"{cx + rx:.3f} {cy:.3f} m",
            f"{cx + rx:.3f} {cy + k * ry:.3f} {cx + k * rx:.3f} {cy + ry:.3f} {cx:.3f} {cy + ry:.3f} c",
            f"{cx - k * rx:.3f} {cy + ry:.3f} {cx - rx:.3f} {cy + k * ry:.3f} {cx - rx:.3f} {cy:.3f} c",
            f"{cx - rx:.3f} {cy - k * ry:.3f} {cx - k * rx:.3f} {cy - ry:.3f} {cx:.3f} {cy - ry:.3f} c",
            f"{cx + k * rx:.3f} {cy - ry:.3f} {cx + rx:.3f} {cy - k * ry:.3f} {cx + rx:.3f} {cy:.3f} c", "S"]


def option_ellipses(tokens: list[dict]) -> list[tuple]:
    """選んだ語（印字）を囲む楕円（ページ座標の中心・半径）。語が行をまたぐときは行ごとに1つ"""
    out = []
    for t in tokens:
        for row in _lines_of(t["chars"]):
            a, b = row[0], row[-1]
            # 長体（字送りが字の大きさより狭い印字）では、語の中の字送りを最後の字の幅とみなす
            steps = [q["x"] - p["x"] for p, q in zip(row, row[1:])]
            wb = min([_char_w(b)] + ([statistics.median(steps)] if steps else []))
            bx0, bx1 = a["x"], b["x"] + wb
            by0 = min(c["y"] - c["size"] * 0.12 for c in row)
            by1 = max(c["y"] + c["size"] * 0.88 for c in row)
            out.append(((bx0 + bx1) / 2, (by0 + by1) / 2, (bx1 - bx0) / 2 + 1.5, (by1 - by0) / 2 + 1.5))
    return out


def _appearance(writer: PdfWriter, field: dict, value: str, ef: "EmbeddedFont", boxes: list | None = None,
                rect: list | None = None, align: str | None = None, ellipses: list | None = None,
                pad: float | None = None, baseline: float | None = None) -> StreamObject:
    """欄の外観を作る。boxes を渡すと、描いた文字の範囲（ページ座標の矩形、1行に1つ）を追記する。
    設備リンクの領域＝設備名の文字本体の範囲（議題2 追記8）に使う。
    rect: ウィジェットの矩形（欄内ラベルを避けた範囲）。ellipses: 文字の代わりに描く○（ページ座標）。"""
    x0, y0, x1, y1 = rect or field["rect"]
    w, h = x1 - x0, y1 - y0
    size = fsize(field)
    pad = fpad(field) if pad is None else pad
    ops = ["/Tx BMC", "q"]
    if ellipses:
        ops += ["0 G", "0.6 w"]
        for e in ellipses:
            if e[0] == "E":     # 記号の円（線幅は形の指定から）
                ops += [f"{e[5]:g} w"] + _ellipse_ops(e[1] - x0, e[2] - y0, e[3], e[4])
            elif e[0] == "L":   # 記号の斜線
                ops += [f"{e[5]:g} w", f"{e[1] - x0:.3f} {e[2] - y0:.3f} m", f"{e[3] - x0:.3f} {e[4] - y0:.3f} l", "S"]
            else:               # 印字の選択肢を囲む楕円
                cx, cy, rx, ry = e
                ops += _ellipse_ops(cx - x0, cy - y0, rx, ry)
        value = ""
    lines = value.split("\n") if value else []
    lead = flead(field)
    # 複数行の欄は上詰め（中央寄せだと大きな欄で値が浮く）。valign で明示もできる
    valign = field.get("valign") or ("top" if is_multiline(field, rect) else "middle")
    align = align or field.get("align") or ("center" if field["input_type"] == "記号" else "left")
    block = lead * (len(lines) - 1) + size
    for i, line in enumerate(lines):
        tw = ef.width(line, size)
        tx = {"left": pad, "center": (w - tw) / 2, "right": w - pad - tw}[align]
        if baseline is not None and len(lines) == 1:
            ty = baseline - y0
        elif valign == "top":
            ty = h - pad - size * 0.88 - i * lead
        else:
            ty = (h + block) / 2 - size - i * lead + size * 0.12
        ops += ["BT", f"/FE {size:g} Tf", "0 g", f"{tx:.3f} {ty:.3f} Td", f"<{ef.hex(line)}> Tj", "ET"]
        if boxes is not None and line.strip():
            lead_sp = len(line) - len(line.lstrip(" 　"))   # 前後の空白は文字本体に含めない
            trail = line.rstrip(" 　")
            bx0 = x0 + tx + ef.width(line[:lead_sp], size)
            bx1 = x0 + tx + ef.width(trail, size)
            by0 = max(y0, y0 + ty + ef.descent * size)
            by1 = min(y1, y0 + ty + ef.ascent * size)
            boxes.append([round(max(x0, bx0), 3), round(by0, 3), round(min(x1, bx1), 3), round(by1, 3)])
    ops += ["Q", "EMC"]
    st = StreamObject()
    st.set_data("\n".join(ops).encode("latin-1"))
    st.update({
        NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
        NameObject("/BBox"): ArrayObject([FloatObject(0), FloatObject(0), FloatObject(w), FloatObject(h)]),
        NameObject("/Resources"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/FE"): ef.ref})}),
    })
    return writer._add_object(st)


def plan_field(f: dict, lay: dict, value: str, raw_value, ef, name: str) -> tuple[list, list]:
    """欄1つの値を、描く単位（specs）と入れられない理由（issues）にする。generate とアプリ向けの試験ベクトルで共用。
    specs: [(欄名, 矩形, 値, 揃え, ○, スロット)]。issues があれば呼び出し側は値を入れない"""
    # 描くもの: (欄名, 矩形, 値, 揃え, ○, スロット)
    specs, issues = [], []
    if lay["kind"] == "options":
        hit = None
        if value:
            issues = check_value(f, value, ef, size_check=False)   # 印字に○を付けるので、字の幅は確かめない
            hit = _match_options(lay["tokens"], value)
            if hit is None and not issues:
                issues.append(f"印字された選択肢に無い値: {value!r}（印字: {[t['text'] for t in lay['tokens']]}）")
        specs.append((name, f["rect"], value, None, option_ellipses(hit) if hit else None, None))
    elif lay["kind"] == "slots" and lay["slots"][0]["part"]:
        parts = [s["part"] for s in lay["slots"]]
        pv = [""] * len(parts)
        if value:
            pv = split_parts(raw_value, parts)
            if pv is None:
                issues.append(f"日付を {parts} に分けられない: {value!r}")
                pv = [""] * len(parts)
        for s, v in zip(lay["slots"], pv):
            issues += [f"{s['part']}: {i}" for i in check_value(f, v, ef, rect=s["rect"], pad=s["pad"])]
            specs.append((f"{name}.{s['part']}", s["rect"], v, s["align"], None, s))
    elif lay["kind"] in ("slots", "below"):
        r = lay["slots"][0]["rect"] if lay["kind"] == "slots" else lay["rect"]
        al = lay["slots"][0]["align"] if lay["kind"] == "slots" else None
        sp = lay["slots"][0] if lay["kind"] == "slots" else None
        issues = check_value(f, value, ef, rect=r, pad=sp and sp["pad"])
        specs.append((name, r, value, al, None, sp))
    else:
        issues = check_value(f, value, ef)
        shapes = (lay.get("marks") or {}).get(value)   # 記号を図形で描く型（symbol_marks）
        specs.append((name, f["rect"], value, None, shapes, None))
    return specs, issues


def _cid_font(writer: PdfWriter):
    """編集時用（/DA）の日本語 CID フォント。非埋め込み・UniJIS-UCS2-H。閲覧ソフトが代替フォントで描く。"""
    desc = DictionaryObject({
        NameObject("/Type"): NameObject("/FontDescriptor"), NameObject("/FontName"): NameObject("/" + FIELD_FONT),
        NameObject("/Flags"): NumberObject(4),
        NameObject("/FontBBox"): ArrayObject([NumberObject(v) for v in (-92, -250, 1010, 922)]),
        NameObject("/ItalicAngle"): NumberObject(0), NameObject("/Ascent"): NumberObject(752),
        NameObject("/Descent"): NumberObject(-221), NameObject("/CapHeight"): NumberObject(737),
        NameObject("/StemV"): NumberObject(114),
    })
    cid = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/CIDFontType0"),
        NameObject("/BaseFont"): NameObject("/" + FIELD_FONT),
        NameObject("/CIDSystemInfo"): DictionaryObject({
            NameObject("/Registry"): TextStringObject("Adobe"), NameObject("/Ordering"): TextStringObject("Japan1"),
            NameObject("/Supplement"): NumberObject(2)}),
        NameObject("/FontDescriptor"): writer._add_object(desc), NameObject("/DW"): NumberObject(1000),
    })
    return writer._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type0"),
        NameObject("/BaseFont"): NameObject("/" + FIELD_FONT), NameObject("/Encoding"): NameObject("/UniJIS-UCS2-H"),
        NameObject("/DescendantFonts"): ArrayObject([writer._add_object(cid)]),
    }))


def generate(defn: dict, data: dict, out_path: str, ttf: str = DEFAULT_TTF, log: list | None = None,
             field_prefix: str = "", ledgers: dict | None = None) -> dict:
    """field_prefix: パッケージに組み込むとき欄名の重なりを避ける接頭辞（例 "s02."）。
    ledgers: 台帳 {"inspectors": {...}}。点検者名の選べる値と、台帳から入れる欄に使う（apply_ledgers）"""
    log = log if log is not None else []
    defn, data, ledger_info = apply_ledgers(defn, {k: v for k, v in data.items() if not str(k).startswith("$")}, ledgers)
    pdfmetrics.registerFont(UnicodeCIDFont(FIELD_FONT))
    tmp = out_path + ".static.pdf"
    _draw_static(defn, tmp, ttf)
    writer = PdfWriter(clone_from=PdfReader(tmp))
    os.remove(tmp)
    page = writer.pages[0]
    font_ref = _cid_font(writer)
    values = {}
    raw = {}
    for f in defn["fields"]:
        v = data.get(f["id"], "")
        raw[f["id"]] = v
        if isinstance(v, dict) and f.get("parts"):
            v = "".join(str(v.get(p, "")) + {"year": "年", "month": "月", "day": "日"}.get(p, "") for p in f["parts"])
        values[f["id"]] = "" if v is None else str(v)
    given = dict(values)   # ルールの評価は渡された値で行う（合計の食い違いを見つけるため）
    for k, v in computed_values(defn, values)[0].items():   # 自動集計の欄は計算した値を描く
        values[k] = raw[k] = v
    ef = EmbeddedFont(writer, ttf, "".join(values.values()))
    annots = ArrayObject()
    fields = ArrayObject()
    report = {"fields_created": 0, "fields_skipped": [], "value_issues": [], "holds": [], "text_boxes": {}, "text_lines": {},
              "layouts": {}, "layout_warnings": [], "ledger": ledger_info,
              "symbol_marks": {"status": (defn.get("symbol_marks") or {}).get("coord_status", "なし（文字で描く）"), "drawn": 0}}

    def make_widget(f, name, rect, value, align=None, ellipses=None, boxes=None, pad=None):
        """pad: 印字の間に置く値のスロット（余白と基準線）。None なら欄の既定"""
        t = f["input_type"]
        flags = 0
        if f.get("lock"):
            flags |= 1  # ReadOnly は定義で lock: true を明示した欄だけ（要件：各欄が編集可能。2026-11-13 通し確認）
        if is_multiline(f, rect):
            flags |= 1 << 12  # Multiline（値を書く範囲の高さで決める）
        widget = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/T"): TextStringObject(name), NameObject("/TU"): TextStringObject(f.get("label", "")),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in rect]),
            NameObject("/F"): NumberObject(4), NameObject("/P"): page.indirect_reference,
            NameObject("/DA"): TextStringObject(f"/FJ {fsize(f):g} Tf 0 g"),
            NameObject("/V"): TextStringObject(value),
            NameObject("/MK"): DictionaryObject(),
        })
        if align in ("center", "right"):
            widget[NameObject("/Q")] = NumberObject(1 if align == "center" else 2)
        if t in ("記号", "選択式") and not name.endswith(tuple("." + p for p in (f.get("parts") or []))):
            widget[NameObject("/FT")] = NameObject("/Ch")
            flags |= 1 << 17  # Combo
            if f.get("allowed_count"):
                flags |= 1 << 18  # Edit：選択肢に加えて個数を打ち込める
            widget[NameObject("/Opt")] = ArrayObject([TextStringObject(o) for o in [""] + list(f.get("allowed", []))])
        else:
            widget[NameObject("/FT")] = NameObject("/Tx")
            if fcap(f).get("max_chars") and not ellipses:
                widget[NameObject("/MaxLen")] = NumberObject(fcap(f)["max_chars"])
        widget[NameObject("/Ff")] = NumberObject(flags)
        widget[NameObject("/AP")] = DictionaryObject({NameObject("/N"): _appearance(
            writer, f, value, ef, boxes, rect=rect, align=align, ellipses=ellipses,
            pad=pad and pad["pad"], baseline=pad and pad["baseline"])})
        ref = writer._add_object(widget)
        annots.append(ref)
        fields.append(ref)

    for f in defn["fields"]:
        if f.get("input_type") not in INPUT_TYPES:
            report["fields_skipped"].append({"id": f["id"], "reason": f"未知の入力形式 {f.get('input_type')!r}"})
            continue
        if f.get("coord_status") != "確定" or not f.get("rect"):
            report["fields_skipped"].append({"id": f["id"], "reason": "座標未確定のためフィールドを作らない（編集禁止）"})
            continue
        value = values[f["id"]]
        name = field_prefix + f["id"]
        lay = field_layout(defn, f)
        report["layouts"][f["id"]] = lay["kind"]
        if lay.get("warning"):
            report["layout_warnings"].append({"id": f["id"], "warning": lay["warning"]})
        specs, issues = plan_field(f, lay, value, raw[f["id"]], ef, name)
        if issues and issues[0].startswith("判定保留"):
            report["holds"].append({"id": f["id"], "reason": issues[0]})
        elif issues:
            report["value_issues"].append({"id": f["id"], "value_len": len(value), "issues": issues})
        if issues:
            # 暫定の値・入りきらない／許容外の値は入れない（黙って縮小しない。保留は完了・共有に進めない：議題2 追記6）
            specs = [(n, r, "", al, None, sp) for n, r, _v, al, _e, sp in specs]
        for n, r, v, al, el, sp in specs:
            if el and isinstance(el[0][0], str):
                report["symbol_marks"]["drawn"] += 1
            boxes = [] if lay["kind"] == "plain" else None
            make_widget(f, n, r, v, al, el, boxes, sp)
            if boxes:
                report["text_boxes"][f["id"]] = boxes
                # 箱と同じ順の行の文字（前後の空白を除く）。設備リストの行ごとのリンクで、行の設備名を引くのに使う
                report["text_lines"][f["id"]] = [ln.strip() for ln in v.split("\n") if ln.strip()]
        report["fields_created"] += 1
    # 内部リンク（同一 PDF 内のページへ）。パッケージ組み立て時に使う
    for ln in defn.get("links", []):
        if ln.get("target_page") is None or ln["target_page"] >= len(writer.pages):
            report.setdefault("links_skipped", []).append(ln.get("id"))
            continue
        annots.append(writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in ln["rect"]]),
            NameObject("/Border"): ArrayObject([NumberObject(0)] * 3),
            NameObject("/Dest"): ArrayObject([writer.pages[ln["target_page"]].indirect_reference, NameObject("/Fit")]),
        })))
    page[NameObject("/Annots")] = annots
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(DictionaryObject({
        NameObject("/Fields"): fields,
        NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/FJ"): font_ref, NameObject("/FE"): ef.ref})}),
        NameObject("/DA"): TextStringObject("/FJ 9 Tf 0 g"),
        NameObject("/NeedAppearances"): BooleanObject(False),
    }))
    writer.add_metadata({"/Title": defn.get("title", ""), "/Subject": f"form={defn.get('form_id')} version={defn.get('version')} lineage={defn.get('lineage')}"})
    with open(out_path, "wb") as fh:
        writer.write(fh)
    ev = evaluate_rules(defn, given)
    report.update(ev)
    # 完了・共有に進めるか：保留・ルール違反・入れられなかった値・作れなかった欄が無いこと（未確認は件数を示し、合格に数えない）
    report["finalizable"] = not (report["holds"] or ev["rule_issues"] or report["value_issues"] or report["fields_skipped"])
    report["appearance_font"] = {"embedded_subset": str(ef.ref.get_object()["/BaseFont"]), "missing_glyphs": ef.missing,
                                 "edit_font_DA": FIELD_FONT + "（非埋め込み）"}
    log.append(report)
    return report


# ---------------------------------------------------------------- measure
def _match_segments(orig: list[Seg], gen: list[Seg]):
    rows, used = [], set()
    for i, s in enumerate(orig):
        best, bj = None, None
        for j, g in enumerate(gen):
            if g.o != s.o or abs(g.c - s.c) > SEARCH_R:
                continue
            ov = min(s.b, g.b) - max(s.a, g.a)
            if ov < 0.5 * min(s.length, g.length):
                continue
            score = abs(g.c - s.c) + 0.1 * (abs(g.a - s.a) + abs(g.b - s.b))
            if best is None or score < best:
                best, bj = score, j
        if bj is None:
            rows.append({"kind": "line", "id": f"{s.o}{i}", "o": s.o, "c": round(s.c, 3), "a": round(s.a, 3), "b": round(s.b, 3),
                         "status": "原本にあり再生成に無い"})
            continue
        g = gen[bj]
        used.add(bj)
        rows.append({"kind": "line", "id": f"{s.o}{i}", "o": s.o, "c": round(s.c, 3), "a": round(s.a, 3), "b": round(s.b, 3),
                     "status": "対応あり", "d_pos": round(g.c - s.c, 4), "d_start": round(g.a - s.a, 4),
                     "d_end": round(g.b - s.b, 4), "d_width": round(g.w - s.w, 4)})
    for j, g in enumerate(gen):
        if j not in used:
            rows.append({"kind": "line", "id": f"gen-{g.o}{j}", "o": g.o, "c": round(g.c, 3), "a": round(g.a, 3), "b": round(g.b, 3),
                         "status": "再生成にあり原本に無い"})
    return rows


def _match_chars(orig: list[dict], gen: list[dict]):
    rows, used = [], set()
    for i, ch in enumerate(orig):
        best, bj = None, None
        for j, g in enumerate(gen):
            if j in used or g["t"] != ch["t"]:
                continue
            d = math.hypot(g["x"] - ch["x"], g["y"] - ch["y"])
            if d <= CHAR_R and (best is None or d < best):
                best, bj = d, j
        if bj is None:
            rows.append({"kind": "char", "id": f"c{i}", "text": ch["t"], "x": ch["x"], "y": ch["y"], "status": "原本にあり再生成に無い"})
            continue
        used.add(bj)
        g = gen[bj]
        rows.append({"kind": "char", "id": f"c{i}", "text": ch["t"], "x": ch["x"], "y": ch["y"], "status": "対応あり",
                     "d_x": round(g["x"] - ch["x"], 4), "d_y": round(g["y"] - ch["y"], 4), "d_size": round(g["size"] - ch["size"], 4)})
    for j, g in enumerate(gen):
        if j not in used:
            rows.append({"kind": "char", "id": f"gen-c{j}", "text": g["t"], "x": g["x"], "y": g["y"], "status": "再生成にあり原本に無い"})
    return rows


def _field_rows(gen_pdf: str, orig_segs: list[Seg], defn: dict | None):
    rows = []
    reader = PdfReader(gen_pdf)
    page = reader.pages[0]
    want = {f["id"]: f for f in (defn or {}).get("fields", [])}
    for a in page.get("/Annots", []) or []:
        a = a.get_object()
        if a.get("/Subtype") != "/Widget":
            continue
        fid = str(a.get("/T"))
        x0, y0, x1, y1 = [float(v) for v in a["/Rect"]]
        inner = (x0 + 0.3, y0 + 0.3, x1 - 0.3, y1 - 0.3)
        hits = []
        for s in orig_segs:
            if s.o == "h" and inner[1] < s.c < inner[3] and min(s.b, inner[2]) - max(s.a, inner[0]) > 0:
                hits.append(f"h@{s.c:.2f}")
            if s.o == "v" and inner[0] < s.c < inner[2] and min(s.b, inner[3]) - max(s.a, inner[1]) > 0:
                hits.append(f"v@{s.c:.2f}")
        row = {"kind": "field", "id": fid, "x": round(x0, 3), "y": round(y0, 3), "status": "罫線干渉" if hits else "枠内",
               "crossing": " ".join(hits)}
        if fid in want and want[fid].get("rect"):
            r = want[fid]["rect"]
            row["d_rect_max"] = round(max(abs(p - q) for p, q in zip((x0, y0, x1, y1), r)), 4)
        rows.append(row)
    return rows


def _summ(vals):
    vals = [abs(v) for v in vals]
    if not vals:
        return {"n": 0}
    vals.sort()
    p95 = vals[min(len(vals) - 1, int(math.ceil(0.95 * len(vals))) - 1)]
    return {"n": len(vals), "max_pt": round(vals[-1], 4), "p95_pt": round(p95, 4), "mean_pt": round(statistics.fmean(vals), 4),
            "max_mm": round(vals[-1] * MM, 4)}


def measure(orig_pdf: str, gen_pdf: str, defn: dict | None = None, orig_page: int = 1, csv_path: str | None = None) -> dict:
    o, g = extract(orig_pdf, orig_page), extract(gen_pdf, 1)
    oseg = [Seg(*l) for l in o["lines"]]
    gseg = [Seg(*l) for l in g["lines"]]
    ochars = o["chars"]
    dropped = 0
    if defn:  # 原本側の記入文字（欄の中）は比較から除く
        ochars, dropped = filter_chars_outside_fields(ochars, defn["fields"])
    line_rows = _match_segments(oseg, gseg)
    char_rows = _match_chars(ochars, g["chars"])
    field_rows = _field_rows(gen_pdf, oseg, defn)
    ok_l = [r for r in line_rows if r["status"] == "対応あり"]
    ok_c = [r for r in char_rows if r["status"] == "対応あり"]
    summary = {
        "page_size": {"orig": o["page_size"], "gen": g["page_size"],
                      "d_max_pt": round(max(abs(a - b) for a, b in zip(o["page_size"], g["page_size"])), 4)},
        "lines": {"orig": len(oseg), "gen": len(gseg), "matched": len(ok_l),
                  "missing_in_gen": sum(r["status"] == "原本にあり再生成に無い" for r in line_rows),
                  "extra_in_gen": sum(r["status"] == "再生成にあり原本に無い" for r in line_rows),
                  "pos": _summ([r["d_pos"] for r in ok_l]),
                  "ends": _summ([r["d_start"] for r in ok_l] + [r["d_end"] for r in ok_l]),
                  "width": _summ([r["d_width"] for r in ok_l])},
        "chars": {"orig_fixed": len(ochars), "orig_in_fields_excluded": dropped, "gen": len(g["chars"]), "matched": len(ok_c),
                  "missing_in_gen": sum(r["status"] == "原本にあり再生成に無い" for r in char_rows),
                  "extra_in_gen": sum(r["status"] == "再生成にあり原本に無い" for r in char_rows),
                  "x": _summ([r["d_x"] for r in ok_c]), "y": _summ([r["d_y"] for r in ok_c]),
                  "size": _summ([r["d_size"] for r in ok_c])},
        "fields": {"n": len(field_rows), "interfering": sum(r["status"] == "罫線干渉" for r in field_rows),
                   "rect_vs_definition": _summ([r["d_rect_max"] for r in field_rows if "d_rect_max" in r])},
        "extract_stats": {"orig": o["stats"], "gen": g["stats"]},
    }
    if csv_path:
        keys = ["kind", "id", "status", "o", "c", "a", "b", "text", "x", "y", "d_pos", "d_start", "d_end", "d_width",
                "d_x", "d_y", "d_size", "d_rect_max", "crossing"]
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            for r in line_rows + char_rows + field_rows:
                w.writerow(r)
    return summary


# ---------------------------------------------------------------- definition helpers
def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def marks_measure(pdf_path: str, defn: dict, page: int = 1) -> dict:
    """原本の記号欄に描かれた円・斜線を測り、symbol_marks の案を出す（原本はローカルで渡す。リポジトリには入れない）。
    欄ごとの明細（rows）と、中央値による案（proposal、coord_status は暫定。人が確かめてから確定にする）を返す"""
    with pdfplumber.open(pdf_path) as pdf:
        pg = pdf.pages[page - 1]
        H = float(pg.height)
        curves, diags = list(pg.curves), [l for l in pg.lines if abs(l["x1"] - l["x0"]) > 1 and abs(l["bottom"] - l["top"]) > 1]
    rows = []
    for f in defn["fields"]:
        if f.get("input_type") != "記号" or not f.get("rect"):
            continue
        x0, y0, x1, y1 = f["rect"]
        m = min(x1 - x0, y1 - y0)
        inside = lambda o: x0 - 1 <= (o["x0"] + o["x1"]) / 2 <= x1 + 1 and y0 - 1 <= H - (o["top"] + o["bottom"]) / 2 <= y1 + 1
        for c in curves:
            if inside(c):
                d = ((c["x1"] - c["x0"]) + (c["bottom"] - c["top"])) / 2
                rows.append({"field": f["id"], "kind": "circle", "size": round(d / m, 4), "d_pt": round(d, 3),
                             "dx": round((c["x0"] + c["x1"]) / 2 - (x0 + x1) / 2, 3),
                             "dy": round(H - (c["top"] + c["bottom"]) / 2 - (y0 + y1) / 2, 3),
                             "line_width": round(float(c.get("linewidth") or 0), 3)})
        ls = [l for l in diags if inside(l)]
        for l in ls:
            ins = min(l["x0"] - x0, x1 - l["x1"], (H - l["bottom"]) - y0, y1 - (H - l["top"]))
            pts = l.get("pts") or [(l["x0"], l["top"]), (l["x1"], l["bottom"])]
            rising = (pts[-1][0] - pts[0][0]) * ((H - pts[-1][1]) - (H - pts[0][1])) > 0
            rows.append({"field": f["id"], "kind": "slash" if rising else "backslash", "inset": round(max(ins, 0) / m, 4),
                         "line_width": round(float(l.get("linewidth") or 0), 3), "n_in_field": len(ls)})
    prop = {}
    circ = [r for r in rows if r["kind"] == "circle"]
    sl = [r for r in rows if r["kind"] == "slash" and r["n_in_field"] == 1]
    if circ:
        prop["○"] = {"kind": "circle", "size": round(statistics.median(r["size"] for r in circ), 3),
                     "line_width": round(statistics.median(r["line_width"] for r in circ), 3)}
    if sl:
        prop["／"] = {"kind": "slash", "inset": round(statistics.median(r["inset"] for r in sl), 3),
                     "line_width": round(statistics.median(r["line_width"] for r in sl), 3)}
    spread = {k: (round(min(r[k2] for r in rr), 4), round(max(r[k2] for r in rr), 4))
              for k, rr, k2 in (("○ size", circ, "size"), ("／ inset", sl, "inset")) if rr}
    return {"rows": rows, "spread": spread,
            "proposal": {"coord_status": "暫定", "source": f"marks_measure（{len(circ)} 円・{len(sl)} 斜線の中央値）", "marks": prop}}


def validate_definition(defn: dict) -> list[str]:
    errs = []
    for k in ("form_id", "version", "lineage", "page_size", "lines", "fields"):
        if k not in defn:
            errs.append(f"必須キーが無い: {k}")
    ids = set()
    for f in defn.get("fields", []):
        if f["id"] in ids:
            errs.append(f"欄 ID の重複: {f['id']}")
        ids.add(f["id"])
        if f.get("input_type") not in INPUT_TYPES:
            errs.append(f"{f['id']}: 入力形式が6種に無い {f.get('input_type')!r}")
        if f.get("coord_status") == "確定" and not f.get("rect"):
            errs.append(f"{f['id']}: 確定なのに rect が無い")
        if f.get("input_type") in ("記号", "選択式") and not f.get("allowed") and not f.get("allowed_from"):
            errs.append(f"{f['id']}: 許容値 allowed が無い（台帳から選ぶなら allowed_from）")
        if f.get("allowed_from") and f["allowed_from"] != "inspectors.name":
            errs.append(f"{f['id']}: 知らない台帳の参照 {f['allowed_from']!r}")
        for path in PLACEHOLDER.findall(f.get("from_ledger") or ""):
            if path.split(".")[0] not in ("company", "inspector"):
                errs.append(f"{f['id']}: from_ledger の知らない参照 {path}")
            if path.startswith("inspector.") and not f.get("ledger_key"):
                errs.append(f"{f['id']}: inspector を参照するのに ledger_key が無い")
    sm = defn.get("symbol_marks")
    if sm is not None:
        if sm.get("coord_status") not in ("確定", "暫定"):
            errs.append("symbol_marks: coord_status は 確定 か 暫定")
        for v, spec in (sm.get("marks") or {}).items():
            need = MARK_KINDS.get(spec.get("kind"))
            if not need:
                errs.append(f"symbol_marks {v}: 知らない形 {spec.get('kind')!r}")
                continue
            for k in need:
                if not isinstance(spec.get(k), (int, float)):
                    errs.append(f"symbol_marks {v}: {k} が数でない")
            if spec.get("kind") == "circle" and not 0 < spec.get("size", 0) <= 1.2:
                errs.append(f"symbol_marks {v}: size は欄の短い辺に対する割合（0〜1.2）")
            if spec.get("kind") in ("slash", "cross") and not 0 <= spec.get("inset", -1) < 0.5:
                errs.append(f"symbol_marks {v}: inset は欄の短い辺に対する割合（0〜0.5）")
    for f in defn.get("fields", []):
        if f.get("ledger_key") and f["ledger_key"] not in ids:
            errs.append(f"{f['id']}: ledger_key の欄 {f['ledger_key']} が無い")
    for r in defn.get("rules", []):
        refs = [r.get("then"), r.get("field"), r.get("marker_field"), (r.get("if") or {}).get("field")] + list(r.get("of") or [])
        for ref in refs:
            if ref and ref not in ids:
                errs.append(f"ルール {r.get('id')}: 存在しない欄 {ref}")
        if r.get("kind") not in ("required_if", "unconfirmed_if", "sum_equals", "sum_of"):
            errs.append(f"ルール {r.get('id')}: 未知の種別 {r.get('kind')!r}")
        if not r.get("reason"):
            errs.append(f"ルール {r.get('id')}: 理由の文言 reason が無い（UI は JSON の文言を表示する）")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract"); e.add_argument("pdf"); e.add_argument("--page", type=int, default=1)
    e.add_argument("--fields-from", help="帳票定義。欄の中の文字（記入）を除いて出力する"); e.add_argument("-o")
    g = sub.add_parser("generate"); g.add_argument("definition"); g.add_argument("data"); g.add_argument("-o", required=True)
    m = sub.add_parser("measure"); m.add_argument("orig"); m.add_argument("gen"); m.add_argument("--definition")
    m.add_argument("--page", type=int, default=1); m.add_argument("--csv"); m.add_argument("-o")
    v = sub.add_parser("validate"); v.add_argument("definition")
    mk = sub.add_parser("marks", help="原本の記号欄の円・斜線を測り symbol_marks の案を出す")
    mk.add_argument("pdf"); mk.add_argument("--definition", required=True); mk.add_argument("--page", type=int, default=1); mk.add_argument("-o")
    sub.add_parser("selftest").add_argument("--outdir", default="results/formkit-selftest")
    a = ap.parse_args(argv)
    if a.cmd == "extract":
        res = extract(a.pdf, a.page)
        if a.fields_from:
            res["chars"], res["chars_in_fields_dropped"] = filter_chars_outside_fields(res["chars"], load(a.fields_from)["fields"])
        txt = json.dumps(res, ensure_ascii=False, indent=1)
        open(a.o, "w", encoding="utf-8").write(txt) if a.o else print(txt)
    elif a.cmd == "generate":
        print(json.dumps(generate(load(a.definition), load(a.data), a.o), ensure_ascii=False, indent=1))
    elif a.cmd == "measure":
        s = measure(a.orig, a.gen, load(a.definition) if a.definition else None, a.page, a.csv)
        txt = json.dumps(s, ensure_ascii=False, indent=1)
        open(a.o, "w", encoding="utf-8").write(txt) if a.o else print(txt)
    elif a.cmd == "marks":
        txt = json.dumps(marks_measure(a.pdf, load(a.definition), a.page), ensure_ascii=False, indent=1)
        open(a.o, "w", encoding="utf-8").write(txt) if a.o else print(txt)
    elif a.cmd == "validate":
        errs = validate_definition(load(a.definition))
        print("\n".join(errs) or "OK")
        sys.exit(1 if errs else 0)
    elif a.cmd == "selftest":
        from selftest import run
        sys.exit(run(a.outdir))


if __name__ == "__main__":
    main()
