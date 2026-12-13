/* Confirmation dialogs. Buttons marked data-open-dialog open the dialog with that id as a modal.
   closedby="any" gives light-dismiss where supported; the click handler below covers Safari. */
(function () {
  "use strict";
  var lastTrigger = null;

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-open-dialog]");
    if (opener) {
      var dialog = document.getElementById(opener.getAttribute("data-open-dialog"));
      if (dialog && typeof dialog.showModal === "function") {
        lastTrigger = opener;
        dialog.showModal();
      }
      return;
    }
    var closer = event.target.closest("[data-close-dialog]");
    if (closer) {
      var parent = closer.closest("dialog");
      if (parent) parent.close();
      return;
    }
    // Backdrop click: the event target is the dialog itself, outside its content box.
    var d = event.target;
    if (d instanceof HTMLDialogElement && !("closedBy" in d)) {
      var r = d.getBoundingClientRect();
      var inside = event.clientX >= r.left && event.clientX <= r.right && event.clientY >= r.top && event.clientY <= r.bottom;
      if (!inside) d.close();
    }
  });

  // Return focus to the button that opened the dialog so keyboard users keep their place.
  document.addEventListener("close", function (event) {
    if (event.target instanceof HTMLDialogElement && lastTrigger) {
      lastTrigger.focus();
      lastTrigger = null;
    }
  }, true);
})();
