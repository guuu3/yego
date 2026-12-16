#!/usr/bin/env python3
"""バトン 3(a)（合計行の自動集計）に伴う定義の版上げ。前の版から機械的に作る。

- JIHOKAI-BESSHI v0.2 → v0.3：合計行の 18 欄（感知器16種＋地区音響装置・発信機）に、新しいルール種別
  `sum_of`（その列の 13 行の和）を付ける。合計の欄は手で入れず、生成時に計算して描く。
  シートが複数になる物件では、合計は**そのシートの行の和**（原本では各シートの最終行に合計がある。
  最終シートに総合計を入れるかは未決として open_questions に残す）

座標・罫線・固定文字は変えない。
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from realdata_v1a import DATE, load, save  # noqa: E402


def besshi_totals():
    d = copy.deepcopy(load("jihokai/JIHOKAI-BESSHI.v0.2.json"))
    ids = {f["id"] for f in d["fields"]}
    rows = sorted({int(i[4:].split("_")[0]) for i in ids if i.startswith("zone")})
    totals = [f for f in d["fields"] if f["id"].startswith("total_")]
    rules = []
    for f in totals:
        col = f["id"][len("total_"):]
        of = [f"zone{n}_{col}" for n in rows]
        missing = [x for x in of if x not in ids]
        assert not missing, missing
        rules.append({"id": f"R-total-{col}", "kind": "sum_of", "field": f["id"], "of": of,
                      "reason": f"合計行の{f['label'].replace('合計 ', '').replace(' 個数', '')}は各警戒区域の個数の合計"})
        f["source"] = "自動集計（sum_of：このシートの各行の和）"
        f["note"] = ("生成時に計算して描く（バトン 3(a)、2026-12-16）。全行が空欄なら空欄。数でない値の行があれば空欄にして理由を出す。"
                     "渡された値が計算と違えば完了不可")
    d["rules"] = (d.get("rules") or []) + rules
    d["open_questions"] = [q for q in d["open_questions"] if not q.startswith("合計行は自動集計にする想定")]
    d["open_questions"].append("複数シートの物件で、最終シートの合計行に総合計（全シートの和）を入れるか、各シートの和のままか"
                               "（v0.3 は各シートの和。原本の複数シートの物件で確認が要る）")
    d["version"] = "0.3"
    d["changelog"].append({"version": "0.3", "date": DATE, "change": (
        f"合計行 {len(rules)} 欄に自動集計のルール sum_of を付けた（バトン 3(a)、Claude Code）。座標は変えない")})
    save("jihokai/JIHOKAI-BESSHI.v0.3.json", d)
    return len(rules), len(rows)


if __name__ == "__main__":
    print("JIHOKAI-BESSHI v0.3: 合計 %d 欄 × %d 行" % besshi_totals())
