"use strict";
/* VOX shelf, honest offline: the page and the catalog, not the music.

   After one online visit to the public site, this worker lets the
   shelf page itself open with no connection -- the page, its style,
   its script and shelf.json, so you can see what is on the shelf.
   It does NOT make the music offline: the shelf audio is about
   122 MB, far too much to push onto a cheap phone unasked, and a
   half-cached track with broken byte ranges would be worse than an
   honest limit. Listening to a track you have not downloaded still
   needs a connection, or the installed VOX, which carries its own
   starter shelf. A track you downloaded is a plain file and was
   always yours offline.

   Rules that keep this from ever hurting anyone:

   * Network first, always. When the network answers at all -- even
     with an error status -- that answer is what the page gets, so
     a cached copy can never silently stand in for a newer site.
     The cache is read only when the fetch itself fails. (Plain
     HTTP caching is the browser's, exactly as without a worker;
     this file adds no staleness of its own.) That is also why no
     skipWaiting and no clients.claim: a waiting new worker cannot
     serve an old site, because the old worker is network-first
     too, so an open tab is never switched mid-listen. The new
     worker takes over when the tabs close, as browsers intend.
   * An allowlist, not a blocklist. Only the shell files below and
     a navigation to the shelf page itself are ever answered.
     Audio, the installer and everything under download/, any API,
     any ranged request, any other origin, any path outside this
     worker's own scope and anything not named here go straight to
     the network, uncached and untouched. The installer in
     particular must never come from a cache: its printed hash
     has to match the file people actually receive.
   * Its own caches only. The public site shares an origin with
     other projects and with the offline player in web/, whose
     caches start with a different prefix; activate deletes only
     old "vox-shelf-" caches.
   * Everything relative to the registration scope, because the
     site lives under a subpath (/cypheraudio/), never at a root
     this file may assume.

   Registration is guarded in index.html: public HTTPS only, never
   on loopback, where the installed app already works offline and
   a leftover worker serving an older script after an upgrade
   would be a real failure. Bump the version below only when this
   strategy changes; a changed app.js needs no bump, because
   network-first replaces its cache entry on the next online load. */
var CACHE_PREFIX = "vox-shelf-";
var CACHE_NAME = "vox-shelf-v1";
var SHELL = [
  "index.html",
  "app.js",
  "style.css",
  "shelf.json",
  "icon.svg",
  "icon-192.png",
  "icon-512.png",
  "manifest.webmanifest"
];

function scopeUrl() {
  return new URL(self.registration.scope);
}

function shellUrl(name) {
  return new URL(name, scopeUrl()).href;
}

self.addEventListener("install", function (event) {
  /* Fill the shell now, so the first visit is already the one that
     makes the page open offline later. One file failing (a flaky
     connection mid-install) must not abort the whole worker: the
     network-first path below fills whatever is missing on the next
     online load. "reload" so the copy kept is the site's, not an
     older HTTP-cached one. */
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return Promise.all(SHELL.map(function (name) {
        return fetch(shellUrl(name), { cache: "reload" })
          .then(function (response) {
            return response.ok && !response.redirected
              ? cache.put(shellUrl(name), response) : null;
          })
          .catch(function () { return null; });
      }));
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      return Promise.all(names.map(function (name) {
        var own = name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME;
        return own ? caches.delete(name) : null;
      }));
    })
  );
});

function networkFirst(request, cacheKey) {
  return fetch(request).then(function (response) {
    /* The network answered. A redirected answer is served too,
       but never kept: a browser refuses a redirected cache entry
       for a navigation, and the file it landed on is not the file
       this key names. */
    if (!response.ok || response.redirected) return response;
    var copy = response.clone();
    return caches.open(CACHE_NAME)
      .then(function (cache) { return cache.put(cacheKey, copy); })
      .catch(function () { return null; })  /* a full disk is no outage */
      .then(function () { return response; });
  }).catch(function (error) {
    /* This worker's cache by name, never caches.match(): that
       searches every cache on the shared origin, and another
       project's entry -- or an old version's -- is not ours to
       serve. */
    return caches.open(CACHE_NAME)
      .then(function (cache) { return cache.match(cacheKey); })
      .then(function (cached) {
        if (cached) return cached;
        throw error;  /* nothing kept: an honest network error */
      });
  });
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") return;
  if (request.headers && request.headers.get("range")) return;
  var url;
  try { url = new URL(request.url); } catch (e) { return; }
  var scope = scopeUrl();
  if (url.origin !== scope.origin) return;
  if (!url.pathname.startsWith(scope.pathname)) return;
  var name = url.pathname.slice(scope.pathname.length);
  if (request.mode === "navigate") {
    /* Only the shelf page itself. Any other address under the
       scope is the server's to answer, 404 included. The page is
       kept under one key whichever spelling reached it, and a
       query or fragment (a shared link) can neither poison nor
       miss that entry. */
    if (name !== "" && name !== "index.html") return;
    event.respondWith(networkFirst(request, shellUrl("index.html")));
    return;
  }
  if (SHELL.indexOf(name) === -1) return;
  event.respondWith(networkFirst(request, shellUrl(name)));
});
