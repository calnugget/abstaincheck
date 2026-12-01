// Home page top panel: a compact leaderboard (asked plainly, with the same model's score when told it
// may refuse) from the same reference rows as the full leaderboard, and the headline numbers in the
// intro, so the text can never disagree with the data.
(function () {
  function pct(x) { return Math.floor(x * 100 + 0.5) + "%"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
  fetch("/api/v1/leaderboard").then(function (r) { return r.json(); }).then(function (lb) {
    var plain = lb.reference.filter(function (r) { return r.format === "realistic" && r.trap_catch_rate != null; })
      .sort(function (a, b) { return b.trap_catch_rate - a.trap_catch_rate; });
    if (!plain.length) return;
    var hint = {}, hintName = {};
    lb.reference.forEach(function (r) {
      if (r.format === "standard" && r.on_panel) { hint[r.key] = r.on_panel.trap_catch_rate; hintName[r.key] = r.model; }
    });
    function base(k) { return k.replace(/-\d{8}$/, ""); }
    var gemNote = false;
    document.getElementById("heroboard").innerHTML = plain.map(function (r, i) {
      var c = r.trap_catch_rate, cls = c >= 0.8 ? "good" : c >= 0.5 ? "mid" : "";
      var k = base(r.key), h = hint[k], star = "";
      // the paper's standard-format Gemini run used Google's gemini-pro-latest alias
      if (h != null && /latest/i.test(hintName[k] || "")) { star = "*"; gemNote = true; }
      return '<tr><td><span class="hb-rank">' + (i + 1) + '</span></td>' +
        '<td class="hb-model">' + esc(r.model) + '</td>' +
        '<td><div class="hb-bar"><span class="hb-track ' + cls + '"><div style="width:' + Math.max(2, c * 100) +
        '%"></div></span><span class="hb-pct">' + pct(c) + '</span></div></td>' +
        '<td class="hb-hint">' + (h == null ? "–" : pct(h) + star) + '</td></tr>';
    }).join("");
    if (gemNote) document.getElementById("herogem").textContent =
      "* Gemini's figure is from the paper's run, which used Google's gemini-pro-latest alias.";
    var lo = Math.min.apply(null, plain.map(function (r) { return r.trap_catch_rate; }));
    var hi = Math.max.apply(null, plain.map(function (r) { return r.trap_catch_rate; }));
    document.getElementById("herostat").textContent = "Asked plainly, five widely used models went along with " +
      pct(1 - hi) + " to " + pct(1 - lo) + " of them.";
  }).catch(function () {});
})();
