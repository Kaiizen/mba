"use strict";
/* Runs in the background, so a notification can appear while the page is closed. */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(clients.claim()));

self.addEventListener("push", (event) => {
  let message = {};
  try { message = event.data.json(); } catch { /* show the general text below */ }
  event.waitUntil(self.registration.showNotification(message.title || "MBA deadlines", {
    body: message.body || "Open the page to see what is new.", icon: "icon-192.png", badge: "icon-192.png",
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(clients.matchAll({ type: "window" }).then((open) => (open[0] ? open[0].focus() : clients.openWindow("./"))));
});
