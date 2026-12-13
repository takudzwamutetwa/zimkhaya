/* Four-step listing form. Without this file the form is one long page and still works. */
(function () {
  "use strict";
  var form = document.querySelector("[data-wizard]");
  if (!form) return;

  var steps = [].slice.call(form.querySelectorAll("[data-step]"));
  var dots = [].slice.call(form.querySelectorAll("[data-stepper] li"));
  var progress = form.querySelector("[data-progress]");
  var back = form.querySelector("[data-back]");
  var next = form.querySelector("[data-next]");
  var bar = form.querySelector("[data-bar]");
  var meta = form.querySelector("[data-meta]");
  var last = steps.length - 1;
  var current = 0;
  form.classList.add("is-enhanced");

  // Make each step in the tracker a real button so people can jump back to what they already did.
  dots.forEach(function (li, n) {
    var hit = document.createElement("button");
    hit.type = "button";
    hit.className = "step-hit";
    while (li.firstChild) hit.appendChild(li.firstChild);
    hit.addEventListener("click", function () { if (n <= furthest || n === current + 1 ? stepsOk(n) : false) show(n, true); });
    li.appendChild(hit);
  });
  var furthest = 0;
  function stepsOk(n) { for (var i = 0; i < n; i++) { if (stepMissing(i).length) { show(i, true); return false; } } return true; }

  function fieldsIn(step) { return [].slice.call(step.querySelectorAll("input,select,textarea")); }

  function show(i, focusHeading) {
    current = Math.max(0, Math.min(last, i));
    steps.forEach(function (s, n) { s.classList.toggle("is-active", n === current); });
    dots.forEach(function (d, n) {
      d.classList.toggle("is-current", n === current);
      d.classList.toggle("is-done", n < current);
      if (n === current) d.setAttribute("aria-current", "step"); else d.removeAttribute("aria-current");
    });
    progress.className = "progress-bar p" + (current + 1);
    back.hidden = current === 0;
    next.hidden = current === last;
    bar.classList.toggle("is-last", current === last);
    furthest = Math.max(furthest, current);
    updateTracker();
    if (current === last) buildReview();
    if (focusHeading) {
      var h = steps[current].querySelector("h2");
      if (h) { h.setAttribute("tabindex", "-1"); h.focus(); }
      window.scrollTo(0, Math.max(0, form.offsetTop - 70));
    }
  }

  // Native validity of the fields on the current step (the server still checks everything).
  function stepValid() {
    var fields = fieldsIn(steps[current]);
    for (var i = 0; i < fields.length; i++) {
      var f = fields[i];
      if (f.type === "file" || f.name === "website_url") continue;
      if (!f.checkValidity()) { f.reportValidity(); return false; }
    }
    var loc = steps[current].querySelector("[data-loc]");
    if (loc && window.zimstayLoc) {
      var need = window.zimstayLoc.missing(loc);
      if (need.length) {
        var target = loc.querySelector('[name="' + need[0].name + '"]');
        if (target) {
          target.setCustomValidity("Please choose or enter your " + need[0].label.toLowerCase() + ".");
          target.addEventListener("input", function clear() { target.setCustomValidity(""); target.removeEventListener("input", clear); });
          target.addEventListener("change", function clear2() { target.setCustomValidity(""); target.removeEventListener("change", clear2); });
          target.reportValidity();
        }
        return false;
      }
    }
    if (current === 2 && photoState.invalid()) return false;
    return true;
  }

  // ---- What is done and what is left ------------------------------------------
  function isFilled(f) {
    if (f.type === "radio") return !!form.querySelector('input[name="' + f.name + '"]:checked');
    if (f.type === "checkbox") return f.checked;
    return f.value.trim() !== "" && f.checkValidity();
  }
  function labelOf(f) {
    var l = form.querySelector('label[for="' + f.id + '"]');
    if (!l || f.type === "radio") { var fs = f.closest("fieldset"); var lg = fs && fs.querySelector("legend"); if (lg) l = lg; }
    var t = l ? (l.textContent || "") : f.name;
    return t.replace(/\(optional\)/g, "").replace(/\s+/g, " ").trim();
  }
  function stepMissing(i) {
    var out = [], seen = {};
    fieldsIn(steps[i]).forEach(function (f) {
      if (!f.required || f.type === "file" || f.name === "website_url") return;
      if (f.type === "radio") { if (seen[f.name]) return; seen[f.name] = true; }
      if (!isFilled(f)) out.push({ step: i, label: labelOf(f) });
    });
    var locBox = steps[i].querySelector("[data-loc]");
    if (locBox && window.zimstayLoc) {
      window.zimstayLoc.missing(locBox).forEach(function (m) { out.push({ step: i, label: m.label }); });
    }
    if (i === 2 && photoState.count() < 1) out.push({ step: 2, label: "At least one photo" });
    return out;
  }
  function allMissing() {
    var all = [];
    for (var i = 0; i < steps.length; i++) all = all.concat(stepMissing(i));
    return all;
  }
  function updateTracker() {
    var m = allMissing(), by = {};
    m.forEach(function (x) { by[x.step] = (by[x.step] || 0) + 1; });
    dots.forEach(function (d, n) {
      var done = !by[n] && (n !== last || m.length === 0) && (n < current || n <= furthest || n === last);
      if (n > furthest) done = false;
      d.classList.toggle("is-done", done && n !== current);
      d.classList.toggle("is-todo", !done && n !== current);
      var st = d.querySelector("[data-state]");
      if (st) st.textContent = n === current ? ", current step" : (done ? ", done" : ", still to do");
    });
    if (meta) {
      meta.textContent = "Step " + (current + 1) + " of " + steps.length + " \u00b7 " +
        (m.length ? m.length + (m.length === 1 ? " thing" : " things") + " left to fill in" : "everything filled in, ready to send");
    }
  }
  form.addEventListener("input", updateTracker);
  form.addEventListener("change", updateTracker);

  next.addEventListener("click", function () { if (stepValid()) show(current + 1, true); });
  back.addEventListener("click", function () { show(current - 1, true); });

  // ---- Review ---------------------------------------------------------------
  function text(el) { return (el.textContent || "").replace(/\s+/g, " ").trim(); }

  function buildReview() {
    var box = form.querySelector("[data-review]");
    var list = document.createElement("dl");
    list.className = "review-list";
    var seen = {};
    function row(label, value, stepIndex) {
      var wrap = document.createElement("div");
      var dt = document.createElement("dt");
      dt.textContent = label;
      var dd = document.createElement("dd");
      dd.textContent = value || "Not given";
      var edit = document.createElement("button");
      edit.type = "button";
      edit.className = "btn btn-ghost";
      edit.textContent = "Edit";
      edit.setAttribute("aria-label", "Edit " + label);
      edit.addEventListener("click", function () { show(stepIndex, true); });
      dd.appendChild(edit);
      wrap.appendChild(dt);
      wrap.appendChild(dd);
      list.appendChild(wrap);
    }
    steps.slice(0, 2).forEach(function (step, stepIndex) {
      fieldsIn(step).forEach(function (f) {
        if (f.name === "website_url" || f.name === "csrfmiddlewaretoken" || f.name === "amenities" || f.name === "action") return;
        if (f.name === "city" || f.name === "suburb" || f.name === "new_city_name" || f.name === "new_suburb_name" || f.name === "new_city_province") {
          var holder = f.closest("[data-loc]");
          if (holder && window.zimstayLoc && !seen.__loc) {
            seen.__loc = true;
            var where = window.zimstayLoc.text(holder);
            row("City or town", where.city, stepIndex);
            row("Suburb or area", where.suburb, stepIndex);
          }
          return;
        }
        var label = f.getAttribute("data-review");
        if (!label || seen[f.name]) return;
        var value = "";
        if (f.type === "radio") {
          seen[f.name] = true;
          var picked = step.querySelector('input[name="' + f.name + '"]:checked');
          value = picked ? text(picked.parentNode) : "";
        } else if (f.type === "checkbox") {
          value = f.checked ? "Yes" : "No";
        } else if (f.tagName === "SELECT") {
          value = f.value ? text(f.options[f.selectedIndex]) : "";
        } else {
          value = f.value.trim();
        }
        row(label, value, stepIndex);
      });
      if (stepIndex === 1) {
        var am = [].slice.call(step.querySelectorAll('input[name="amenities"]:checked')).map(function (c) { return text(c.parentNode); });
        row("Amenities", am.join(", "), 1);
      }
    });
    row("Photos", photoState.summary(), 2);
    box.innerHTML = "";
    var m = allMissing();
    var todo = document.createElement("div");
    todo.className = m.length ? "todo" : "todo todo-ok";
    var head = document.createElement("p");
    head.className = "todo-head";
    head.textContent = m.length ? "Still to do (" + m.length + ")" : "Everything is filled in. You can send it now.";
    todo.appendChild(head);
    if (m.length) {
      var ul = document.createElement("ul");
      m.forEach(function (x) {
        var li = document.createElement("li");
        var b = document.createElement("button");
        b.type = "button"; b.className = "btn btn-ghost"; b.textContent = x.label;
        b.setAttribute("aria-label", "Go to " + x.label);
        b.addEventListener("click", function () { show(x.step, true); });
        li.appendChild(b); ul.appendChild(li);
      });
      todo.appendChild(ul);
    }
    box.appendChild(todo);
    box.appendChild(list);
  }

  // ---- Photos ---------------------------------------------------------------
  var input = form.querySelector("[data-photos]");
  var previews = form.querySelector("[data-previews]");
  var message = form.querySelector("[data-photo-message]");
  var max = input ? parseInt(input.getAttribute("data-max"), 10) : 8;
  var existing = input ? parseInt(input.getAttribute("data-existing") || "0", 10) : 0;
  var files = [];
  var LIMIT = 10 * 1024 * 1024;

  var photoState = {
    invalid: function () {
      if (existing + files.length < 1) { say("Add at least one photo."); return true; }
      say("");
      return false;
    },
    count: function () { return existing + files.length; },
    summary: function () {
      var n = files.length + existing;
      return n + (n === 1 ? " photo" : " photos");
    }
  };

  function say(msg) { if (message) { message.textContent = msg; message.hidden = !msg; } }

  function sync() {
    if (typeof DataTransfer === "undefined") return;
    var dt = new DataTransfer();
    files.forEach(function (f) { dt.items.add(f); });
    input.files = dt.files;
  }

  function render() {
    previews.innerHTML = "";
    files.forEach(function (file, i) {
      var li = document.createElement("li");
      li.className = "preview";
      var img = document.createElement("img");
      img.alt = "Chosen photo " + (i + 1);
      img.width = 400; img.height = 300;
      img.src = URL.createObjectURL(file);
      img.onload = function () { URL.revokeObjectURL(img.src); };
      li.appendChild(img);
      if (i === 0 && !existing) {
        var tag = document.createElement("span");
        tag.className = "chip chip-green";
        tag.textContent = "Cover";
        li.appendChild(tag);
      }
      var actions = document.createElement("div");
      actions.className = "preview-actions";
      if (i > 0) actions.appendChild(button("Make cover", function () { files.unshift(files.splice(i, 1)[0]); update(); }));
      actions.appendChild(button("Remove", function () { files.splice(i, 1); update(); }));
      li.appendChild(actions);
      previews.appendChild(li);
    });
  }
  function button(label, fn) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "btn btn-secondary btn-sm"; b.textContent = label;
    b.addEventListener("click", fn);
    return b;
  }
  function update() { sync(); render(); say(""); }

  if (input && typeof DataTransfer !== "undefined") {
    input.addEventListener("change", function () {
      var picked = [].slice.call(input.files);
      var added = 0, problems = [];
      picked.forEach(function (f) {
        if (!/^image\/(jpeg|png|webp)$/.test(f.type)) { problems.push(f.name + " is not a JPG, PNG or WebP photo."); return; }
        if (f.size > LIMIT) { problems.push(f.name + " is larger than 10 MB."); return; }
        if (existing + files.length >= max) { problems.push("You can have up to " + max + " photos."); return; }
        files.push(f); added++;
      });
      update();
      if (problems.length) say(problems.join(" "));
    });
  }

  // ---- Submit state, errors and start step ------------------------------------
  form.addEventListener("submit", function () {
    var btn = form.querySelector("[data-submit]");
    if (btn) { btn.disabled = true; btn.textContent = "Saving..."; }
  });
  window.addEventListener("pageshow", function (e) {
    var btn = form.querySelector("[data-submit]");
    if (e.persisted && btn) { btn.disabled = false; btn.textContent = btn.getAttribute("data-label") || "Submit listing"; }
  });

  var firstError = form.querySelector(".has-error");
  if (firstError) {
    var holder = firstError.closest("[data-step]");
    show(steps.indexOf(holder), false);
    var target = firstError.querySelector('[aria-invalid="true"],input,select,textarea');
    if (target) target.focus();
  } else {
    show(0, false);
  }
  render();

  // Summary links jump to the right step first.
  form.addEventListener("click", function (e) {
    var link = e.target.closest(".error-summary a");
    if (!link) return;
    var id = link.getAttribute("href").slice(1);
    var el = document.getElementById(id);
    if (!el) return;
    var holder = el.closest("[data-step]");
    if (holder) show(steps.indexOf(holder), false);
    e.preventDefault();
    el.focus();
  });
})();
