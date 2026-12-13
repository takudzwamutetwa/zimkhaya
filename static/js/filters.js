/* Search page enhancements: live result count, tidy URLs, auto-submit sort.
   The filter sheet itself is a native <dialog> opened with command="show-modal", so the browser
   handles focus, Escape, the inert page and click-outside (closedby="any"). */
(function () {
  "use strict";
  var form = document.getElementById("filters");
  if (!form) return;
  var dialog = document.getElementById("filters-dialog");
  var apply = form.querySelector("[data-apply]");
  var url = form.getAttribute("data-count-url");
  var timer = null;

  function params() {
    var qs = new URLSearchParams();
    new FormData(form).forEach(function (value, key) { if (String(value) !== "") qs.append(key, value); });
    return qs.toString();
  }
  async function update() {
    if (!apply || !url) return;
    try {
      var r = await fetch(url + "?" + params(), { credentials: "same-origin" });
      var d = await r.json();
      apply.textContent = d.count === 1 ? "Show 1 place" : "Show " + d.count + " places";
    } catch (e) { /* keep the default label */ }
  }
  form.addEventListener("change", function () { clearTimeout(timer); timer = setTimeout(update, 250); });
  form.addEventListener("input", function (e) {
    if (e.target.type === "number") { clearTimeout(timer); timer = setTimeout(update, 400); }
  });

  // Empty fields are not sent, so shared URLs stay short.
  form.addEventListener("submit", function () {
    form.querySelectorAll("input,select").forEach(function (el) {
      if (el.type !== "radio" && el.type !== "checkbox" && el.value === "") el.disabled = true;
      if (el.type === "radio" && el.value === "" && el.checked) el.disabled = true;
    });
  });

  if (!dialog) return;

  // Refresh the count label each time the sheet is opened.
  document.addEventListener("click", function (e) { if (e.target.closest(".filter-btn")) update(); });

  // Where the sheet is also the desktop sidebar, a modal left open across a resize would be stranded.
  window.matchMedia("(width >= 64em)").addEventListener("change", function (e) {
    if (e.matches && dialog.open && dialog.matches(":modal")) dialog.close();
  });

  // Fallback for browsers without Invoker Commands (before Safari 26.2 / Firefox 144): same markup, same result.
  if (!("commandForElement" in HTMLButtonElement.prototype)) {
    document.addEventListener("click", function (e) {
      var btn = e.target.closest("button[command][commandfor]");
      if (!btn) return;
      var target = document.getElementById(btn.getAttribute("commandfor"));
      if (!target || target !== dialog) return;
      var cmd = btn.getAttribute("command");
      if (cmd === "show-modal" && !dialog.open) dialog.showModal();
      else if (cmd === "close") dialog.close();
    });
  }

  // closedby="any" light dismiss is missing in Safari: close when a press starts and ends outside the sheet.
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    var outside = function (e) {
      var r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    var pressedOutside = false;
    dialog.addEventListener("pointerdown", function (e) { pressedOutside = dialog.matches(":modal") && outside(e); });
    dialog.addEventListener("pointerup", function (e) { if (pressedOutside && outside(e)) dialog.close(); });
  }
})();
