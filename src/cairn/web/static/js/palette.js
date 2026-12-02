// The search palette: Cmd+K on Apple platforms, Ctrl+K elsewhere, or a Search control, opens
// one dialog (#palette, layouts/app.html) that searches tasks, projects, people, teams and
// comments as you type, and goes to what you pick. It opens empty, closes on Esc, the chord
// again, its close button or the backdrop, and gives focus back to where it was. While it is
// open, cairn.js's list keys stand down by themselves (a dialog is open and a field has focus).
//
// The results are GET /palette's fragment (routes/palette.py): the search's own answer, marked.
// Only an answer for the box's current text is ever shown or opened: while one is on its way
// the results for the earlier text stay, dimmed and inert, and an Enter waits for it.
//
// A group's "More …" item shows that kind alone, a page at a time as the end of the list comes
// near, until "All results" goes back to every kind.
"use strict";

(() => {
  const dialog = document.getElementById("palette");
  if (!dialog) return;  // the bare pages (sign-in, errors) have no palette
  const box = document.getElementById("palette-box");
  const list = document.getElementById("palette-results");
  const status = document.getElementById("palette-status");
  const all = dialog.querySelector("[data-palette-all]");

  // Playwright's ControlOrMeta follows navigator.platform too, so the smoke presses this chord.
  const apple = /Mac|iPhone|iPad|iPod/.test(navigator.platform);
  const CHORD = apple ? "⌘K" : "Ctrl+K";
  const HINT = `Search tasks, projects, people, teams and comments · ${CHORD}`;
  const NOTHING = "Nothing found.";
  const FAILED = "Search isn't available right now.";
  const WAIT = 80;  // ms after the last keystroke before asking
  document.querySelectorAll("[data-palette-key]").forEach((key) => { key.textContent = CHORD; });

  let before = null;  // what had focus before opening, given it back on closing
  let leaving = false;  // closing to open a result, which takes focus where it goes
  let timer = 0;  // the wait after a keystroke
  let request = null;  // the AbortController of the one request out
  let held = null;  // the text an Enter pressed before its answer is waiting for
  let kind = "";  // the one kind shown, or "" for every kind
  let next = null;  // the shown answer's next page: its cursor, or null at the end
  let paging = null;  // the AbortController of the next page's request

  // The search reads a query's first 1,024 characters, so only those are sent: the answer is
  // the same, and the request stays small. A lone surrogate (from a paste) can't be sent.
  const cut = (text) => Array.from(text.toWellFormed()).slice(0, 1024).join("");
  const options = () => [...list.querySelectorAll("[role=option]")];
  const highlighted = () => list.querySelector("[aria-selected=true]");
  const pending = () => list.getAttribute("aria-busy") === "true";

  // The status line is a polite live region: emptied, then written on the next frame, so a
  // screen reader announces the same line twice in a row too.
  function say(text) {
    status.textContent = "";
    if (text) requestAnimationFrame(() => { status.textContent = text; });
  }

  function highlight(option) {
    highlighted()?.setAttribute("aria-selected", "false");
    if (!option) {
      box.removeAttribute("aria-activedescendant");
      return;
    }
    option.setAttribute("aria-selected", "true");
    box.setAttribute("aria-activedescendant", option.id);
    option.scrollIntoView({ block: "nearest" });
    if (option === options().at(-1)) more();
  }

  function show(answer) {
    clearTimeout(timer);
    paging?.abort();
    paging = null;
    next = answer?.dataset.next ?? null;
    list.replaceChildren(...(answer ? answer.children : []));
    list.dataset.q = answer?.dataset.q ?? "";  // the text the shown results are for
    list.removeAttribute("aria-busy");
    box.setAttribute("aria-expanded", String(options().length > 0));
    highlight(options()[0]);
    if (list.scrollHeight <= list.clientHeight) more();  // short of filling: no scroll will come
  }

  async function ask(params, signal) {
    const response = await fetch(`/palette?${new URLSearchParams(params)}`, {
      headers: { "HX-Request": "true" },  // signed out, a 401 rather than the sign-in page
      redirect: "manual",
      signal,
    });
    if (response.status !== 200) return response.status;
    const parsed = document.createElement("template");
    parsed.innerHTML = await response.text();
    const root = parsed.content.firstElementChild;
    return root?.matches("[data-palette]") ? root : null;
  }

  // Ask for the box's text; show the answer only if it is still the box's text.
  async function search() {
    const text = cut(box.value);
    request?.abort();
    request = null;
    if (!text.trim()) {
      show(null);
      say(HINT);
      return;
    }
    const mine = (request = new AbortController());
    const wanted = kind;
    let answer = null;
    try {
      answer = await ask(kind ? { q: text, kind } : { q: text }, mine.signal);
    } catch {
      if (mine.signal.aborted) return;  // a newer text asked instead
    }
    if (mine !== request || cut(box.value) !== text) return;
    request = null;
    if (answer?.dataset?.q !== text || answer.dataset.kind !== wanted) {
      show(null);
      say(FAILED);  // offline, a server error, a lapsed session: the next change tries again
      return;
    }
    show(answer);
    say(options().length ? "" : NOTHING);
    if (held === text) go(highlighted());
  }

  // The shown kind's next page, added to its group. A 400 is a cursor gone stale: the end, said
  // nowhere. Another failure says so, and the end reached again tries again.
  async function more() {
    if (!next || paging || pending()) return;
    const q = list.dataset.q;
    const mine = (paging = new AbortController());
    let answer = null;
    try {
      answer = await ask({ q, kind, cursor: next }, mine.signal);
    } catch {
      if (mine.signal.aborted) return;  // a new first page took its place
    }
    if (mine !== paging) return;
    paging = null;
    if (answer === 400) {
      next = null;
    } else if (answer?.dataset?.q !== q) {
      say(FAILED);
    } else {
      const group = list.querySelector("[role=group]");
      for (const option of answer.querySelectorAll("[role=option]")) {
        if (!document.getElementById(option.id)) group.append(option);  // never twice
      }
      next = answer.dataset.next ?? null;
      say("");
      if (list.scrollHeight <= list.clientHeight) more();
    }
  }

  // Show one kind, or every kind again, for the box's text.
  function only(wanted) {
    kind = wanted;
    all.hidden = !kind;
    list.setAttribute("aria-busy", "true");
    search();
    box.focus();
  }

  // Go to an option: close, then load its page as its link would, pushing its URL.
  function go(option) {
    held = null;
    if (!option) return;
    if (option.dataset.more) {
      only(option.dataset.more);
      return;
    }
    const url = option.getAttribute("href");
    const pane = option.dataset.kind === "task" || option.dataset.kind === "comment";
    leaving = true;
    dialog.close();
    htmx.ajax("GET", url, {
      target: pane ? "#pane" : "#view",
      swap: pane ? "innerHTML" : "innerHTML show:#view:top",
      push: url,
    });
  }

  function open() {
    // The drawer traps Tab; close it first (its close puts focus on the top bar's mark).
    if (document.documentElement.classList.contains("drawer-open")) {
      document.querySelector(".scrim")?.click();
    }
    before = document.activeElement;
    before?.blur();  // a field that saves on losing focus saves now, as on any click away
    leaving = false;
    box.value = "";
    request?.abort();
    request = null;
    held = null;
    kind = "";
    all.hidden = true;
    show(null);
    dialog.showModal();
    box.focus();
    say(HINT);
  }

  dialog.addEventListener("close", () => {
    clearTimeout(timer);
    request?.abort();
    if (!leaving) before?.focus?.({ preventScroll: true });
    before = null;
  });

  document.addEventListener("keydown", (event) => {
    const modifier = apple ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey;
    const k = event.key?.toLowerCase() === "k" || event.code === "KeyK";
    if (!modifier || !k || event.altKey || event.shiftKey) return;
    event.preventDefault();  // the browser's own Cmd/Ctrl+K, even when another dialog is open
    if (event.repeat) return;
    if (dialog.open) dialog.close();
    else if (!document.querySelector("dialog[open]")) open();
  }, true);

  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-open-palette]")) open();
    else if (event.target.closest("[data-palette-all]")) only("");
    else if (event.target.closest("[data-close-palette]") || event.target === dialog) dialog.close();
  });

  // From a change until its answer is shown, the list is busy: what it shows is inert.
  box.addEventListener("input", () => {
    held = null;
    clearTimeout(timer);
    list.setAttribute("aria-busy", "true");
    timer = setTimeout(search, box.value.trim() ? WAIT : 0);
  });

  box.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();  // the caret stays put
      const all = options();
      const at = all.indexOf(highlighted()) + (event.key === "ArrowDown" ? 1 : -1);
      if (all.length) highlight(all[Math.max(0, Math.min(all.length - 1, at))]);
    } else if (event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      if (pending()) held = cut(box.value);  // opens its first result once its answer is shown
      else go(highlighted());
    }
  });

  // A plain click or tap opens an option; a modified or middle click is the link's own, but
  // never while the list is busy: what it shows then is stale.
  list.addEventListener("click", (event) => {
    const option = event.target.closest("[role=option]");
    if (!option || (option.matches("a") && modified(event) && !pending())) return;
    event.preventDefault();
    if (!pending()) go(option);
  });
  list.addEventListener("auxclick", (event) => { if (pending()) event.preventDefault(); });

  // Scrolled to within an item of the end, the next page comes.
  list.addEventListener("scroll", () => {
    const left = list.scrollHeight - list.scrollTop - list.clientHeight;
    if (left <= (options().at(-1)?.offsetHeight ?? 0)) more();
  }, { passive: true });

  // A press on an option keeps focus in the box, so a phone's keyboard stays up under it.
  list.addEventListener("pointerdown", (event) => {
    if (event.target.closest("[role=option]") && !modified(event)) event.preventDefault();
  });

  function modified(event) {
    return event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
  }
})();
