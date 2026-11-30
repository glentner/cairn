// Cairn's service worker (B18), served at /sw.js by routes/system.py. Small on purpose:
// it keeps the static shell (CSS, the scripts, the font, the icons) by version, and an offline
// page for when the network is gone. It never caches a page, an htmx fragment, an /api/
// answer or anything behind sign-in: those always go to the network, untouched. Attachments
// (/a/…, their files and viewers, and uploads) it never even handles.
"use strict";

const CACHE = {{ cache | tojson }};
const SHELL = {{ shell | tojson }};
const OFFLINE = "/offline";

// Install: fetch this version's shell fresh (past the HTTP cache) and keep it.
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(SHELL.map((url) => new Request(url, { cache: "reload" }))))
      .then(() => self.skipWaiting()),
  );
});

// Activate: drop every older version's cache, and look after open pages at once.
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key.startsWith("cairn-") && key !== CACHE).map((key) => caches.delete(key)),
      ))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Attachments: their viewers and bytes go to the network and the browser alone.
  if (url.pathname.startsWith("/a/") || url.pathname.endsWith("/attachments")) return;

  // A page: always the network. Only when it can't be reached, the offline page.
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(() => caches.match(OFFLINE).then((page) => page || Response.error())),
    );
    return;
  }

  // The shell, exactly as listed: from the cache, else the network.
  if (SHELL.includes(url.pathname + url.search)) {
    event.respondWith(caches.match(request).then((hit) => hit || fetch(request)));
  }
  // Anything else (fragments, /api/, attachments) is left to the browser.
});
