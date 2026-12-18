"use strict";
/* CypherAudio VOX service worker: cache-first for the player's own
   files, so it keeps working fully offline after the first visit.
   Only same-origin GETs for the allowlisted player files are ever
   cached, and only when the response is ok; the worker never caches
   itself, never lets a query string poison or bypass the cache, and
   only deletes its own prefixed caches on activate. Bump the version
   in CACHE_NAME whenever any player file changes. */
var CACHE_PREFIX = "cypheraudio-vox-";
var CACHE_NAME = "cypheraudio-vox-v11";
var SELF_FILE = "sw.js";
var NETWORK_DEADLINE_MS = 3000;
var FILES = [
  "index.html",
  "app.js",
  "style.css",
  "manifest.webmanifest",
  "icon-192.png",
  "icon-512.png"
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(function (cache) { return cache.addAll(FILES); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      return Promise.all(names.map(function (name) {
        var own = name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME;
        return own ? caches.delete(name) : null;
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  if (event.request.method !== "GET") return;
  var url;
  try { url = new URL(event.request.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;
  var name = url.pathname.split("/").pop() || "index.html";
  if (event.request.mode === "navigate") {
    /* Pages: network first, with a deadline once the player is
       kept -- a hung connection opens the kept player in three
       seconds instead of a blank page, a transient gateway error
       (502/503/504) does the same, and a 404 stays the network's
       answer. With nothing kept, the network is waited for, as
       before. Navigation responses are still never put in the
       cache: a navigation may land on any page, and only the
       install knows which file index.html is. The deadline is on
       the headers; a body dripping after that is a named limit. */
    event.respondWith(
      caches.open(CACHE_NAME)
        .then(function (cache) { return cache.match("index.html"); })
        .catch(function () { return null; })
        .then(function (cached) {
          var answered = fetch(event.request).then(function (response) {
            return cached
              && [502, 503, 504].indexOf(response.status) !== -1
              ? cached : response;
          }).catch(function (error) {
            if (cached) return cached;
            throw error;
          });
          if (!cached) return answered;
          var timer;
          var deadline = new Promise(function (done) {
            timer = setTimeout(function () { done(cached); },
                               NETWORK_DEADLINE_MS);
          });
          return Promise.race([answered, deadline])
            .then(function (won) { clearTimeout(timer); return won; });
        })
    );
    return;
  }
  if (name === SELF_FILE) return;
  if (FILES.indexOf(name) === -1) return;
  if (url.search) return;
  event.respondWith(
    caches.match(event.request).then(function (cached) {
      if (cached) return cached;
      return fetch(event.request).then(function (response) {
        if (response.ok && response.type === "basic") {
          var copy = response.clone();
          caches.open(CACHE_NAME).then(function (cache) {
            cache.put(event.request, copy);
          });
        }
        return response;
      });
    })
  );
});
