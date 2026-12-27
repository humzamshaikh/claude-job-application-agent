// Profile picker: builds the [candidate] block of jobagent.toml in the browser.
// Keep these lists in sync with src/jobagent/presets.py and config.py (a test checks it).
(function () {
  "use strict";

  var TYPES = [
    { value: "internship", label: "Internship", detail: "Summer or off-season", internship: true, degree: "Bachelor's" },
    { value: "co-op", label: "Co-op", detail: "Multi-month, often for credit", internship: true, degree: "Bachelor's" },
    { value: "new-grad", label: "New grad", detail: "Finishing a bachelor's", degree: "Bachelor's" },
    { value: "masters", label: "Master's new grad", detail: "Finishing an MS", degree: "Master's" },
    { value: "phd", label: "PhD new grad", detail: "Research and applied roles", degree: "PhD" },
    { value: "recent-grad", label: "Recent grad", detail: "Graduated in the last 2 years", degree: "Bachelor's" }
  ];

  var FAMILIES = [
    { value: "software", label: "Software" },
    { value: "data", label: "Data science & analytics" },
    { value: "ml_ai", label: "ML & AI" },
    { value: "product", label: "Product & program mgmt" },
    { value: "quant", label: "Quant & trading" },
    { value: "hardware", label: "Hardware & embedded" },
    { value: "it_security", label: "IT & security" },
    { value: "ux", label: "UX & design" }
  ];

  var DEGREES = ["Associate's", "Bachelor's", "Master's", "PhD", "MBA"];

  var AUTH = [
    { value: "us-citizen", label: "US citizen" },
    { value: "permanent-resident", label: "Permanent resident" },
    { value: "f1-opt", label: "F-1 student (OPT)" },
    { value: "f1-stem-opt", label: "F-1 student (STEM OPT)" },
    { value: "f1-cpt", label: "F-1 student (CPT)" },
    { value: "h1b", label: "H-1B" },
    { value: "other", label: "Other" }
  ];

  var EXPERIENCE = { "internship": 0, "co-op": 0, "new-grad": 1, "masters": 2, "phd": 2, "recent-grad": 2 };

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text) node.textContent = text;
    return node;
  }

  function upcomingTerms() {
    var now = new Date();
    var year = now.getFullYear();
    var out = [];
    for (var y = year; y <= year + 2; y++) {
      ["Winter", "Spring", "Summer", "Fall"].forEach(function (s) { out.push(s + " " + y); });
    }
    var month = now.getMonth(); // drop terms that have already started
    var startIdx = month < 2 ? 0 : month < 5 ? 1 : month < 8 ? 2 : 3;
    return out.slice(startIdx, startIdx + 8);
  }

  var form = document.getElementById("picker-form");
  var typeBox = document.getElementById("type-choices");
  var famBox = document.getElementById("family-choices");
  var termBox = document.getElementById("term-choices");
  var termsField = document.getElementById("terms-field");
  var degreeSel = document.getElementById("degree");
  var authSel = document.getElementById("auth");
  var sponsor = document.getElementById("sponsor");
  var grad = document.getElementById("graduation");
  var out = document.getElementById("toml-out");
  var summary = document.getElementById("summary-out");
  var lastType = "new-grad";

  TYPES.forEach(function (t) {
    var label = el("label", { "class": "choice" });
    var input = el("input", { type: "radio", name: "type", value: t.value });
    if (t.value === "new-grad") input.checked = true;
    label.appendChild(input);
    var body = el("span", { "class": "choice-body" });
    body.appendChild(el("span", { "class": "choice-title" }, t.label));
    body.appendChild(el("span", { "class": "choice-detail" }, t.detail));
    label.appendChild(body);
    typeBox.appendChild(label);
  });

  function chip(box, name, value, label, checked) {
    var wrap = el("label", { "class": "chip" });
    var input = el("input", { type: "checkbox", name: name, value: value });
    input.checked = !!checked;
    wrap.appendChild(input);
    wrap.appendChild(el("span", {}, label));
    box.appendChild(wrap);
  }

  FAMILIES.forEach(function (f) { chip(famBox, "family", f.value, f.label, f.value === "software"); });
  upcomingTerms().forEach(function (t, i) { chip(termBox, "term", t, t, false); });
  DEGREES.forEach(function (d) { degreeSel.appendChild(el("option", { value: d }, d)); });
  degreeSel.value = "Bachelor's";
  AUTH.forEach(function (a) { authSel.appendChild(el("option", { value: a.value }, a.label)); });

  function checked(name) {
    return Array.prototype.slice.call(form.querySelectorAll('input[name="' + name + '"]:checked'))
      .map(function (i) { return i.value; });
  }

  function q(s) { return '"' + String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"'; }
  function list(a) { return "[" + a.map(q).join(", ") + "]"; }

  function render() {
    var type = checked("type")[0] || "new-grad";
    var preset = TYPES.filter(function (t) { return t.value === type; })[0];
    if (type !== lastType) { // follow the preset's degree when the type changes
      degreeSel.value = preset.degree;
      lastType = type;
    }
    termsField.hidden = !preset.internship;
    var families = checked("family");
    if (!families.length) families = ["software"];
    var terms = preset.internship ? checked("term") : [];
    var auth = authSel.value;

    var lines = [
      "[candidate]",
      "type = " + q(type),
      "role_families = " + list(families),
      "degree = " + q(degreeSel.value),
      "graduation = " + q(grad.value || ""),
      "terms = " + list(terms),
      "needs_sponsorship = " + (sponsor.checked ? "true" : "false"),
      "work_authorization = " + q(auth)
    ];
    out.textContent = lines.join("\n") + "\n";

    var famLabels = families.map(function (f) {
      return FAMILIES.filter(function (x) { return x.value === f; })[0].label.toLowerCase();
    });
    var items = [];
    items.push("Looks for " + preset.label.toLowerCase() + " roles in " + famLabels.join(", ") +
      (EXPERIENCE[type] ? ", up to " + EXPERIENCE[type] + " year" + (EXPERIENCE[type] > 1 ? "s" : "") + " of experience." : ", with no experience required."));
    if (preset.internship) {
      items.push(terms.length ? "Keeps only " + terms.join(", ") + " postings (and ones that don't list a term)." : "Pick terms to filter internships by season.");
      items.push("Flags internships that require returning to school if you graduate by " + (grad.value || "your graduation") + ".");
    } else {
      items.push("Skips intern and senior titles.");
    }
    if (type === "masters" || type === "phd") items.push("Ranks up postings that name your degree and down ones that exclude it.");
    if (type === "recent-grad") items.push("Counts the last two graduation years as a fit.");
    if (sponsor.checked) items.push("Leaves out postings that say they can't sponsor, and ranks up ones that offer sponsorship.");
    if (auth !== "us-citizen") items.push("Leaves out postings that require US citizenship or a security clearance.");
    if (auth.indexOf("f1") === 0) items.push("Ranks up postings that mention OPT or CPT.");
    while (summary.firstChild) summary.removeChild(summary.firstChild);
    items.forEach(function (t) { summary.appendChild(el("li", {}, t)); });
  }

  authSel.addEventListener("change", function () {
    var a = authSel.value;
    if (a.indexOf("f1") === 0 || a === "h1b") sponsor.checked = true;
    if (a === "us-citizen" || a === "permanent-resident") sponsor.checked = false;
    render();
  });
  form.addEventListener("input", render);
  form.addEventListener("change", render);

  document.getElementById("copy-btn").addEventListener("click", function () {
    var btn = this;
    var text = out.textContent;
    var done = function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = "Copy"; }, 1500); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { selectOutput(); });
    } else {
      selectOutput();
    }
  });

  function selectOutput() {
    var range = document.createRange();
    range.selectNodeContents(out);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  // Demo video: play while it's on screen, unless the visitor prefers reduced motion or paused it.
  var video = document.getElementById("demo-video");
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (video && !reduceMotion && "IntersectionObserver" in window) {
    var autoPaused = true;
    new IntersectionObserver(function (entries) {
      if (entries[entries.length - 1].isIntersecting) {
        if (autoPaused) { autoPaused = false; video.play().catch(function () {}); }
      } else if (!video.paused) {
        autoPaused = true;
        video.pause();
      }
    }, { threshold: 0.4 }).observe(video);
  }

  render();
})();
