# CypherAudio — VOX

**Knowledge no one can silence.**
**Conhecimento que ninguém pode calar.**

**VOX is an uncensorable audio library**: public-domain audiobooks and
spoken knowledge replicated peer-to-peer, hash-verified per chapter,
playable fully offline, with no accounts and no telemetry. If one copy
disappears, the others still speak.

**[▶ Listen now / Baixar — project site](https://scorpioncodebr.github.io/cypheraudio/)**
· [Windows installer](https://scorpioncodebr.github.io/cypheraudio/#baixar)
· [Manual](docs/manual.md) · [Manual em português](docs/manual.pt-BR.md)
· [How to help](#how-to-help)

![VOX track list](docs/vox-track-list.png)

*Screenshot of the current app; the interface is being redesigned and
may change.*

**The network, in plain words:** VOX works offline by itself. If you
choose to switch on "Connect to the network" (off by default, never
switched on by an update), your copy starts talking to other people's
copies: catalogs spread from person to person, so a work someone else
added can appear in your library and download — verified piece by
piece — from whoever is online holding it, even after the person who
added it switches off. Nobody owns the network and there is no central
server to take down. Honest limits: a living volunteer network does
not exist yet — the mechanism is built and tested, but today there may
be nobody else online; and some home internet connections (NAT) can
make a node hard to reach directly, which is why replaceable meeting
points exist. See [`docs/network.md`](docs/network.md).

VOX is short on purpose. *Vox* is Latin for "voice," and it is the kind of
nickname people actually say out loud — three letters, one syllable, no
explanation needed once you have heard it. VOX is the sister project of
CypherLibrary, whose nickname is LIV: **LIV keeps the books, VOX speaks
them.** LIV guards written knowledge so it cannot be erased; VOX carries
spoken knowledge so it cannot be silenced — lectures, readings, courses,
and explanations you can listen to while your hands and eyes are busy
with the rest of life.

> **Status: v1.0 denominator complete; post-1.0 hardening ongoing.**
> All 20 denominator slices are built, including the adversarial pass,
> human-use acceptance, hidden rigorous clients, and release
> packaging. Independent post-acceptance checking then found flaws,
> and fixes for them are ongoing — so treat this as complete
> denominator software still being hardened, not as flawless. The
> denominator is listed below and in [`docs/spec-v1.md`](docs/spec-v1.md).
> This is not an audited or widely deployed system: a living
> volunteer network and independent external review are post-1.0
> honest limits.

## Why VOX exists

Access to knowledge is not equal. Where connections are expensive,
phones are cheap and short on storage, and reading long text on a small
screen is a barrier, audio is often the path that actually works: you
can learn while cooking, cleaning, commuting, or working. VOX is
designed for that reality first:

- **Cheap phones first.** Small files, low memory and storage budgets,
  simple screens. Reach over features.
- **Truly offline.** Works play with no connection at all; syncing
  happens when a network is available, never as a condition of use.
- **No mandatory account.** No sign-up, no telemetry, nothing to
  register before you can listen.
- **Small, resumable pieces.** Audio replicates **per chapter**, in
  small verified chunks, so a weak link or an interrupted download
  never means starting over.
- **Portuguese audio is first-class**, not an afterthought: listening
  in your own language, while doing something else, is a primary path.
- **Computer to computer.** Works can move device to device in
  bundles, without depending on a server being up — or allowed. A
  phone cannot make or open a bundle yet: a .zip that reaches one
  opens in the installed app.

## How it works

- **Hash-identified works.** Every work and every chapter is identified
  by a SHA-256 hash of its content (a manifest in canonical JSON), not
  by where it happens to be hosted. If the bytes change, the identity
  changes, and you can tell.
- **Verifiable chunks.** Chapter audio is split into small chunks
  (256 KiB by default), each with its own hash and Merkle proofs, so
  any piece received from anyone can be checked before it is trusted.
- **Signed curator catalogs.** Curators publish catalogs and collections
  signed with Ed25519 keys. A signature proves a catalog came from the
  holder of that key and was not altered — it does not prove the
  content is true, legal, or safe; choosing curators you trust is your
  decision. See [`docs/security.md`](docs/security.md).
- **Volunteer nodes.** Anyone can run a node that serves manifests and
  chunks. Fetching is hash-checked, so a node cannot silently substitute
  different audio: wrong bytes fail verification.
- **Opt-in mesh (installed app).** "Connect to the network" — off by
  default, never switched on by an update — makes your shelf visible
  to other nodes and syncs catalogs automatically in a gossip mesh:
  every 5 minutes your node syncs with several peers in rotation and
  re-serves the third-party catalogs it learns, so a work added by
  someone else appears in your catalog (and downloads, hash-verified,
  from whoever is online holding it) even after they switch off.
  Discovery has no owner: same-network broadcast, a public
  distributed hash table bootstrap, replaceable meeting points anyone
  can run, and manual peer/directory reserve paths. See
  [`docs/network.md`](docs/network.md).
- **Bundles, computer to computer** (a phone cannot make or open one yet; a .zip that reaches a phone opens in the installed app)**.** In the installed app, any work wholly on
  the device has a "Bundle for another device" button on its card, and
  "Import a bundle" receives one — by cable, USB stick, message, or any
  file transfer. Choosing a file only previews it — the work, its real size, and which unpinned works would leave to make room — and you decide; a shelf that moved refuses instead of removing more than was said. Everything is proven before a byte is stored (hashes,
  manifest, transcripts, real audio, the disk cap), a duplicate is said
  so, a partial copy is completed, and neither direction switches the
  network on or announces anything; the file carries neither your name
  nor your key. One bundle, one work, up to about 512 MB — the format's
  own cap, said in the interface; a work past it gets no button that
  would only refuse, its card says both sizes and the real roads left
  (the VOX network, a smaller copy, or separate smaller works). A verified import offers "Listen
  now" beside the success word -- your tap, nothing starts unasked,
  a duplicate is offered too, and a work taken away takes the button
  with it. The command line does the same.
- **Details before the download.** A network work you do not hold
  yet has a "Details" button: one tap fetches only its manifest --
  kilobytes, proven against the work's own code, no audio -- and
  the card shows the description, chapter titles, the sizes the
  download will really charge, a transcript declared in X of N
  chapters, and the duration *declared in the work itself* (an
  approximation whoever created it froze into its hash, refused
  outright when physics says it cannot match the size; the measured
  length replaces it when the audio arrives). The tap is budgeted
  (at most eight holders, thirty seconds), nothing is fetched
  without it (the tap does show your IP and the work asked for to
  the holders tried, the same exposure as a download), a full shelf never deletes audio to keep details, and
  it needs someone online holding the work -- the same condition as
  the download. The catalog format did not change, so older
  installs keep seeing every curator.
- **Play while downloading.** In the installed app, a network work
  starts playing as soon as one whole chapter is here, hash-verified
  and real audio, while the rest keeps downloading; the card names
  the chapters you can already hear, and a chapter still travelling
  is never played in part. A wait never hijacks the player, though:
  if you put something else on, paused on purpose or asked for
  another work meanwhile, the card says the chapter arrived and one
  tap hears it. A single-chapter work therefore waits for
  that chapter -- verified blocks alone do not make an honest
  duration or seek. Downloads run in chapter order and resume.
  Since 1.6.20 each chapter's transcript is fetched and
  hash-verified the moment that chapter's audio closes, so the
  chapter you can already hear is already searchable; words nobody
  serves yet, or that do not fit beside the audio, are asked again
  when the download closes, never promised before they are proven.
  Since 1.6.17 a long single file you add yourself (over
  25 minutes; duration decides, down to a 2 MiB floor, so an hour
  of speech in Opus counts) can be born in parts instead, offered
  ticked in the form: MP3, AAC-ADTS and WAV are cut on frame or
  sample boundaries, and Ogg Vorbis/Opus on page boundaries with
  every page CRC-checked first, all without re-encoding, into
  parts of about
  10 minutes, each playable alone, so the first plays while the
  rest travels. The price is in the same sentence: the work keeps
  the parts, not the single original file -- untick to keep the
  whole file, byte for byte; Ogg parts carry no embedded tags or
  cover. FLAC, M4A and WebM cannot be split here yet and go in
  whole, said plainly; so does one too short or light to be worth
  it, or one that cannot be cut safely (a chained, mixed or
  truncated Ogg, say).
  Since 1.6.18 a transcript added with the file is cut with the
  parts and
  rebased to each part's real clock -- a line crossing a cut is in
  both parts, clipped there, so no part opens mid-sentence with the
  words missing; words, speaker and times survive, comments and
  formatting do not, and unticking keeps the chosen .vtt byte for
  byte. No seam is gapless (a fraction of a second can blur where
  a part begins; Opus stays exact in length, Vorbis loses about
  twenty milliseconds per seam), and cards say "parts",
  never invented chapters. There is still no live volunteer
  network, and NAT limits stand as declared below.
- **A findable network shelf, and honest errors.** Network works
  have their own accent-free search (title, author, curator) beside
  the shelf search, and each card says how many chapters the work
  has and whether a proven transcript is here; once the audio is
  here its duration is measured from the file itself -- exact for
  WAV, FLAC, Ogg, M4A and a WebM that states its clock, marked as
  an estimate where only a bitrate or a recorder's last block can
  be measured, never the manifest's word. The same probe names each
  held chapter's proven format (Ogg Opus is not Ogg Vorbis, MPEG
  Layer II is not MP3, M4A gets no codec word because ALAC wears the
  same boxes), so a browser that cannot play it is named as the
  limit before any dead source can call a whole chapter invalid --
  the chapter keeps its transcript and offers its file to download,
  and an unmeasured or unknown format is simply tried as before.
  WebM audio (Opus or
  Vorbis) is judged by an EBML walk to real audio blocks:
  video-only or mute files are refused, while a WebM carrying
  real audio with video is accepted and plays -- the whole
  file, video included, is what occupies disk and the cap.
  When audio will not play, the advice follows where it came from:
  your own work -- possibly the only copy -- is never told to
  download it again, a shelf track is not treated as a downloadable
  work, and redownloading someone else's work is offered only if a
  holder still exists. Your shelf may also carry a name you chose
  instead of a key code -- optional, signed into your catalog for
  peers to see, and a label only: anyone may pick the same words,
  the key stays the identity, and cards sharing a name say which
  key they are.
- **Chapters, resume, speed, bookmarks.** The player core tracks
  chapters and markers, remembers your position, and supports speed
  control and bookmarks, so listening fits around real life. Both
  players also have a sleep timer (5–60 minutes, counting only while
  playing) that pauses by itself, keeps your place, and since 1.6.19
  keeps the words saying why the sound stopped; places saved under a
  phone clock far in the future cannot evict real ones, and keyboard
  focus survives removing a row or switching transcript parts. On phones, both
  players also answer the lock-screen and headset controls (work and
  chapter shown, play/pause, seek, next/previous), so the phone can
  stay in a pocket while your hands work. The music shelf (site and
  installed app alike) also remembers where you stopped in each
  track and offers it back as "Continue listening", most recent
  first — stored on that device only, never sent anywhere, and a
  finished track never resumes at the credits. Since 1.4.0 the same
  memory covers works from the network in the installed app --
  chapter and position inside it -- and blocking a curator or a
  work is reversible from the interface, never a one-way door.
- **Links to a track and a moment.** "Copy link" in the shelf player
  copies a link that lands whoever opens it on that track, paused
  at that second (`#faixa=<stable track id>&t=<seconds>`, all in the
  URL hash -- no server, nothing sent anywhere, and reordering the
  shelf cannot point an old link at the wrong music). An unplayed
  link never overwrites the receiver's own saved place, and a link
  to a track that is not on the shelf says so instead of playing
  something else.
- **A light version for weak connections.** The public shelf's
  originals run at a median of 109 kbit/s (worst track 363), which a
  throttled prepaid or weak 3G link simply cannot sustain, so the
  site also carries a 40 kbit/s Opus copy of every track that was not
  already that light -- 28 of 30, each pinned by size and SHA-256 in
  `site/shelf.json`, derived only from the hash-verified originals by
  `tools/build_light_shelf.py` (full public domain or CC0 only, same
  policy). The whole shelf drops from 127.5 MB to 45.8 MB on a weak
  connection and every track fits a 50 kbit/s link; the original
  stays the quality version, and the installed app, whose audio is
  already on the device, carries originals only. The curator
  signature in `data/` still records the originals alone -- the light
  copies are reproducible derivations, never claimed as signed.
- **Removals stick, quitting is real, phones fit.** A work you
  removed never comes back on the next sync, corrupt local state
  is quarantined (and can never switch the network on), a slow
  peer cannot hold a sync round hostage, updates never reopen the
  old version still in memory, "Sair do VOX" in the installed app
  actually quits, and the player fits a 360px phone with Brazilian
  music first in the app and search that understands "choro" and
  "orquestra". Since 1.6.1 a chapter file on disk is never trusted
  by size alone: its bytes are proven against the manifest before
  playing, corrupted bytes are rebuilt from verified chunks, and
  seeking no longer rescans the whole shelf. Since 1.6.2, when a
  track ends the next one starts at the beginning (your own tap and
  "Continue listening" still resume exactly), downloads carry the
  composer and title instead of a slug, an audio error shows inside
  the player, an accepted catalog is shown in full instead of being
  cut at 500 works, adding your own audio respects the shelf disk
  cap before writing, and a removal cannot half-happen. Since
  1.6.3, an old signed announcement cannot be replayed over a
  newer one (a dead address stays dead), chapters appear only
  when a work really has them -- on the shelf and in the offline
  player -- and each network form answers beside its own button
  instead of screens away. Since 1.6.4, a captured relay poll
  cannot be replayed to steal a shelf's queue (fresh nonce bound
  to the meeting point, signed status, first answer wins), each
  network card answers beside its own buttons, and adding audio
  shows the real sent percentage, then an honest indeterminate
  phase while the app checks the file.
  Since 1.6.10 the shelf's 2 GiB disk cap is one shared account:
  downloads, transcripts, manifests, audio you add, chapter
  rebuilds and the upload temporary all reserve their room before
  writing, so things happening at once can never overflow the disk
  the cap promises to bound, and a cancel gives its room back.
  The panel says how much of it you use, both sides counted
  (blocks plus the copy that plays); works that arrive by
  themselves from curators you follow are not pinned, so the
  oldest make room first, and the work you are listening to
  never leaves to make room while VOX is open.
- **Searchable transcripts.** Where a transcript exists (WebVTT or SRT),
  you can search the text and jump straight to that minute of audio.
  Since 1.6.5 the installed app does this too, for a network work born
  with a transcript whose verified text is on your device: accent-folded
  search, tap a passage to hear it. Since 1.6.7 your own audio can be born with
  one too: the add-audio form (and `ingest --transcript`) takes an
  optional WebVTT (.vtt) or, since 1.6.8, SRT (.srt) file, checked before anything
  is stored. A UTF-8 .vtt is kept byte for byte (unless the work splits
  into parts, when its words are cut with them, above); an .srt —
  the file a person
  usually actually has — is converted to WebVTT as the work is created
  (indexes, formatting tags and positioning dropped, timings never
  guessed), and the hash in the manifest proves the converted
  transcript stored, replicating with the audio. UTF-8, or the
  Windows-1252 subtitle tools on Windows often save, normalized to
  UTF-8 before the hash so the same words are the same work either
  way; binary or damaged text is refused plainly, never mojibaked. A transcript only
  joins at creation — an existing work never changes identity, so
  adding the audio again with the text is a new work — and no hash
  proves the text matches the audio. The starter shelf tracks have no transcript, so they
  promise none.
- **Downloads you can stop.** Since 1.6.6 a downloading work's card
  offers Cancel download: it stops between verified chunks, fakes
  nothing complete, keeps what is already verified so a new download
  resumes, and automatic sync does not undo your cancel in the same
  session.
  Since 1.6.7 adding audio can be stopped too, beside its progress: an
  interrupted upload is thrown away and never added, and if the
  file had already been sent the page says so plainly instead of
  promising an undo it cannot perform.
- **Offline web player.** An installable player page with no account
  and zero external requests: open it, pick a work, listen. Since
  1.6.6 the public site's page and catalog also open offline after a
  first visit -- the music itself is never downloaded behind your
  back, so an undownloaded track still needs a connection or the
  installed app.

## Quick start

You need Python 3.10 or newer. There are no other dependencies — the
core is standard library only.

```sh
python3 --version            # 3.10 or newer
python3 -m cypheraudio demo --out node-data  # copyright-free demo work
```

Then open `web/index.html` in your browser to play audio in the offline
player.

Add a recording of your own (only audio you have the right to share):

```sh
python3 -m cypheraudio ingest my-recording.wav --title "My lesson" \
    --author "Your name" --license CC0 --out node-data
```

Run a volunteer node so others can fetch verified chunks from you
(`--host 0.0.0.0` is what lets other devices on your network connect;
without it the node answers only on this device):

```sh
python3 -m cypheraudio serve --root node-data --port 8765 --host 0.0.0.0
```

On another device, fetch a work from that node — manifest, chunks,
and transcripts, all hash-verified — then verify and export playable
audio; after the fetch, the origin node can go offline:

```sh
python3 -m cypheraudio fetch http://<node-address>:8765 <work-id> --root node-data
python3 -m cypheraudio verify node-data/manifest.json --root node-data
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir work-audio
```

Other commands cover verifying works, exporting and importing bundles,
and searching transcripts; run `python3 -m cypheraudio --help` for the
current list. A step-by-step guide for non-technical readers is in
[`docs/manual.md`](docs/manual.md) (Portuguese:
[`docs/manual.pt-BR.md`](docs/manual.pt-BR.md)).

## Install without a terminal

**Windows:** download the installer from the project site
(`CypherAudio-Setup-<version>.exe`, sha256 printed beside the
button) and follow the step-by-step wizard in Portuguese — no
administrator rights, no Python to install. It leaves a
"VOX — Áudio" desktop icon; one click opens VOX in its own app
window (never as a browser tab), with a starter shelf of 8 free
tracks already there, playing offline with no step from you.
**Linux/macOS:** download the release zip, unzip it, and
double-click `packaging/VOX-Linux-mac.sh`: VOX starts on your
computer only and opens in your browser. With no Python at all, open `packaging/VOX.html` — the
complete offline player in a single file. Checksums, reproducible
builds, and honest limits: [`docs/release.md`](docs/release.md).

## The v1.0 denominator

v1.0 means complete software, buildable and testable without adoption —
20 slices, 5% each, defined in [`docs/spec-v1.md`](docs/spec-v1.md).
Current honest state: all 20 slices are done (100% of the
denominator below), checked by the test suite, the adversarial pass,
human-use acceptance (install from zero, second node, origin off),
hidden rigorous clients in three personas, and reproducible release
packaging. Independent post-acceptance checking found flaws after
v1.0 was declared; fixing them is ongoing post-1.0 hardening, and no
claim beyond that evidence is made here. Bad days and access budgets are documented in
[`docs/bad-days-and-access.md`](docs/bad-days-and-access.md).

| # | Slice | State |
|---|-------|-------|
| 1 | Hash-identified works and chapters (manifest, canonical JSON, validation) | done |
| 2 | Verifiable chunks (splitting, hashes, Merkle proofs, chunk store) | done |
| 3 | Signing (Ed25519, pure standard library, RFC 8032 vectors) | done |
| 4 | Signed catalog and curator collections | done |
| 5 | Volunteer node protocol (serve/fetch, hash-checked) | done |
| 6 | Audio probing (WAV/MP3/Ogg duration, rate, channels; bitrate planning) | done |
| 7 | Play-while-downloading scheduler and resumable downloads | done |
| 8 | Player core (chapters/markers, resume position, speed, bookmarks) | done |
| 9 | Searchable transcript with jump-to-minute (WebVTT/SRT) | done |
| 10 | Device-to-device bundles (export/import, fully hash-verified) | done |
| 11 | Command line (demo, ingest, serve, fetch, verify, bundle, transcript search) | done |
| 12 | Installable offline web player (no account, no external requests) | done |
| 13 | Starter commons catalog with provenance (nothing copyrighted bundled) | done |
| 14 | Manuals (English and Portuguese) and security-review package | done |
| 15 | Bad-days behaviour suite (corruption, offline node, partial downloads, storage pressure, clock skew — emulated, labelled as emulation) | done |
| 16 | Accessibility and low-end budgets verified by tests | done |
| 17 | Adversarial pass and fixes | done |
| 18 | Human-use final acceptance (install from zero by the manual only, second node, origin off, work accessible and hash-verifiable, visible aesthetics) | done |
| 19 | Hidden rigorous clients (three personas) and fixes | done |
| 20 | Release packaging, site, and final verification | done |

## Honest limits

- **A living volunteer network is a social fact, not a software
  claim.** Since 1.1.0 the installed app ships the opt-in mesh
  (announce, discover, gossip-sync catalogs, verified download,
  capped serving); whether many people switch it on is adoption, and
  the catalog can converge while a work's audio still waits for a
  holder to come back online. Carrier-grade NAT can make a node
  undialable without a meeting-point relay; no meeting point is
  configured by default and none is ours. See
  [`docs/network.md`](docs/network.md).
- **Independent external review is post-1.0.** Until then, treat the
  cryptography and protocol as unreviewed by outside experts. The
  security-review package in [`docs/security.md`](docs/security.md) and
  the threat model in [`docs/threat-model.md`](docs/threat-model.md)
  exist to make that review possible — and to state plainly what is
  not protected.
- **Audio is heavier than text.** That is why replication is per
  chapter and chunks are small; even so, storing and moving audio costs
  more than storing and moving books, and cheap-phone budgets shape
  every design choice here.
- **Recording copyright needs care.** A recording can be protected even
  when the underlying text is public domain. VOX never bundles
  copyrighted audio; bundled shelf recordings are full public domain
  or CC0, with provenance recorded per work. When you ingest or share
  audio, share only what you have the right to share.
- **No physical-hardware claims.** Behaviour on real cheap phones,
  real weak networks, and real device-to-device radios is emulated and
  labelled as emulation in tests; it is not field-proven.

## How to help

You do not need to be a programmer. Concrete ways to help, smallest
first:

- **Test the installer** on a real Windows computer and report what
  happened (worked / failed / confusing), with your Windows version.
  This is the single most useful report right now.
- **Run a node:** install VOX, switch on "Connect to the network", and
  leave it running sometimes. A living network is made of people doing
  exactly this — today it barely exists, and every node counts.
- **Record or donate audio** that is **full public domain or CC0
  only** (never CC BY or other licenses): read a public-domain text
  aloud, or point to a recording whose public-domain/CC0 status you can
  document. Provenance matters — say where it came from and why it is
  free. A recording can be protected even when the text is not.
- **Translate** the manual or the interface, starting with the
  Portuguese/English pair, or review a translation for plain language.
- **Improve the help:** if a step in the manual confused you, that is a
  bug in the manual — open an issue saying where you got stuck.
- **Code:** see [`CONTRIBUTING.md`](CONTRIBUTING.md) and the
  [good first issues](https://github.com/ScorpionCodeBr/cypheraudio/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## Documentation

- [`docs/manual.md`](docs/manual.md) — install-from-zero manual
  (Portuguese: [`docs/manual.pt-BR.md`](docs/manual.pt-BR.md))
- [`docs/network.md`](docs/network.md) — the opt-in mesh: gossip
  convergence, ownerless discovery, trust policy, honest limits
  (Portuguese: [`docs/network.pt-BR.md`](docs/network.pt-BR.md))
- [`docs/spec-v1.md`](docs/spec-v1.md) — v1.0 specification and denominator
- [`docs/security.md`](docs/security.md) — security-review package
- [`docs/threat-model.md`](docs/threat-model.md) — adversaries, mitigations,
  residual risks
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — how to help and run the tests
- [`SECURITY.md`](SECURITY.md) — how to report a security problem

## License

MIT. See [`LICENSE`](LICENSE).
