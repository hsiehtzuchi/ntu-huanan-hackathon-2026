import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import * as E from "../web/engine.js";

const dir = fileURLToPath(new URL("../web/data/", import.meta.url));
const load = (name) => JSON.parse(readFileSync(dir + name + ".json", "utf8"));

const FALLBACK_EVENTS = [
  { id: "bonus", ages: [18, 70], text: "加班趕專案，年終領了 2 個月", effects: { bonusMonths: 2, health: -5 } },
  { id: "trip", ages: [18, 70], text: "連假出國玩一趟", effects: { cash: -40000, happiness: 6 } },
  { id: "raise", ages: [18, 50], text: "跳槽加薪", effects: { raise: 0.1 } },
  { id: "flu", ages: [30, 70], text: "重感冒住院", effects: { medical: 20000, health: -5 } },
];

function loadEvents() {
  try {
    const ev = load("events");
    const ok = Array.isArray(ev) && ev.length > 0 && ev.every((e) => e.id && Array.isArray(e.ages) && e.effects);
    return ok ? ev : FALLBACK_EVENTS;
  } catch {
    return FALLBACK_EVENTS;
  }
}

const data = { assumptions: load("assumptions"), personas: load("personas"), cards: load("cards"), events: loadEvents() };
const A = data.assumptions;
const persona = (id) => data.personas.find((p) => p.id === id);
const plainYear = (age, z = 0) => ({ age, z, eventId: null, cardId: null });
const close = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

// A state at a given age with overrides, built through the public API.
function stateAt(p, strategy, age, over = {}) {
  return { ...E.createState(p, strategy, A), age, ...over };
}

test("same seed gives identical timeline, different seed differs", () => {
  const p = persona("A");
  assert.deepEqual(E.makeTimeline(7, p, data), E.makeTimeline(7, p, data));
  assert.notDeepEqual(E.makeTimeline(7, p, data), E.makeTimeline(8, p, data));
  const tl = E.makeTimeline(7, p, data);
  assert.equal(tl[0].age, p.age);
  assert.equal(tl.at(-1).age, A.retireAge - 1);
});

test("scripted crash ages get the scripted return", () => {
  const p = persona("A");
  const tl = E.makeTimeline(3, p, data);
  const div = A.market.diversified;
  const at = tl.find((t) => t.cardId === "crash").age;  // 股災卡抽到的年紀，劇本跟著它走
  for (const [age, r] of Object.entries(A.market.scripted)) {
    const y = tl.find((t) => t.age === Number(age) + at - 45);
    close(div.mean - A.inflation + div.sd * y.z, r - A.inflation);
  }
  const strat = E.resolveStrategy("default", p, A);
  const s = stateAt(p, strat, at, { invest: 1_000_000, cash: 500_000 });
  const out = E.simulateYear(s, strat, plainYear(at, tl.find((t) => t.age === at).z), null, data);
  close(out.state.invest, 1_000_000 * (1 + A.market.scripted["45"] - A.inflation));
  const drop = Math.round((A.inflation - A.market.scripted["45"]) * 100);
  assert.ok(out.log.notes.some((n) => n.includes(`下跌 ${drop}%`)));
});

test("interactive loop equals runLife", () => {
  const choices = { invest_start: 1, housing: 0, black_swan: 1, crash: 0, elder_care: 0, marriage: 2, fraud: 2, layoff: 1, hackathon: 0 };
  for (const p of data.personas) {
    for (const key of ["default", "huanan"]) {
      const tl = E.makeTimeline(11, p, data);
      const result = E.runLife(p, key, tl, choices, data);
      const strat = E.resolveStrategy(key, p, A);
      let state = E.createState(p, strat, A);
      const snaps = [E.snapshot(state)];
      const logs = [];
      for (const y of tl) {
        if (state.bankrupt) break;
        const out = E.simulateYear(state, strat, y, y.cardId ? choices[y.cardId] : null, data);
        state = out.state;
        snaps.push(E.snapshot(state));
        logs.push(out.log);
      }
      assert.deepEqual(snaps, result.years);
      assert.deepEqual(logs, result.logs);
      if (!result.bankrupt) assert.equal(result.years.at(-1).age, A.retireAge);
    }
  }
});

test("simulateYear does not mutate its input", () => {
  const p = persona("C");
  const strat = E.resolveStrategy("huanan", p, A);
  const s = stateAt(p, strat, 52, { invest: 300_000 });
  const before = structuredClone(s);
  E.simulateYear(s, strat, { age: 52, z: 1, eventId: null, cardId: "elder_care" }, 0, data);
  E.simulateYear(s, strat, { age: 52, z: 1, eventId: null, cardId: "housing" }, 0, data);
  assert.deepEqual(s, before);
});

test("sellAll happens after the market return and pauses auto-invest", () => {
  const p = persona("A");
  const strat = { ...E.resolveStrategy("huanan", p, A), autoDiscipline: false, emergencyMonths: 0 };
  const z = (A.market.scripted["45"] - A.market.diversified.mean) / A.market.diversified.sd;
  const s = stateAt(p, strat, 45, { invest: 1_000_000, cash: 0 });
  const out = E.simulateYear(s, strat, { age: 45, z, eventId: null, cardId: "crash" }, 0, data);
  const r = A.market.scripted["45"] - A.inflation;
  const investBeforeSell = 1_000_000 * (1 + r) + 12 * strat.autoInvest * (1 + r / 2);
  assert.equal(out.state.invest, 0);
  assert.equal(out.state.pausedUntil, 48);
  assert.ok(out.state.cash >= investBeforeSell - 1, "cash got the post-crash value");
  assert.ok(out.state.cash < 1_000_000, "sold after the crash, not before");
  let st = out.state;
  for (const age of [46, 47]) {
    st = E.simulateYear(st, strat, plainYear(age), null, data).state;
    assert.equal(st.invest, 0, `paused at ${age}`);
  }
  st = E.simulateYear(st, strat, plainYear(48), null, data).state;
  const r0 = A.market.diversified.mean - A.inflation;
  close(st.invest, 12 * strat.autoInvest * (1 + r0 / 2));
});

test("insured medical pays only (1 - coverage)", () => {
  const p = persona("A");
  const A0 = { ...A, insurance: { ...A.insurance, premium: 0 } };
  const d = { ...data, assumptions: A0, events: [{ id: "bill", ages: [0, 99], text: "開刀", effects: { medical: 100_000 } }] };
  const base = { ...E.resolveStrategy("default", p, A0), cashRate: A0.inflation };
  const run = (insured) => {
    const strat = { ...base, insured };
    const s = stateAt(p, strat, 38, { cash: 1_000_000 });
    return E.simulateYear(s, strat, { age: 38, z: 0, eventId: "bill", cardId: null }, null, d).state.cash;
  };
  close(run(true) - run(false), 100_000 * A0.insurance.coverage);
});

test("an event's huanan variant replaces its effects only under autoDiscipline", () => {
  const p = persona("A");
  const d = { ...data, events: [{ id: "rev", ages: [0, 99], text: "循環", effects: { cash: -18_000 }, huanan: { effects: {}, note: "全額扣繳" } }] };
  const base = { ...E.resolveStrategy("default", p, A), cashRate: A.inflation };
  const run = (autoDiscipline) => {
    const strat = { ...base, autoDiscipline };
    const s = stateAt(p, strat, 38, { cash: 1_000_000 });
    return E.simulateYear(s, strat, { age: 38, z: 0, eventId: "rev", cardId: null }, null, d);
  };
  const plain = run(false);
  const hn = run(true);
  close(hn.state.cash - plain.state.cash, 18_000);
  assert.ok(hn.log.notes.includes("全額扣繳"));
  assert.ok(!plain.log.notes.includes("全額扣繳"));
});

test("buyHouse with too little cash borrows from family; mortgage is an annuity", () => {
  const p = persona("A");
  const strat = E.resolveStrategy("default", p, A);
  const s = stateAt(p, strat, 32, { cash: 300_000, invest: 100_000 });
  const out = E.simulateYear(s, strat, { age: 32, z: 0, eventId: null, cardId: "housing" }, 0, data).state;
  const H = A.house;
  const down = H.price * H.downRatio;
  close(out.familyLoan.balance, down - 300_000 - 100_000 - 12 * H.familyPayment);
  assert.equal(out.familyLoan.payment, H.familyPayment);
  const principal = H.price - down;
  const i = H.mortgageRate / 12;
  const n = H.mortgageYears * 12;
  const pmt = (principal * i) / (1 - (1 + i) ** -n);
  close(out.mortgage.payment, pmt);
  close(out.mortgage.balance, principal - (12 * pmt - principal * H.mortgageRate));
  assert.equal(out.renting, false);
  close(out.house, H.price * (1 + H.growth - A.inflation));
});

test("cash shortfall sells investments first, then creates debt", () => {
  const p = persona("A");
  const d = { ...data, events: [{ id: "hit", ages: [0, 99], text: "大筆支出", effects: { cash: -300_000 } }] };
  const strat = { ...E.resolveStrategy("default", p, A), cashRate: A.inflation };
  const s = stateAt(p, strat, 30, { cash: 0, invest: 100_000 });
  const flow = s.monthlyFlow;
  const out = E.simulateYear(s, strat, { age: 30, z: 0, eventId: "hit", cardId: null }, null, d);
  const invested = 100_000 * (1 + A.market.diversified.mean - A.inflation);
  assert.equal(out.state.invest, 0);
  assert.equal(out.state.cash, 0);
  close(out.state.debt, 300_000 - 12 * flow - invested);
  assert.ok(out.log.notes.some((n) => n.includes("被迫賣出投資")));
  assert.ok(out.log.notes.some((n) => n.includes("開始欠債")));
});

test("bankruptcy when debt exceeds 12 months of salary, and runLife stops", () => {
  const p = persona("A");
  const d = { ...data, events: [{ id: "ruin", ages: [0, 99], text: "被詐騙", effects: { cash: -2_000_000 } }] };
  const tl = E.makeTimeline(1, p, d).map((y, k) => (k === 0 ? { ...y, eventId: "ruin", cardId: null } : y));
  const res = E.runLife(p, "default", tl, {}, d);
  assert.equal(res.bankrupt, true);
  assert.equal(res.years.length, 2);
  assert.equal(res.logs[0].kind, "bankrupt");
  assert.match(res.reason, /12 個月薪水/);
  assert.equal(res.rating.grade, "D");
  assert.equal(res.gap, res.target);
  assert.equal(res.rating.title, `${res.endAge} 歲現金流斷裂`);
});

test("rating thresholds S/A/B/C/D", () => {
  const target = 10_000_000;
  const g = (o) => E.rateResult({ target, endAge: 65, bankrupt: false, fiAge: null, liquid: 0, ...o });
  assert.equal(g({ bankrupt: true, endAge: 40 }).grade, "D");
  assert.equal(g({ liquid: 4_999_999 }).grade, "C");
  assert.equal(g({ liquid: 5_000_000 }).grade, "B");
  assert.equal(g({ liquid: 10_000_000, fiAge: 60 }).grade, "A");
  assert.equal(g({ liquid: 12_000_000, fiAge: 59 }).grade, "S");
  assert.equal(g({ liquid: 4_000_000 }).title, "65 歲退休金缺口 600 萬");
  assert.equal(g({ liquid: 12_000_000, fiAge: 50 }).title, "50 歲就財務自由");
});

test("flexible card moves to start age + 1; non-flexible earlier cards are skipped", () => {
  const early = { id: "early", age: 20, title: "早", text: "", options: [{ label: "a", result: "", effects: {} }] };
  const d = { ...data, cards: [...data.cards, early] };
  const tl = E.makeTimeline(5, persona("C"), d);
  const ageOf = (id) => tl.find((y) => y.cardId === id)?.age;
  assert.equal(ageOf("invest_start"), 29);
  assert.equal(ageOf("early"), undefined);
  if (ageOf("housing") !== undefined) assert.ok(ageOf("housing") >= 31 && ageOf("housing") <= 36, "housing 在區間內、離投資啟蒙至少兩年");
  const a = E.makeTimeline(5, persona("A"), d).find((y) => y.cardId === "invest_start").age;
  assert.ok(a >= 25 && a <= 28, "A 的投資啟蒙落在 25 到 28 歲");
  for (const y of tl) if (y.cardId) assert.equal(y.eventId, null);
});

test("autoDiscipline uses huananPick", () => {
  const p = persona("A");
  const strat = E.resolveStrategy("huanan", p, A);
  const s = stateAt(p, strat, 45, { invest: 1_000_000, cash: 1_000_000 });
  const out = E.simulateYear(s, strat, { age: 45, z: 0, eventId: null, cardId: "crash" }, 0, data);
  const card = data.cards.find((c) => c.id === "crash");
  assert.ok(out.state.invest > 0);
  assert.equal(out.state.choices.at(-1).label, card.options[card.huananPick].label);
});

test("debuffs for the three personas", () => {
  const ids = (id) => {
    const p = persona(id);
    return E.debuffs(p, E.resolveStrategy("default", p, A), A).map((d) => d.id);
  };
  for (const x of ["moonlight", "no_insurance"]) assert.ok(ids("A").includes(x), x);
  for (const x of ["glass_cannon", "no_emergency"]) assert.ok(ids("B").includes(x), x);
  assert.ok(ids("C").includes("idle_cash"));
  assert.ok(!ids("A").includes("idle_cash"));
});

test("formatMoney and describeEffects", () => {
  assert.equal(E.formatMoney(1_280_000), "128 萬");
  assert.equal(E.formatMoney(32_000), "3.2 萬");
  assert.equal(E.formatMoney(8_000), "8,000");
  assert.equal(E.formatMoney(-6_000_000), "\u2212600 萬");
  assert.equal(E.describeEffects({ health: -5, cash: 130_000 }), "健康 \u22125、現金 +13 萬");
});

test("card ages are drawn inside their windows, at least two years apart, and vary by seed", () => {
  const seen = new Set();
  for (let seed = 1; seed <= 50; seed++) {
    const tl = E.makeTimeline(seed, persona("A"), data);
    const cards = tl.filter((y) => y.cardId && y.cardId !== "hackathon");
    for (const y of cards) {
      const [lo, hi] = data.cards.find((c) => c.id === y.cardId).ages;
      assert.ok(y.age >= lo && y.age <= hi, `${y.cardId} ${y.age}`);
    }
    for (let i = 1; i < cards.length; i++) assert.ok(cards[i].age - cards[i - 1].age >= 2);
    seen.add(cards.find((y) => y.cardId === "crash").age);
  }
  assert.ok(seen.size > 3, "股災年紀會隨 seed 變");
});

test("odds is deterministic and its counts add up", () => {
  const p = persona("C");
  const choices = { invest_start: 0, housing: 0, black_swan: 0, crash: 0, elder_care: 0 };
  const o = E.odds(p, choices, data, 40);
  assert.deepEqual(o, E.odds(p, choices, data, 40));
  assert.ok(o.win >= 0 && o.win <= 40 && o.bankrupt.default <= 40 && o.bankrupt.huanan <= 40);
  assert.equal(o.bands.default.length, A.retireAge - p.age + 1);
  for (const b of o.bands.huanan) assert.ok(b.p10 <= b.p50 && b.p50 <= b.p90);
  assert.equal(E.peers(p, A).length, 3);
});

test("each life draws cardsPerLife cards with the required ones, and selling half keeps half", () => {
  for (let seed = 1; seed <= 30; seed++) {
    const ids = E.makeTimeline(seed, persona("A"), data).filter((y) => y.cardId && y.cardId !== "hackathon").map((y) => y.cardId);
    // 非必出的卡被前一張擠出年齡區間就跳過，所以最多 cardsPerLife 張
    assert.ok(ids.length <= A.cardsPerLife && ids.length >= 3, `${seed} 抽到 ${ids.length} 張`);
    for (const c of data.cards.filter((k) => k.required)) assert.ok(ids.includes(c.id), `${seed} 缺 ${c.id}`);
  }
  const p = persona("A");
  const strat = E.resolveStrategy("default", p, A);
  const s = stateAt(p, strat, 45, { invest: 1_000_000, cash: 0 });
  const half = data.cards.find((c) => c.id === "crash").options.findIndex((o) => o.effects.sellAll === 0.5);
  const out = E.simulateYear(s, strat, { age: 45, z: 0, eventId: null, cardId: "crash" }, half, data);
  const after = 1_000_000 * (1 + A.market.diversified.mean - A.inflation);
  close(out.state.invest, after / 2, 1);
});

test("achievements read the life record", () => {
  const p = persona("C");
  const tl = E.makeTimeline(9, p, data);
  const holdAll = Object.fromEntries(data.cards.map((c) => [c.id, c.id === "crash" ? 1 : c.id === "fraud" ? 2 : 0]));
  const ids = E.achievements(E.runLife(p, "default", tl, holdAll, data), data).map((a) => a.id);
  assert.ok(ids.includes("diamond"));
  if (tl.some((y) => y.cardId === "fraud")) assert.ok(ids.includes("antifraud"));
});

test("player-set card count and gap: exact count, gap respected, all before retirement", () => {
  for (const [count, gap] of [[8, 4], [4, 6], [8, 1]]) {
    const d = { ...data, assumptions: { ...A, cardsPerLife: count, cardGap: gap, cardsExact: true } };
    for (let seed = 0; seed < 50; seed++) {
      const ages = E.makeTimeline(seed, persona("A"), d).filter((y) => y.cardId && y.cardId !== "hackathon").map((y) => y.age);
      assert.equal(ages.length, count);
      for (let i = 1; i < ages.length; i++) assert.ok(ages[i] - ages[i - 1] >= gap);
      assert.ok(ages.at(-1) < A.retireAge);
    }
  }
});

test("wageFact speaks once when entering an age band", () => {
  const f = E.wageFact(30, 50000, A);
  assert.ok(f && f.fact.includes("30 到 39 歲") && f.url.startsWith("https://"));
  assert.equal(E.wageFact(31, 50000, A), null);
  assert.equal(E.wageFact(22, 50000, A), null);
});

test("the hackathon opening card sits in the first year without shifting anything else", () => {
  for (const p of data.personas) {
    const tl = E.makeTimeline(7, p, data);
    assert.equal(tl[0].cardId, "hackathon");
    assert.equal(tl.filter((y) => y.cardId === "hackathon").length, 1);
  }
});

test("huanan never ends worse than default for the preset personas A, B, C, E", () => {
  const rng = E.makeRng(11);
  for (const id of ["A", "B", "C", "E"]) {
    const p = persona(id);
    for (let seed = 1; seed <= 40; seed++) {
      const tl = E.makeTimeline(seed, p, data);
      const choices = Object.fromEntries(data.cards.map((c) => [c.id, Math.floor(rng() * c.options.length)]));
      const d = E.runLife(p, "default", tl, choices, data);
      const h = E.runLife(p, "huanan", tl, choices, data);
      assert.ok(!h.bankrupt || (d.bankrupt && h.endAge >= d.endAge), `${id} seed ${seed} bankrupt earlier`);
      if (h.bankrupt === d.bankrupt && h.endAge === d.endAge) assert.ok(h.years.at(-1).liquid >= d.years.at(-1).liquid, `${id} seed ${seed}`);
    }
  }
});

test("huanan pays the cheaper loan rate on debt", () => {
  const p = persona("A");
  const st = E.resolveStrategy("huanan", p, A);
  assert.equal(st.debtRate, A.rates.hnLoan);
  assert.equal(E.resolveStrategy("default", p, A).debtRate, A.rates.debt);
});

test("an event whose requires fails is replaced by its timeline alternative", () => {
  const p = persona("A");
  const d = { ...data, events: [
    { id: "tuition", ages: [0, 99], requires: { kids: true }, text: "補習費", effects: { cash: -60_000 } },
    { id: "trip", ages: [0, 99], text: "出國", effects: { cash: -1 } },
  ] };
  const tl = E.makeTimeline(1, p, d);
  const y = tl.find((x) => x.eventId === "tuition");
  assert.equal(y.altEventId, "trip");
  assert.equal(tl.find((x) => x.eventId === "trip").altEventId, null);
  const strat = E.resolveStrategy("default", p, A);
  const run = (over) => E.simulateYear(stateAt(p, strat, y.age, over), strat, y, null, d).log.text;
  assert.match(run({ kids: true }), /^補習費/);
  assert.match(run({}), /^出國/);
});

test("marriage card sets married and kids; requires checks renting and minInvest", () => {
  const p = persona("A");
  const strat = E.resolveStrategy("default", p, A);
  const card = { age: 30, z: 0, eventId: null, cardId: "marriage" };
  const kids = E.simulateYear(stateAt(p, strat, 30), strat, card, 0, data).state;
  assert.ok(kids.married && kids.kids);
  const none = E.simulateYear(stateAt(p, strat, 30), strat, card, 2, data).state;
  assert.ok(none.married && !none.kids);
  assert.ok(E.meetsRequires({ renting: true, minInvest: 300_000 }, { renting: true, invest: 300_000 }));
  assert.ok(!E.meetsRequires({ renting: true }, { renting: false }));
  assert.ok(!E.meetsRequires({ minInvest: 300_000 }, { invest: 299_999 }));
});
