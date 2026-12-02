"use strict";

const token = document.querySelector('meta[name="ntk-calendar-token"]').content;
const registerForm = document.querySelector("#register");
const queryForm = document.querySelector("#query");
const registerStatus = document.querySelector("#register-status");
const queryStatus = document.querySelector("#query-status");
const rows = document.querySelector("#rows");
const table = document.querySelector("#table-wrap");
const more = document.querySelector("#more");

const today = new Date();
today.setUTCHours(0, 0, 0, 0);
queryForm.elements.start.value = today.toISOString();
queryForm.elements.end.value = new Date(today.getTime() + 86400000).toISOString();

function status(element, message, error = false) {
  element.textContent = message;
  element.dataset.error = String(error);
}

async function request(path, parameters) {
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-NTK-Calendar": token },
      body: JSON.stringify(parameters),
    });
    return response.ok ? await response.json() : { status: "not_available" };
  } catch {
    return { status: "outcome_unknown" };
  }
}

function explain(reply) {
  switch (reply.code) {
    case "calendar.invalid": return "入力内容を確認してください。開始・終了とタイムゾーンが必要です。";
    case "calendar.conflict": return "同じIDで別の時間帯が登録されています。";
    case "calendar.storage": return "予定表の保存領域にアクセスできませんでした。";
  }
  switch (reply.status) {
    case "busy": return "別の操作を処理中です。少し待ってからもう一度操作してください。";
    case "outcome_unknown": return "結果を確認できませんでした。期間照会で現在の予定を確認してください。";
    default: return "予定表に接続できませんでした。";
  }
}

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = registerForm.querySelector("button");
  button.disabled = true;
  status(registerStatus, "保存中…");
  const reply = await request("/api/register", Object.fromEntries(new FormData(registerForm)));
  if (reply.status === "ok") {
    const item = reply.result;
    status(registerStatus, item.schedule_id + " を保存しました。");
  } else {
    status(registerStatus, explain(reply), true);
  }
  button.disabled = false;
});

let range, cursor;
async function query(next) {
  const button = queryForm.querySelector("button");
  button.disabled = true;
  more.disabled = true;
  if (!next) {
    range = Object.fromEntries(new FormData(queryForm));
    cursor = "0";
    rows.replaceChildren();
    table.hidden = true;
    more.hidden = true;
  }
  status(queryStatus, "照会中…");
  const reply = await request("/api/query", { ...range, after: cursor });
  if (reply.status !== "ok") {
    status(queryStatus, explain(reply), true);
  } else {
    const result = reply.result;
    for (const item of result.schedules) {
      const row = rows.insertRow();
      for (const [label, value] of [["予定ID", item.schedule_id], ["開始（UTC）", item.start], ["終了（UTC）", item.end]]) {
        const cell = row.insertCell();
        cell.dataset.label = label;
        cell.textContent = value;
      }
    }
    cursor = result.after;
    more.hidden = !result.has_more;
    table.hidden = rows.rows.length === 0;
    status(queryStatus, table.hidden ? "この期間に予定はありません。" : rows.rows.length + "件の予定");
  }
  button.disabled = false;
  more.disabled = false;
}

queryForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void query(false);
});
more.addEventListener("click", () => { void query(true); });
