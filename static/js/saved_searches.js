/* Saved searches live on this device only (localStorage), like saved places. */
(function () {
  "use strict";
  var box = document.querySelector("[data-saved-searches]");
  if (!box) return;
  var KEY = "zk:searches";
  var MAX = 8;
  var saveBtn = box.querySelector("[data-save-search]");
  var details = box.querySelector("[data-saved-list]");
  var list = details.querySelector("ul");
  var status = box.querySelector("[data-saved-status]");

  function read() {
    try { var v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v : []; } catch (e) { return []; }
  }
  function write(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch (e) { /* storage unavailable */ } }
  function say(text) { if (status) { status.textContent = ""; requestAnimationFrame(function () { status.textContent = text; }); } }

  function labelFor() {
    var chips = Array.prototype.map.call(document.querySelectorAll(".chips-active .chip-removable"), function (c) {
      return (c.getAttribute("aria-label") || "").replace(/^Remove filter /, "").trim();
    }).filter(Boolean);
    return chips.length ? chips.join(", ") : "All places";
  }
  function render() {
    var items = read();
    list.textContent = "";
    items.forEach(function (item, i) {
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = location.pathname + (item.qs ? "?" + item.qs : "");
      a.textContent = item.label;
      var rm = document.createElement("button");
      rm.type = "button";
      rm.className = "link-btn";
      rm.textContent = "Remove";
      rm.setAttribute("aria-label", "Remove saved search " + item.label);
      rm.addEventListener("click", function () {
        var all = read(); all.splice(i, 1); write(all); render(); say("Saved search removed");
      });
      li.appendChild(a); li.appendChild(rm); list.appendChild(li);
    });
    details.hidden = items.length === 0;
  }

  saveBtn.addEventListener("click", function () {
    var qs = location.search.replace(/^\?/, "").replace(/(^|&)page=\d+/, "").replace(/^&/, "");
    var items = read().filter(function (s) { return s.qs !== qs; });
    items.unshift({ label: labelFor(), qs: qs });
    write(items.slice(0, MAX));
    render();
    details.open = true;
    say("Search saved on this device");
  });
  render();
})();
