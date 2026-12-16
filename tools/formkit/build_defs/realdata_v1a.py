#!/usr/bin/env python3
"""バトン 1(a)（formkit の実データ対応）に伴う定義の版上げ。前の版から機械的に作る。

- SHOKAKI-KANRI v0.2 → v0.3：列ごとの字の大きさ（原本の実測値。results/package-test/report.md §5 問題2）
    メーカー 8.7pt、製造番号 6.87pt、それ以外の行の列 9.69pt（名称欄は変えない）
- KOKUJI-01-2 v0.2 → v0.3：器種別集計表の欄（バトン 1(c)。下の kokuji_01_2_summary）
- KOKUJI-01-1 v0.2 → v0.3、KOKUJI-01-2 v0.3 → v0.4：種別欄・判定欄の記入ルール（バトン 1(f)。kokuji_01_kind_judge）
- BEKKI-1 v0.4 → v0.5：設備リスト（equipment_rows）の行間 11pt・縦中央寄せ
    （v0.4 の note の実測「ブロックを縦中央に置く、行間 ≒11pt」。≒ のため精密値は次の実測で確認）

座標・罫線・固定文字は変えない（もちの実測値をそのまま引き継ぐ）。
"""
import copy
import json
import os
import re

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
DEFS = os.path.join(REPO, "forms", "definitions")
DATE = "2026-12-16"


def load(rel):
    with open(os.path.join(DEFS, rel), encoding="utf-8") as fh:
        return json.load(fh)


def save(rel, d):
    with open(os.path.join(DEFS, rel), "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def kanri():
    d = copy.deepcopy(load("shokaki/SHOKAKI-KANRI.v0.2.json"))
    sizes = {"maker": 8.7, "serial": 6.87}
    for f in d["fields"]:
        m = re.match(r"^r\d+_(.+)$", f["id"])
        if not m:
            continue
        f["font_size"] = sizes.get(m.group(1), 9.69)
    d["version"] = "0.3"
    d["changelog"].append({"version": "0.3", "date": DATE, "change": (
        "列ごとの字の大きさを原本の実測値に（通し確認 results/package-test/report.md §5 問題2：一律 10.08pt で"
        "メーカー・製造番号の値が欄幅超過で落ちていた）。メーカー 8.7pt・製造番号 6.87pt・それ以外の行の列 9.69pt。"
        "座標は v0.2 のまま")})
    save("shokaki/SHOKAKI-KANRI.v0.3.json", d)


def bekki1():
    d = copy.deepcopy(load("yoshiki1/BEKKI-1.v0.4.json"))
    f = next(f for f in d["fields"] if f["id"] == "equipment_rows")
    f["line_height"] = 11.0
    f["valign"] = "middle"
    d["version"] = "0.5"
    d["changelog"].append({"version": "0.5", "date": DATE, "change": (
        "設備リスト（equipment_rows）に行間 line_height=11pt と縦中央寄せ valign=middle を設定（v0.4 の note の実測："
        "原本はブロックを欄の縦中央に置き行間 ≒11pt）。報告日（report_date）は欄内の 年・月・日 の印字から"
        "formkit が値の位置を割り出す（定義の変更なし）。座標は v0.4 のまま")})
    save("yoshiki1/BEKKI-1.v0.5.json", d)


# ---------------------------------------------------------------- バトン 1(c)
def kokuji_01_2_summary():
    """KOKUJI-01-2 v0.2 → v0.3：器種別集計表（測定機器表の下、データ6行×6列）の欄を追加。

    欄の矩形は実測済みの罫線（v0.2、座標源・ホールドアウトとも 0.0pt）のマス目そのもの:
    列の縦線 x = 36.48 / 118.92 / 201.72 / 284.52 / 366.96 / 449.76 / 532.92（6列×82.8pt）、
    行の横線 y = 258.24 / 239.88 / 221.52 / 202.8 / 184.44 / 166.08 / 147.0（上から6行）。
    """
    d = copy.deepcopy(load("shokaki/KOKUJI-01-2.v0.2.json"))
    xs = sorted({l[1] for l in d["lines"] if l[0] == "v" and l[2] < 150 and l[3] > 270})
    ys = sorted({l[1] for l in d["lines"] if l[0] == "h" and 140 < l[1] < 260}, reverse=True)
    assert len(xs) == 7 and len(ys) == 7, (xs, ys)
    cols = [("name", "器種名", "文字"), ("installed", "設置数", "数値"), ("inspected", "点検数", "数値"),
            ("passed", "合格数", "数値"), ("repair", "要修理数", "数値"), ("disposed", "廃棄数", "数値")]
    note = ("実測済みの罫線（v0.2）のマス目から矩形を求めた（2026-12-16、Claude Code）。記入の位置・字の大きさは"
            "再試験（バトン 1(b)）で原本と照合する。原本ではデータ行に「＜外観点検＞」「＜機能点検＞」の見出し行も混ざる")
    for r in range(6):
        y1, y0 = ys[r], ys[r + 1]
        for c, (key, label, itype) in enumerate(cols):
            f = {"coord_status": "確定", "rect": [xs[c], y0, xs[c + 1], y1],
                 "id": f"sum{r + 1}_{key}", "label": f"器種別集計表 {r + 1}行目 {label}",
                 "input_type": itype, "layer": "L3",
                 "source": "点検結果から集計（自動化はバトン 3(a)。未確認・不良は合格数に含めない）" if c else "点検ごとに入力",
                 "font_size": 10.08, "capacity": {"max_lines": 1}, "note": note}
            if itype == "数値":
                f["align"] = "right"
            d["fields"].append(f)
    d["version"] = "0.3"
    d["open_questions"] = [q if not q.startswith("【実測で発見（2026-11-13）】その2 の測定機器表の下に器種別集計表") else
                           "【解決（v0.3、2026-12-16）】" + q for q in d["open_questions"]]
    d["changelog"].append({"version": "0.3", "date": DATE, "change": (
        "器種別集計表の欄を追加（6行×6列＝36欄：器種名・設置数・点検数・合格数・要修理数・廃棄数）。"
        "矩形は実測済みの罫線のマス目。ほかの欄・座標は v0.2 のまま")})
    save("shokaki/KOKUJI-01-2.v0.3.json", d)


# ---------------------------------------------------------------- バトン 1(f)
CIRCLED_NOTE = ("2026-11-13 ユーザー確認のルール：種別欄（A〜F）は、良好なら ○、該当なしは ／、不良があれば"
                "その種別の不良本数を丸数字（①②…）で記入。判定欄は、良好なら ○、該当なしは ／、不良があれば種別を"
                "通じた不良の総数を数字で記入。× はどちらにも使わない（様式の備考3）。本数は物件の設置本数まで変わるため"
                "固定の選択肢でなく記入（コンボの直接入力）で受ける")


def kokuji_01_kind_judge(rel_in: str, rel_out: str, version: str):
    """KOKUJI-01-1 / 01-2：種別欄に丸数字の不良本数を許し、判定＝種別の合計をルールにする。"""
    d = copy.deepcopy(load(rel_in))
    ids = [f["id"] for f in d["fields"]]
    for f in d["fields"]:
        if "_kind_" in f["id"]:
            f["allowed"] = ["○", "／"]
            f["allowed_count"] = {"min": 1, "max": 50, "form": "circled"}
            f["note"] = (f.get("note", "") + " " + CIRCLED_NOTE).strip()
        elif f["id"].endswith("_judge") and f.get("judgment"):
            f["allowed"] = ["○", "／"]
            f["allowed_count"] = {"min": 1, "max": 999}
            f["note"] = (f.get("note", "") + " " + CIRCLED_NOTE).strip()
            row = f["id"][: -len("_judge")]
            kinds = [i for i in ids if i.startswith(row + "_kind_")]
            if kinds:
                d["rules"].append({"id": f"{row}-judge-sum", "kind": "sum_equals", "field": f["id"], "of": kinds,
                                   "reason": "判定欄の不良個数は、種別欄の不良本数（丸数字）の合計と一致させる"})
    d["version"] = version
    d["changelog"].append({"version": version, "date": DATE, "change": (
        "種別欄・判定欄の記入ルールを反映（バトン 1(f)、2026-11-13 ユーザー確認）：種別欄は ○・／ に加えて"
        "丸数字の不良本数（①〜㊿）を記入できる。判定欄は ○・／・不良の総数（数字）。判定＝種別の合計をルール"
        "（sum_equals）にした。× は使わない。座標は前版のまま")})
    save(rel_out, d)


if __name__ == "__main__":
    kanri()
    bekki1()
    kokuji_01_2_summary()
    kokuji_01_kind_judge("shokaki/KOKUJI-01-1.v0.2.json", "shokaki/KOKUJI-01-1.v0.3.json", "0.3")
    kokuji_01_kind_judge("shokaki/KOKUJI-01-2.v0.3.json", "shokaki/KOKUJI-01-2.v0.4.json", "0.4")
    print("wrote SHOKAKI-KANRI.v0.3, BEKKI-1.v0.5, KOKUJI-01-2.v0.3, KOKUJI-01-1.v0.3, KOKUJI-01-2.v0.4")
