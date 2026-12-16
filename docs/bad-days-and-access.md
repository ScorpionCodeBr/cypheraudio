# Bad days and access: slices 15 and 16

This document records what denominator slices 15 (bad-days behaviour
suite) and 16 (accessibility and low-end budgets) mean in practice, as
defined in [`spec-v1.md`](spec-v1.md). It describes behaviour that
exists in this repository and how tests check it. Where behaviour is
emulated rather than measured on real hardware or a real network, it
says so plainly: **emulation is labelled as emulation, and it is never
presented as field proof.**

The design principle behind both slices is the same one behind the
whole project: close the access gap. Cheap phones, truly offline, no
mandatory account, small resumable files, Portuguese audio as a
first-class path, device-to-device sharing without servers. Reach over
features. A bad day — a corrupt chunk, a dead node, a flat battery, a
full storage card, a wrong clock — is the normal day for the listener
VOX is built for, so it is tested, not hoped away.

## Slice 15: bad-days behaviour, emulated

### What "emulated" means here

No physical hardware is used to test this project, and no milestone
depends on a supplier, a regulator, or physical reality. Bad days are
therefore reproduced in software, deterministically, inside the test
suite:

- Corruption is emulated by flipping or replacing bytes in stored or
  fetched chunks, manifests, bundles, and state files, then checking
  that verification refuses them.
- An offline node is emulated by fetch functions and local servers
  that raise `OSError`, return errors, or are simply not there.
- Partial downloads are emulated by stopping a download mid-work,
  discarding the downloader object, and resuming from the persisted
  state file alone.
- Storage pressure is emulated by injecting write failures
  (`OSError`) at the points where files are written, and by checking
  what state survives on disk afterwards.
- Clock skew is emulated by feeding timestamps that are wrong,
  far in the past, or far in the future, and checking that nothing
  breaks, expires, or reorders because of them.

Emulation proves the software logic handles these inputs correctly.
It does not prove how a specific cheap phone, storage card, radio, or
network behaves; that list is at the end of this section, as honest
post-1.0 limits.

### Corruption

Every chunk is named by the SHA-256 hash of its bytes, and bytes are
re-verified against that hash whenever they are stored, fetched, read
back, or imported. The expected behaviour on a corrupt day:

- **In transit:** a fetched chunk whose bytes do not match the
  requested hash is rejected and never accepted into the store. The
  downloader counts it as a failed attempt and retries; after 3 failed
  attempts the chunk is marked failed and the rest of the download
  continues, so one bad chunk does not block a whole chapter.
- **At rest:** reading a stored chunk re-verifies its hash. A chunk
  corrupted on disk surfaces as a plain-language `ValueError`, never
  as silently wrong audio. A node serving from a corrupted store
  answers with an error instead of serving the bad bytes. Storing a
  fresh, verified copy over a corrupted file heals it.
- **Manifests and bundles:** a stored manifest that is no longer valid
  JSON, or no longer a JSON object, is reported as corrupted rather
  than trusted. Bundle import verifies every chunk hash before
  anything is accepted; a bundle that fails verification is refused
  whole, not partially imported.
- **State files:** a corrupt download-state file or player-state file
  raises a clear error. It is never silently discarded and restarted
  from zero behind the listener's back, because silent data loss is
  worse than an honest error message.
- **Audio probing:** probing a corrupt or foreign file reports format
  `unknown` instead of raising, because "this file is not readable
  audio" is a fact to report. Probing is not integrity checking;
  integrity comes from the hash layer, which covers every byte
  regardless of format.

### Offline node

Nodes are volunteers and connections are weak, so a node being gone
must be an ordinary event, not a failure of the work itself:

- Fetching from an unreachable node raises `OSError`; the downloader
  treats it as a failed attempt, keeps the chunks it already has, and
  continues with the rest. A failed chunk can be requeued explicitly,
  which resets its attempt count.
- Nothing already on the device depends on any node being up. Works,
  chapters, transcripts, resume position, and bookmarks already
  present keep working fully offline, and the web player makes zero
  external requests.
- Device-to-device bundles need no node at all: a work exported on one
  device imports on another — by cable, memory card, local network,
  or any file transfer — fully hash-verified on arrival.
- The end-to-end demo exercises the origin-off case: a second node
  serves the work while the origin is off, and the work stays
  accessible and hash-verifiable.

### Partial downloads

Audio is heavier than text, so VOX replicates per chapter, in small
chunks (256 KiB by default), and a partial download is a resumable
state, not a restart:

- Download state — pending order, done, failed, and per-chunk attempt
  counts — is written to disk atomically after every step. Creating a
  new downloader on the same state file resumes exactly where the
  previous one stopped, which is what a phone that loses power or
  connectivity needs.
- Playback does not wait for the whole work: the scheduler prioritizes
  the chunks the listener is about to hear, so listening can start
  from the chapters and chunks already present while the rest arrives.
- Because each chunk is verified on arrival, resuming never has to
  re-check or re-fetch chunks that already passed verification; only
  the missing pieces are fetched.

### Storage pressure

Cheap phones run out of storage. The honest scope of what the software
does today:

- Writes that matter — chunks, manifests, download state, player
  state, bundles — are atomic: data goes to a temporary file in the
  same directory, is flushed to disk, and is then renamed over the
  final name. A crash, a flat battery, or a failed write mid-save
  leaves either the old file or the new one, never a half-written
  file, and a failed bundle export leaves no partial file behind.
- When a write fails, the error propagates as an `OSError` with the
  previous state intact, rather than corrupting what was already
  stored.
- Budgets (slice 16, below) keep the player's own footprint and the
  recommended chapter sizes small, so VOX asks little of a nearly full
  device.

What VOX does **not** claim today: there is no automatic quota
manager, no automatic eviction of old works, and no promise about how
a specific device's filesystem behaves when it is completely full.
Those are recorded as limits, not silently assumed. Emulated write
failures prove the software's failure handling; they do not measure a
real storage card.

### Clock skew

Cheap phones often have wrong clocks, and works travel between devices
that disagree about the time. VOX is built so that this cannot matter:

- Identity and ordering never depend on wall-clock time. Works and
  chapters are identified by content hash, chunks by their hashes,
  transcript cues by their position in the audio, and resume state by
  chapter and second — none of which a wrong clock can invalidate.
- Timestamps in manifests, bundles, and bookmarks are plain strings
  kept for display. They are validated as strings, never parsed into
  expiry decisions, and nothing in the software expires because a
  timestamp is old, new, or absurd.
- The player core never reads the clock at all; its timestamps are
  owned by the caller, so saved state round-trips unchanged whatever
  the device clock says.
- There are no accounts, sessions, or tokens to expire, so a skewed
  clock cannot lock a listener out of audio already on the device.

### What real hardware and networks would still need to prove (post-1.0)

Emulation covers software logic. The following remain unproven until
someone measures them in the field, and v1.0 does not claim them:

- Playback, download, and resume behaviour on specific low-end phones,
  with their real memory limits, storage speeds, and battery behaviour.
- Real weak-network behaviour: loss, delay, captive portals, data caps,
  and connections that drop mid-chunk in ways a test double does not.
- Real device-to-device transfer over actual radios and file-sharing
  paths between actual phones.
- Behaviour on genuinely full or failing storage media, including
  filesystems that report success and lose data anyway.
- A living volunteer network: whether many people run nodes, and how
  works survive over months, is a social fact, not a software claim.
- Independent external review of the cryptography and protocol.

## Slice 16: accessibility and low-end budgets

### The listener this is designed for

Slice 16 exists because reach is the feature. The target listener may
have a cheap phone with little RAM and storage, a small screen, an
expensive or absent connection, and more comfort listening in
Portuguese than reading long text on screen. Every budget below is a
cap the software is held to, checked by tests, not an aspiration.

### Accessibility in the web player

The installable offline web player in `web/` carries the visible
accessibility surface:

- **Portuguese first.** The page declares `lang="pt-BR"` and opens in
  Portuguese, with a PT/EN toggle whose pressed state is exposed to
  assistive technology (`aria-pressed`). English is one tap away, not
  the default a Brazilian listener must escape from.
- **Named controls.** Play/pause, seek, chapter navigation, ±15s/30s
  jumps, speed, bookmarks, file pickers, and transcript search all
  carry `aria-label`s in the active language; the play button's label
  and pressed state update as playback changes.
- **Announced status.** Playback status and transcript result counts
  use `aria-live="polite"` regions, so changes are announced without
  stealing focus. Sections are labelled by their headings
  (`aria-labelledby`), and decorative elements are hidden from
  assistive technology (`aria-hidden`).
- **Keyboard operation.** Space toggles play/pause, left/right arrows
  jump, up/down arrows change speed, and a visible 3px focus outline
  (`:focus-visible`) shows where keyboard focus is.
- **Large touch targets.** Main controls are at least 52px tall, the
  play button is 92px (84px on very small screens), chapter and
  bookmark rows are at least 56px, and nothing interactive drops
  below 48px even in the small-screen layout.
- **Readable type.** Body text is 18px (17px under 380px width) with
  1.55 line height, system fonts only, and tabular numbers for times
  so digits do not jitter.
- **Reduced motion.** A `prefers-reduced-motion` query disables
  animation and transitions, including the playing indicator and
  button press transforms.
- **Small screens.** A layout breakpoint at 380px keeps the player
  usable on narrow phones, with wrapping controls instead of
  horizontal scrolling.
- **Speed and resume.** Playback speed runs from 0.5x to 3x, position
  and bookmarks are stored per work on the device only, and listening
  resumes where it stopped — no account, nothing sent anywhere.

In the core library, transcript search is accent-insensitive and
case-insensitive (searching `coracao` finds `coração`, `NAO` finds
`não`), so a listener typing on a cheap phone keyboard without accents
still finds the minute they want and can jump straight to it.

### Low-end budgets

| Budget | Cap | Why |
|---|---|---|
| Web player total payload (all five files) | under 120 KiB | Installs and caches fast on a weak link; fits anywhere |
| External requests from the web player | zero | Truly offline; no account, no telemetry, nothing to block |
| Web fonts | none (system fonts only) | No download, no layout shift, renders on any phone |
| Chunk size | 256 KiB default | A weak link resumes quickly; one lost chunk costs little |
| Replication unit | one chapter | Start listening without fetching a whole work |
| Recommended speech bitrate | 24–48 kbps (24 low, 32 standard, 48 clear; 96 for music) | About 10.8 MB per hour at 24 kbps: fetchable and shareable phone-to-phone |
| Core dependencies | Python 3.10+ standard library only | Nothing to install beyond Python itself |
| Touch targets | at least 48px; main controls 52px+ | Usable with real fingers on small screens |
| Body text | 18px (17px under 380px) | Readable without zooming |
| Small-screen breakpoint | 380px | Narrow cheap phones are a layout case, not an afterthought |
| Playback speed range | 0.5x–3x | Slow down to learn, speed up to review |

These caps are deliberately conservative. Where a prettier or richer
option would break one of them, the cap wins: reach over features.

### How tests verify this

- **Static web tests** read the five files in `web/` directly — no
  browser, no network — and assert the contract: no external URLs or
  assets anywhere, only the player's own relative files referenced,
  the total payload under the 120 KiB budget, Portuguese-first markup
  with the English toggle, the required control ids and `aria-label`s,
  `aria-live` regions, speed options from 0.5x to 3x, resume/bookmark
  storage keys, keyboard shortcuts, the reduced-motion query, touch
  target sizes, the 380px breakpoint, system fonts with no
  `@font-face`, a valid installable manifest, and a cache-first,
  versioned service worker covering all five files.
- **Core unit tests** cover the behaviour behind the budgets:
  chunking and hash verification at the default chunk size, the
  resumable downloader's state persistence and retry limits, player
  state save/load and speed bounds, transcript parsing and
  accent-insensitive search with jump-to-minute, audio probing and
  bitrate planning numbers, bundle export/import verification, and
  node serve/fetch with hash checking.
- **Bad-days tests** (slice 15) inject the failures described above —
  corrupted bytes, offline fetches, interrupted downloads, failed
  writes, absurd timestamps — and assert refusal, retry, resume, or
  indifference as appropriate, never silent acceptance of bad data.

What these tests do not prove, stated plainly: static checks cannot
prove a screen reader announces the player well, that contrast is
comfortable in sunlight, or that a specific cheap phone renders and
plays smoothly. Those need real devices and real listeners, and they
are post-1.0 honest limits alongside the field measurements listed
under slice 15. The budgets and labels above are what the software
guarantees; the lived experience on real hardware is what remains to
be measured.
