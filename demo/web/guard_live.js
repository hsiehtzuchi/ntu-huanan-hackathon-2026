// guard.html?bot=1&key=…：網址由 bot.py 開機時印在終端機。轉出和關保護被頁面擋下時，真的打同源機器人的 POST /bank，
// 女兒手機收到 LINE 卡片；每 2 秒問 GET /bank/<編號>，女兒按了放行或先擋著，就替她按頁面上女兒那欄同一顆，畫面跟著變。
// 沒帶 bot=1 什麼都不做，照舊斷網模擬。
(function () {
  const q = new URLSearchParams(location.search);
  if (q.get("bot") !== "1") return;
  const $ = id => document.getElementById(id);
  const H = { "Content-Type": "application/json", "X-Bank-Key": q.get("key") || "" };
  const note = [...document.querySelectorAll("header .note")].pop();
  note.textContent = "接上真的機器人：被擋下時通知會推到女兒的 LINE，她在手機按了，這頁跟著變。王阿嬤和女兒都是虛構的。";
  // 頁面規則照舊用 guard.js 的示範日算，畫面上的示範時間改寫成真的現在，跟機器人推給女兒的時間同一套
  const clock = d => { for (const el of document.querySelectorAll(".now")) el.textContent = GuardRules.when(d); };
  clock(new Date());

  async function ask(body, release, stop, sayId, times) {
    try {
      const r = await fetch("bank", { method: "POST", headers: H, body: JSON.stringify(body) });
      if (!r.ok) throw new Error(r.status);
      const out = await r.json();
      if (!out.hold) return;
      // 頁面時鐘固定在示範日，機器人用真的時間；到期時間改成機器人推給女兒的那個，兩支手機對得起來
      const u = GuardRules.when(new Date(out.until));
      for (const id of times) $(id).textContent = $(id).textContent.replace(/\d\d\/\d\d \d\d:\d\d/, u);
      clock(new Date(out.now));  // 示範時間也換成機器人的現在，加上規則的 24 小時就是到期
      const tick = setInterval(async () => {
        try {
          const s = await (await fetch("bank/" + out.id, { headers: H })).json();
          if (s.status === "waiting") return;
          clearInterval(tick);
          $(s.status === "counter" ? stop : release).click();
        } catch (e) { /* 機器人重開或網路斷一下，下一次再問 */ }
      }, 2000);
    } catch (e) {
      $(sayId).textContent = "機器人沒有回應，女兒的手機收不到。請確認終端機的 bot.py 開著，網址帶 key。";
    }
  }
  // 頁面自己的按鈕先跑完（guard.js 先載入），擋下了才打機器人
  // ponytail: 頁面上女兒那欄的按鈕照樣按得到，按了只改這頁不改機器人；台上只用真手機按
  $("go").addEventListener("click", () => {
    if ($("held").hidden) return;
    ask({ type: "transfer", amount: Number($("amount").value), payee: $("payee").value }, "release", "stop", "paySay", ["until", "notify"]);
  });
  $("off").addEventListener("click", () => {
    if ($("offCard").hidden) return;
    ask({ type: "change", rule: null }, "release2", "stop2", "offSay", ["offUntil", "notify2"]);
  });
})();
