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

   * Network first, with a deadline once a copy is kept. A first
     visit waits for the network however slow it is -- aborting
     there would break whoever needs the page most. With a kept
     copy, the network gets three seconds to answer; a hung
     connection then opens the copy from the last visit instead of
     a blank page, and the fetch is NOT aborted: if it lands, it
     still replaces the kept copy for the next visit. So with the
     network hung you may see the last visit's shelf, and it
     updates itself as soon as the network answers. A transient
     gateway error (502/503/504) also serves the kept copy; a 404
     or any other status is still the network's answer, so a
     cached copy can never silently stand in for a removed file.
     Writing the cache never holds the answer: the page is handed
     over first, the copy is kept in the background. The deadline
     is on the headers, where fetch resolves; a body that drips
     after that is the browser's to finish, a named limit. (Plain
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
var NETWORK_DEADLINE_MS = 3000;
/* icon-512.png is deliberately not here (cycle 57). The page
   itself never renders it -- the favicon is icon.svg and the touch
   icon icon-192.png, both below -- so the offline page opens
   complete without it. The large icon is the manifest's install
   icon (and the share image outside scrapers fetch for themselves):
   installing is an online act, the browser fetches it from the
   network then and keeps its own installed copy, and the manifest
   still declares it exactly as before. Keeping it here made every
   phone store 10,419 bytes -- 8,441 gzip on the wire whenever the
   HTTP cache did not already hold it -- for a picture the page
   never shows, on exactly the expensive connection this worker
   exists for, and left the whole shell 361 bytes of
   headroom under its budget. A request for it now goes straight
   to the network, uncached and untouched, like anything else not
   named here. */
/* net.js is deliberately NOT in the shell below (cycle 81). It
   carries the whole opt-in network section, which only the
   installed app's loopback page ever loads -- app.js asks for it
   there and nowhere else -- so keeping it here would bill every
   public phone for a script the public page never runs, undoing
   the split. The installed app needs no worker at all (its page
   is local by construction, and registration is public-only), so
   no offline copy of net.js is owed anywhere. */
var SHELL = [
  "index.html",
  "app.js",
  "style.css",
  "shelf.json",
  "icon.svg",
  "icon-192.png",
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
     online load. The browser's own HTTP cache is welcome here:
     on a first visit the page has just downloaded most of this
     shell seconds earlier, and forcing "reload" paid the whole
     shell a second time -- measured at more than the page itself,
     on exactly the expensive connection this worker exists for,
     competing with the first play. There is no older copy on a
     first visit, and network-first replaces every entry on the
     next online load anyway, so nothing stale can settle. The
     cache name stays: the entries did not change shape, and
     evicting them would bill every kept phone a fresh shell. */
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return Promise.all(SHELL.map(function (name) {
        return fetch(shellUrl(name))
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
  event.waitUntil(Promise.all([
    caches.keys().then(function (names) {
      return Promise.all(names.map(function (name) {
        var own = name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME;
        return own ? caches.delete(name) : null;
      }));
    }),
    /* An older worker kept the large install icon in this same
       cache; the shell no longer names it, so it would sit there
       unserved on a cheap phone forever. Take that one entry out
       and nothing else -- the cache name still stays, so nobody is
       billed a fresh shell. A cache that will not open is no
       outage, here as everywhere in this file. */
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.delete(shellUrl("icon-512.png"));
    }).catch(function () { return null; })
  ]));
});

function networkFirst(event, request, cacheKey) {
  /* The background half -- a fetch that outlives the deadline and
     the cache write behind it -- is claimed synchronously, while
     the event is unquestionably alive, and released when both are
     done, so the browser never kills the worker mid-update. */
  var release;
  event.waitUntil(new Promise(function (done) { release = done; }));
  /* This worker's cache by name, never caches.match(): that
     searches every cache on the shared origin, and another
     project's entry -- or an old version's -- is not ours to
     serve. A cache that will not open is no outage either: the
     network alone is exactly the page without a worker. */
  var cache = null;
  return caches.open(CACHE_NAME)
    .catch(function () { return null; })
    .then(function (opened) {
      cache = opened;
      return cache ? cache.match(cacheKey)
                       .catch(function () { return null; })
                   : null;
    })
    .then(function (cached) {
      var kept = Promise.resolve();
      var answered = fetch(request).then(function (response) {
        if (cached && [502, 503, 504].indexOf(response.status) !== -1) {
          return cached;  /* a gateway hiccup is not the shelf */
        }
        /* A redirected answer is served, but never kept: a browser
           refuses a redirected cache entry for a navigation, and
           the file it landed on is not the file this key names. */
        if (response.ok && !response.redirected && cache) {
          var copy = response.clone();
          kept = cache.put(cacheKey, copy)
            .catch(function () { return null; });  /* a full disk */
        }
        return response;
      }).catch(function (error) {
        if (cached) return cached;
        throw error;  /* nothing kept: an honest network error */
      });
      answered.then(function () { return kept; },
                    function () { return null; })
        .then(release, release);
      if (!cached) return answered;  /* first visit: wait, as before */
      var timer;
      var deadline = new Promise(function (done) {
        timer = setTimeout(function () { done(cached); },
                           NETWORK_DEADLINE_MS);
      });
      return Promise.race([answered, deadline]).then(function (won) {
        clearTimeout(timer);
        return won;
      });
    })
    .catch(function (error) { release(); throw error; });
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
    event.respondWith(networkFirst(event, request, shellUrl("index.html")));
    return;
  }
  if (SHELL.indexOf(name) === -1) return;
  event.respondWith(networkFirst(event, request, shellUrl(name)));
});
