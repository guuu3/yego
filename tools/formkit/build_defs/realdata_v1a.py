#!/usr/bin/env python3
"""バトン 1(a)（formkit の実データ対応）に伴う定義の版上げ。前の版から機械的に作る。

- SHOKAKI-KANRI v0.2 → v0.3：列ごとの字の大きさ（原本の実測値。results/package-test/report.md §5 問題2）
    メーカー 8.7pt、製造番号 6.87pt、それ以外の行の列 9.69pt（名称欄は変えない）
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


if __name__ == "__main__":
    kanri()
    bekki1()
    print("wrote SHOKAKI-KANRI.v0.3, BEKKI-1.v0.5")
