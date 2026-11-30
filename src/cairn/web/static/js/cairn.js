// Cairn's own script: only what htmx can't do. Kept small and readable.
"use strict";

// Keys ------------------------------------------------------------------------------------

document.addEventListener("keydown", (event) => {
  // Enter in a one-line editor (a title, a section name) saves: blurring fires its change.
  if (event.key === "Enter" && event.target.matches("[data-enter-blurs]")) {
    event.preventDefault();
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
  const pane = document.getElementById("pane");
  if (!pane || !pane.innerHTML.trim()) return;
  const close = pane.querySelector("[data-close-pane]");
  if (close) close.click();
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

// The dialog: htmx loads a small form into #dialog, and we show it as a modal. ------------

document.addEventListener("htmx:afterSwap", (event) => {
  const target = event.detail.target;
  if (target.id === "dialog" && !target.open) target.showModal();
  // A dialog whose answer redrew the list (a field added) is done.
  if (target.id === "view") {
    const dialog = document.getElementById("dialog");
    if (dialog && dialog.open) dialog.close();
  }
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

// Popovers: a picker's choices, a column's menu. Each opens under the button that names it
// (popovertarget), flips above when there is no room below, and follows it as the page scrolls.

function closePopover(element) {
  const pop = element.closest("[popover]");
  if (pop && pop.matches(":popover-open")) pop.hidePopover();
}

function place(pop) {
  const opener = document.querySelector(`[popovertarget="${pop.id}"]`);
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
  if (event.detail.target.classList?.contains("pop")) place(event.detail.target);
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
// each with a short plain-text reason) says why in a toast, and an input goes back to what it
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
  if (xhr.status !== 400 && xhr.status !== 403) return;
  const type = xhr.getResponseHeader("content-type") || "";
  if (type.startsWith("text/plain") && xhr.responseText && xhr.responseText.length < 240) {
    toast(xhr.responseText);
  }
  const element = event.detail.elt;
  if (element && element.matches("input")) element.value = element.defaultValue;
});

// Where we are: the sidebar's highlight and the open row follow each swap. ----------------

function markCurrent() {
  const view = document.querySelector("#view [data-nav-here]");
  const here = view ? view.dataset.navHere : location.pathname;
  document.querySelectorAll(".sidebar [data-nav]").forEach((link) => {
    if (link.dataset.nav === here) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  const open = document.querySelector("#pane [data-task-id]");
  document.querySelectorAll(".task-row").forEach((row) => {
    row.classList.toggle("is-open", Boolean(open) && row.dataset.taskId === open.dataset.taskId);
  });
}

document.addEventListener("htmx:afterSettle", markCurrent);

// Sections fold away; the browser remembers which, per section. --------------------------

const FOLDED = "cairn:folded";

function folded() {
  try {
    return new Set(JSON.parse(localStorage.getItem(FOLDED) || "[]"));
  } catch {
    return new Set();
  }
}

function fold(section, closed) {
  section.classList.toggle("is-folded", closed);
  const toggle = section.querySelector("[data-collapse]");
  if (toggle) toggle.setAttribute("aria-expanded", String(!closed));
}

document.addEventListener("click", (event) => {
  const toggle = event.target.closest("[data-collapse]");
  if (!toggle) return;
  const section = toggle.closest(".section");
  const closed = !section.classList.contains("is-folded");
  fold(section, closed);
  const ids = folded();
  if (closed) ids.add(section.dataset.sectionId);
  else ids.delete(section.dataset.sectionId);
  try {
    localStorage.setItem(FOLDED, JSON.stringify([...ids]));
  } catch {
    // Storage can be refused (a private window); folding still works on this page.
  }
});

// Drag to reorder: rows within and between sections, and sections themselves. ------------
// A drop posts the item's new neighbours; the server puts it at their midpoint.

function neighbours(item, key) {
  const above = item.previousElementSibling;
  const below = item.nextElementSibling;
  return {
    above: (above && above.dataset[key]) || "",
    below: (below && below.dataset[key]) || "",
  };
}

function dropped(event, url, values) {
  if (event.from === event.to && event.oldIndex === event.newIndex) return;
  // The list is the source: the request carries its p= and its CSRF header, and pushes no URL.
  htmx.ajax("POST", url, { source: event.to, swap: "none", values });
}

const DRAG = {
  animation: 180,
  easing: "cubic-bezier(0.34, 1.36, 0.64, 1)",
  ghostClass: "is-ghost",
  chosenClass: "is-chosen",
  dragClass: "is-dragging",
};

function sortables(root) {
  root.querySelectorAll("[data-sortable-tasks]").forEach((rows) => {
    if (Sortable.get(rows)) return;
    Sortable.create(rows, {
      ...DRAG,
      group: "tasks",
      handle: ".task-row__grip",
      onEnd: (event) => {
        dropped(event, `/t/${event.item.dataset.taskId}/move`, {
          project: event.item.closest("[data-project-id]").dataset.projectId,
          section: event.to.dataset.section,
          ...neighbours(event.item, "taskId"),
        });
      },
    });
  });
  root.querySelectorAll("[data-sortable-sections]").forEach((list) => {
    if (Sortable.get(list)) return;
    Sortable.create(list, {
      ...DRAG,
      handle: ".section__grip",
      draggable: ".section",
      onEnd: (event) => {
        dropped(event, `/s/${event.item.dataset.sectionId}/move`,
          neighbours(event.item, "sectionId"));
      },
    });
  });
}

// htmx.onLoad runs for the first page and for every piece htmx swaps in.
htmx.onLoad((root) => {
  if (!root.querySelectorAll) return;
  sortables(root);
  const ids = folded();
  root.querySelectorAll(".section[data-section-id]").forEach((section) => {
    if (ids.has(section.dataset.sectionId)) fold(section, true);
  });
  markCurrent();
});
