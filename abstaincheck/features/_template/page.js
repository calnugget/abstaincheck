// Example feature, browser side. Loaded after web/app.js; everything it needs is on window.AbstainCheck.
(() => {
  const { page, reportPanel, getJSON, esc, num } = window.AbstainCheck;

  // A page of its own. The pattern is matched against the URL path; render(match, el) fills el.
  page(/^\/example\/([\w-]+)$/, async (m, el) => {
    const s = await getJSON("/api/v1/example/" + m[1]);
    el.innerHTML = `<h2>Example: ${esc(s.model_name)}</h2><p>${s.n_questions} questions, D ${num(s.D)}.</p>`;
  });

  // A panel added to the bottom of every report card: fn(report, el) fills el.
  reportPanel((r, el) => {
    el.innerHTML = `<p class="small">Example feature: <a href="/example/${esc(r.result_id)}">this result on its own page</a>.</p>`;
  });
})();
