// node vectors_run.js vectors.json：用 demo/web/guard_rules.js 跑每一筆向量，印出不一致的筆。test_vectors.py 會叫。
const fs = require("fs"), path = require("path");
process.env.TZ = process.env.TZ || "Asia/Taipei";
const G = require(path.join(__dirname, "..", "..", "demo", "web", "guard_rules.js"));
const ISO = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$/;
const p2 = n => String(n).padStart(2, "0");
const iso = d => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
const revive = x => typeof x === "string" && ISO.test(x) ? new Date(x) : Array.isArray(x) ? x.map(revive)
  : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, revive(v)])) : x;
const dump = x => x instanceof Date ? iso(x) : Array.isArray(x) ? x.map(dump)
  : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, dump(v)])) : x;
const FN = { parse_rule: G.parseRule, confirm_text: G.confirmText, check: G.check, stricter_or_same: G.stricterOrSame,
             request_change: G.requestChange, status: G.status, owner_confirm: G.ownerConfirm, family: G.family, notify_text: G.notifyText };
// 物件的鍵順序不算，排好再比
const canon = x => JSON.stringify(x, (k, v) => v && typeof v === "object" && !Array.isArray(v)
  ? Object.fromEntries(Object.keys(v).sort().map(k2 => [k2, v[k2]])) : v);
const vec = JSON.parse(fs.readFileSync(process.argv[2], "utf8")), bad = [];
vec.forEach((v, i) => {
  let got;
  try { got = dump(FN[v.fn](...revive(v.args))); }
  catch (e) { if (!(e instanceof G.RuleError)) throw e; got = { error: "RuleError" }; }
  if (canon(got) !== canon(v.want)) bad.push({ i, fn: v.fn, got, want: v.want });
});
process.stdout.write(JSON.stringify({ total: vec.length, bad }));
