/* Listing gallery: arrows, thumbnails, counter, spoken status and a full-screen viewer.
   Native scroll snap does the work; this file only wires the controls. Without it the gallery is a plain swipe row. */
(function () {
  "use strict";
  var root = document.querySelector("[data-gallery]");
  if (!root) return;
  var track = root.querySelector(".gallery-track");
  if (!track) return;
  var slides = track.querySelectorAll(".gallery-slide");
  var counter = root.querySelector("[data-count]");
  var live = root.querySelector("[data-gallery-status]");
  var thumbs = document.querySelectorAll("[data-goto]");
  var total = slides.length;
  var index = 0;
  var announced = -1;
  var pending = null; // slide a button/thumbnail is scrolling to; ignore live marking until it settles
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)");

  function nearest() { return Math.round(track.scrollLeft / track.clientWidth); }
  function go(i) {
    i = Math.max(0, Math.min(total - 1, i));
    pending = i;
    mark(i); // update the counter and thumbnails when the choice is made, not after the scroll
    track.scrollTo({ left: slides[i].offsetLeft - track.offsetLeft, behavior: reduce.matches ? "auto" : "smooth" });
  }
  function mark(i) {
    index = i;
    if (counter) counter.textContent = (i + 1) + " / " + total;
    thumbs.forEach(function (t, n) { t.setAttribute("aria-current", n === i ? "true" : "false"); });
  }

  // Live marker while dragging, once per frame.
  var ticking = false;
  track.addEventListener("scroll", function () {
    if (ticking || pending !== null) return;
    ticking = true;
    requestAnimationFrame(function () { ticking = false; mark(nearest()); });
  });
  // Spoken status once scrolling has settled (scrollend, with a debounce where it is missing).
  function settled() {
    pending = null;
    var i = nearest();
    mark(i);
    if (live && i !== announced) { live.textContent = "Photo " + (i + 1) + " of " + total; }
    announced = i;
  }
  if ("onscrollend" in window) {
    track.addEventListener("scrollend", settled);
  } else {
    var t = null;
    track.addEventListener("scroll", function () { clearTimeout(t); t = setTimeout(settled, 120); });
  }

  if (total > 1) {
    [["prev", "chevron-left", "Previous photo", -1], ["next", "chevron-right", "Next photo", 1]].forEach(function (d) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "gallery-nav gallery-" + d[0];
      b.setAttribute("aria-label", d[2]);
      b.innerHTML = '<svg class="icon" aria-hidden="true" focusable="false"><use href="#i-' + d[1] + '"></use></svg>';
      b.addEventListener("click", function () { go(index + d[3]); });
      root.appendChild(b);
    });
    mark(0);
    announced = 0; // load stays silent
  }
  thumbs.forEach(function (t) {
    t.addEventListener("click", function () { go(parseInt(t.getAttribute("data-goto"), 10)); });
  });
  track.addEventListener("keydown", function (e) {
    if (e.target !== track) return; // leave keys alone when a link inside has focus
    if (e.key === "ArrowRight") { e.preventDefault(); go(index + 1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); go(index - 1); }
  });

  // Full-screen viewer: a native modal dialog with arrows, swipe, keys and a thumbnail strip.
  // Escape, focus return and the inert page come from <dialog>.
  if (typeof HTMLDialogElement === "undefined") return;
  var links = Array.prototype.slice.call(track.querySelectorAll("[data-full]"));
  if (!links.length) return;
  var dialog = document.createElement("dialog");
  dialog.className = "lightbox";
  dialog.setAttribute("closedby", "any");
  dialog.setAttribute("aria-label", "Photo viewer");
  var icon = function (name) { return '<svg class="icon" aria-hidden="true" focusable="false"><use href="#i-' + name + '"></use></svg>'; };
  dialog.innerHTML =
    '<form method="dialog"><button class="lightbox-close" aria-label="Close photo viewer" autofocus>' + icon("close") + '</button></form>' +
    '<div class="lightbox-stage"><img alt=""></div>' +
    (links.length > 1
      ? '<button type="button" class="lightbox-nav lightbox-prev" aria-label="Previous photo">' + icon("chevron-left") + '</button>' +
        '<button type="button" class="lightbox-nav lightbox-next" aria-label="Next photo">' + icon("chevron-right") + '</button>' +
        '<p class="lightbox-count" role="status"></p><ul class="lightbox-thumbs"></ul>'
      : '');
  document.body.appendChild(dialog);
  var big = dialog.querySelector(".lightbox-stage img");
  var count = dialog.querySelector(".lightbox-count");
  var strip = dialog.querySelector(".lightbox-thumbs");
  var current = 0;

  if (strip) {
    links.forEach(function (a, i) {
      var li = document.createElement("li");
      var b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-label", "Photo " + (i + 1));
      var im = document.createElement("img");
      var small = thumbs[i] && thumbs[i].querySelector("img");
      im.src = small ? small.getAttribute("src") : a.querySelector("img").getAttribute("src");
      im.alt = "";
      b.appendChild(im);
      b.addEventListener("click", function () { show(i); });
      li.appendChild(b);
      strip.appendChild(li);
    });
  }
  function show(i) {
    current = (i + links.length) % links.length;
    big.src = links[current].getAttribute("href");
    big.alt = links[current].querySelector("img").alt;
    if (count) count.textContent = "Photo " + (current + 1) + " of " + links.length;
    if (strip) Array.prototype.forEach.call(strip.querySelectorAll("button"), function (b, n) {
      b.setAttribute("aria-current", n === current ? "true" : "false");
      if (n === current) b.scrollIntoView({ block: "nearest", inline: "center" });
    });
  }
  track.addEventListener("click", function (e) {
    var link = e.target.closest("[data-full]");
    if (!link) return;
    e.preventDefault();
    show(links.indexOf(link));
    dialog.showModal();
  });
  dialog.addEventListener("click", function (e) {
    var nav = e.target.closest(".lightbox-nav");
    if (nav) show(current + (nav.classList.contains("lightbox-next") ? 1 : -1));
  });
  dialog.addEventListener("keydown", function (e) {
    if (e.key === "ArrowRight") { e.preventDefault(); show(current + 1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); show(current - 1); }
  });
  // Swipe left or right on the photo.
  var startX = null;
  var stage = dialog.querySelector(".lightbox-stage");
  stage.addEventListener("pointerdown", function (e) { startX = e.clientX; });
  stage.addEventListener("pointerup", function (e) {
    if (startX === null) return;
    var dx = e.clientX - startX;
    startX = null;
    if (Math.abs(dx) > 50 && links.length > 1) show(current + (dx < 0 ? 1 : -1));
  });
  stage.addEventListener("pointercancel", function () { startX = null; });
  // Safari lacks closedby: close on a click on the dark backdrop itself.
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    dialog.addEventListener("click", function (e) { if (e.target === dialog || e.target === stage) dialog.close(); });
  }
})();
