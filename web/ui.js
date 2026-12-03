// Page chrome for the Stencil Labs layout: theme switch, stencil headings,
// the live stencil profile name and the footer wordmark. app.js owns the editor;
// this file only reads what it renders and never changes the profile store.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const pad2 = (n) => (n < 10 ? "0" : "") + n;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- theme: system until the switch is pressed, then remembered ---- */
  const root = document.documentElement;
  const sysDark = matchMedia("(prefers-color-scheme: dark)");
  const applyTheme = () => {
    const saved = localStorage.getItem("tf-theme");
    root.dataset.theme = saved || (sysDark.matches ? "dark" : "light");
  };
  applyTheme();
  sysDark.addEventListener("change", applyTheme);
  $("btn-theme").addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem("tf-theme", next); applyTheme();
  });

  Stencil.hydrate();
  $("copy-year").textContent = "© " + new Date().getFullYear() + " TouchFlex";

  /* ---- in-page anchors scroll without touching the URL ---- */
  document.addEventListener("click", (e) => {
    const a = e.target.closest("[data-go]");
    if (a) {
      e.preventDefault();
      const t = a.dataset.go === "#top" ? document.body : document.querySelector(a.dataset.go);
      (t === document.body ? window : null)?.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
      if (t && t !== document.body) t.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
      return;
    }
    const px = e.target.closest("[data-proxy],[data-proxy-label]");
    if (px) { e.preventDefault(); $(px.dataset.proxy || px.dataset.proxyLabel)?.click(); }
  });

  /* ---- hero: the profile's name in stencil, its counts ---- */
  let lastName = null;
  function syncHero() {
    const name = ($("p-name").value || "").trim() || "Untitled";
    if (name !== lastName) {
      lastName = name;
      const svg = Stencil.make(name, { sw: 1, gap: 0.34 });
      svg.setAttribute("preserveAspectRatio", "xMinYMid meet"); // long names shrink, left-aligned
      $("hero-name").replaceChildren(svg);
      $("hero-name-sr").textContent = name;
    }
    const active = document.querySelector("#profile-list li.active");
    const on = $("p-enabled").checked;
    $("hero-eyebrow").textContent = (on ? "Live profile" : "Disabled") + " · " + (active?.title || "Profile");
    $("profile-count").textContent = pad2(document.querySelectorAll("#profile-list li").length);
    const m = /^(\d+) items/.exec($("strip-meta").textContent || "");
    $("stat-items").firstChild.nodeValue = pad2(m ? Number(m[1]) : 0);
    $("stat-items").lastChild.textContent = m && m[1] === "1" ? " key" : " keys";
  }
  const mo = new MutationObserver(syncHero);
  mo.observe($("profile-list"), { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
  mo.observe($("strip-meta"), { childList: true, characterData: true, subtree: true });
  $("p-name").addEventListener("input", syncHero);
  $("p-enabled").addEventListener("change", syncHero);
  window.addEventListener("load", syncHero);

  /* ---- More menu closes on an outside click or Esc ---- */
  document.addEventListener("click", (e) => {
    const m = $("menu-more");
    if (!m.hidden && !e.target.closest(".menu-wrap")) { m.hidden = true; $("btn-more").setAttribute("aria-expanded", "false"); }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("menu-more").hidden) { $("menu-more").hidden = true; $("btn-more").setAttribute("aria-expanded", "false"); }
  });

  /* ---- footer wordmark: one column per letter ---- */
  const wm = $("wordmark"); const letters = [...wm.dataset.word];
  wm.style.setProperty("--n", String(letters.length));
  for (const ch of letters) { const c = document.createElement("div"); c.className = "sl-c"; c.append(Stencil.heavy(ch)); wm.append(c); }
})();
