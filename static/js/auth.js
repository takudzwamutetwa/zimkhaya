/* Sign-in and sign-up helpers: show/hide password, live password checks, agent-only fields, submit state. */
(function () {
  "use strict";

  // Show / hide password
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-pw-toggle]");
    if (!btn) return;
    var input = document.getElementById(btn.getAttribute("aria-controls"));
    if (!input) return;
    var show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.textContent = show ? "Hide" : "Show";
    btn.setAttribute("aria-pressed", show ? "true" : "false");
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    input.focus();
  });

  // Live password checks (signup)
  var pw = document.querySelector("[data-pw-check]");
  if (pw) {
    var rules = document.querySelectorAll("[data-rule]");
    var meter = document.querySelector("[data-pw-meter]");
    var label = document.querySelector("[data-pw-label]");
    var words = ["", "Weak", "Okay", "Strong"];
    var test = {
      length: function (v) { return v.length >= 10; },
      mix: function (v) { return /[A-Za-z]/.test(v) && /[0-9]/.test(v) || v.length >= 16; },
      email: function (v) {
        var form = pw.form, em = form.querySelector("[name=email]"), nm = form.querySelector("[name=display_name]");
        var low = v.toLowerCase(), local = em && em.value.split("@")[0].toLowerCase();
        if (local && local.length > 2 && low.indexOf(local) !== -1) return false;
        var first = nm && nm.value.trim().split(/\s+/)[0].toLowerCase();
        return !(first && first.length > 2 && low.indexOf(first) !== -1);
      }
    };
    var update = function () {
      var v = pw.value, met = 0;
      rules.forEach(function (li) {
        var ok = v.length > 0 && test[li.getAttribute("data-rule")](v);
        li.classList.toggle("is-met", ok);
        if (ok) met++;
      });
      var level = !v ? 0 : met === rules.length ? (v.length >= 14 ? 3 : 2) : 1;
      if (meter) meter.setAttribute("data-level", level);
      if (label) label.textContent = v ? words[level] : "";
    };
    pw.addEventListener("input", update);
    ["email", "display_name"].forEach(function (n) {
      var el = pw.form.querySelector("[name=" + n + "]");
      if (el) el.addEventListener("input", update);
    });
    update();
  }

  // Agency name is only needed for agents
  var roles = document.querySelectorAll("input[name=role]");
  var agency = document.querySelector("[data-agency]");
  if (roles.length && agency) {
    var sync = function () {
      var agent = document.querySelector("input[name=role]:checked");
      var on = agent && agent.value === "agent";
      agency.hidden = !on;
      var inp = agency.querySelector("input");
      if (inp) inp.required = !!on;
    };
    roles.forEach(function (r) { r.addEventListener("change", sync); });
    sync();
  }

  // Stop double submits
  var form = document.querySelector("[data-auth-form]");
  if (form) {
    form.addEventListener("submit", function () {
      if (!form.checkValidity()) return;
      var btn = form.querySelector("[data-submit]");
      if (btn) { btn.disabled = true; btn.textContent = btn.getAttribute("data-busy") || "Please wait..."; }
    });
    window.addEventListener("pageshow", function (e) {
      var btn = form.querySelector("[data-submit]");
      if (e.persisted && btn) { btn.disabled = false; btn.textContent = btn.getAttribute("data-label") || btn.textContent; }
    });
  }
})();
