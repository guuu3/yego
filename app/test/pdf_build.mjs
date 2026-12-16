// app/pdf.js で PDF を作る（試験用）。 node app/test/pdf_build.mjs <入力.json> <出力.pdf> <報告.json>
// 入力: { package_id, sheets: [{key, form, data, equipment, series}], links }（form は export_app.app_form の形）
import { readFileSync, writeFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
require(path.join(here, "..", "core.js"));
const Pdf = require(path.join(here, "..", "pdf.js"));

const [inp, out, rep] = process.argv.slice(2);
const spec = JSON.parse(readFileSync(inp, "utf8"));
const font = new Uint8Array(gunzipSync(readFileSync(path.join(here, "..", "vendor", "ipag.ttf.gz"))));
const t0 = Date.now();
const { pdf, report } = await Pdf.assemble(spec, font);
report.ms = Date.now() - t0;
writeFileSync(out, pdf);
writeFileSync(rep, JSON.stringify(report, null, 1));
console.log(`${out}: ${pdf.length} bytes, ${report.pages} pages, ${report.fields_total} fields, ${report.ms} ms`);
