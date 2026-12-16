#!/usr/bin/env python3
"""バトン 3(b)（点検者台帳）に伴う定義の版上げ。前の版から機械的に作る。

- 点検者名の欄：仮置きの allowed（「台帳は未作成」の文言）をやめ、`allowed_from: "inspectors.name"`（台帳の在籍者の氏名）にする。
  台帳が無いときは値を確かめられないので保留（安全停止）
- 台帳から入れる欄に `from_ledger`（雛形）を付ける。台帳にあれば空欄に入れ、渡された値と違えば記録する
  - BEKKI-3 v0.2 → v0.3：点検者1・2 の住所・社名・電話・備考・資格（消防設備士・点検資格者）の全欄。`ledger_key` は各ブロックの氏名欄
  - KOKUJI-01-1 v0.3 → v0.4、KOKUJI-11-1 v0.2 → v0.3：所属会社（自社情報）の欄
座標・罫線・固定文字は変えない。台帳の形は docs/forms/inspector-ledger.md。
"""
import copy
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from realdata_v1a import DATE, load, save  # noqa: E402

PERSON = {"inspector_address": "address", "company": "company", "tel": "tel", "shikaku_note": "note"}


def _name_field(f):
    f["allowed"] = []
    f["allowed_from"] = "inspectors.name"
    f["note"] = "選べる値は点検者台帳の在籍者の氏名（allowed_from）。台帳が無ければ保留（バトン 3(b)、2026-12-16）"


def bekki3():
    d = copy.deepcopy(load("yoshiki3/BEKKI-3.v0.2.json"))
    n = 0
    for f in d["fields"]:
        m = re.match(r"(b\d+)_(.+)$", f["id"])
        if not m:
            continue
        blk, rest = m.groups()
        if rest == "inspector_name":
            _name_field(f)
            continue
        if rest in PERSON:
            tpl = "{inspector.%s}" % PERSON[rest]
        else:
            q = re.match(r"((?:g|k)_[a-z0-9]+)_(.+)$", rest)
            if not q:
                continue   # 設備名（物件台帳）は対象外
            tpl = "{inspector.qualifications.%s.%s}" % q.groups()
        f["from_ledger"] = tpl
        f["ledger_key"] = f"{blk}_inspector_name"
        n += 1
    d["version"] = "0.3"
    d["changelog"].append({"version": "0.3", "date": DATE, "change": (
        f"点検者台帳に接続（バトン 3(b)、Claude Code）：氏名は台帳の在籍者から選ぶ（allowed_from）。台帳から入れる欄 {n} 欄に from_ledger。座標は変えない")})
    save("yoshiki3/BEKKI-3.v0.3.json", d)
    return n


def kokuji(rel_in, rel_out, version, company):
    d = copy.deepcopy(load(rel_in))
    for f in d["fields"]:
        if f["id"] == "inspector_name":
            _name_field(f)
        if f["id"] in company:
            f["from_ledger"] = company[f["id"]]
    d["version"] = version
    d["changelog"].append({"version": version, "date": DATE, "change": (
        "点検者台帳に接続（バトン 3(b)、Claude Code）：点検者氏名は台帳の在籍者から選ぶ（allowed_from）。所属会社の欄は台帳の会社情報から入れる（from_ledger）。座標は変えない")})
    save(rel_out, d)


if __name__ == "__main__":
    print("BEKKI-3 v0.3: 台帳から入れる欄", bekki3())
    kokuji("shokaki/KOKUJI-01-1.v0.3.json", "shokaki/KOKUJI-01-1.v0.4.json", "0.4",
           {"company_name": "{company.name}", "company_tel": "{company.tel}", "company_address": "{company.address}"})
    kokuji("jihokai/KOKUJI-11-1.v0.2.json", "jihokai/KOKUJI-11-1.v0.3.json", "0.3",
           {"company_name_tel": "{company.name} TEL {company.tel}", "company_address": "{company.address}"})
    print("KOKUJI-01-1 v0.4・KOKUJI-11-1 v0.3")
