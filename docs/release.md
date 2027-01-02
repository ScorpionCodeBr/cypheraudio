# VOX release packaging

*Knowledge no one can silence.* Portuguese: [`release.pt-BR.md`](release.pt-BR.md).

## For non-technical users (no terminal)

1. **Windows:** download `CypherAudio-Setup-<version>.exe` from the
   project site (the sha256 is printed beside the button) and follow
   the step-by-step wizard in Portuguese. No administrator rights, no
   Python to install, no account: everything VOX needs is inside the
   installer, including a starter shelf of 8 full-public-domain/CC0
   tracks. It leaves a "VOX — Áudio" icon on the desktop and in the
   Start Menu; one click opens VOX in its own app window — titled
   "VOX — Áudio", no address bar, no tabs, never a browser tab —
   on this computer only, with no black terminal window and no
   terminal step at all: the starter shelf is already seeded and
   appears ready to hear on first run. Installing a newer
   version over the top preserves your data, and uninstalling removes
   the program and shortcuts but preserves your data folder
   (`%LOCALAPPDATA%\CypherAudio`). The installer is unsigned, so
   SmartScreen may warn on first launch ("More info" → "Run anyway");
   the printed sha256 verifies the exact bytes.
2. **Linux/macOS:** download the release archive
   (`cypheraudio-vox-<version>.zip`), unzip it, and double-click or
   run `packaging/VOX-Linux-mac.sh`.
4. **No Python at all:** open `packaging/VOX.html` in any browser. It is
   the complete offline player in a single file — demo tones, your own
   audio files, chapters, speed, bookmarks, transcripts — with zero
   external requests.
4. Closing the app window on Windows leaves the player running
   quietly, and the next click on the icon reopens the window (or
   brings it to the front if it is already open). To actually quit,
   press "Sair do VOX" ("Quit VOX") in the installed app's own
   section: VOX closes for real, and the icon opens it again.
   Installing an update or uninstalling also closes the running
   VOX first, so no old version stays alive in memory. On
   Linux/macOS, close the launcher window (or press Ctrl+C in it).

The small archive does not carry the ~122 MB music-shelf audio; the
shelf plays on the project site, and the `-full` archive
(`--with-audio`, below) carries every track for fully offline listening.
Every shelf recording is full public domain or CC0, with source and
license shown on its card.

## Why the Windows app window is Edge in app mode

An installed app must open in its own window — if it dumped you
into your browser, you would not need the app. On Windows the
launcher therefore opens `msedge.exe --app=<player-url>`: a
window of its own titled "VOX — Áudio", with no address bar, no
tabs and no favorites, and a dedicated `--user-data-dir` inside
the VOX data folder (`%LOCALAPPDATA%\CypherAudio`), so it shares
no profile, cookies or history with your everyday browsing. A
second click on the icon brings that window to the front, or
reopens it if you closed it. Edge ships with Windows 10/11 and is
found at its standard install locations; only when no Edge exists
does the launcher fall back to the default browser, and that
fallback is written to `vox.log` in the data folder — never
silent.

The alternatives, and why they lost:

- **WebView2** would embed the player in a native shell, but it
  needs the WebView2 runtime as an extra component: either a
  download during install (breaking the fully-offline installer)
  or tens of megabytes more inside it, plus native glue code to
  maintain. Edge app mode reuses the engine already on the
  machine.
- **tkinter** (a native Python GUI) is not included in the
  embeddable Python the installer bundles, so it would mean
  shipping a different, larger Python and rewriting the player
  as a second interface to keep in sync with the web player.
- **The default browser** is what this replaced: an address bar,
  tabs and favorites around the player, mixed into your everyday
  browsing. It remains only as the logged fallback above.

Honest limit: the window is still rendered by Edge's engine, so
it is an app window, not a separately compiled native program;
what you get is exactly the own-window, no-browser-chrome
behaviour, with the player itself unchanged.

## Verifying a download

`SHA256SUMS.txt` ships next to the archives. On Linux/macOS:
`sha256sum -c SHA256SUMS.txt`. On Windows PowerShell:
`Get-FileHash cypheraudio-vox-<version>.zip`. The hash must match the
line in `SHA256SUMS.txt` exactly; if it does not, do not run it —
download again. Each archive also contains `RELEASE-MANIFEST.json`
with the SHA-256 of every file inside it.

The installed app (and the shelf page inside an archive) never prints
its own installer's size or SHA-256: inside the .exe those numbers can
never be exact, because they exist only after it is built around the
page. It shows the installed version and links the official site,
where each installer's exact bytes and fingerprint live beside the
download; the builder refuses a page whose download section it cannot
swap exactly once, so stale pins cannot ship again.

## Building the release (reproducible)

Standard library only, no network:

```sh
python3 packaging/build_release.py              # dist/*.zip, *.tar.gz, VOX.html, SHA256SUMS.txt
python3 packaging/build_release.py --with-audio # -full archives incl. site/audio
node packaging/verify_site.mjs                 # in-page play harness (stub DOM emulation)
```

Builds are deterministic — sorted entries, fixed timestamps,
permissions and owners — so building twice from the same tree produces
byte-identical archives with identical SHA-256. Anyone can rebuild and
compare against the published checksums.

The archive is an allowlist (code, `web/`, site pages, docs, packaging,
tests, tools, README/LICENSE). It never contains `.git`, caches,
`node-data/`, secrets, or personal data.

## Versioning discipline

Every published release bumps the version successively, as
programmers do (semantic versioning): patch for fixes
(1.1.0 -> 1.1.1 -> ...), minor for features, major for breaks.
Different software is never republished under the same version
number or file name. Version 1.1.1 is the security-fix and
premium-redesign release on top of the 1.1.0 opt-in network; the
1.1.0 installer bytes announced during development were never the
published download. Version 1.2.0 is the modern visual identity:
clean white and deep plum near-black, brass only as a fine accent,
contemporary sans typography — no cream, beige or aged-paper tones
(owner's direction, 2026-12-17). Version 1.3.0 adds resume to the
music shelf: the site and the installed app remember where you
stopped in each track (this device only, keyed by the track's
verification hash) and offer it back as "Continue listening", most
recent first, one tap to resume, dismissable, finished tracks
cleared. Version 1.4.0 extends that memory to network works in the
installed app (chapter + position, this device only), fixes the
player around them (play resumes the work instead of starting the
shelf, previous/next walk chapters, language switch and the
lock-screen keep the work's name, the chosen language persists),
and makes blocking reversible: blocked curators and works stay
listed, named, with an unblock button. Version 1.5.0 adds
shareable deep links to a shelf track and moment: "Copy link" in
the player, the whole link in the URL hash
(`#faixa=<stable track id>&t=<seconds>`, no server), opening one
loads the track paused at that second without touching the
receiver's saved resume place until they play or seek, invalid or
past-the-end links say so plainly, and network works get no copy
control rather than a dead loopback link. Version 1.6.0 is a
technical-hardening release from a full audit: the network honours
removals for good (a removed starter or auto-downloaded work never
resurrects, and known tracks are recognised without re-reading the
audio), readers work on locked snapshots, a dripping peer hits a
deadline instead of holding a sync round, switching the network
off or on survives a full disk, and corrupt local state is
quarantined and sanitized -- it can never switch the network on.
On Windows, the installer and uninstaller close only the VOX
inside the install folder, the launcher proves app and version
before reusing a running process (an update never reopens old
code), "Sair do VOX" in the app is a real, guarded exit, error
pages are Portuguese, and an abusive Range header gets a clean
answer. The player fits a 360px phone (secondary controls behind
"Mais"), the installed app shows its version and the official site
instead of a dead download offer, Brazilian music leads its shelf,
one tap plays the shelf, external links never expel you from the
app window, and search understands "choro", "brasileira" and
"orquestra". Version 1.6.1 is a patch fixing
materialized chapter audio: an existing chapter file is no longer
trusted by size alone -- the first access in a process proves its
bytes against the manifest's chunk hashes (a digest recorded at
materialization stands in only when a chunk is missing locally),
bytes that fail are rebuilt from hash-verified chunks or refused,
never served, and later requests pay one stat. Parallel Range
requests during a rebuild share a per-work lock, unique temporary
names and an atomic rename instead of crashing on each other's
rename, the file is measured through the open handle, abusive
Range headers on the network path get a clean 400, the shelf-wide
disk scan runs only when bytes are about to be written (measured
median 482.27 ms per request with 4,000 files before, 0.27 ms
cached after), and playing one chapter touches only that chapter.
No interface change, no new audio, network still off by default.
Version 1.6.2 is a patch from rigorous hidden-client review:
auto-advance after a track ends starts the next track at 0 instead
of landing in its saved middle (an explicit card tap and Continue
listening still resume exactly), card and player downloads name
composer and title in the page language, sanitized for real
filesystems, and the audio error line lives in the fixed player,
clears when something plays and follows the language. Behind it,
an accepted signed catalog is shown in full (the anti-abuse bounds
stay at ingest), adding your own audio hashes and validates before
writing and reserves chunks plus the playable copy against the
real shelf cap -- refusing in plain Portuguese and storing nothing
when it does not fit -- and removal shares the per-work lock and
persists your decision before deleting bytes, so it cannot
half-happen. No new audio; the opt-in network stays off by default,
there is still no live volunteer network, and NAT limits are
declared in the network docs.
Version 1.6.3 is a patch from rigorous hidden-client review: per
identity, a high-water mark of the newest announcement ever
accepted now refuses a strictly older signed announcement before
anything mutates, at the node and at the meeting point, so a
replayed old announcement cannot bring a dead address back (the
wire format is unchanged; within one second last writer wins, as
declared). Chapters appear only when they exist: the shelf text is
conditional and names the real place, a really chaptered work shows
its chapters in full on its card, first included, and the offline
player shows no fake "chapter 1 of 1" or dead buttons for a whole
file. Each network form (add audio, peer, meeting point, directory)
answers beside its own button, as state the status poll never
overwrites. No new audio; the opt-in network stays off by default,
there is still no live volunteer network, and NAT limits are
declared in the network docs.
Version 1.6.4 is a patch from rigorous hidden-client review: relay
proofs are single use -- a current node signs a fresh random nonce
and the meeting point's own run name into every poll, the point
spends the nonce on first use and refuses legacy proofs for an
identity once it has polled with a nonce there, the respond status
is signed and the first answer wins, so a captured poll can no
longer steal a shelf's queue (legacy sides stay replayable inside
the window, as declared in the network docs). Each network card
and curator action answers beside its own buttons, as state the
status poll never erases, with a closeable notice when the action
removes the card; adding audio shows the browser's real sent
percentage, then an indeterminate bar while the local app checks
and stores the file -- nothing is invented. No new audio; the
opt-in network stays off by default, there is still no live
volunteer network, and NAT limits are declared in the network docs.
Version 1.6.5 brings the verified transcript to the installed app:
transcripts already replicated as hash-verified chunks, but nothing
local could reach them. The status now names, per work, the chapters
whose declared transcript is on this device and proven against the
manifest hash, a local endpoint serves the exact WebVTT only after
re-verification (an honest Portuguese 404 otherwise), and the player
shows a Transcrição control for such a work -- timed passages,
accent-folded search over the whole chapter, tap a passage to hear it
from there, the passage being heard marked, cue words never markup.
Only a network work born with a transcript can show one; the starter
shelf tracks have none and promise none. No new audio; the opt-in
network stays off by default, there is still no live volunteer
network, and NAT limits are declared in the network docs.

Version 1.6.6 lets you cancel a network download and gives the public
site an honest offline shell. While a work downloads, its card offers
Cancel download instead of Download: the download stops cooperatively
between verified chunks (a request already in flight finishes or times
out, and the card says so), nothing is pinned or faked complete, the
verified chunks already held stay so downloading again resumes where it
stopped, and automatic sync does not quietly undo your cancel in the
same session. On a phone, after the first visit, the site's page and
catalog open with no connection, and the browser may offer to keep VOX
on the home screen. The music is not downloaded behind your back:
listening to a track you have not downloaded still needs a connection,
or the installed VOX with its starter shelf. A downloaded track is a
plain file and was always offline. Online you always get the current
site -- the kept copy is used only when the network does not answer,
and the installer and the audio are never served from that copy. The
installed app registers no service worker at all. No new audio; the
opt-in network stays off by default, there is still no live volunteer
network, and NAT limits are declared in the network docs.

Version 1.6.7 lets your own audio be born with its transcript and
lets you cancel an upload honestly. The add-audio form (and
`ingest --transcript`) takes an optional WebVTT (.vtt) file, checked
before anything is stored -- UTF-8, real WebVTT, at least one spoken
line, one chapter's size -- with its hash in the manifest and its
exact bytes replicating with the audio, so search and tap-to-hear
work for your own work exactly like a downloaded one. A transcript
only joins at creation: an existing work never changes identity, so
adding the audio again with the text is a new work, and the hash
proves the bytes chosen, never that the text matches the audio. The
upload progress now offers Cancel upload beside it: while the file
is still sending, an interrupted upload is thrown away and never
added (naming the one race a tap cannot rule out); once the file is
sent and the app is checking it, the page says plainly that the add
may still land instead of promising an undo it cannot perform. The
transcript rides in the same single request, so cancelling stops the
whole thing the same way. A catalog this shelf already holds is no
longer re-verified and rewritten every sync round -- skipped only on
a hash of the whole stored catalog, so one changed byte still takes
the full signature path. No new audio; the opt-in network stays off
by default, there is still no live volunteer network, and NAT limits
are declared in the network docs.

Version 1.6.8 welcomes the transcript file a person usually
actually has: SRT (.srt), in the add-audio form and in
`ingest --transcript`, beside the WebVTT of 1.6.7. A .vtt is still
kept byte for byte, so no existing work and no identity a .vtt
would have produced changes. An .srt is converted to WebVTT
deterministically as the work is created, before any hash exists:
index lines, formatting tags and positioning dropped, cues sorted,
spoken markup escaped back into words, timings read exactly as
written and never guessed -- a malformed or backwards timing
refuses plainly and stores nothing. The manifest hash therefore
proves the converted transcript that is stored and replicates with
the audio, verifiable by everyone, and never that the text matches
the audio. UTF-8 only, the same size and spoken-line gates both
ways in, and the form checks the file before a byte of audio is
sent. No new audio; the opt-in network stays off by default, there
is still no live volunteer network, and NAT limits are declared in
the network docs.

Version 1.6.9 plays while it downloads, chapter by verified
chapter: in the installed app a network work starts as soon as one
whole chapter is here, hash-verified and real audio, the card names
the chapters you can already hear, and a chapter still travelling is
never played in part -- a single-chapter work waits for that chapter,
said plainly. Four flaws rigorous clients found in 1.6.8 are fixed
with it: a title or author with no spaces can no longer stretch the
page off a cheap phone; the five-second refresh rebuilds nothing
when nothing changed and gives keyboard and screen-reader focus back
to the same work and action when something did, a chapter that just
arrived included; adding your own audio no longer defaults to
claiming public domain, and the license choices speak both languages
while the stored words stay fixed; and a WebVTT transcript whose
minutes pass 99 without hours (125:30.000, an audiobook past two
hours) is accepted by the app as the browser already accepted it,
with every other timing gate unchanged. The installed app also names
its own version correctly again. No new audio; the opt-in network
stays off by default, there is still no live volunteer network, and
NAT limits are declared in the network docs.

Version 1.6.10 keeps the network shelf's 2 GiB disk cap in one
shared account. Before, each writer measured the disk on its own
and then wrote, so a download, an add-audio and a chapter rebuild
that each fitted alone could overflow the cap together; a fetched
manifest was never billed at all, and the upload temporary (up to
a gigabyte) sat outside the cap. Now every writer -- a download's
audio and transcript chunks, a fetched manifest, local ingest for
audio you add and the starter shelf, the playable copy a chapter
rebuild writes, and the upload temporary while it exists --
reserves its room atomically before writing, against the bytes on
disk plus every reservation in flight. A cancel, a refusal or a
failure gives its room back, the temporary's bytes become the
playable copy's room so the shelf never holds the audio three
times at once, unpinned downloads still make room first, and a
refusal says so plainly in Portuguese and stores nothing it
promised not to. Catalogs, state and proof sidecars stay bounded
metadata outside this cap, and the account is in-process: a second
process on the same data folder is outside it. No new audio; the
opt-in network stays off by default, there is still no live
volunteer network, and NAT limits are declared in the network
docs.

Version 1.6.11 is an interface patch from rigorous hidden-client
review, with no production Python change. A transcript passage that
claims to be past the end of the audio now says so in both languages
-- where the passage says it is and where the audio ends -- instead
of silently clamping to the last second; the player clock gains
hours (2:05:30, not 125:30); adding audio successfully empties the
form and restores the safe license default while a refusal or cancel
keeps every choice, and choosing a file suggests its name as the
title without overwriting typed words; and the browser WebVTT gate
mirrors the app exactly. When audio will not play, the advice now
follows where it came from: your own work, possibly the only copy,
is never told to download it again, a shelf track is not treated as
a downloadable work, and redownloading someone else's work is
offered only if a holder still exists. Network works get their own
accent-free search that the five-second refresh cannot interrupt,
and each card names the chapter count and a proven transcript only
when the local status sends them; it sends no duration for a network
work yet, so none is invented. No new audio; the opt-in network
stays off by default, there is still no live volunteer network, and
NAT limits are declared in the network docs.

Version 1.6.12 lets real MP3 chapters through the audio gates: the
head is not the file. The probe demanded an MP3 frame chain end
exactly where the bytes it was handed ended, and every gate hands
it only a head -- so a chapter over 1 MiB was refused when you
added it, a network MP3 over 64 KiB proved its hash and was still
refused or never promised as playable, and an ID3v2 cover-art tag
larger than the head refused it a second way. A window is now
judged as a window, strictly inside it: the chain must consume it
whole, at least two complete frames, ending only on a frame
boundary, inside a validated frame that fits the real file, or
inside a possible header of the same stream; an unseen remainder
too small for the next header is proven truncation and is refused.
The gates skip the ID3v2 tag by offset instead of growing the
window, and behind a tag only MP3 passes, because the file is
served as MP3. A duration the window cannot know is not invented:
it keeps the bitrate it measured, so 32 kbit/s speech is no longer
born four times shorter, and WAV and FLAC measure against the
real total. The strict whole-file probe is unchanged. Honest
limits: a sanity window never proves the tail (the hash proves
the bytes), M4A/AAC recognition stays shallow, and a WAV data
chunk behind huge metadata past the window is refused. No new
audio; the opt-in network stays off by default, there is still no
live volunteer network, and NAT limits are declared in the network
docs.

Version 1.6.13 probes AAC and M4A for real and shows a measured
clock on the network card. A bare `ftyp` or two ADTS sync bytes used
to be enough for junk, a HEIC photo, or a DRM file to be born a
catalogued work that never plays, while a real M4A or AAC got no
measured duration. AAC must now walk its ADTS frame chain like MP3
(a window cut only inside a validated frame or its possible header,
bitrate measured), and M4A its ISO-BMFF boxes: a coherent `ftyp`,
non-audio brands refused, every box fitting the real file, a head
needing `mdat` or `moov` in sight because a recorder's `moov` sits
at the end, duration from `mvhd` when it is in hand. The shallow
shortcuts in the gates are gone, and the CLI and manuals stop
claiming AAC/M4A are unreadable. The status also measures the audio
actually held here -- never the manifest's declared length -- once
per chapter, cached, a few new chapters per poll so a big shelf
never freezes the first answer: exact from sample counts or `mvhd`,
estimated and marked with ≈ for a longer MP3, Ogg, or AAC, unknown
stays unknown (catalog-only, partial, corrupted, or a `moov` past
the window), and the card shows the clock, hours once there are
hours, no badge at all for an unknown. Honest limits: container and
chain sanity is never a decoding promise, a video brand or ALAC can
pass at head level, and a sanity window never proves the tail (the
hash proves the bytes). No new audio; the opt-in network stays off
by default, there is still no live volunteer network, and NAT
limits are declared in the network docs.

Version 1.6.14 reads the exact clock at the end of the file and
makes the player keep its work. A long Ogg (Vorbis or Opus) no
longer wears an estimated duration: the final pages are read by
offset as a CRC-checked chain of the same stream ending exactly
at the end of the file, Opus pre-skip subtracted, and a recorder's
M4A whose `moov` sits last finally gets its exact `mvhd` clock from
a few small bounded reads, media never loaded. Every doubt --
chained stream, truncated tail, junk glued on, an absurd granule
or `mvhd`, a box flood -- keeps the honest estimate or no clock at
all, so MP3 and AAC still wear their ≈ and an exact duration never
does. AAC behind an ID3 tag was investigated and left out on
evidence: the common encoder will not write one into ADTS, and no
browser here can prove the glued result plays. In the player, a
finished network work is now a real finished state -- Play no
longer silently starts the first shelf track -- removing or
blocking the work that is playing stops the sound and its resume,
the step buttons name chapters and disable honestly at the ends,
and AAC is pickable in both file pickers. Honest limits: container
and chain sanity is never a decoding promise, and a sanity window
never proves the middle of a file (the hash proves the bytes). No
new audio; the opt-in network stays off by default, there is still
no live volunteer network, and NAT limits are declared in the
network docs.

Version 1.6.15 reads a Windows-1252 transcript as its words and
empties the empty player. Subtitle tools on Windows very often save
Portuguese in Windows-1252/Latin-1: valid UTF-8 still always wins
(a UTF-8 .vtt byte for byte), only plausible Windows-1252 text falls
back, normalized to UTF-8 before any hash, so the same words in
either encoding are the same work; binary, UTF-16, damaged or
truncated UTF-8 are refused plainly, never mojibaked, in the form
pre-check, the app backend and the command line alike -- the form
sends the original bytes and the app stays the gate. The hash proves
the stored transcript, never that the text matches the audio. In the
player, removing the work being heard now also clears the cover
initials, the download link and the lock screen, the seek bar fits a
finger (48px), one chapter wears no chapters badge, and a generated
shelf name is said as curation in your language, a chosen name never
touched. Honest limits: UTF-16 is still refused with instructions,
and a file whose only accented character is the damaged one reads as
the Windows-1252 text those bytes also honestly are. No new audio;
the opt-in network stays off by default, there is still no live
volunteer network, and NAT limits are declared in the network docs.

Version 1.6.16 reads WebM audio and stops losing your place to a
slow connection. WebM (Opus or Vorbis, including a browser
recorder's file with no stated length) is judged by a bounded EBML
walk to real audio blocks, never by its name: video-only, mute,
forged or truncated files are refused plainly, a stated clock must
answer to the blocks, and Matroska stays out, documented. A WebM
carrying real audio together with video -- a recorded talk -- is
accepted, as with M4A, and plays; the whole file, video included,
is what occupies your disk and the shelf cap, so audio alone
travels farther. Both pickers offer .webm and the format advice
names it. In the player, a seek made on a slow connection is no
longer thrown away, a dismissed "continue listening" stays
dismissed, keyboard focus and Escape behave, the speed you chose
is remembered, repeated taps on a remote work make one wait, the
lock-screen stop pauses in place instead of erasing your resume,
a paused sleep timer says so, a slow clipboard writes once and
never speaks about a track you left, and a missing form field
receives the focus. Honest limits: container and block sanity is
never a decoding promise, frames are not decoded here, and a
single-chapter long work still waits whole. No new audio; the
opt-in network stays off by default, there is still no live
volunteer network, and NAT limits are declared in the network
docs.

Version 1.6.17 lets a long file be born in parts, and keeps the
phone inside VOX. A single file you add yourself that is over
25 minutes and over 16 MiB is offered, ticked in the form, split
without re-encoding -- MP3, AAC-ADTS and WAV cut on frame or sample
boundaries into parts of about 10 minutes, each playable alone, a
fresh Xing header per MP3 part -- so whoever downloads it hears the
first part while the rest arrives. The price is in the same
sentence: the work keeps the parts, not the single original file;
untick to keep it whole, byte for byte. Ogg, FLAC, M4A and WebM
cannot be split here yet, a file with a transcript goes in whole
for now, and too short, too light or unsafe to cut is said plainly
beside the success word, in your language. An MP3 seam is not
gapless, and cards say parts, never invented chapters. On a cheap
phone the back button now stays in VOX (an author page is a history
entry and the shelf place is restored), a slow connection says it
is loading the audio instead of sitting silent, English is not cut
off at 360px, and the empty player's dead controls are disabled.
No new audio; the opt-in network stays off by default, there is
still no live volunteer network, and NAT limits are declared in
the network docs. Unsigned installer, SmartScreen explained on the
site; Windows was not run here.

Version 1.6.18 cuts the words with the parts, and gives the cheap
phone its screen back. A transcript added with a long file no
longer keeps it whole: each part is born with its own words on its
own real clock, a line crossing a cut stays in every part it is
spoken in, clipped there, so no part opens mid-sentence with the
words missing. Words, speaker and times survive; comments and
formatting do not, and the form says so under the ticked box --
untick to keep audio and transcript whole, byte for byte. Words
that cannot be cut safely keep the work whole, said plainly, and
the result names how many parts carry words, from the backend's
own count. The transcript panel says part on a split work, never
an invented chapter. On a cheap phone the empty player is a slim
invitation instead of a third of the screen, every search has a
clear button and the dead end has a door back to the whole shelf,
opening an author puts the author on the screen with the focus,
sideways the playing player takes about a third of the height, and
a long continue-listening title no longer widens the page. No new
audio; the opt-in network stays off by default, there is still no
live volunteer network, and NAT limits are declared in the network
docs. Unsigned installer, SmartScreen explained on the site;
Windows was not run here.

Version 1.6.19 survives long use and a wrong clock. Places saved
while a phone clock ran far into the future no longer evict every
real place after the clock is corrected; a day of skew is still a
clock, more is treated as corruption. The local network status is
asked one request at a time, so a slow answer cannot repaint stale
works over fresh ones, and a pocketed, hidden screen owes no polling
-- it refreshes when it comes back. When the sleep timer stops the
sound, the words explaining why stay on screen until sound returns.
Removing a focused continue-listening row or switching transcript
parts keeps keyboard and screen-reader focus in place instead of
restarting the page, the track now playing is announced politely,
and arrow keys stay the page's until something is chosen. In the
offline player the clock follows the finger while dragging, and
browser shortcuts with Ctrl, Meta or Alt are never swallowed. No
new audio and no backend change in this version; the opt-in network
stays off by default, there is still no live volunteer network, and
NAT limits are declared in the network docs. Unsigned installer,
SmartScreen explained on the site; Windows was not run here.

Version 1.6.20 brings each chapter's words with that chapter. A
chapter's transcript used to be asked for only after the last audio
byte of the whole work, so a chapter already playing could not be
searched; now it is fetched and hash-verified the moment that
chapter's audio closes -- downloaded just now, already held on a
resume, or shared with another chapter -- and the transcript
control appears by itself while the rest travels. The words never
steal the shelf room the audio reserved: one that does not fit, or
that nobody serves yet, is asked again when the download closes,
and is never promised before it is proven against the manifest
hash. Cancelling writes nothing after the choice and keeps the
ready chapter and its words, and a corrupted transcript chunk is
healed instead of trusted by name forever. One honest cost: a
transcript nobody serves can pay peer timeouts before the next
chapter's audio, as a missing audio chunk already could. No new
audio; the opt-in network stays off by default, there is still no
live volunteer network, and NAT limits are declared in the network
docs. Unsigned installer, SmartScreen explained on the site;
Windows was not run here.

Version 1.6.21 makes one download attempt remember its sources.
Before, a fast "I do not hold those words" could demote the peer
that had just served verified audio, so the next chapter paid hung
peers first; a relay that was serving everything still came after
every direct timeout, chunk after chunk; and a transcript nobody
serves repaid every hung peer and relay once per chapter and again
at the close. Now sources that served hash-verified bytes in this
attempt are asked first, fresh peers and relays next, and sources
that failed slowly last -- optional words skip the slow ones, while
required audio never does, because a slow source may be the only
holder. A fast refusal cools nobody. When the download closes,
slowness is forgotten once, so a peer that came online during a
long download still counts, and each hung source is repaid at most
once in that sweep. Honest limits: the first hung failure of each
source still costs its whole timeout, and a live peer on a very
slow link can be cooled for the words until the close. No new
audio; the opt-in network stays off by default, there is still no
live volunteer network, and NAT limits are declared in the network
docs. Unsigned installer, SmartScreen explained on the site;
Windows was not run here.

Version 1.6.22 stops the installed app from ever showing its own
installer's size or SHA-256. Inside the .exe those numbers can never
be exact -- they exist only after it is built around the page -- so
the shipped 1.6.21 page measurably carried the previous release's
bytes and hash under the new name, shown until the script ran and
for good if it never did, beside a download link that does not
travel inside. The payload builder now swaps that section for an
honest installed one: the version being built, stamped on the page,
plus the official site, the one place exact pins can live; a page it
cannot swap exactly once refuses to build. The release archive's
shelf page gets the same generated section. The public site keeps
each installer's exact bytes and fingerprint and now tells you how
to check them with Get-FileHash before opening the file. The package
cap takes one documented 32 KiB step (788,912 bytes measured, 212
to spare before this slice; no quality cut to fit). Honest limits:
checking a hash still takes PowerShell, the .sha256 sidecar is not
linked from the page, and a raw repository file copy still carries
the site section until the script runs. No new audio; the opt-in
network stays off by default, there is still no live volunteer
network, and NAT limits are declared in the network docs. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.23 lets a person name their own shelf. Until now every
shelf showed only its generated key code ("Prateleira VOX" plus eight
hex digits), so a person following several shelves had nothing human
to tell them apart by. The network section now has an optional name
-- up to 64 visible characters under the catalog's own display rules,
so no invisible or control characters can disguise what others read,
and the generated key-code shapes cannot be typed by hand, because
that would read as another key's own shelf. The name rides only the
signed own catalog (announcements carry no name, so older peers stay
untouched), empty returns to the generated name, and choosing a name
with the network off touches no network. A name is a label, never an
identity: the interface says so in Portuguese and English -- peers
see it, it proves nothing, anyone may pick the same words -- the
curator list always shows the key fragment beside the name, cards
whose curator name is shared by another key say which key they are,
and following and blocking stay keyed by the key. A hand-mangled
config name never gets signed, and a disk that refuses the save
refuses the change whole. Honest limits: whoever already held an
older catalog may see the old name until they sync again, and a name
can still imitate words another person chose -- the key fragment is
the check. No new audio; the opt-in network stays off by default,
there is still no live volunteer network, and NAT limits are
declared in the network docs. Unsigned installer, SmartScreen
explained on the site; Windows was not run here.

Version 1.6.24 lets a long Ogg book be born in parts too, and makes
every network card say which key it is. Ogg Vorbis and Opus now cut
on page boundaries without re-encoding: every page is walked and
CRC-checked, a cut lands only where no packet continues, headers are
rebuilt with a minimal comment, and chained, multiplexed, truncated
or lying streams go in whole. The price, declared on screen and in
the manuals: parts carry no embedded tags or cover, and no seam is
gapless -- Opus parts measured exact in sample count, Vorbis about
twenty milliseconds missing per seam. Hidden-client testing of the
shipped 1.6.23 also reproduced a hostile client signing another
key's generated shelf name and being shown with no key at all; now a
generated shape that is not the signing key's own is shown as that
key's generated name, a long remote name is cut for the screen (the
signed catalog re-served to peers is never rewritten), every card
carries the key fragment, invisible twins count as the same words,
and Enter saves the shelf name, peer and meeting point. Honest
limits: words another person chose can still be imitated -- the key
fragment is the check; FLAC, M4A and WebM still go in whole. No new
audio; the opt-in network stays off by default, there is still no
live volunteer network, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.25 tells the phone the truth. The download section
offered only Windows, so a person arriving on a cheap phone -- the
very reader VOX is designed for -- concluded VOX was a computer
program, while the installable page and its offline shell already
existed. A phone card now says, in Portuguese and English, that you
listen right there with no account, that the browser menu may add
VOX to the home screen (the words change from browser to browser,
and not every browser offers it -- no install prompt and no specific
phone system is promised), that after the first visit with a
connection the page and catalog open offline in that browser, that
the music itself does not come along, that a downloaded track is a
file of your own offline too, and that the VOX network exists only
in the installed app. The card lives only on the public page: inside
the installed app the whole download section is replaced, so it can
never lie or leave a dead link there. The same round fixed the small
things hidden-client testing had queued: the shelf-name box no
longer silently stops typing at a limit counted differently from
the real one (the clear refusal now speaks), sizes print a decimal
comma in Portuguese and a point in English, the network search
finds a work by the key code printed on its card, a shared link to
the network section lands there instead of at the top (never stealing
a page already scrolled), the fingerprint check is a command you can
copy whole, and the checksum file is linked with its honest limit:
it lives on the same site, so it catches corruption on the way but
does not prove who made VOX. No new audio; the opt-in network stays
off by default, there is still no live volunteer network, and NAT
limits are declared. Unsigned installer, SmartScreen explained on
the site; Windows was not run here.

Version 1.6.26 gives the phone card a door and speech its parts.
The download and phone cards sat some nine phone screens down with
no link at all, so the first screen now carries one visible link to
them -- on the public page only, by construction: the installed app,
which has no phone card to promise, never shows it. Splitting a long
file into parts is now decided by duration (over 25 counted
minutes) with only a low 2 MiB floor: the old 16 MiB weight line has
changed, because it punished exactly the central case -- an hour of
speech well compressed in Opus is some 10 MiB and went in whole, so
a weak link waited for all of it before the first second, while a
fat MP3 of the same hour split. The form reads the chosen file's own
clock, so a three-minute song never sees the box; a clock the
browser cannot read, or never answers, shows the choice and lets the
backend's counted samples decide. Works already on a shelf are not
re-cut: this applies when audio is added. A shelf-name refusal now
speaks your language (stable codes beside the Portuguese words, so
an older interface keeps exactly what it showed), and another key's
generated shelf name dressed with double spaces, joiners, selectors
or fullwidth letters is caught by folded detection only -- the
signed catalog is never rewritten and chosen names stay chosen. No
new audio; the opt-in network stays off by default, there is still
no live volunteer network, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.27 gives device-to-device bundles a door in the
installed app. Until now the promise travelled without a way in:
the verified bundle format existed, but only a command line could
make or open one. Now any work wholly on the device exports from
its own card as one verified file, its size said before the tap,
carrying no catalog, key or shelf name -- carry it by USB stick,
message or cable, with no internet and no account. Whoever
receives it imports it in their own VOX, which proves everything
before a byte is shelved: hashes, manifest, transcripts, any
signed catalog riding along (verified, then left out), real audio
heads, and the shelf disk cap. Damaged, tampered, truncated,
traversing, oversize and non-audio bundles refuse in plain coded
words beside the action, in Portuguese and English, storing
nothing; a duplicate is said so, a partial or corrupted copy is
completed, a missing transcript is counted aloud, and the work
lands pinned in its own honest group, never as your own curation.
Neither direction switches the network on or announces anything,
and the public page shows no form -- it names the installed app,
which is where the door is. The format cap also closes a measured
hole: a 1,962-byte zip repeating one chunk a thousand times claimed
a gigabyte chapter and passed a cap that only totalled zip entries,
and export checked no total at all; both directions now cap the
declared entries and the work per chunk reference. Limits, said in
the interface: one bundle carries one work, up to about 512 MB, and
the import has no progress bar or cancel yet. No new audio; the
opt-in network stays off by default, there is still no live
volunteer network, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.28 keeps a waited-on download from hijacking the
player. Tapping Listen on a remote work used to hand the player to
whatever chapter landed minutes later, cutting off other music,
undoing a deliberate pause, and letting the last of several
downloads win. Now the chapter starts by itself only if nothing
was played, paused, loaded from a link or asked for since the tap,
and nothing is sounding; otherwise its card says it arrived and was
verified, without interrupting you, and one tap on Listen hears it
-- in Portuguese and English, reworded when the language switches.
A browser refusing that late play() (NotAllowedError) no longer
calls hash-verified audio invalid: the work stays loaded and paused
and the player says one tap starts it, and stepping to a chapter
still travelling says that, not the stale tap line. And the shelf,
which knows each track's Ogg codec before the tap (Vorbis or Opus),
asks the browser first: only a plain no refuses, "maybe" is tried,
the browser is named as the limit with the download button at hand,
shared links and the lock screen included, and no ghost place is
saved. Limit, declared: network, own and bundle works carry no
format in the local status, so nothing is guessed there and their
media errors keep the source-aware words. No new audio; the opt-in
network stays off by default, there is still no live volunteer
network, and NAT limits are declared. Unsigned installer,
SmartScreen explained on the site; Windows was not run here.

Version 1.6.29 shows what a network work is before its audio. One
tap on Details fetches only the work's manifest -- at most eight
holders and eight relays, thirty seconds of wall, 1 MiB at most --
proven against the work's own code: description, chapter titles,
the sizes the download will charge instead of a catalog entry's
word, transcript declared in X of N, and the duration declared in
the work itself, refused when physics says it cannot match the
size and replaced by the measured length when the audio arrives.
No catalog field changed, so older installs keep every curator; a
full shelf never deletes audio for curiosity (session only, said
so, and bounded); off, blocked, nobody serving and answers failing
their hash each answer beside the card, in Portuguese and English.
Nothing is fetched without the tap. The installed app's first
screen now leads to "Network and bundles", an empty network says
its true state instead of telling a connected person to connect,
one consent line sits above the connect button, and a dropped file
never navigates the app window away. Limits, declared: a declared
duration is a declaration, not a measurement; name resolution is
the operating system's clock, so a stuck resolver can outlive the
tap's wall by its own timeout. No new audio; the opt-in network
stays off by default, there is still no live volunteer network,
and NAT limits are declared. Unsigned installer, SmartScreen
explained on the site; Windows was not run here.

Version 1.6.30 names what each held chapter proves from its own
bytes: codec where the probe reads one (Ogg and WebM Vorbis/Opus,
the MPEG layer -- Layer II is not MP3 -- WAV, FLAC, AAC), the
container alone for M4A, nothing until held and measured. The
player asks the browser only about that; a refused chapter names
the browser as the limit in Portuguese and English, keeps its
title, transcript and a real download of its file, and leaves the
saved place untouched. A verified bundle import offers "Listen
now" beside the success word, duplicates too. And the hash-proven
manifest now wins where the person acts -- title, author, license,
chapters and size on the card, in the player and in the
auto-download budget, which debits the size that really arrived,
not a catalog entry that may lie -- while a whole work without its
optional transcript bundles again, the lack counted aloud, so the
hand-to-hand chain does not break at the second hop. No new audio;
the opt-in network stays off by default, there is still no live
volunteer network, and NAT limits are declared. Unsigned installer,
SmartScreen explained on the site; Windows was not run here.

Version 1.6.31 treats response speed as quality, measured. Every
main path and every third-party input was timed, and transcript
markup was the defect: a cue repeating an opener with no closer --
inside every size cap -- made the voice, tag and override patterns
rescan the cue from every repetition. Measured on a loaded build
machine: 80,000 "<" in one cue took past 10 s in the app and past
20 s in the player, 20,002 bytes of stranded voice tags past 8 s,
and at the 4 MiB transcript cap that is hours -- one crafted
transcript in a downloaded work would freeze the app that only
tried to check it, and the player that only tried to show it. The
scans are linear now, in the app, the player, the offline player
(whose cache version moved with the fix) and the starter provenance
checks: the same 4 MiB cue closes in about a tenth of a second, with
the same speaker, the same words and the same verdicts, proven
against the original patterns as an independent oracle over tens of
thousands of adversarial strings. Honest limits, recorded rather
than dressed as fast: the audio probe still has no size cap of its
own (linear, unbounded), the network list has no card cap yet
(2,000 synthetic works measured about 6 s to draw under 4x CPU
throttling -- nobody meets it today, because there is still no live
volunteer network, and it is the next queue), backend transcript
search refolds per query, and sync with a real peer and HTTP range
throughput were not benchmarked this round. No new audio; the opt-in
network stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.32 keeps response speed measured where the network
grows. Network cards had no cap: one full legal catalog (2,000
synthetic works, real Chromium at 360 px, CPU 4x) took about 2.9 s
to draw and seconds per search keystroke, every poll during a
download repainted all of it, fields at the backend caps stood whole
in the card, and 200 chapter titles stood 23 phone screens tall.
Cards now draw in pages of 60 a group with a Show more that says how
much is on screen, true totals in the headings and the search still
seeing every work; the render key keeps the fact of a peer and a
download's shape, the moving block count updating in place; typing
waits 150 ms for a pause; strangers' fields clamp on the card with
the whole text still in the page; long chapter lists fold behind
their count; transcript pages are 250 with the true total said.
Measured on the same loaded harness: 2,000 works 2871->157 ms,
keystroke blocking 8067->17 ms, 500 maximum-field works
30780->114 ms. Deep JSON is invalid input, not a crash: one LAN
datagram of nested brackets could kill discovery for the session and
a deep state file could stop the app opening; every third-party JSON
door now refuses hostile nesting cleanly. The audio probe has
ceilings: past the 512 MB one-chapter cap by name, and a WAV past
4096 top-level chunks refused (unseen is not trusted), so 500,000
empty chunks cost milliseconds. Transcript folding is about 1.8x
with the same result proven against the original. Honest limits:
the works are synthetic and labelled -- there is still no live
volunteer network; the offline player's very large transcripts and
the curator list still have no page cap; sync with a real peer was
not benchmarked. No new audio; the opt-in network stays off by
default, and NAT limits are declared. Unsigned installer,
SmartScreen explained on the site; Windows was not run here.

Version 1.6.33 says its limits and its waits out loud. The offline
player drew a whole transcript at once: 5,000 synthetic passages in
headless Chromium at 360 px, CPU 4x (labelled cheap phone) took
1,757 ms and stood about 1,009 phone screens tall, seconds a
keystroke. It now draws 250 passages, the shelf player's ceiling,
with the true total said and the search still seeing every passage
(132 ms; the last passage still found by its rare word); typing gets
the same 150 ms pause. A local work past the bundle ceiling the app
itself sends gets no button that would only refuse after the tap: the
card says both sizes, that the work stays listenable, and the real
roads left, promising no split bundle; an older or insane backend
keeps the old card. Importing a bundle was one frozen sentence while
checking 64 MiB alone measured 1.0-2.0 s on a loaded machine: the
bar now numbers only the real bytes sent, checking and storing is
indeterminate because the app exposes no inner phase, and cancelling
is worded by phase -- an interrupted body discarded, a sent bundle
may still land. A download with no total yet says it is looking for
whoever holds the work, not 0/0. Honest limits: there is still no
live volunteer network, so the search phase and large catalogs are
synthetic and labelled; a bundle is still held whole in memory under
its declared 512 MB cap; the curator list still has no page cap; sync
with a real peer was not benchmarked. No new audio; the opt-in network
stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.34 lets you give up the wait and keeps the arrival. The
only door out of a remote Listen wait used to be canceling the
download itself: "Stop waiting" now retires only the wait -- the
poll loop by token, the remembered ask dropped, the download and
the player untouched, focus back on Listen. The ask is remembered
on this device only, capped at 20, corrupt or hostile storage
dropped row by row, so closing the page mid-wait no longer forgets
it: a landed work becomes a named, closeable notice that stands
through polls, a language switch and a reload, never sound without
a tap, and a work removed, no longer playable or whose download
failed or was canceled takes the ask with it. Curator and blocked
rows finally have the cards' ceiling: 2,000 synthetic curators in
headless Chromium at 360 px, CPU 4x (labelled cheap phone) took
2,186 ms and a page about 293,000 px tall a repaint, 372 ms now in
pages of 60 with true totals, the last curator found by search in
113 ms because the search now sees every curator and blocked work,
no overflow at 360 px. Honest limits: there is still no live
volunteer network, so waits, arrivals and large row lists are
synthetic stubs, labelled; the remembered ask lives only in this
browser's storage, capped at 20, and a search that matches only a
curator can still show the no-works line above the rows; sync with a
real peer was not benchmarked. No new audio; the opt-in network
stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.35 makes the network search tell the truth and puts the
imported work where the word points. The search has seen works,
curators and blocked works since the rows got their ceiling, but only
the works spoke: a search that found only a curator announced no
network work by that name over the row it had found, the count never
mentioned curators or blocked works, and with zero works the box
stayed hidden even when rows were there to search. Nothing-found
words now stand only when nothing was found anywhere, the count names
every list there is, zeros included, and the box appears for any
searchable row. A bundle imported under an active search, or past
the page of 60, used to be hidden under "ready in the list above":
success now clears the search and opens the work's group far enough
to hold it, and a file refused as too large clears the field, so
choosing it again answers again. Export stops re-compressing audio
that is already compressed -- 26,214,400 synthetic incompressible
bytes (labelled, loaded machine, best of three) took 3,262 ms
deflated and 187 ms stored, the stored file no larger, text still
deflated, the previous importer reading the new bundle back
identical in content; uncompressed WAV now makes a WAV-sized bundle,
as the interface already promised. Honest limits: there is still no
live volunteer network, so large lists are synthetic stubs, labelled;
an import still has no preview or consent step -- a tiny bundle can
lawfully materialise hundreds of megabytes inside the declared caps,
and unpinned works pruned to fit are not yet named -- and removing
another work during an import can still end it with a false no-space
word; both are named slices, not fixed here. No new audio; the opt-in
network stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here.

Version 1.6.36 makes a bundle ask before it lands. Choosing a bundle
file only previews it: structure, caps and sizes proven from headers
before anything is decompressed -- the work measured per reference,
so a small zip repeating one chunk is shown at the size it would
materialise (a synthetic, labelled 1,866-byte bundle becoming
394 MB previewed in about 0.6-0.8 s on a loaded machine, nothing
decompressed; a normal 26 MB bundle in about 0.1 s) -- chapters,
transcript, duplicate or partial (the duplicate claim re-hashed, so
a same-size corrupted copy is never "already complete"), the room
wanted, and exactly which unpinned works would leave to make room,
or that it does not fit. Nothing is stored or pruned, and the preview
honestly does not claim the chunk hashes or the audio, which the
import still proves. A session consent token binds the file's
SHA-256 to the named evictions: the import evicts a subset of those
or refuses whole when the shelf moved or the file was swapped, and
an older interface in cache, which has no preview, may shelve only
what fits without evicting anyone. The public shelf offline now
names the connection instead of accusing the file, hostile resume
storage gets a read cap and self-heals (3.1 MB / 60,000 synthetic
keys: 282-501 ms per poll to under 1 ms), and the sleep timer is
monotonic, so a corrected clock cannot stretch it. Honest limits:
there is still no live volunteer network, so large lists and full
shelves are synthetic, labelled; the bundle file travels twice over
loopback (preview, then import), its temporary sits outside the
shelf account under the file cap and is always deleted, a narrow
race can still end a consented import with a no-space word after the
consented evictions, removing another work during an import can
still draw a false no-space word, a long work still has no tappable
chapter list, and the public site still serves 1.6.34 while its
mirror waits on a decision -- this version is on the main branch.
No new audio; the opt-in network stays off by default, and NAT
limits are declared. Unsigned installer, SmartScreen explained on
the site; Windows was not run here.

Version 1.6.37 gives a long work a door to its chapters, in the
player. A sheet like the transcript's lists titles from the details
route that already existed -- only when the manifest is proven on
this device, so opening the list dials nobody -- numbers when there
are none, the heard chapter marked, a button only for a chapter the
backend named complete and hash-proven, a plain honest row for one
still travelling, sixty rows in a window around the listening with
true totals, hostile titles through textContent only and bounded,
and keyboard focus kept when a chapter lands mid-download. The tap
writes no saved place of its own. Removal now asks when the copy may
be the only one here (a bundle, or a catalog that aged out) and
names the bundle, not a catalog the work is not in; blocking no
longer forgets the saved place. The add form keeps author and
license for the next file and says plainly that title and author are
final. ArrowRight jumps the button's 30 seconds, and field borders
pass 3:1 in both themes. Honest limits: there is still no live
volunteer network, so large lists are synthetic, labelled; disk
space is still invisible, auto-downloads still arrive pinned, and a
download still reserves its blocks before its playable copy -- the
named next slice, not hidden here; recovering the place before an
accidental step is its own slice; the public site still serves
1.6.34 while its mirror waits on a decision -- this version is on
the main branch. No new audio; the opt-in network stays off by
default, and NAT limits are declared. Unsigned installer,
SmartScreen explained on the site; Windows was not run here.

Version 1.6.38 puts the disk in sight, and automatic works no longer
trap the shelf. Status carries the shelf cap's own numbers -- stored
blocks and manifests plus the playable copies, room held in flight
named apart, the limit -- from the shared account's cached total,
never a disk walk per poll, and the network panel says how much you
use, in both languages; an older app says nothing. A work that
arrives by itself from a followed curator is born unpinned: pinning
stays your gesture, one already pinned stays pinned, and a work you
removed or cancelled is re-asked at the download door. The work the
player last asked a chapter of is never evicted while the program is
open, re-asked under the locks so a tap mid-prune wins, with no pin
faked in your name -- and a chapter that did not play hands that
shelter back. The manuals and READMEs stop promising bundles phone
to phone: a phone can neither make nor open one yet, and the phone
card says where a .zip that arrives by message does open. Shelf
cards show the track's size beside its duration, before the tap
costs a prepaid plan anything. The directory box refuses a file
past 3 MiB in words before reading it, and clears its input in every
path. Honest limits: there is still no live volunteer network, so
curator arrivals are synthetic, labelled; automatic works pinned by
older versions stay pinned until you unpin them; the shelter covers
only the last work asked for, in this process; eviction outside a
bundle preview is still silent; a download still reserves its
blocks before its playable copy and can fail after fetching
everything -- the named next slice; no file door exists in the phone
browser yet; the public site still serves 1.6.34 while its mirror
waits on a decision -- this version is on the main branch, and its
installer is not the site's download yet. No new audio; the opt-in
network stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here, and the author's Windows 11 retest is the final proof.

Version 1.6.39 never lets a download fail after downloading
everything, and a bad network tells the truth in time. One
reservation before the first block now holds the missing blocks and
the playable copy together: a work that cannot fit whole -- even
after the unpinned works that may leave -- is refused at zero
bytes, evicting nobody, with both sizes named in Portuguese and
English; the early chapter plays inside the room its own download
holds; transcripts still claim their own room, so words can never
be why the audio fails; and a manifest whose size lies is named a
lying size, no longer dressed as a full shelf. A hostile bundle's
duplicate names are counted in one linear pass with a bounded
refusal, same rejections. On the public shelf and in the offline
player, the network is asked first but gets three seconds once a
copy is kept: a hung connection opens the last visit's copy
instead of a blank page, the fetch is never aborted so a late
answer still updates it, a transient gateway error serves the copy
while a removed file stays removed, a first visit waits whole, and
writing the cache no longer holds the page. Offline is named once
on the public shelf, only when the browser proves it, with nothing
disabled. Twelve seconds of unbroken waiting changes "a few
seconds" to the truth -- the connection is very slow or dropped,
your place is kept, the remedy named -- the audio is never reloaded
by itself, and the sleep timer freezes through buffering silence.
Honest limits: there is still no live volunteer network, so peers
are synthetic, labelled; the shelf cap counts blocks plus the
playable copy, so a work past about 1 GB is now refused at the
door instead of after the download; a large work from a single
peer can still meet that peer's request ceiling and stop with a
sentence that blames absence -- found this cycle, named, and the
next slice, not hidden here; a connection too slow to finish one
block still makes no progress; sync can still run long without a
word on screen; the deadline is on headers, a body dripping after
that is the browser's; the public site still serves 1.6.34 while
its mirror waits on a decision -- this version is on the main
branch, and its installer is not the site's download yet. No new
audio; the opt-in network stays off by default, and NAT limits are
declared. Unsigned installer, SmartScreen explained on the site;
Windows was not run here, and the author's Windows 11 retest is the
final proof.

Version 1.6.40 never calls a busy device nobody, and sync stops
being silent. Our own anti-abuse cap is 240 requests a minute, so a
work past about 60 MiB from one peer always met a pause request --
and the card said no device was serving it, about a device that was
on and serving. Now 429 and 503 (never a shelf switched off) mean
"busy, wait": the client waits cancellably, the server's own
Retry-After when it is a plain sane count of seconds and a doubling
backoff otherwise, every wait clamped to 1-90 seconds, at most
eight waits and eight minutes per block, then asks the same source
again only for what is missing. A free source is never held behind
a busy one, optional words never wait, an automatic download waits
once per block so it cannot hold a sync round hostage, and the
ending, if the device stays busy, says so in Portuguese and English
with what already arrived kept. The servers name their own pause;
the cap itself never softens. Sync is in sight: the button says it
is syncing and the line says a round can take minutes on a slow
network, the last round carries its date when it was not today and
says plainly when no device answered -- a stamp alone used to read
as success behind a closed NAT -- and a device that never synced no
longer claims to be working. One status that never answers cannot
freeze a tab's poll forever (a generous 15-second deadline), and a
transient hiccup keeps the last screen with its age named instead
of accusing the install.
Honest limits: there is still no live volunteer network, so peers
are synthetic or loopback, labelled; a sync round still has no wall
budget and the automatic download still rides inside its lock --
now visible, not yet bounded, and the next slice; a wrong device
clock still empties the network without a word; a download's intent
still does not survive closing the app; a connection too slow to
finish one block still makes no progress and still blames absence;
a full shelf's status measured about 0.2 seconds per poll here and
its cache needs an equivalence proof before it exists; the phone
still opens no bundle or local file; the public site still serves
1.6.34 while its mirror waits on a decision -- this version is on
the main branch, and its installer is not the site's download yet.
No new audio; the opt-in network stays off by default, and NAT
limits are declared. Unsigned installer, SmartScreen explained on
the site; Windows was not run here, and the author's Windows 11
retest is the final proof.

Version 1.6.41 ends a sync by the clock and stops punishing a big
book. One gossip round has a three-minute wall budget (discovery
capped first, one peer at most half the round, timeouts shrunken to
fit); a peer the clock cut keeps its turn spent but earns no
failure, and peers never reached are first next round. Followed
audio travels after the stamp, outside the gossip lock under its
own, and the periodic clock spawns rounds instead of waiting inside
one: a session starts no new work past its wall, a work with no
verified progress for three minutes is deferred and said so on its
card in both languages (verified blocks and a busy source's pause
renew that wall), and a failed work waits, doubling, before the
automatic path asks again. A download the person asked for has none
of these walls. The room measures before a download or a bundle
preview read the work's identity per chapter and extension,
rehashing the whole manifest each time: a synthetic 180-part book
paid minutes before a word, now about two tenths of a second under
load, the same numbers with the identity read exactly once.
Transcript chapter chips scroll in their own capped box with the
active chip in sight, and Continue measures the book, not the
chapter: complete measured durations give the exact whole, without
them the bar counts chapters and invents no hours.
Honest limits: there is still no live volunteer network, so peers
are synthetic or loopback, labelled; a wrong device clock still
empties the network without a word; a download's intent still does
not survive closing the app; a connection too slow to finish one
block still makes no progress; the transcript still shows its first
250 lines without a search, so following a long chapter past them
is the next slice; a book past about 512 MB still has no bundle road
to another device; durations are still re-measured after each open;
the phone still opens no bundle or local file; the public site still
serves 1.6.34 while its mirror waits on a decision -- this version
is on the main branch, and its installer is not the site's download
yet. No new audio; the opt-in network stays off by default, and NAT
limits are declared. Unsigned installer, SmartScreen explained on
the site; Windows was not run here, and the author's Windows 11
retest is the final proof.

Version 1.6.42 names a wrong clock and keeps a bad connection's work
visible. A clock more than about an hour off used to empty the
network in silence: every honest announcement refused, no word
anywhere. The acceptance window does not move -- refusals stay
refusals -- but an announcement valid in everything except time,
checked by the real validator at its own moment, becomes evidence,
and at least three distinct signed identities through at least two
distinct channels agreeing on roughly one moment earn a plain
sentence on the network card, behind or ahead, with what to check.
One device minting identities never accuses alone, a directory file
is never evidence, evidence decays on a monotonic clock and is
re-judged at every status so a corrected clock stops being accused,
conflicting directions say nothing, and signature checks for
refusals are budgeted per channel and in total. Closing the app in
the middle of a download no longer erases it: the card says how many
blocks of how many are already here, with a percent, the button
reads "Continue the download", and those blocks can be removed from
the same card, with a confirmation naming them -- blocks another
work uses stay. Abandoned partials could lock the whole shelf with
no door at all; now there is one. Playable chapters read as ranges
("1 to 179") instead of a wall of numbers, and every block count
carries a floor percent, never 100 before whole, never an invented
estimate.
Honest limits: there is still no live volunteer network, so peers
are synthetic or loopback, labelled; download intent itself still
does not persist -- nothing resumes by itself after closing, a
transient drop still ends a manual download, simultaneous downloads
have no queue, and a connection too slow to finish one block (about
35 kbit/s for our blocks, far more for a third party's largest)
still makes no progress and still blames absence; that slice is
designed, not shipped. With only one channel reachable the clock
note may never appear. The transcript still shows its first 250
lines without a search; a book past about 512 MB still has no bundle
road; the phone still opens no bundle or local file; the public site
still serves 1.6.34 while its mirror waits on a decision -- this
version is on the main branch, and its installer is not the site's
download yet. No new audio; the opt-in network stays off by default,
and NAT limits are declared. Unsigned installer, SmartScreen
explained on the site; Windows was not run here, and the author's
Windows 11 retest is the final proof.

Version 1.6.43 remembers a download ask and welcomes back whoever
returns after a week. Asking to download a work is now a remembered
intention, persisted on this device: closing the app does not erase
it, and asking with the network switched off is remembered too, not
refused. One download runs at a time, the rest wait in a queue, so a
bad connection does not bring them all down together. A transient
drop retries by itself, with a persisted wait that starts at 30
seconds and doubles up to 6 hours, and verified progress resets
that wait. Pausing is not cancelling, cancelling always wins, an old
partial download never comes back to life by itself, and the
automatic side never downloads a work that was asked for or paused,
and never evicts without consent. With the network switched off
nothing dials at all -- transcripts and moving between sources
included, caught and fixed in review. The card says, in Portuguese
and in English, whether the work is queued, the network is off, when
the next attempt comes, paused, out of space, or stopped. Returning
after a week got its doors: Continue listening shows the whole list
on request ("show all N"), with when on each line -- today,
yesterday, N days ago; a "Most recent first" order with an arrival
seal for up to 14 days, counted from when this device first saw the
work; and a bridge between the two searches, shelf and network.
Honest limits: there is still no live volunteer network, so peers
are synthetic or loopback, labelled; an ask whose work disappears
from the catalog still has no card of its own. The public site
still serves 1.6.34 while its mirror waits on the author's
decision -- this version is on the main branch, and its 1.6.43
installer is not exposed as the site's live download yet. No new
audio; the opt-in network stays off by default, and NAT limits are
declared. Unsigned installer, SmartScreen explained on the site;
Windows was not run here, and the author's Windows 11 retest is the
final proof.

Version 1.6.44 keeps the person's memory in the app, not in the
browser's origin. In the installed app, listening places live in
VOX's own data directory, behind the same loopback gate as every
mutation: opening on a different port, or changing browser or
profile on the same device, no longer makes "Continue listening"
vanish, and places kept by earlier versions are merged in by
themselves on the first open -- newest word per work, tombstones
for what was removed, idempotent. None of it leaves the device:
not into the network, a catalog or a bundle. On the public site
there is no app, so places stay in that browser, as before. A row
whose saved chapter is not here yet says so and holds the place
until the person chooses a chapter. Skeptical review fixed real
holes before shipping: hostile numbers and surrogates in a
hand-edited file could stop the service or poison every answer, a
stale tab could outvote newer listening, two launches sharing the
data directory could erase each other's places, malformed writes
answered success while dropping the place, and a refusing disk
leaked a local path. Accessibility, from hidden clients: buttons
carry the work's title in their label, focus survives repaints
instead of falling to the page body, live regions speak only when
something changes (addresses moved out of them), "Clear the whole
history" erases every place in one gesture on a shared device,
and the player bar is a named region that never grows taller than
the screen. A gate refusal (403) now drains a bounded part of the
unread body first, so the plain refusal reaches the caller instead
of a broken pipe. Honest limits: there is still no live volunteer
network, so peers are synthetic or loopback, labelled; tombstones
are capped at 200, so a very old copy can resurrect a very old
removal; speed and language still live in the browser; reaching
the player by keyboard still takes many Tabs (a shortcut is
designed, not shipped); an ask whose work disappears from the
catalog still has no card of its own. No new audio; the opt-in
network stays off by default, and NAT limits are declared.
Unsigned installer, SmartScreen explained on the site; Windows was
not run here, and the author's Windows 11 retest is the final
proof.

Version 1.6.45 puts the player one shortcut away, gives every
download ask a card, and stops billing the cheap phone twice.
Cycle 52 measured 117 Tabs from the playing card to Pause in real
Chromium, and the same road back: Alt+P now alternates between
where the person is and Play/Pause -- text fields, AltGr, a held
key and bare letters untouched, a poll-redrawn card found again,
never the page body -- a second skip link teaches it without
dirtying the address, the player gains a hidden heading, and the
old shelf link stops dropping focus. A download ask whose work
left the known catalogs (a newer edition without it, an evicted
catalog, a curator blocked afterwards, a legacy ask) had no card:
no pause, no cancel, yet it counted against the cap and kept
retrying. The backend now keeps a bounded, sanitized portrait of
the source taken at the tap -- proven manifest first, then the
catalog entry, never invented, never accepted from the client,
never leaving this device -- and status carries the waiting asks
with a closed reason, one catalog pass for missing ids only, so
the app shows them with the real pause, continue and cancel doors
in both languages; an old backend degrades to the screen of
before. Hidden clients on a cheap phone measured the first visit
on the published bytes: the offline worker's install forced a
reload of the whole shell the page had just downloaded (about
272 KiB gzip where about 130 would do), a failed shelf list
demanded a whole-page reload, and the list had no declared limit.
Install now reuses the browser's HTTP cache (network-first still
replaces every entry on the next online load; same cache name, no
eviction bill), the error carries a "try again" door fetching
only the list, and the list is bounded before it is believed.
Honest limits: there is still no live volunteer network, so peers
are synthetic or loopback, labelled; the shelf music itself is
still heavy for a weak connection (a light version is designed,
not shipped); Alt+P being free in every browser is a grounded
expectation, not a measurement. No new audio; the opt-in network
stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here, and the author's Windows 11 retest is the final proof.

Version 1.6.46 gives a weak connection the shelf too, and makes
the first visit tell the truth. Twenty-eight of the thirty tracks
now carry a light Opus version at about 40 kbit/s beside the
original (43,985,324 bytes of light files; the shelf a person
actually streams falls from 127,519,373 to 45,763,289 bytes,
35.9%, and all 30 tracks are sustainable at 50 kbit/s by
arithmetic on the real bytes, synthetic and labelled). The two
Brazilian recordings already were 36-38 kbit/s, so a light
version would have been bigger; they simply play. The signed
catalog still pins only the originals; light files are pinned by
their own SHA-256 in the site list and are never called signed,
and the builder is reproducible and refuses a divergent original.
The choice sits in the open above the shelf -- Quality, or Light
(weak internet): a browser reporting a weak connection or data
saver starts light, said as its estimate; the person's own tap is
kept on the device and outranks everything; the badge prices the
file that will play; both downloads keep their own names and
sizes; switching mid-track swaps only the file at the same second;
a light file that does not arrive is named, never silently
replaced by the heavy original; audio, light or not, never enters
the offline shell cache. The installed app and a file copy have no
control and always play the local original: light files do not
travel in the installer or the Python package. Hidden clients on
the first visit found the page selling a populated network that
does not exist; it now says the network connects devices that run
VOX, with no crowd yet, names the 64-bit Windows 10/11
requirement and the Mac/Linux/phone answer, warns about the
browser's warning before SmartScreen, notes hash case, says
updates are manual and installed over the top, and shared links
carry a title and description. The offline shell gate was paid in
bytes, not waived: 523,927 of 524,288. Honest limits: there is
still no live volunteer network; a browser with Vorbis but no
Opus gets the honest error, not a silent swap; 40 kbit/s music is
a real quality trade, chosen in the open. The opt-in network stays
off by default, and NAT limits are declared. Unsigned installer,
SmartScreen explained on the site; Windows was not run here, and
the author's Windows 11 retest is the final proof.

Version 1.6.47 stops the next track from spending a prepaid plan,
and puts trust within reach. On the public site only -- never a
local or file copy -- a track that ends under data saver or a
slow-2g/2g/3g browser estimate, read live at the end of the track,
no longer starts the next one with no gesture: nothing is fetched,
the player's own line says why in Portuguese or English and names
the next-track button, and one tap walks the same queue. A manual
quality choice never re-arms the silent chain, because choosing a
file for a track you tap is not consent to an unattended queue. The
offline shell stops keeping the 512-pixel install icon the page
never renders (the manifest still declares it; installing is an
online act), so the shell is 518,724 raw bytes of 524,288 even with
this version's additions. A small footer now says plainly that VOX
is free, with no account and no tracking, and links the source
code, the manual in your language and the MIT license -- exact
named links a person may choose to open, never a request the page
makes; the installed app keeps the footer too. The manual also
stops promising a resume the player does not do, and honestly
names that a browser can erase the site's saved places. Honest
limits: there is still no live volunteer network; a browser's
connection estimate is its own, not measured here on a real phone
or plan; all audio is full public domain or CC0. The opt-in network
stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here, and the author's Windows 11 retest is the final proof.

Version 1.6.48 lets the place wait for you, and stops selling the
page to someone who already listens. Opening the site or the
installed app now finds the newest valid saved place -- a shelf
track, or in the app a network book and chapter really on this
computer -- paused in the player, named, at its second, with no
audio file asked for until one tap resumes it; a shared link always
wins, nothing saved looks exactly as before, and orphans, travelling
or refused chapters and the nearly finished are skipped. On the
public site a person with a valid saved place gets the installed
app's compact hero (measured at 360px: Continue from 871 to 436px,
the first row on the first screen), and the one honest offline line
now stands before Continue, not after its promise. Ears and eyes get
the cheap fixes too: 0.5x speed, a pale focus ring inside the deep
player, the Play/Pause label as the only state a screen reader
hears, and a clock that writes only when the visible second
changes. The offline shell is 523,109 raw bytes of 524,288. Honest
limits: there is still no live volunteer network; volumes still
differ between recordings (measured, named, a slice of its own --
not levelled here); no real screen reader, phone or sunlight was
observed; all audio is full public domain or CC0. The opt-in network
stays off by default, and NAT limits are declared. Unsigned
installer, SmartScreen explained on the site; Windows was not run
here, and the author's Windows 11 retest is the final proof.

Version 1.6.49 makes every refusal of the player server readable.
The /api/rede gate already drained an unread request body before
refusing (cycle 54), but the player server's own refusals -- a
non-loopback Host, the exit gate without its header, an unknown
POST path -- answered and closed with the body unread, so TCP
reset the connection while a slow caller was still sending and
the caller saw a broken pipe instead of the plain refusal. That
was the recurring GitHub CI failure of the bundle-door gate test
(2026-12-19 and 2026-12-24 runs, always that one test): a fast
local sender finishes before the reset, a loaded machine does
not. Reproduced deterministically with a slow 2 MB body; all
three refusals now drain a bounded part of the body first (8 MiB,
the same bound as the API gate), with regression tests that fail
on the old code. This cycle also verifies the work that arrived
from another front (PRs #7-#11, already merged): the GitHub CI
of that head is green, `cypheraudio --version` answers, and the
new reproducible .pyz build runs and rebuilds byte-identically.
One test oracle was corrected, not the product: ffprobe 9.x
estimates raw ADTS duration from the first frame's bitrate (a
65 s file "measured" 123 s), so split parts are now judged by
their decoded sample count, which proves exactly 20.016 s per
part. Honest limits: there is still no live volunteer network;
the declarative sync-policy module from PR #8 is a library, not
yet wired into the app; all audio is full public domain or CC0.
The opt-in network stays off by default, and NAT limits are
declared. Unsigned installer, SmartScreen explained on the site;
Windows was not run here, and the author's Windows 11 retest is
the final proof.

Version 1.6.50 levels the volume between shelf tracks. The 30
recordings span 19.8 dB of measured loudness (-32.44 to -12.61
LUFS, median -20.87), and hidden clients in cycle 58 measured a
+16.0 dB jump on auto-advance: the next track started with a
startling blast. Each track now carries a measured gain in the
shelf record (gain_db, and gain_db_light for the light copy),
built by tools/build_shelf_gains.py from the exact pinned bytes
and verified against an independent second measurement with zero
divergences: attenuation only, down to a common -21 LUFS target,
applied through the player element's own volume -- never above
1, so nothing is amplified, nothing clips, and the audio files
themselves are untouched (a downloaded track sounds exactly as
recorded). The loudest track (Grieg) comes down 8.4 dB; the
worst upward jump falls from 19.8 dB to 11.4 dB, the distance
from the quietest recording to the target, which no
attenuation-only scheme can remove. Network works carry no
measured gain and always play at full volume. The offline shell
is 524,163 raw bytes of 524,288 (gains are omitted when zero, so
they fit the budget). Honest limits: there is still no live
volunteer network; the declarative sync-policy module from
PR #8 is a library, not yet wired into the app; all audio is
full public domain or CC0. The opt-in network stays off by
default, and NAT limits are declared. Unsigned installer,
SmartScreen explained on the site; Windows was not run here,
and the author's Windows 11 retest is the final proof.

## Version 1.1.0: opt-in network

The installer now carries the opt-in mesh (`cypheraudio/network.py`
+ `cypheraudio/rendezvous.py`): off by default, switched on only by
the user in the app, gossip catalog sync every 5 minutes with up to
8 peers per round, ownerless discovery, verified downloads, capped
serving. The Windows firewall may prompt on first connect (allow on
private networks). Design and limits: [`network.md`](network.md).

## Honest limits

- The Windows installer and its windowless launcher are verified by
  the test suite, by running the exact payload locally as a user,
  and by compiling the wizard with NSIS; they have not run on a
  physical Windows machine in this environment (emulation, labelled
  as such). Building the installer needs NSIS (`makensis`, 3.x):
  `python3 scripts/build_windows_installer.py`. The bundled
  interpreter is the official Python 3.12.10 amd64 embeddable,
  pinned by SHA-256.
- The single-file player cannot use the service worker, so it does not
  install as an app; the `web/` folder served locally does.
- No installer signing: checksums prove the bytes match the published
  release, not who published them.

Version 1.6.51 gives the selective-sync policy a real surface: the
new `sync-plan` command. Until now `cypheraudio.sync_policy` was a
library only its own tests imported. `sync-plan catalog.json
--language pt-BR --max-total-bytes 500000000` prints which works the
policy would replicate, each skipped work with its reason (another
language, over the per-work limit, over the total budget) and a
`plan sha256:` line, so two shelves with the same catalog and policy
can compare plans exactly. It downloads nothing. A catalog whose
signature does not verify is refused, exactly as in `catalog-search`;
an unsigned catalog is labelled as unsigned. Measured: planning over
200,000 synthetic entries takes about 1.1 s on this machine (linear),
and a deeply nested JSON catalog is refused in milliseconds by the
existing loader guard. The manual (EN and pt-BR) documents the
command as step 9.

Version 1.6.52 makes the selective-sync policy govern what VOX
downloads on its own. The policy from 1.6.51's `sync-plan` is now a
setting of the app itself: in the network panel you choose the
languages you want, the largest single work and the total per
automatic round (in the app's own MB), and the download order.
Automatic downloads from curators you follow obey it — a work in
another language, over the per-work cap or past the round's budget
is skipped with its reason kept, and the round moves on. A manual
download is never the policy's to refuse: tapping Ouvir always
means you. A shelf that never chose a policy keeps exactly the
behaviour it had, because the default policy leaves the candidate
list untouched. The setting is stored with the network config,
refused in coded words in your language when a value is not sane,
and rolled back whole if the disk refuses it. Budgets, measured:
the package source step is 992 KiB (990,889 bytes of source) and
the offline shell step is 528 KiB (534,344 bytes), each one
documented step, no quality cut to fit.

Version 1.6.53 makes dragging the seek bar safe for a trembling
hand. While the finger or the key is still dragging, the bar only
previews the place: the clock and the spoken position follow the
drag, but the audio does not jump, no place is saved and a shared
link's hold is not cleared. Letting go is what seeks — one jump, to
the place you chose. Keyboard arrows keep working as before,
because they preview and commit in the same gesture. Nothing else
changes: same files, same shelf, same network.

Version 1.6.54 keeps the sleep timer in sight. On a phone the
player's secondary controls (speed, sleep timer, copy link,
download) live behind "Mais", and the timer's countdown used to
live there too: arm the timer, close "Mais", and the countdown --
and later the "I paused so you can rest" line -- vanished, as if
no timer were set. The countdown now sits in the player's centre,
always visible while a timer is armed or has just fired, and takes
no space at all while no timer runs. The setting itself stays
behind "Mais" with the other secondary controls. Nothing else
changes: same files, same shelf, same network.

Version 1.6.55 keeps the transcript with your ears. Both players
(the installed app's network transcript sheet and the single-file
offline player) drew only the first 250 passages of a chapter: in
a long chapter the passage being heard after that point was never
shown or marked, even though search could still find it. With no
search typed, the list now draws a window of 250 passages around
the passage being heard and follows it -- the window moves only
when the listening leaves it, and the status line says exactly
which passages are on screen ("Showing passages 541-790 of 900 --
the list follows what you are hearing; search a word to reach any
passage"). Searching is unchanged: it still sees every passage
and draws the first 250 matches. Nothing else changes: same
files, same shelf, same network.

Version 1.6.56 lets the network panel's refusals speak your
language. Twenty-six refusals that reach the forms and cards --
adding audio (empty or unreadable file, a file that changed while
it was read or saved, missing title/author/license, a transcript
that is empty, too large, not text, malformed or without a single
line, an upload cut short or without room), following or blocking
(curator, work and action checks), syncing while the network is
off, and directory files that are not JSON -- used to arrive with
Portuguese words only, so an interface set to English showed
Portuguese it could not reword. Each now carries a stable code
beside the same Portuguese words, and the interface rewords it in
the person's language, rewording again when the language changes.
An older interface, or a refusal without a code, shows exactly
the words it showed before. Nothing else changes: same files,
same shelf, same network.

Version 1.6.57 finishes the job 1.6.56 started: the refusals that
were still arriving with Portuguese words only now carry stable
codes too, and the interface rewords them in the person's language.
That covers a download that finds nobody serving the work (with the
catalog already here, or with part of the work already kept), a
download that fails for another reason, a download that cannot be
saved to disk, a work that is already downloading, a shelf with no
room reserved and no room for the copy that plays, a work this
device does not know, has not finished downloading, or whose
announced size does not match its blocks or its audio, and the
network port already in use by another program (the message names
the port). Two refusals are the honest exception: the ones for a
mistyped peer or meeting-point address keep the backend's own
Portuguese words in the interface, because their sentences name
example addresses and the page's zero-external-address rule pins
every absolute address the page may contain -- the examples stay
whole and exact rather than the rule bending. An older interface,
or a refusal without a code, shows exactly the words it showed
before. Nothing else changes: same files, same shelf, same network.

Version 1.6.60: when the music stalls, the light version is
offered right there in the player. A browser's own estimate of
the connection can call a weak, throttled connection "4g", so a
track could start in the original file -- the shelf median is
about 109 kbit/s -- on a connection that cannot carry it, and
when the sound had not arrived after twelve unbroken seconds
the player only said the connection was slow and named a remedy
that meant starting over. Now, in exactly that moment, if the
track playing carries a light version and is not already
playing it, a button appears beside those words: "Hear the
light version of this track". One tap swaps only the file, at
the same second, playing or waiting as it was -- the place,
the speed and the saved position do not move. The offer never
appears in the installed app (its audio is already on the
device), for a track with no light version, or once the light
version is the one playing, and nothing ever switches by
itself: the tap stays the person's. Nothing else changes:
same files, same shelf, same network.

Version 1.6.59: the public page no longer downloads the installed
app's network script. The page's script is now two files: the
shelf and player everyone uses, and a second file carrying the
whole optional network -- the mesh panel, downloads, bundles,
chapter lists and transcripts of network works -- which only the
installed app's own page ever loads. A visit to the public site
now transfers 164,145 fewer bytes (45,555 fewer after compression,
about 37% less script) before the first sound, which is exactly
the visit on a cheap phone and a weak connection this project
exists for. The installed app is unchanged to use: it loads the
second file from its own folder, its starter shelf, network and
saved places work exactly as before. Nothing else changes: same
files, same shelf, same network.

Version 1.6.58: a download in progress now says how long is left,
measured, never guessed. While a network work downloads, the card
keeps the verified-block count it always had, and once this device
has watched the download move for at least ten seconds it adds,
at the current pace, about how many minutes remain. The pace is
measured on this device only, from the download's own progress,
and it is never stored. If the download stalls, the estimate
leaves on its own -- a number from a pace that stopped would be a
lie -- and it also leaves while the serving device has asked for
a pause, while the download is being cancelled, and when less
than about a minute, or more than about six hours, would remain:
in those places a plain count of blocks is the honest sentence.
Nothing else changes: same files, same shelf, same network.

Version 1.6.61: a refusal too big to accept is now a refusal the
caller can actually read. When a request body arrived larger
than the small cap of the place that stores your listening
places (or the general cap of the local panel's other forms),
the app answered "invalid request" without reading a single
byte and closed the connection -- while the caller was still
sending. Whoever sent slowly, or from a busier machine, never
saw the plain refusal: the connection broke mid-send, and the
request looked like a crash instead of a "no". The app now
first reads the body it will not use, bounded and under a short
total grace -- a body still arriving is read, a declared size
nobody is actually sending stops the wait at the grace -- and
only then answers, in the same plain words as before. The caps
themselves do not move, and a body that fits is handled exactly
as it was. Nothing else changes: same files, same shelf, same
network.

Version 1.6.62: the public page no longer downloads the words of
the network it never shows. The network section's two
dictionaries -- some 78,000 bytes of Portuguese and English text
about connecting, syncing and downloading from other shelves --
used to travel inside the main script, so every visitor's phone
downloaded and parsed them before the first track could play,
even though the public page has no network section at all. Those
words now live in the network script itself, which only the
installed app loads, and they join the player's dictionary the
moment that script arrives -- the installed app reads exactly
the same words as before, checked key by key against the
previous release. A small set of network words the shelf itself
can speak (a curator's name, the words for your own work) stays
in the main script, so nothing on the public page can meet a
missing word. The public page's script is about 80,000 bytes
lighter -- roughly a fifth less for a first visit on a slow
connection to carry before the music starts. Nothing else
changes: same files, same shelf, same network.

Version 1.6.63: the catalog no longer waits for the script. On a
first visit, the shelf's catalog used to be the last link in a
strictly serial chain: the page, then the style, then the whole
player script -- download and parse -- and only then the small
catalog file that says what can be played, so on a weak connection
the shelf itself arrived seconds after everything else. The page
now asks for the catalog at the same time as the script, in
parallel, and the player reuses that early answer when it is ready
instead of asking twice; the catalog is still checked the same
way before a single track is shown, and nothing is downloaded
twice. On the slowest connections this takes roughly a second off
the wait for the shelf to appear; the wait from your tap to the
first sound is unchanged, because the music itself still only
starts when you ask for it. Nothing else changes: same files,
same shelf, same network.

Version 1.6.64: the public page no longer carries the network
panel. The whole "Network" section of the page -- the connect
button, the peer and curator panels, the add-audio and package
forms -- only ever appears inside the installed app, yet every
visitor of the public site used to download its roughly 13,600
bytes of markup before the music, on connections where every
kilobyte counts. That markup now travels inside the network
script, which only the installed app ever loads, and the app
builds the section in exactly the same place, with the same
buttons and words, the moment that script arrives. The public
page is about 13,600 bytes lighter (about 3,400 fewer bytes
compressed); the installed app works exactly as before, and the
network still ships off by default. The shelf manual also says
plainly now what the offline copy's three seconds mean: three
seconds for the network to START answering -- if an answer
starts and then drips in slowly, the page waits for the network,
not for the kept copy. Nothing else changes: same files, same
shelf, same network.

Version 1.6.65: the local safety controls stop taxing every new
catalog, and a corrupt safety file no longer bricks the node.
Two defects in the anti-spam layer are fixed. First, the
admission ledger rewrote its whole file to disk, with a flush to
stable storage, for every single work a catalog admitted: a
fresh 750-work catalog paid about 29 seconds of that on this
machine, and the bill grew with the ledger. Admissions are
still counted exactly as before, in memory, and the file is now
written at most once every couple of seconds or every 64
admissions, and once more when a catalog finishes arriving;
the same 750 admissions now land in about 0.16 seconds. Honest
limit: a power cut can lose the last unsaved window of
admissions -- the quota is a deterrent, not accounting.
Second, a truncated or damaged local denylist or filter file
made the whole app fail to open. The damaged file is now moved
aside as a ".corrupt" copy for inspection and the control
starts empty, so the app opens and you can ban or filter
again. Nothing else changes: same shelf, same network, off by
default, and the safety controls stay purely local -- your
node, your lists.

Version 1.6.66: the lengths VOX measured for your chapters no
longer evaporate when the app closes. Until now the measured
duration and format of each chapter lived only in memory: every
restart re-measured the shelf a few chapters per refresh, so a
long book (180 chapters) took a couple of minutes of refreshes
before its lengths and its "you have heard X of Y" came back --
re-reading audio the node had already proven. Measurements are
now kept on this device, keyed by a fingerprint that is a hash
of the chapter's own verified pieces: a saved length can only
ever describe those exact bytes, never a manifest's word and
never different audio. A damaged or oversized cache file is
moved aside and the measurements simply happen again -- it can
never stop the app from opening. Honest limit: a sudden power
cut can lose the last few measurements not yet written; they
are measured again next start, and nothing else depends on
them. Nothing else changes: same shelf, same network, off by
default.

Version 1.6.67: the network list can now show only what is
already on this device. Beside the order chips there is a new
filter chip, "Only on this device": one tap and every trust
group keeps just your own works, works with a chapter already
here and verified, and partial downloads whose blocks are
already here -- the works you can actually hear without waiting
for anyone. A work known only from a catalog does not count as
here: nothing of it has arrived. Group headings and counts say
the filtered totals, honestly, and if nothing in the list is
here yet the page says so and names the filter to turn off.
The filter is this session only and purely local: it asks
nobody anything, and turning it off brings the whole list
back. Nothing else changes: same shelf, same network, off by
default.

Version 1.6.68: no user-facing change. The 1.6.67 release
added two dictionary words for its "Only on this device"
filter, and the frozen word-for-word dictionary baseline
kept by the test suite (from the cycle that split the
network words out of the public page's script) was not
extended to carry them, so the project's own continuous
integration turned red on three tests even though no word
had been lost or altered -- a full diff proved exactly two
added words per language and nothing else. The baseline now
carries the two words with their 1.6.67 values, and the
fallback set names the filter's label word explicitly.
Nothing else changes: same shelf, same network, off by
default.
