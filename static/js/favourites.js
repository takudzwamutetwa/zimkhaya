/* Favourites live on this device only (localStorage). Loaded on every page. */
(function () {
  "use strict";
  var KEY = "zimstay:favs";
  document.documentElement.classList.add("js");

  function read() {
    try {
      var list = JSON.parse(localStorage.getItem(KEY) || "[]");
      return Array.isArray(list) ? list : [];
    } catch (e) { return []; }
  }
  function write(list) {
    try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) { /* storage unavailable */ }
  }
  function sync() {
    var list = read();
    document.querySelectorAll("[data-fav]").forEach(function (btn) {
      btn.setAttribute("aria-pressed", list.indexOf(btn.getAttribute("data-fav")) !== -1 ? "true" : "false");
    });
    document.querySelectorAll("[data-fav-count]").forEach(function (badge) {
      badge.textContent = String(list.length);
      badge.hidden = list.length === 0;
    });
  }
  window.zimstayFavs = { read: read, sync: sync };

  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-fav]");
    if (!btn) return;
    event.preventDefault();
    var ref = btn.getAttribute("data-fav");
    var list = read();
    var i = list.indexOf(ref);
    if (i === -1) { list.push(ref); } else { list.splice(i, 1); }
    write(list);
    sync();
    var grid = document.getElementById("fav-grid");
    if (grid && i !== -1 && grid.contains(btn)) {
      var card = btn.closest(".card");
      if (card) card.remove();
      if (!grid.querySelector(".card")) {
        grid.innerHTML = '<p class="empty-note">No saved places yet. Tap the heart on a listing to save it here.</p>';
      }
    }
  });

  document.addEventListener("DOMContentLoaded", sync);
})();
