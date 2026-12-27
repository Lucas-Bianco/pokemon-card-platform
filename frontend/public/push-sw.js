/* Loaded into the service worker (see vite.config.ts). Without this a push reaches the phone
   and nothing is shown. */
self.addEventListener("push", (event) => {
  let said = {};
  try {
    said = event.data.json();
  } catch {
    /* Shown below without its words: iPhones drop a site whose pushes show nothing. */
  }
  event.waitUntil(
    self.registration.showNotification(said.title || "Pokémon cards", {
      body: said.body || "Open the app to see what's new.",
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      tag: said.tag || undefined,
      renotify: Boolean(said.tag),
      requireInteraction: Boolean(said.urgent),
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then((open) => (open[0] ? open[0].focus() : self.clients.openWindow("/"))),
  );
});
