// 帳戶防護規則：src/guard/rules.py 逐行照抄成 JS，頁面上判斷不叫 AI，同一筆匯款永遠同一個結果。
// 改 rules.py 就要跟著改這裡；tests/guard/vectors.json 是兩邊共用的測試向量，對不上 pytest 會紅。
// 瀏覽器裡是全域 GuardRules，node 裡是 module.exports。
(function () {
  const HOUR = 3600e3, DAY = 24 * HOUR;
  const COOLDOWN = 24 * HOUR, NEW_PAYEE_DAYS = 30, NEW_REASON = "這個帳戶第一次匯";
  // 可切換的設定，照 rules.py SETTINGS：家人到期沒回要臨櫃辦、家人放行後本人再按一次確認；只管匯款
  const SETTINGS = { no_reply: "counter", owner_confirm: true };
  const FIELDS = { new_payee_only: "boolean", min_amount: "int", hold_hours: "int", contact: "string" };

  class RuleError extends Error {}
  const isInt = x => typeof x === "number" && Number.isInteger(x);

  // ponytail: JSON 的 50000.0 在 JS 會變成整數 50000 被收下，Python 會拒收；模型沒這樣回過，向量也不收這種
  function parseRule(raw) {
    let rule = raw;
    if (typeof raw === "string") {
      try { rule = JSON.parse(raw); } catch (e) { throw new RuleError("不是 JSON：" + e.message); }
    }
    const keys = rule && typeof rule === "object" && !Array.isArray(rule) ? Object.keys(rule).sort() : null;
    if (!keys || keys.join() !== Object.keys(FIELDS).sort().join()) throw new RuleError("欄位要剛好是四個");
    for (const [k, t] of Object.entries(FIELDS))
      if (t === "int" ? !isInt(rule[k]) : typeof rule[k] !== t) throw new RuleError(k + " 型別要是 " + t);
    if (!(1 <= rule.min_amount && rule.min_amount <= 100000000)) throw new RuleError("min_amount 要在 1 到 1 億");
    if (!(1 <= rule.hold_hours && rule.hold_hours <= 168)) throw new RuleError("hold_hours 要在 1 到 168");
    const contact = rule.contact.trim();
    if (!(1 <= [...contact].length && [...contact].length <= 20)) throw new RuleError("contact 要 1 到 20 字");
    return { ...rule, contact };
  }

  const money = n => n % 10000 === 0 ? `${Math.floor(n / 10000)} 萬元` : `${n.toLocaleString("en-US")} 元`;

  function confirmText(rule) {
    const who = rule.new_payee_only ? "第一次匯的帳戶" : "任何帳戶";
    return `所以是匯給${who}、金額 ${money(rule.min_amount)}以上，就先等 ${rule.hold_hours} 小時並通知${rule.contact}，對嗎`;
  }

  function isNewPayee(known, payee, now) {
    const first = known[payee];
    return first == null || now - first < NEW_PAYEE_DAYS * DAY;
  }

  const hold = (kind, payload, reasons, until, notify) =>
    ({ hold: true, kind, payload, reasons, until, notify, family: null });

  // rule 是 null 代表沒開保護。known 是 {帳號: 第一次匯款時間}。
  function check(rule, known, transfer, now) {
    const { amount, payee } = transfer;
    if (!isInt(amount) || amount <= 0 || !payee) throw new RuleError("匯款要有正整數金額和收款帳號");
    const no = { hold: false, reasons: [], until: null, notify: null };
    if (rule == null || amount < rule.min_amount) return no;
    const reasons = [];
    if (rule.new_payee_only) {
      if (!isNewPayee(known, payee, now)) return no;
      reasons.push(NEW_REASON);
    }
    reasons.push(`金額 ${money(amount)}，到了你設的 ${money(rule.min_amount)}`);
    return hold("transfer", transfer, reasons, new Date(+now + rule.hold_hours * HOUR), rule.contact);
  }

  function stricterOrSame(n, o) {
    if (n == null) return o == null;
    if (o == null) return true;
    return n.min_amount <= o.min_amount && n.hold_hours >= o.hold_hours
      && (o.new_payee_only || !n.new_payee_only) && n.contact === o.contact;
  }

  function requestChange(o, n, now) {
    if (stricterOrSame(n, o)) return { apply_now: true, hold: null };
    const why = n == null ? "要關掉帳戶防護" : "要放寬帳戶防護規則";
    return { apply_now: false, hold: hold("change", n, [why], new Date(+now + COOLDOWN), o.contact) };
  }

  function status(h, now, cfg = SETTINGS) {
    const pay = h.kind === "transfer";
    if (h.family === "stop") return "counter";
    if (h.family === "release") return pay && cfg.owner_confirm && !h.owner_ok ? "confirm" : "done";
    if (now >= h.until) return pay && cfg.no_reply !== "auto" ? "counter" : "done";
    return "waiting";
  }

  function ownerConfirm(h, now, cfg = SETTINGS) {
    return status(h, now, cfg) !== "confirm" ? h : { ...h, owner_ok: true };
  }

  function family(h, choice, now) {
    if (choice !== "release" && choice !== "stop") throw new RuleError("家人只能按 release 或 stop");
    if (status(h, now) !== "waiting") return h;
    return { ...h, family: choice };
  }

  const p2 = n => String(n).padStart(2, "0");
  const when = d => `${p2(d.getMonth() + 1)}/${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}`;

  function notifyText(h, owner) {
    const yes = h.kind === "transfer" ? "我問過了放行" : h.payload === null ? "同意關掉保護" : "同意放寬規則";  // 照 rules.py：不像放行匯款
    const ask = `請先打給${owner}問清楚，再按${yes}或先擋著`;
    if (h.kind === "change") return `${owner}${h.reasons[0]}，冷靜期到 ${when(h.until)} 才生效。${ask}`;
    const t = h.payload, why = h.reasons.includes(NEW_REASON) ? `，${NEW_REASON}` : "";
    return `${owner}要匯 ${money(t.amount)}到尾號 ${t.payee.slice(-4)} 的帳戶${why}，先等到 ${when(h.until)}。${ask}`;
  }

  const api = { SETTINGS, COOLDOWN, NEW_REASON, RuleError, parseRule, money, confirmText, check, stricterOrSame,
                requestChange, status, ownerConfirm, family, notifyText, when };
  if (typeof module !== "undefined") module.exports = api; else window.GuardRules = api;
})();
