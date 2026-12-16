# 点検者台帳（バトン 3(b)、2026-12-16）

点検者の氏名・住所・資格（交付年月日・交付番号・交付知事・講習受講年月）と、点検会社の名前・電話・住所を
帳票に入れるための台帳。帳票定義は「どの欄に台帳のどの値を入れるか」だけを持ち、値そのものは台帳に置く。

## 守ること

- **台帳は個人情報。リポジトリに入れない。** Git に入れてよいのは架空のダミー
  （`forms/data/test/INSPECTORS.dummy.json`）だけ
- アプリは台帳を**端末の中だけ**（IndexedDB の settings）に置く。書き出すパッケージ仕様にも台帳は入れない
  （台帳から置いた値は各欄の値として入っている）
- 形の違う台帳（知らない項目・知らない資格・氏名や id の重複）は**一部だけ使うことをせず、全体を使わない**。
  理由は formkit では例外（package.py は止まる）、アプリでは取り込み画面に出す

## 形式

```json
{
  "ledger": "inspectors",
  "company": { "name": "…", "tel": "…", "address": "…" },
  "inspectors": [
    {
      "id": "I001", "name": "試験 太郎", "address": "…", "company": "…", "tel": "…",
      "active": true, "note": "…",
      "qualifications": {
        "g_k1": { "class": "甲", "issue_date": "H31年3月18日", "issue_no": "00211", "governor": "試験県", "course_ym": "R7年12月" },
        "k_d1": { "issue_date": "…", "issue_no": "…", "expiry": "…" }
      }
    }
  ]
}
```

| 資格キー | 意味 | 持てる項目 |
|---|---|---|
| `g_tokurui` | 消防設備士 甲種 特類 | issue_date・issue_no・governor・course_ym |
| `g_k1`〜`g_k5` | 消防設備士 甲・乙種 1〜5類 | class（甲／乙）＋上と同じ |
| `g_o6`・`g_o7` | 消防設備士 乙種 6・7類 | issue_date・issue_no・governor・course_ym |
| `k_tokushu`・`k_d1`・`k_d2` | 消防設備点検資格者 特種・第1種・第2種 | issue_date・issue_no・expiry |

- `active: false` の人（退職など）は氏名の選択肢に出ない
- 日付は帳票の欄の書き方（元号の頭文字＋年・月・日）で持つ。欄に入らない値は、ほかの値と同じく入れずに記録する

## 社内の名簿から作る（`tools/formkit/ledger_import.py`）

名簿（CSV・Excel）の列名と台帳の項目を「対応表」で結んで台帳を作る。名簿の形は会社ごとに違うので、推測で列を読まない。

```sh
python3 tools/formkit/ledger_import.py --template -o 対応表.json            # ひな形（列名を名簿に合わせて書き換える）
python3 tools/formkit/ledger_import.py 名簿.csv --map 対応表.json -o <リポジトリの外>/inspectors.json
```

- 対応表にあって名簿に無い列、知らない台帳の項目、台帳の形の誤り（同姓同名など）があれば**書き出さずに止める**
- 名簿にあって対応表に無い列は使わず、記録（`unused_columns`）に出す。氏名の空いた行は飛ばして記録する
- 在籍の列が「退職」「×」などなら `active: false`（値は対応表の `inactive_values` で変えられる）
- **出力先がリポジトリの中なら止める**（forms/data/test/ を除く）。`.gitignore` でも名簿・台帳の名前を除外している
- 文字コードは UTF-8 か Shift_JIS。Excel は openpyxl があれば読む（最初のシート、1行目が列名）
- 試験 Y1〜Y4（selftest）

## 帳票定義の側（`docs/forms/README.md` の欄の項目）

| キー | 意味 |
|---|---|
| `allowed_from: "inspectors.name"` | 選べる値を台帳の在籍者の氏名にする。**台帳が無ければ判定保留**（値は入れない） |
| `from_ledger` | 台帳から入れる値のひな形。`{company.name}`・`{inspector.qualifications.g_k1.issue_no}` など。文字を足せる（`"{company.name} TEL {company.tel}"`）。**どれか1つでも空なら全体を空**にする（半端な値を作らない） |
| `ledger_key` | `{inspector.…}` を使う欄で、どの氏名欄の人かを示す欄 ID |

台帳の値は**空の欄にだけ**入る。データに別の値が入っていればそのまま使い、「台帳と違う」として記録する
（generate の記録 `ledger.differs`、package の `ledger_differs`）。

定義の生成：`tools/formkit/build_defs/ledger_v1.py`（BEKKI-3 v0.3・KOKUJI-01-1 v0.4・KOKUJI-11-1 v0.3）。

## アプリでの扱い

- S1 の「点検者台帳」から取り込む・入れ替える・消す（design に画面が無いため最小限。円卓で確認中）
- 氏名欄は台帳の在籍者のボタンから選ぶ。台帳が無いうちは入力させず、台帳画面へ案内する
- 氏名を選ぶと、その人の住所・資格などを「**引き継ぎ（未確認）**」で置く。確認するまで完了にできない
  （design v2 の「引き継ぎ値は確認する」に合わせた）。氏名を選び直すと、前の人の値で未確認のまま残っているものは消して置き直す
- 会社の欄（点検票の点検者の社名・電話・住所）は物件を作るとき・帳票を開くときに「引き継ぎ」で置く

## 未決（円卓 20261111-ui-open-questions.md）

- 同姓同名の点検者の区別（いまは氏名の重複を台帳の誤りとして止める）
- 資格の有効期限（`expiry`）や講習の期限切れを点検日と照らして止めるか（いまは照らさない）
- 1人あたり十数欄の「引き継ぎ」を1欄ずつ確認させるか、まとめて確認できるようにするか（操作設計はもち）
- 実際の名簿の形（決定事項の一覧 `docs/decisions-pending.md` の B-3）
