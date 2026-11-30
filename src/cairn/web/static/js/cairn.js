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
