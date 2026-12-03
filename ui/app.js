/* ZERO workbench client. No innerHTML: every value reaches the DOM as text. */
(function () {
  "use strict";

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function id(s) { return document.getElementById(s); }
  function fmt(x, d) {
    if (x === null || x === undefined || (typeof x === "number" && !isFinite(x))) return "—";
    return typeof x === "number" ? x.toFixed(d === undefined ? 1 : d) : String(x);
  }

  var root = document.documentElement;
  function setTheme(t) {
    root.setAttribute("data-theme", t);
    try { localStorage.setItem("zero-theme", t); } catch (e) { /* storage blocked */ }
    id("theme").setAttribute("aria-label", t === "dark" ? "Switch to light theme" : "Switch to dark theme");
  }
  setTheme(root.getAttribute("data-theme") === "dark" ? "dark" : "light");
  id("theme").addEventListener("click", function () {
    setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });

  function status(text) { id("status").textContent = text; }
  function output(lines) {
    var pre = id("output");
    clear(pre);
    lines.forEach(function (line, i) {
      pre.appendChild(el("span", i === 0 ? "a" : "", line));
      if (i < lines.length - 1) pre.appendChild(document.createTextNode("\n"));
    });
  }
  function post(path, body) {
    status("requesting");
    return fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, data: j }; }); });
  }

  /* ---- 01: engine + weights ---- */
  fetch("/api/overview").then(function (r) { return r.json(); }).then(function (d) {
    id("engine-label").textContent = d.engine;
    var rows = id("weight-rows");
    clear(rows);
    Object.keys(d.weights).forEach(function (k) {
      var row = el("div");
      row.appendChild(el("span", "", k));
      row.appendChild(el("span", "mono", fmt(d.weights[k], 2)));
      rows.appendChild(row);
    });
  }).catch(function (e) { status("overview unavailable: " + e.message); });

  /* ---- 02: rank the SAMPLE postings ---- */
  var TIER_CLASS = { target: "ok", reach: "blue", long_shot: "mute" };

  function fillRanked(d) {
    var body = id("rank-rows");
    clear(body);
    d.ranked.forEach(function (r) {
      var tr = document.createElement("tr");
      tr.appendChild(el("td", "", r.title + " · " + r.company));
      tr.appendChild(el("td", "mono", fmt(r.score)));
      tr.appendChild(el("td", TIER_CLASS[r.tier] || "", r.tier));
      tr.appendChild(el("td", "mono", fmt(r.index)));
      tr.appendChild(el("td", "mono", fmt(r.roi)));
      body.appendChild(tr);
    });

    var lines = [];
    d.ranked.forEach(function (r) {
      lines.push("#" + r.id + "  " + r.title + "  —  fit " + fmt(r.score) + ", index " + fmt(r.index) + ", roi " + fmt(r.roi) + " (" + r.channel + ")");
      if (r.matched_skills.length) lines.push("      matched: " + r.matched_skills.join(", "));
      if (r.missing_skills.length) lines.push("      missing: " + r.missing_skills.join(", "));
    });
    output(lines.length ? lines : ["no ranked postings"]);
    var p = d.portfolio || {};
    id("portfolio-label").textContent = "portfolio · target " + (p.target || []).length + " / reach " + (p.reach || []).length + " / long shot " + (p.long_shot || []).length;
    status("ok · ranked " + d.ranked.length);
  }

  function runRank() {
    id("run-rank") && (id("run-rank").disabled = true);
    id("launch").disabled = true;
    post("/api/rank", {}).then(function (res) {
      if (!res.ok) { output(["Error: " + (res.data.error || "request failed")]); status("error"); return; }
      fillRanked(res.data);
    }).catch(function (e) { output(["Request failed: " + e.message]); status("error"); })
      .finally(function () { id("launch").disabled = false; var b = id("run-rank"); if (b) b.disabled = false; });
  }
  id("launch").addEventListener("click", function () {
    id("ranked").scrollIntoView({ behavior: "smooth" });
    runRank();
  });

  /* ---- 03: score a custom resume against the SAMPLE postings ---- */
  function renderProfile(p) {
    var pre = id("profile-output");
    clear(pre);
    var lines = [
      "titles    : " + (p.titles.join(", ") || "—"),
      "seniority : " + (p.seniority || "—") + "   education: " + (p.education || "—"),
      "years     : " + fmt(p.years_experience, 1),
      "skills    : " + (p.skills.join(", ") || "—"),
      "queries   : " + (p.suggested_queries.join("  " ) || "—")
    ];
    lines.forEach(function (line, i) {
      pre.appendChild(el("span", i === 0 ? "a" : "", line));
      if (i < lines.length - 1) pre.appendChild(document.createTextNode("\n"));
    });
    id("profile-label").textContent = p.titles.length ? p.titles[0] : "no title";
  }

  id("run-score").addEventListener("click", function () {
    var resume = id("resume-input").value;
    output(["extract_profile(resume) → score_job → odds.evaluate  [SAMPLE postings]"]);
    post("/api/score", { resume: resume }).then(function (res) {
      if (!res.ok) { output(["Error: " + (res.data.error || "request failed")]); status("error"); return; }
      renderProfile(res.data.profile);
      fillRanked({ ranked: res.data.ranked, portfolio: {} });
      status("ok · scored against SAMPLE postings");
    }).catch(function (e) { output(["Request failed: " + e.message]); status("error"); });
  });
})();