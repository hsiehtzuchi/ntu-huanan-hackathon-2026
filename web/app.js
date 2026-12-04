// app.js — Money Multiverse frontend. Vanilla ES module, no build step.
// All model/LLM text is inserted with textContent only.
import { createChart } from './plot.js';

const BUILTIN_NARRATION = '接下來 40 年，會有加班、喜帖、颱風假，也會有讓人措手不及的大事。命運已經洗好牌，看看你的理財習慣能把你帶到哪裡。';
const BUILTIN_DIAGNOSIS = '{persona}這一生的結算是「{title}」。退休目標是 {target}。命運一樣，差別在配置：緊急預備金、基礎保障和定期定額的紀律，決定了風暴來時你站不站得住。';
const API_TIMEOUT_MS = 60000; // 快取沒中時 Bedrock 要先思考，常常超過 15 秒；等待期間畫面先用本地文案

// ---------- single state object ----------
const S = {
  E: null,               // engine module
  data: null,            // {assumptions, personas, events, cards}
  fallback: null,
  params: null,          // {seed, speed, autoplay, persona}
  personaId: null,
  persona: null,
  strategy: null,
  timeline: null,
  choices: {},
  sim: null,             // live engine State
  prevSnap: null,
  result: null,          // default-strategy Result
  huanan: null,          // huanan Result
  chart: null,
  runId: 0,              // increments to cancel in-flight runs
  statusEls: {},
};

// ---------- helpers ----------
const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const show = (node, on = true) => node.classList.toggle('hidden', !on);
const fm = (n) => (S.E ? S.E.formatMoney(n) : String(Math.round(n)));

function h(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function readParams() {
  const q = new URLSearchParams(location.search);
  const seedRaw = q.get('seed');
  const seed = seedRaw !== null && seedRaw !== '' && Number.isFinite(Number(seedRaw))
    ? Math.floor(Number(seedRaw)) : Math.floor(Math.random() * 1e6);
  const speed = Number(q.get('speed'));
  return {
    seed,
    seedGiven: seedRaw !== null && seedRaw !== '',
    speed: Number.isFinite(speed) && speed > 0 ? speed : 700,
    autoplay: q.get('autoplay') === '1',
    persona: q.get('persona'),
    cards: q.get('cards'), // 彩排用：?cards=5&gap=4，和開局畫面的兩個選單一樣
    gap: q.get('gap'),
  };
}

async function fetchJson(url, fallbackValue) {
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(res.status);
    return await res.json();
  } catch (err) {
    if (fallbackValue !== undefined) return fallbackValue;
    throw new Error(`讀取 ${url} 失敗：${err.message}`);
  }
}

async function postApi(path, payload) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), API_TIMEOUT_MS);
  try {
    const res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: ctrl.signal,
    });
    if (!res.ok) return null;
    const body = await res.json();
    const ok = (typeof body.text === 'string' && body.text.trim()) || (Array.isArray(body.items) && body.items.length);
    return ok ? body : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

function pick(list, salt = 0) {
  if (!Array.isArray(list) || !list.length) return null;
  return list[Math.abs(S.params.seed + salt) % list.length];
}

function safeDescribe(effects, salary) {
  if (!effects) return '';
  try { return S.E.describeEffects(effects, salary) || ''; } catch { return ''; }
}

function bootError(msg) {
  const box = $('boot-error');
  box.textContent = msg;
  show(box);
}

// ---------- boot ----------
async function boot() {
  S.params = readParams();
  $('seed-tag').textContent = `命運 #${S.params.seed}`;
  try {
    S.E = await import('./engine.js');
  } catch (err) {
    bootError(`引擎 engine.js 載入失敗：${err.message}`);
    return;
  }
  try {
    const [assumptions, personas, events, cards] = await Promise.all(
      ['assumptions', 'personas', 'events', 'cards'].map((n) => fetchJson(`./data/${n}.json`)),
    );
    S.data = { assumptions, personas, events, cards };
    S.baseAssumptions = assumptions;
  } catch (err) {
    bootError(err.message);
    return;
  }
  S.fallback = await fetchJson('./data/fallback.json', null);
  wireStaticButtons();
  preparePresets();
  renderPersonas();
  loadPersonaTexts();
  buildLifeSettings();
  const okIds = [...S.data.personas.slice(0, PRESET_COUNT).map((p) => p.id), CUSTOM_ID];
  // 網址指定 C、D、E 這類沒放在開局的人設也照樣能跑，彩排用
  selectPersona(S.params.persona && (okIds.includes(S.params.persona) || S.data.personas.some((p) => p.id === S.params.persona))
    ? S.params.persona : S.data.personas[0].id);
  if (S.params.autoplay) setTimeout(() => runImport(), 500);
}

function wireStaticButtons() {
  $('btn-import').addEventListener('click', () => runImport());
  setupSpeed();
  // 抉擇卡可以先收起來看圖表和狀態，再點浮動按鈕回來；選項的 Promise 一直等著，不影響流程
  $('card-peek').addEventListener('click', () => { show($('card-overlay'), false); show($('card-return')); });
  $('card-return').addEventListener('click', () => { show($('card-return'), false); show($('card-overlay')); });
  // 手機上旁白和診斷預設折疊，點一下展開
  for (const id of ['narration', 'result-pane']) {
    $(id).addEventListener('click', (e) => {
      const t = e.target.closest('.narration, .diagnosis');
      if (t) t.classList.toggle('expanded');
    });
  }
  $('cta-close').addEventListener('click', () => show($('cta-overlay'), false));
  $('refs-open').addEventListener('click', () => S.data && openRefs());
  $('refs-close').addEventListener('click', () => show($('refs-overlay'), false));
  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') show($('cta-overlay'), false);
  });
}

// ---------- screen 1: life settings ----------
// 抉擇次數和間隔都寫進 assumptions 再交給引擎，所以第二輪平行宇宙用的是同一條時間軸
function buildLifeSettings() {
  const A = S.baseAssumptions;
  const required = S.data.cards.filter((c) => c.required).length;
  const fill = (sel, items, wanted) => {
    sel.replaceChildren();
    for (const [value, text] of items) {
      const o = h('option', '', text);
      o.value = value;
      sel.appendChild(o);
    }
    if (items.some(([v]) => v === String(wanted))) sel.value = String(wanted);
  };
  const counts = [['', `預設（每局抽 ${A.cardsPerLife || S.data.cards.length} 張，年紀擠到會少幾張）`]];
  for (let n = Math.max(1, required); n <= S.data.cards.length; n++) counts.push([String(n), `${n} 次`]);
  fill($('set-cards'), counts, S.params.cards);
  const gaps = [['', `預設（至少隔 ${A.cardGap ?? 2} 年）`]];
  for (let g = 1; g <= 6; g++) gaps.push([String(g), `${g} 年`]);
  fill($('set-gap'), gaps, S.params.gap);
}

function applyLifeSettings() {
  const A = { ...S.baseAssumptions };
  const count = $('set-cards').value;
  const gap = $('set-gap').value;
  if (count) Object.assign(A, { cardsPerLife: Number(count), cardsExact: true });
  if (gap) A.cardGap = Number(gap);
  S.data = { ...S.data, assumptions: A };
}

// ---------- screen 1: persona select ----------
const PRESET_COUNT = 2; // 開局只放前兩個預設人設，第三格是自訂；其他人設留在 personas.json 給測試和 sweep 用
const CUSTOM_ID = 'custom';

// 預設人設的數字每次開頁在原本附近抽一組（月薪、存款、房租一起動，彼此還是相稱）；
// 網址有 ?seed= 是彩排或上台，數字照 personas.json，命運和 README 寫的結果才對得上
function jitterPersona(p) {
  const r = (a, b) => a + Math.random() * (b - a);
  const round = (v, step) => Math.round(v / step) * step;
  const age = Math.max(20, p.age + Math.floor(r(-1, 3)));
  const salary = round(p.salary * r(0.85, 1.2), 1000);
  const cash = Math.max(10000, round(p.cash * r(0.6, 1.5), 10000));
  const invest = p.invest > 0 ? Math.max(10000, round(p.invest * r(0.6, 1.5), 10000)) : 0;
  const rent = round(p.rent * r(0.85, 1.2), 500);
  const living = Math.max(12000, Math.min(round(p.living * r(0.9, 1.1), 1000), round(salary - rent, 1000)));
  // 帳戶按比例縮放，最後一個帳戶吸收四捨五入的差額，加總才會等於現金＋投資
  const scaleAccounts = (accs, total, old) => accs.map((a, i) => ({ ...a,
    balance: i < accs.length - 1 ? round(a.balance * total / (old || 1), 1000)
      : total - accs.slice(0, -1).reduce((t, x) => t + round(x.balance * total / (old || 1), 1000), 0) }));
  return {
    ...p,
    age,
    salary,
    ...(p.graduate ? { graduate: { age: age + 1, salary: round(p.graduate.salary * r(0.9, 1.15), 1000) } } : {}),
    cash,
    invest,
    rent,
    living,
    spendRatio: Math.min(1, Math.max(0.5, Math.round((p.spendRatio + r(-0.05, 0.05)) * 100) / 100)),
    accounts: [...scaleAccounts(p.accounts.filter((a) => !a.invest), cash, p.cash),
      ...scaleAccounts(p.accounts.filter((a) => a.invest), invest, p.invest)],
  };
}

function fillPersonaTpl(tpl, p) {
  const vals = { age: String(p.age), salary: fm(p.salary), cash: fm(p.cash), invest: fm(p.invest) };
  return tpl.replace(/\{(\w+)\}/g, (m, k) => (k in vals ? vals[k] : m));
}

function preparePresets() {
  S.data.personas = S.data.personas.map((p, i) => {
    if (i >= PRESET_COUNT) return p;
    const q = S.params.seedGiven ? p : jitterPersona(p);
    return { ...q, label: fillPersonaTpl(q.labelTpl || q.label, q), blurb: fillPersonaTpl(q.blurbTpl || q.blurb, q) };
  });
}

// 模型只寫身分和一句介紹，數字照上面抽好的；沒回來就一直用模板文字
async function loadPersonaTexts() {
  const presets = S.data.personas.slice(0, PRESET_COUNT);
  const body = await postApi('/api/personas', {
    personas: presets.map((p) => ({ id: p.id, age: p.age, salary: p.salary, graduateSalary: p.graduate ? p.graduate.salary : 0,
      cash: p.cash, invest: p.invest, rent: p.rent, living: p.living, spendRatio: p.spendRatio, holding: p.holding, city: p.city || '' })),
  });
  if (!body) return;
  for (const it of body.items) {
    const i = S.data.personas.findIndex((p) => p.id === it.id);
    if (i < 0 || i >= PRESET_COUNT || typeof it.title !== 'string' || typeof it.blurb !== 'string') continue;
    // 換成新物件：已經開局的 S.persona 還是原本那個，不會半路改名
    const p = { ...S.data.personas[i], label: `${S.data.personas[i].age} 歲${it.title}`, blurb: it.blurb };
    S.data.personas[i] = p;
    const node = document.querySelector(`.persona-card[data-id="${p.id}"]`);
    if (!node) continue;
    node.querySelector('.persona-label').textContent = p.label;
    node.querySelector('.persona-blurb').textContent = p.blurb;
    node.title = 'AI 依這組數字寫的人設介紹，數字由遊戲抽好';
  }
}

function renderPersonas() {
  const list = $('persona-list');
  list.replaceChildren();
  for (const p of S.data.personas.slice(0, PRESET_COUNT)) {
    const card = h('button', 'persona-card');
    card.type = 'button';
    card.dataset.id = p.id;
    card.appendChild(h('div', 'persona-id', `人設 ${p.id}`));
    card.appendChild(h('div', 'persona-label', p.label));
    card.appendChild(h('div', 'persona-blurb', p.blurb));
    const facts = h('div', 'persona-facts');
    facts.appendChild(h('span', '', `月薪 ${fm(p.salary)}`));
    facts.appendChild(h('span', '', `現金 ${fm(p.cash)}`));
    facts.appendChild(h('span', '', `投資 ${fm(p.invest)}`));
    card.appendChild(facts);
    card.addEventListener('click', () => selectPersona(p.id));
    list.appendChild(card);
  }
  const custom = h('button', 'persona-card persona-custom');
  custom.type = 'button';
  custom.dataset.id = CUSTOM_ID;
  custom.appendChild(h('div', 'persona-id', '自訂'));
  custom.appendChild(h('div', 'persona-label', '輸入你自己的人生'));
  custom.appendChild(h('div', 'persona-blurb', '年齡、月薪、存款、房租、花錢習慣都自己填，用同一套命運跑你的 40 年'));
  custom.addEventListener('click', () => selectPersona(CUSTOM_ID));
  list.appendChild(custom);
  buildCustomForm();
}

// 自訂欄位：[key, 標籤, 最小, 最大, 間距]；預設值從人設 A 帶入
const CUSTOM_FIELDS = [
  ['age', '現在幾歲', 18, 60, 1],
  ['salary', '月薪（元）', 0, 500000, 1000],
  ['cash', '活存現金（元）', 0, 50000000, 10000],
  ['invest', '投資部位（元）', 0, 50000000, 10000],
  ['rent', '每月房租（元，住家裡填 0）', 0, 200000, 1000],
  ['living', '每月基本生活費（元）', 0, 300000, 1000],
  ['spendRatio', '月光程度（可支配所得花掉幾 %）', 0, 100, 5],
];

// 每次打開自訂都先填一組隨機但彼此相稱的人生：月薪跟著年紀走，房租和生活費從月薪推，存款看工作了幾年
function randomCustom(cities) {
  const r = (a, b) => a + Math.random() * (b - a);
  const round = (v, step) => Math.round(v / step) * step;
  const age = Math.floor(r(22, 46));
  const salary = Math.min(150000, Math.max(26000, round((30000 + (age - 22) * 1500) * r(0.75, 1.5), 1000)));
  const city = cities.length ? cities[Math.floor(Math.random() * cities.length)] : undefined;
  const rent = Math.random() < 0.2 ? 0 : Math.max(5000, round(salary * r(0.15, 0.3) * (city === '臺北市' ? 1.2 : 1), 500));
  const living = Math.max(12000, Math.min(round(salary * r(0.3, 0.45), 1000), round(salary * 0.9 - rent, 1000)));
  return {
    age,
    salary,
    cash: Math.max(10000, round(salary * r(1, 2 + (age - 22) / 2), 10000)),
    invest: Math.random() < 0.4 ? 0 : round(salary * r(1, 1 + (age - 22)), 10000),
    rent,
    living,
    spendRatio: round(r(60, 95), 5),
    holding: Math.random() < 0.3 ? 'single' : 'diversified',
    city,
  };
}

function fillCustomForm() {
  const form = $('custom-form');
  const cities = form.elements.city ? [...form.elements.city.options].map((o) => o.value).filter((c) => c !== '全國') : [];
  const v = randomCustom(cities);
  for (const [key] of CUSTOM_FIELDS) form.elements[key].value = v[key];
  form.elements.holding.value = v.holding;
  if (v.city) form.elements.city.value = v.city;
}

function buildCustomForm() {
  const form = $('custom-form');
  form.replaceChildren();
  const base = S.data.personas[0];
  const init = { ...base, spendRatio: Math.round(base.spendRatio * 100) };
  for (const [key, label, min, max, step] of CUSTOM_FIELDS) {
    const row = h('label', 'custom-field');
    row.appendChild(h('span', 'custom-label', label));
    const input = h('input');
    Object.assign(input, { type: 'number', name: key, min, max, step, value: init[key] ?? 0, required: true });
    row.appendChild(input);
    form.appendChild(row);
  }
  const hold = h('label', 'custom-field');
  hold.appendChild(h('span', 'custom-label', '投資放在哪'));
  const sel = h('select');
  sel.name = 'holding';
  for (const [v, t] of [['diversified', '分散型 ETF'], ['single', '單一標的']]) {
    const o = h('option', '', t);
    o.value = v;
    sel.appendChild(o);
  }
  hold.appendChild(sel);
  form.appendChild(hold);
  const cities = Object.keys(S.data.assumptions.peers?.savingsByCity || {});
  if (cities.length) { // 有同城比較資料的版本才問城市
    const city = h('label', 'custom-field');
    city.appendChild(h('span', 'custom-label', '住在哪個城市'));
    const csel = h('select');
    csel.name = 'city';
    for (const c of cities) {
      const o = h('option', '', c);
      o.value = c;
      if (c === base.city) o.selected = true;
      csel.appendChild(o);
    }
    city.appendChild(csel);
    form.appendChild(city);
  }
}

function customPersona() {
  const form = $('custom-form');
  const num = (key) => {
    const [, , min, max] = CUSTOM_FIELDS.find((f) => f[0] === key);
    const v = Number(form.elements[key].value);
    return Math.min(max, Math.max(min, Number.isFinite(v) ? Math.round(v) : min));
  };
  const age = num('age');
  const salary = num('salary');
  const cash = num('cash');
  const invest = num('invest');
  const holding = form.elements.holding.value;
  const accounts = [{ bank: '你的帳戶', type: '活存', balance: cash }];
  if (invest > 0) accounts.push({ bank: '你的證券戶', type: holding === 'single' ? '單一標的' : '分散型 ETF', balance: invest });
  return {
    id: CUSTOM_ID,
    label: `${age} 歲的自訂人生`,
    blurb: `月薪 ${fm(salary)}、活存 ${fm(cash)}、投資 ${fm(invest)}`,
    age,
    salary,
    cash,
    invest,
    holding,
    rent: num('rent'),
    living: num('living'),
    spendRatio: num('spendRatio') / 100,
    accounts,
    ...(form.elements.city ? { city: form.elements.city.value } : {}),
  };
}

function currentPersona() {
  if (S.personaId === CUSTOM_ID) return customPersona();
  return S.data.personas.find((p) => p.id === S.personaId);
}

// 速度只改每年之間的停頓，不影響計算結果
function setupSpeed() {
  const btns = [...document.querySelectorAll('#speed-ctl button')];
  const mark = () => btns.forEach((b) => b.classList.toggle('on', Number(b.dataset.speed) === S.params.speed));
  for (const b of btns) b.addEventListener('click', () => { S.params.speed = Number(b.dataset.speed); mark(); });
  mark();
}

function selectPersona(id) {
  S.runId++; // 取消還在跑的 Open Finance 匯入動畫，不然會用舊人設開局
  // 從別的人設切過來才重抽；玩完回到選單時保留玩家填過的值
  if (id === CUSTOM_ID && S.personaId !== CUSTOM_ID) fillCustomForm();
  S.personaId = id;
  for (const node of document.querySelectorAll('.persona-card')) {
    node.classList.toggle('selected', node.dataset.id === id);
  }
  show($('custom-form'), id === CUSTOM_ID);
  show($('import-panel'), false);
  $('btn-import').disabled = false;
}

async function runImport() {
  const persona = currentPersona();
  if (!persona) return;
  prefetchEventTexts(persona); // 匯入動畫那幾秒先讓模型寫前幾年的事件
  const runId = ++S.runId;
  $('btn-import').disabled = true;
  const list = $('import-list');
  list.replaceChildren();
  show($('import-total'), false);
  show($('import-panel'));
  $('import-panel').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  let total = 0;
  for (const acc of persona.accounts) {
    await sleep(450);
    if (runId !== S.runId) return;
    total += acc.balance;
    const row = h('li', 'import-row-item');
    row.appendChild(h('span', 'import-bank', acc.bank));
    row.appendChild(h('span', 'import-type', acc.type));
    row.appendChild(h('span', 'import-bal', fm(acc.balance)));
    row.appendChild(h('span', 'import-ok', '✓ 已匯入'));
    list.appendChild(row);
  }
  await sleep(350);
  if (runId !== S.runId) return;
  const tot = $('import-total');
  tot.textContent = `整合完成：${persona.accounts.length} 個帳戶，合計 ${fm(total)}（現金 ${fm(persona.cash)}＋投資 ${fm(persona.invest)}）`;
  show(tot);
  await sleep(900);
  if (runId !== S.runId) return;
  enterGame(persona);
}

// ---------- screen 2: intro + fast-forward ----------
function enterGame(persona) {
  applyLifeSettings();
  const { E, data } = S;
  S.persona = persona;
  S.strategy = E.resolveStrategy('default', persona, data.assumptions);
  S.timeline = E.makeTimeline(S.params.seed, persona, data);
  S.choices = {};
  S.shownCards = {};
  S.sim = E.createState(persona, S.strategy, data.assumptions);
  S.result = null;
  S.huanan = null;
  S.prevSnap = null;

  show($('screen-select'), false);
  show($('screen-game'));
  document.body.classList.remove('phase-result');
  show($('result-pane'), false);
  show(document.querySelector('.narration-panel'));
  $('log').replaceChildren(h('li', 'log-empty', '按下「開始人生」，命運開始快轉。'));

  setupChart(persona);
  buildStatus();
  updateStatus(E.snapshot(S.sim));
  renderDebuffs(E.debuffs(persona, S.strategy, data.assumptions));
  renderPeers(E.peers(persona, data.assumptions));
  renderIntroStage(persona);
  loadNarration(persona);
}

function setupChart(persona) {
  const box = $('chart');
  if (!S.chart) S.chart = createChart(box, { formatMoney: fm });
  S.chart.clear();
  S.chart.setDomain(persona.age, S.data.assumptions.retireAge);
  S.chart.setTarget(S.E.retireTarget(persona, S.data.assumptions));
  S.chart.addPoint('red', { x: persona.age, y: S.E.snapshot(S.sim).liquid });
}

// ----- status bar -----
const STAT_DEFS = [
  { key: 'age', label: '年齡', fmt: (v) => `${v} 歲` },
  { key: 'liquid', label: '可動用資產', fmt: (v) => fm(v), sub: '以今天的錢計算' },
  { key: 'monthlyFlow', label: '每月淨現金流', fmt: (v) => `${v >= 0 ? '+' : ''}${fm(v)}` },
  { key: 'happiness', label: '快樂', fmt: (v) => `${Math.round(v)}` },
  { key: 'health', label: '健康', fmt: (v) => `${Math.round(v)}` },
];

function buildStatus() {
  const box = $('status');
  box.replaceChildren();
  S.statusEls = {};
  for (const def of STAT_DEFS) {
    const cell = h('div', `stat stat-${def.key}`);
    const label = h('div', 'stat-label', def.label);
    if (def.sub) label.appendChild(h('span', 'stat-sub', def.sub));
    const value = h('div', 'stat-value', '—');
    const bar = h('div', 'bar');
    const fill = h('div', 'bar-fill');
    bar.appendChild(fill);
    cell.append(label, value, bar);
    box.appendChild(cell);
    S.statusEls[def.key] = { cell, value, fill };
  }
}

function barFraction(key, snap) {
  const p = S.persona;
  const retire = S.data.assumptions.retireAge;
  switch (key) {
    case 'age': return (snap.age - p.age) / (retire - p.age);
    case 'liquid': return snap.liquid / (S.chart ? S.E.retireTarget(p, S.data.assumptions) || 1 : 1);
    case 'monthlyFlow': return 0.5 + snap.monthlyFlow / (2 * Math.max(1, snap.salary || p.salary));
    default: return snap[key] / 100;
  }
}

function barTone(key, snap) {
  if (key === 'liquid') return snap.liquid < 0 ? 'bad' : 'good';
  if (key === 'monthlyFlow') return snap.monthlyFlow < 0 ? 'bad' : 'good';
  if (key === 'happiness' || key === 'health') return snap[key] < 35 ? 'bad' : snap[key] < 60 ? 'warn' : 'good';
  return 'neutral';
}

function flash(cell, dir) {
  cell.classList.remove('flash-up', 'flash-down');
  void cell.offsetWidth; // restart animation
  cell.classList.add(dir > 0 ? 'flash-up' : 'flash-down');
}

function updateStatus(snap, tone = 'red') {
  const prev = S.prevSnap;
  for (const def of STAT_DEFS) {
    const els = S.statusEls[def.key];
    const v = snap[def.key];
    els.value.textContent = def.fmt(v);
    const frac = Math.max(0, Math.min(1, barFraction(def.key, snap)));
    els.fill.style.width = `${(frac * 100).toFixed(1)}%`;
    els.fill.dataset.tone = barTone(def.key, snap);
    if (prev && def.key !== 'age' && Math.abs(v - prev[def.key]) > 0.5) flash(els.cell, v - prev[def.key]);
  }
  $('status').dataset.universe = tone;
  S.prevSnap = snap;
}

function renderDebuffs(list) {
  const box = $('debuffs');
  box.replaceChildren();
  if (!list.length) {
    box.appendChild(h('span', 'chip chip-ok', '✓ 沒有財務 Debuff'));
    return;
  }
  for (const d of list) {
    const chip = h('span', 'chip');
    chip.appendChild(h('span', 'chip-icon', '▼'));
    chip.appendChild(h('span', 'chip-label', d.label));
    if (d.detail) chip.title = d.detail;
    box.appendChild(chip);
  }
}

// 卡片上的「現實中」：統計事實和出處；網址只收 http(s)
function refLink(r) {
  const a = h('a', 'ref-src', r.source);
  if (/^https?:\/\//.test(r.url || '')) Object.assign(a, { href: r.url, target: '_blank', rel: 'noopener' });
  return a;
}

function renderRefs(box, refs) {
  box.replaceChildren();
  for (const r of refs || []) {
    const p = h('p', 'card-ref', `現實中：${r.fact}　`);
    p.appendChild(refLink(r));
    box.appendChild(p);
  }
}

function openRefs() {
  const list = $('refs-list');
  list.replaceChildren();
  const add = (title, text, ref) => {
    const li = h('li', 'ref-item');
    li.appendChild(h('div', 'ref-title', title));
    li.appendChild(h('div', 'ref-text', text));
    if (ref) li.appendChild(refLink(ref));
    list.appendChild(li);
  };
  for (const c of S.data.cards) for (const r of c.ref || []) add(c.title, r.fact, r);
  for (const s of S.data.assumptions.sources || []) add('遊戲假設', s.t, { source: s.src, url: s.url });
  add('原始資料', '主計總處、內政部、證交所的原始統計和抓取日期', { source: 'GitHub：data/stats/',
    url: 'https://github.com/hsiehtzuchi/ntu-huanan-hackathon-2026/tree/main/data/stats' });
  show($('refs-overlay'));
}

// 開局「跟同齡、同城市的人比」，數字出處在 assumptions.peers（主計總處）
function renderPeers(list) {
  const box = $('peers');
  box.replaceChildren();
  for (const p of list) {
    const chip = h('span', 'chip chip-peer');
    chip.appendChild(h('span', 'chip-icon', '≈'));
    chip.appendChild(h('span', 'chip-label', p.label));
    if (p.detail) chip.title = p.detail;
    box.appendChild(chip);
  }
}

function badgeRow(result) {
  const row = h('div', 'badges');
  for (const a of S.E.achievements(result, S.data)) {
    const b = h('span', 'chip chip-badge', a.label);
    b.title = a.detail;
    row.appendChild(b);
  }
  return row;
}

// 重開後狀態列顯示華南配置的全程；起始 Debuff 是開局的狀態，放在這裡會像華南配置還有病
function renderGear(gear) {
  const box = $('debuffs');
  box.replaceChildren();
  for (const g of gear) box.appendChild(h('span', 'chip chip-ok', `✓ ${g}`));
}

// ----- narration -----
function fallbackNarration(debuffList) {
  const fb = S.fallback;
  if (!fb) return BUILTIN_NARRATION;
  const lines = [];
  debuffList.slice(0, 3).forEach((d, i) => {
    const line = pick(fb.narration && fb.narration[d.id], i);
    if (line) lines.push(line);
  });
  if (lines.length < 2) {
    const def = pick(fb.narrationDefault);
    if (def) lines.push(def);
  }
  return lines.join('') || BUILTIN_NARRATION;
}

async function loadNarration(persona) {
  const runId = S.runId;
  const list = S.E.debuffs(persona, S.strategy, S.data.assumptions);
  $('narration').textContent = fallbackNarration(list);
  $('narration-source').textContent = '本地文案';
  const snap = S.E.snapshot(S.sim);
  const body = await postApi('/api/narration', {
    persona: persona.label,
    age: snap.age,
    cash: snap.cash,
    invest: snap.invest,
    monthlyFlow: snap.monthlyFlow,
    debuffs: list.map((d) => d.label),
  });
  if (body && runId === S.runId && !S.result) {
    $('narration').textContent = body.text;
    $('narration-source').textContent = body.source === 'cache' ? 'AI 旁白（快取）' : 'AI 旁白';
  }
}

function renderIntroStage(persona) {
  const stage = $('stage');
  stage.replaceChildren();
  const box = h('div', 'panel intro-stage');
  box.appendChild(h('div', 'intro-who', persona.label));
  box.appendChild(h('div', 'intro-blurb', `${persona.blurb}。從 ${persona.age} 歲快轉到 ${S.data.assumptions.retireAge} 歲，途中有 ${S.timeline.filter((y) => y.cardId && !(cardById(y.cardId) || {}).opening).length} 個關鍵抉擇。`));
  const row = h('div', 'btn-row');
  const start = h('button', 'btn btn-primary btn-big', '開始人生 ▶');
  start.type = 'button';
  start.id = 'btn-start';
  start.addEventListener('click', () => startLife());
  row.append(start, resetButton());
  box.appendChild(row);
  stage.appendChild(box);
  if (S.params.autoplay) setTimeout(() => start.click(), 1000);
}

function resetButton() {
  const b = h('button', 'btn btn-ghost', '換一個人生');
  b.type = 'button';
  b.addEventListener('click', () => resetToSelect());
  return b;
}

function resetToSelect() {
  S.runId++;
  // 換一個人生就換一條命運；網址指定 ?seed= 是彩排或挑戰朋友，照原本那條
  if (!S.params.seedGiven) {
    S.params.seed = Math.floor(Math.random() * 1e6);
    $('seed-tag').textContent = `命運 #${S.params.seed}`;
  }
  for (const id of ['card-overlay', 'card-return', 'gameover-overlay', 'cta-overlay']) show($(id), false);
  show($('screen-game'), false);
  show($('screen-select'));
  selectPersona(S.personaId);
  window.scrollTo(0, 0);
}

// ----- the life loop -----
async function startLife() {
  const runId = ++S.runId;
  $('log').replaceChildren();
  resetUniverses();
  const stage = $('stage');
  stage.replaceChildren(h('div', 'panel running-stage', '人生快轉中… 以今天的錢計算'));
  for (const year of S.timeline) {
    if (runId !== S.runId) return;
    let choice;
    if (year.cardId) {
      S.chart.markCard('red', year.age);
      choice = await askCard(year, runId);
      if (choice === null) return;
      S.choices[year.cardId] = choice;
    }
    const before = S.E.snapshot(S.sim);
    const { state, log } = S.E.simulateYear(S.sim, S.strategy, year, choice, S.data);
    S.sim = state;
    const snap = S.E.snapshot(state);
    appendLog(withCardText(withEventText(log, year)));
    appendWageFact(log.age, snap.salary);
    S.chart.addPoint('red', { x: snap.age, y: snap.liquid });
    updateStatus(snap);
    if (year.cardId) await showCardOutcome(year, choice, before, snap, runId);
    if (state.bankrupt || log.kind === 'bankrupt') {
      await gameOver(state, log.age, runId);
      break;
    }
    await sleep(S.params.speed);
  }
  if (runId !== S.runId) return;
  finishLife();
}

function appendLog(log) {
  const ol = $('log');
  const li = h('li', `log-item log-${log.kind}${log.ai ? ' log-ai' : ''}`);
  if (log.ai) li.title = 'AI 依你的人設改寫的事件文案，數字由引擎計算';
  li.appendChild(h('span', 'log-age', `${log.age} 歲`));
  const body = h('div', 'log-body');
  body.appendChild(h('div', 'log-text', log.text));
  for (const note of log.notes || []) body.appendChild(h('div', 'log-note', note));
  li.appendChild(body);
  ol.appendChild(li);
  ol.scrollTop = ol.scrollHeight;
}

// 跨進新的年齡層才揭曉：這個年紀的人實際領多少（主計總處），附出處
function appendWageFact(age, salary) {
  const f = S.E.wageFact(age, salary, S.data.assumptions);
  if (!f) return;
  const li = h('li', 'log-item log-fact');
  li.appendChild(h('span', 'log-age', '現實中'));
  const text = h('div', 'log-text', `${f.fact}　`);
  text.appendChild(refLink(f));
  const body = h('div', 'log-body');
  body.appendChild(text);
  li.appendChild(body);
  $('log').appendChild(li);
  $('log').scrollTop = $('log').scrollHeight;
}

// ----- Reigns-style card -----
// ----- 日常事件文案（LLM）-----
// 哪一年發生什麼事、數字怎麼變都是引擎決定的，模型只把句子改寫得像這個人的日記。
// 分批送：第一批小、先回來，後面幾批趁玩家在看前幾年時寫完；沒回來的年份照用本地文案。
const EVENT_CHUNKS = [6, 9, 9, 9, 9];

function prefetchEventTexts(persona) {
  applyLifeSettings();
  const token = {};
  S.eventToken = token;
  S.eventTexts = new Map();
  const tl = S.E.makeTimeline(S.params.seed, persona, S.data);
  prefetchCardTexts(persona, tl, token); // 卡片比日常事件重要，先排進 Bedrock 節流
  const years = [];
  for (const y of tl) {
    const ev = !y.cardId && y.eventId && S.data.events.find((e) => e.id === y.eventId);
    if (ev) years.push({ age: y.age, base: ev.text, effect: safeDescribe(ev.effects) });
  }
  let i = 0;
  for (const n of EVENT_CHUNKS) {
    const batch = years.slice(i, i + n);
    i += n;
    if (!batch.length) break;
    postApi('/api/events', { persona: persona.label, city: persona.city || '', years: batch }).then((body) => {
      if (!body || S.eventToken !== token) return;
      for (const it of body.items) {
        if (typeof it.text === 'string' && Number.isInteger(it.age)) S.eventTexts.set(it.age, it.text);
      }
    });
  }
}

function withEventText(log, year) {
  const t = S.eventTexts && S.eventTexts.get(log.age);
  const ev = year.eventId && S.data.events.find((e) => e.id === year.eventId);
  if (!t || log.kind !== 'daily' || !ev || !log.text.startsWith(ev.text)) return log;
  const rest = log.text.slice(ev.text.length); // 引擎接在後面的數字效果，原封不動
  return { ...log, text: t + (rest && !rest.startsWith('。') ? `。${rest}` : rest), ai: true };
}

// ----- 關鍵卡文案（LLM）-----
// 卡片哪年出現、選了錢怎麼變都由引擎和 cards.json 決定；模型只依人設改寫文字，原文的數字由伺服器原封不動填回。
// 第一批只送前兩張，比較快回來；卡片打開那一刻還沒回來就用原文，打開後就不再換，免得選到一半字變了。
const CARD_CHUNKS = [2, 3, 3];

function prefetchCardTexts(persona, tl, token) {
  S.cardTexts = new Map();
  const ids = [...new Set(tl.filter((y) => y.cardId).map((y) => y.cardId))];
  const cards = ids.map(cardById).filter((c) => c && !c.opening);
  let i = 0;
  for (const n of CARD_CHUNKS) {
    const batch = cards.slice(i, i + n);
    i += n;
    if (!batch.length) break;
    postApi('/api/cards', {
      persona: persona.label,
      city: persona.city || '',
      cards: batch.map((c) => ({ id: c.id, title: c.title, text: c.text, options: c.options.map((o) => ({ label: o.label, result: o.result })) })),
    }).then((body) => {
      if (!body || S.eventToken !== token) return;
      for (const it of body.items) {
        const card = it && cardById(it.id);
        const ok = card && typeof it.title === 'string' && typeof it.text === 'string' && Array.isArray(it.options)
          && it.options.length === card.options.length
          && it.options.every((o) => o && typeof o.label === 'string' && typeof o.result === 'string');
        if (ok) S.cardTexts.set(it.id, { title: it.title, text: it.text, options: it.options, ai: true });
      }
    });
  }
}

// 這張卡畫面上用的字：打開過就固定用那一版，時間軸、兩個宇宙比對、診斷書都跟著它
function cardView(card) {
  if (!S.shownCards[card.id]) S.shownCards[card.id] = (S.cardTexts && S.cardTexts.get(card.id)) || card;
  return S.shownCards[card.id];
}

// 引擎的卡片日誌是「標題：選項。結果」接著數字；把開頭那段換成畫面上那一版
function withCardText(log) {
  const year = S.timeline.find((y) => y.age === log.age);
  const card = year && year.cardId && cardById(year.cardId);
  const view = card && S.shownCards[card.id];
  if (!view || view === card) return log;
  for (let i = 0; i < card.options.length; i++) {
    const orig = `${card.title}：${card.options[i].label}。${card.options[i].result}`;
    if (log.text.startsWith(orig)) {
      const text = `${view.title}：${view.options[i].label}。${view.options[i].result}` + log.text.slice(orig.length);
      return { ...log, text, ai: true };
    }
  }
  return log;
}

function withCardLogs(result) {
  return { ...result, logs: result.logs.map(withCardText) };
}

function cardById(id) {
  return S.data.cards.find((c) => c.id === id);
}

function askCard(year, runId) {
  const card = cardById(year.cardId);
  if (!card) return Promise.resolve(0);
  const view = cardView(card);
  $('card-age').textContent = `${year.age} 歲 · 關鍵抉擇`;
  $('card-title').textContent = view.title;
  $('card-text').textContent = view.text;
  renderRefs($('card-refs'), []);  // 現實中的機率等選完、這一年過了才揭曉
  const fx = safeDescribe(card.effects, S.sim && S.sim.salary);
  $('card-effects').textContent = fx ? `本年：${fx}` : '';
  show($('card-effects'), !!fx);
  show($('card-result'), false);
  const opts = $('card-options');
  opts.replaceChildren();
  show(opts);
  show($('card-peek'));
  show($('card-return'), false);
  show($('card-overlay'));
  $('life-card').classList.remove('card-enter');
  void $('life-card').offsetWidth;
  $('life-card').classList.add('card-enter');
  return new Promise((resolve) => {
    view.options.forEach((opt, i) => {
      const b = h('button', `btn option option-${i}`);
      b.type = 'button';
      b.appendChild(h('span', 'option-key', String.fromCharCode(65 + i)));  // A、B、C、D…，選項幾個都標得對
      b.appendChild(h('span', 'option-label', opt.label));
      b.addEventListener('click', () => resolve(runId === S.runId ? i : null), { once: true });
      opts.appendChild(b);
    });
    if (S.params.autoplay) setTimeout(() => resolve(runId === S.runId ? 0 : null), 800);
  });
}

function showCardOutcome(year, choice, before, after, runId) {
  const card = cardById(year.cardId);
  const opt = card && cardView(card).options[choice];
  show($('card-options'), false);
  show($('card-peek'), false);
  $('card-result-text').textContent = opt ? `你選了「${opt.label}」。${opt.result}` : '';
  const fx = safeDescribe(opt && opt.effects, before.salary);
  const dLiquid = after.liquid - before.liquid;
  const parts = [];
  if (fx) parts.push(fx);
  parts.push(`可動用資產 ${fm(before.liquid)} → ${fm(after.liquid)}（${dLiquid >= 0 ? '+' : ''}${fm(dLiquid)}）`);
  $('card-result-delta').textContent = parts.join('　｜　');
  $('card-result-delta').dataset.tone = dLiquid >= 0 ? 'good' : 'bad';
  renderRefs($('card-refs'), card && card.ref);
  show($('card-result'));
  return new Promise((resolve) => {
    const done = () => { show($('card-overlay'), false); resolve(); };
    const timer = setTimeout(done, S.params.autoplay ? 700 : 2600);
    $('card-continue').onclick = () => { clearTimeout(timer); done(); };
    if (runId !== S.runId) { clearTimeout(timer); done(); }
  });
}

// ----- game over -----
function gameOver(state, age, runId) {
  $('gameover-age').textContent = `${age} 歲 · 現金流斷裂`;
  $('gameover-reason').textContent = state.reason || '負債超過 12 個月薪水，現金流斷裂';
  show($('gameover-overlay'));
  document.body.classList.add('shake');
  setTimeout(() => document.body.classList.remove('shake'), 700);
  return new Promise((resolve) => {
    const done = () => { show($('gameover-overlay'), false); resolve(); };
    $('gameover-continue').onclick = done;
    if (S.params.autoplay) setTimeout(done, 1500);
    if (runId !== S.runId) done();
  });
}

// ---------- screen 3: result ----------
function finishLife() {
  const { E } = S;
  S.result = E.runLife(S.persona, 'default', S.timeline, S.choices, S.data);
  checkConsistency();
  document.body.classList.add('phase-result');
  show(document.querySelector('.narration-panel'), false);
  renderResultPane(S.result);
  renderRerunStage();
  const log = $('log');
  requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
  loadDiagnosis(S.result);
}

function checkConsistency() {
  const last = S.result.years[S.result.years.length - 1];
  const live = S.E.snapshot(S.sim);
  if (Math.abs(last.liquid - live.liquid) > 1 || last.age !== live.age) {
    console.warn('[mm] interactive run differs from runLife', live, last);
  }
}

function lastSnap(result) {
  return result.years[result.years.length - 1];
}

function renderResultPane(result) {
  const pane = $('result-pane');
  pane.replaceChildren();
  const grade = result.rating.grade;
  const head = h('div', 'grade-row');
  head.appendChild(h('div', `grade grade-${grade}`, grade));
  const titleBox = h('div', 'grade-title-box');
  titleBox.appendChild(h('div', 'grade-kicker', `${S.persona.label} · 原本的你`));
  titleBox.appendChild(h('div', 'grade-title', result.rating.title));
  head.appendChild(titleBox);
  pane.appendChild(head);
  pane.appendChild(keyNumbers(result));
  pane.appendChild(h('div', 'panel-label', '成就'));
  pane.appendChild(badgeRow(result));
  pane.appendChild(h('div', 'panel-label', '人生財務診斷書'));
  const diag = h('p', 'diagnosis', '診斷中…');
  diag.id = 'diagnosis';
  pane.appendChild(diag);
  const src = h('div', 'source-tag');
  src.id = 'diagnosis-source';
  pane.appendChild(src);
  show(pane);
}

function keyNumbers(result) {
  const end = lastSnap(result);
  const grid = h('div', 'key-numbers');
  const items = [
    [result.bankrupt ? `${result.endAge} 歲資產` : '65 歲資產', fm(end.liquid)],
    ['退休目標', fm(result.target)],
    ['缺口', result.gap > 0 ? fm(result.gap) : '無'],
    ['達標年齡', result.fiAge != null ? `${result.fiAge} 歲` : '未達成'],
  ];
  for (const [k, v] of items) {
    const cell = h('div', 'kn');
    cell.appendChild(h('div', 'kn-label', k));
    cell.appendChild(h('div', 'kn-value', v));
    grid.appendChild(cell);
  }
  return grid;
}

function diagnosisPayload(result) {
  const end = lastSnap(result);
  return {
    persona: S.persona.label,
    grade: result.rating.grade,
    title: result.rating.title,
    endAge: result.endAge,
    bankrupt: !!result.bankrupt,
    reason: result.reason || '',
    liquid: end.liquid,
    target: result.target,
    gap: result.gap,
    fiAge: result.fiAge,
    choices: (result.choices || []).map((c) => {
      const card = cardById(c.cardId);
      const view = card && S.shownCards[card.id];
      const i = card ? card.options.findIndex((o) => o.label === c.label) : -1;
      return view && i >= 0 ? { age: c.age, title: view.title, label: view.options[i].label } : { age: c.age, title: c.title, label: c.label };
    }),
  };
}

function fillTemplate(tpl, result) {
  const vals = {
    persona: S.persona.label,
    title: result.rating.title,
    endAge: String(result.endAge),
    gap: fm(result.gap),
    target: fm(result.target),
    fiAge: result.fiAge != null ? String(result.fiAge) : '—',
  };
  return tpl.replace(/\{(\w+)\}/g, (m, k) => (k in vals ? vals[k] : m));
}

function fallbackDiagnosis(result) {
  const list = S.fallback && S.fallback.diagnosis && S.fallback.diagnosis[result.rating.grade];
  return fillTemplate(pick(list) || BUILTIN_DIAGNOSIS, result);
}

async function loadDiagnosis(result) {
  const runId = S.runId;
  // 模型要想十幾秒：先放本地模板，台上不用等，AI 寫好再換掉
  $('diagnosis').textContent = fallbackDiagnosis(result);
  $('diagnosis-source').textContent = '本地診斷模板（AI 撰寫中…）';
  const body = await postApi('/api/diagnosis', diagnosisPayload(result));
  if (runId !== S.runId || !$('diagnosis')) return;
  if (!body) {
    $('diagnosis-source').textContent = '本地診斷模板';
    return;
  }
  $('diagnosis').textContent = body.text;
  $('diagnosis-source').textContent = body.source === 'cache' ? 'AI 診斷（快取）' : 'AI 診斷';
}

function renderRerunStage() {
  const stage = $('stage');
  stage.replaceChildren();
  const box = h('div', 'panel rerun-stage');
  const btn = h('button', 'btn btn-green btn-huge', '保留同一套命運，套用華南理財配置重開這一生');
  btn.type = 'button';
  btn.id = 'btn-rerun';
  btn.addEventListener('click', () => rerunHuanan(btn), { once: true });
  box.appendChild(renderConfigPanel());
  box.appendChild(btn);
  box.appendChild(h('div', 'rerun-note', `同一條命運 #${S.params.seed}：一模一樣的生病、股災、年終。唯一的差別是理財配置。`));
  box.appendChild(h('div', 'rerun-note', `把這條命運丟給朋友挑戰：${location.origin}${location.pathname}?seed=${S.params.seed}`));
  const row = h('div', 'btn-row');
  row.appendChild(resetButton());
  box.appendChild(row);
  stage.appendChild(box);
  if (S.params.autoplay) setTimeout(() => btn.click(), 1500);
}

// 華南配置面板：玩家自己調定期定額、預備金、標的、SnY、醫療險。沒動就是 assumptions 的預設，demo 數字不變
function hnDefaults() {
  const s = S.data.assumptions.strategies.huanan;
  return { autoInvest: s.autoInvest, emergencyMonths: s.emergencyMonths, holding: s.holding, sny: true, insured: !!s.insured };
}

function huananData() {
  const c = S.hnConfig;
  if (!c || JSON.stringify(c) === JSON.stringify(hnDefaults())) return S.data;
  const A = S.data.assumptions;
  const base = A.strategies.huanan;
  const gear = [];
  if (c.sny) gear.push(base.gear[0]);
  if (c.autoInvest > 0) gear.push(`每月 ${c.autoInvest.toLocaleString('en-US')} 元定期不定額${c.holding === 'single' ? '單一標的' : '分散型 ETF'}，股災時自動加碼`);
  if (c.emergencyMonths > 0) gear.push(`保留 ${c.emergencyMonths} 個月緊急預備金`);
  if (c.insured) gear.push('基礎醫療防線（實支實付）');
  gear.push('真的要借錢走信貸，不碰卡費循環');
  const huanan = { ...base, autoInvest: c.autoInvest, emergencyMonths: c.emergencyMonths, holding: c.holding, insured: c.insured,
    cashRate: c.sny ? base.cashRate : A.strategies.default.cashRate, gear };
  return { ...S.data, assumptions: { ...A, strategies: { ...A.strategies, huanan } } };
}

function renderConfigPanel() {
  S.hnConfig = S.hnConfig || hnDefaults();
  const c = S.hnConfig;
  const box = h('div', 'cfg');
  box.appendChild(h('div', 'cfg-title', '先配好你的華南配置，再用同一條命運重跑'));
  const row = (label, key, opts, onPick) => {
    const r = h('div', 'cfg-row');
    r.appendChild(h('div', 'cfg-label', label));
    const seg = h('div', 'cfg-seg');
    for (const [v, text] of opts) {
      const b = h('button', `cfg-opt${c[key] === v ? ' is-on' : ''}`, text);
      b.type = 'button';
      b.addEventListener('click', () => {
        c[key] = v;
        for (const x of seg.children) x.classList.toggle('is-on', x === b);
        if (onPick) onPick();
      });
      seg.appendChild(b);
    }
    r.appendChild(seg);
    box.appendChild(r);
    return r;
  };
  const salary = S.persona.salary || 0;
  const share = h('div', 'cfg-hint');
  const updShare = () => { share.textContent = c.autoInvest && salary ? `約月薪的 ${Math.round((c.autoInvest / salary) * 100)}%` : ''; };
  row('每月定期定額', 'autoInvest', [[0, '不扣'], [3000, '3,000'], [5000, '5,000'], [8000, '8,000'], [15000, '15,000']], updShare).appendChild(share);
  updShare();
  row('緊急預備金', 'emergencyMonths', [[0, '不留'], [3, '3 個月'], [6, '6 個月']]);
  row('投資標的', 'holding', [['diversified', '分散型 ETF'], ['single', '單一標的']]);
  row('SnY 高利活存', 'sny', [[true, '開'], [false, '關']]);
  row('醫療險', 'insured', [[true, '開'], [false, '關']]);
  box.appendChild(h('div', 'cfg-note', '雷神智能防護網、股災續扣、卡費全額扣繳一律開著；沒調就是預設的華南配置。'));
  return box;
}

function clearHuanan() {
  S.chart.setSeries('green', []);
  S.chart.setBands('red', null);
  S.chart.setBands('green', null);
  show($('lg-band'), false);
  resetUniverses();
}

async function rerunHuanan(btn) {
  const runId = S.runId;
  btn.disabled = true;
  btn.textContent = '平行宇宙重開中…';
  // 手機上圖表可能在畫面外，重開時把綠線長出來的地方帶進視野
  $('chart').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  S.hnData = huananData();
  const huananStrategy = S.E.resolveStrategy('huanan', S.persona, S.hnData.assumptions);
  renderGear(huananStrategy.gear || []);
  S.huanan = S.E.runLife(S.persona, 'huanan', S.timeline, S.choices, S.hnData);
  const years = S.huanan.years;
  S.chart.reserve(years.map((y) => y.liquid));
  const step = Math.max(20, Math.min(90, 2600 / years.length));
  S.prevSnap = null;
  for (const snap of years) {
    if (runId !== S.runId) return;
    const isCard = S.timeline.some((y) => y.cardId && y.age === snap.age);
    S.chart.addPoint('green', { x: snap.age, y: snap.liquid, card: isCard });
    updateStatus(snap, 'green');
    await sleep(step);
  }
  if (runId !== S.runId) return;
  renderComparison(S.result, S.huanan);
  showUniverses(withCardLogs(S.result), withCardLogs(S.huanan));
}

// 重開華南配置之後，人生時間軸換成兩個宇宙並排；可以切回只看原本的逐年紀錄
function showUniverses(a, b) {
  $('tl2').replaceChildren(renderUniverses(a, b));
  $('log-tabs').onclick = (e) => {
    const tab = e.target.closest('[data-view]');
    if (tab) setLogView(tab.dataset.view);
  };
  show($('log-tabs'));
  setLogView('both');
}

function setLogView(view) {
  show($('tl2'), view === 'both');
  show($('log'), view !== 'both');
  for (const tab of $('log-tabs').children) tab.classList.toggle('is-on', tab.dataset.view === view);
}

function resetUniverses() {
  show($('lg-band'), false);
  $('tl2').replaceChildren();
  show($('tl2'), false);
  show($('log-tabs'), false);
  show($('log'));
}

// ----- comparison panel -----
function compareHeadline(a, b) {
  const ea = lastSnap(a);
  const eb = lastSnap(b);
  const diff = eb.liquid - ea.liquid;
  if (a.bankrupt && b.bankrupt) {
    const more = b.endAge - a.endAge;
    return more > 0 ? `同樣的命運，華南配置多撐了 ${more} 年（${a.endAge} → ${b.endAge} 歲）` : `兩個宇宙都在 ${b.endAge} 歲前後現金流斷裂`;
  }
  if (a.bankrupt && !b.bankrupt) {
    return `原本 ${a.endAge} 歲現金流斷裂；華南配置撐到 ${b.endAge} 歲，還有 ${fm(eb.liquid)}`;
  }
  return `${b.endAge} 歲時資產${diff >= 0 ? '多出' : '少了'} ${fm(Math.abs(diff))}`;
}

function compareFi(a, b) {
  if (a.fiAge != null && b.fiAge != null) {
    const d = a.fiAge - b.fiAge;
    if (d > 0) return `提早 ${d} 年達成退休目標（${a.fiAge} → ${b.fiAge} 歲）`;
    if (d === 0) return `兩邊都在 ${b.fiAge} 歲達成退休目標`;
    return `華南配置 ${b.fiAge} 歲達成（原本 ${a.fiAge} 歲）`;
  }
  if (a.fiAge == null && b.fiAge != null) return `原本到 65 歲都達不到，華南配置 ${b.fiAge} 歲達成`;
  if (a.fiAge != null && b.fiAge == null) return `原本 ${a.fiAge} 歲達成；華南配置未達成`;
  if (a.bankrupt || b.bankrupt) return b.bankrupt ? '兩個宇宙都沒撐到退休目標：這套命運連華南理財配置都很吃力' : `原本 ${a.endAge} 歲斷裂；華南配置 65 歲缺口 ${fm(b.gap)}`;
  return `兩邊都還沒達標，但缺口從 ${fm(a.gap)} 縮小到 ${fm(b.gap)}`;
}

function gradeChip(label, result, tone) {
  const box = h('div', `cmp-grade cmp-${tone}`);
  box.appendChild(h('div', 'cmp-grade-label', label));
  box.appendChild(h('div', `grade grade-sm grade-${result.rating.grade}`, result.rating.grade));
  box.appendChild(h('div', 'cmp-grade-title', result.rating.title));
  return box;
}

function renderComparison(a, b) {
  const stage = $('stage');
  stage.replaceChildren();
  const box = h('div', 'panel compare');
  box.appendChild(h('div', 'compare-headline', compareHeadline(a, b)));
  box.appendChild(h('div', 'compare-fi', compareFi(a, b)));
  const grades = h('div', 'cmp-grades');
  grades.append(gradeChip('原本的你', a, 'red'), h('div', 'cmp-arrow', '→'), gradeChip('華南理財配置', b, 'green'));
  box.appendChild(grades);
  // 回答「這條命運是不是挑過的」：同樣的人生選擇放進 1,000 條命運；先畫完畫面再算，大約一秒
  const odds = h('div', 'compare-odds', '正在跑蒙地卡羅模擬：把同樣的選擇放進 1,000 條命運…');
  box.appendChild(odds);
  setTimeout(() => {
    const o = S.E.odds(S.persona, S.choices, S.hnData || S.data, 1000);
    odds.textContent = `蒙地卡羅模擬：同樣的人生選擇放進 ${o.n.toLocaleString('en-US')} 條隨機命運（股市漲跌、日常事件、抉擇卡出現的年紀都重抽），`
      + `華南配置有 ${Math.round(o.winRate * 100)}% 比較好，65 歲可動用資產中位數多 ${fm(o.medianGain)}；現金流斷裂 ${o.bankrupt.default} → ${o.bankrupt.huanan} 條。`
      + `圖上的淡色帶是這 ${o.n.toLocaleString('en-US')} 條命運中間 80% 落在的範圍。`;
    S.chart.setBands('red', o.bands.default);
    S.chart.setBands('green', o.bands.huanan);
    show($('lg-band'));
  }, 50);
  box.appendChild(h('div', 'panel-label', '華南理財配置裝備'));
  box.appendChild(gearList());
  const row = h('div', 'btn-row');
  const cta = h('button', 'btn btn-green btn-big', '把這套配置放進你的帳戶');
  cta.type = 'button';
  cta.addEventListener('click', () => openCta());
  const again = h('button', 'btn btn-ghost', '換一套配置重跑');
  again.type = 'button';
  again.addEventListener('click', () => { clearHuanan(); renderRerunStage(); });
  row.append(cta, again, resetButton());
  box.appendChild(row);
  box.appendChild(h('div', 'fine-print', '以今天的錢計算；報酬與利率為假設，僅供情境模擬，不構成投資建議。'));
  stage.appendChild(box);
  box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

// 兩個宇宙的時間軸並排：同一條命運，差在哪幾年。預設只列關鍵年份，展開看每一年
const TL2_KEY = /華南|理賠|負債|欠債|斷裂|信貸|借/;
// 市場是同一個，只是持有的東西不同，漲跌和被迫賣出每年都會差一點；不算「不一樣」，不然每一年都被標
const TL2_NOISE = /台股|股市|被迫賣出/;

const tl2Notes = (log) => ((log && log.notes) || []).filter((n) => !TL2_NOISE.test(n));

function tl2Differs(la, lb) {
  if (!la || !lb) return false;
  if (la.text !== lb.text || la.kind !== lb.kind) return true;
  return tl2Notes(la).join('|') !== tl2Notes(lb).join('|');
}

function renderUniverses(a, b) {
  const wrap = h('div', 'tl2');
  const logAt = (r, age) => r.logs.find((x) => x.age === age);
  const rows = (ages) => {
    const grid = h('div', 'tl2-grid');
    grid.append(h('div', 'tl2-head'), h('div', 'tl2-head tl2-red', '原本的你'), h('div', 'tl2-head tl2-green', '華南理財配置'));
    for (const age of ages) grid.append(...universeRow(age, a, b));
    return grid;
  };
  const ages = [...new Set([...a.logs, ...b.logs].map((l) => l.age))].sort((x, y) => x - y);
  const isKey = (age) => {
    const year = S.timeline.find((y) => y.age === age);
    const card = year && year.cardId ? cardById(year.cardId) : null;
    if (card && !card.opening) return true;
    const la = logAt(a, age);
    const lb = logAt(b, age);
    if (tl2Differs(la, lb)) return true;
    return [la, lb].some((l) => l && (l.kind === 'bankrupt' || (l.notes || []).some((n) => TL2_KEY.test(n))));
  };
  const key = ages.filter(isKey);
  const diffCount = ages.filter((age) => tl2Differs(logAt(a, age), logAt(b, age))).length;
  const top = h('details', 'tl2-box');
  top.open = true;
  top.appendChild(h('summary', 'tl2-title', `兩個宇宙有 ${diffCount} 年結果不一樣`));
  const legend = h('div', 'tl2-legend');
  legend.append(h('span', 'tl2-mark', '螢光'), document.createTextNode(' 是兩邊不一樣的地方；股市漲跌兩邊同一個，只是持有的東西不同，不另外標'));
  top.append(legend, rows(key));
  const all = h('details', 'tl2-box tl2-all');
  all.appendChild(h('summary', 'tl2-more', `看每一年（${ages.length} 年）`));
  all.appendChild(rows(ages));
  wrap.append(top, all);
  return wrap;
}

// 兩邊的句子開頭一樣（同一件事、同一張卡）就抽出來共用，只標後面不一樣的結果；切在標點上，不切在字中間
function tl2Split(x, y) {
  let n = 0;
  while (n < x.length && n < y.length && x[n] === y[n]) n++;
  const whole = n === x.length || n === y.length;
  if (!whole) {
    const cut = Math.max(x.lastIndexOf('：', n - 1), x.lastIndexOf('。', n - 1));
    n = cut >= 0 && cut < n ? cut + 1 : 0;
  }
  if (n < 4) return null;
  const rest = (s) => s.slice(n).replace(/^[。：，]/, '');
  return [x.slice(0, n).replace(/[：，]$/, ''), rest(x), rest(y)];
}

function universeRow(age, a, b) {
  const la = a.logs.find((x) => x.age === age);
  const lb = b.logs.find((x) => x.age === age);
  const differs = tl2Differs(la, lb);
  const ageCell = h('div', `tl2-age${differs ? ' tl2-age-diff' : ''}`, `${age} 歲`);
  if (differs) ageCell.appendChild(h('span', 'tl2-badge', '不一樣'));
  const cells = [ageCell];
  let ta = la ? la.text : '';
  let tb = lb ? lb.text : '';
  if (la && lb) {
    const kind = la.kind === lb.kind ? la.kind : 'daily';
    const split = la.text === lb.text ? [la.text, '', ''] : tl2Split(la.text, lb.text);
    if (split) {
      ageCell.classList.add('tl2-age-span');
      cells.push(h('div', `tl2-shared tl2-${kind}`, split[0]));
      [, ta, tb] = split;
    }
  }
  cells.push(universeCell(la, lb, a, b, 'red', ta), universeCell(lb, la, b, a, 'green', tb));
  return cells;
}

function universeCell(log, other, result, otherResult, tone, ownText) {
  const cell = h('div', `tl2-cell tl2-cell-${tone}`);
  if (!log) {
    cell.classList.add('tl2-over');
    cell.textContent = result.bankrupt ? `這個宇宙在 ${result.endAge} 歲現金流斷裂` : '';
    return cell;
  }
  if (ownText) {
    const text = h('div', `tl2-text tl2-${log.kind}`);
    text.appendChild(h('span', other ? 'tl2-mark' : '', ownText));
    cell.appendChild(text);
  }
  const otherNotes = tl2Notes(other);
  for (const n of log.notes || []) {
    const hn = /華南|理賠/.test(n);
    const bad = /負債|欠債|斷裂|借/.test(n);
    const note = h('div', `tl2-note${hn ? ' tl2-hn' : ''}${bad ? ' tl2-bad' : ''}`);
    const only = other && !TL2_NOISE.test(n) && !otherNotes.includes(n);
    note.appendChild(h('span', only ? 'tl2-mark' : '', n));
    cell.appendChild(note);
  }
  const i = result.logs.indexOf(log);
  const snap = result.years[i + 1];
  if (snap) {
    cell.appendChild(h('div', 'tl2-money', `可動用 ${fm(snap.liquid)}`));
    const o = other ? otherResult.years[otherResult.logs.indexOf(other) + 1] : null;
    if (tone === 'green' && o) {
      const gap = snap.liquid - o.liquid;
      if (Math.abs(gap) >= 1000) cell.appendChild(h('div', `tl2-gap ${gap > 0 ? 'tl2-gap-up' : 'tl2-gap-down'}`, `比原本${gap > 0 ? '多' : '少'} ${fm(Math.abs(gap))}`));
    }
  }
  return cell;
}

function gearList() {
  const ul = h('ul', 'gear-list');
  const gear = ((S.hnData || S.data).assumptions.strategies.huanan.gear) || [];
  for (const g of gear) {
    const li = h('li', 'gear');
    li.appendChild(h('span', 'gear-check', '✓'));
    li.appendChild(h('span', '', g));
    ul.appendChild(li);
  }
  return ul;
}

function openCta() {
  $('cta-gear').replaceChildren(...gearList().children);
  show($('cta-overlay'));
}

boot();
