// guard.html 的主流程：阿嬤說規則 → 程式反問確認 → 轉帳被擋 → 女兒手機收到通知，按放行或先擋著
// → 第三拍：詐團叫阿嬤關保護，關保護也要等冷靜期，女兒收到第二則通知。
// 翻譯只讀 GUARD_DEMO（src/guard/translate.py page 從 Bedrock 快取產生），頁面不連網；擋不擋全由 guard_rules.js 判斷。
(function () {
  const G = GuardRules, $ = id => document.getElementById(id);
  const OWNER = "王阿嬤";
  // ponytail: Demo 時鐘固定在比賽當天 10:00，到期時間和 Python 測試一字不差；真的版本用現在時間
  const NOW = new Date("2026-12-04T10:00:00");
  const KNOWN = { "008-000111222": new Date(+NOW - 200 * 864e5) };  // 女兒的帳戶 200 天前就匯過
  const PICKS = GUARD_DEMO.slice(0, 4);
  let draft = null, rule = null, held = null, change = null;

  for (const el of document.querySelectorAll(".now")) el.textContent = G.when(NOW);
  $("picks").replaceChildren(...PICKS.map(p => {
    const li = document.createElement("li"), b = Object.assign(document.createElement("button"), { textContent: p.sentence });
    b.onclick = () => { $("say").value = p.sentence; $("say").focus(); };
    li.append(b); return li;
  }));

  const glass = () => liquidGlass.apply(".glass");
  // 從詐騙健檢紅燈頁按我還是要匯進來：規則是平常和女兒一起設好的，直接到轉帳那一步
  // ponytail: 只認 from=red，帶第一句示範的規則；真的版本讀這個帳戶已經存好的規則
  if (new URLSearchParams(location.search).get("from") === "red") {
    $("fromRed").textContent = "剛才詐騙健檢亮了紅燈，你還是要匯。這條規則是你之前和女兒一起設的。";
    $("fromRed").hidden = false; showPay(G.parseRule(PICKS[0].rule));
  }
  const norm = s => s.replace(/\s+/g, "");

  $("translate").onclick = () => {
    const s = norm($("say").value), hit = GUARD_DEMO.find(p => norm(p.sentence) === s);
    $("confirm").hidden = true; draft = null;
    if (!s) return say("setSay", "先說一句，或點下面一句示範");
    // ponytail: 斷網 Demo 只認存過快取的句子；真的版本這裡送 Bedrock 翻譯，回來一樣先過 parseRule
    if (!hit) return say("setSay", "這句還沒翻過，斷網示範只認下面四句");
    if (hit.error) return say("setSay", "這句裡有規則裝不下的條件，請換個說法");
    draft = G.parseRule(hit.rule);  // AI 翻的規則在頁面上也再驗一次格式
    say("setSay", "");
    $("confirmText").textContent = G.confirmText(draft);
    $("confirmBy").textContent = "AWS Bedrock 上的 Claude 把這句話翻成規則，這句反問由程式照規則寫";
    $("confirm").hidden = false; glass();
  };
  $("no").onclick = () => { $("confirm").hidden = true; draft = null; $("say").value = ""; $("say").focus(); };
  $("yes").onclick = () => { showPay(draft); $("pay").scrollIntoView({ block: "start" }); };
  function showPay(r) {
    setRule(r);
    $("famWho").textContent = rule.contact + "的手機";
    $("set").hidden = true; $("pay").hidden = false; glass();
  }

  $("go").onclick = () => {
    const t = { amount: Number($("amount").value), payee: $("payee").value };
    let d;
    try { d = G.check(rule, KNOWN, t, NOW); } catch (e) { return say("paySay", "金額要填大於 0 的整數"); }
    held = d.hold ? d : null;
    $("held").hidden = !d.hold; $("notice").hidden = !d.hold; inbox(); say("famSay", "");
    if (!d.hold) { sent(t); return say("paySay", `已轉出 ${G.money(t.amount)}，沒碰到你的規則`); }
    $("heldTitle").textContent = "這筆先等一下"; paint("held", false); paint("notice", false);
    $("reasons").replaceChildren(...d.reasons.map(x => Object.assign(document.createElement("li"), { textContent: x })));
    // 預設家人到期沒回不放行，改臨櫃辦（rules SETTINGS.no_reply）
    const late = G.SETTINGS.no_reply === "auto" ? "" : `；${d.notify}到時沒回，要到分行臨櫃辦`;
    $("until").textContent = `要等到 ${G.when(d.until)}，已經通知${d.notify}${late}`;
    $("ok").hidden = true;
    $("notify").textContent = G.notifyText(d, OWNER);
    $("release").disabled = $("stop").disabled = false;
    say("paySay", "");
    glass(); $("held").scrollIntoView({ block: "nearest" });
  };

  // 第三拍：關保護走 requestChange，不是立刻生效；冷靜期內舊規則照常在擋
  $("off").onclick = () => {
    const c = G.requestChange(rule, null, NOW);
    if (c.apply_now) return setRule(null);
    change = c.hold;
    $("offReason").textContent = change.reasons[0];
    $("offUntil").textContent = `冷靜期到 ${G.when(change.until)} 才生效，已經通知${change.notify}`;
    $("notify2").textContent = G.notifyText(change, OWNER);
    // ponytail: 上一筆已經有結果就收起來，讓第三拍兩支手機在同一個畫面看得到
    if (held && G.status(held, NOW) !== "waiting") { $("held").hidden = true; say("paySay", ""); }
    $("fromRed").hidden = $("evalLine").hidden = true;  // 紅燈那張和誤報量那行也收起來，第三拍兩支手機在 1440×1000 放得下
    $("offAsk").hidden = true; $("offCard").hidden = $("notice2").hidden = false; inbox();
    $("release2").disabled = $("stop2").disabled = false;
    glass(); reveal("offCard");
  };

  // 兩則通知共用同一套家人按鈕：[阿嬤看到的, 女兒看到的, 卡片標題]
  const ANSWER = {
    transfer: {
      // 預設放行後還要阿嬤自己按一次（rules SETTINGS.owner_confirm），按了才轉出
      release: who => ["還差一步：你自己按我確定，才會轉出", `你按了我問過了放行，等${OWNER}自己再按一次才轉出`, `${who}放行了`],
      now: who => [`${who}問過了，這筆已經轉出`, "你按了我問過了放行，這筆已經轉出", "已經放行"],  // owner_confirm 關掉時
      ok: () => ["你也確定了，這筆已經轉出", `你按了我問過了放行，${OWNER}也自己確定了，這筆已經轉出`, "已經轉出"],
      stop: who => [`${who}按了先擋著，這筆不在 App 轉，要到分行臨櫃辦`, `你按了先擋著，${OWNER}要到分行臨櫃才能轉`, "先擋著"],
    },
    change: {
      release: who => [`${who}問過了，保護已經關掉`, "你按了同意關掉保護，保護已經關掉", "保護已經關掉"],
      stop: who => [`${who}按了先擋著，保護不關，要關得到分行臨櫃辦`, `你按了先擋著，${OWNER}的保護還開著`, "保護還開著"],
    },
  };
  const CARD = { transfer: ["", "held", "heldTitle", "paySay", "famSay", "notice"], change: ["2", "offCard", "offTitle", "offSay", "famSay2", "notice2"] };
  for (const kind of ["transfer", "change"]) for (const choice of ["release", "stop"]) {
    const [n, card, title, gmaSay, famSay, notice] = CARD[kind];
    $(choice + n).onclick = () => {
      let h = G.family(kind === "transfer" ? held : change, choice, NOW);
      const done = G.status(h, NOW) === "done", key = kind === "transfer" && choice === "release" && done ? "now" : choice;
      const [gma, fam, head] = ANSWER[kind][key](h.notify);
      // 第一筆女兒回了，詐團才打來叫阿嬤關保護；第二拍停在已經通知女兒
      if (kind === "transfer") {
        held = h;
        $("until").textContent = choice === "release" ? `${h.notify}問過了，不用再等` : `${h.notify}按了先擋著`;
        // 等確定時只留卡片裡那顆；紅燈那張和誤報量那行收起來，1440×1000 我確定和還差一步那行才不會被切掉
        if (G.status(h, NOW) === "confirm") { $("ok").hidden = !($("go").disabled = true); $("fromRed").hidden = $("evalLine").hidden = true; }
        else transferDone(h, done);
      } else { change = h; if (done) setRule(h.payload); }
      $("release" + n).disabled = $("stop" + n).disabled = true;
      say(gmaSay, gma); say(famSay, fam);
      $(title).textContent = head; paint(card, done); paint(notice, done);
      const tail = ["offAsk", "ok"].find(id => !$(id).hidden);
      if (tail) reveal(tail);  // 字都排好再捲，免得被上面多出的一行推到膠囊下
    };
  }

  // 阿嬤自己按我確定：女兒放行之後最後一步還是本人按
  $("ok").onclick = () => {
    held = G.ownerConfirm(held, NOW);
    const done = G.status(held, NOW) === "done", [gma, fam, head] = ANSWER.transfer.ok();
    $("ok").hidden = true; $("go").disabled = false; say("paySay", gma); say("famSay", fam);
    $("heldTitle").textContent = head; paint("held", done); paint("notice", done);
    transferDone(held, done); reveal("offAsk");
  };
  // 第一筆有結果了，詐團才打來叫阿嬤關保護；第二拍停在已經通知女兒
  function transferDone(h, done) {
    if (done) sent(h.payload);
    if (!change) $("offAsk").hidden = false;
  }

  // 兩支手機並排時捲到手機頂端，兩支一起看得到；一欄時只把這張捲到膠囊上面
  function reveal(id) {
    if (matchMedia("(min-width: 900px)").matches) document.querySelector(".phones").scrollIntoView({ block: "start" });
    else $(id).scrollIntoView({ block: "nearest" });
  }

  function setRule(r) {
    rule = r;
    // 誤報量那行是 src/guard/month_eval.py 對 Demo 第一句規則算的，別的規則不顯示
    $("evalLine").textContent = GUARD_EVAL.line;
    $("evalLine").hidden = !r || G.confirmText(r) !== G.confirmText(G.parseRule(PICKS[0].rule));
    $("ruleNow").textContent = r ? "現在的規則：" + G.confirmText(r).replace(/^所以是/, "").replace(/，對嗎$/, "") : "現在沒有防護規則";
  }
  // 轉出去的帳戶寫進匯過的名單，照架構.md：rules 不改 known，由呼叫的人寫
  function sent(t) { if (!(t.payee in KNOWN)) KNOWN[t.payee] = NOW; }
  function paint(id, done) { $(id).classList.toggle("green", done); $(id).classList.toggle("red", !done); }
  function inbox() { $("inboxEmpty").hidden = [...document.querySelectorAll(".notice")].some(n => !n.hidden); }

  function say(id, text) { $(id).textContent = text; }

  window.NAV = [
    { label: "回到詐騙健檢", run: () => { location.href = "index.html"; } },
    { label: "從頭再示範一次", run: () => { location.href = "guard.html"; } },
  ];
  addEventListener("resize", glass);
  glass();
})();
