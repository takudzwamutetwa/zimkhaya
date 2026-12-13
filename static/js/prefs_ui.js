/* Footer controls: theme, data saver, ZiG/US$ switch, install prompt. */
(function () {
  "use strict";
  var prefs = window.zkPrefs;

  // ---- theme ----
  var themeButtons = document.querySelectorAll("[data-theme-set]");
  function syncTheme() {
    var current = prefs ? prefs.theme() : "light";
    themeButtons.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-theme-set") === current ? "true" : "false"); });
  }
  themeButtons.forEach(function (b) {
    b.addEventListener("click", function () { if (prefs) { prefs.setTheme(b.getAttribute("data-theme-set")); syncTheme(); } });
  });
  syncTheme();

  // ---- data saver ----
  var saver = document.querySelector("[data-datasaver]");
  if (saver && prefs) {
    saver.setAttribute("aria-pressed", prefs.saver() ? "true" : "false");
    saver.addEventListener("click", function () {
      var on = saver.getAttribute("aria-pressed") !== "true";
      saver.setAttribute("aria-pressed", on ? "true" : "false");
      prefs.setSaver(on);
    });
  }

  // ---- currency (approximate ZiG, only when the site has a rate) ----
  var meta = document.querySelector('meta[name="zig-rate"]');
  var rate = meta ? parseFloat(meta.getAttribute("content")) : 0;
  var KEY = "zk:currency";
  function currency() { try { return localStorage.getItem(KEY) === "zig" && rate > 0 ? "zig" : "usd"; } catch (e) { return "usd"; } }
  function applyCurrency() {
    var zig = currency() === "zig";
    document.querySelectorAll("[data-usd]").forEach(function (el) {
      if (!el.hasAttribute("data-usd-text")) el.setAttribute("data-usd-text", el.textContent);
      var usd = parseFloat(el.getAttribute("data-usd"));
      el.textContent = zig && usd > 0 ? "ZiG " + Math.round(usd * rate).toLocaleString("en-US") : el.getAttribute("data-usd-text");
    });
    document.querySelectorAll("[data-currency-toggle]").forEach(function (b) {
      b.setAttribute("aria-pressed", zig ? "true" : "false");
      var label = b.querySelector("[data-currency-label]");
      if (label) label.textContent = zig ? "Show prices in US$" : "Show prices in ZiG";
    });
  }
  window.zkApplyCurrency = applyCurrency;
  document.querySelectorAll("[data-currency-toggle]").forEach(function (b) {
    b.addEventListener("click", function () {
      try { localStorage.setItem(KEY, currency() === "zig" ? "usd" : "zig"); } catch (e) { /* storage unavailable */ }
      applyCurrency();
    });
  });
  applyCurrency();

  // ---- install prompt ----
  var install = document.querySelector("[data-install]");
  var deferred = null;
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferred = e;
    if (install) install.hidden = false;
  });
  if (install) {
    install.addEventListener("click", function () {
      if (!deferred) return;
      deferred.prompt();
      deferred.userChoice.finally(function () { deferred = null; install.hidden = true; });
    });
  }
  window.addEventListener("appinstalled", function () { if (install) install.hidden = true; });
})();
