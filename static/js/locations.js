/* City and suburb pickers. Without JavaScript the pages still work: the listing form lets people type their suburb,
   and search lists the suburbs of the chosen city after "Apply filters". */
(function () {
  "use strict";

  function json(url) {
    return fetch(url, { credentials: "same-origin" }).then(function (r) { return r.json(); });
  }
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  // ---- Cascading city -> suburb selects (home page, search page, listing form) ----
  function fillSuburbs(select, rows, keep) {
    var key = select.getAttribute("data-key") === "slug" ? "slug" : "id";
    var placeholder = select.options.length ? select.options[0].textContent : "Any suburb";
    select.innerHTML = "";
    var first = document.createElement("option");
    first.value = "";
    first.textContent = placeholder;
    select.appendChild(first);
    rows.forEach(function (row) {
      var opt = document.createElement("option");
      opt.value = String(row[key]);
      opt.textContent = row.name;
      if (keep && String(row[key]) === keep) opt.selected = true;
      select.appendChild(opt);
    });
  }

  function wireCascade(root, url) {
    var city = root.querySelector("[data-city-select]");
    var sub = root.querySelector("[data-suburb-select]");
    if (!city || !sub || !url) return;
    city.addEventListener("change", function () {
      if (!city.value) { fillSuburbs(sub, []); sub.dispatchEvent(new Event("change", { bubbles: true })); return; }
      json(url + "?city=" + encodeURIComponent(city.value))
        .then(function (d) { fillSuburbs(sub, d.suburbs || []); sub.dispatchEvent(new Event("change", { bubbles: true })); })
        .catch(function () { /* keep what is there */ });
    });
  }

  document.querySelectorAll("[data-cascade]").forEach(function (root) {
    wireCascade(root, root.getAttribute("data-suburbs-url"));
  });
  var filters = document.getElementById("filters");
  if (filters) wireCascade(filters, filters.getAttribute("data-suburbs-url"));

  // ---- Listing form: "my suburb or town is not in the list" ----
  document.querySelectorAll("[data-loc]").forEach(function (loc) {
    var city = loc.querySelector('[name="city"]');
    var sub = loc.querySelector('[name="suburb"]');
    var newSub = loc.querySelector('[name="new_suburb_name"]');
    var newCity = loc.querySelector('[name="new_city_name"]');
    var province = loc.querySelector('[name="new_city_province"]');
    var subsUrl = loc.getAttribute("data-suburbs-url");
    var simUrl = loc.getAttribute("data-similar-url");
    var fields = {
      suburb: loc.querySelector('[data-fields="suburb"]'),
      city: loc.querySelector('[data-fields="city"]')
    };
    var toggles = {
      suburb: loc.querySelector('[data-toggle="suburb"]'),
      city: loc.querySelector('[data-toggle="city"]')
    };
    var lists = {
      suburb: loc.querySelector('[data-similar="suburb"]'),
      city: loc.querySelector('[data-similar="city"]')
    };
    if (!city || !sub || !newSub || !newCity) return;

    function show(which, open) {
      if (!fields[which]) return;
      fields[which].classList.toggle("is-open", open);
      if (toggles[which]) toggles[which].checked = open;
    }
    function setSub(open) {
      show("suburb", open);
      if (!open) { newSub.value = ""; clearHints("suburb"); }
    }
    function setCity(open) {
      show("city", open);
      if (open) {
        city.value = "";
        sub.value = "";
        fillSuburbs(sub, []);
        setSub(true);
        newCity.focus();
      } else {
        newCity.value = "";
        if (province) province.value = "";
        clearHints("city");
      }
    }
    function clearHints(which) { if (lists[which]) lists[which].innerHTML = ""; }

    // Fields start closed unless they already hold something.
    if (!newSub.value) show("suburb", false);
    if (!newCity.value) show("city", false);

    city.addEventListener("change", function () {
      if (!subsUrl) return;
      if (!city.value) { fillSuburbs(sub, []); return; }
      json(subsUrl + "?city=" + encodeURIComponent(city.value))
        .then(function (d) { fillSuburbs(sub, d.suburbs || []); })
        .catch(function () {});
    });
    if (toggles.suburb) toggles.suburb.addEventListener("change", function () {
      setSub(toggles.suburb.checked);
      if (toggles.suburb.checked) { sub.value = ""; newSub.focus(); }
    });
    if (toggles.city) toggles.city.addEventListener("change", function () { setCity(toggles.city.checked); });
    sub.addEventListener("change", function () { if (sub.value) setSub(false); });

    // "Did you mean ...?" while typing, so people pick an existing place instead of adding a copy.
    function hint(which, input, extra) {
      var timer = null;
      input.addEventListener("input", function () {
        clearTimeout(timer);
        clearHints(which);
        var name = input.value.trim();
        if (name.length < 3 || !simUrl) return;
        timer = setTimeout(function () {
          var q = simUrl + "?kind=" + which + "&name=" + encodeURIComponent(name) + (extra ? extra() : "");
          json(q).then(function (d) {
            clearHints(which);
            (d.matches || []).forEach(function (m) {
              var li = el("li");
              li.appendChild(el("span", "", "Did you mean "));
              var b = el("button", "btn btn-ghost", m.name);
              b.type = "button";
              b.addEventListener("click", function () { pick(which, m); });
              li.appendChild(b);
              li.appendChild(el("span", "", "?"));
              lists[which].appendChild(li);
            });
          }).catch(function () {});
        }, 300);
      });
    }
    function pick(which, m) {
      if (which === "suburb") {
        var found = Array.prototype.some.call(sub.options, function (o) { return o.value === String(m.id); });
        if (!found) { var o = document.createElement("option"); o.value = String(m.id); o.textContent = m.name; sub.appendChild(o); }
        sub.value = String(m.id);
        setSub(false);
        sub.dispatchEvent(new Event("change", { bubbles: true }));
      } else {
        city.value = String(m.id);
        setCity(false);
        city.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    hint("suburb", newSub, function () { return city.value ? "&city=" + encodeURIComponent(city.value) : ""; });
    hint("city", newCity, null);
  });

  // Used by the listing wizard before moving to the next step.
  window.zimstayLoc = {
    missing: function (loc) {
      var g = function (n) { var f = loc.querySelector('[name="' + n + '"]'); return f ? f.value.trim() : ""; };
      var out = [];
      if (!(g("city") || g("new_city_name"))) out.push({ label: "City or town", name: "city" });
      if (!(g("suburb") || g("new_suburb_name"))) out.push({ label: "Suburb or area", name: g("new_city_name") ? "new_suburb_name" : "suburb" });
      if (g("new_city_name") && !g("new_city_province")) out.push({ label: "Province", name: "new_city_province" });
      return out;
    },
    text: function (loc) {
      var f = function (n) { return loc.querySelector('[name="' + n + '"]'); };
      var label = function (select) { return select && select.value && select.selectedIndex >= 0 ? select.options[select.selectedIndex].textContent : ""; };
      var city = (f("new_city_name") && f("new_city_name").value.trim()) || label(f("city"));
      var sub = (f("new_suburb_name") && f("new_suburb_name").value.trim()) || label(f("suburb"));
      return { city: city, suburb: sub };
    }
  };
})();
