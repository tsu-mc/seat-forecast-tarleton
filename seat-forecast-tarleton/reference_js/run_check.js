// Runs the JavaScript reference on expected/population.csv for every scenario in expected/ and
// compares its totals with expected/<scenario>/totals.json.   Usage: node reference_js/run_check.js
const fs = require("fs");
const path = require("path");
const FP = require("./fall_planner_calc.js");

const ROOT = path.join(__dirname, "..");

function parseCsv(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else if (ch !== "\r") cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const [head, ...body] = rows;
  return body.map(r => Object.fromEntries(head.map((h, i) => [h, r[i]])));
}

const pop = parseCsv(fs.readFileSync(path.join(ROOT, "expected", "population.csv"), "utf8"));
let failed = 0;
for (const name of fs.readdirSync(path.join(ROOT, "expected"))) {
  const file = path.join(ROOT, "expected", name, "totals.json");
  if (!fs.existsSync(file)) continue;
  const { scenario: K, terms, totals } = JSON.parse(fs.readFileSync(file, "utf8"));
  // The population as the model reads it (population.csv already has online folded into one campus).
  const rows = pop.map(r => ({ t: terms.indexOf(r.term), col: r.college, dep: r.department, crs: r.course, ttl: r.title,
    typ: r.type, mod: r.modality, cmp: r.campus, lvl: r.level, ses: r.session, enr: +r.enrolled, cap: +r.seats }))
    .filter(r => Object.entries(K.filters).every(([k, v]) => !v || r[k] === v))
    .filter(r => K.labs || r.typ !== "LAB");
  // population.csv is sorted by term and course; the model only uses row order to break ties
  // (which section's college a line shows), so the totals do not depend on it.
  const list = FP.lines(terms.map((_, i) => rows.filter(r => r.t === i)));
  const got = FP.totals(FP.plan(list, { fill: K.fill, growth: K.growth, bump: K.bump, trend: K.trend, maxSwing: 0.25 }));
  const ok = JSON.stringify(got) === JSON.stringify(totals);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}: ${got.toOffer} seats to offer over ${got.lines} lines` + (ok ? "" : `\n     want ${JSON.stringify(totals)}\n     got  ${JSON.stringify(got)}`));
}
process.exit(failed ? 1 : 0);
