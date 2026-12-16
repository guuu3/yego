#!/bin/sh
# アプリの試験: 様式データと試験ベクトルを formkit から書き出し、判定の一致（JS と Python）と画面の通しを確かめる
set -e
cd "$(dirname "$0")/../.."
python3 tools/formkit/export_app.py
node app/test/conformance.test.mjs
node app/test/e2e.test.cjs
python3 tools/formkit/app_pdf_check.py
