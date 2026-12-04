// Cairn's own script: only what htmx can't do. Kept small and readable.
"use strict";

// Keys ------------------------------------------------------------------------------------

document.addEventListener("keydown", (event) => {
  // Enter in a one-line editor (a title, a section name) saves: blurring fires its change. A
  // row's title so saved is focused again once the redraw lands, wherever the sort moved it.
  if (event.key === "Enter" && event.target.matches("[data-enter-blurs]")) {
    event.preventDefault();
    if (event.target.matches(".task-row__title") && event.target.value !== event.target.defaultValue) {
      entered = event.target;
    }
    event.target.blur();
    return;
  }
  if (event.key !== "Escape") return;
  // Esc leaves a field first, lets an open dialog or popover close itself, and only then closes the
  // detail pane (its close button returns the URL to the list).
  if (event.target.matches("input, textarea, select")) {
    event.target.blur();
    return;
  }
  if (document.querySelector("dialog[open]")) return;
  if (document.querySelector(".pop:popover-open")) return;  // Esc closes the popover first
  const close = document.querySelector("#pane [data-close-pane]");
  if (close) close.click();
  else select(null);
});

// j and k move a selection through the list's rows (carrying the pane along when it's open),
// Enter opens the selected row, x completes it (or the open task), n focuses the add-task row
// of the selected row's section. Never while typing, in a dialog or popover, or with a
// modifier held. x asks only the checkbox: where the task is view-only (B19) there is no
// button to press, so nothing happens.

function typing(element) {
  return Boolean(element.closest?.("input, textarea, select, [contenteditable]"));
}

function visibleRows() {
  return [...document.querySelectorAll("#view .task-row")].filter((row) => row.offsetParent);
}

function selected() {
  return document.querySelector("#view .task-row.is-selected")
    || document.querySelector("#view .task-row.is-open");
}

function paneOpen() {
  return Boolean(document.querySelector("#pane [data-task-id]"));
}

function select(row) {
  document.querySelectorAll("#view .task-row.is-selected").forEach((other) => {
    other.classList.remove("is-selected");
  });
  if (!row) return;
  // Leave a focused link or button, so Enter opens the selected row rather than pressing it.
  if (document.activeElement !== document.body) document.activeElement?.blur();
  row.classList.add("is-selected");
  row.scrollIntoView({ block: "nearest" });
}

function openRow(row) {
  if (row && !row.classList.contains("is-open")) htmx.trigger(row, "click");
}

function step(by) {
  const rows = visibleRows();
  if (!rows.length) return;
  const at = rows.indexOf(selected());
  const start = by > 0 ? 0 : rows.length - 1;
  const next = rows[at < 0 ? start : Math.min(rows.length - 1, Math.max(0, at + by))];
  select(next);
  if (paneOpen()) openRow(next);
}

// A list's add-task rows: a task's (a section's or a lane's), never a subtask's.
const ADD_ROW = ".add-task:not([data-add-subtask])";

const KEYS = {
  j: () => step(1),
  k: () => step(-1),
  Enter: () => openRow(selected()),
  x: () => {
    const row = document.querySelector("#view .task-row.is-selected");
    const tick = row ? row.querySelector("button.tick") : document.querySelector("#pane button.done-btn");
    if (tick) tick.click();
  },
  n: () => {
    const box = selected()?.closest(".lane, .section");
    const input = box?.querySelector(`${ADD_ROW} input[name=title]`)
      || document.querySelector(`#view ${ADD_ROW} input[name=title]`);
    if (!input) return;
    unfoldAround(input);
    input.scrollIntoView({ block: "nearest" });
    input.focus();
  },
};

document.addEventListener("keydown", (event) => {
  const key = KEYS[event.key];
  if (!key || event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
  if (typing(event.target) || document.querySelector("dialog[open], .pop:popover-open")) return;
  if (event.key === "Enter" && event.target.closest("button, a, summary, [role=checkbox]")) return;
  event.preventDefault();
  key();
});

// [data-copy="#selector"] copies that element's text and says so on the button.
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const source = document.querySelector(button.dataset.copy);
  if (!source) return;
  try {
    await navigator.clipboard.writeText(source.textContent);
    const label = button.textContent;
    button.textContent = "Copied ✓";
    setTimeout(() => { button.textContent = label; }, 1600);
  } catch {
    button.textContent = "Select and copy by hand";
  }
});

// View transitions (a navigation's swap, the one kind that asks for one): while one runs
// (~250 ms) the browser hit-tests every click to <html>, so a quick click after navigating was
// lost. Such a click now ends the transition at once and is replayed on whatever is under the
// pointer.

let transition = null;
const startTransition = document.startViewTransition?.bind(document);
if (startTransition) {
  document.startViewTransition = (update) => {
    const running = startTransition(update);
    transition = running;
    // A transition skipped for the next one (a quick second tap) only drops its animation;
    // its `ready` rejecting is not an error worth a console line.
    running.ready.catch(() => {});
    running.finished.finally(() => { if (transition === running) transition = null; });
    return running;
  };
}

document.addEventListener("click", (event) => {
  if (!transition || event.target !== document.documentElement) return;
  const { clientX: x, clientY: y } = event;
  transition.skipTransition();
  transition.finished.finally(() => {
    const element = document.elementFromPoint(x, y);
    if (!element || element === document.documentElement) return;
    if (element.matches("input, textarea, select")) element.focus();
    element.click();
  });
}, true);

// A task's subtasks open and close like a drawer: their height eases between none and all of
// it (`.task-kids`, cairn.css), so the rows below move with it. The chevron's answer is the
// branch again, its own row as it was, so it settles at once and the row never paints in
// `.htmx-added`'s fade. A close shuts the kids as it's sent and swaps when they're shut; an
// open swaps at once and then opens. htmx fires a swap's events on its target, so the chevron
// is found as the element that asked.
const chevronOf = (event) => event.detail.requestConfig?.elt?.closest?.(".task-row__chev");
const kidsOf = (chevron) =>
  document.querySelector(`#${chevron.id.replace("chev-", "branch-")} > .task-kids`);
const shutting = new Map();  // chevron id → when its kids are shut

function moveDrawer(kids, open) {
  const full = kids.offsetHeight;  // what they take at rest: just drawn, or open till now
  kids.classList.add("is-moving");
  kids.style.height = `${open ? 0 : full}px`;
  kids.getBoundingClientRect();
  kids.style.height = `${open ? full : 0}px`;
  const takes = parseFloat(getComputedStyle(kids).transitionDuration) * 1000 || 0;
  setTimeout(() => {
    if (open) kids.style.height = "";
    kids.classList.remove("is-moving");
  }, takes);
  return takes;
}

document.addEventListener("htmx:beforeRequest", (event) => {
  const chevron = chevronOf(event);
  if (chevron?.getAttribute("aria-expanded") !== "true") return;
  const kids = kidsOf(chevron);
  if (kids) shutting.set(chevron.id, performance.now() + moveDrawer(kids, false));
});

document.addEventListener("htmx:beforeSwap", (event) => {
  const chevron = chevronOf(event);
  if (!chevron) return;
  const wait = Math.max(0, Math.ceil((shutting.get(chevron.id) ?? 0) - performance.now()));
  event.detail.swapOverride = `outerHTML swap:${wait}ms settle:0ms`;
});

document.addEventListener("htmx:afterRequest", (event) => {
  const chevron = chevronOf(event);
  if (!chevron || event.detail.successful || !shutting.delete(chevron.id)) return;
  const kids = kidsOf(chevron);
  if (kids) kids.style.height = "";  // the close failed: the kids open again
});

document.addEventListener("htmx:afterSettle", (event) => {
  const chevron = chevronOf(event);
  if (!chevron || shutting.delete(chevron.id)) return;
  const kids = kidsOf(chevron);
  if (kids) moveDrawer(kids, true);
});

// The dialog: htmx loads a small form into #dialog, and we show it as a modal. ------------

document.addEventListener("htmx:afterSwap", (event) => {
  const target = event.detail.target;
  if (!target) return;  // a history restore (the back gesture) names no target
  if (target.id === "dialog" && !target.open) target.showModal();
});

// A dialog that changed what the list shows (a field's dialog) redraws it on closing.
document.getElementById("dialog")?.addEventListener("close", (event) => {
  const card = event.target.querySelector("[data-refresh-on-close]");
  if (card) htmx.ajax("GET", card.dataset.refreshOnClose, { target: "#view", swap: "innerHTML" });
});

document.addEventListener("click", (event) => {
  const dialog = document.getElementById("dialog");
  if (!dialog) return;
  // A close button, or a click on the backdrop (the dialog itself, outside its card).
  if (event.target.closest("[data-close-dialog]") || event.target === dialog) dialog.close();
});

// The soft confirm: an element with hx-confirm asks in #confirm, a small dialog like the
// project's, instead of the browser's own box (`htmx:confirm`, below). Its button says
// `data-confirm-label` ("Delete section"), or OK. A page without the dialog (sign-in) asks with
// the browser's box.
function ask(question, elt, send) {
  const dialog = document.getElementById("confirm");
  if (!dialog) {
    if (window.confirm(question)) send();
    return;
  }
  dialog.querySelector("#confirm-question").textContent = question;
  dialog.querySelector("[data-confirm-ok]").textContent = elt.dataset.confirmLabel || "OK";
  dialog.returnValue = "";
  dialog.addEventListener("close", () => {
    if (dialog.returnValue === "ok") send();
  }, { once: true });
  dialog.showModal();
}

document.getElementById("confirm")?.addEventListener("click", (event) => {
  if (event.target === event.currentTarget) event.currentTarget.close();  // the backdrop
});

// Popovers: a picker's choices, a column's menu. Each opens under the button that names it
// (popovertarget; of a column's two, the one drawn), flips above when there is no room below,
// and follows it as the page scrolls.

function closePopover(element) {
  const pop = element.closest("[popover]");
  if (pop && pop.matches(":popover-open")) pop.hidePopover();
}

function place(pop) {
  const opener = [...document.querySelectorAll(`[popovertarget="${pop.id}"]`)]
    .find((button) => button.getClientRects().length);
  if (!opener) return;
  const at = opener.getBoundingClientRect();
  const edge = 8;
  const gap = 4;
  const width = pop.offsetWidth;
  const height = pop.offsetHeight;
  let top = at.bottom + gap;
  if (height && top + height > innerHeight - edge && at.top - gap - height > edge) {
    top = at.top - gap - height;
  }
  const left = Math.min(at.left, innerWidth - width - edge);
  pop.style.top = `${Math.max(edge, top)}px`;
  pop.style.left = `${Math.max(edge, left)}px`;
}

document.addEventListener("toggle", (event) => {
  if (event.target.classList?.contains("pop") && event.newState === "open") place(event.target);
}, true);

document.addEventListener("htmx:afterSettle", (event) => {
  if (event.detail.target?.classList?.contains("pop")) place(event.detail.target);
});

document.addEventListener("scroll", (event) => {
  if (event.target.closest?.(".pop")) return;
  document.querySelectorAll(".pop:popover-open").forEach(place);
}, true);

// A row's date or date-and-time: its words open the browser's own picker.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-picker]");
  if (!button) return;
  const input = button.parentElement.querySelector(".fval__native");
  if (!input) return;
  try {
    input.showPicker();
  } catch {
    input.focus();
  }
});

// A refused edit (400 for a value that can't be stored, 403 for one the viewer may not make,
// 413 for a file past the upload cap, each with a short plain-text reason) says why in a toast, and an input goes back to what it
// held, since nothing was saved.

function toast(message) {
  const note = document.getElementById("toast");
  if (!note) return;
  note.textContent = message;
  try {
    if (note.matches(":popover-open")) note.hidePopover();
    note.showPopover();  // again, so it sits above an open dialog
  } catch {
    // No popover support: the toast still shows, under any dialog.
  }
  requestAnimationFrame(() => note.classList.add("is-shown"));
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    note.classList.remove("is-shown");
    setTimeout(() => { if (note.matches(":popover-open")) note.hidePopover(); }, 260);
  }, 3200);
}

document.addEventListener("htmx:responseError", (event) => {
  const xhr = event.detail.xhr;
  if (xhr.status !== 400 && xhr.status !== 403 && xhr.status !== 413) return;
  const type = xhr.getResponseHeader("content-type") || "";
  if (type.startsWith("text/plain") && xhr.responseText && xhr.responseText.length < 240) {
    toast(xhr.responseText);
  }
  const element = event.detail.elt;
  if (element && element.matches("input")) element.value = element.defaultValue;
  entered = null;
});

// Where we are: the sidebar's highlight and the open row follow each swap. ----------------

function markCurrent() {
  const view = document.querySelector("#view [data-nav-here]");
  const here = view ? view.dataset.navHere : location.pathname;
  document.querySelectorAll(".sidebar [data-nav]").forEach((link) => {
    if (link.dataset.nav === here) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  // Beside a project the mark's capstone takes its colour (B17); coral elsewhere. The top
  // bar's mark (B18) follows the sidebar's.
  const project = document.querySelector("#view .project");
  const tint = project && [...project.classList].find((name) => name.startsWith("c-"));
  for (const [selector, base] of [[".sidebar .sidebar__brand", "sidebar__brand"], [".topbar__menu", "topbar__menu"]]) {
    const mark = document.querySelector(selector);
    if (mark) mark.className = `${base}${tint ? ` ${tint}` : ""}`;
  }
  nameView();
  const open = document.querySelector("#pane [data-task-id]");
  document.querySelectorAll(".task-row, .task-card, .graph__node").forEach((row) => {
    row.classList.toggle("is-open", Boolean(open) && row.dataset.taskId === open.dataset.taskId);
  });
}

document.addEventListener("htmx:afterSettle", markCurrent);

// A comment's link (/t/<task>#comment-<id>, from the search palette or loaded directly) marks
// that comment while the pane shows its task, through redraws of its comments, until the URL
// moves on. htmx (or the browser, on a load) scrolls it into view. Not `:target`, which
// pushState never updates. A comment deleted since is simply not there: nothing is marked.
function markComment() {
  const task = location.pathname.match(/^\/t\/(\d+)$/)?.[1];
  const shown = document.querySelector("#pane [data-task-id]")?.dataset.taskId;
  const id = task && task === shown && location.hash.startsWith("#comment-") ? location.hash.slice(1) : null;
  document.querySelectorAll(".comment").forEach((comment) => {
    comment.classList.toggle("comment--target", comment.id === id);
  });
}

document.addEventListener("htmx:afterSettle", markComment);

// What each region of <main> shows: the view its list's own URL (`data-list-url`, "show
// completed" and all), the pane its task's. Every request says both as it is sent
// (`Cairn-List`, `Cairn-Pane`), so a change's answer redraws them (routes/tasks.py → redraw)
// and names them back; closing the pane returns to the list.
const shows = {
  view: () => document.querySelector("#view [data-list-url]")?.dataset.listUrl ?? "",
  pane: () => {
    const task = document.querySelector("#pane .detail[data-task-id]")?.dataset.taskId;
    return task ? `/t/${task}` : "";
  },
};

document.addEventListener("htmx:configRequest", (event) => {
  const button = event.detail.elt;
  event.detail.headers["Cairn-List"] = shows.view();
  event.detail.headers["Cairn-Pane"] = shows.pane();
  if (!shows.view() || !button.matches?.("[data-close-pane]")) return;
  event.detail.path = shows.view();
  button.setAttribute("hx-push-url", shows.view());
});

// Changes take turns: each is sent once the one before has its answer, so they land in the
// order made (a fold, then a redraw that has it). A read (opening or closing the pane, moving
// to another view) never waits behind them, and the latest wins (`reading`). A question
// (`hx-confirm`) is asked first.
const turns = [];
let turn = null;

function nextTurn() {
  turn = null;
  while (!turn && turns.length) {
    turns.shift()();
  }
}

document.addEventListener("htmx:confirm", (event) => {
  const { verb, question, elt, issueRequest } = event.detail;
  const read = verb.toLowerCase() === "get";
  if (read && !question) return;
  event.preventDefault();
  const send = read ? () => issueRequest(true) : () => {
    turns.push(() => {
      turn = true;  // the change's own beforeRequest takes it, synchronously, if it goes out
      issueRequest(true)?.catch(() => {});  // a dropped request's re-issued promise doesn't reject unhandled
      if (turn === true) turn = null;
    });
    if (!turn) nextTurn();
  };
  if (question) ask(question, elt, send);
  else send();
});

// The turn ends when the answer has been handled, whatever it was (the xhr's own `loadend`:
// htmx's events on a control that has left the page reach no listener here).
document.addEventListener("htmx:beforeRequest", (event) => {
  if (turn !== true) return;
  turn = event.detail.xhr;
  turn.addEventListener("loadend", nextTurn);
});

// A read of <main>'s regions draws the pane and the address with it (a view's answer carries
// the pane out of band), so a newer one supersedes one still on its way: that one's answer is
// dropped, and the last asked for shows. Dropped, not aborted: htmx logs an abort as an error.
const regionRead = ({ target, requestConfig }) =>
  requestConfig.verb === "get" && target?.matches?.("#main, #view, #pane");
let reading = null;
document.addEventListener("htmx:beforeRequest", (event) => {
  if (regionRead(event.detail)) reading = event.detail.xhr;
});
document.addEventListener("htmx:beforeOnLoad", (event) => {
  if (regionRead(event.detail) && event.detail.xhr !== reading) event.preventDefault();
});

// A redraw is morphed into <main>, which keeps focus, caret, scroll, the pane and a drag. It
// never undoes what the person holds and hasn't sent: a field, box or choice changed from what
// was drawn (`held`, the page's value kept until one drawn agrees with it), a column's width
// the page set (`keepWidths`), a section opened or closed (`<details>`), an open menu where it
// was placed, and what a control in use loads for itself (`inUse`: an open picker's choices, a
// typed search's). That stays as shown, and once the redraw has settled the control asks
// again by its own trigger (`again`), as opening or typing does, so a newer ask wins as it
// would over any other (the search's `hx-sync`). What is in use is read after the answer's
// own handlers (`land`): a pick has cleared its search by then, so the search is drawn empty
// and asks for nothing. A form the page now draws as something else (the notes editor, read
// back as notes) stays while it holds something, and is not drawn twice. A menu drawn with the
// page (the view's, a column's) closes on its choice, as a single select's picker does, and is
// redrawn like the rest.
const held = (node) => {
  if (!node?.matches?.("input, textarea, select")) return false;
  if (node.matches("select")) return [...node.options].some((o) => o.selected !== o.defaultSelected);
  if (["checkbox", "radio"].includes(node.type)) return node.checked !== node.defaultChecked;
  return node.value !== node.defaultValue;
};
const holds = (node) => node?.matches?.("form") && [...node.elements].some(held);
const agrees = (old, drawn) =>
  (["checkbox", "radio"].includes(old.type) ? old.checked === drawn.checked : old.value === drawn.value);
const inUse = (node) => node.matches(":popover-open") || held(node);
const loadsInto = (node) => {
  const target = node.getAttribute("hx-target");
  return target && target !== "this" ? document.querySelector(target) : node;
};
const askAgain = (node) => node.isConnected && htmx.trigger(node, "again");
let asking = new Map();  // while a redraw merges: what each control in use loads into → the control

Idiomorph.defaults.callbacks.beforeAttributeUpdated = (name, node) =>
  !((name === "open" && node.matches("details")) || (name === "style" && node.matches(":popover-open")));
Idiomorph.defaults.callbacks.beforeNodeMorphed = (old, drawn) => {
  if (asking.has(old)) return false;
  if (old.matches?.(".list:not(.list--mine)")) keepWidths(drawn);
  return !held(old) || agrees(old, drawn);
};
Idiomorph.defaults.callbacks.beforeNodeRemoved = (old) => !holds(old);
Idiomorph.defaults.callbacks.beforeNodeAdded = (node) => !(node.id && holds(document.getElementById(node.id)));

document.addEventListener("htmx:beforeRequest", (event) => {
  if (event.detail.elt.closest?.(".pop--menu")) closePopover(event.detail.elt);
});

// What only the page knows is put back after a redraw: the keyboard's selection, the pane's
// width on its handle, My Tasks' folds (kept in the browser) and a title saved with Enter.
// A redraw lands only in a region that still shows what the change was sent from: a region
// that has moved on since (the person opened another task, went to another list) keeps what
// it shows, and the other is redrawn alone. It lands here, at once, not by htmx's own swap,
// which can't find <main> from a control that has left the page since. One that arrives
// mid-drag waits for the drop (`dropped`). An open dialog whose change this answers (a field
// added) is done; one opened while another change was on its way stays open. It lands once the
// answer's own handlers have run (a pick's clear, a form's reset), in the microtask after them,
// so what the person holds is read as they left it.
let entered = null;
let kept = null;
let heldRedraw = null;
let landed = 0;  // redraws put so far: a held one never lands over a newer one

function land(xhr, html, from) {
  queueMicrotask(() => {
    const dialog = document.getElementById("dialog");
    if (dialog?.contains(from)) dialog.close();
    const named = { view: xhr.getResponseHeader("Cairn-List"), pane: xhr.getResponseHeader("Cairn-Pane") };
    const target = xhr.getResponseHeader("HX-Retarget").slice(1);
    const parts = target === "main" ? ["view", "pane"] : [target];
    const still = parts.filter((part) => named[part] === shows[part]());
    if (still.length === parts.length) put({ target, html });
    else if (still.length) {
      const drawn = new DOMParser().parseFromString(html, "text/html");
      put({ target: still[0], html: drawn.getElementById(still[0]).innerHTML });
    }
  });
}

function put(redraw, dropped = false) {
  if (dragging() && !dropped) {
    heldRedraw = redraw;
    return;
  }
  keep();
  const using = [...document.getElementById(redraw.target).querySelectorAll("[hx-get]")].filter(inUse);
  asking = new Map(using.map((node) => [loadsInto(node), node]));
  const how = { swapStyle: "morph:innerHTML", settleDelay: htmx.config.defaultSettleDelay };
  const settled = () => using.forEach(askAgain);
  const shown = graphLeft();
  htmx.swap(`#${redraw.target}`, redraw.html, how, { contextElement: document.body, afterSettleCallback: settled });
  graphLeft(shown);
  pinNames(document.getElementById("graph"));
  asking = new Map();
  landed += 1;
}

const redrawn = (xhr) => xhr.status === 200 && xhr.getResponseHeader("Cairn-Pane") !== null;

document.addEventListener("htmx:beforeSwap", (event) => {
  if (!redrawn(event.detail.xhr)) return;
  event.detail.shouldSwap = false;
  land(event.detail.xhr, event.detail.serverResponse, event.detail.elt);
});

// A control can leave the page while its change is on its way (the person went elsewhere).
// htmx's events on it reach nothing here, so it carries its own listener: a redraw lands as
// any does, and any other answer is dropped.
const stillHere = (event) => {
  if (event.target.isConnected) return;
  event.preventDefault();
  if (redrawn(event.detail.xhr)) land(event.detail.xhr, event.detail.xhr.responseText, event.target);
};
document.addEventListener("htmx:beforeRequest", (event) => {
  event.detail.elt.addEventListener("htmx:beforeOnLoad", stillHere);
});

function keep() {
  kept = {
    selected: document.querySelector("#view .task-row.is-selected")?.id,
    folded: [...document.querySelectorAll("#view .mine__group.is-folded")].map((box) => box.id),
  };
}

document.addEventListener("htmx:afterSettle", () => {
  if (!kept) return;
  const { selected, folded } = kept;
  kept = null;
  document.getElementById(selected)?.classList.add("is-selected");
  describeHandle();
  folded.forEach((id) => { const box = document.getElementById(id); if (box) fold(box, true); });
  if (entered?.isConnected) {
    entered.focus({ preventScroll: true });
    entered.scrollIntoView({ block: "nearest" });
  }
  entered = null;
});

// The mark's motion (B17) ----------------------------------------------------------------

// Play settle again on a mark: the capstone drops onto the stack.
function settle(mark) {
  if (!mark) return;
  mark.classList.remove("cairn--settle");
  mark.getBoundingClientRect();  // restart the animation
  mark.classList.add("cairn--settle");
}

// Completing a task settles a stone on the sidebar's cairn.
document.addEventListener("htmx:afterRequest", (event) => {
  const config = event.detail.requestConfig;
  if (!event.detail.successful || !config || !/\/complete$/.test(config.path)) return;
  if (String(config.parameters?.done) !== "1") return;
  settle(document.querySelector(".sidebar__brand .cairn"));
});

// Loading: <html> carries .is-loading while any request is out; the stack shows only after
// ~300 ms (a CSS delay), so quick answers never flash it. An element with its own indicator
// (hx-indicator: Back up now) shows that one instead.
const out = new WeakSet();
let waiting = 0;

document.addEventListener("htmx:beforeRequest", (event) => {
  if (event.detail.elt.closest?.("[hx-indicator]")) return;
  out.add(event.detail.xhr);
  waiting += 1;
  document.documentElement.classList.add("is-loading");
});

document.addEventListener("htmx:afterRequest", (event) => {
  if (!out.has(event.detail.xhr)) return;
  out.delete(event.detail.xhr);
  waiting = Math.max(0, waiting - 1);
  if (!waiting) document.documentElement.classList.remove("is-loading");
});

// Sections and lanes fold away. The server keeps each person's folds (POST /p/<id>/view/fold)
// and draws them on every load, on any device; the browser kept them once, and forgets that.

try {
  localStorage.removeItem("cairn:folded");
} catch {
  // Storage can be refused (a private window); there is nothing to forget then.
}

function fold(box, closed) {
  box.classList.toggle("is-folded", closed);
  const toggle = box.querySelector("[data-collapse]");
  if (toggle) toggle.setAttribute("aria-expanded", String(!closed));
}

// A fold is a change, so it takes its turn with the others: quick taps land in order, and a
// redraw drawn after one has the fold.
function saveFold(box, closed) {
  const project = box.closest("[data-project-id]")?.dataset.projectId;
  if (!project) return;
  const section = box.closest(".section");
  const values = { section: section.dataset.sectionId || "", folded: closed ? "1" : "0" };
  if (box.matches(".lane")) values.lane = box.dataset.fold;
  htmx.ajax("POST", `/p/${project}/view/fold`, { source: section, swap: "none", values })
    .catch(() => {});  // the page stays as tapped; the next load shows what was kept
}

document.addEventListener("click", (event) => {
  const toggle = event.target.closest("[data-collapse]");
  if (!toggle) return;
  const box = toggle.closest(".lane, .section");
  const closed = !box.classList.contains("is-folded");
  fold(box, closed);
  saveFold(box, closed);
});

// Open whatever is folded around an element (its lane, then its section), and keep it so.
function unfoldAround(element) {
  for (const box of [element.closest(".lane.is-folded"), element.closest(".section.is-folded")]) {
    if (!box) continue;
    fold(box, false);
    saveFold(box, false);
  }
}

// Drag to reorder: rows within and between sections, a board's cards within and between its
// columns, and sections themselves. A drop posts the item's new neighbours; the server puts
// it at their midpoint.

function neighbours(item, key) {
  const above = item.previousElementSibling;
  const below = item.nextElementSibling;
  return {
    above: (above && above.dataset[key]) || "",
    below: (below && below.dataset[key]) || "",
  };
}

// A drop takes the redraw held through its drag (`put`), so the page always ends as a reload
// draws it. Put back where it was, nothing is sent and the held redraw lands now. A move sent
// answers with the page, newer than the held one. A move refused (a 403 from a page drawn
// before the right was taken away) or failed puts the item back where it was picked up
// (`putBack`: a list's item goes back to its place in the list; a graph's node brings its
// own), and then the held redraw lands after all, unless a newer one has landed since.
const backInList = ({ item, from, oldIndex }) => () => {
  const others = [...from.children].filter((node) => node !== item);
  from.insertBefore(item, others[oldIndex] || null);
};

function dropped(event, url, values, putBack = backInList(event)) {
  const held = heldRedraw;
  heldRedraw = null;
  if (event.from === event.to && event.oldIndex === event.newIndex) {
    if (held) put(held, true);
    return;
  }
  const { to } = event;
  const since = landed;
  const answered = (answer) => {
    if (answer.detail.elt !== to) return;
    to.removeEventListener("htmx:afterRequest", answered);
    if (answer.detail.successful) return;
    putBack();
    if (held && landed === since) put(held);
  };
  to.addEventListener("htmx:afterRequest", answered);
  // The list is the source: the request carries its CSRF header and pushes no URL; the answer
  // is the page, redrawn with the row where it landed (in its lane, when grouped).
  htmx.ajax("POST", url, { source: to, swap: "none", values });
}

// A grouped list's rows drag only among lanes of one value: each lane's Sortable group is
// named by its value (`data-lane`), and Sortable joins only lists of one name. A grouped
// section with no tasks has no lanes, so its rows take any task's row; the list then redraws,
// to put the row in its lane. A board's columns are one group, and take a card only where
// they name a drop (`data-drop-path`).
function taskGroup(rows) {
  if (rows.hasAttribute("data-lane-any")) {
    return { name: "tasks:any", put: (to, from) => String(from.options.group.name).startsWith("tasks:") };
  }
  if (rows.dataset.lane) return `tasks:${rows.dataset.lane}`;
  // A board's column with nowhere to post a drop (a value no task can be given now) takes none.
  return rows.hasAttribute("data-drop-path") ? "tasks" : { name: "tasks", put: false };
}

const DRAG = {
  animation: 180,
  easing: "cubic-bezier(0.34, 1.36, 0.64, 1)",
  ghostClass: "is-ghost",
  chosenClass: "is-chosen",
  dragClass: "is-dragging",
};

// A redraw keeps the lists' nodes (it is morphed in), so each list's Sortable is made again
// from what was drawn: none where the viewer can't drag, its lane's rules while grouped. A
// list of tasks names where a drop on it posts and what it sends (`data-drop-path`,
// `data-drop-values`), the list's rows and the board's columns alike; one that keeps no order
// of its own (`data-no-reorder`, a sorted board's column) takes a drop from another but doesn't
// reorder, and sends no neighbours.
function sortables(root) {
  root.querySelectorAll(".rows, .board__cards, .sections").forEach((list) => Sortable.get(list)?.destroy());
  root.querySelectorAll("[data-sortable-tasks]").forEach((list) => {
    Sortable.create(list, {
      ...DRAG,
      group: taskGroup(list),
      sort: !list.hasAttribute("data-no-reorder"),
      handle: ".task-row__grip, .task-card__grip",
      onEnd: (event) => {
        const to = event.to;
        const values = JSON.parse(to.dataset.dropValues);
        if (!to.hasAttribute("data-no-reorder")) Object.assign(values, neighbours(event.item, "taskId"));
        dropped(event, `/t/${event.item.dataset.taskId}${to.dataset.dropPath}`, values);
      },
    });
  });
  root.querySelectorAll("[data-sortable-sections]").forEach((list) => {
    Sortable.create(list, {
      ...DRAG,
      handle: ".section__grip",
      draggable: ".section",
      onEnd: (event) => {
        dropped(event, `/s/${event.item.dataset.sectionId}/move`, neighbours(event.item, "sectionId"));
      },
    });
  });
}

// A project's graph (projects/graph.html) ------------------------------------------------------
// The server draws every position; the page keeps only where the canvas is scrolled. It opens
// on today (`data-today-x`), once per canvas: a redraw keeps the box, and with it the scroll.
// A redraw can move the first day or change the scale, so the day at the canvas's left edge is
// kept across it, not the pixel: `graphLeft()` reads it, in days from the epoch, and
// `graphLeft(day)` scrolls the new drawing back to it.
const DAY_MS = 86400000;

function graphScale(svg) {
  return { x0: Number(svg.dataset.x0), ppd: Number(svg.dataset.ppd), day0: Date.parse(svg.dataset.day0) / DAY_MS };
}

function graphLeft(day) {
  const box = document.getElementById("graph");
  const svg = box?.querySelector("svg");
  if (!svg) return undefined;
  const { x0, ppd, day0 } = graphScale(svg);
  const left = box.getBoundingClientRect().left - svg.getBoundingClientRect().left;
  if (day === undefined) return day0 + (left - x0) / ppd;
  box.scrollLeft += x0 + (day - day0) * ppd - left;
  return day;
}

// The graph opens at its left edge, tray and lane names in view, when today is in view there,
// and otherwise with today a third of the way in. "In view" is the canvas's visible width: the
// box less its padding, and less the pane where the pane lies over it. Lane names ride along
// as it scrolls sideways (`--graph-left`, cairn.css), so a long plan keeps them in view; a
// redraw's markup carries no style, so `put` and each load put them back where the scroll is.
const GRAPH_TODAY_ROOM = 8;  // today counts as in view this far inside the visible width

function pinNames(box) {
  box?.style.setProperty("--graph-left", `${box.scrollLeft}px`);
}

function graphSeen(box) {
  const style = getComputedStyle(box);
  const frame = box.getBoundingClientRect();
  const pane = document.getElementById("pane");
  const over = pane?.childElementCount ? pane.getBoundingClientRect() : null;
  const under = over && over.width && over.left < frame.right;
  const right = under ? over.left : frame.right - (box.offsetWidth - box.clientWidth);
  return right - frame.left - parseFloat(style.paddingLeft) - (under ? 0 : parseFloat(style.paddingRight));
}

function graphs(root) {
  const box = root.id === "graph" ? root : root.querySelector("#graph");
  if (!box) return;
  if (!box.shownToday) {
    box.shownToday = true;
    const today = Number(box.dataset.todayX);
    const seen = graphSeen(box);
    box.scrollLeft = today + GRAPH_TODAY_ROOM <= seen ? 0 : today - seen / 3;
    box.addEventListener("scroll", () => pinNames(box), { passive: true });
  }
  pinNames(box);
}

// Drag a node to another day. A mouse or a pen drags; a finger scrolls the graph, which sets no
// `touch-action`. A press that moves less than a day's width (and never less than 4 px) is a
// click, at every scale; past it the node moves by whole days, and the glyph picks the day, not
// the pointer: the day under the glyph's centre (`data-cx`) moved by the pointer's travel, so a
// node grabbed anywhere keeps its own day until the pointer has gone a day. Left of the axis's
// first day is the tray, its lane's (`.graph__tray`, which names what a drop there sends: no
// date); a node dropped there loses its date, and one dragged out of it takes the day it lands
// on. A label above the node names the date it would take. The drop is the list's (`dropped`),
// its target the canvas or the tray and its "index" the day (the tray's `null`): it posts to
// the task as the pane's date field does, sends nothing where the node already was, and puts
// the node back if refused. Escape puts it back too; the click a drag ends with is
// swallowed, so only a still click opens the pane. While a node is dragged, redraws wait for
// the drop (`dragging`), as they do for the list's. A node's arrows lift while it is hovered,
// focused or dragged.
const GRAPH_DRAG_PX = 4;  // the least a press moves to drag, where a day is narrower
let pointerDrag = null;
let clickSwallowed = false;
const dragging = () => Boolean(Sortable.dragged || (pointerDrag?.moved && !pointerDrag.done));

const isoDay = (day) => new Date(day * DAY_MS).toISOString().slice(0, 10);
const shownDay = (day) => new Date(day * DAY_MS).toLocaleDateString(undefined,
  { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });

function lightArrows(node, on) {
  const id = node.dataset.taskId;
  node.ownerSVGElement?.querySelectorAll(`.graph__arrow[data-from="${id}"], .graph__arrow[data-to="${id}"]`)
    .forEach((arrow) => arrow.classList.toggle("is-lit", on));
}

for (const [into, out] of [["pointerover", "pointerout"], ["focusin", "focusout"]]) {
  document.addEventListener(into, (event) => {
    const node = event.target.closest?.(".graph__node");
    if (node && !node.contains(event.relatedTarget)) lightArrows(node, true);
  });
  document.addEventListener(out, (event) => {
    const node = event.target.closest?.(".graph__node");
    if (node && !node.contains(event.relatedTarget) && pointerDrag?.node !== node) lightArrows(node, false);
  });
}

// The drag ends: dropped (`send`) or put back where it was picked up.
function graphDropped(drag, send) {
  drag.done = true;
  drag.label.remove();
  drag.node.classList.remove("is-dragging");
  lightArrows(drag.node, drag.node.matches(":hover, :focus-within"));
  const putBack = () => drag.node.setAttribute("transform", drag.at);
  if (!send || drag.day === drag.from) putBack();
  const { node, svg, from, day } = drag;
  const lane = node.closest(".graph__nodes").dataset.lane;
  const to = day === null ? svg.querySelector(`#band-${CSS.escape(lane)} .graph__tray`) : svg;
  const event = { item: node, from: to, to, oldIndex: from, newIndex: send ? day : from };
  const values = { ...JSON.parse(to.dataset.dropValues || "{}"), ...(day === null ? {} : { due_date: isoDay(day) }) };
  dropped(event, `/t/${node.dataset.taskId}${to.dataset.dropPath}`, values, putBack);
}

// The day a node's glyph would land on, `dx` from where it was picked up; `null` in the tray.
function graphDay(drag, dx) {
  const { x0, ppd, day0 } = drag.scale;
  const at = drag.cx + dx;
  if (at < x0) return null;
  return Math.min(day0 + Math.floor((at - x0) / ppd), day0 + Number(drag.svg.dataset.days) - 1);
}

document.addEventListener("pointerdown", (event) => {
  const node = event.target.closest?.(".graph__node[data-drag]");
  if (!node || event.button !== 0 || !["mouse", "pen"].includes(event.pointerType)) return;
  const svg = node.ownerSVGElement;
  const at = node.getAttribute("transform");
  const [, x, y] = at.match(/translate\(([-\d.]+) ([-\d.]+)\)/);
  const scale = graphScale(svg);
  const cx = Number(node.dataset.cx);
  pointerDrag = {
    node, svg, scale, cx, at, x: Number(x), y, pointer: event.pointerId,
    startX: event.clientX, startY: event.clientY, moved: false, done: false,
  };
  pointerDrag.from = pointerDrag.day = graphDay(pointerDrag, 0);
});

document.addEventListener("pointermove", (event) => {
  const drag = pointerDrag;
  if (!drag || drag.done || event.pointerId !== drag.pointer) return;
  const dx = event.clientX - drag.startX;
  if (!drag.moved) {
    const still = Math.max(GRAPH_DRAG_PX, drag.scale.ppd);
    if (Math.hypot(dx, event.clientY - drag.startY) < still) return;
    drag.moved = true;
    drag.node.setPointerCapture(drag.pointer);
    drag.node.classList.add("is-dragging");
    lightArrows(drag.node, true);
    drag.label = document.createElementNS("http://www.w3.org/2000/svg", "text");
    drag.label.setAttribute("class", "graph__when");
    drag.label.setAttribute("y", "-2");
    drag.node.append(drag.label);
  }
  event.preventDefault();
  const { x0, ppd, day0 } = drag.scale;
  const day = graphDay(drag, dx);
  drag.day = day;
  // In the tray the node follows the pointer; on the axis its glyph sits on its day's centre.
  const x = day === null ? Math.max(0, drag.x + dx) : x0 + (day - day0 + 0.5) * ppd - (drag.cx - drag.x);
  drag.node.setAttribute("transform", `translate(${x.toFixed(1)} ${drag.y})`);
  drag.label.textContent = day === drag.from ? "" : day === null ? "No due date" : shownDay(day);
});

function graphLetGo(event, send) {
  const drag = pointerDrag;
  if (!drag || event.pointerId !== drag.pointer) return;
  pointerDrag = null;
  if (!drag.moved) return;
  clickSwallowed = true;
  setTimeout(() => { clickSwallowed = false; }, 0);
  if (!drag.done) graphDropped(drag, send);
}

document.addEventListener("pointerup", (event) => graphLetGo(event, true));
document.addEventListener("pointercancel", (event) => graphLetGo(event, false));

document.addEventListener("click", (event) => {
  if (!clickSwallowed) return;
  clickSwallowed = false;
  event.preventDefault();
  event.stopPropagation();
}, true);

document.addEventListener("keydown", (event) => {
  const drag = pointerDrag;
  if (event.key !== "Escape" || !drag?.moved || drag.done) return;
  event.preventDefault();
  event.stopPropagation();
  graphDropped(drag, false);
}, true);

// htmx.onLoad runs for the first page and for every piece htmx swaps in.
htmx.onLoad((root) => {
  if (!root.querySelectorAll) return;
  sortables(root);
  graphs(root);
  markCurrent();
  markComment();
});

// Phones and tablets (B18) -----------------------------------------------------------------

// The top bar names the view after the page title (htmx sets it on each swap), less the
// site's name every title ends with (the Apple web-app title carries it), and a task sheet's
// back control names the list it returns to.
function nameView() {
  const name = document.getElementById("topbar-title");
  if (!name) return;
  const site = ` · ${document.querySelector('meta[name="apple-mobile-web-app-title"]')?.content}`;
  const title = document.title;
  name.textContent = title.endsWith(site) ? title.slice(0, -site.length) : title;
  const back = document.querySelector("#pane .detail__back-label");
  if (back) back.textContent = name.textContent;
}

// The drawer: below ~1100 px the sidebar slides over the page from the top bar's mark. It
// closes on the scrim, its close button, Esc, a swipe to the left, or on going anywhere;
// while open, the page behind is inert and Tab stays inside it.

const DRAWER = "drawer-open";
const drawerOpen = () => document.documentElement.classList.contains(DRAWER);
const behindDrawer = () => document.querySelectorAll(".app > .main, .app > .topbar");

function openDrawer() {
  const sidebar = document.getElementById("sidebar");
  if (!sidebar || drawerOpen()) return;
  document.documentElement.classList.add(DRAWER);
  behindDrawer().forEach((element) => { element.inert = true; });
  document.querySelector("[data-open-drawer]")?.setAttribute("aria-expanded", "true");
  const here = sidebar.querySelector("[aria-current=page]") || sidebar.querySelector("a[href]");
  here?.focus({ preventScroll: true });
}

function closeDrawer({ refocus = true } = {}) {
  behindDrawer().forEach((element) => { element.inert = false; });
  if (!drawerOpen()) return;
  document.documentElement.classList.remove(DRAWER);
  const opener = document.querySelector("[data-open-drawer]");
  opener?.setAttribute("aria-expanded", "false");
  if (refocus) opener?.focus({ preventScroll: true });
}

document.addEventListener("click", (event) => {
  if (event.target.closest("[data-open-drawer]")) openDrawer();
  else if (event.target.closest("[data-close-drawer]")) closeDrawer();
  // Going somewhere from the drawer closes it first, so the page it leaves isn't inert.
  else if (drawerOpen() && event.target.closest("#sidebar a[href], #sidebar [hx-get]")) {
    closeDrawer({ refocus: false });
  }
}, true);

document.addEventListener("keydown", (event) => {
  if (!drawerOpen()) return;
  if (event.key === "Escape") {
    event.preventDefault();
    event.stopImmediatePropagation();
    closeDrawer();
    return;
  }
  if (event.key !== "Tab") return;
  const items = [...document.querySelectorAll("#sidebar a[href], #sidebar button:not([disabled])")]
    .filter((item) => item.getClientRects().length);
  if (!items.length) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (document.activeElement === last || !items.includes(document.activeElement))) {
    event.preventDefault();
    first.focus();
  }
}, true);

// A swipe to the left closes the drawer; it follows the finger until let go.
let swipe = null;
document.addEventListener("touchstart", (event) => {
  const sidebar = event.target.closest?.("#sidebar");
  if (!sidebar || !drawerOpen() || event.touches.length !== 1) return;
  swipe = { sidebar, x: event.touches[0].clientX, y: event.touches[0].clientY, dx: 0, sideways: null };
}, { passive: true });

document.addEventListener("touchmove", (event) => {
  if (!swipe) return;
  const dx = event.touches[0].clientX - swipe.x;
  const dy = event.touches[0].clientY - swipe.y;
  if (swipe.sideways === null && Math.abs(dx) + Math.abs(dy) > 8) swipe.sideways = Math.abs(dx) > Math.abs(dy);
  if (!swipe.sideways) return;
  swipe.dx = Math.min(0, dx);
  swipe.sidebar.classList.add("is-dragging");
  swipe.sidebar.style.transform = `translateX(${swipe.dx}px)`;
}, { passive: true });

function endSwipe() {
  if (!swipe) return;
  const { sidebar, dx } = swipe;
  swipe = null;
  sidebar.classList.remove("is-dragging");
  sidebar.style.transform = "";
  if (dx < -56) closeDrawer({ refocus: false });
}
document.addEventListener("touchend", endSwipe);
document.addEventListener("touchcancel", endSwipe);

// Wider than the drawer's range, or back through history: never leave the page inert.
matchMedia("(min-width: 1100px)").addEventListener("change", (event) => {
  if (event.matches) closeDrawer({ refocus: false });
});
document.addEventListener("htmx:historyRestore", () => {
  closeDrawer({ refocus: false });
  nameView();
});

// Quick-add: the round button on a phone focuses the first add-task row the list shows,
// opening its lane and its section if they were folded (and keeping them open), and the
// keyboard comes up there. In a grouped list that row is a lane's, whose header just above
// names the value it will set.
document.addEventListener("click", (event) => {
  if (!event.target.closest("[data-quick-add]")) return;
  const inputs = [...document.querySelectorAll(`#view ${ADD_ROW} input[name=title]`)];
  const input = inputs.find((each) => each.getClientRects().length) || inputs[0];
  if (!input) return;
  unfoldAround(input);
  input.focus({ preventScroll: true });
  input.scrollIntoView({ block: "center", behavior: "smooth" });
});

// The on-screen keyboard: --keyboard is how much of the page it covers (where the browser
// shrinks only the visual viewport, as iOS does), so sheets and the list leave room for it;
// and a field it would hide scrolls into view.
const viewport = window.visualViewport;
function measureKeyboard() {
  const covered = viewport.scale > 1.01 ? 0
    : document.documentElement.clientHeight - viewport.height - viewport.offsetTop;
  document.documentElement.style.setProperty("--keyboard", `${Math.max(0, Math.round(covered))}px`);
}
if (viewport) {
  viewport.addEventListener("resize", measureKeyboard);
  viewport.addEventListener("scroll", measureKeyboard);
}

document.addEventListener("focusin", (event) => {
  const field = event.target;
  if (!viewport || !field.matches?.("input, textarea, select, [contenteditable]")) return;
  setTimeout(() => {
    if (document.activeElement !== field) return;
    const box = field.getBoundingClientRect();
    const top = viewport.offsetTop;
    const bottom = top + viewport.height;
    if (box.bottom > bottom - 8 || box.top < top) field.scrollIntoView({ block: "center", behavior: "smooth" });
  }, 350);
});

// Attachments (B22) ------------------------------------------------------------------------

// A file past the cap is refused here, before a byte is sent (the server refuses it too).
function tooBig(input, file) {
  const max = Number(input.dataset.maxUpload || 0);
  if (!max || file.size <= max) return false;
  toast(`Files stop at ${Math.floor(max / 1048576)} MB.`);
  input.value = "";
  return true;
}

document.addEventListener("htmx:beforeRequest", (event) => {
  const form = event.detail.elt;
  if (!form.matches?.(".att-upload")) return;
  const input = form.querySelector("input[type=file]");
  const file = input?.files?.[0];
  if (!file || tooBig(input, file)) {
    event.preventDefault();
    return;
  }
  form.closest(".attachments")?.classList.add("is-uploading");
});

// On a wide screen a file dropped on the pane (or on a project's attachments sheet) uploads
// it, one request per file, through the list's own Attach file form.
const wideScreen = matchMedia("(min-width: 1100px)");

function dropZone(target) {
  if (!wideScreen.matches) return null;
  const host = target?.closest?.("#pane, #dialog");
  return host?.querySelector("[data-drop-upload]") || null;
}

function carriesFiles(event) {
  return [...(event.dataTransfer?.types || [])].includes("Files");
}

let dropLeft = null;
function markDrop(zone) {
  clearTimeout(dropLeft);
  document.querySelectorAll(".attachments.is-drop-target").forEach((other) => {
    if (other !== zone) other.classList.remove("is-drop-target");
  });
  zone?.classList.add("is-drop-target");
}

document.addEventListener("dragover", (event) => {
  if (!carriesFiles(event)) return;
  const zone = dropZone(event.target);
  if (!zone) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = "copy";
  markDrop(zone);
});

document.addEventListener("dragleave", () => {
  clearTimeout(dropLeft);
  dropLeft = setTimeout(() => markDrop(null), 80);
});

function uploadOne(selector, file) {
  return new Promise((done) => {
    const form = document.querySelector(selector);
    const input = form?.querySelector("input[type=file]");
    if (!input || tooBig(input, file)) return done();
    const carrier = new DataTransfer();
    carrier.items.add(file);
    input.files = carrier.files;
    const finished = (event) => {
      if (event.detail.elt !== form) return;
      document.removeEventListener("htmx:afterRequest", finished);
      setTimeout(done, 0);  // after the swap
    };
    document.addEventListener("htmx:afterRequest", finished);
    htmx.trigger(form, "change");
  });
}

document.addEventListener("drop", async (event) => {
  if (!carriesFiles(event)) return;
  const zone = dropZone(event.target);
  markDrop(null);
  if (!zone) return;
  event.preventDefault();
  const selector = zone.dataset.dropUpload;
  for (const file of event.dataTransfer.files) await uploadOne(selector, file);
});

// The pane's width (B21): its left edge drags it, from 360 px up to 70% of the view, over
// which it lies (the list keeps its width).
// The width is kept per device (base.html applies it before first paint); a double-click
// resets it; the handle is a focusable separator the arrow keys move (Shift: farther).
const PANE_W = "cairn:pane-w";

function paneBounds() {
  const main = document.getElementById("main");
  return { min: 360, max: Math.max(360, Math.floor((main?.clientWidth || 0) * 0.7)) };
}

function describeHandle() {
  const handle = document.querySelector(".pane-handle");
  const pane = document.getElementById("pane");
  if (!handle || !pane) return;
  const { min, max } = paneBounds();
  const now = Math.round(pane.getBoundingClientRect().width);
  handle.setAttribute("aria-valuemin", String(min));
  handle.setAttribute("aria-valuemax", String(max));
  handle.setAttribute("aria-valuenow", String(now));
  handle.setAttribute("aria-valuetext", `${now} pixels wide`);
}

function setPaneWidth(px, { save = false } = {}) {
  const { min, max } = paneBounds();
  const width = Math.round(Math.min(max, Math.max(min, px)));
  document.documentElement.style.setProperty("--pane-w", `${width}px`);
  if (save) {
    try {
      localStorage.setItem(PANE_W, String(width));
    } catch {
      // Storage refused (a private window): the width holds until the page reloads.
    }
  }
  describeHandle();
  return width;
}

function paneWidth() {
  return document.getElementById("pane")?.getBoundingClientRect().width || 480;
}

let resizing = null;
document.addEventListener("pointerdown", (event) => {
  const handle = event.target.closest?.(".pane-handle");
  if (!handle || event.button !== 0 || !wideScreen.matches) return;
  event.preventDefault();
  handle.setPointerCapture(event.pointerId);
  handle.focus({ preventScroll: true });
  resizing = { handle, x: event.clientX, width: paneWidth() };
  document.documentElement.classList.add("is-resizing");
});

document.addEventListener("pointermove", (event) => {
  if (!resizing) return;
  setPaneWidth(resizing.width + (resizing.x - event.clientX));
});

function endResize() {
  if (!resizing) return;
  resizing = null;
  document.documentElement.classList.remove("is-resizing");
  setPaneWidth(paneWidth(), { save: true });
}
document.addEventListener("pointerup", endResize);
document.addEventListener("pointercancel", endResize);

document.addEventListener("dblclick", (event) => {
  if (!event.target.closest?.(".pane-handle")) return;
  document.documentElement.style.removeProperty("--pane-w");
  try {
    localStorage.removeItem(PANE_W);
  } catch {
    // Nothing kept, nothing to forget.
  }
  describeHandle();
});

document.addEventListener("keydown", (event) => {
  if (!event.target.matches?.(".pane-handle") || !wideScreen.matches) return;
  const by = event.shiftKey ? 64 : 16;
  const { min, max } = paneBounds();
  const moves = {
    ArrowLeft: () => paneWidth() + by,  // the handle is the pane's left edge: left is wider
    ArrowRight: () => paneWidth() - by,
    Home: () => min,
    End: () => max,
  };
  if (!moves[event.key]) return;
  event.preventDefault();
  setPaneWidth(moves[event.key](), { save: true });
});

document.addEventListener("htmx:afterSettle", describeHandle);
window.addEventListener("resize", describeHandle);

// A project list's column widths, from 720 px: each named column's head ends in a handle that
// drags its column, takes the arrow keys (Shift: farther) and puts it back on a double-click.
// The width is a variable on the list (`--w-<column>`, projects/list.html) the page sets as it
// moves, saved to the person's own view once, when the drag or the key ends; the answer is the
// page redrawn. Until a drawn list agrees, or the save is answered, the page holds what it set
// through any redraw (`keepWidths`).
const listWide = matchMedia("(min-width: 720px)");
const heldWidths = new Map();  // project id → Map(variable → "<n>px")
const projectOf = (list) => String(JSON.parse(list.getAttribute("hx-vals") || "{}").p);

function hold(project, name, px) {
  if (!heldWidths.has(project)) heldWidths.set(project, new Map());
  if (px) heldWidths.get(project).set(name, px);
  else heldWidths.get(project).delete(name);
}

function keepWidths(drawn) {
  for (const [name, px] of heldWidths.get(projectOf(drawn)) ?? []) {
    if (drawn.style.getPropertyValue(name) === px) hold(projectOf(drawn), name, null);
    else drawn.style.setProperty(name, px);
  }
}

// A column as its handle names it, and its width as drawn: its head cell's box, less the left
// padding by which the task column's pinned cell reaches back over its line's own.
function column(handle) {
  const list = handle.closest(".list"), cell = handle.parentElement;
  return {
    list, project: projectOf(list), key: handle.dataset.col, name: handle.dataset.var,
    min: Number(handle.getAttribute("aria-valuemin")), max: Number(handle.getAttribute("aria-valuemax")),
    width: Math.round(cell.getBoundingClientRect().width - parseFloat(getComputedStyle(cell).paddingLeft)),
  };
}

function setColumn(col, px) {
  const width = Math.round(Math.min(col.max, Math.max(col.min, px)));
  col.list.style.setProperty(col.name, `${width}px`);
  hold(col.project, col.name, `${width}px`);
  describeColumns();
  return width;
}

const saveColumn = (col, width) => htmx.ajax("POST", `/p/${col.project}/view/width`, {
  source: col.list, swap: "none", values: { column: col.key, width: String(width) },
});

// A save, once answered, retires its width if the list still holds the value it sent: drawn by
// its redraw, or refused. Not `htmx.ajax`'s promise, which resolves at once for a change that
// waits its turn.
document.addEventListener("htmx:afterRequest", (event) => {
  const config = event.detail.requestConfig;
  const project = config?.path?.match(/^\/p\/(\d+)\/view\/width$/)?.[1];
  if (!project) return;
  const name = `--w-${String(config.formData.get("column")).replace(":", "-")}`;
  if (heldWidths.get(project)?.get(name) === `${config.formData.get("width")}px`) hold(project, name, null);
});

function describeColumns() {
  document.querySelectorAll("#view .list__handle").forEach((handle) => {
    const { width } = column(handle);
    handle.setAttribute("aria-valuenow", String(width));
    handle.setAttribute("aria-valuetext", `${width} pixels wide`);
  });
}

let sizing = null;
document.addEventListener("pointerdown", (event) => {
  const handle = event.target.closest?.(".list__handle");
  if (!handle || event.button !== 0 || !listWide.matches) return;
  event.preventDefault();
  handle.setPointerCapture(event.pointerId);
  handle.focus({ preventScroll: true });
  const col = column(handle);
  sizing = { col, before: col.list.style.getPropertyValue(col.name), x: event.clientX, now: col.width };
  document.documentElement.classList.add("is-sizing");
});

document.addEventListener("pointermove", (event) => {
  if (sizing) sizing.now = setColumn(sizing.col, sizing.col.width + event.clientX - sizing.x);
});

// A drop saves a width that moved; a cancel puts the one from before the drag back.
function endSizing(event) {
  if (!sizing) return;
  const { col, before, now } = sizing;
  sizing = null;
  document.documentElement.classList.remove("is-sizing");
  if (event.type === "pointerup") {
    if (now !== col.width) saveColumn(col, now);
    return;
  }
  hold(col.project, col.name, null);
  col.list.style.setProperty(col.name, before);
  describeColumns();
}
document.addEventListener("pointerup", endSizing);
document.addEventListener("pointercancel", endSizing);

let keyed = null;  // a width the arrow keys set and haven't saved: saved on the key's release
document.addEventListener("keydown", (event) => {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (!by || !event.target.matches?.(".list__handle") || !listWide.matches) return;
  event.preventDefault();
  const col = column(event.target);
  keyed = { col, width: setColumn(col, col.width + by * (event.shiftKey ? 64 : 16)) };
});
function saveKeyed() {
  if (keyed) saveColumn(keyed.col, keyed.width);
  keyed = null;
}
document.addEventListener("keyup", saveKeyed);
document.addEventListener("focusout", saveKeyed);

document.addEventListener("dblclick", (event) => {
  const handle = event.target.closest?.(".list__handle");
  if (!handle || !listWide.matches) return;
  const col = column(handle);
  hold(col.project, col.name, null);
  saveColumn(col, "");
});

// Focus in a project's list scrolled sideways lands clear of the pinned task column: a control
// focused on a line (the head or a row) outside its task column is scrolled right of that
// line's pinned cell, by the shortfall. It measures the pin as drawn, since its width is layout
// (with the pane open it is wider than the list's floor), and doesn't lean on `scroll-margin`,
// which Chromium ignores for an element already inside the scrollport, as one under the pin is.
document.addEventListener("focusin", (event) => {
  const target = event.target;
  if (!listWide.matches || target.closest?.(".list__task")) return;
  const line = target.closest?.("#view .list:not(.list--mine) :is(.list__head, .task-row)");
  const pin = line?.querySelector(":scope > .list__task");
  if (!pin) return;
  const gap = parseFloat(getComputedStyle(line).columnGap) || 0;
  const short = pin.getBoundingClientRect().right + gap - target.getBoundingClientRect().left;
  if (short > 0) document.getElementById("view").scrollLeft -= short;
});

htmx.onLoad(describeColumns);
document.addEventListener("htmx:afterSettle", describeColumns);
window.addEventListener("resize", describeColumns);

// The service worker (B18): the static shell and the offline page. Where there is none
// (an old browser, a private window that refuses it), Cairn works the same without.
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  });
}

// The theme (Settings): saving it answers `HX-Trigger: cairn:theme`, and the page switches at
// once, as the next page load would draw it from the server: data-theme on <html> (none for
// System), and the color-scheme and theme-color metas to match.
document.addEventListener("cairn:theme", (event) => {
  const theme = event.detail?.value;
  const root = document.documentElement;
  const chosen = theme === "light" || theme === "dark" ? theme : "";
  if (chosen) root.dataset.theme = chosen;
  else delete root.dataset.theme;
  const scheme = document.querySelector('meta[name="color-scheme"]');
  if (!scheme) return;
  scheme.content = chosen || "light dark";
  document.querySelectorAll('meta[name="theme-color"]').forEach((meta) => meta.remove());
  for (const each of chosen ? [chosen] : ["light", "dark"]) {
    const meta = document.createElement("meta");
    meta.name = "theme-color";
    meta.content = scheme.dataset[each];
    if (!chosen) meta.media = `(prefers-color-scheme: ${each})`;
    scheme.after(meta);
  }
});
