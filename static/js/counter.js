/* Live character counter for the message box, and a "Sending..." state on the submit button. */
(function () {
  "use strict";
  var box = document.querySelector("[data-counter]");
  var out = document.querySelector("[data-counter-out]");
  if (box && out) {
    var max = parseInt(box.getAttribute("data-counter"), 10);
    var update = function () {
      var left = max - box.value.length;
      out.textContent = left + (left === 1 ? " character left" : " characters left");
    };
    box.addEventListener("input", update);
    update();
  }
  var form = document.querySelector("[data-loading-form]");
  if (form) {
    form.addEventListener("submit", function () {
      var btn = form.querySelector("[data-submit]");
      if (btn) { btn.disabled = true; btn.textContent = "Sending..."; }
    });
    window.addEventListener("pageshow", function (e) {
      var btn = form.querySelector("[data-submit]");
      if (e.persisted && btn) { btn.disabled = false; btn.textContent = "Send request"; }
    });
  }
})();
