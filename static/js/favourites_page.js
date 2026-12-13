/* Fills the Saved places page from the refs stored on this device. */
(function () {
  "use strict";
  var grid = document.getElementById("fav-grid");
  if (!grid || !window.zimstayFavs) return;
  var refs = window.zimstayFavs.read();
  if (!refs.length) {
    grid.innerHTML = '<p class="empty-note">No saved places yet. Tap the heart on a listing to save it here.</p>';
    return;
  }
  // Placeholder cards while the saved places load.
  var skeleton = "";
  for (var n = 0; n < Math.min(refs.length, 3); n++) {
    skeleton += '<article class="card card-skeleton" aria-hidden="true"><div class="card-media skeleton"></div><div class="card-body"><div class="skeleton skeleton-line"></div><div class="skeleton skeleton-line skeleton-short"></div></div></article>';
  }
  grid.innerHTML = skeleton;
  grid.setAttribute("aria-busy", "true");
  fetch(grid.getAttribute("data-url") + "?refs=" + encodeURIComponent(refs.join(",")), { credentials: "same-origin" })
    .then(function (r) { if (!r.ok) throw new Error("bad response"); return r.text(); })
    .then(function (html) { grid.innerHTML = html; grid.removeAttribute("aria-busy"); window.zimstayFavs.sync(); if (window.zkApplyCurrency) window.zkApplyCurrency(); })
    .catch(function () {
      grid.removeAttribute("aria-busy");
      grid.innerHTML = '<p class="empty-note">Could not load your saved places. Please try again.</p>';
    });
})();
