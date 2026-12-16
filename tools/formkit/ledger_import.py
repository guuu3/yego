"""社内の点検者名簿（CSV / Excel）から、点検者台帳（docs/forms/inspector-ledger.md の形）を作る（2026-12-16）。

    python3 tools/formkit/ledger_import.py 名簿.csv --map 対応表.json -o ~/yego-private/inspectors.json
    python3 tools/formkit/ledger_import.py --template -o 対応表.json      … 対応表のひな形を作る

- 名簿の列名と台帳の項目を「対応表」で結ぶ。名簿の形（列の並び・列名）は会社ごとに違うので、推測で読まない
  （対応表に無い列は使わず、記録に出す。対応表にあって名簿に無い列は止める）
- 出来た台帳は formkit.validate_ledger で確かめ、形が違えば書き出さない（一部だけの台帳を作らない）
- **台帳は個人情報。リポジトリの中には書き出さない**（forms/data/test/ の架空のダミーを除く）。
  出力先がリポジトリの中なら止める
- 名簿の文字コードは UTF-8（BOM 可）か Shift_JIS（cp932）。Excel（.xlsx）は openpyxl があれば読む（最初のシート、1行目が列名）

対応表（JSON）:
{
  "company": {"name": "…", "tel": "…", "address": "…"},     … 会社の欄（名簿に無いので対応表に直接書く）
  "columns": {"氏名": "name", "社員番号": "id", "在籍": "active",
              "甲種1類 交付番号": "qualifications.g_k1.issue_no", …},
  "inactive_values": ["退職", "×", "false", "0", "いいえ"]   … 在籍の列がこの値なら active: false
}
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

import formkit as fk

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEST_DIR = os.path.join(REPO, "forms", "data", "test")
SIMPLE = ("id", "name", "address", "company", "tel", "note", "active")
QUAL_LABEL = {"g_tokurui": "消防設備士 甲種 特類", **{f"g_k{i}": f"消防設備士 甲・乙種 {i}類" for i in range(1, 6)},
              "g_o6": "消防設備士 乙種 6類", "g_o7": "消防設備士 乙種 7類", "k_tokushu": "点検資格者 特種",
              "k_d1": "点検資格者 第1種", "k_d2": "点検資格者 第2種"}
ATTR_LABEL = {"class": "甲乙の別", "issue_date": "交付年月日", "issue_no": "交付番号", "governor": "交付知事",
              "course_ym": "講習受講年月", "expiry": "有効期限"}
DEFAULT_INACTIVE = ["退職", "休職", "×", "false", "0", "いいえ", "no"]


def template() -> dict:
    """対応表のひな形。列名は例（会社の名簿の列名に書き換える）"""
    cols = {"社員番号": "id", "氏名": "name", "住所": "address", "所属": "company", "電話": "tel", "在籍": "active", "備考": "note"}
    for q, attrs in fk.LEDGER_QUALS.items():
        for a in attrs:
            cols[f"{QUAL_LABEL[q]} {ATTR_LABEL[a]}"] = f"qualifications.{q}.{a}"
    return {"$comment": "列名（左）を名簿の列名に合わせて書き換え、使わない行は消す。右は台帳の項目（変えない）",
            "company": {"name": "", "tel": "", "address": ""}, "columns": cols, "inactive_values": DEFAULT_INACTIVE}


def check_map(m: dict) -> list[str]:
    errs = []
    for col, path in (m.get("columns") or {}).items():
        p = path.split(".")
        if p[0] in SIMPLE and len(p) == 1:
            continue
        if p[0] == "qualifications" and len(p) == 3 and p[1] in fk.LEDGER_QUALS and p[2] in fk.LEDGER_QUALS[p[1]]:
            continue
        errs.append(f"対応表の列「{col}」: 知らない台帳の項目 {path}")
    targets = list((m.get("columns") or {}).values())
    for t in set(targets):
        if targets.count(t) > 1:
            errs.append(f"対応表: 台帳の項目 {t} に名簿の列が2つ以上結ばれている")
    if "name" not in targets:
        errs.append("対応表: 氏名（name）の列が無い")
    return errs


def read_rows(path: str) -> list[dict]:
    if path.lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            raise SystemExit("Excel を読むには openpyxl が要る（pip install openpyxl）。CSV で保存し直しても読める")
        ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
        it = ws.iter_rows(values_only=True)
        head = [str(h).strip() if h is not None else "" for h in next(it)]
        return [{h: ("" if v is None else str(v).strip()) for h, v in zip(head, r)} for r in it]
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp932"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise SystemExit("名簿の文字コードを読めない（UTF-8 か Shift_JIS で保存する）")
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(text.splitlines())]


def convert(rows: list[dict], m: dict) -> tuple[dict, dict]:
    """名簿の行から台帳を作る。戻り値 (台帳, 記録)。記録の errors があれば台帳は使わない"""
    cols = m.get("columns") or {}
    inactive = set(m.get("inactive_values") or DEFAULT_INACTIVE)
    rep = {"rows": len(rows), "people": 0, "skipped_rows": [], "unused_columns": [], "errors": check_map(m)}
    head = set(rows[0].keys()) if rows else set()
    missing = [c for c in cols if c not in head]
    if missing:
        rep["errors"].append(f"対応表の列が名簿に無い: {missing}（列名の書き間違いか、名簿の形が違う）")
    rep["unused_columns"] = sorted(c for c in head if c and c not in cols)
    people = []
    for i, r in enumerate(rows, start=2):   # 1行目は列名
        p = {}
        for col, path in cols.items():
            v = r.get(col, "")
            if v == "":
                continue
            ks = path.split(".")
            if ks[0] == "active":
                p["active"] = v not in inactive
            elif ks[0] == "qualifications":
                p.setdefault("qualifications", {}).setdefault(ks[1], {})[ks[2]] = v
            else:
                p[ks[0]] = v
        if not p.get("name"):
            if any(v for v in r.values()):
                rep["skipped_rows"].append({"row": i, "reason": "氏名が空"})
            continue
        p.setdefault("id", f"R{i:04d}")   # 社員番号の列が無ければ名簿の行番号で振る（並べ替えると変わる）
        people.append(p)
    ledger = {"ledger": "inspectors", "company": {k: v for k, v in (m.get("company") or {}).items() if v}, "inspectors": people}
    rep["people"] = len(people)
    rep["errors"] += fk.validate_ledger(ledger)
    return ledger, rep


def inside_repo(path: str) -> bool:
    a = os.path.realpath(os.path.abspath(path))
    return (a == REPO or a.startswith(REPO + os.sep)) and not a.startswith(os.path.realpath(TEST_DIR) + os.sep)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="点検者名簿（CSV / Excel）から点検者台帳を作る")
    ap.add_argument("roster", nargs="?", help="名簿（.csv / .xlsx）")
    ap.add_argument("--map", help="対応表（JSON）")
    ap.add_argument("--template", action="store_true", help="対応表のひな形を書き出す")
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args(argv)
    if a.template:
        json.dump(template(), open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"対応表のひな形 → {a.out}")
        return 0
    if not (a.roster and a.map):
        ap.error("名簿と --map が要る")
    if inside_repo(a.out):
        print("止めました：台帳は個人情報なので、リポジトリの中には書き出さない（リポジトリの外を -o に指定する）", file=sys.stderr)
        return 2
    ledger, rep = convert(read_rows(a.roster), fk.load(a.map))
    print(json.dumps({k: v for k, v in rep.items()}, ensure_ascii=False, indent=1))
    if rep["errors"]:
        print("止めました：上の errors を直してから作り直す（一部だけの台帳は作らない）", file=sys.stderr)
        return 1
    json.dump(ledger, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{rep['people']} 人の台帳 → {a.out}（アプリの「点検者台帳」から取り込む）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
