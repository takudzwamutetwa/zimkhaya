/* Keeps aria-invalid in step with native validation, without errors appearing while someone is still typing.
   CSS shows the error look with :user-invalid, which only matches after the field was edited and left, or the form was submitted. */
(function () {
  "use strict";
  var FIELDS = "input,select,textarea";

  // A failed submit fires "invalid" on each bad field.
  document.addEventListener("invalid", function (e) {
    var f = e.target;
    if (f.matches && f.matches(FIELDS)) f.setAttribute("aria-invalid", "true");
  }, true);

  // Clear the flag once the value is fine again (checked on input and when leaving the field).
  function recheck(e) {
    var f = e.target;
    if (!f.matches || !f.matches(FIELDS) || !f.hasAttribute("aria-invalid")) return;
    if (f.checkValidity()) f.removeAttribute("aria-invalid");
  }
  document.addEventListener("input", recheck);
  document.addEventListener("change", recheck);
})();
