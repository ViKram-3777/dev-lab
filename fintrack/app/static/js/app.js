/* FinTrack frontend: theme, navigation, add/edit dialog, and per-page logic. */
(() => {
  "use strict";

  const boot = JSON.parse(document.getElementById("boot")?.textContent || "{}");
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const $ = (selector, root = document) => root.querySelector(selector);
  const money = new Intl.NumberFormat(boot.locale, { style: "currency", currency: boot.currency });
  const PALETTE = ["#6366f1", "#22c55e", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7", "#ec4899", "#84cc16", "#64748b"];

  // ---------------------------------------------------------------- helpers
  const pad = (n) => String(n).padStart(2, "0");
  const thisMonth = () => { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`; };
  const today = () => { const d = new Date(); return `${thisMonth()}-${pad(d.getDate())}`; };
  const fmtDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(boot.locale, { day: "numeric", month: "short", year: "numeric" });
  const monthLabel = (ym) => new Date(`${ym}-01T00:00:00`).toLocaleDateString(boot.locale, { month: "short", year: "2-digit" });

  /** Build DOM nodes safely (text is never parsed as HTML). */
  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "class") node.className = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (value !== false && value != null) node.setAttribute(key, value);
    }
    node.append(...children.flat().filter((child) => child != null));
    return node;
  }

  async function api(path, { method = "GET", body } = {}) {
    const response = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (response.status === 401) { window.location.href = "/login"; return null; }
    const data = response.status === 204 ? {} : await response.json().catch(() => ({}));
    if (!response.ok) {
      throw Object.assign(new Error(data.error || "Something went wrong."), { fields: data.fields || {} });
    }
    return data;
  }

  function toast(message, kind = "ok") {
    const node = el("div", { class: `toast ${kind}`, role: "status" }, message);
    $("#toasts").append(node);
    setTimeout(() => node.classList.add("hide"), 3000);
    setTimeout(() => node.remove(), 3500);
  }

  const notifyChange = () => document.dispatchEvent(new Event("data:changed"));

  // ------------------------------------------------------- theme + navigation
  $("#themeBtn")?.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* ignore */ }
    document.dispatchEvent(new Event("theme:changed"));
  });
  const closeNav = () => document.body.classList.remove("nav-open");
  $("#menuBtn")?.addEventListener("click", () => document.body.classList.toggle("nav-open"));
  $("#scrim")?.addEventListener("click", closeNav);
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeNav(); });

  // ------------------------------------------------- add / edit transaction
  const dialog = $("#txDialog");
  const form = $("#txForm");
  const field = (name) => form.elements[name];

  function fillCategories(type, selected) {
    field("category").replaceChildren(
      ...boot.categories[type].map((name) => el("option", { value: name, selected: name === selected }, name)));
  }
  const showErrors = (errors = {}) => {
    form.querySelectorAll("[data-error]").forEach((node) => { node.textContent = errors[node.dataset.error] || ""; });
  };

  function openTransactionDialog(tx = null) {
    form.reset();
    showErrors();
    form.dataset.id = tx ? tx.id : "";
    $("#txTitle").textContent = tx ? "Edit transaction" : "Add transaction";
    field("type").value = tx ? tx.type : "expense";
    fillCategories(field("type").value, tx?.category);
    field("amount").value = tx ? tx.amount : "";
    field("date").value = tx ? tx.date : today();
    field("description").value = tx ? tx.description : "";
    dialog.showModal();
    field("amount").focus();
  }

  form.querySelectorAll('input[name="type"]').forEach((radio) =>
    radio.addEventListener("change", () => fillCategories(field("type").value)));
  dialog.querySelectorAll("[data-close]").forEach((btn) => btn.addEventListener("click", () => dialog.close()));
  $("#addTxBtn").addEventListener("click", () => openTransactionDialog());

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = {
      type: field("type").value,
      amount: field("amount").value,
      category: field("category").value,
      date: field("date").value,
      description: field("description").value.trim(),
    };
    const errors = {};
    if (!(Number(payload.amount) > 0)) errors.amount = "Enter an amount greater than 0.";
    if (!payload.date) errors.date = "Pick a date.";
    if (payload.description.length > 120) errors.description = "Keep the description under 120 characters.";
    showErrors(errors);
    if (Object.keys(errors).length) return;

    const id = form.dataset.id;
    const saveButton = $("#txSave");
    saveButton.disabled = true;
    try {
      await api(id ? `/api/transactions/${id}` : "/api/transactions", { method: id ? "PUT" : "POST", body: payload });
      dialog.close();
      toast(id ? "Transaction updated" : "Transaction added");
      notifyChange();
    } catch (err) {
      showErrors({ ...err.fields, form: Object.keys(err.fields).length ? "" : err.message });
    } finally {
      saveButton.disabled = false;
    }
  });

  // ------------------------------------------------------------ shared pieces
  async function removeBudget(budget) {
    if (!window.confirm(`Remove the ${budget.category} budget?`)) return;
    try { await api(`/api/budgets/${budget.id}`, { method: "DELETE" }); toast("Budget removed"); notifyChange(); }
    catch (err) { toast(err.message, "error"); }
  }

  function renderBudgets(root, budgets, removable = false) {
    root.replaceChildren();
    if (!budgets.length) {
      root.append(el("p", { class: "muted" }, "No budgets yet. Set a monthly limit for a category on the Budgets page."));
      return;
    }
    for (const b of budgets) {
      const pct = b.limit ? (b.spent / b.limit) * 100 : 0;
      const state = pct >= 100 ? "over" : pct >= 80 ? "warn" : "ok";
      const fill = el("div", { class: `bar-fill ${state}` });
      fill.style.width = `${Math.min(pct, 100)}%`;
      const note = pct >= 100 ? `Over budget by ${money.format(b.spent - b.limit)}`
        : `${money.format(b.limit - b.spent)} left (${Math.round(pct)}% used)`;
      root.append(el("div", { class: "budget" },
        el("div", { class: "budget-head" },
          el("strong", {}, b.category),
          el("span", { class: "muted" }, `${money.format(b.spent)} of ${money.format(b.limit)}`),
          removable ? el("button", { class: "icon-btn danger", "aria-label": `Remove ${b.category} budget`, onclick: () => removeBudget(b) }, "✕") : null),
        el("div", { class: "bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.round(pct) }, fill),
        el("small", { class: state === "ok" ? "muted" : state }, note)));
    }
  }

  function bindMonthInput(input, load) {
    input.value = thisMonth();
    input.addEventListener("change", load);
    document.addEventListener("data:changed", load);
    document.addEventListener("theme:changed", load);
  }

  // ---------------------------------------------------------------- dashboard
  const charts = {};
  function drawChart(id, config) {
    charts[id]?.destroy();
    charts[id] = new Chart($(`#${id}`), config);
  }

  function renderCharts(summary) {
    const css = getComputedStyle(document.documentElement);
    const color = (name) => css.getPropertyValue(name).trim();
    Chart.defaults.color = color("--muted");
    Chart.defaults.borderColor = color("--border");
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

    drawChart("trendChart", {
      type: "bar",
      data: {
        labels: summary.trend.map((row) => monthLabel(row.month)),
        datasets: [
          { label: "Income", data: summary.trend.map((r) => r.income), backgroundColor: color("--income"), borderRadius: 6 },
          { label: "Expenses", data: summary.trend.map((r) => r.expense), backgroundColor: color("--expense"), borderRadius: 6 },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${money.format(ctx.parsed.y)}` } } },
        scales: { y: { beginAtZero: true, ticks: { callback: (v) => money.format(v) } }, x: { grid: { display: false } } },
      },
    });

    const hasCategories = summary.by_category.length > 0;
    $("#catWrap").hidden = !hasCategories;
    $("#catEmpty").hidden = hasCategories;
    if (hasCategories) {
      drawChart("catChart", {
        type: "doughnut",
        data: {
          labels: summary.by_category.map((r) => r.category),
          datasets: [{ data: summary.by_category.map((r) => r.total), backgroundColor: PALETTE, borderColor: color("--surface"), borderWidth: 3 }],
        },
        options: {
          responsive: true, maintainAspectRatio: false, cutout: "62%",
          plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${money.format(ctx.parsed)}` } } },
        },
      });
    }
  }

  function initDashboard() {
    const monthInput = $("#monthInput");
    async function load() {
      if (!monthInput.value) return;
      try {
        const summary = await api(`/api/summary?month=${monthInput.value}`);
        $("#statIncome").textContent = money.format(summary.income);
        $("#statExpense").textContent = money.format(summary.expense);
        const balance = $("#statBalance");
        balance.textContent = money.format(summary.balance);
        balance.className = summary.balance < 0 ? "expense" : "income";
        $("#statRate").textContent = summary.savings_rate == null ? "–" : `${summary.savings_rate}%`;
        $("#exportLink").href = `/api/export.csv?month=${monthInput.value}`;
        renderCharts(summary);
        renderBudgets($("#budgetList"), summary.budgets);
      } catch (err) { toast(err.message, "error"); }
    }
    bindMonthInput(monthInput, load);
    load();
  }

  // ------------------------------------------------------------- transactions
  function initTransactions() {
    const monthInput = $("#monthInput");
    const typeFilter = $("#typeFilter");
    const search = $("#search");
    const body = $("#txBody");

    async function load() {
      const params = new URLSearchParams({ month: monthInput.value || "all" });
      if (typeFilter.value) params.set("type", typeFilter.value);
      if (search.value.trim()) params.set("q", search.value.trim());
      $("#exportLink").href = `/api/export.csv?month=${monthInput.value || "all"}`;
      try { render((await api(`/api/transactions?${params}`)).transactions); }
      catch (err) { toast(err.message, "error"); }
    }

    function render(rows) {
      body.replaceChildren();
      $("#txEmpty").hidden = rows.length > 0;
      $("#txTable").hidden = rows.length === 0;
      const net = rows.reduce((sum, t) => sum + (t.type === "income" ? t.amount : -t.amount), 0);
      $("#txSummary").textContent = rows.length ? `${rows.length} transaction${rows.length > 1 ? "s" : ""} · net ${money.format(net)}` : "";
      for (const tx of rows) {
        const sign = tx.type === "income" ? "+" : "−";
        body.append(el("tr", {},
          el("td", { "data-label": "Date" }, fmtDate(tx.date)),
          el("td", { "data-label": "Category" }, el("span", { class: `badge ${tx.type}` }, tx.category)),
          el("td", { "data-label": "Description" }, tx.description || "—"),
          el("td", { "data-label": "Amount", class: `num ${tx.type}` }, `${sign}${money.format(tx.amount)}`),
          el("td", { class: "actions" },
            el("button", { class: "btn ghost small", onclick: () => openTransactionDialog(tx) }, "Edit"),
            el("button", { class: "btn ghost small danger", onclick: () => removeTransaction(tx) }, "Delete"))));
      }
    }

    async function removeTransaction(tx) {
      if (!window.confirm(`Delete this ${tx.category} transaction of ${money.format(tx.amount)}?`)) return;
      try { await api(`/api/transactions/${tx.id}`, { method: "DELETE" }); toast("Transaction deleted"); notifyChange(); }
      catch (err) { toast(err.message, "error"); }
    }

    let timer;
    search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 250); });
    typeFilter.addEventListener("change", load);
    $("#allTime").addEventListener("click", () => { monthInput.value = ""; load(); });
    monthInput.value = thisMonth();
    monthInput.addEventListener("change", load);
    document.addEventListener("data:changed", load);
    load();
  }

  // ------------------------------------------------------------------ budgets
  function initBudgets() {
    const monthInput = $("#monthInput");
    const budgetForm = $("#budgetForm");
    const errorNode = $("#budgetError");
    budgetForm.elements.category.replaceChildren(...boot.categories.expense.map((c) => el("option", { value: c }, c)));

    async function load() {
      if (!monthInput.value) return;
      try { renderBudgets($("#budgetList"), (await api(`/api/summary?month=${monthInput.value}`)).budgets, true); }
      catch (err) { toast(err.message, "error"); }
    }

    budgetForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorNode.textContent = "";
      const limit = Number(budgetForm.elements.limit.value);
      if (!(limit > 0)) { errorNode.textContent = "Enter a monthly limit greater than 0."; return; }
      try {
        await api("/api/budgets", { method: "POST", body: { category: budgetForm.elements.category.value, limit } });
        budgetForm.elements.limit.value = "";
        toast("Budget saved");
        notifyChange();
      } catch (err) { errorNode.textContent = err.fields.limit || err.fields.category || err.message; }
    });
    bindMonthInput(monthInput, load);
    load();
  }

  const pages = { dashboard: initDashboard, transactions: initTransactions, budgets: initBudgets };
  pages[document.body.dataset.page]?.();
})();
