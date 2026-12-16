# measure の要約（人が読める表）

`tools/formkit/measure_report.py` が `formkit.py measure` の要約 JSON・明細 CSV から作った表。
**合否は付けていない**（許容誤差は未決：議題2 Q2、事業側の決定事項）。誤差は pt を mm に直して示す（1pt＝0.353mm）。

## 一覧

| 区分 | 測定 | 用紙差 | 罫線 対応/原本 | 罫線 原本のみ／再生成のみ | 罫線位置 最大 mm | 端点 最大 mm | 固定文字 対応/原本 | 文字 原本のみ／再生成のみ | 文字 x・y 最大 mm | 欄 | 罫線と重なる欄 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| formkit-selftest | baseline | 0.000 | 18/18 | 0／0 | 0.000 | 0.000 | 66/66 | 0／0 | 0.000・0.000 | 12 | 0 |
| jihokai | JIHOKAI-BESSHI-hold | 0.000 | 47/52 | 5／0 | 0.000 | 0.000 | 341/341 | 0／0 | 0.000・0.000 | 292 | 0 |
| jihokai | JIHOKAI-BESSHI-src | 0.000 | 47/52 | 5／0 | 0.000 | 0.000 | 341/341 | 0／0 | 0.000・0.000 | 292 | 0 |
| jihokai | JIHOKAI-BESSHI-variant | 0.000 | 46/52 | 6／1 | 0.000 | 7.239 | 193/316 | 123／148 | 0.625・2.031 | 292 | 1 |
| jihokai | KOKUJI-11-1-hold | 0.000 | 61/72 | 11／0 | 0.000 | 0.000 | 438/439 | 1／20 | 0.000・0.000 | 123 | 7 |
| jihokai | KOKUJI-11-1-hold2 | 0.000 | 61/72 | 11／0 | 0.000 | 0.000 | 438/439 | 1／20 | 0.000・0.000 | 123 | 7 |
| jihokai | KOKUJI-11-1-src | 0.000 | 61/71 | 10／0 | 0.000 | 0.000 | 438/438 | 0／20 | 0.000・0.000 | 123 | 6 |
| jihokai | KOKUJI-11-2-hold | 0.000 | 35/47 | 12／0 | 0.000 | 0.000 | 415/415 | 0／36 | 0.000・0.000 | 100 | 8 |
| jihokai | KOKUJI-11-2-hold2 | 0.000 | 35/47 | 12／0 | 0.000 | 0.000 | 415/415 | 0／36 | 0.000・0.000 | 100 | 8 |
| jihokai | KOKUJI-11-2-src | 0.000 | 35/47 | 12／0 | 0.000 | 0.000 | 415/415 | 0／36 | 0.000・0.000 | 100 | 8 |
| jihokai | KOKUJI-11-3-hold | 0.000 | 40/55 | 15／0 | 0.000 | 0.000 | 389/389 | 0／0 | 0.000・0.000 | 85 | 11 |
| jihokai | KOKUJI-11-3-hold2 | 0.000 | 40/51 | 11／0 | 0.000 | 0.000 | 389/389 | 0／0 | 0.000・0.000 | 85 | 7 |
| jihokai | KOKUJI-11-3-src | 0.000 | 40/55 | 15／0 | 0.000 | 0.000 | 389/389 | 0／0 | 0.000・0.000 | 85 | 11 |
| shokaki | KOKUJI-01-1-hold | 0.000 | 60/83 | 23／0 | 0.000 | 0.000 | 410/410 | 0／15 | 0.107・0.125 | 181 | 14 |
| shokaki | KOKUJI-01-1-src | 0.000 | 60/81 | 21／0 | 0.000 | 0.000 | 410/410 | 0／15 | 0.000・0.000 | 181 | 12 |
| shokaki | KOKUJI-01-2-hold | 0.000 | 65/121 | 56／0 | 0.000 | 0.000 | 433/454 | 21／0 | 0.000・0.000 | 214 | 52 |
| shokaki | KOKUJI-01-2-src | 0.000 | 65/101 | 36／0 | 0.000 | 0.000 | 433/470 | 37／0 | 0.000・0.000 | 214 | 32 |
| shokaki | SHOKAKI-KANRI-hold | 0.000 | 52/56 | 4／0 | 0.000 | 0.000 | 73/73 | 0／0 | 0.000・0.000 | 386 | 0 |
| shokaki | SHOKAKI-KANRI-src | 0.000 | 56/60 | 4／0 | 0.825 | 217.226 | 73/73 | 0／0 | 0.000・0.000 | 386 | 1 |
| yoshiki1 | summary-a | 0.000 | 18/22 | 4／0 | 0.000 | 0.000 | 289/289 | 0／3 | 0.000・0.000 | 12 | 0 |
| yoshiki1 | summary-b-holdout | 0.000 | 18/22 | 4／0 | 0.000 | 0.000 | 289/289 | 0／3 | 0.000・0.000 | 12 | 0 |
| yoshiki1 | summary-b-variant | 0.000 | 12/22 | 10／6 | 0.000 | 2.963 | 0/292 | 292／292 | —・— | 12 | 4 |
| yoshiki1 | summary-b-variant-shifted | 0.000 | 18/22 | 4／0 | 0.000 | 0.000 | 289/289 | 0／3 | 0.024・0.000 | 12 | 0 |
| yoshiki23 | BEKKI-2-hold | 0.000 | 21/25 | 4／0 | 0.000 | 0.000 | 187/187 | 0／56 | 0.000・0.000 | 37 | 1 |
| yoshiki23 | BEKKI-2-hold2 | 0.000 | 21/25 | 4／0 | 0.000 | 0.000 | 187/187 | 0／56 | 0.000・0.000 | 37 | 1 |
| yoshiki23 | BEKKI-2-src | 0.000 | 21/25 | 4／0 | 0.000 | 0.000 | 187/187 | 0／56 | 0.000・0.000 | 37 | 1 |
| yoshiki23 | BEKKI-3-hold | 0.000 | 66/70 | 4／0 | 0.000 | 0.000 | 606/606 | 0／200 | 0.000・0.000 | 104 | 2 |
| yoshiki23 | BEKKI-3-hold2 | 0.000 | 66/70 | 4／0 | 0.000 | 0.000 | 606/606 | 0／200 | 0.000・0.000 | 104 | 2 |
| yoshiki23 | BEKKI-3-src | 0.000 | 66/70 | 4／0 | 0.000 | 0.000 | 606/606 | 0／200 | 0.000・0.000 | 104 | 2 |

## 見方

- **罫線 原本のみ**：原本にあって再生成に無い線。原本の装飾・太枠の二重線・曲線の近似などが多い。明細で何の線かを見る
- **文字 再生成のみ**：定義の固定文字のうち原本の同じ位置に無いもの。欄の中の印字（「年 月 日」など）を固定文字に足した型で出る
- **端点**：対応した線の始点・終点の差。線の長さが原本と違う（途中で切れている・つながっている）と大きくなる。位置の誤差とは別に見る
- **罫線と重なる欄**：欄の枠が罫線をまたぐ数（はみ出しの疑い）。2段の欄・印字の間に書く欄は構造上重なることがある
- 「固定文字」の原本の数は、欄の中の記入（顧客の値）を除いた数。除いた数は明細と要約 JSON に残る

## 誤差の大きい順（対応した線・文字、上位 10）

| 測定 | 種類 | ID | 文字 | 誤差 mm |
|---|---|---|---|---|
| shokaki/SHOKAKI-KANRI-src | 線 | v49 |  | 0.825 |
| shokaki/SHOKAKI-KANRI-src | 線 | h36 |  | 0.818 |
| shokaki/SHOKAKI-KANRI-src | 線 | h37 |  | 0.804 |
| shokaki/SHOKAKI-KANRI-src | 線 | v50 |  | 0.783 |
| shokaki/KOKUJI-01-1-hold | 文字 | c54 | 点 | 0.125 |
| shokaki/KOKUJI-01-1-hold | 文字 | c55 | 検 | 0.125 |
| shokaki/KOKUJI-01-1-hold | 文字 | c56 | 項 | 0.125 |
| shokaki/KOKUJI-01-1-hold | 文字 | c57 | 目 | 0.125 |
| shokaki/KOKUJI-01-1-hold | 文字 | c80 | Ｃ | 0.107 |
| yoshiki1/summary-b-variant-shifted | 文字 | c1 | 記 | 0.024 |

## 測定ごとの明細（片方にしか無いもの・重なる欄）

### formkit-selftest/baseline

- 要約：`results/formkit-selftest/baseline-summary.json`・明細：`results/formkit-selftest/baseline-measure.csv`
- 片方にしか無いもの・重なる欄はなし

### jihokai/JIHOKAI-BESSHI-hold

- 要約：`results/jihokai/JIHOKAI-BESSHI-hold-summary.json`・明細：`results/jihokai/JIHOKAI-BESSHI-hold.csv`
- 原本にだけある罫線 5 本：h0（横 1.68, 0.0〜595.32）、h25（横 841.92, 0.0〜595.32）、v26（縦 0.0, 1.68〜841.92）、v49（縦 507.42, 354.84〜364.56）、v51（縦 595.32, 1.68〜841.92）

### jihokai/JIHOKAI-BESSHI-src

- 要約：`results/jihokai/JIHOKAI-BESSHI-src-summary.json`・明細：`results/jihokai/JIHOKAI-BESSHI-src.csv`
- 原本にだけある罫線 5 本：h0（横 1.68, 0.0〜595.32）、h25（横 841.92, 0.0〜595.32）、v26（縦 0.0, 1.68〜841.92）、v49（縦 507.42, 354.84〜364.56）、v51（縦 595.32, 1.68〜841.92）

### jihokai/JIHOKAI-BESSHI-variant

- 要約：`results/jihokai/JIHOKAI-BESSHI-variant-summary.json`・明細なし

### jihokai/KOKUJI-11-1-hold

- 要約：`results/jihokai/KOKUJI-11-1-hold-summary.json`・明細なし

### jihokai/KOKUJI-11-1-hold2

- 要約：`results/jihokai/KOKUJI-11-1-hold2-summary.json`・明細なし

### jihokai/KOKUJI-11-1-src

- 要約：`results/jihokai/KOKUJI-11-1-src-summary.json`・明細：`results/jihokai/KOKUJI-11-1-src.csv`
- 原本にだけある罫線 10 本：h0（横 -0.0, 0.0〜585.84）、h3（横 190.74, 329.88〜339.6）、h7（横 234.66, 329.88〜339.6）、h44（横 841.92, 0.0〜585.84）、v45（縦 0.0, -0.0〜841.92）、v58（縦 334.74, 200.28〜210.0）、v59（縦 334.74, 244.2〜253.92）、v60（縦 334.74, 258.96〜268.68）、v61（縦 334.74, 273.36〜283.08）、v70（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 20 字：第年月日～年月日社名ＴＥＬ氏名住所ＶＶＡ
- 罫線と重なる欄 6：rcv_fire_analog_judge、rcv_fire_2signal_judge、rcv_fire_other_judge、rcv_caution_judge、rcv_temp_setting_judge、rcv_detector_display_judge

### jihokai/KOKUJI-11-2-hold

- 要約：`results/jihokai/KOKUJI-11-2-hold-summary.json`・明細：`results/jihokai/KOKUJI-11-2-hold.csv`
- 原本にだけある罫線 12 本：h0（横 -0.0, 0.0〜585.84）、h13（横 467.94, 329.88〜339.6）、h15（横 492.06, 329.88〜339.6）、h18（横 539.58, 329.88〜339.6）、h22（横 611.58, 329.88〜339.6）、h31（横 841.92, 0.0〜585.84）、v32（縦 0.0, -0.0〜841.92）、v39（縦 334.74, 200.28〜210.0）、v40（縦 334.74, 510.96〜520.68）、v41（縦 334.74, 582.6〜592.32）、v42（縦 334.74, 630.48〜640.2）、v46（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 36 字：差動定温(再)熱アナログイオン光電アナログ赤外線紫外線一斉区分相互再鳴動
- 罫線と重なる欄 8：det_heat_dist_air_judge、det_heat_dist_thermo_judge、det_heat_line_judge、det_smoke_separated_judge、det_flame_judge、det_multi_judge、det_remote_test_judge、sound_2signal_judge

### jihokai/KOKUJI-11-2-hold2

- 要約：`results/jihokai/KOKUJI-11-2-hold2-summary.json`・明細：`results/jihokai/KOKUJI-11-2-hold2.csv`
- 原本にだけある罫線 12 本：h0（横 -0.0, 0.0〜585.84）、h13（横 467.94, 329.88〜339.6）、h15（横 492.06, 329.88〜339.6）、h18（横 539.58, 329.88〜339.6）、h22（横 611.58, 329.88〜339.6）、h31（横 841.92, 0.0〜585.84）、v32（縦 0.0, -0.0〜841.92）、v39（縦 334.74, 200.28〜210.0）、v40（縦 334.74, 510.96〜520.68）、v41（縦 334.74, 582.6〜592.32）、v42（縦 334.74, 630.48〜640.2）、v46（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 36 字：差動定温(再)熱アナログイオン光電アナログ赤外線紫外線一斉区分相互再鳴動
- 罫線と重なる欄 8：det_heat_dist_air_judge、det_heat_dist_thermo_judge、det_heat_line_judge、det_smoke_separated_judge、det_flame_judge、det_multi_judge、det_remote_test_judge、sound_2signal_judge

### jihokai/KOKUJI-11-2-src

- 要約：`results/jihokai/KOKUJI-11-2-src-summary.json`・明細：`results/jihokai/KOKUJI-11-2-src.csv`
- 原本にだけある罫線 12 本：h0（横 -0.0, 0.0〜585.84）、h13（横 467.94, 329.88〜339.6）、h15（横 492.06, 329.88〜339.6）、h18（横 539.58, 329.88〜339.6）、h22（横 611.58, 329.88〜339.6）、h31（横 841.92, 0.0〜585.84）、v32（縦 0.0, -0.0〜841.92）、v39（縦 334.74, 200.28〜210.0）、v40（縦 334.74, 510.96〜520.68）、v41（縦 334.74, 582.6〜592.32）、v42（縦 334.74, 630.48〜640.2）、v46（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 36 字：差動定温(再)熱アナログイオン光電アナログ赤外線紫外線一斉区分相互再鳴動
- 罫線と重なる欄 8：det_heat_dist_air_judge、det_heat_dist_thermo_judge、det_heat_line_judge、det_smoke_separated_judge、det_flame_judge、det_multi_judge、det_remote_test_judge、sound_2signal_judge

### jihokai/KOKUJI-11-3-hold

- 要約：`results/jihokai/KOKUJI-11-3-hold-summary.json`・明細：`results/jihokai/KOKUJI-11-3-hold.csv`
- 原本にだけある罫線 15 本：h0（横 -0.0, 0.0〜585.84）、h9（横 499.26, 329.52〜339.24）、h11（横 524.82, 329.52〜339.24）、h13（横 550.02, 329.52〜339.24）、h15（横 575.58, 329.52〜339.24）、h18（横 626.7, 329.52〜339.24）、h20（横 651.9, 329.52〜339.24）、h22（横 677.1, 329.52〜339.24）、h24（横 702.3, 329.52〜339.24）、h26（横 727.5, 329.52〜339.24）、h28（横 752.7, 329.52〜339.24）、h30（横 777.9, 329.52〜339.24）…
- 罫線と重なる欄 11：auto_battery_judge、auto_fire_display_judge、auto_caution_display_judge、auto_control_judge、auto_detector_judge、auto_circuit_judge、auto_wireless_judge、comp_simultaneous_judge、comp_sensitivity_judge、comp_sound_pressure_judge、comp_overall_judge

### jihokai/KOKUJI-11-3-hold2

- 要約：`results/jihokai/KOKUJI-11-3-hold2-summary.json`・明細：`results/jihokai/KOKUJI-11-3-hold2.csv`
- 原本にだけある罫線 11 本：h0（横 -0.0, 0.0〜585.84）、h14（横 626.7, 329.52〜339.24）、h16（横 651.9, 329.52〜339.24）、h18（横 677.1, 329.52〜339.24）、h20（横 702.3, 329.52〜339.24）、h22（横 727.5, 329.52〜339.24）、h24（横 752.7, 329.52〜339.24）、h26（横 777.9, 329.52〜339.24）、h28（横 841.92, 0.0〜585.84）、v29（縦 0.0, -0.0〜841.92）、v50（縦 585.84, -0.0〜841.92）
- 罫線と重なる欄 7：auto_battery_judge、auto_fire_display_judge、auto_caution_display_judge、auto_control_judge、auto_detector_judge、auto_circuit_judge、auto_wireless_judge

### jihokai/KOKUJI-11-3-src

- 要約：`results/jihokai/KOKUJI-11-3-src-summary.json`・明細：`results/jihokai/KOKUJI-11-3-src.csv`
- 原本にだけある罫線 15 本：h0（横 -0.0, 0.0〜585.84）、h9（横 499.26, 329.52〜339.24）、h11（横 524.82, 329.52〜339.24）、h13（横 550.02, 329.52〜339.24）、h15（横 575.58, 329.52〜339.24）、h18（横 626.7, 329.52〜339.24）、h20（横 651.9, 329.52〜339.24）、h22（横 677.1, 329.52〜339.24）、h24（横 702.3, 329.52〜339.24）、h26（横 727.5, 329.52〜339.24）、h28（横 752.7, 329.52〜339.24）、h30（横 777.9, 329.52〜339.24）…
- 罫線と重なる欄 11：auto_battery_judge、auto_fire_display_judge、auto_caution_display_judge、auto_control_judge、auto_detector_judge、auto_circuit_judge、auto_wireless_judge、comp_simultaneous_judge、comp_sensitivity_judge、comp_sound_pressure_judge、comp_overall_judge

### shokaki/KOKUJI-01-1-hold

- 要約：`results/shokaki/KOKUJI-01-1-hold-summary.json`・明細：`results/shokaki/KOKUJI-01-1-hold.csv`
- 原本にだけある罫線 23 本：h0（横 -0.0, 0.0〜585.84）、h2（横 177.06, 320.52〜330.24）、h4（横 197.58, 192.36〜202.08）、h5（横 197.58, 320.52〜330.24）、h7（横 217.74, 192.36〜202.08）、h8（横 217.74, 320.52〜330.24）、h10（横 238.26, 192.36〜202.08）、h11（横 238.26, 320.52〜330.24）、h13（横 258.42, 192.36〜202.08）、h14（横 258.42, 320.52〜330.24）、h21（横 380.46, 320.52〜330.24）、h27（横 482.34, 320.52〜330.24）…
- 再生成にだけある固定文字 15 字：年月日年月日氏名社名ＴＥＬ住所
- 罫線と重なる欄 14：seismic_kind_A、seismic_judge、used_indicator_kind_A、used_indicator_judge、regulator_kind_A、regulator_judge、safety_valve_kind_A、safety_valve_judge、holder_kind_A、holder_judge、wheel_kind_A、wheel_judge、gas_tube_kind_A、gas_tube_judge

### shokaki/KOKUJI-01-1-src

- 要約：`results/shokaki/KOKUJI-01-1-src-summary.json`・明細：`results/shokaki/KOKUJI-01-1-src.csv`
- 原本にだけある罫線 21 本：h0（横 -0.0, 0.0〜585.84）、h2（横 177.06, 320.52〜330.24）、h4（横 197.58, 192.36〜202.08）、h5（横 197.58, 320.52〜330.24）、h7（横 217.74, 192.36〜202.08）、h8（横 217.74, 320.52〜330.24）、h10（横 238.26, 192.36〜202.08）、h11（横 238.26, 320.52〜330.24）、h13（横 258.42, 192.36〜202.08）、h14（横 258.42, 320.52〜330.24）、h26（横 482.34, 320.52〜330.24）、h32（横 582.06, 226.92〜245.64）…
- 再生成にだけある固定文字 15 字：年月日年月日氏名社名ＴＥＬ住所
- 罫線と重なる欄 12：seismic_kind_A、seismic_judge、regulator_kind_A、regulator_judge、safety_valve_kind_A、safety_valve_judge、holder_kind_A、holder_judge、wheel_kind_A、wheel_judge、gas_tube_kind_A、gas_tube_judge

### shokaki/KOKUJI-01-2-hold

- 要約：`results/shokaki/KOKUJI-01-2-hold-summary.json`・明細なし

### shokaki/KOKUJI-01-2-src

- 要約：`results/shokaki/KOKUJI-01-2-src-summary.json`・明細なし

### shokaki/SHOKAKI-KANRI-hold

- 要約：`results/shokaki/SHOKAKI-KANRI-hold-summary.json`・明細：`results/shokaki/SHOKAKI-KANRI-hold.csv`
- 原本にだけある罫線 4 本：h0（横 -0.0, 0.0〜567.12）、h40（横 841.92, 0.0〜567.12）、v41（縦 0.0, -0.0〜841.92）、v55（縦 567.12, -0.0〜841.92）

### shokaki/SHOKAKI-KANRI-src

- 要約：`results/shokaki/SHOKAKI-KANRI-src-summary.json`・明細：`results/shokaki/SHOKAKI-KANRI-src.csv`
- 原本にだけある罫線 4 本：h0（横 -0.0, 0.0〜567.12）、h42（横 841.92, 0.0〜567.12）、v43（縦 0.0, -0.0〜841.92）、v59（縦 567.12, -0.0〜841.92）
- 罫線と重なる欄 1：r1_model_no

### yoshiki1/summary-a

- 要約：`results/yoshiki1/summary-a.json`・明細：`results/yoshiki1/detail-a.csv`
- 原本にだけある罫線 4 本：h0（横 22.44, 0.0〜589.8）、h13（横 841.92, 0.0〜589.8）、v14（縦 0.0, 22.44〜841.92）、v21（縦 589.8, 22.44〜841.92）
- 再生成にだけある固定文字 3 字：年月日

### yoshiki1/summary-b-holdout

- 要約：`results/yoshiki1/summary-b-holdout.json`・明細：`results/yoshiki1/detail-b-holdout.csv`
- 原本にだけある罫線 4 本：h0（横 22.44, 0.0〜589.8）、h13（横 841.92, 0.0〜589.8）、v14（縦 0.0, 22.44〜841.92）、v21（縦 589.8, 22.44〜841.92）
- 再生成にだけある固定文字 3 字：年月日

### yoshiki1/summary-b-variant

- 要約：`results/yoshiki1/summary-b-variant.json`・明細なし

### yoshiki1/summary-b-variant-shifted

- 要約：`results/yoshiki1/summary-b-variant-shifted.json`・明細：`results/yoshiki1/detail-b-variant-shifted.csv`
- 原本にだけある罫線 4 本：h0（横 22.44, 0.0〜581.4）、h13（横 841.92, 0.0〜581.4）、v14（縦 0.0, 22.44〜841.92）、v21（縦 581.4, 22.44〜841.92）
- 再生成にだけある固定文字 3 字：年月日

### yoshiki23/BEKKI-2-hold

- 要約：`results/yoshiki23/BEKKI-2-hold.json`・明細：`results/yoshiki23/BEKKI-2-hold.csv`
- 原本にだけある罫線 4 本：h0（横 -0.0, 0.0〜585.84）、h13（横 841.92, 0.0〜585.84）、v14（縦 0.0, -0.0〜841.92）、v24（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 56 字：機器点検・総合点検・（設備等設置維持計画による点検）年月日年月日良・不良良・不良良・不良良・不良良・不良良・不良
- 罫線と重なる欄 1：inspect_from

### yoshiki23/BEKKI-2-hold2

- 要約：`results/yoshiki23/BEKKI-2-hold2.json`・明細：`results/yoshiki23/BEKKI-2-hold2.csv`
- 原本にだけある罫線 4 本：h0（横 -0.0, 0.0〜585.84）、h13（横 841.92, 0.0〜585.84）、v14（縦 0.0, -0.0〜841.92）、v24（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 56 字：機器点検・総合点検・（設備等設置維持計画による点検）年月日年月日良・不良良・不良良・不良良・不良良・不良良・不良
- 罫線と重なる欄 1：inspect_from

### yoshiki23/BEKKI-2-src

- 要約：`results/yoshiki23/BEKKI-2-src.json`・明細：`results/yoshiki23/BEKKI-2-src.csv`
- 原本にだけある罫線 4 本：h0（横 -0.0, 0.0〜585.84）、h13（横 841.92, 0.0〜585.84）、v14（縦 0.0, -0.0〜841.92）、v24（縦 585.84, -0.0〜841.92）
- 再生成にだけある固定文字 56 字：機器点検・総合点検・（設備等設置維持計画による点検）年月日年月日良・不良良・不良良・不良良・不良良・不良良・不良
- 罫線と重なる欄 1：inspect_from

### yoshiki23/BEKKI-3-hold

- 要約：`results/yoshiki23/BEKKI-3-hold.json`・明細：`results/yoshiki23/BEKKI-3-hold.csv`
- 原本にだけある罫線 4 本：h0（横 21.36, 0.0〜590.16）、h41（横 841.92, 0.0〜590.16）、v42（縦 0.0, 21.36〜841.92）、v69（縦 590.16, 21.36〜841.92）
- 再生成にだけある固定文字 200 字：年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号…（ほか 140 字）
- 罫線と重なる欄 2：b1_shikaku_note、b2_shikaku_note

### yoshiki23/BEKKI-3-hold2

- 要約：`results/yoshiki23/BEKKI-3-hold2.json`・明細：`results/yoshiki23/BEKKI-3-hold2.csv`
- 原本にだけある罫線 4 本：h0（横 21.36, 0.0〜590.16）、h41（横 841.92, 0.0〜590.16）、v42（縦 0.0, 21.36〜841.92）、v69（縦 590.16, 21.36〜841.92）
- 再生成にだけある固定文字 200 字：年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号…（ほか 140 字）
- 罫線と重なる欄 2：b1_shikaku_note、b2_shikaku_note

### yoshiki23/BEKKI-3-src

- 要約：`results/yoshiki23/BEKKI-3-src.json`・明細：`results/yoshiki23/BEKKI-3-src.csv`
- 原本にだけある罫線 4 本：h0（横 21.36, 0.0〜590.16）、h41（横 841.92, 0.0〜590.16）、v42（縦 0.0, 21.36〜841.92）、v69（縦 590.16, 21.36〜841.92）
- 再生成にだけある固定文字 200 字：年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号年月甲・乙種年月日第号…（ほか 140 字）
- 罫線と重なる欄 2：b1_shikaku_note、b2_shikaku_note

## 元にしたファイル

- `results/formkit-selftest/baseline-summary.json ＋ results/formkit-selftest/baseline-measure.csv`
- `results/jihokai/JIHOKAI-BESSHI-hold-summary.json ＋ results/jihokai/JIHOKAI-BESSHI-hold.csv`
- `results/jihokai/JIHOKAI-BESSHI-src-summary.json ＋ results/jihokai/JIHOKAI-BESSHI-src.csv`
- `results/jihokai/JIHOKAI-BESSHI-variant-summary.json`
- `results/jihokai/KOKUJI-11-1-hold-summary.json`
- `results/jihokai/KOKUJI-11-1-hold2-summary.json`
- `results/jihokai/KOKUJI-11-1-src-summary.json ＋ results/jihokai/KOKUJI-11-1-src.csv`
- `results/jihokai/KOKUJI-11-2-hold-summary.json ＋ results/jihokai/KOKUJI-11-2-hold.csv`
- `results/jihokai/KOKUJI-11-2-hold2-summary.json ＋ results/jihokai/KOKUJI-11-2-hold2.csv`
- `results/jihokai/KOKUJI-11-2-src-summary.json ＋ results/jihokai/KOKUJI-11-2-src.csv`
- `results/jihokai/KOKUJI-11-3-hold-summary.json ＋ results/jihokai/KOKUJI-11-3-hold.csv`
- `results/jihokai/KOKUJI-11-3-hold2-summary.json ＋ results/jihokai/KOKUJI-11-3-hold2.csv`
- `results/jihokai/KOKUJI-11-3-src-summary.json ＋ results/jihokai/KOKUJI-11-3-src.csv`
- `results/shokaki/KOKUJI-01-1-hold-summary.json ＋ results/shokaki/KOKUJI-01-1-hold.csv`
- `results/shokaki/KOKUJI-01-1-src-summary.json ＋ results/shokaki/KOKUJI-01-1-src.csv`
- `results/shokaki/KOKUJI-01-2-hold-summary.json`
- `results/shokaki/KOKUJI-01-2-src-summary.json`
- `results/shokaki/SHOKAKI-KANRI-hold-summary.json ＋ results/shokaki/SHOKAKI-KANRI-hold.csv`
- `results/shokaki/SHOKAKI-KANRI-src-summary.json ＋ results/shokaki/SHOKAKI-KANRI-src.csv`
- `results/yoshiki1/summary-a.json ＋ results/yoshiki1/detail-a.csv`
- `results/yoshiki1/summary-b-holdout.json ＋ results/yoshiki1/detail-b-holdout.csv`
- `results/yoshiki1/summary-b-variant-shifted.json ＋ results/yoshiki1/detail-b-variant-shifted.csv`
- `results/yoshiki1/summary-b-variant.json`
- `results/yoshiki23/BEKKI-2-hold.json ＋ results/yoshiki23/BEKKI-2-hold.csv`
- `results/yoshiki23/BEKKI-2-hold2.json ＋ results/yoshiki23/BEKKI-2-hold2.csv`
- `results/yoshiki23/BEKKI-2-src.json ＋ results/yoshiki23/BEKKI-2-src.csv`
- `results/yoshiki23/BEKKI-3-hold.json ＋ results/yoshiki23/BEKKI-3-hold.csv`
- `results/yoshiki23/BEKKI-3-hold2.json ＋ results/yoshiki23/BEKKI-3-hold2.csv`
- `results/yoshiki23/BEKKI-3-src.json ＋ results/yoshiki23/BEKKI-3-src.csv`
