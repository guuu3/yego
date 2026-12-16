"""measure の結果（要約 JSON と明細 CSV）を、人が読める1枚の報告（Markdown）にまとめる（バトン 3(d)、2026-12-16）。

    python3 tools/formkit/measure_report.py [results/ ...] -o results/measure-report.md [--csv results/measure-summary.csv]

- 入力は `formkit.py measure` が出す要約 JSON（page_size・lines・chars・fields を持つもの）と、同じ名前の明細 CSV。
  フォルダを渡すとその下を全部探す。要約と明細の対応は名前で決める（`X-summary.json`↔`X.csv`、`X.json`↔`X.csv`、
  `summary-a.json`↔`detail-a.csv`）。明細が無ければ要約だけで表を作る
- **合否は付けない**。許容誤差は未決（議題2 Q2、事業側の決定事項）。数値を並べ、大きい順に目立たせるだけ
- 原本 PDF は読まない（要約・明細は匿名化済みの結果だけ）。明細に出る文字は様式の固定文字だけ
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PT2MM = 25.4 / 72


def is_measure(d) -> bool:
    # 帳票定義も page_size・lines などを持つので、measure の要約（各区分が dict）だけを拾う
    return isinstance(d, dict) and all(isinstance(d.get(k), dict) for k in ("page_size", "lines", "chars", "fields"))


def find_summaries(paths: list[str]) -> list[tuple[str, dict]]:
    """要約 JSON を探す。selftest の baseline-summary.json のように measure を内側に持つものも拾う"""
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, "**", "*.json"), recursive=True)) if os.path.isdir(p) else [p]
    out = []
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if is_measure(d):
            out.append((f, d))
        elif isinstance(d, dict) and is_measure(d.get("measure")):
            out.append((f, d["measure"]))
    return out


def detail_csv(summary_path: str) -> str | None:
    d, base = os.path.split(summary_path)
    stem = base[:-5]
    cands = [stem[: -len("-summary")] + ".csv" if stem.endswith("-summary") else None, stem + ".csv",
             stem.replace("summary", "detail", 1) + ".csv" if stem.startswith("summary") else None,
             stem.replace("-summary", "-measure") + ".csv"]
    if stem == "baseline-summary":
        cands.append("baseline-measure.csv")
    for c in cands:
        if c and os.path.exists(os.path.join(d, c)):
            return os.path.join(d, c)
    return None


def label(summary_path: str) -> tuple[str, str]:
    rel = os.path.relpath(summary_path, REPO)
    group = os.path.basename(os.path.dirname(rel))
    name = os.path.basename(rel)[:-5].replace("-summary", "")
    return group, name


def _mm(x) -> str:
    return "—" if x is None else f"{x * PT2MM:.3f}"


def row_of(path: str, s: dict) -> dict:
    g, n = label(path)
    L, Ch, F = s["lines"], s["chars"], s["fields"]
    return {
        "group": g, "name": n, "summary": os.path.relpath(path, REPO),
        "page_d_pt": s["page_size"].get("d_max_pt"),
        "lines_orig": L["orig"], "lines_gen": L["gen"], "lines_matched": L["matched"],
        "lines_missing": L["missing_in_gen"], "lines_extra": L["extra_in_gen"],
        "line_pos_max_pt": L["pos"].get("max_pt"), "line_pos_p95_pt": L["pos"].get("p95_pt"),
        "line_end_max_pt": L["ends"].get("max_pt"), "line_width_max_pt": L["width"].get("max_pt"),
        "chars_fixed": Ch["orig_fixed"], "chars_in_fields": Ch.get("orig_in_fields_excluded"), "chars_gen": Ch["gen"],
        "chars_matched": Ch["matched"], "chars_missing": Ch["missing_in_gen"], "chars_extra": Ch["extra_in_gen"],
        "char_x_max_pt": Ch["x"].get("max_pt"), "char_y_max_pt": Ch["y"].get("max_pt"), "char_size_max_pt": Ch["size"].get("max_pt"),
        "fields": F["n"], "fields_interfering": F["interfering"],
        "field_rect_max_pt": (F.get("rect_vs_definition") or {}).get("max_pt"),
    }


def read_detail(path: str | None) -> dict:
    """明細から、片方にしか無い線・文字と、罫線と重なる欄を拾う"""
    out = {"lines_missing": [], "lines_extra": [], "chars_missing": [], "chars_extra": [], "interfering": [], "worst": [],
           "n": {"line": 0, "char": 0}, "max": {"line": 0.0, "char_x": 0.0, "char_y": 0.0}}
    if not path:
        return out
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            k, st = r["kind"], r["status"]
            if k == "line" and st.startswith("原本にあり"):
                out["lines_missing"].append(r)
            elif k == "line" and st.startswith("再生成にあり"):
                out["lines_extra"].append(r)
            elif k == "char" and st.startswith("原本にあり"):
                out["chars_missing"].append(r)
            elif k == "char" and st.startswith("再生成にあり"):
                out["chars_extra"].append(r)
            elif k == "field" and st == "罫線干渉":
                out["interfering"].append(r)
            if st == "対応あり" and k in ("line", "char"):
                # 位置の誤差：線は位置（d_pos）、文字は x・y。端点（線の長さの違い）は要約の「端点」で見る
                f = lambda c: abs(float(r[c])) if r.get(c) not in (None, "") else 0.0  # 明細の差は符号つき
                out["n"][k] += 1
                if k == "line":
                    d = f("d_pos")
                    out["max"]["line"] = max(out["max"]["line"], d)
                else:
                    out["max"]["char_x"] = max(out["max"]["char_x"], f("d_x"))
                    out["max"]["char_y"] = max(out["max"]["char_y"], f("d_y"))
                    d = max(f("d_x"), f("d_y"))
                if d > 0:
                    out["worst"].append((d, k, r["id"], r.get("text") or ""))
    out["worst"].sort(key=lambda t: -t[0])
    return out


def _line_desc(r) -> str:
    o, c, a, b = r["o"], r["c"], r["a"], r["b"]
    return f"{r['id']}（{'横' if o == 'h' else '縦'} {c}, {a}〜{b}）"


def _chars(rows, limit=60) -> str:
    t = "".join(r.get("text") or "" for r in rows)
    return t if len(t) <= limit else t[:limit] + f"…（ほか {len(t) - limit} 字）"


def render(rows: list[dict], details: dict, sources: list[str]) -> str:
    md = ["# measure の要約（人が読める表）", "",
          "`tools/formkit/measure_report.py` が `formkit.py measure` の要約 JSON・明細 CSV から作った表。",
          "**合否は付けていない**（許容誤差は未決：議題2 Q2、事業側の決定事項）。誤差は pt を mm に直して示す（1pt＝0.353mm）。", "",
          "## 一覧", "",
          "| 区分 | 測定 | 用紙差 | 罫線 対応/原本 | 罫線 原本のみ／再生成のみ | 罫線位置 最大 mm | 端点 最大 mm | 固定文字 対応/原本 | 文字 原本のみ／再生成のみ | 文字 x・y 最大 mm | 欄 | 罫線と重なる欄 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['group']} | {r['name']} | {_mm(r['page_d_pt'])} | {r['lines_matched']}/{r['lines_orig']} | "
                  f"{r['lines_missing']}／{r['lines_extra']} | {_mm(r['line_pos_max_pt'])} | {_mm(r['line_end_max_pt'])} | {r['chars_matched']}/{r['chars_fixed']} | "
                  f"{r['chars_missing']}／{r['chars_extra']} | {_mm(r['char_x_max_pt'])}・{_mm(r['char_y_max_pt'])} | {r['fields']} | {r['fields_interfering']} |")
    md += ["", "## 見方", "",
           "- **罫線 原本のみ**：原本にあって再生成に無い線。原本の装飾・太枠の二重線・曲線の近似などが多い。明細で何の線かを見る",
           "- **文字 再生成のみ**：定義の固定文字のうち原本の同じ位置に無いもの。欄の中の印字（「年 月 日」など）を固定文字に足した型で出る",
           "- **端点**：対応した線の始点・終点の差。線の長さが原本と違う（途中で切れている・つながっている）と大きくなる。位置の誤差とは別に見る",
           "- **罫線と重なる欄**：欄の枠が罫線をまたぐ数（はみ出しの疑い）。2段の欄・印字の間に書く欄は構造上重なることがある",
           "- 「固定文字」の原本の数は、欄の中の記入（顧客の値）を除いた数。除いた数は明細と要約 JSON に残る", "",
           "## 誤差の大きい順（対応した線・文字、上位 10）", "",
           "| 測定 | 種類 | ID | 文字 | 誤差 mm |", "|---|---|---|---|---|"]
    worst = []
    for key, d in details.items():
        for w in d["worst"][:10]:
            worst.append((w[0], key, w[1], w[2], w[3]))
    worst.sort(key=lambda t: -t[0])
    if not worst:
        md.append("| — | — | — | — | 0（すべて誤差 0） |")
    for d_, key, k, i, t in worst[:10]:
        md.append(f"| {key} | {'線' if k == 'line' else '文字'} | {i} | {t} | {d_ * PT2MM:.3f} |")
    md += ["", "## 測定ごとの明細（片方にしか無いもの・重なる欄）", ""]
    for r in rows:
        key = f"{r['group']}/{r['name']}"
        d = details[key]
        md.append(f"### {key}")
        md.append("")
        md.append(f"- 要約：`{r['summary']}`" + (f"・明細：`{d['csv']}`" if d.get("csv") else "・明細なし"))
        if not d.get("csv"):
            md.append("")
            continue
        if d["mismatch"]:
            md.append("- **明細と要約が合わない**（明細は別の回の測定の疑い。明細の内容は参考に留め、測り直す）：" + "／".join(d["mismatch"]))
        if d["lines_missing"]:
            md.append(f"- 原本にだけある罫線 {len(d['lines_missing'])} 本：" + "、".join(_line_desc(x) for x in d["lines_missing"][:12])
                      + ("…" if len(d["lines_missing"]) > 12 else ""))
        if d["lines_extra"]:
            md.append(f"- 再生成にだけある罫線 {len(d['lines_extra'])} 本：" + "、".join(_line_desc(x) for x in d["lines_extra"][:12]))
        if d["chars_missing"]:
            md.append(f"- 原本にだけある固定文字 {len(d['chars_missing'])} 字：{_chars(d['chars_missing'])}")
        if d["chars_extra"]:
            md.append(f"- 再生成にだけある固定文字 {len(d['chars_extra'])} 字：{_chars(d['chars_extra'])}")
        if d["interfering"]:
            ids = [x["id"] for x in d["interfering"]]
            md.append(f"- 罫線と重なる欄 {len(ids)}：" + "、".join(ids[:20]) + ("…" if len(ids) > 20 else ""))
        if not any(d[k] for k in ("lines_missing", "lines_extra", "chars_missing", "chars_extra", "interfering")):
            md.append("- 片方にしか無いもの・重なる欄はなし")
        md.append("")
    bad = [k for k, d in details.items() if d.get("mismatch")]
    if bad:
        md += ["## 明細と要約が合わない測定", "", "次の測定は明細 CSV と要約 JSON の数が合わない。明細は別の回の出力の疑いがあるので、測り直すまで明細は参考扱い：", ""]
        md += [f"- {k}：" + "／".join(details[k]["mismatch"]) for k in bad] + [""]
    md += ["## 元にしたファイル", ""] + [f"- `{s}`" for s in sources] + [""]
    return "\n".join(md)


def mismatch(r: dict, d: dict) -> list[str]:
    """明細と要約が同じ測定から出たものか確かめる（数と最大誤差）。合わなければ明細は別の回のものの疑い"""
    out = []
    pairs = [("対応した罫線", r["lines_matched"], d["n"]["line"]), ("対応した文字", r["chars_matched"], d["n"]["char"]),
             ("原本にだけある罫線", r["lines_missing"], len(d["lines_missing"])), ("罫線と重なる欄", r["fields_interfering"], len(d["interfering"]))]
    out += [f"{k}：要約 {a}・明細 {b}" for k, a, b in pairs if a != b]
    for k, a, b in [("罫線位置の最大", r["line_pos_max_pt"], d["max"]["line"]), ("文字 x の最大", r["char_x_max_pt"], d["max"]["char_x"]),
                    ("文字 y の最大", r["char_y_max_pt"], d["max"]["char_y"])]:
        if a is not None and abs(a - b) > 0.002:
            out.append(f"{k}：要約 {a}pt・明細 {b}pt")
    return out


def build(paths: list[str]) -> tuple[list[dict], dict, list[str]]:
    rows, details, sources = [], {}, []
    for path, s in find_summaries(paths):
        r = row_of(path, s)
        c = detail_csv(path)
        d = read_detail(c)
        d["csv"] = os.path.relpath(c, REPO) if c else None
        d["mismatch"] = mismatch(r, d) if c else []
        key = f"{r['group']}/{r['name']}"
        rows.append(r)
        details[key] = d
        sources.append(r["summary"] + (f" ＋ {d['csv']}" if c else ""))
    rows.sort(key=lambda r: (r["group"], r["name"]))
    return rows, details, sources


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="measure の要約を人が読める表にまとめる（合否は付けない）")
    ap.add_argument("paths", nargs="*", default=[os.path.join(REPO, "results")])
    ap.add_argument("-o", "--out", default=os.path.join(REPO, "results", "measure-report.md"))
    ap.add_argument("--csv", default=None, help="一覧を1つの CSV にも書く")
    a = ap.parse_args(argv)
    rows, details, sources = build(a.paths)
    if not rows:
        print("measure の要約が見つかりません", file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(render(rows, details, sources))
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(rows)} 件の測定をまとめました → {os.path.relpath(a.out, REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
