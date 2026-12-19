"use strict";

const $ = (id) => document.getElementById(id);
const thread = $("thread"), scroller = $("scroll"), input = $("input"), send = $("send"), welcome = $("welcome");

const TOOL_LABELS = {
  search_products: "Searching products",
  count_products: "Counting products",
  compare_products: "Comparing products",
  search_policies: "Reading store policies",
};

let history = [];
let controller = null; // set while the agent is working

// All text from the model or the database goes in through textContent, never as HTML.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const rupees = (n) => "₹" + Math.round(n).toLocaleString("en-IN");
const scrollDown = () => { scroller.scrollTop = scroller.scrollHeight; };

// Supports just what the answers use: paragraphs, bullet lists and **bold**.
function richText(text) {
  const box = el("div", "answer");
  let list = null;
  for (const line of text.split("\n")) {
    if (!line.trim()) { list = null; continue; }
    const bullet = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)/);
    let target;
    if (bullet) {
      if (!list) box.append((list = el("ul")));
      list.append((target = el("li")));
    } else {
      list = null;
      box.append((target = el("p")));
    }
    (bullet ? bullet[1] : line).split("**").forEach((part, i) => target.append(i % 2 ? el("strong", "", part) : part));
  }
  return box;
}

function card(p) {
  const node = el("article", "card");
  const top = el("div", "top");
  top.append(el("span", "brand", p.brand));
  if (p.list_price) top.append(el("span", "off", Math.round(p.discount * 100) + "% off"));

  const price = el("div", "price", rupees(p.price));
  if (p.list_price) price.append(el("s", "", rupees(p.list_price)));

  const rating = p.rating > 0
    ? `★ ${p.rating.toFixed(1)} · ${(p.ratings || 0).toLocaleString("en-IN")} ratings`
    : "No ratings yet";

  const link = el("a", "", "View product ↗");
  link.href = p.link;
  link.target = "_blank";
  link.rel = "noopener noreferrer";

  node.append(top, el("div", "title", p.title), price, el("div", "rating", rating), link);
  return node;
}

function agentTurn() {
  const turn = el("div", "agent");
  const body = el("div", "body");
  const trace = el("details", "trace");
  trace.open = true;
  const summary = el("summary", "", "Thinking…");
  const steps = el("ol");
  trace.append(summary, steps);
  body.append(trace);
  turn.append(el("span", "mark", "S"), body);
  thread.append(turn);
  return { body, trace, summary, steps, count: 0, started: performance.now() };
}

function toolStart(view, event) {
  const step = el("li", "step running");
  const text = el("div");
  let args = event.arguments;
  try {
    args = Object.entries(JSON.parse(args))
      .filter(([, value]) => value !== null)
      .map(([key, value]) => `${key}: ${[].concat(value).join(", ")}`)
      .join(" · ");
  } catch { /* show the raw text */ }
  text.append(el("span", "", TOOL_LABELS[event.tool] || event.tool), el("code", "", args));
  step.append(el("span", "icon"), text);
  view.steps.append(step);
  view.count += 1;
  view.summary.textContent = (TOOL_LABELS[event.tool] || "Working") + "…";
  document.querySelector(`[data-tool="${CSS.escape(event.tool)}"]`)?.classList.add("active");
}

function toolEnd(view, event) {
  const step = view.steps.querySelector(".running");
  if (!step) return;
  step.classList.remove("running");
  step.querySelector(".icon").textContent = "✓";
  step.lastChild.append(el("em", "", event.summary));
  view.summary.textContent = "Writing the answer…";
}

function finish(view) {
  const seconds = ((performance.now() - view.started) / 1000).toFixed(1);
  if (!view.count) view.trace.remove();
  else {
    view.summary.textContent = `Used ${view.count} tool${view.count > 1 ? "s" : ""} · ${seconds}s`;
    view.trace.open = false;
  }
}

function followups(products) {
  const row = el("div", "followups");
  const options = ["Only the cheaper ones", "Show higher rated ones"];
  if (products.length > 1) options.unshift("Compare the first two");
  for (const text of options) {
    const button = el("button", "", text);
    button.type = "button";
    button.dataset.ask = text;
    row.append(button);
  }
  return row;
}

function showAnswer(view, event) {
  if (event.source) view.body.append(el("span", "source", event.source));
  view.body.append(richText(event.text));
  if (event.products.length) {
    const grid = el("div", "grid");
    grid.append(...event.products.map(card));
    thread.querySelectorAll(".followups").forEach((node) => node.remove());
    view.body.append(grid, followups(event.products));
  }
}

function showError(view, text) {
  view.body.append(el("div", "answer error", text));
}

function setBusy(busy) {
  send.disabled = busy;
  $("status").classList.toggle("busy", busy);
  $("status").lastElementChild.textContent = busy ? "Working" : "Ready";
}

async function ask(question) {
  question = question.trim();
  if (!question || controller) return;
  controller = new AbortController();
  setBusy(true);
  welcome.hidden = true;
  document.querySelectorAll(".tools li").forEach((li) => li.classList.remove("active"));
  thread.append(el("div", "user", question));
  const view = agentTurn();
  scrollDown();

  let answer = null;
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: question, history: history.slice(-6) }),
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`Server returned ${response.status}`);

    // The reply is one JSON event per line.
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.type === "tool_start") toolStart(view, event);
        else if (event.type === "tool_end") toolEnd(view, event);
        else if (event.type === "answer") showAnswer(view, (answer = event));
        else showError(view, event.text);
        scrollDown();
      }
    }
  } catch (error) {
    if (error.name === "AbortError") return;
    showError(view, "I couldn't reach the server. Check that it is running and try again.");
  }
  finish(view);
  if (answer) {
    history.push(
      { role: "user", content: question },
      { role: "assistant", content: answer.text.slice(0, 4000), product_ids: answer.products.slice(0, 6).map((p) => p.id) },
    );
    history = history.slice(-6);
  }
  controller = null;
  setBusy(false);
  input.focus();
}

$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (controller) return;
  const text = input.value;
  input.value = "";
  input.style.height = "auto";
  ask(text);
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("form").requestSubmit();
  }
});
input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-ask]");
  if (button) ask(button.dataset.ask);
});

function newChat() {
  controller?.abort();
  controller = null;
  history = [];
  thread.replaceChildren(welcome);
  welcome.hidden = false;
  document.querySelectorAll(".tools li").forEach((li) => li.classList.remove("active"));
  setBusy(false);
}
$("new-chat").addEventListener("click", newChat);
$("new-chat-mobile").addEventListener("click", newChat);

fetch("/api/stats")
  .then((response) => response.json())
  .then((s) => { $("stats").textContent = `${s.products} shoes · ${s.brands} brands · ★ ${s.rating} average`; });
