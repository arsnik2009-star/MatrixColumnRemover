"use strict";

const byId = (id) => document.getElementById(id);
const filters = byId("filters");
const operation = byId("operation");
const kindLabel = { transfer: "Перевод", deposit: "Пополнение", withdraw: "Снятие" };
const status = byId("history-status");
const preferenceKey = "lab5-history";
let historyRequest = 0;

async function requestJson(path, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || "Запрос завершился ошибкой");
  return result;
}

function preferences() {
  try {
    return JSON.parse(localStorage.getItem(preferenceKey)) || {};
  } catch {
    return {};
  }
}

function remember(value) {
  try {
    localStorage.setItem(preferenceKey, JSON.stringify(value));
  } catch {
    // The dashboard still works when browser storage is disabled.
  }
}

function fillSelect(select, items, describe, preferred) {
  const previous = preferred || select.value;
  select.replaceChildren(new Option("Выберите…", ""));
  for (const item of items) select.add(new Option(describe(item), item.id));
  if (items.some((item) => String(item.id) === previous)) select.value = previous;
}

async function refreshLists() {
  const [customers, accounts] = await Promise.all([
    requestJson("/api/customers"), requestJson("/api/accounts"),
  ]);
  fillSelect(byId("customers"), customers, (c) => c.name);
  for (const select of document.querySelectorAll("[data-accounts]")) {
    fillSelect(select, accounts, (a) => "№" + a.id + " · " + a.owner + " · " + a.balance + " ₽");
  }
  if (!filters.elements.account.value && accounts.length) {
    filters.elements.account.value = String(accounts[0].id);
  }
  return accounts;
}

function renderRows(body, entries) {
  body.replaceChildren();
  for (const values of entries) {
    const row = body.insertRow();
    for (const value of values) row.insertCell().textContent = value ?? "—";
  }
}

function displayTotals(stats) {
  byId("count").textContent = stats ? String(stats.totals.count) : "—";
  byId("incoming").textContent = stats ? stats.totals.incoming + " ₽" : "—";
  byId("outgoing").textContent = stats ? stats.totals.outgoing + " ₽" : "—";
  byId("busiest").textContent = stats?.busiest_day || "—";
}

async function showHistory() {
  const current = ++historyRequest;
  const data = Object.fromEntries(new FormData(filters));
  const { account, ...range } = data;
  renderRows(byId("history"), []);
  renderRows(byId("days"), []);
  displayTotals(null);
  if (!account) {
    status.textContent = "Создайте клиента и откройте счёт.";
    return;
  }
  status.textContent = "Загрузка…";
  const suffix = "?" + new URLSearchParams(range);
  const base = "/api/accounts/" + account;
  try {
    const [history, stats] = await Promise.all([
      requestJson(base + "/history" + suffix), requestJson(base + "/stats" + suffix),
    ]);
    if (current !== historyRequest) return;
    renderRows(byId("history"), history.items.map((row) => [
      row.created_at.slice(0, 19).replace("T", " "), kindLabel[row.kind],
      row.source_id, row.target_id, row.amount,
    ]));
    renderRows(byId("days"), stats.days.map((row) => [
      row.date, row.count, row.incoming, row.outgoing,
    ]));
    displayTotals(stats);
    remember(data);
    status.textContent = history.items.length ? "" : "За выбранный период операций нет.";
  } catch (error) {
    if (current === historyRequest) status.textContent = error.message;
  }
}

filters.addEventListener("submit", (event) => {
  event.preventDefault();
  showHistory();
});

function bindForm(id, submit, success) {
  const form = byId(id);
  const button = form.querySelector("button");
  const message = form.querySelector("[role=status]");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    message.textContent = "";
    try {
      const result = await submit(Object.fromEntries(new FormData(form)));
      message.textContent = success(result);
      await refreshLists();
      await showHistory();
    } catch (error) {
      message.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}

bindForm("customer", (data) => requestJson("/api/customers", {
  name: data.name, email: data.email || null,
}), (row) => "Создан клиент №" + row.id);

bindForm("account", (data) => requestJson("/api/accounts", {
  customer_id: Number(data.customer_id), opening_balance: data.opening_balance,
}), (row) => "Открыт счёт №" + row.id);

bindForm("operation", (data) => {
  const { kind, amount, source_id, target_id } = data;
  if (kind === "transfer") {
    return requestJson("/api/transfers", {
      source_id: Number(source_id), target_id: Number(target_id), amount,
    });
  }
  const id = kind === "deposit" ? target_id : source_id;
  return requestJson("/api/accounts/" + id + "/" + kind, { amount });
}, (row) => "Проведена операция №" + row.id);

function showRelevantAccounts() {
  const kind = operation.elements.kind.value;
  for (const [label, name, hide] of [
    ["source-label", "source_id", kind === "deposit"],
    ["target-label", "target_id", kind === "withdraw"],
  ]) {
    byId(label).hidden = hide;
    operation.elements[name].disabled = hide;
  }
}

operation.elements.kind.addEventListener("change", showRelevantAccounts);
showRelevantAccounts();
refreshLists().then((accounts) => {
  const saved = preferences();
  if (accounts.some((a) => String(a.id) === saved.account)) {
    filters.elements.account.value = saved.account;
  }
  for (const key of ["start", "end"]) filters.elements[key].value = saved[key] || "";
  filters.elements.sort.value = saved.sort === "asc" ? "asc" : "desc";
  return showHistory();
}).catch((error) => { status.textContent = error.message; });
