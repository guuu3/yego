#!/usr/bin/env python3
"""
原本の点検票フォルダを数える（どの設備の様式が、何ページ・何ファイル・どの生成元系統で出てくるか）。

    python3 tools/formkit/census.py <原本のフォルダ> -o <出力フォルダ>

ほかの設備へ広げる前に、測る順番（件数の多い順）と系統（配置A/B など）を知るためのもの。
もちの VM・ユーザーの PC など、原本のある場所で走らせる。

個人情報・顧客情報を出さないための決まり：
- ファイル名・フォルダ名は出さない。ファイルは連番と内容のハッシュ（先頭 10 桁）だけで表す
- ページの文字は、様式番号（「別記様式第N」）と様式名（数字を含まない短い見出し）だけを拾う。
  それ以外の行（物件名・住所・氏名・番号など）は読んでも出さない
- 出力先がこのリポジトリの中なら、明細（ページごと）は書かずに要約だけを書く
  （要約も様式名と件数だけ。リポジトリに入れてよいかは人が確かめる）
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import defaultdict

import pdfplumber
from pypdf import PdfReader

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

ZEN = str.maketrans("０１２３４５６７８９", "0123456789")
RE_FORM = re.compile(r"別記様式第([0-9]+(?:の[0-9]+)?)")
# 様式名として出してよい見出し：数字を含まない（「（その２）」だけは許す）・短い・設備や帳票の語で終わる
RE_TITLE = re.compile(r"^[^0-9０-９@＠:：/／]{2,30}?(?:（その[0-9０-９]+）)?$")
TITLE_HINT = ("点検票", "（その", "報告書", "総括表", "一覧表", "管理票", "別紙", "点検結果")


def norm(s):
    return re.sub(r"[ \u3000]+", "", s or "").translate(ZEN)


def safe_title(line):
    """見出しとして出してよい形だけ返す（数字・記号・長い行は出さない）"""
    t = norm(line)
    t_chk = re.sub(r"（その[0-9]+）", "", t)
    if not t or re.search(r"[0-9]", t_chk) or not RE_TITLE.match(t):
        return None
    return t if any(h in t for h in TITLE_HINT) else None


def page_info(text_lines):
    """ページの上のほうから様式番号と様式名を拾う"""
    form, title = None, None
    for raw in text_lines[:8]:
        t = norm(raw)
        m = RE_FORM.search(t)
        if m and not form:
            form = "別記様式第" + m.group(1)
            rest = t[m.end():]
            if rest and not title:
                title = safe_title(rest)
            continue
        if not title:
            title = safe_title(raw)
    return form, title


def producer_of(path):
    try:
        info = PdfReader(path).metadata or {}
        p = str(info.get("/Producer") or info.get("/Creator") or "")
    except Exception:
        return "（読めない）"
    # 生成元の系統だけにする（版番号・端末名などは落とす）
    p = re.sub(r"[0-9][0-9.\-_ ]*", "", p).strip()
    return p[:40] or "（記載なし）"


def inside_repo(path):
    a = os.path.abspath(path)
    return a == REPO or a.startswith(REPO + os.sep)


def census(folder):
    pdfs = []
    for root, _, files in os.walk(folder):
        for f in sorted(files):
            if f.lower().endswith(".pdf"):
                pdfs.append(os.path.join(root, f))
    pdfs.sort()
    rows, errors = [], []
    for n, path in enumerate(pdfs, 1):
        with open(path, "rb") as fh:
            h = hashlib.sha256(fh.read()).hexdigest()[:10]
        prod = producer_of(path)
        try:
            with pdfplumber.open(path) as pdf:
                for i, pg in enumerate(pdf.pages, 1):
                    lines = (pg.extract_text() or "").splitlines()
                    form, title = page_info(lines)
                    rows.append({"file_no": n, "file_hash": h, "page": i, "form": form or "", "title": title or "",
                                 "width": round(float(pg.width), 2), "height": round(float(pg.height), 2), "producer": prod})
        except Exception as e:
            errors.append({"file_no": n, "file_hash": h, "error": type(e).__name__})
    return pdfs, rows, errors


def summarize(rows, n_files, errors):
    by = defaultdict(lambda: {"pages": 0, "files": set(), "producers": defaultdict(int), "sizes": defaultdict(int)})
    for r in rows:
        k = (r["form"] or "（様式番号なし）", r["title"] or "（様式名なし）")
        b = by[k]
        b["pages"] += 1
        b["files"].add(r["file_no"])
        b["producers"][r["producer"]] += 1
        b["sizes"][f'{r["width"]}x{r["height"]}'] += 1
    items = [{"form": k[0], "title": k[1], "pages": v["pages"], "files": len(v["files"]),
              "producers": dict(v["producers"]), "sizes": dict(v["sizes"])} for k, v in by.items()]
    items.sort(key=lambda x: (-x["files"], -x["pages"], x["form"], x["title"]))
    return {"files": n_files, "pages": len(rows), "unreadable_files": len(errors), "forms": items}


def write_md(summary, path):
    out = ["# 原本の様式の数え上げ（census.py）", "",
           f'- ファイル {summary["files"]}・ページ {summary["pages"]}・読めないファイル {summary["unreadable_files"]}',
           "- ファイル名・物件名は出していない（様式番号と様式名だけ）", "",
           "| 様式番号 | 様式名 | ファイル数 | ページ数 | 生成元の系統 | 用紙（pt） |", "|---|---|---:|---:|---|---|"]
    for x in summary["forms"]:
        prods = "・".join(f"{k} {v}" for k, v in sorted(x["producers"].items(), key=lambda kv: -kv[1]))
        sizes = "・".join(f"{k} {v}" for k, v in sorted(x["sizes"].items(), key=lambda kv: -kv[1]))
        out.append(f'| {x["form"]} | {x["title"]} | {x["files"]} | {x["pages"]} | {prods} | {sizes} |')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="原本の点検票フォルダの様式を数える（個人情報は出さない）")
    ap.add_argument("folder")
    ap.add_argument("-o", "--outdir", required=True)
    a = ap.parse_args(argv)
    if inside_repo(a.folder):
        print("原本のフォルダがリポジトリの中にあります。原本はリポジトリに入れない決まりです。中止します。", file=sys.stderr)
        return 2
    pdfs, rows, errors = census(a.folder)
    os.makedirs(a.outdir, exist_ok=True)
    summary = summarize(rows, len(pdfs), errors)
    with open(os.path.join(a.outdir, "census-summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    write_md(summary, os.path.join(a.outdir, "census-summary.md"))
    if inside_repo(a.outdir):
        print("出力先がリポジトリの中なので、ページごとの明細は書きません（要約だけ）。")
    else:
        with open(os.path.join(a.outdir, "census-pages.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["file_no", "file_hash", "page", "form", "title", "width", "height", "producer"])
            w.writeheader()
            w.writerows(rows)
        if errors:
            with open(os.path.join(a.outdir, "census-errors.json"), "w", encoding="utf-8") as f:
                json.dump(errors, f, ensure_ascii=False, indent=1)
    print(f'ファイル {summary["files"]}・ページ {summary["pages"]}・様式 {len(summary["forms"])} 種 → {a.outdir}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
