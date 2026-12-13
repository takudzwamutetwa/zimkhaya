/* Display preferences, applied before first paint so the page never flashes the wrong theme.
   Theme: "light" (default), "dark" or "auto" (follow the device). Data saver: smaller images, no heavy effects. */
(function () {
  "use strict";
  var root = document.documentElement;
  var dark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function get(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
  }
  function set(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* storage unavailable */ }
  }
  function applyTheme(choice) {
    var resolved = choice === "auto" ? (dark && dark.matches ? "dark" : "light") : choice;
    root.setAttribute("data-theme", resolved === "dark" ? "dark" : "light");
    root.setAttribute("data-theme-choice", choice);
  }
  function saverOn() {
    var saved = get("zk:data", "");
    if (saved === "on") return true;
    if (saved === "off") return false;
    var c = navigator.connection;
    return !!(c && c.saveData);
  }
  function lighten() {
    // Use the first (smallest) image candidate and drop the rest of the srcset.
    document.querySelectorAll("img[srcset]").forEach(function (img) {
      var first = (img.getAttribute("srcset") || "").split(",")[0].trim().split(" ")[0];
      if (first) { img.setAttribute("src", first); img.removeAttribute("srcset"); img.removeAttribute("sizes"); }
    });
  }
  function applySaver(on) {
    root.classList.toggle("data-light", on);
    if (on) {
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", lighten);
      else lighten();
    }
  }

  var choice = get("zk:theme", "light");
  applyTheme(choice);
  if (dark && dark.addEventListener) {
    dark.addEventListener("change", function () { if (get("zk:theme", "light") === "auto") applyTheme("auto"); });
  }
  applySaver(saverOn());

  window.zkPrefs = {
    theme: function () { return get("zk:theme", "light"); },
    setTheme: function (c) { set("zk:theme", c); applyTheme(c); },
    saver: saverOn,
    setSaver: function (on) {
      set("zk:data", on ? "on" : "off");
      if (on) applySaver(true);
      else location.reload(); // restoring full-size images needs a fresh load
    }
  };
})();
