/* DevPulse frontend: search, render analysis, compare. DOM is built with textContent (no innerHTML). */
(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });
  const plain = new Intl.NumberFormat();
  const PALETTE = ["#0d9488", "#6366f1", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7", "#84cc16", "#ec4899", "#64748b"];

  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "class") node.className = value;
      else if (value !== false && value != null) node.setAttribute(key, value);
    }
    node.append(...children.flat().filter((child) => child != null));
    return node;
  }

  /** Only http(s) links; GitHub's `blog` field is user-controlled. */
  function safeHref(url) {
    try { const u = new URL(url); return ["http:", "https:"].includes(u.protocol) ? u.href : null; }
    catch { return null; }
  }
  const link = (href, text, props = {}) => {
    const safe = safeHref(href);
    return safe ? el("a", { href: safe, target: "_blank", rel: "noopener noreferrer", ...props }, text) : el("span", {}, text);
  };

  // ------------------------------------------------------------------ theme
  $("#themeBtn").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* ignore */ }
    document.dispatchEvent(new Event("theme:changed"));
  });

  // ------------------------------------------------------------------- data
  async function fetchProfile(username) {
    let response;
    try { response = await fetch(`/api/profile/${encodeURIComponent(username.trim())}`); }
    catch { throw new Error("Network error. Check your connection and try again."); }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      let message = data.error || "Something went wrong.";
      if (data.retry_after) message += ` Try again in about ${Math.max(1, Math.ceil(data.retry_after / 60))} min.`;
      throw new Error(message);
    }
    return data;
  }

  const status = $("#status");
  const results = $("#results");
  const formError = $("#formError");
  const USERNAME_RE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;

  function setLoading(isLoading) {
    $("#searchBtn").disabled = isLoading;
    status.replaceChildren(...(isLoading ? [el("div", { class: "skeleton" }), el("div", { class: "skeleton short" })] : []));
  }

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const charts = {};
  function drawChart(canvas, config) {
    charts[canvas.id]?.destroy();
    Chart.defaults.color = css("--muted");
    Chart.defaults.borderColor = css("--border");
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    charts[canvas.id] = new Chart(canvas, config);
  }

  function chartCard(title, subtitle, canvasId, emptyText, hasData) {
    return el("article", { class: "card" },
      el("h2", {}, title), el("p", { class: "muted small" }, subtitle),
      hasData
        ? el("div", { class: "chart-wrap" }, el("canvas", { id: canvasId, role: "img", "aria-label": title }))
        : el("p", { class: "empty muted" }, emptyText));
  }

  // --------------------------------------------------------------- analyze
  function scoreRing(health, small = false) {
    const ring = el("div", { class: `ring${small ? " small" : ""}`, role: "img", "aria-label": `Health score ${health.score} out of 100` },
      el("div", { class: "ring-inner" }, el("strong", {}, String(health.score)), small ? null : el("span", { class: "muted" }, health.grade)));
    ring.style.setProperty("--pct", health.score);
    return ring;
  }

  function profileCard(data) {
    const p = data.profile;
    const avatar = safeHref(p.avatar_url)?.startsWith("https://avatars.githubusercontent.com/")
      ? el("img", { class: "avatar", src: p.avatar_url, alt: `${p.login}'s avatar`, width: 96, height: 96, referrerpolicy: "no-referrer" })
      : el("div", { class: "avatar placeholder" }, p.login[0].toUpperCase());
    const meta = [
      p.location && `📍 ${p.location}`, p.company && `🏢 ${p.company}`,
      p.joined && `Joined ${p.joined.slice(0, 4)}`,
    ].filter(Boolean).map((text) => el("span", { class: "meta" }, text));
    if (p.blog) meta.push(link(p.blog, p.blog.replace(/^https?:\/\//, ""), { class: "meta" }));
    return el("section", { class: "card profile" }, avatar,
      el("div", { class: "profile-main" },
        el("h2", {}, p.name || p.login), link(p.html_url, `@${p.login}`, { class: "handle" }),
        p.bio ? el("p", {}, p.bio) : null, el("div", { class: "metas" }, meta),
        data.meta.stale ? el("p", { class: "notice" }, "Showing saved data because GitHub is rate-limiting requests right now.") : null),
      scoreRing(data.health));
  }

  function statCards(data) {
    const { profile: p, stats: s } = data;
    const items = [["Repositories", p.public_repos], ["Stars earned", s.total_stars], ["Forks", s.total_forks],
      ["Followers", p.followers], ["Avg ★ per repo", s.avg_stars], ["Active (6 mo)", `${s.active_pct}%`]];
    return el("section", { class: "stats" }, items.map(([label, value]) =>
      el("article", { class: "card stat" }, el("span", { class: "muted" }, label),
        el("strong", {}, typeof value === "number" ? compact.format(value) : value))));
  }

  function repoCards(data, colors) {
    if (!data.top_repos.length) return null;
    return el("section", {}, el("h2", { class: "section-title" }, "Top repositories"),
      el("div", { class: "repo-grid" }, data.top_repos.map((repo) => el("article", { class: "card repo" },
        link(repo.url, repo.name, { class: "repo-name" }),
        el("p", { class: "muted" }, repo.description || "No description provided."),
        repo.topics.length ? el("div", { class: "topics" }, repo.topics.map((t) => el("span", { class: "chip static" }, t))) : null,
        el("div", { class: "repo-meta" },
          repo.language ? el("span", {}, el("i", { class: "dot", style: false }), repo.language) : null,
          el("span", {}, `★ ${plain.format(repo.stars)}`), el("span", {}, `⑂ ${plain.format(repo.forks)}`),
          repo.pushed_at ? el("span", { class: "muted" }, `Updated ${repo.pushed_at}`) : null)))),
    );
  }

  function healthCard(health) {
    return el("section", { class: "card" }, el("h2", {}, "Portfolio health"),
      el("p", { class: "muted small" }, "Weighted score across six dimensions"),
      el("div", { class: "breakdown" }, health.breakdown.map((item) => {
        const fill = el("div", { class: `bar-fill ${item.score >= 70 ? "ok" : item.score >= 40 ? "warn" : "over"}` });
        fill.style.width = `${item.score}%`;
        return el("div", { class: "row" },
          el("div", { class: "row-head" }, el("span", {}, item.label),
            el("span", { class: "muted" }, `${item.score}% · weight ${item.weight}`)),
          el("div", { class: "bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": item.score, "aria-label": item.label }, fill));
      })),
      health.suggestions.length ? el("div", { class: "tips" }, el("h3", {}, "How to improve"),
        el("ul", {}, health.suggestions.map((text) => el("li", {}, text)))) : el("p", { class: "ok-note" }, "Nothing to fix. This profile looks great."));
  }

  function renderAnalysis(data) {
    const colors = Object.fromEntries(data.languages.map((l, i) => [l.language, PALETTE[i % PALETTE.length]]));
    const { activity } = data;
    results.replaceChildren(
      profileCard(data), statCards(data),
      el("section", { class: "grid-2" },
        chartCard("Languages", "Share of original repositories", "langChart", "No original repositories yet.", data.languages.length > 0),
        chartCard("Repositories created", "New repos per year", "yearChart", "No repository history yet.", data.repos_by_year.length > 0)),
      el("section", { class: "grid-2" },
        chartCard("Commits, last 30 days", activity.events_analyzed
          ? `From ${activity.events_analyzed} recent public events${activity.busiest_day ? ` · busiest day: ${activity.busiest_day}` : ""}`
          : "From recent public events", "commitChart", "No public activity in the last 90 days.", activity.events_analyzed > 0),
        chartCard("Activity mix", "Types of recent public events", "eventChart", "No public activity in the last 90 days.", activity.event_types.length > 0)),
      repoCards(data, colors), healthCard(data.health));

    document.querySelectorAll(".repo").forEach((card, index) => {
      const language = data.top_repos[index].language;
      const dot = $(".dot", card);
      if (dot) dot.style.background = colors[language] || PALETTE[8];
    });
    drawAnalysisCharts(data, colors);
  }

  function drawAnalysisCharts(data, colors) {
    const accent = css("--accent");
    const money = (v) => plain.format(v);
    if (data.languages.length) drawChart($("#langChart"), {
      type: "doughnut",
      data: { labels: data.languages.map((l) => l.language),
        datasets: [{ data: data.languages.map((l) => l.repos), backgroundColor: data.languages.map((l) => colors[l.language] || PALETTE[8]), borderColor: css("--surface"), borderWidth: 3 }] },
      options: { responsive: true, maintainAspectRatio: false, cutout: "62%", plugins: { legend: { position: "bottom" } } },
    });
    if (data.repos_by_year.length) drawChart($("#yearChart"), {
      type: "bar",
      data: { labels: data.repos_by_year.map((r) => r.year), datasets: [{ label: "Repositories", data: data.repos_by_year.map((r) => r.repos), backgroundColor: accent, borderRadius: 6 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false } } } },
    });
    if (data.activity.events_analyzed) drawChart($("#commitChart"), {
      type: "bar",
      data: { labels: data.activity.daily.map((d) => d.date.slice(5)), datasets: [{ label: "Commits", data: data.activity.daily.map((d) => d.commits), backgroundColor: accent, borderRadius: 4 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } } } },
    });
    if (data.activity.event_types.length) drawChart($("#eventChart"), {
      type: "bar",
      data: { labels: data.activity.event_types.map((e) => e.type), datasets: [{ data: data.activity.event_types.map((e) => e.count), backgroundColor: PALETTE[1], borderRadius: 6 }] },
      options: { indexAxis: "y", responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => money(c.parsed.x) } } },
        scales: { x: { beginAtZero: true, ticks: { precision: 0 } }, y: { grid: { display: false } } } },
    });
  }

  // --------------------------------------------------------------- compare
  const METRICS = [
    ["Health score", (d) => d.health.score, ""], ["Followers", (d) => d.profile.followers, ""],
    ["Public repos", (d) => d.profile.public_repos, ""], ["Stars earned", (d) => d.stats.total_stars, ""],
    ["Forks", (d) => d.stats.total_forks, ""], ["Avg stars / repo", (d) => d.stats.avg_stars, ""],
    ["Active repos (6 mo)", (d) => d.stats.active_pct, "%"], ["Commits, last 30 days", (d) => d.activity.commits_30d, ""],
  ];

  function miniProfile(data) {
    const p = data.profile;
    return el("article", { class: "card mini" },
      scoreRing(data.health, true),
      el("div", {}, el("h2", {}, p.name || p.login), link(p.html_url, `@${p.login}`, { class: "handle" }),
        el("p", { class: "muted small" }, p.bio || "No bio")));
  }

  function renderComparison(a, b) {
    const rows = METRICS.map(([label, get, suffix]) => {
      const [x, y] = [get(a), get(b)];
      const cell = (value, wins) => el("td", { class: `num${wins ? " win" : ""}` }, `${plain.format(value)}${suffix}`);
      return el("tr", {}, el("th", { scope: "row" }, label), cell(x, x > y), cell(y, y > x));
    });
    const langs = (d) => new Set(d.languages.map((l) => l.language).filter((n) => n !== "Unspecified" && n !== "Other"));
    const shared = [...langs(a)].filter((l) => langs(b).has(l));

    results.replaceChildren(
      el("section", { class: "grid-2 even" }, miniProfile(a), miniProfile(b)),
      el("section", { class: "grid-2" },
        el("article", { class: "card flush" }, el("table", { class: "table" },
          el("thead", {}, el("tr", {}, el("th", {}, "Metric"), el("th", { class: "num" }, a.profile.login), el("th", { class: "num" }, b.profile.login))),
          el("tbody", {}, rows))),
        el("article", { class: "card" }, el("h2", {}, "Health profile"), el("p", { class: "muted small" }, "Score per dimension (0-100)"),
          el("div", { class: "chart-wrap" }, el("canvas", { id: "radarChart", role: "img", "aria-label": "Health radar chart comparing both profiles" })))),
      el("section", { class: "card" }, el("h2", {}, "Shared languages"),
        shared.length ? el("div", { class: "topics" }, shared.map((l) => el("span", { class: "chip static" }, l)))
          : el("p", { class: "muted" }, "These developers have no languages in common.")));

    drawChart($("#radarChart"), {
      type: "radar",
      data: { labels: a.health.breakdown.map((x) => x.label),
        datasets: [a, b].map((d, i) => ({ label: d.profile.login, data: d.health.breakdown.map((x) => x.score),
          borderColor: PALETTE[i], backgroundColor: `${PALETTE[i]}33`, pointBackgroundColor: PALETTE[i] })) },
      options: { responsive: true, maintainAspectRatio: false, scales: { r: { min: 0, max: 100, ticks: { stepSize: 25, backdropColor: "transparent" }, pointLabels: { font: { size: 11 } } } } },
    });
  }

  // ------------------------------------------------------------------ pages
  function showError(message) { formError.textContent = message; }
  const validName = (name) => USERNAME_RE.test(name.trim());

  function initAnalyze() {
    const input = $("#username");
    let last = null;
    async function run(name, push = true) {
      showError("");
      if (!validName(name)) { showError("Enter a valid GitHub username (letters, numbers, hyphens)."); return; }
      setLoading(true);
      results.replaceChildren();
      try {
        last = await fetchProfile(name);
        input.value = last.profile.login;
        if (push) history.pushState(null, "", `?u=${encodeURIComponent(last.profile.login)}`);
        document.title = `${last.profile.login} · DevPulse`;
        renderAnalysis(last);
      } catch (err) { showError(err.message); }
      finally { setLoading(false); }
    }
    $("#searchForm").addEventListener("submit", (event) => { event.preventDefault(); run(input.value); });
    document.addEventListener("theme:changed", () => last && renderAnalysis(last));
    window.addEventListener("popstate", () => { const u = new URLSearchParams(location.search).get("u"); if (u) run(u, false); });
    const initial = new URLSearchParams(location.search).get("u");
    if (initial) { input.value = initial; run(initial, false); }
  }

  function initCompare() {
    const [inputA, inputB] = [$("#userA"), $("#userB")];
    let last = null;
    async function run(nameA, nameB, push = true) {
      showError("");
      if (!validName(nameA) || !validName(nameB)) { showError("Enter two valid GitHub usernames."); return; }
      if (nameA.trim().toLowerCase() === nameB.trim().toLowerCase()) { showError("Pick two different usernames."); return; }
      setLoading(true);
      results.replaceChildren();
      try {
        last = await Promise.all([fetchProfile(nameA), fetchProfile(nameB)]);
        if (push) history.pushState(null, "", `?a=${encodeURIComponent(last[0].profile.login)}&b=${encodeURIComponent(last[1].profile.login)}`);
        renderComparison(...last);
      } catch (err) { showError(err.message); }
      finally { setLoading(false); }
    }
    $("#compareForm").addEventListener("submit", (event) => { event.preventDefault(); run(inputA.value, inputB.value); });
    document.addEventListener("theme:changed", () => last && renderComparison(...last));
    const params = new URLSearchParams(location.search);
    if (params.get("a") && params.get("b")) {
      inputA.value = params.get("a"); inputB.value = params.get("b");
      run(inputA.value, inputB.value, false);
    }
  }

  ({ analyze: initAnalyze, compare: initCompare })[document.body.dataset.page]?.();
})();
