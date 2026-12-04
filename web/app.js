// 畫面只負責顯示；規則和隨機都在伺服器。模型寫的字一律用 textContent 放，不當 HTML。
const $ = (id) => document.getElementById(id);
const STATS = [["health", "健康"], ["happiness", "快樂"], ["smarts", "智力"]];
let gameId = null;

async function api(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "伺服器出錯了");
  return data;
}

function showError(err) {
  $("error").textContent = err ? `出錯了：${err.message}` : "";
  $("error").hidden = !err;
}

function money(n) {
  return `NT$${n.toLocaleString("zh-TW")}`;
}

function renderLife(life) {
  $("who").textContent = life.name;
  $("age").textContent = `${life.age} 歲・${life.stage}`;
  renderStats(life);
  renderLog(life.log);
  if (!life.alive) {
    $("card").hidden = true;
    $("dead").hidden = false;
    $("epitaph").textContent = `${life.name}${life.cause}，享年 ${life.age} 歲，存款 ${money(life.money)}。`;
  }
}

function renderStats(life) {
  const rows = [];
  for (const [key, label] of STATS) {
    const bar = document.createElement("meter");
    Object.assign(bar, { min: 0, max: 100, low: 30, high: 70, optimum: 100, value: life[key] });
    const num = document.createElement("span");
    num.textContent = life[key];
    rows.push([label, bar, num]);
  }
  rows.push(["存款", money(life.money)]);

  $("stats").replaceChildren();
  for (const [label, ...value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.append(...value);
    $("stats").append(dt, dd);
  }
}

function renderLog(log) {
  $("log").replaceChildren();
  for (const e of [...log].reverse()) {
    const li = document.createElement("li");
    const age = document.createElement("b");
    age.textContent = `${e.age} 歲`;
    li.append(age, ` ${e.event} 你選了「${e.choice}」。${e.result}`);
    $("log").append(li);
  }
}

function deltaText(fx) {
  const parts = STATS.filter(([k]) => fx[k]).map(([k, label]) => `${label} ${fx[k] > 0 ? "+" : ""}${fx[k]}`);
  if (fx.money) parts.push(`存款 ${fx.money > 0 ? "+" : "−"}${money(Math.abs(fx.money))}`);
  return parts.join("、") || "沒什麼變化";
}

async function loadEvent() {
  showError(null);
  $("event").textContent = "命運正在寫下這一年…";
  $("choices").replaceChildren();
  for (const id of ["result", "deltas", "next", "source"]) $(id).hidden = true;
  try {
    const data = await api("/api/event", { id: gameId });
    renderLife(data.life);
    $("event").textContent = data.event.event;
    $("source").hidden = data.source !== "offline";
    data.event.choices.forEach((label, i) => {
      const btn = document.createElement("button");
      btn.textContent = label;
      btn.onclick = () => pick(i);
      $("choices").append(btn);
    });
  } catch (err) {
    showError(err);
    $("event").textContent = "這一年還沒寫出來。";
    $("next").hidden = false;
    $("next").textContent = "再試一次";
  }
}

async function pick(i) {
  showError(null);
  for (const btn of $("choices").querySelectorAll("button")) btn.disabled = true;
  try {
    const data = await api("/api/choose", { id: gameId, choice: i });
    $("choices").replaceChildren();
    $("result").textContent = data.result;
    $("deltas").textContent = deltaText(data.effects);
    $("result").hidden = false;
    $("deltas").hidden = false;
    renderLife(data.life);
    if (data.life.alive) {
      $("next").textContent = "過一年";
      $("next").hidden = false;
    }
  } catch (err) {
    showError(err);
    for (const btn of $("choices").querySelectorAll("button")) btn.disabled = false;
  }
}

async function start(name) {
  showError(null);
  try {
    const data = await api("/api/new", { name });
    gameId = data.id;
    $("start").hidden = true;
    $("game").hidden = false;
    $("card").hidden = false;
    $("dead").hidden = true;
    renderLife(data.life);
    await loadEvent();
  } catch (err) {
    showError(err);
  }
}

$("start").onsubmit = (e) => {
  e.preventDefault();
  start($("name").value);
};
$("next").onclick = loadEvent;
$("again").onclick = () => {
  $("game").hidden = true;
  $("start").hidden = false;
  $("name").value = "";
  $("name").focus();
};
