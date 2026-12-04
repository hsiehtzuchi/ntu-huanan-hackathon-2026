// Prints default vs huanan outcomes per persona, seeds 1..5, all-option-0 and all-option-1 choices.
// Usage: node tools/sweep.mjs [maxSeed]
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { runLife, makeTimeline, retireTarget, formatMoney } from "../web/engine.js";

const dir = fileURLToPath(new URL("../web/data/", import.meta.url));
const load = (name) => JSON.parse(readFileSync(dir + name + ".json", "utf8"));
const data = { assumptions: load("assumptions"), personas: load("personas"), events: load("events"), cards: load("cards") };
const maxSeed = Number(process.argv[2] || 5);

const pad = (s, n) => {
  s = String(s);
  const w = [...s].reduce((a, c) => a + (c.charCodeAt(0) > 0x2e80 ? 2 : 1), 0);
  return s + " ".repeat(Math.max(0, n - w));
};
const cell = (r) => `${r.rating.grade} ${pad(formatMoney(r.years.at(-1).liquid), 9)} fi=${pad(r.fiAge ?? "-", 2)} end=${r.endAge}`;

for (const persona of data.personas) {
  console.log(`\n== ${persona.id} ${persona.label}  retireTarget ${formatMoney(retireTarget(persona, data.assumptions))}`);
  console.log(pad("seed opt", 10) + pad("default", 34) + pad("huanan", 34) + "diff");
  for (const opt of [0, 1]) {
    const choices = Object.fromEntries(data.cards.map((c) => [c.id, opt]));
    for (let seed = 1; seed <= maxSeed; seed++) {
      const tl = makeTimeline(seed, persona, data);
      const d = runLife(persona, "default", tl, choices, data);
      const h = runLife(persona, "huanan", tl, choices, data);
      const diff = h.years.at(-1).liquid - d.years.at(-1).liquid;
      console.log(pad(`${seed}    ${opt}`, 10) + pad(cell(d), 34) + pad(cell(h), 34) + formatMoney(diff));
    }
  }
}
