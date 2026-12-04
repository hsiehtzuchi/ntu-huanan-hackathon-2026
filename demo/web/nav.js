// 底部變形導覽列，各頁共用。選單項目只改 NAV：label 是字，run 是點了做什麼，when 回傳 false 的這一頁不顯示。
// run 叫的是 index.html 的 show()，所以這支要放在頁面主程式後面載入。
// 底部只留一列 #dock：頁面有 #rejudge 就搬進來放左邊，膠囊放右邊，同一列貼底，不疊兩層。
(function () {
  const $ = id => document.getElementById(id);
  let sayTimer;
  const say = t => { $("navsay").textContent = t; clearTimeout(sayTimer); if (t) sayTimer = setTimeout(() => say(""), 5000); };  // 5 秒自己消失
  // 別頁先設 window.NAV 就用那一頁自己的選單，例如 guard.html
  const NAV = window.NAV || [
    { label: "檢查一則訊息", run: () => show(null) },
    // ponytail: Demo 不真的撥號，和結果頁三顆按鈕同一句示意
    { label: "打 165", run: () => say("Demo 示意：真的版本會直接撥給 165 反詐騙專線") },
    { label: "打給家人", run: () => say("Demo 示意：真的版本會直接撥給家人") },
    { label: "我的防護規則", run: () => { location.href = "guard.html"; } },
    { label: "這些判斷從哪來", when: () => !$("result").hidden,
      run: () => { $("from").open = true; $("from").scrollIntoView({ block: "start" }); } },
  ];

  const nav = Object.assign(document.createElement("nav"), { id: "nav", className: "glass" });
  nav.setAttribute("aria-label", "選單");
  nav.innerHTML = '<ul id="navlist" inert></ul><button id="navbtn" aria-expanded="false" aria-controls="navlist">選單</button>';
  const note = Object.assign(document.createElement("p"), { id: "navsay", onclick: () => say("") });
  note.setAttribute("role", "status");
  const dock = Object.assign(document.createElement("div"), { id: "dock" });
  if ($("rejudge")) dock.append($("rejudge"));
  dock.append(nav);
  document.body.append(note, dock);

  function toggle(open) {
    if (open) {
      say("");
      $("navlist").replaceChildren(...NAV.filter(x => !x.when || x.when()).map(x => {
        const li = document.createElement("li"), b = Object.assign(document.createElement("button"), { textContent: x.label });
        b.onclick = () => { toggle(false); x.run(); };
        li.append(b); return li;
      }));
    }
    nav.classList.toggle("open", open); $("navlist").inert = !open;
    $("navbtn").setAttribute("aria-expanded", open); $("navbtn").textContent = open ? "收起" : "選單";
    liquidGlass.apply("#nav");  // 減少動態時沒有轉場，直接照新大小重畫
    if (open) $("navlist").querySelector("button").focus();
  }
  const isOpen = () => nav.classList.contains("open");
  addEventListener("keydown", e => { if (e.key === "Escape" && isOpen()) { toggle(false); $("navbtn").focus(); } });
  addEventListener("pointerdown", e => { if (isOpen() && !nav.contains(e.target)) toggle(false); });
  $("navbtn").onclick = () => toggle(!isOpen());
  nav.addEventListener("transitionend", e => e.propertyName === "height" && liquidGlass.apply("#nav"));  // 長完再照最後大小畫折射
  liquidGlass.apply("#nav");
})();
