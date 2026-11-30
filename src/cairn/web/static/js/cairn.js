// Cairn's own script: only what htmx can't do. Kept small and readable.
"use strict";

// Esc closes the detail pane and returns the URL to the list.
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  const pane = document.getElementById("pane");
  if (!pane || !pane.innerHTML.trim()) return;
  const close = pane.querySelector("[data-close-pane]");
  if (close) close.click();
});
