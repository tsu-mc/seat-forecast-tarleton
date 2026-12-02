// Runs the production page's own model (the SS and FP script blocks inside app/template.html) on a
// payload JSON, the way the page's start() does, for every scenario in expected/, and compares
// totals with expected/<scenario>/totals.json.   Usage: node tools/check_payload.js payload.json
const fs = require("fs"), path = require("path"), vm = require("vm");
const ROOT = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(ROOT, "app", "template.html"), "utf8");
const blocks = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).filter(b => /typeof window/.test(b));
const ctx = { window: {} }; ctx.globalThis = ctx.window; vm.createContext(ctx);
blocks.forEach(b => vm.runInContext(b, ctx));
const SS = ctx.window.SS || ctx.SS, FP = ctx.window.FP || ctx.FP;
if (!SS || !FP) { console.error("model blocks not found", Object.keys(ctx.window)); process.exit(2); }
const V = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const CFG = V.settings, out = CFG.excludeTypes || [], gone = CFG.excludeColleges || [];
const ROWS = FP.onlineCampus(SS.decode(V)).filter(r => !out.includes(r.typ) && !gone.includes(r.col));
console.log(`payload: ${V.rows.length} rows, ${ROWS.length} counted, terms ${V.terms.map(t => t.term + "/" + t.role).join(", ")}, next ${V.next}`);
console.log(`stamp: ${V.dataDates.text}`);
let failed = 0;
for (const name of fs.readdirSync(path.join(ROOT, "expected")).sort()) {
  const file = path.join(ROOT, "expected", name, "totals.json");
  if (!fs.existsSync(file)) continue;
  const { scenario: K, totals } = JSON.parse(fs.readFileSync(file, "utf8"));
  const rows = SS.filter(ROWS, K.filters || {}).filter(r => K.labs || r.typ !== "LAB");
  const list = FP.lines(V.terms.map((_, i) => rows.filter(r => r.t === i)));
  const got = FP.totals(FP.plan(list, { fill: K.fill, growth: K.growth, bump: K.bump, trend: K.trend, maxSwing: CFG.maxSwing }));
  // every line: trend, expected students, seats to offer, sections needed vs expected/<scenario>/forecast.csv
  const want = new Map(fs.readFileSync(path.join(ROOT, "expected", name, "forecast.csv"), "utf8").trim().split("\n").slice(1)
    .map(l => l.match(/("([^"]|"")*"|[^,]*)(,|$)/g).map(c => c.replace(/,$/, "").replace(/^"|"$/g, "").replace(/""/g, '"')))
    .filter(c => c[2] === "line").map(c => [c[0] + " " + c[1], c]));
  let bad = 0;
  for (const c of FP.plan(list, { fill: K.fill, growth: K.growth, bump: K.bump, trend: K.trend, maxSwing: CFG.maxSwing })) {
    const w = want.get(c.crs + " " + c.typ);
    const g = [c.trend, c.expected, c.toOffer, c.sections.n].map(String);
    if (!w || g.join() !== [w[11], w[12], w[13], w[18]].join()) { bad++; if (bad < 4) console.log("   line differs", c.crs, c.typ, g, w && [w[11], w[12], w[13], w[18]]); }
  }
  if (bad || want.size !== list.length) console.log(`   ${bad} lines differ; ${list.length} lines vs ${want.size} expected`);
  const ok = !bad && want.size === list.length && JSON.stringify(got) === JSON.stringify(totals);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}: ${got.toOffer} seats to offer over ${got.lines} lines` + (ok ? "" : `\n     want ${JSON.stringify(totals)}\n     got  ${JSON.stringify(got)}`));
}
process.exit(failed ? 1 : 0);
