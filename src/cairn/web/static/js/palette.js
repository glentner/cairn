// The search palette: Cmd+K on Apple platforms, Ctrl+K elsewhere, or a Search control, opens
// one dialog (#palette, layouts/app.html) that searches tasks, projects, people, teams and
// comments. It opens empty, closes on Esc, the chord again, its close button or the backdrop,
// and gives focus back to where it was. While it is open, cairn.js's list keys stand down by
// themselves (a dialog is open and a field has focus).
"use strict";

(() => {
  const dialog = document.getElementById("palette");
  if (!dialog) return;  // the bare pages (sign-in, errors) have no palette
  const box = document.getElementById("palette-box");
  const list = document.getElementById("palette-results");
  const status = document.getElementById("palette-status");

  // Playwright's ControlOrMeta follows navigator.platform too, so the smoke presses this chord.
  const apple = /Mac|iPhone|iPad|iPod/.test(navigator.platform);
  const CHORD = apple ? "⌘K" : "Ctrl+K";
  const HINT = `Search tasks, projects, people, teams and comments · ${CHORD}`;
  document.querySelectorAll("[data-palette-key]").forEach((key) => { key.textContent = CHORD; });

  let before = null;  // what had focus before opening, given it back on closing

  // The status line is a polite live region: emptied, then written on the next frame, so a
  // screen reader announces the same line twice in a row too.
  function say(text) {
    status.textContent = "";
    if (text) requestAnimationFrame(() => { status.textContent = text; });
  }

  function open() {
    // The drawer traps Tab; close it first (its close puts focus on the top bar's mark).
    if (document.documentElement.classList.contains("drawer-open")) {
      document.querySelector(".scrim")?.click();
    }
    before = document.activeElement;
    before?.blur();  // a field that saves on losing focus saves now, as on any click away
    box.value = "";
    list.replaceChildren();
    box.setAttribute("aria-expanded", "false");
    dialog.showModal();
    box.focus();
    say(HINT);
  }

  dialog.addEventListener("close", () => {
    before?.focus?.({ preventScroll: true });
    before = null;
  });

  document.addEventListener("keydown", (event) => {
    const held = apple ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey;
    const k = event.key?.toLowerCase() === "k" || event.code === "KeyK";
    if (!held || !k || event.altKey || event.shiftKey) return;
    event.preventDefault();  // the browser's own Cmd/Ctrl+K, even when another dialog is open
    if (event.repeat) return;
    if (dialog.open) dialog.close();
    else if (!document.querySelector("dialog[open]")) open();
  }, true);

  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-open-palette]")) open();
    else if (event.target.closest("[data-close-palette]") || event.target === dialog) dialog.close();
  });

  box.addEventListener("input", () => {
    if (!box.value.trim()) say(HINT);
  });
})();
