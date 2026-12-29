(function () {
  var menu = document.getElementById("menu");
  document.querySelectorAll(".side a").forEach(function (a) { a.addEventListener("click", function () { menu.checked = false; }); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") menu.checked = false; });
  var now = document.querySelector(".side [aria-current]"), nav = document.querySelector(".side nav");
  if (now && now.offsetTop > nav.clientHeight) nav.scrollTop = now.offsetTop - nav.clientHeight / 2;
})();
/* One tooltip for every chart mark that carries data-tip; works with a mouse, a tap or the keyboard. */
(function () {
  var tip = document.createElement("div"), at = null;
  tip.className = "tip"; tip.setAttribute("role", "tooltip"); tip.id = "tip";
  function show(t) {
    if (at === t) return; hide(); at = t; tip.textContent = t.dataset.tip; document.body.appendChild(tip); t.setAttribute("aria-describedby", "tip");
    var r = t.getBoundingClientRect(), w = tip.offsetWidth, x = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2));
    tip.style.left = x + "px"; tip.style.top = (r.top - tip.offsetHeight - 8 > 0 ? r.top - tip.offsetHeight - 8 : r.bottom + 8) + "px";
  }
  function hide() { if (at) { at.removeAttribute("aria-describedby"); tip.remove(); at = null; } }
  function find(e) { return e.target.closest ? e.target.closest("[data-tip]") : null; }
  document.addEventListener("pointerover", function (e) { var t = find(e); if (t) show(t); else hide(); });
  document.addEventListener("focusin", function (e) { var t = find(e); if (t) show(t); else hide(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hide(); });
  addEventListener("scroll", hide, { passive: true });
})();
