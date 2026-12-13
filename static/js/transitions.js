/* Shared-photo transition: the card photo you tap grows into the listing's first photo.
   Cross-document view transitions (Chrome and Edge 126+, Safari 18.2+). Everywhere else pages simply load. */
(function () {
  "use strict";
  var NAME = "listing-photo";

  window.addEventListener("pageswap", function (event) {
    if (!event.viewTransition || !event.activation || !event.activation.entry) return;
    var target = new URL(event.activation.entry.url);
    var link = Array.prototype.find.call(document.querySelectorAll("a.card-link"), function (a) {
      return new URL(a.href).pathname === target.pathname;
    });
    var img = link && link.closest(".card") && link.closest(".card").querySelector(".card-media img");
    if (!img) return;
    img.style.viewTransitionName = NAME;
    event.viewTransition.finished.finally(function () { img.style.viewTransitionName = ""; });
  });

  window.addEventListener("pagereveal", function (event) {
    if (!event.viewTransition) return;
    var hero = document.querySelector("[data-gallery] .gallery-slide img");
    if (!hero) return;
    hero.style.viewTransitionName = NAME;
    event.viewTransition.finished.finally(function () { hero.style.viewTransitionName = ""; });
  });
})();
