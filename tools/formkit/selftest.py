"""異常を仕込んだ試験（formkit の測定器・生成器が、ずれ・欠落・干渉・はみ出しを検出できるか）。

原本 PDF は使わない。架空のダミー様式（TEST-A4、規定様式ではない）と匿名のダミーデータだけで回す。
試験の合否は「測定器が仕込んだ異常を検出したか」であり、帳票の一致の合否ではない。
"""
from __future__ import annotations

import copy
import csv
import json
import os
import shutil

from pypdf import PdfReader

import formkit as fk
from reportlab.pdfgen import canvas

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
DUMMY_DEF = os.path.join(REPO, "forms", "definitions", "test", "TEST-A4.v0.1.json")
DUMMY_DATA = os.path.join(REPO, "forms", "data", "test", "TEST-A4.dummy.json")


def _run_case(name, expect, observed, ok, rows):
    rows.append({"case": name, "expect": expect, "observed": observed, "result": "PASS" if ok else "FAIL"})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {observed}")


def field_ink(pdf_path: str, defn: dict, dpi: int = 100, page: int = 1) -> dict:
    """pdftoppm で灰色画像にし、各欄の内側の黒い画素の割合を返す（罫線を避けて内側 2pt だけ見る）。"""
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdftoppm", "-gray", "-r", str(dpi), "-f", str(page), "-l", str(page), pdf_path, os.path.join(td, "p")],
                       check=True, capture_output=True)
        fn = [n for n in os.listdir(td) if n.endswith(".pgm")][0]
        raw = open(os.path.join(td, fn), "rb").read()
    parts = raw.split(maxsplit=4)
    W, H = int(parts[1]), int(parts[2]); px = parts[4]
    sc = dpi / 72; PH = defn["page_size"][1]
    out = {}
    for f in defn["fields"]:
        if not f.get("rect"):
            continue
        x0, y0, x1, y1 = f["rect"]
        cx0, cx1 = int((x0 + 2) * sc), int((x1 - 2) * sc)
        cy0, cy1 = int((PH - y1 + 2) * sc), int((PH - y0 - 2) * sc)
        tot = dark = 0
        for yy in range(cy0, cy1):
            row = px[yy * W + cx0: yy * W + cx1]
            tot += len(row); dark += sum(1 for b in row if b < 128)
        out[f["id"]] = dark / tot if tot else 0.0
    return out


def roundtrip_definition(defn: dict, orig_pdf: str) -> dict:
    """擬似原本から罫線・固定文字を抽出し、欄の定義と合わせて帳票定義を作る（実帳票で行う手順と同じ）。"""
    ex = fk.extract(orig_pdf)
    chars, dropped = fk.filter_chars_outside_fields(ex["chars"], defn["fields"])
    d = copy.deepcopy(defn)
    d["lines"] = ex["lines"]
    d["chars"] = chars
    d["line_style"] = "stroke"
    d["geometry_source"] = {"from": "extract", "page_size": ex["page_size"], "chars_in_fields_dropped": dropped}
    return d


PKG_SPEC = os.path.join(REPO, "forms", "packages", "test", "TEST-PKG.json")


def run_package(outdir: str, rows: list):
    """パッケージ組み立ての試験（枚数表示・内部リンク・欄名の重なり・未解決の記録）。"""
    import pdfplumber
    import package as pk
    p = lambda n: os.path.join(outdir, n)
    base = os.path.dirname(PKG_SPEC)
    spec = fk.load(PKG_SPEC)
    rep = pk.assemble(spec, p("package.pdf"), base)
    json.dump(rep, open(p("package-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    r = PdfReader(p("package.pdf"))
    fields = r.get_fields() or {}
    _run_case("P1 ページ数と欄の数", "4ページ・102欄・欄名の重なり無し", f"pages {len(r.pages)} fields {len(fields)} total {rep['fields_total']}",
              len(r.pages) == 4 and len(fields) == rep["fields_total"] == 102, rows)
    v1, v2 = fields.get("ext2.r3_place", {}).get("/V"), fields.get("cover.judge_2", {}).get("/V")
    _run_case("P2 シートごとの値の読み戻し", "ext2.r3_place と cover.judge_2 が一致", f"{v1!r} {v2!r}",
              v1 == "2階 消火器 13（ダミー）" and v2 == "×", rows)
    links = []
    for a in r.pages[0].get("/Annots", []):
        o = a.get_object()
        if o.get("/Subtype") == "/Link":
            dest = o["/Dest"][0].get_object()
            links.append(next(i for i, pg in enumerate(r.pages) if pg.get_object() == dest) + 1)
    last = r.pages[0]["/Annots"][-1].get_object().get("/Subtype")
    _run_case("P3 様式第1相当の設備行から先頭ページへのリンク", "消火器具→2ページ、誘導灯→4ページ（2枚目の3ページではない）、リンクが最前面",
              f"links→{links} 最前面 {last}", sorted(links) == [2, 4] and last == "/Link", rows)

    # P3b: リンク領域＝設備名の文字本体の範囲（議題2 追記8）。欄の枠全体ではない
    cov = fk.load(os.path.join(base, spec["sheets"][0]["definition"]))
    frect = next(f for f in cov["fields"] if f["id"] == "equip_1")["rect"]
    lk = next(x for x in rep["links"] if x["field"] == "equip_1")
    lo = next(a.get_object() for a in r.pages[0]["/Annots"] if a.get_object().get("/Subtype") == "/Link"
              and [round(float(v), 3) for v in a.get_object()["/Rect"]] == lk["rect"])
    lr = lk["rect"]; width = lr[2] - lr[0]; height = lr[3] - lr[1]
    want_w = 4 * 9  # 「消火器具」4字 × 9pt（全角は 1em）
    inside = frect[0] <= lr[0] and lr[2] <= frect[2] and frect[1] <= lr[1] and lr[3] <= frect[3]
    _run_case("P3b リンク領域は設備名の文字本体の範囲（追記8）", f"欄の内側・幅≈{want_w}pt（欄幅 {frect[2]-frect[0]:.0f}pt ではない）・高さ≤字の大きさ程度・強調表示なし",
              f"rect {lr} 幅 {width:.2f} 高さ {height:.2f} 内側 {inside} H {lo.get('/H')} Border {list(lo.get('/Border'))}",
              inside and abs(width - want_w) < 0.5 and 7 <= height <= 11 and lo.get("/H") == "/N" and all(int(v) == 0 for v in lo["/Border"]), rows)
    with pdfplumber.open(p("package.pdf")) as pdf:
        texts = [pdf.pages[i].extract_text() or "" for i in range(4)]
    want = {1: "（1/2）", 2: "（2/2）", 3: "（1/1）"}
    got = {i: w in texts[i] for i, w in want.items()}
    _run_case("P4 台帳シートの枚数表示（i/n）", "2〜4ページに（1/2）（2/2）（1/1）、表紙には無い", f"{got} 表紙に有り {'/' in texts[0] and '（1/' in texts[0]}",
              all(got.values()) and "（1/" not in texts[0], rows)
    led = fk.load(os.path.join(base, spec["sheets"][2]["definition"]))
    ink = field_ink(p("package.pdf"), led, page=3)
    filled = [ink[f"r{i}_place"] > 0.002 for i in range(1, 11)]
    _run_case("P5 2枚目の台帳の表示（値のある行だけに描画）", "1〜3行目に描画、4〜10行目は空", f"{filled}", filled == [True] * 3 + [False] * 7, rows)
    fk.generate(led, spec["sheets"][2]["data"], p("p6-standalone.pdf"))
    m = fk.measure(p("package.pdf"), p("p6-standalone.pdf"), orig_page=3)
    _run_case("P6 組み立てで形が崩れない（3ページ目と単体生成を比較）", "罫線誤差0、差は枚数表示の5字だけ",
              f"lines matched {m['lines']['matched']}/{m['lines']['orig']} pos {m['lines']['pos'].get('max_pt')} chars missing {m['chars']['missing_in_gen']}",
              m["lines"]["matched"] == m["lines"]["orig"] == m["lines"]["gen"] and m["lines"]["pos"]["max_pt"] == 0 and m["chars"]["missing_in_gen"] == 5
              and m["chars"]["extra_in_gen"] == 0, rows)
    # P12: 設備名が空ならリンクを作らない（文字本体の範囲が無い）
    sp = copy.deepcopy(spec); cd = dict(fk.load(os.path.join(base, spec["sheets"][0]["data"])), equip_2="")
    sp["sheets"][0]["data"] = cd
    rr = pk.assemble(sp, p("p12.pdf"), base)
    st = next(x["status"] for x in rr["links"] if x["field"] == "equip_2")
    _run_case("P12 設備名が空", "リンクを作らず未解決として記録", st, st.startswith("未解決（設備名の文字が無い"), rows)

    # P14: 様式第1 の設備リスト（複数行の1欄）から行ごとのリンク（by_row）
    lat = latest_definitions()
    b1 = fk.load(lat["BEKKI-1"])
    rows_txt = "消火器具\n屋内消火栓設備\n自動火災報知設備"
    sp14 = {"package_id": "P14", "sheets": [
        {"key": "cover", "definition": b1, "data": {"equipment_rows": rows_txt}},
        {"key": "k011", "definition": fk.load(lat["KOKUJI-01-1"]), "data": {}, "equipment": "消火器具"},
        {"key": "k111", "definition": fk.load(lat["KOKUJI-11-1"]), "data": {}, "equipment": "自動火災報知設備"}],
        "links": [{"from": "cover", "field": "equipment_rows", "by_row": True}]}
    rr = pk.assemble(sp14, p("p14.pdf"))
    lk = rr["links"]
    made = [x for x in lk if x["status"] == "作成"]
    frect = next(f for f in b1["fields"] if f["id"] == "equipment_rows")["rect"]
    inside = all(frect[0] <= x["rect"][0] and x["rect"][2] <= frect[2] and frect[1] <= x["rect"][1] and x["rect"][3] <= frect[3] for x in made)
    _run_case("P14 設備リストから行ごとのリンク", "1行目→消火器具（2ページ）・3行目→自動火災報知設備（3ページ）、2行目は未解決。領域は各行の文字本体",
              f"{[(x['row'], x['to_equipment'], x['status'][:4], x.get('to_page')) for x in lk]}",
              [(x["row"], x.get("to_page")) for x in made] == [(1, 2), (3, 3)] and lk[1]["status"].startswith("未解決（その行")
              and made[0]["rect"][1] > made[1]["rect"][3] and inside, rows)

    # P13: リンクを付けても見た目は変わらない（見える要素を足さない：追記7）。表紙を画素で比べる
    import subprocess, tempfile
    fk.generate(cov, fk.load(os.path.join(base, spec["sheets"][0]["data"])), p("p13-standalone.pdf"), field_prefix="cover.")
    with tempfile.TemporaryDirectory() as td:
        imgs = []
        for src, nm in ((p("package.pdf"), "a"), (p("p13-standalone.pdf"), "b")):
            subprocess.run(["pdftoppm", "-gray", "-r", "100", "-f", "1", "-l", "1", src, os.path.join(td, nm)], check=True, capture_output=True)
            imgs.append(open(os.path.join(td, [n for n in os.listdir(td) if n.startswith(nm)][0]), "rb").read())
    diff = sum(1 for x, y in zip(imgs[0], imgs[1]) if x != y) + abs(len(imgs[0]) - len(imgs[1]))
    _run_case("P13 リンクを付けても表紙の見た目が変わらない", "画素の差 0", f"差 {diff} 画素", diff == 0, rows)

    sp = copy.deepcopy(spec); sp["links"].append({"from": "cover", "field": "equip_1", "to_equipment": "自動火災報知設備"})
    rr = pk.assemble(sp, p("p7.pdf"), base)
    _run_case("P7 リンク先の設備がパッケージに無い", "リンクを作らず未解決として記録", f"{rr['links'][-1]['status']}",
              rr["links"][-1]["status"].startswith("未解決") and sum(x["status"].startswith("作成") for x in rr["links"]) == 2, rows)
    sp = copy.deepcopy(spec); sp["sheets"][2]["key"] = "ext1"
    try:
        pk.assemble(sp, p("p8.pdf"), base); ok, obs = False, "例外なし"
    except pk.PackageError as e:
        ok, obs = True, str(e)
    _run_case("P8 シートの key の重複", "組み立てを止める", obs, ok, rows)
    sp = copy.deepcopy(spec); d = copy.deepcopy(led); d["sheet_counter"]["coord_status"] = "未確定"
    for s in sp["sheets"][1:]:
        s["definition"] = d
    rr = pk.assemble(sp, p("p9.pdf"), base)
    with pdfplumber.open(p("p9.pdf")) as pdf:
        t = pdf.pages[1].extract_text() or ""
    _run_case("P9 枚数表示の座標が未確定", "描かずに記録", f"{[c['status'] for c in rr['counters']]} 描画あり {'（1/2）' in t}",
              all(c["status"].startswith("未描画") for c in rr["counters"]) and "（1/2）" not in t, rows)
    sp = copy.deepcopy(spec); cov = copy.deepcopy(fk.load(os.path.join(base, spec["sheets"][0]["definition"])))
    next(f for f in cov["fields"] if f["id"] == "equip_1")["coord_status"] = "未確定"
    sp["sheets"][0]["definition"] = cov
    rr = pk.assemble(sp, p("p10.pdf"), base)
    _run_case("P10 リンク元の欄が座標未確定", "リンクを作らず未解決として記録", f"{rr['links'][0]['status']}", rr["links"][0]["status"].startswith("未解決"), rows)
    sp = copy.deepcopy(spec); sp["links"] = [{"from": "cover", "field": "remarks", "to_equipment": "消火器具"}]
    rr = pk.assemble(sp, p("p11.pdf"), base)
    l11 = rr["links"][0]
    rr11 = PdfReader(p("p11.pdf")); an = [a.get_object() for a in rr11.pages[0]["/Annots"]]
    fr = next([float(v) for v in a["/Rect"]] for a in an if a.get("/T") == "cover.remarks")
    lk11 = l11.get("rect") or [0, 0, 0, 0]
    _run_case("P11 編集できる欄にリンク", "リンクは最前面・文字本体だけ（欄の空白部分で編集できる）・編集可能を記録",
              f"{l11.get('status')} editable {l11.get('field_editable')} 最前面 {an[-1].get('/Subtype')} 欄幅 {fr[2]-fr[0]:.0f} リンク幅 {lk11[2]-lk11[0]:.0f}",
              l11.get("status") == "作成" and l11.get("field_editable") and an[-1].get("/Subtype") == "/Link"
              and (lk11[2] - lk11[0]) < (fr[2] - fr[0]) - 20, rows)


def latest_definitions(include_test: bool = False) -> dict:
    """forms/definitions の各 form_id の最新版（版番号の大きいもの）の場所を返す。"""
    base = os.path.join(REPO, "forms", "definitions")
    best = {}
    for d in sorted(os.listdir(base)):
        if d == "test" and not include_test:
            continue
        for n in os.listdir(os.path.join(base, d)):
            if not n.endswith(".json") or ".v" not in n:
                continue
            fid, ver = n[:-5].rsplit(".v", 1)
            key = tuple(int(x) for x in ver.split("."))
            if fid not in best or key > best[fid][0]:
                best[fid] = (key, os.path.join(base, d, n))
    return {k: v[1] for k, v in sorted(best.items())}


def run_rules(outdir: str, rows: list, d2: dict, data: dict):
    """判定（個数）・連動ルール・未確認の数え方・判定保留・完了可否の試験。"""
    p = lambda n: os.path.join(outdir, n)
    d = copy.deepcopy(d2)
    j1 = next(f for f in d["fields"] if f["id"] == "judge_1"); j1.update(judgment=True, allowed_count={"min": 1, "max": 99})
    j2 = next(f for f in d["fields"] if f["id"] == "judge_2"); j2.update(judgment=True)
    next(f for f in d["fields"] if f["id"] == "usage")["allowed_pending"] = ["（6）項ロ・（施設名で記入）"]
    d["rules"] = [
        {"id": "j1-defect", "kind": "required_if", "if": {"field": "judge_1", "in": ["×"], "count": True}, "then": "remarks",
         "reason": "不良個数が記入されたため、不良内容が必須"},
        {"id": "j2-unconf", "kind": "unconfirmed_if", "field": "judge_2", "marker_field": "remarks", "contains": "未確認",
         "reason": "未確認として数える", "conflict_reason": "未確認なのに判定が入っている"}]
    assert not fk.validate_definition(d), fk.validate_definition(d)

    def gen(name, **over):
        return fk.generate(d, dict(data, **over), p(name))

    r = gen("r-a12.pdf", judge_1="3", remarks="消火器3本 圧力低下（ダミー）")
    w = (PdfReader(p("r-a12.pdf")).get_fields() or {}).get("judge_1", {})
    _run_case("A12 判定欄に不良個数（正常は○、不良は個数）", "受け付ける・個数入力可・不良として数える",
              f"issues {[x for x in r['value_issues'] if x['id'] == 'judge_1']} V {w.get('/V')!r} Edit {bool(int(w.get('/Ff', 0)) & (1 << 18))} 集計 {r['judgments']}",
              not r["value_issues"] and w.get("/V") == "3" and int(w.get("/Ff", 0)) & (1 << 18) and r["judgments"]["不良"] == 2 and r["finalizable"], rows)
    r = gen("r-a13.pdf", judge_1="0", remarks="ダミー")
    _run_case("A13 判定欄に個数の範囲外（0）", "許容値外として記録", f"{[x['issues'] for x in r['value_issues']]}",
              any(x["id"] == "judge_1" for x in r["value_issues"]), rows)
    r = gen("r-r1.pdf", judge_1="2", remarks="")
    _run_case("R1 不良個数ありで不良内容が空", "ルール違反を理由の文言つきで記録し、完了不可", f"{r['rule_issues']} finalizable {r['finalizable']}",
              r["rule_issues"] and r["rule_issues"][0]["reason"].startswith("不良個数") and not r["finalizable"], rows)
    r = gen("r-r2.pdf", judge_1="○", judge_2="", remarks="2階 客先都合により未確認（ダミー）")
    _run_case("R2 未確認の数え方", "合格1・未確認1（未確認を合格に含めない）", f"{r['judgments']} issues {r['rule_issues']}",
              r["judgments"]["合格"] == 1 and r["judgments"]["未確認"] == 1 and not r["rule_issues"], rows)
    r = gen("r-r3.pdf", judge_1="○", judge_2="○", remarks="客先都合により未確認（ダミー）")
    _run_case("R3 未確認なのに判定あり", "矛盾として記録し、完了不可", f"{r['rule_issues']} finalizable {r['finalizable']}",
              any(x["field"] == "judge_2" for x in r["rule_issues"]) and not r["finalizable"], rows)
    r = gen("r-r4.pdf", judge_1="", judge_2="")
    _run_case("R4 判定が空欄", "未入力として数え、合格に含めない", f"{r['judgments']}", r["judgments"]["未入力"] == 2 and r["judgments"]["合格"] == 0, rows)
    r = gen("r-h1.pdf", usage="（6）項ロ・（施設名で記入）")
    v = (PdfReader(p("r-h1.pdf")).get_fields() or {}).get("usage", {}).get("/V")
    _run_case("H1 暫定の用途区分（allowed_pending）", "判定保留として記録・値は入れない・完了不可", f"holds {r['holds']} V {v!r} finalizable {r['finalizable']}",
              r["holds"] and not v and not r["finalizable"], rows)
    bad = copy.deepcopy(d); bad["rules"].append({"id": "x", "kind": "required_if", "if": {"field": "nope"}, "then": "remarks"})
    errs = fk.validate_definition(bad)
    _run_case("V1 ルールの形式チェック", "存在しない欄と理由の文言の欠落を検出", f"{errs}",
              any("存在しない欄" in e for e in errs) and any("reason" in e for e in errs), rows)
    sk = os.path.join(REPO, "forms", "definitions", "shokaki")
    res = []
    for n in sorted(x for x in os.listdir(sk) if x.endswith(".v0.1.json")):  # v0.2 以降は座標確定済み（C1 で確かめる）
        dd = fk.load(os.path.join(sk, n)); dd["page_size"] = [595, 842]
        rr = fk.generate(dd, {}, p("r-s1.pdf"))
        res.append((n, rr["fields_created"], len(rr["fields_skipped"]), rr["finalizable"]))
    _run_case("S1 消火器具の型 v0.1（座標未確定）", "欄を1つも作らず、全欄を理由つきで記録、完了不可", f"{res}",
              all(c == 0 and sk_n > 100 and not fin for _, c, sk_n, fin in res), rows)

    # C1: 確定済みの全型（各 form_id の最新版）で、全欄がフィールドになるか（座標未確定で落ちる欄が無いこと）
    res = []
    for fid, path in latest_definitions().items():
        dd = fk.load(path)
        rr = fk.generate(dd, {}, p("r-c1.pdf"))
        res.append((fid, rr["fields_created"], len(dd["fields"]), len(rr["fields_skipped"])))
    _run_case("C1 確定済みの全型で全欄がフィールドになる", "作られなかった欄 0（全型）", f"{res}",
              res and all(c == t and sk_n == 0 for _, c, t, sk_n in res), rows)


def _ap_ops(widget) -> str:
    return widget["/AP"]["/N"].get_object().get_data().decode("latin-1")


def run_layout(outdir: str, rows: list):
    """バトン 1(a)：実データ対応（複数行・欄内ラベル・字の大きさ・編集可否・null の既定値）"""
    p = lambda n: os.path.join(outdir, n)
    lat = latest_definitions()
    widgets = lambda path: {str(a.get_object()["/T"]): a.get_object() for a in PdfReader(path).pages[0]["/Annots"]
                            if a.get_object().get("/Subtype") == "/Widget"}

    # M1: 複数行の値（設備リスト）が落ちない。改行は「フォントに無い字」ではない
    b1 = fk.load(lat["BEKKI-1"])
    val = "消火器具\n自動火災報知設備\n誘導灯及び誘導標識"
    r = fk.generate(b1, {"equipment_rows": val}, p("m1.pdf"))
    w = widgets(p("m1.pdf"))["equipment_rows"]
    _run_case("M1 複数行の値（設備リスト3行）", "値が入り、3行とも描かれる・value_issues なし",
              f"V={str(w.get('/V'))!r} Tj {_ap_ops(w).count(' Tj')} issues {r['value_issues']} missing {r['appearance_font']['missing_glyphs']}",
              str(w.get("/V")) == val and _ap_ops(w).count(" Tj") == 3 and not r["value_issues"], rows)
    # M2: 行間は定義の line_height（BEKKI-1 v0.5 は 11pt）
    ys = [float(l.split()[1]) for l in _ap_ops(w).split("\n") if l.endswith(" Td")]
    _run_case("M2 設備リストの行間（line_height）", "行送り 11.0pt（原本の実測 ≒11pt）", f"y {ys}",
              len(ys) == 3 and all(abs((a - b) - 11.0) < 0.01 for a, b in zip(ys, ys[1:])), rows)
    # M3: 1行の欄に改行を含む値は記録して入れない（黙って1行にしない）
    r = fk.generate(b1, {"site_name": "A\nB"} if any(f["id"] == "site_name" for f in b1["fields"]) else {"usage": "A\nB"}, p("m3.pdf"))
    _run_case("M3 1行の欄に改行", "値を入れず理由を記録", f"{r['value_issues']}", any("改行" in i for v in r["value_issues"] for i in v["issues"]), rows)
    # M4: 複数行の欄は上詰め（valign 既定）
    t = fk.load(DUMMY_DEF)
    f = next(x for x in t["fields"] if x["id"] == "remarks")
    fk.generate(t, {"remarks": "一行目\n二行目"}, p("m4.pdf"))
    w = widgets(p("m4.pdf"))["remarks"]
    h = f["rect"][3] - f["rect"][1]
    y0 = float([l for l in _ap_ops(w).split("\n") if l.endswith(" Td")][0].split()[1])
    _run_case("M4 複数行の欄は上詰め", "1行目が欄の上端付近（中央寄せでない）", f"欄高 {h:.1f} 1行目の基準線 {y0:.1f}",
              is_top := (h - y0) < fk.fsize(f) * 1.5, rows)

    # N1: 定義のキーが null（capacity の各値・padding・font_size）でも落ちない
    d = copy.deepcopy(t)
    for x in d["fields"]:
        x["capacity"] = {"max_lines": None, "max_chars_per_line": None}
        x["padding"] = None
        x["font_size"] = None
    try:
        r = fk.generate(d, fk.load(DUMMY_DATA), p("n1.pdf")); obs, ok = f"created {r['fields_created']}", r["fields_created"] == len(d["fields"])
    except Exception as e:  # noqa: BLE001
        obs, ok = f"{type(e).__name__}: {e}", False
    _run_case("N1 capacity・padding・font_size が null", "TypeError にならず全欄を作る（既定値を使う）", obs, ok, rows)

    # L1: 点検年月日（年・月・日の印字の間に値）
    k1 = fk.load(lat["KOKUJI-01-1"])
    r = fk.generate(k1, {"inspect_from": "2026年11月13日", "company_name": "架空防災株式会社"}, p("l1.pdf"))
    ws = widgets(p("l1.pdf"))
    labels = {c["t"]: c["x"] for c in fk.chars_in_rect(k1, next(x for x in k1["fields"] if x["id"] == "inspect_from"))}
    parts = {n: ([float(v) for v in ws[n]["/Rect"]], str(ws[n]["/V"])) for n in ws if n.startswith("inspect_from.")}
    ok = set(parts) == {"inspect_from.year", "inspect_from.month", "inspect_from.day"} \
        and [parts[f"inspect_from.{k}"][1] for k in ("year", "month", "day")] == ["2026", "11", "13"] \
        and all(parts[f"inspect_from.{k}"][0][2] <= labels[c] for k, c in (("year", "年"), ("month", "月"), ("day", "日")))
    _run_case("L1 点検年月日（年・月・日の印字の間）", "年・月・日の3欄に分かれ、各欄はラベルの手前で終わる",
              f"{ {k: (v[1], round(v[0][0], 1), round(v[0][2], 1)) for k, v in parts.items()} } labels {labels}", ok, rows)
    # L2: 2段構造（上段に印字の見出し、下段に値）
    wr = [float(v) for v in ws["company_name"]["/Rect"]]
    lab = fk.chars_in_rect(k1, next(x for x in k1["fields"] if x["id"] == "company_name"))
    _run_case("L2 2段構造の欄（社名）", "値の欄は見出しの下（見出しと重ならない）", f"欄 {wr} 見出しの基準線 {lab[0]['y']}",
              wr[3] <= min(c["y"] for c in lab) and str(ws["company_name"]["/V"]) == "架空防災株式会社", rows)
    # L3: 日付を分けられない値は入れずに記録
    r = fk.generate(k1, {"inspect_from": "来週"}, p("l3.pdf"))
    _run_case("L3 日付を部分に分けられない値", "値を入れず理由を記録", f"{r['value_issues']}",
              any("分けられない" in i for v in r["value_issues"] for i in v["issues"]), rows)
    # L4: 印字の選択肢に○（良・不良の「不良」）
    b2 = fk.load(lat["BEKKI-2"])
    fk.generate(b2, {"row1_judge": "不良"}, p("l4.pdf"))
    w = widgets(p("l4.pdf"))["row1_judge"]
    ops = _ap_ops(w)
    fr = next(x for x in b2["fields"] if x["id"] == "row1_judge")
    cs = sorted(fk.chars_in_rect(b2, fr), key=lambda c: c["x"])
    cx = float(ops.split("\n")[ops.split("\n").index("0.6 w") + 1].split()[0]) - next(
        float(l.split()[0]) for l in ops.split("\n") if l.endswith(" m")) * 0  # 楕円の始点（中心＋半径）
    ell = [l for l in ops.split("\n") if l.endswith(" c")]
    xs = [float(v) for l in ell for v in l.split()[0:6:2]]
    cxp = (min(xs) + max(xs)) / 2 + fr["rect"][0]
    fu = next(c for c in cs if c["t"] == "不")
    _run_case("L4 印字の選択肢に○（良・不良）", "○は「不良」を囲む（「良」ではない）・文字は描かない・値は「不良」",
              f"○中心x {cxp:.1f} 不@{fu['x']} Tj {ops.count(' Tj')} V {str(w.get('/V'))!r}",
              len(ell) == 4 and fu["x"] < cxp < fu["x"] + 2 * fu["size"] and ops.count(" Tj") == 0 and str(w.get("/V")) == "不良", rows)
    # L5: 印字に無い選択肢は入れずに記録
    k112 = fk.load(lat["KOKUJI-11-2"])
    r = fk.generate(k112, {"det_heat_spot_content": "光電"}, p("l5.pdf"))
    _run_case("L5 印字に無い選択肢", "値を入れず理由を記録", f"{r['value_issues']}",
              any("印字された選択肢に無い" in i for v in r["value_issues"] for i in v["issues"]), rows)
    # L6: 「第（値）号」は印字の間に置く
    b3 = fk.load(lat["BEKKI-3"])
    fk.generate(b3, {"b1_g_k1_issue_no": "00211"}, p("l6.pdf"))
    w = widgets(p("l6.pdf"))["b1_g_k1_issue_no"]
    lab = {c["t"]: c["x"] for c in fk.chars_in_rect(b3, next(x for x in b3["fields"] if x["id"] == "b1_g_k1_issue_no"))}
    wr = [float(v) for v in w["/Rect"]]
    _run_case("L6 第（値）号", "値の欄は「第」と「号」の間", f"欄 {[round(v, 1) for v in wr]} 第@{lab['第']} 号@{lab['号']} V {str(w['/V'])!r}",
              wr[0] >= lab["第"] and wr[2] <= lab["号"] and str(w["/V"]) == "00211", rows)

    # F1: 管理票の列ごとの字の大きさ（メーカー 8.7・製造番号 6.87・他 9.69）
    kr = fk.load(lat["SHOKAKI-KANRI"])
    fs = {x["id"]: x["font_size"] for x in kr["fields"]}
    _run_case("F1 管理票の列ごとの字の大きさ", "maker 8.7 / serial 6.87 / place 9.69（原本の実測）",
              f"v{kr['version']} maker {fs['r1_maker']} serial {fs['r1_serial']} place {fs['r1_place']}",
              (fs["r1_maker"], fs["r1_serial"], fs["r1_place"]) == (8.7, 6.87, 9.69), rows)

    # C2: その2 の器種別集計表（バトン 1(c)）：6行×6列の欄があり、印字（見出し）と重ならず、値が入る
    k12 = fk.load(lat["KOKUJI-01-2"])
    sums = [x for x in k12["fields"] if x["id"].startswith("sum")]
    r = fk.generate(k12, {"sum1_name": "粉末（ダミー）", "sum1_installed": "12"}, p("c2.pdf"))
    ws = widgets(p("c2.pdf"))
    _run_case("C2 その2 器種別集計表の欄", "36欄・欄内に印字なし・値の読み戻し一致",
              f"v{k12['version']} 欄 {len(sums)} 印字と重なる {[x['id'] for x in sums if fk.chars_in_rect(k12, x)]} V {str(ws['sum1_installed'].get('/V'))!r}",
              len(sums) == 36 and not any(fk.chars_in_rect(k12, x) for x in sums) and str(ws["sum1_installed"]["/V"]) == "12"
              and str(ws["sum1_name"]["/V"]) == "粉末（ダミー）" and not r["value_issues"], rows)

    # K1〜K4: 消火器具点検票の種別欄・判定欄（バトン 1(f)、2026-11-13 ユーザー確認のルール）
    k1v = fk.load(lat["KOKUJI-01-1"])
    kinds = [x["id"] for x in k1v["fields"] if x["id"].startswith("body_kind_")]
    base = {k: "／" for k in kinds}
    r = fk.generate(k1v, dict(base, body_kind_A="③", body_kind_C="①", body_judge="4", body_defect="変形（ダミー）"), p("k1.pdf"))
    w = widgets(p("k1.pdf"))
    ff = int(w["body_kind_A"].get("/Ff", 0))
    _run_case("K1 種別欄に丸数字・判定＝合計", "③と①が入り、判定 4 と合計が一致（ルール違反なし）、不良として数える、種別欄は直接入力できる",
              f"A={str(w['body_kind_A'].get('/V'))!r} issues {r['value_issues']} rules {r['rule_issues']} 不良 {r['judgments']['不良']} Combo+Edit {bool(ff & (1 << 17)) and bool(ff & (1 << 18))}",
              str(w["body_kind_A"]["/V"]) == "③" and not r["value_issues"] and not r["rule_issues"]
              and r["judgments"]["不良"] == 1 and ff & (1 << 17) and ff & (1 << 18), rows)
    r = fk.generate(k1v, dict(base, body_kind_A="③", body_judge="2", body_defect="変形（ダミー）"), p("k2.pdf"))
    _run_case("K2 判定の個数と種別の合計が違う", "ルール違反を記録し完了不可", f"{r['rule_issues']} finalizable {r['finalizable']}",
              any(i["field"] == "body_judge" for i in r["rule_issues"]) and not r["finalizable"], rows)
    r = fk.generate(k1v, dict(base, body_kind_A="②", body_judge="○"), p("k3.pdf"))
    _run_case("K3 種別に不良があるのに判定が○", "ルール違反を記録（○を合格に数えたまま通さない）", f"{r['rule_issues']}",
              any(i["field"] == "body_judge" for i in r["rule_issues"]) and not r["finalizable"], rows)
    r = fk.generate(k1v, dict(base, body_kind_A="×", body_judge="×"), p("k4.pdf"))
    bad = sorted(v["id"] for v in r["value_issues"])
    _run_case("K4 × は使わない", "種別欄・判定欄とも × は許容値外として入れない", f"{bad}",
              "body_kind_A" in bad and "body_judge" in bad, rows)

    # G1〜G4: 合計行の自動集計（sum_of。バトン 3(a)）
    bs = fk.load(lat["JIHOKAI-BESSHI"])
    bdata = {k: v for k, v in fk.load(os.path.join(REPO, "forms", "data", "test", "JIHOKAI-BESSHI.dummy.json")).items()
             if not k.startswith("$") and not k.startswith("total_")}
    r = fk.generate(bs, bdata, p("t1.pdf"))
    w = widgets(p("t1.pdf"))
    tv = {k: str(w[k].get("/V", "")) for k in ("total_diff_spot", "total_bell", "total_air")}
    _run_case("G1 合計行を計算して描く", "差動スポット 30・地区音響 3、全行空欄の列は空欄（0 と書かない）、ルール違反なし",
              f"{tv} rules {r['rule_issues']}",
              tv == {"total_diff_spot": "30", "total_bell": "3", "total_air": ""} and not r["rule_issues"], rows)
    r = fk.generate(bs, dict(bdata, total_bell="4"), p("t2.pdf"))
    w = widgets(p("t2.pdf"))
    _run_case("G2 渡された合計が計算と違う", "計算した値（3）を描き、合計の欄にルール違反、完了不可",
              f"V {str(w['total_bell'].get('/V'))!r} {[i['field'] for i in r['rule_issues']]} finalizable {r['finalizable']}",
              str(w["total_bell"]["/V"]) == "3" and [i["field"] for i in r["rule_issues"]] == ["total_bell"] and not r["finalizable"], rows)
    r = fk.generate(bs, dict(bdata, zone2_diff_spot="十"), p("t3.pdf"))
    w = widgets(p("t3.pdf"))
    _run_case("G3 数でない値の行がある", "合計は空欄（推測で数えない）、その行にルール違反",
              f"V {str(w['total_diff_spot'].get('/V'))!r} {[i['field'] for i in r['rule_issues']]}",
              str(w["total_diff_spot"].get("/V", "")) == "" and [i["field"] for i in r["rule_issues"]] == ["zone2_diff_spot"], rows)
    bad_def = copy.deepcopy(bs); bad_def["rules"][0]["of"].append("zone99_air")
    _run_case("G4 存在しない欄を集計する定義", "validate_definition が止める", f"{fk.validate_definition(bad_def)}",
              any("zone99_air" in e for e in fk.validate_definition(bad_def)), rows)

    # I1〜I5: 点検者台帳（バトン 3(b)）
    import package
    led = fk.load(os.path.join(REPO, "forms", "data", "test", "INSPECTORS.dummy.json"))
    k11 = fk.load(lat["KOKUJI-11-1"])
    r = fk.generate(k11, {"inspector_name": "試験 太郎"}, p("v1.pdf"))
    _run_case("I1 台帳なしで点検者名", "確かめられないので保留（値を入れない・完了不可）",
              f"holds {[h['id'] for h in r['holds']]} finalizable {r['finalizable']}",
              [h["id"] for h in r["holds"]] == ["inspector_name"] and not r["finalizable"], rows)
    r = fk.generate(k11, {"inspector_name": "試験 太郎"}, p("v2.pdf"), ledgers={"inspectors": led})
    w = widgets(p("v2.pdf"))
    _run_case("I2 台帳ありで点検者名と会社", "氏名が入り、所属会社は台帳から「社名 TEL 番号」で入る",
              f"{str(w['inspector_name'].get('/V'))!r} {str(w['company_name_tel'].get('/V'))!r} filled {r['ledger']['filled']}",
              str(w["inspector_name"]["/V"]) == "試験 太郎" and str(w["company_name_tel"]["/V"]) == "架空防災株式会社 TEL 000-0000-0000"
              and not r["holds"] and not r["value_issues"], rows)
    r = fk.generate(k11, {"inspector_name": "退職 次郎"}, p("v3.pdf"), ledgers={"inspectors": led})
    _run_case("I3 在籍していない人（active: false）", "選べない（許容値外として入れない）", f"{[x['id'] for x in r['value_issues']]}",
              [x["id"] for x in r["value_issues"]] == ["inspector_name"], rows)
    b3 = fk.load(lat["BEKKI-3"])
    r = fk.generate(b3, {"b1_inspector_name": "試験 花子", "b1_tel": "99-9999-9999"}, p("v4.pdf"), ledgers={"inspectors": led})
    w = widgets(p("v4.pdf"))
    got = {k: str(w[k].get("/V", "")) for k in ("b1_g_k4_class", "b1_g_k4_issue_no", "b1_g_o6_governor", "b1_tel", "b1_g_k1_issue_no")}
    _run_case("I4 点検者一覧表を台帳から埋める", "選んだ人の資格だけが入り（無い資格は空欄）、渡された値（電話）は残して違いを記録",
              f"{got} differs {r['ledger']['differs']}",
              got == {"b1_g_k4_class": "乙", "b1_g_k4_issue_no": "00999", "b1_g_o6_governor": "架空県", "b1_tel": "99-9999-9999",
                      "b1_g_k1_issue_no": ""} and r["ledger"]["differs"] == ["b1_tel"] and not r["value_issues"], rows)
    bad_led = copy.deepcopy(led); bad_led["inspectors"].append(dict(led["inspectors"][0], id="I009")); bad_led["inspectors"][0]["qualifications"]["x_9"] = {}
    errs = fk.validate_ledger(bad_led)
    try:
        package.assemble({"package_id": "V5", "sheets": [{"key": "a", "definition": k11, "data": {}}], "ledgers": {"inspectors": bad_led}}, p("v5.pdf"))
        stopped = False
    except package.PackageError:
        stopped = True
    _run_case("I5 台帳の形が違う（同姓同名・知らない資格）", "台帳の確かめで止め、パッケージを作らない", f"{errs[:2]} 停止 {stopped}",
              any("氏名の重複" in e for e in errs) and any("x_9" in e for e in errs) and stopped, rows)

    # X1〜X4: 記号を図形で描く（symbol_marks、バトン 3(c)）
    MK = {"○": {"kind": "circle", "size": 0.7, "line_width": 0.5}, "／": {"kind": "slash", "inset": 0.1, "line_width": 0.5},
          "×": {"kind": "cross", "inset": 0.15, "line_width": 0.5}}
    dm = copy.deepcopy(t); dm["symbol_marks"] = {"coord_status": "確定", "source": "selftest", "marks": MK}
    r = fk.generate(dm, {"judge_1": "○", "judge_2": "／"}, p("x1.pdf"))
    w = widgets(p("x1.pdf"))
    a1, a2 = _ap_ops(w["judge_1"]), _ap_ops(w["judge_2"])
    _run_case("X1 記号を図形で描く（確定の symbol_marks）", "○ は円（曲線、文字なし）、／ は斜線。値（/V）は文字のまま",
              f"○: c {a1.count(' c')}・Tj {a1.count('Tj')}／／: l {a2.count(' l')}・Tj {a2.count('Tj')}／V {str(w['judge_1']['/V'])} drawn {r['symbol_marks']['drawn']}",
              a1.count(" c") == 4 and "Tj" not in a1 and a2.count(" l") == 1 and "Tj" not in a2 and str(w["judge_1"]["/V"]) == "○"
              and r["symbol_marks"]["drawn"] == 2, rows)
    dm2 = copy.deepcopy(dm); dm2["symbol_marks"]["coord_status"] = "暫定"
    r = fk.generate(dm2, {"judge_1": "○"}, p("x2.pdf"))
    _run_case("X2 形が暫定", "図形にせず文字で描く（測っていない形で描かない）", f"Tj {_ap_ops(widgets(p('x2.pdf'))['judge_1']).count('Tj')} drawn {r['symbol_marks']['drawn']}",
              "Tj" in _ap_ops(widgets(p("x2.pdf"))["judge_1"]) and r["symbol_marks"]["drawn"] == 0, rows)
    # 原本に見立てた PDF（ページの中身に円と斜線を描く）から形を測り直す
    c = canvas.Canvas(p("x3.pdf"), pagesize=tuple(t["page_size"]))
    for fid, kind in (("judge_1", "○"), ("judge_2", "／")):
        fx = next(x for x in t["fields"] if x["id"] == fid)
        for sh in fk.mark_shapes(MK[kind], fx["rect"]):
            c.setLineWidth(sh[5])
            if sh[0] == "E":
                c.ellipse(sh[1] - sh[3], sh[2] - sh[4], sh[1] + sh[3], sh[2] + sh[4])
            else:
                c.line(*sh[1:5])
    c.save()
    mm = fk.marks_measure(p("x3.pdf"), t)
    pr = mm["proposal"]["marks"]
    _run_case("X3 原本の円・斜線を測って形の案を出す", "大きさ・線幅を測り直せる（案は暫定）", f"{pr} {mm['proposal']['coord_status']}",
              abs(pr["○"]["size"] - 0.7) < 0.01 and abs(pr["／"]["inset"] - 0.1) < 0.01 and pr["○"]["line_width"] == 0.5
              and mm["proposal"]["coord_status"] == "暫定", rows)
    dm3 = copy.deepcopy(dm); dm3["symbol_marks"]["marks"]["○"] = {"kind": "circle", "size": 3}
    errs = fk.validate_definition(dm3)
    _run_case("X4 形の指定の誤り", "validate_definition が止める", f"{errs}", any("size" in e for e in errs) and any("line_width" in e for e in errs), rows)

    # Y1〜Y4: 名簿（CSV）から点検者台帳を作る（ledger_import.py）。架空の名簿
    import ledger_import as li
    import tempfile as _tf
    ydir = _tf.mkdtemp(prefix="yego-ledger-")   # リポジトリの外（台帳の出力先の制限に合わせる）
    roster = "社員番号,氏名,在籍,甲1 番号,甲1 別,メモ\nE01,架空 一郎,在籍,00123,甲,x\nE02,架空 二郎,退職,,,\n,,,,,\n"
    open(os.path.join(ydir, "r.csv"), "wb").write(roster.encode("cp932"))
    ymap = {"company": {"name": "架空防災"}, "columns": {"社員番号": "id", "氏名": "name", "在籍": "active",
            "甲1 番号": "qualifications.g_k1.issue_no", "甲1 別": "qualifications.g_k1.class"}}
    led, rep = li.convert(li.read_rows(os.path.join(ydir, "r.csv")), ymap)
    pp = {x["name"]: x for x in led["inspectors"]}
    _run_case("Y1 名簿（Shift_JIS の CSV）から台帳", "対応表の列だけ読み、退職は active: false、資格は入れ子、使わない列は記録",
              f"{led['inspectors']} unused {rep['unused_columns']} errors {rep['errors']}",
              not rep["errors"] and pp["架空 一郎"]["qualifications"]["g_k1"] == {"issue_no": "00123", "class": "甲"}
              and pp["架空 二郎"]["active"] is False and pp["架空 一郎"]["id"] == "E01" and rep["unused_columns"] == ["メモ"], rows)
    bad = dict(ymap, columns=dict(ymap["columns"], **{"乙6 番号": "qualifications.g_o6.issue_no"}))
    json.dump(bad, open(os.path.join(ydir, "bad.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rc = li.main([os.path.join(ydir, "r.csv"), "--map", os.path.join(ydir, "bad.json"), "-o", os.path.join(ydir, "out.json")])
    _run_case("Y2 対応表の列が名簿に無い", "止めて台帳を書き出さない（一部だけの台帳を作らない）", f"rc {rc} 書き出し {os.path.exists(os.path.join(ydir, 'out.json'))}",
              rc == 1 and not os.path.exists(os.path.join(ydir, "out.json")), rows)
    json.dump(ymap, open(os.path.join(ydir, "m.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rc = li.main([os.path.join(ydir, "r.csv"), "--map", os.path.join(ydir, "m.json"), "-o", os.path.join(REPO, "docs", "inspectors.json")])
    _run_case("Y3 出力先がリポジトリの中", "個人情報なので書き出さずに止める", f"rc {rc} 書き出し {os.path.exists(os.path.join(REPO, 'docs', 'inspectors.json'))}",
              rc == 2 and not os.path.exists(os.path.join(REPO, "docs", "inspectors.json")), rows)
    dup = "氏名\n架空 一郎\n架空 一郎\n"
    open(os.path.join(ydir, "d.csv"), "w", encoding="utf-8").write(dup)
    led, rep = li.convert(li.read_rows(os.path.join(ydir, "d.csv")), {"columns": {"氏名": "name"}})
    _run_case("Y4 同姓同名・知らない項目", "台帳の確かめで止める", f"{rep['errors']} {li.check_map({'columns': {'x': 'qualifications.g_k9.issue_no'}})}",
              any("氏名の重複" in e for e in rep["errors"]) and li.check_map({"columns": {"x": "qualifications.g_k9.issue_no"}}), rows)
    shutil.rmtree(ydir)

    # Z1〜Z3: 原本フォルダの様式の数え上げ（census.py）。架空の PDF（物件名・住所の行を混ぜる）
    import census as cs
    from reportlab.pdfgen import canvas as _cv
    from reportlab.pdfbase import pdfmetrics as _pm
    from reportlab.pdfbase.ttfonts import TTFont as _TT
    _pm.registerFont(_TT("ZG", fk.DEFAULT_TTF))
    zdir = _tf.mkdtemp(prefix="yego-census-")
    def _zpdf(name, pages):
        c = _cv.Canvas(os.path.join(zdir, name), pagesize=(595.2, 841.68))
        for lines in pages:
            c.setFont("ZG", 10)
            for k, t in enumerate(lines):
                c.drawString(40, 800 - 14 * k, t)
            c.showPage()
        c.save()
    _zpdf("架空ビル_点検.pdf", [["別記様式第１１ 自動火災報知設備（その１）", "名称 架空ビル 所在地 架空県1-2-3"],
                               ["別記様式第１１ 自動火災報知設備（その２）", "電話 000-0000-0000"]])
    _zpdf("架空マンション.pdf", [["別記様式第16", "誘導灯及び誘導標識点検票", "点検者 架空 一郎"], ["メモだけのページ"]])
    zout = os.path.join(zdir, "out")
    rc = cs.main([zdir, "-o", zout])
    zs = json.load(open(os.path.join(zout, "census-summary.json"), encoding="utf-8"))
    got = {(x["form"], x["title"]): (x["files"], x["pages"]) for x in zs["forms"]}
    _run_case("Z1 様式番号と様式名で数える", "全角数字・空白をならし、番号と見出しごとにファイル数・ページ数", f"rc {rc} {got}",
              rc == 0 and got.get(("別記様式第11", "自動火災報知設備（その1）")) == (1, 1) and got.get(("別記様式第16", "誘導灯及び誘導標識点検票")) == (1, 1)
              and got.get(("（様式番号なし）", "（様式名なし）")) == (1, 1), rows)
    alltxt = "".join(open(os.path.join(zout, f), encoding="utf-8-sig").read() for f in os.listdir(zout))
    leak = [w for w in ("架空ビル", "架空マンション", "架空県", "000-0000", "架空 一郎", "架空一郎", "メモ") if w in alltxt]
    _run_case("Z2 物件名・住所・氏名・ファイル名を出さない", "様式番号と様式名だけ", f"漏れ {leak}", not leak, rows)
    rc2 = cs.main([os.path.join(REPO, "results"), "-o", zout])
    _run_case("Z3 原本のフォルダがリポジトリの中", "数えずに止める", f"rc {rc2}", rc2 == 2, rows)
    shutil.rmtree(zdir)

    # W1〜W2: measure の要約を人が読める表にまとめる（バトン 3(d)）
    import measure_report as mr
    rdir = os.path.join(outdir, "r-tmp"); os.makedirs(rdir, exist_ok=True)
    shutil.copy(p("baseline-measure.csv"), os.path.join(rdir, "base.csv"))
    sm = json.load(open(p("baseline-summary.json"), encoding="utf-8"))["measure"]
    json.dump(sm, open(os.path.join(rdir, "base-summary.json"), "w", encoding="utf-8"))
    sm2 = copy.deepcopy(sm); sm2["lines"]["matched"] += 1; sm2["chars"]["x"]["max_pt"] = 0.5
    json.dump(sm2, open(os.path.join(rdir, "bad-summary.json"), "w", encoding="utf-8"))
    shutil.copy(p("baseline-measure.csv"), os.path.join(rdir, "bad.csv"))
    rows_r, det, _ = mr.build([rdir])
    md = mr.render(rows_r, det, [])
    keys = [k for k in det if k.endswith("/base")] + [k for k in det if k.endswith("/bad")]
    rows_r = sorted(rows_r, key=lambda r: r["name"] != "base")
    _run_case("W1 要約と明細から表を作る", "1行ずつ数が入り、合否の語を付けない",
              f"{[(r['name'], r['lines_matched'], r['chars_matched']) for r in rows_r]}",
              len(rows_r) == 2 and rows_r[0]["lines_matched"] == sm["lines"]["matched"] and "合格" not in md.replace("合否は付けていない", "")
              and not det[keys[0]]["mismatch"], rows)
    _run_case("W2 明細と要約が合わない", "合わないことを表に出す（明細を黙って使わない）", f"{det[keys[1]]['mismatch']}",
              len(det[keys[1]]["mismatch"]) == 2 and "明細と要約が合わない" in md, rows)
    shutil.rmtree(rdir)

    # E1: 全型で全欄が編集可能（ReadOnly を立てない。lock: true の明示が無い限り）
    res = []
    for fid, path in lat.items():
        dd = fk.load(path)
        fk.generate(dd, {}, p("e1.pdf"))
        ro = [n for n, wd in widgets(p("e1.pdf")).items() if int(wd.get("/Ff", 0)) & 1]
        res.append((fid, len(ro)))
    d = copy.deepcopy(t); d["fields"][0]["lock"] = True
    fk.generate(d, {}, p("e1b.pdf"))
    locked = int(widgets(p("e1b.pdf"))[d["fields"][0]["id"]].get("/Ff", 0)) & 1
    _run_case("E1 全欄が編集可能", "読み取り専用 0（全型）。lock: true を明示した欄だけ読み取り専用", f"{res} lock→{locked}",
              all(n == 0 for _, n in res) and locked == 1, rows)


def run(outdir: str) -> int:
    os.makedirs(outdir, exist_ok=True)
    defn = fk.load(DUMMY_DEF)
    data = fk.load(DUMMY_DATA)
    errs = fk.validate_definition(defn)
    assert not errs, errs
    p = lambda n: os.path.join(outdir, n)
    rows: list[dict] = []

    # 擬似原本: Print To PDF 風（線を細い塗り矩形）＋ 記入値を文字として焼き込み
    orig_def = dict(defn, line_style="thin_rect")
    fk._draw_static(orig_def, p("orig.pdf"), fk.DEFAULT_TTF, flat_values=data)

    # 基準: 抽出 → 定義 → 再生成 → 実測
    d2 = roundtrip_definition(defn, p("orig.pdf"))
    json.dump(d2, open(p("TEST-A4.extracted-definition.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rep = fk.generate(d2, data, p("gen.pdf"))
    base = fk.measure(p("orig.pdf"), p("gen.pdf"), d2, csv_path=p("baseline-measure.csv"))
    json.dump({"generate": rep, "measure": base}, open(p("baseline-summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L, C, F = base["lines"], base["chars"], base["fields"]
    _run_case("T0 基準(異常なし)・罫線", "対応率100%・位置誤差0", f"matched {L['matched']}/{L['orig']} missing {L['missing_in_gen']} extra {L['extra_in_gen']} pos {L['pos']}",
              L["matched"] == L["orig"] == L["gen"] and L["pos"].get("max_pt", 1) < 1e-3, rows)
    _run_case("T0 基準(異常なし)・固定文字", "対応率100%・位置誤差0、記入文字は除外", f"matched {C['matched']}/{C['orig_fixed']} excluded {C['orig_in_fields_excluded']} x {C['x'].get('max_pt')} y {C['y'].get('max_pt')}",
              C["matched"] == C["orig_fixed"] and C["missing_in_gen"] == 0 and C["x"].get("max_pt", 1) < 1e-3 and C["y"].get("max_pt", 1) < 1e-3 and C["orig_in_fields_excluded"] > 0, rows)
    _run_case("T0 基準(異常なし)・欄", "罫線干渉0", f"fields {F['n']} interfering {F['interfering']}", F["interfering"] == 0 and F["n"] == rep["fields_created"], rows)

    # 生成 PDF のフィールドを第三者ツール(pypdf)で読み、値と型を確かめる
    fields = PdfReader(p("gen.pdf")).get_fields()
    mismatch = [k for k, v in data.items() if k in fields and v and str(fields[k].get("/V")) != str(v)
                and not any(i["id"] == k for i in rep["value_issues"])]
    _run_case("T1 フィールドの値の読み戻し", "全欄一致", f"fields {len(fields)} mismatch {mismatch}", not mismatch and len(fields) == rep["fields_created"], rows)

    # T2: 見た目の確認（ラスタ化し、値のある欄の中に描画があるか）。値が見えない欠陥を捕まえる
    ink = field_ink(p("gen.pdf"), d2)
    blank = [k for k, v in ink.items() if data.get(k) and not any(i["id"] == k for i in rep["value_issues"]) and v < 0.002]
    _run_case("T2 欄の値が画面に表示される", "値のある全欄で描画あり", f"ink<0.2%: {blank}", not blank, rows)

    # A1: 再生成側の水平線を 0.5pt ずらす
    d = copy.deepcopy(d2); k = next(i for i, l in enumerate(d["lines"]) if l[0] == "h"); d["lines"][k][1] += 0.5
    fk.generate(d, data, p("a1.pdf")); s = fk.measure(p("orig.pdf"), p("a1.pdf"), d)
    _run_case("A1 罫線1本を0.5ptずらす", "位置誤差max=0.5pt", f"pos {s['lines']['pos']}", abs(s["lines"]["pos"]["max_pt"] - 0.5) < 0.01, rows)

    # A2: 再生成側の罫線を1本欠落させる
    d = copy.deepcopy(d2); del d["lines"][3]
    fk.generate(d, data, p("a2.pdf")); s = fk.measure(p("orig.pdf"), p("a2.pdf"), d)
    _run_case("A2 罫線1本を欠落", "原本にあり再生成に無い≥1", f"missing {s['lines']['missing_in_gen']}", s["lines"]["missing_in_gen"] >= 1, rows)

    # A3: 欄の枠を広げて罫線をまたがせる
    d = copy.deepcopy(d2); f = next(x for x in d["fields"] if x["id"] == "remarks"); f["rect"][3] += 14
    fk.generate(d, data, p("a3.pdf")); s = fk.measure(p("orig.pdf"), p("a3.pdf"), d)
    _run_case("A3 欄が罫線をまたぐ", "罫線干渉≥1", f"interfering {s['fields']['interfering']}", s["fields"]["interfering"] >= 1, rows)

    # A4: 原本が別寸法（595×880、システム生成系に混在する寸法）
    od = dict(orig_def, page_size=[595, 880])
    fk._draw_static(od, p("a4-orig.pdf"), fk.DEFAULT_TTF, flat_values=data)
    s = fk.measure(p("a4-orig.pdf"), p("gen.pdf"), d2)
    _run_case("A4 用紙寸法の違い(595×880)", "寸法差を検出（別版として安全停止）", f"page_size {s['page_size']}", s["page_size"]["d_max_pt"] > 1, rows)

    # A5: 座標未確定の欄
    d = copy.deepcopy(d2); next(x for x in d["fields"] if x["id"] == "address")["coord_status"] = "未確定"
    r = fk.generate(d, data, p("a5.pdf")); names = PdfReader(p("a5.pdf")).get_fields() or {}
    _run_case("A5 座標未確定の欄", "フィールドを作らない", f"skipped {[x['id'] for x in r['fields_skipped']]} in_pdf {'address' in names}",
              "address" not in names and any(x["id"] == "address" for x in r["fields_skipped"]), rows)

    # A6: 備考欄の容量超過
    dd = dict(data, remarks="あ" * 200)
    r = fk.generate(d2, dd, p("a6.pdf")); v = PdfReader(p("a6.pdf")).get_fields()["remarks"].get("/V")
    _run_case("A6 備考の容量超過", "警告を記録し値を入れない（黙って縮小しない）", f"issues {[x['issues'] for x in r['value_issues'] if x['id']=='remarks']} value_len {len(str(v or ''))}",
              any(x["id"] == "remarks" for x in r["value_issues"]) and not v, rows)

    # A7: 固定文字を 1pt ずらす
    d = copy.deepcopy(d2); d["chars"][0]["x"] += 1.0
    fk.generate(d, data, p("a7.pdf")); s = fk.measure(p("orig.pdf"), p("a7.pdf"), d)
    _run_case("A7 固定文字1字を1ptずらす", "文字x誤差max=1.0pt", f"x {s['chars']['x']}", abs(s["chars"]["x"]["max_pt"] - 1.0) < 0.01, rows)

    # A8: 未知の入力形式（写真など）
    d = copy.deepcopy(d2); d["fields"][0]["input_type"] = "写真"
    r = fk.generate(d, data, p("a8.pdf"))
    _run_case("A8 未知の入力形式", "フィールドを作らず理由を記録", f"skipped {r['fields_skipped']}", any("未知" in x["reason"] for x in r["fields_skipped"]), rows)

    # A9: 記号欄に許容外の値
    dd = dict(data, judge_1="良")
    r = fk.generate(d2, dd, p("a9.pdf"))
    _run_case("A9 記号欄に許容外の値", "許容値外として記録", f"issues {[x for x in r['value_issues'] if x['id']=='judge_1']}", any(x["id"] == "judge_1" for x in r["value_issues"]), rows)

    # A10: 線の太さだけ違う（0.5pt → 1.0pt）
    d = copy.deepcopy(d2); d["lines"][0][4] = d["lines"][0][4] + 0.5
    fk.generate(d, data, p("a10.pdf")); s = fk.measure(p("orig.pdf"), p("a10.pdf"), d)
    _run_case("A10 罫線1本の太さ+0.5pt", "太さ誤差max≈0.5pt", f"width {s['lines']['width']}", abs(s["lines"]["width"]["max_pt"] - 0.5) < 0.05, rows)

    # A11: 値はあるが外観（描画）が無い PDF ＝ 初回試作で実際に起きた欠陥（非埋め込みフォントで値が見えない）
    fk.generate(d2, {}, p("a11.pdf"))  # 外観なしの PDF を作り、期待値は data のまま比べる
    ink = field_ink(p("a11.pdf"), d2)
    blank = [k for k, v in ink.items() if data.get(k) and v < 0.002]
    _run_case("A11 欄の値が描画されない", "描画の無い欄を検出", f"検出 {len(blank)} 欄", len(blank) >= 10, rows)

    run_package(outdir, rows)
    run_rules(outdir, rows, d2, data)
    run_layout(outdir, rows)

    with open(p("selftest-results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["case", "expect", "observed", "result"]); w.writeheader(); w.writerows(rows)
    for n in os.listdir(outdir):  # 異常ケースの中間 PDF は残さない（基準の orig/gen のみ残す）
        if n.endswith(".pdf") and n not in ("orig.pdf", "gen.pdf", "package.pdf"):
            os.remove(p(n))
    fails = sum(r["result"] == "FAIL" for r in rows)
    print(f"\n{len(rows) - fails}/{len(rows)} PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    import sys
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "results", "formkit-selftest")))
