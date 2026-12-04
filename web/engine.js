// Money Multiverse deterministic engine. Pure functions, no DOM, no fetch.
// All money is real (today's) NTD; rounding happens only in formatMoney/describeEffects.

const MINUS = "\u2212";
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const sum = (xs) => xs.reduce((a, b) => a + b, 0);

export function makeRng(seed) {
  let a = seed >>> 0;
  return function mulberry32() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function normal(rng) {
  const u1 = rng() || 1e-12;
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

// 關鍵卡在各自的年齡區間（ages）裡照 seed 抽，兩個宇宙共用同一條時間軸；用另一條亂數，市場和日常事件的順序不受影響。
// 卡和卡至少隔 cardGap 年（預設 2）。flexible 的卡起始年齡已經過了就挪到開局後一年；其他已經過了的卡跳過。
// 每一局抽 cardsPerLife 張：required 的一定有，其他從卡池照 seed 抽，再照年齡區間的起點排好。
// cardsExact 是玩家自己指定張數時開的：區間被擠掉的卡改放在最早可以的年紀，只要還沒退休就照樣出現，
// 不然選 8 張可能只出 5 張；預設關掉，彩排過的 seed 結果不變。
function pickCards(rng, cards, A, persona) {
  // 指定張數時先拿掉年紀已經過了的卡，抽到的才真的會出現
  if (A.cardsExact) cards = cards.filter((c) => c.flexible || (c.ages || [c.age, c.age])[1] >= persona.age);
  const want = A.cardsPerLife || cards.length;
  const rest = cards.filter((c) => !c.required);
  const picked = new Set(cards.filter((c) => c.required).map((c) => c.id));
  while (picked.size < want && rest.length) picked.add(rest.splice(Math.floor(rng() * rest.length), 1)[0].id);
  const start = (c) => (c.ages ? c.ages[0] : c.age);
  return cards.filter((c) => picked.has(c.id)).sort((a, b) => start(a) - start(b));
}

function cardAges(seed, persona, cards, A) {
  const rng = makeRng((seed ^ 0x5bd1e995) >>> 0);
  const byAge = new Map();
  let prev = -Infinity;
  const gap = A.cardGap ?? 2;
  for (const card of pickCards(rng, cards, A, persona)) {
    const [lo0, hi] = card.ages || [card.age, card.age];
    if (!card.flexible && hi < persona.age) continue;
    const lo = Math.max(lo0, prev + gap, card.flexible ? persona.age + 1 : persona.age);
    const age = lo <= hi ? lo + Math.floor(rng() * (hi - lo + 1)) : card.flexible || card.required || A.cardsExact ? lo : null;
    if (age === null || age >= A.retireAge) continue;
    byAge.set(age, card.id);
    prev = age;
  }
  return byAge;
}

// 股災劇本（重演 2008 到 2010 年）跟著股災卡抽到的年紀一起移動
function shiftScripted(scripted, cards, byAge) {
  const crash = cards.find((c) => c.id === "crash");
  const at = [...byAge].find(([, id]) => id === "crash")?.[0];
  if (!crash || at === undefined) return scripted;
  return Object.fromEntries(Object.entries(scripted).map(([age, r]) => [Number(age) + at - crash.age, r]));
}

export function makeTimeline(seed, persona, data) {
  const { assumptions: A, events = [], cards = [] } = data;
  const rng = makeRng(seed);
  const div = A.market.diversified;
  // 開場卡（華南黑客松）固定在第一年，不進卡池、不用抽卡的亂數，其他卡的年紀不會因為它改變
  const opening = cards.find((c) => c.opening);
  const cardsByAge = cardAges(seed, persona, cards.filter((c) => !c.opening), A);
  if (opening && !cardsByAge.has(persona.age)) cardsByAge.set(persona.age, opening.id);
  const scripted = shiftScripted(A.market.scripted || {}, cards, cardsByAge);
  const used = new Set();
  // 有前置條件的事件（要有小孩、還在租屋…）先備好一個沒條件的替代事件，當年條件不符就換它。
  // 用另一條亂數，主線的市場和事件跟加這功能之前一模一樣
  const altRng = makeRng((seed ^ 0x2545f491) >>> 0);
  const altUsed = new Set();
  const years = [];
  for (let age = persona.age; age < A.retireAge; age++) {
    // Always draw z so scripted years don't shift the random stream.
    let z = normal(rng);
    if (scripted[age] !== undefined) z = (scripted[age] - div.mean) / div.sd;
    const cardId = cardsByAge.get(age) ?? null;
    let eventId = null;
    // 開場卡那一年照樣抽一次日常事件（不採用），後面每一年的市場和事件才跟沒有開場卡時一模一樣
    if (!cardId || cardId === opening?.id) {
      const eligible = events.filter((e) => age >= e.ages[0] && age <= e.ages[1]);
      const fresh = eligible.filter((e) => !used.has(e.id));
      const pool = fresh.length ? fresh : eligible;
      if (pool.length) {
        eventId = pool[Math.floor(rng() * pool.length)].id;
        used.add(eventId);
      }
    }
    let altEventId = null;
    const picked = !cardId && eventId && events.find((e) => e.id === eventId);
    if (picked && picked.requires) {
      const plain = events.filter((e) => !e.requires && age >= e.ages[0] && age <= e.ages[1]);
      const fresh = plain.filter((e) => !used.has(e.id) && !altUsed.has(e.id));
      const pool = fresh.length ? fresh : plain;
      if (pool.length) {
        altEventId = pool[Math.floor(altRng() * pool.length)].id;
        altUsed.add(altEventId); // 不放進 used，主線之後抽到哪些事件才不受影響
      }
    }
    years.push({ age, z, eventId: cardId ? null : eventId, altEventId, cardId });
  }
  return years;
}

export function resolveStrategy(key, persona, assumptions) {
  const s = assumptions.strategies[key];
  if (!s) throw new Error(`unknown strategy ${key}`);
  return {
    key,
    name: s.name,
    cashRate: assumptions.rates[s.cashRate],
    // SnY 加碼只算 10 萬以內，超過的照牌告活儲；沒有上限的利率 cashCap 是 0
    cashCap: assumptions.rates[`${s.cashRate}Cap`] || 0,
    overRate: assumptions.rates[`${s.cashRate}Over`] ?? assumptions.rates[s.cashRate],
    autoInvest: s.autoInvest || 0,
    // 欠錢時的利率：原本的你是卡費週轉，華南配置轉成信貸
    debtRate: assumptions.rates[s.debtRate || "debt"],
    emergencyMonths: s.emergencyMonths || 0,
    insured: !!s.insured,
    holding: s.holding === "persona" ? persona.holding : s.holding,
    autoDiscipline: !!s.autoDiscipline,
    gear: s.gear || [],
  };
}

// 事件的前置條件：renting、married、kids 要和狀態一樣，minInvest 是投資部位至少多少
export function meetsRequires(req, s) {
  if (!req) return true;
  for (const k of ["renting", "married", "kids"]) if (req[k] !== undefined && s[k] !== req[k]) return false;
  return !(req.minInvest && s.invest < req.minInvest);
}

export function createState(persona, strategy, assumptions) {
  const state = {
    age: persona.age,
    salary: persona.salary,
    cash: persona.cash,
    invest: persona.invest,
    holding: strategy.holding,
    debt: 0,
    house: 0,
    mortgage: null,
    familyLoan: null,
    autoInvest: 0,
    pausedUntil: 0,
    recurring: [],
    incomeCuts: [],
    renting: true,
    married: false,
    kids: false,
    rent: persona.rent,
    living: persona.living,
    spendRatio: persona.spendRatio,
    health: 80,
    happiness: 70,
    bankrupt: false,
    reason: null,
    choices: [],
    monthlyFlow: 0,
    // Kept in state so simulateYear can apply the graduation salary without the persona.
    graduate: persona.graduate || null,
  };
  state.monthlyFlow = monthly(state, strategy, assumptions).flow;
  return state;
}

// Step 2 of simulateYear: this year's monthly numbers.
function monthly(state, strategy, A) {
  const salaryEff = state.salary * state.incomeCuts.reduce((f, c) => f * c.factor, 1);
  const paused = state.age < state.pausedUntil;
  const investM = paused ? 0 : strategy.autoInvest + state.autoInvest;
  const fixed =
    (state.mortgage ? state.mortgage.payment : 0) +
    (state.familyLoan ? state.familyLoan.payment : 0) +
    (strategy.insured ? A.insurance.premium : 0) +
    investM +
    sum(state.recurring.map((r) => r.monthly));
  const needs = state.living + (state.renting ? state.rent : 0);
  const spending = Math.max(needs, state.spendRatio * (salaryEff - fixed));
  return { salaryEff, investM, fixed, needs, spending, flow: salaryEff - fixed - spending };
}

function annuityPayment(principal, annualRate, years) {
  const i = annualRate / 12;
  const n = years * 12;
  return i === 0 ? principal / n : (principal * i) / (1 - Math.pow(1 + i, -n));
}

function buyHouse(s, A, buffer, notes) {
  const H = A.house;
  let need = H.price * H.downRatio;
  const fromCash = Math.min(need, Math.max(0, s.cash - buffer));
  s.cash -= fromCash;
  need -= fromCash;
  const fromInvest = Math.min(need, s.invest);
  s.invest -= fromInvest;
  need -= fromInvest;
  if (fromInvest > 0) notes.push(`頭期款賣出投資 ${formatMoney(fromInvest)}`);
  if (need > 0) {
    const prev = s.familyLoan ? s.familyLoan.balance : 0;
    s.familyLoan = { balance: prev + need, payment: H.familyPayment };
    notes.push(`頭期款不夠，跟爸媽借 ${formatMoney(need)}`);
  }
  const principal = H.price * (1 - H.downRatio);
  s.mortgage = {
    balance: principal,
    payment: annuityPayment(principal, H.mortgageRate, H.mortgageYears),
    yearsLeft: H.mortgageYears,
  };
  s.house = H.price;
  s.renting = false;
}

// Applies everything except sellAll (deferred to step 4). Returns the pending sellAll or null.
function applyEffects(s, effects, ctx) {
  if (!effects) return null;
  const { A, strategy, buffer, notes } = ctx;
  const e = effects;
  if (e.cash) s.cash += e.cash;
  if (e.bonusMonths) s.cash += s.salary * e.bonusMonths;
  if (e.lostMonths) s.cash -= s.salary * e.lostMonths;
  if (e.medical) {
    const bill = strategy.insured ? e.medical * (1 - A.insurance.coverage) : e.medical;
    s.cash -= bill;
    if (strategy.insured) notes.push(`醫療險理賠 ${formatMoney(e.medical - bill)}，自付 ${formatMoney(bill)}`);
  }
  if (e.raise) s.salary *= 1 + e.raise;
  if (e.health) s.health = clamp(s.health + e.health, 0, 100);
  if (e.happiness) s.happiness = clamp(s.happiness + e.happiness, 0, 100);
  if (e.autoInvest) s.autoInvest += e.autoInvest;
  if (e.married) s.married = true;
  if (e.kids) s.kids = true;
  if (e.recurring) {
    const r = e.recurring;
    s.recurring.push({ monthly: r.monthly, untilAge: s.age + r.years, label: r.label });
  }
  if (e.incomeCut) s.incomeCuts.push({ factor: e.incomeCut.factor, untilAge: s.age + e.incomeCut.years });
  if (e.toInvest) {
    const amount = Math.min(e.toInvest, Math.max(0, s.cash - buffer));
    s.cash -= amount;
    s.invest += amount;
  }
  if (e.buyHouse) buyHouse(s, A, buffer, notes);
  return e.sellAll ? { pauseYears: e.pauseYears || 0, fraction: e.sellAll === true ? 1 : e.sellAll } : null;
}

function marketReturn(s, A, z) {
  const m = A.market[s.holding] || A.market.diversified;
  return Math.max(-0.9, m.mean - A.inflation + m.sd * z);
}

// Step 3: one year of cash flow, markets, debt and housing.
function growYear(s, strategy, A, m, z, notes) {
  s.cash += 12 * m.flow;
  if (s.cash > 0) {
    const top = strategy.cashCap ? Math.min(s.cash, strategy.cashCap) : s.cash;
    s.cash += top * (strategy.cashRate - A.inflation) + (s.cash - top) * (strategy.overRate - A.inflation);
  }
  const r = marketReturn(s, A, z);
  const hadInvest = s.invest > 0 || m.investM > 0;
  s.invest = s.invest * (1 + r) + 12 * m.investM * (1 + r / 2);
  if (hadInvest && Math.abs(r) >= 0.12) {
    const pct = Math.round(Math.abs(r) * 100);
    notes.push(r > 0 ? `台股多頭，投資部位上漲 ${pct}%` : `股市重挫，投資部位下跌 ${pct}%`);
  }
  s.debt *= 1 + ((strategy.debtRate ?? A.rates.debt) - A.inflation);
  if (s.mortgage) {
    const interest = s.mortgage.balance * A.house.mortgageRate;
    s.mortgage.balance -= 12 * s.mortgage.payment - interest;
    s.mortgage.yearsLeft = Math.max(0, s.mortgage.yearsLeft - 1);
    if (s.mortgage.balance <= 0) {
      s.cash -= s.mortgage.balance; // overpaid part comes back
      s.mortgage = null;
      notes.push("房貸繳清");
    }
  }
  if (s.house) s.house *= 1 + (A.house.growth - A.inflation);
  if (s.familyLoan) {
    s.familyLoan.balance -= 12 * s.familyLoan.payment;
    if (s.familyLoan.balance <= 0) {
      s.cash -= s.familyLoan.balance;
      s.familyLoan = null;
      notes.push("爸媽的頭期款借款還清");
    }
  }
}

// Step 5: cover shortfalls with investments, then debt; repay debt from cash above buffer.
function settle(s, buffer, notes) {
  if (s.cash < 0 && s.invest > 0) {
    const sold = Math.min(s.invest, -s.cash);
    s.invest -= sold;
    s.cash += sold;
    notes.push(`現金不夠，被迫賣出投資 ${formatMoney(sold)}`);
  }
  if (s.cash < 0) {
    notes.push(s.debt > 0 ? `負債再增加 ${formatMoney(-s.cash)}` : `開始欠債 ${formatMoney(-s.cash)}`);
    s.debt += -s.cash;
    s.cash = 0;
  } else if (s.debt > 0 && s.cash > buffer) {
    const pay = Math.min(s.debt, s.cash - buffer);
    s.debt -= pay;
    s.cash -= pay;
    notes.push(s.debt <= 0 ? "債務還清" : `還債 ${formatMoney(pay)}`);
    if (s.debt <= 0) s.debt = 0;
  }
}

// Step 8: birthday, salary path, expiring obligations.
function ageUp(s, A, notes) {
  s.age += 1;
  if (s.age < A.salaryGrowthUntilAge) s.salary *= 1 + A.salaryGrowth;
  if (s.graduate && s.age === s.graduate.age) {
    s.salary = s.graduate.salary;
    notes.push(`畢業開始工作，月薪 ${formatMoney(s.salary)}`);
  }
  for (const r of s.recurring) if (r.untilAge <= s.age) notes.push(`${r.label}費用結束`);
  s.recurring = s.recurring.filter((r) => r.untilAge > s.age);
  if (s.incomeCuts.some((c) => c.untilAge <= s.age)) notes.push("收入恢復原本水準");
  s.incomeCuts = s.incomeCuts.filter((c) => c.untilAge > s.age);
}

function joinSentence(text, desc) {
  if (!desc) return text;
  return /[。！？!?]$/.test(text) ? `${text}${desc}` : `${text}。${desc}`;
}

function pickOption(card, strategy, choiceIndex) {
  if (strategy.autoDiscipline && card.huananPick !== undefined && card.huananPick !== null) return card.huananPick;
  if (choiceIndex === undefined || choiceIndex === null || !card.options[choiceIndex]) {
    throw new Error(`card ${card.id} needs a valid choiceIndex`);
  }
  return choiceIndex;
}

export function simulateYear(state, strategy, year, choiceIndex, data) {
  const A = data.assumptions;
  const s = structuredClone(state);
  const notes = [];
  const before = monthly(s, strategy, A);
  const buffer = strategy.emergencyMonths * (before.needs + before.fixed - before.investM);
  const ctx = { A, strategy, buffer, notes };

  // Step 1: effects.
  let kind = "daily";
  let text = "";
  const pending = [];
  if (year.cardId) {
    const card = data.cards.find((c) => c.id === year.cardId);
    const idx = pickOption(card, strategy, choiceIndex);
    // 華南配置替玩家選的那幾張卡（股災不賣、詐騙匯款被攔下），在日誌寫一行為什麼
    if (card.huananNote && strategy.autoDiscipline && card.huananPick != null) notes.push(card.huananNote);
    const opt = card.options[idx];
    pending.push(applyEffects(s, card.effects, ctx), applyEffects(s, opt.effects, ctx));
    // 華南配置的額外動作（股災時定期不定額加碼），只花預備金以外的閒錢
    if (strategy.autoDiscipline && card.huananEffects) pending.push(applyEffects(s, card.huananEffects, ctx));
    s.choices.push({ age: s.age, cardId: card.id, title: card.title, label: opt.label });
    kind = "card";
    text = `${card.title}：${opt.label}。${opt.result}`;
  } else if (year.eventId) {
    const find = (id) => (data.events || []).find((e) => e.id === id);
    let ev = find(year.eventId);
    // 沒小孩不會繳補習費、買了房不會被房東漲租；看的是年初的狀態，兩個宇宙各自判斷
    if (ev && !meetsRequires(ev.requires, s)) ev = find(year.altEventId);
    if (ev) {
      // 同一件事發生在兩個宇宙，華南配置有不同的後果（卡費全額扣繳、詐騙轉帳被攔下）；note 寫為什麼
      const alt = strategy.autoDiscipline && ev.huanan;
      const effects = alt ? ev.huanan.effects : ev.effects;
      if (alt && ev.huanan.note) notes.push(ev.huanan.note);
      pending.push(applyEffects(s, effects, ctx));
      text = joinSentence(ev.text, describeEffects(effects, s.salary));
    }
  }

  // Steps 2-3.
  const m = monthly(s, strategy, A);
  growYear(s, strategy, A, m, year.z, notes);

  // Step 4.
  const sell = pending.find(Boolean);
  if (sell) {
    // sellAll 是 true 全賣，是 0 到 1 的數字就只賣那個比例（股災卡的「賣一半」）
    const amount = s.invest * sell.fraction;
    if (amount > 0) notes.push(`${sell.fraction < 1 ? `賣出 ${Math.round(sell.fraction * 100)}% 投資` : "投資全部賣出"}，拿回 ${formatMoney(amount)} 現金`);
    s.cash += amount;
    s.invest -= amount;
    s.pausedUntil = s.age + sell.pauseYears;
  }

  // Steps 5-6.
  settle(s, buffer, notes);
  if (s.debt > A.debtLimitMonths * s.salary) {
    s.bankrupt = true;
    s.reason = `負債超過 ${A.debtLimitMonths} 個月薪水，現金流斷裂`;
    kind = "bankrupt";
    notes.push(s.reason);
  }

  // Step 7.
  if (s.age >= A.agingHealthFrom) s.health -= A.agingHealth;
  if (m.flow < 0) s.happiness -= 3;
  s.health = clamp(s.health, 0, 100);
  s.happiness = clamp(s.happiness, 0, 100);

  // Step 8. Bankruptcy still finishes the year so the last snapshot is one year later.
  const log = { age: s.age, kind, text, notes };
  ageUp(s, A, notes);
  s.monthlyFlow = monthly(s, strategy, A).flow;
  return { state: s, log };
}

export function snapshot(state) {
  const mortgage = state.mortgage ? state.mortgage.balance : 0;
  const familyLoan = state.familyLoan ? state.familyLoan.balance : 0;
  const liquid = state.cash + state.invest - state.debt - familyLoan;
  return {
    age: state.age,
    cash: state.cash,
    invest: state.invest,
    debt: state.debt,
    house: state.house,
    mortgage,
    liquid,
    netWorth: liquid + state.house - mortgage,
    monthlyFlow: state.monthlyFlow,
    health: state.health,
    happiness: state.happiness,
    salary: state.salary,
  };
}

export function retireTarget(persona, assumptions) {
  const A = assumptions;
  const R = A.retirement;
  // Follows the same salary path as the engine: growth applies on birthdays below salaryGrowthUntilAge.
  const start = persona.graduate || persona;
  let salary = start.salary;
  for (let age = start.age + 1; age <= A.salaryGrowthUntilAge; age++) {
    if (age < A.salaryGrowthUntilAge) salary *= 1 + A.salaryGrowth;
  }
  return Math.max(0, (salary * R.replacement - R.pension) * 12 * R.years);
}

function rate(result) {
  const { bankrupt, endAge, target, fiAge, gap, last } = result;
  if (bankrupt) return { grade: "D", title: `${endAge} 歲現金流斷裂` };
  if (last.liquid < target / 2) return { grade: "C", title: `65 歲退休金缺口 ${formatMoney(gap)}` };
  if (last.liquid < target) return { grade: "B", title: `65 歲還差 ${formatMoney(gap)}` };
  if (fiAge >= 60) return { grade: "A", title: `${fiAge} 歲達成退休目標` };
  return { grade: "S", title: `${fiAge} 歲就財務自由` };
}

// Exposed for tests: grade from the final numbers.
export function rateResult({ bankrupt, endAge, target, fiAge, liquid }) {
  const gap = bankrupt ? target : Math.max(0, target - liquid);
  return rate({ bankrupt, endAge, target, fiAge, gap, last: { liquid } });
}

// 從哪一歲開始 liquid 一路 >= target 到最後；中途掉回目標以下的不算達成
function stayedAboveFrom(years, target) {
  let from = null;
  for (let i = years.length - 1; i >= 0 && years[i].liquid >= target; i--) from = years[i].age;
  return from;
}

export function runLife(persona, strategyKey, timeline, choices, data) {
  const A = data.assumptions;
  const strategy = resolveStrategy(strategyKey, persona, A);
  let state = createState(persona, strategy, A);
  const years = [snapshot(state)];
  const logs = [];
  for (const year of timeline) {
    if (state.bankrupt) break;
    const idx = year.cardId ? (choices && choices[year.cardId]) ?? 0 : null;
    const out = simulateYear(state, strategy, year, idx, data);
    state = out.state;
    logs.push(out.log);
    years.push(snapshot(state));
  }
  const target = retireTarget(persona, A);
  const last = years[years.length - 1];
  const fiAge = state.bankrupt ? null : stayedAboveFrom(years, target);
  const gap = state.bankrupt ? target : Math.max(0, target - last.liquid);
  // 破產那年的 log 已經過完一年、快照多一歲；評級和 Game Over 用時間軸上出事的那一年
  const endAge = state.bankrupt ? logs[logs.length - 1].age : state.age;
  const rating = rate({ bankrupt: state.bankrupt, endAge, target, fiAge, gap, last });
  return {
    years,
    logs,
    bankrupt: state.bankrupt,
    endAge,
    reason: state.reason,
    target,
    fiAge,
    gap,
    rating,
    choices: state.choices,
  };
}

export function debuffs(persona, strategy, assumptions) {
  const A = assumptions;
  const s = createState(persona, strategy, A);
  const m = monthly(s, strategy, A);
  const out = [];
  // 放在一般活存才算閒置；SnY 高利活存雖然也輸通膨，但已經是這個配置能做的事
  if (s.cash > 6 * m.needs && strategy.cashRate <= A.rates.normal) {
    out.push({ id: "idle_cash", label: "閒置現金貶值中", detail: `通膨 ${MINUS}${Math.round(A.inflation * 100)}%/年` });
  }
  if (s.cash < 3 * m.needs) {
    out.push({ id: "no_emergency", label: "緊急預備金不足", detail: "低於 3 個月生活費" });
  }
  if (s.holding === "single" && s.invest > (s.cash + s.invest) / 2) {
    out.push({ id: "glass_cannon", label: "單一標的玻璃大砲", detail: "超過一半資產押在單一標的" });
  }
  if (m.flow < 0.1 * s.salary) {
    out.push({ id: "moonlight", label: "月光邊緣", detail: `每月只剩 ${formatMoney(m.flow)}` });
  }
  if (!strategy.insured) {
    out.push({ id: "no_insurance", label: "沒有醫療防線", detail: "大病自費全額自付" });
  }
  return out;
}

function withCommas(n) {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

function trimDecimal(x, digits) {
  return String(Number(x.toFixed(digits)));
}

// 同樣的人生選擇放進 n 條命運（seed0 到 seed0 + n − 1），兩個宇宙各跑一次：
// 華南配置比較好的比例、各自破產幾條、65 歲可動用資產差距的中位數、每一歲可動用資產 10%／50%／90% 的範圍帶。
// 「比較好」先比有沒有破產，再比幾歲達標，最後比 65 歲的可動用資產。
export function odds(persona, choices, data, n = 1000, seed0 = 1) {
  const end = data.assumptions.retireAge;
  const score = (r) => [r.bankrupt ? 0 : 1, -(r.fiAge ?? 999), r.years[r.years.length - 1].liquid];
  const better = (x, y) => {
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] > y[i];
    return false;
  };
  const cols = { default: [], huanan: [] };
  const put = (key, r) => {
    const last = r.years[r.years.length - 1];
    for (let age = persona.age; age <= end; age++) {
      (cols[key][age - persona.age] ||= []).push((r.years[age - persona.age] || last).liquid);
    }
  };
  let win = 0;
  const bankrupt = { default: 0, huanan: 0 };
  const gains = [];
  for (let i = 0; i < n; i++) {
    const tl = makeTimeline(seed0 + i, persona, data);
    const a = runLife(persona, "default", tl, choices, data);
    const b = runLife(persona, "huanan", tl, choices, data);
    if (better(score(b), score(a))) win++;
    bankrupt.default += a.bankrupt ? 1 : 0;
    bankrupt.huanan += b.bankrupt ? 1 : 0;
    gains.push(b.years[b.years.length - 1].liquid - a.years[a.years.length - 1].liquid);
    put("default", a);
    put("huanan", b);
  }
  const pct = (xs, q) => [...xs].sort((x, y) => x - y)[Math.floor(q * (xs.length - 1))];
  const bands = {};
  for (const key of Object.keys(cols)) {
    bands[key] = cols[key].map((xs, i) => ({ age: persona.age + i, p10: pct(xs, 0.1), p50: pct(xs, 0.5), p90: pct(xs, 0.9) }));
  }
  return { n, win, winRate: win / n, bankrupt, medianGain: pct(gains, 0.5), bands };
}

// 結算頁的成就徽章，只看這一生的紀錄，不影響評級
export function achievements(result, data) {
  const chose = (id) => {
    const c = result.choices.find((x) => x.cardId === id);
    return c ? data.cards.find((k) => k.id === id).options.findIndex((o) => o.label === c.label) : null;
  };
  const had = (id) => chose(id) !== null;
  const out = [];
  const add = (id, label, detail) => out.push({ id, label, detail });
  if (chose("crash") === 1) add("diamond", "鑽石手", "股災一股都沒賣，扣款照常");
  if (chose("crash") === 0) add("bottom", "賣在阿呆谷", "股災時全部停損");
  if (chose("fraud") === 2) add("antifraud", "識破詐騙", "飆股群組的老師沒騙到你");
  if (chose("fraud") === 0) add("leek", "被割韭菜", "匯了 30 萬給飆股群組");
  if (!result.years.some((y) => y.debt > 0)) add("nodebt", "零卡債人生", "一輩子沒有刷卡循環");
  if (had("black_swan") && !result.bankrupt) add("swan", "撐過黑天鵝", "開刀之後現金流沒有斷");
  if (had("elder_care") && !result.bankrupt) add("pillar", "家庭支柱", "照顧爸爸六年，帳戶還撐得住");
  if (result.fiAge != null && result.fiAge <= 55) add("free", "提早自由", `${result.fiAge} 歲就達到退休目標`);
  if (result.years.filter((y) => y.cash >= 1_000_000 && y.invest === 0).length >= 10) add("idle", "通膨的好朋友", "超過 100 萬放活存不動超過 10 年");
  return out;
}

// 時間過了才揭曉的薪水：跨進一個年齡層的那一年說一次，拿主計總處的年齡別中位數和玩家的年薪比（都是今天的錢）
export function wageFact(age, salary, assumptions) {
  const P = assumptions.peers;
  if (!P) return null;
  const i = P.wageByAge.findIndex((b) => age <= b.maxAge);
  if (i <= 0 || age !== P.wageByAge[i - 1].maxAge + 1) return null;
  const b = P.wageByAge[i];
  const yearly = salary * P.monthsPerYear;
  return {
    fact: `${b.label}全年總薪資中位數 ${formatMoney(b.annual)}；你現在年薪約 ${formatMoney(yearly)}，是中位數的 ${(yearly / b.annual).toFixed(1)} 倍。`,
    source: "行政院主計總處 113 年受僱員工全年總薪資中位數",
    url: P.wageUrl,
  };
}

// 開局「跟同齡、同城市的人比」：數字出處在 assumptions.peers（主計總處 113 年），回傳給畫面顯示的幾行
export function peers(persona, assumptions) {
  const P = assumptions.peers;
  if (!P) return [];
  const out = [];
  const band = P.wageByAge.find((b) => persona.age <= b.maxAge);
  if (band) {
    const times = (persona.salary * P.monthsPerYear) / band.annual;
    out.push({ id: "wage", label: `月薪是${/^\d/.test(band.label) ? " " : ""}${band.label}中位數的 ${times.toFixed(1)} 倍`,
      detail: `${band.label}全年總薪資中位數 ${formatMoney(band.annual)}（含年終，月薪 × ${P.monthsPerYear} 換算）` });
  }
  const rate = P.savingsByCity[persona.city];
  if (rate !== undefined) {
    out.push({ id: "saving", label: `儲蓄率 ${Math.round((1 - persona.spendRatio) * 100)}%，${persona.city}家庭平均 ${Math.round(rate * 100)}%`,
      detail: "家庭儲蓄率是家庭收支調查的可支配所得減消費，換算出來的" });
  }
  const idle = (persona.accounts || []).filter((a) => a.type.includes("活存"));
  const sum = idle.reduce((t, a) => t + a.balance, 0);
  if (sum > 0) {
    const R = assumptions.rates;
    const lost = sum * (assumptions.inflation - R.normal);
    out.push({ id: "idle", label: `${idle.length} 個帳戶共有 ${formatMoney(sum)}活存，一年被通膨吃掉約 ${formatMoney(lost)}${lost < 1e4 ? " 元" : ""}的購買力`,
      detail: `一般活存 ${(R.normal * 100).toFixed(1)}%、通膨 ${(assumptions.inflation * 100).toFixed(1)}%；SnY ${(R.sny * 100).toFixed(1)}% 只算 ${formatMoney(R.snyCap)}以內` });
  }
  return out;
}

export function formatMoney(n) {
  const sign = n < 0 ? MINUS : "";
  const a = Math.abs(n);
  if (a >= 1e8) return `${sign}${trimDecimal(a / 1e8, 2)} 億`;
  if (a >= 1e6) return `${sign}${withCommas(Math.round(a / 1e4))} 萬`;
  if (a >= 1e4) return `${sign}${trimDecimal(a / 1e4, 1)} 萬`;
  const r = Math.round(a);
  return r === 0 ? "0" : `${sign}${withCommas(r)}`;
}

const signed = (n, text) => `${n < 0 ? MINUS : "+"}${text}`;

// salary is optional; when given, salary-based effects are shown as money.
export function describeEffects(effects, salary) {
  if (!effects) return "";
  const e = effects;
  const parts = [];
  const money = (n) => signed(n, formatMoney(Math.abs(n)));
  if (e.health) parts.push(`健康 ${signed(e.health, Math.abs(e.health))}`);
  if (e.happiness) parts.push(`快樂 ${signed(e.happiness, Math.abs(e.happiness))}`);
  if (e.cash) parts.push(`現金 ${money(e.cash)}`);
  if (e.bonusMonths) parts.push(salary ? `現金 ${money(salary * e.bonusMonths)}` : `年終 +${e.bonusMonths} 個月`);
  if (e.lostMonths) parts.push(salary ? `現金 ${money(-salary * e.lostMonths)}` : `停薪 ${e.lostMonths} 個月`);
  if (e.raise) parts.push(`月薪 ${signed(e.raise, `${Math.round(Math.abs(e.raise) * 100)}%`)}`);
  if (e.medical) parts.push(`醫療帳單 ${formatMoney(e.medical)}`);
  if (e.toInvest) parts.push(`轉入投資 ${formatMoney(e.toInvest)}`);
  if (e.autoInvest) parts.push(`每月定期定額 ${money(e.autoInvest)}`);
  if (e.buyHouse) parts.push("買房");
  if (e.sellAll) {
    const what = e.sellAll === true ? "投資全部賣出" : `投資賣出 ${Math.round(e.sellAll * 100)}%`;
    parts.push(e.pauseYears ? `${what}、停扣 ${e.pauseYears} 年` : what);
  }
  if (e.recurring) parts.push(`${e.recurring.label || "固定支出"}每月 ${formatMoney(e.recurring.monthly)}、${e.recurring.years} 年`);
  if (e.incomeCut) parts.push(`月薪剩 ${Math.round(e.incomeCut.factor * 100)}%、${e.incomeCut.years} 年`);
  return parts.join("、");
}
