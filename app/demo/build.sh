#!/bin/sh
# 見本（Artifact）用の一式を作る：sh app/demo/build.sh <出力フォルダ>
# 物件と台帳は架空（app/test/trial.cjs を EXPORT_DEMO=app/demo で走らせて作り直せる）
set -e
cd "$(dirname "$0")/.."
OUT="$1"; [ -n "$OUT" ] || { echo "出力フォルダを指定してください"; exit 1; }
rm -rf "$OUT"; mkdir -p "$OUT/data" "$OUT/vendor" "$OUT/demo"
cp core.js pdf.js render.js store.js app.js style.css icon.svg "$OUT/"
cp data/forms.json "$OUT/data/"
gunzip -c vendor/ipag.ttf.gz > "$OUT/vendor/ipag.ttf"   # 見本の配信は .gz を扱わないので展開して置く
cp vendor/IPA_Font_License_v1.0.txt "$OUT/vendor/"
cp demo/demo.js demo/demo.css demo/demo-ledger.json demo/demo-property.json "$OUT/demo/"
cat > "$OUT/index.html" <<'HTML'
<title>yEgo 点検入力の見本</title>
<meta name="claude:search" content="消防設備点検の帳票をスマートフォンで記入し、端末の中で PDF を作るアプリの見本です。物件一覧から帳票を選び、帳票の上の欄を押して判定や数値を入れ、完了・製本して PDF を画面に表示します。データはすべて架空です。">
<meta name="theme-color" content="#1f4e8c">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="demo/demo.css">
<div id="app"><main class="wrap"><p>読み込み中…</p></main></div>
<script src="core.js"></script>
<script src="pdf.js"></script>
<script src="render.js"></script>
<script src="store.js"></script>
<script src="demo/demo.js"></script>
HTML
echo "$OUT"
