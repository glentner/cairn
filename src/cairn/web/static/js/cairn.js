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
  // Esc leaves a field first, lets an open dialog close itself, and only then closes the
  // detail pane (its close button returns the URL to the list).
  if (event.target.matches("input, textarea, select")) {
    event.target.blur();
    return;
  }
  if (document.querySelector("dialog[open]")) return;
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
  const dialog = event.detail.target;
  if (dialog.id === "dialog" && !dialog.open) dialog.showModal();
});

document.addEventListener("click", (event) => {
  const dialog = document.getElementById("dialog");
  if (!dialog) return;
  // A close button, or a click on the backdrop (the dialog itself, outside its card).
  if (event.target.closest("[data-close-dialog]") || event.target === dialog) dialog.close();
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
