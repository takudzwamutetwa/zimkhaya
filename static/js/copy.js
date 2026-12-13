/* Copy button for the private manage link.
   Markup: <button command="--copy" commandfor="manage-link"> plus a [data-copy-status] live region.
   Invoker Commands deliver a "command" event to the target; the click fallback below covers older browsers. */
(function () {
  "use strict";
  var status = document.querySelector("[data-copy-status]");
  var timer = null;

  function report(ok) {
    if (!status) return;
    clearTimeout(timer);
    status.textContent = "";
    // Re-set on the next frame so an identical repeat message is still announced.
    requestAnimationFrame(function () {
      status.textContent = ok ? "Link copied. Paste it somewhere safe." : "Could not copy. Press and hold the link to copy it.";
    });
    timer = setTimeout(function () { status.textContent = ""; }, 6000);
  }

  async function copy(field) {
    var text = field.matches("input,textarea") ? field.value : field.innerText.trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      report(true);
    } catch (e) {
      field.focus();
      field.select && field.select();
      report(false); // clipboard needs HTTPS (or localhost) and permission
    }
  }

  // "command" does not bubble, so listen in the capture phase.
  document.addEventListener("command", function (e) {
    if (e.command === "--copy" && e.target) copy(e.target);
  }, true);

  if (!("CommandEvent" in window)) {
    document.addEventListener("click", function (e) {
      var btn = e.target.closest('button[command="--copy"]');
      if (!btn) return;
      var target = document.getElementById(btn.getAttribute("commandfor"));
      if (target) copy(target);
    });
  }

  // Select the whole link when the field is focused, so it can also be copied by hand.
  document.addEventListener("focusin", function (e) {
    if (e.target.matches && e.target.matches("input[readonly]")) e.target.select();
  });
})();
