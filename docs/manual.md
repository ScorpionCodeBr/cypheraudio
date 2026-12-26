# CypherAudio (VOX) manual

*Knowledge no one can silence.*

This manual takes you from nothing to listening, step by step, assuming
no technical background. This manual describes current VOX, with the network and bundles in
the installed app; if what you see differs
from this manual, the software is newer than the page — please tell the
project so the manual can catch up.

You do not need an account. You do not need to be online to listen.
Nothing in this manual sends your data anywhere.

## Start here on Windows (no terminal)

If you only want to listen, you need none of the rest of this
manual: download the VOX installer from the project site, follow
the step-by-step wizard, and click the "VOX — Áudio" icon on the
desktop. VOX opens in its own app window — never as a browser
tab — on your machine only, with the starter shelf of 8 free
tracks already there, ready to hear offline. No terminal, no
account, no step from you beyond the click. A second click on
the icon brings the window to the front, or reopens it if you
closed it.

The numbered sections below are the advanced path — running VOX
from source, creating works, sharing bundles and operating a
volunteer node. They use a terminal and are optional: if you
installed with the installer, you do not need them to listen.

## 1. Check that Python is present

VOX runs on Python 3.10 or newer, and nothing else — no extra packages
to install.

1. Open a terminal: it is the app where you type commands. To find
   it, search for "terminal" in your system's list of apps and open
   the app with that name.
2. Type this and press Enter:

   ```sh
   python3 --version
   ```

3. If you see something like `Python 3.11.2`, it worked: any version
   from 3.10 upward is fine, and you can go on to section 2. Use
   `python3` in every command below.

If you see an error instead of the version, try the other name:

```sh
python --version
```

If you see `Python 3.10` or higher, that worked too — on your machine
the name is `python`. Use that word instead of `python3` in every
command below; the rest of each command stays the same.

If both give an error, Python is not installed yet. Install Python 3
from your system's usual software source (its app store), then repeat
this section from step 1.

## 2. Download VOX

Download the VOX folder (the release archive or a copy of the project
folder) and unpack it somewhere you can find again, such as your home
folder or your documents. You should end up with a folder containing,
among other things, a `cypheraudio` folder, a `web` folder, and a
`README.md` file.

In your terminal, move into that folder. The release zip unpacks to a
folder named `cypheraudio-vox-<version>` (for example
`cypheraudio-vox-1.0.0`); a copy of the project folder may simply be
named `cypheraudio-vox`. Use the name you actually see — for example,
if the release folder is in your home folder:

```sh
cd ~/cypheraudio-vox-<version>
```

Every command below is typed from inside this folder. Command output
is currently in English only, even when you follow the Portuguese
manual; the commands themselves are identical in both languages. This
manual uses one set of example names throughout (`work-audio` for
exported audio, `my-work.bundle.zip` for a bundle); the program may
suggest demo-flavoured names (such as `demo-audio` or `demo.zip`) in
its output — either name works, as long as you use the same name in
the next step.

## 3. Make the demo work and hear it

The demo creates a small generated work — tones, not a recording — so
you can hear VOX work without needing any audio of your own, and
without any copyright questions:

```sh
python3 -m cypheraudio demo --out node-data
```

The command prints where it put the demo work. Then open the player:
in your file browser, open the `web` folder and double-click
`index.html`, or in your web browser open that file directly. The
player page works offline and makes no external requests; once it is
open you can disconnect from the network and it keeps working.

The demo is already loaded in the player: just press play. It plays
generated tone chapters with a synchronized transcript, so you can
try every control with no files at all. Note: that button is a demo
built into the player; it does not open the work the command above
stored in `node-data`. To hear that exact work, turn its verified
chunks back into playable audio files and open one in the player's
file picker:

```sh
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir work-audio
```

This creates a `work-audio` folder with one audio file per chapter
plus each chapter's transcript. Chapter files are always zero-padded
to two digits — `chapter-01.wav`, `chapter-02.wav`, and so on, never
`chapter-1.wav` — so the matching transcript is `chapter-01.vtt`. Every
byte is checked against its hash before being written. In the player,
use "Choose audio" and pick one of those files; for the synchronized
transcript, also pick the `.vtt` file with the same name. To hear a real audio file,
use the player's file picker (audio plus an optional transcript). Try the controls:
pause and resume, move between chapters, change the playback speed,
set a bookmark, and arm the sleep timer (it counts only while playing,
pauses by itself at zero, and keeps your place). On a phone, lock the
screen while it plays: the work and chapter appear there, and the
lock-screen and headset buttons play, pause, seek, and move between
chapters (on the music shelf, between tracks) without unlocking.
Close the player,
open it again, and check that it
remembers where you stopped — that resume position is yours, stored on
your device, not on a server.

### The music shelf

The `site` folder carries a shelf of full-public-domain or CC0
music (Bach, Beethoven, Mozart, Vivaldi, and others), with the source
and license shown on each track, to hear right on the page. Do not
double-click `site/index.html`: most browsers block reading the track
list when the page is opened as a loose file, and the shelf appears
empty or shows an error. Serve the folder to your own machine only,
like this:

```sh
python3 -m http.server 8000 --directory site
```

Then open `http://127.0.0.1:8000/` in your browser and press play on
a track. That address exists only inside your device; nothing is
published. Press Ctrl+C in the terminal to stop. If someone gives you
the address of the shelf already published on the web, just open that
address — no command is needed.

**Keyboard.** You can use VOX by keyboard alone: **Alt+P** takes you
to the play/pause button from anywhere on the page, and Alt+P again
returns you to where you were (inside a text field it does not act
-- leave the field first). **Space** plays and pauses when focus is
not on a button or a field; **←/→** go back 15 seconds and forward
30, with something chosen; **Escape** closes chapters and the
transcript. The page's first two Tabs are shortcuts to the shelf
and to the player.

Close the shelf mid-track and come back later: "Continue listening"
appears at the top with where you stopped and how much is left, most
recent first, and one tap resumes exactly there. The position is
kept on that device only and is never sent anywhere; a track you
finished (or nearly) is not offered back, and "Remove from list"
forgets any entry. In the installed app, works heard from the
network are remembered the same way, chapter included: close VOX
in chapter 12 and "Continue listening" returns you to chapter 12,
where you stopped. Previous/next walk that work's chapters, and
"Chapters" in the player opens the whole list -- titles when the
work has them, the chapter you are in marked, one tap to any chapter
already complete and verified on this device; one still travelling
says so instead of pretending. The play button pauses and resumes
what is already in the player. On reopening, your newest valid place
is already waiting in the player, paused, named, at the second where
you stopped -- in the app, the book and its chapter too -- and one tap
on play resumes there. No audio is downloaded just for opening the
page: the file is asked for only when you tap, which matters on a weak
or prepaid connection. A shared link always wins and opens its own
track; if the saved chapter is not on this device yet, or the place was
nearly finished, the next valid place waits instead, and with nothing
saved the player opens empty as before and play starts the shelf from
the beginning. "Continue listening" still holds every place. Blocking a
curator or a work can also be undone in the same network section.

In the installed app, those places live in VOX itself, not in the
browser: if it opens on a different port, or you change browser or
profile on this device, "Continue listening" is the same, and
places kept by earlier versions are brought in by themselves on
the first open. None of it leaves the device -- not into the
network, a catalog or a bundle. On the public site and in a file
copy there is no app to keep them, so places stay in that browser,
as before: another browser or device does not know them. And honestly: the browser can erase those places if you clear the site data, use a private window, or the device runs short of space -- on the site there is no copy elsewhere; in the installed app the places live in VOX and do not depend on that. If the
chapter you stopped in is not on this device yet, the row says so
and your place stays saved: hearing another chapter while you
wait does not erase chapter 12, unless you choose a chapter
yourself. Whoever uses this device sees that same list, so
"Clear the whole history" erases every saved place in one gesture,
after saying how many: downloaded works stay, only the places go,
and an old browser copy does not bring them back.

Coming back after days: each "Continue listening" place says when
you stopped ("today", "7 days ago", the date), six come first and
the button with the true total ("Show all 10 places",
for example) opens the whole list. In the installed app's
network, "Most recent first" orders each group by what this device
saw arrive most recently (trust still leads), and a work first
seen within 14 days carries a seal saying when it arrived. And the
two searches talk: a name searched on the shelf that exists on the
network gains a line counting those works, one tap to see them
already filtered there; if the network search finds nothing and
the shelf has that name, it points back.

To show someone an exact moment, press "Copy link" in the player
while a shelf track is loaded: the copied address ends in
`#faixa=<track>&t=<seconds>` and whoever opens it finds that track
ready in the player, paused at that second -- they press play, the
page never plays by itself. The whole link is in the address
itself, so no server is involved and nothing about you is sent.
Two honest edges: in the installed app the address belongs to your
own device, so the player warns you to copy the link from the VOX
site when it is for someone else; and a work from the network has
no copy button at all, because its local address would be a dead
link for anyone else. Opening a link does not erase your own saved
place in that track unless you actually play or seek, a moment
past the end leaves the track at the start and says so, and a link
to a track that is not on this shelf says that too.

In the installed app, Brazilian music opens the shelf, "Play the
shelf" starts it in one tap, and the app's own section shows your
version and the official site (full shelf and updates) instead of
offering a download you already have. That section also holds
"Quit VOX": closing the window only hides VOX, which keeps running
quietly; quitting closes it for real, and the VOX icon opens it
again. A work you remove stays removed -- the next sync never
brings it back -- and on a narrow phone the player's secondary
controls (speed, sleep timer, copy link) live behind "More".

## 4. Add a recording of your own

You can turn an audio file you have the right to share — your own
voice, a lesson you recorded, a public-domain or openly licensed
recording — into a VOX work:

```sh
python3 -m cypheraudio ingest my-recording.wav --title "My lesson" \
    --author "Your name" --license CC0 --out node-data
```

**One folder, one "current work" — read this before reusing
`node-data`.** Inside a node folder, `manifest.json` is only a pointer
to the *current* work: each `demo`, `ingest`, `bundle-import`, or
`fetch` into the same `--out`/`--root` folder silently replaces that
pointer with the newest work. Nothing is deleted — every work keeps
its own manifest at `manifests/<work-id>.json`, and its chunks stay in
the store — but commands that read `node-data/manifest.json` (such as
`verify`, `bundle-export`, and `export-audio`) now act on the newest
work, not the demo. Stale files from earlier works, such as the demo
transcripts under `node-data/transcripts/`, also remain in place, so
a transcript search there can still match the old demo even after you
ingest something else. To avoid confusion, use a separate folder per
work (for example `--out node-data-my-lesson`), or expect the pointer
to swap and point commands at `manifests/<work-id>.json` for older
works.

Replace `my-recording.wav` with your file's name and location. VOX
reads the audio, stores it as one chapter of small verified chunks, and
creates a manifest that identifies the work by its hash. The command
prints the work's identity; anyone who later receives the audio can
check, from that identity, that the bytes are exactly the ones you
ingested.

**With a transcript, if you have one.** Add `--transcript
my-lesson.vtt` (or `my-lesson.srt`) to the same command (in the
installed app, the add-audio form has an optional transcript field).
WebVTT and SRT are both welcome — UTF-8 or Windows-1252 (what
subtitle tools on Windows often save; it is normalized to UTF-8
before the hash, so the same words are the same work either way),
each spoken line timed with
its end never before its start, at most 4 MB of text for the chapter.
A UTF-8 .vtt is kept byte for byte, unless a long file splits
into parts, when its words are cut with them (see below). An .srt,
the file a person usually
actually has, is converted to WebVTT as the work is created: wrong or
missing indexes, formatting tags and positioning are dropped, timings
are never guessed, and a backwards or malformed timing, plain text, or
binary or damaged text (save it as UTF-8 first) is refused plainly,
before anything is stored, so a bad file never leaves a half-added
work. A good one is born with the work: the hash of the stored WebVTT
goes into the manifest and those bytes replicate with the audio, so
whoever downloads the work can search the text and jump to the
passage, with the same hash proof as the audio. Two honest limits: a
transcript only joins at creation — an existing work never changes
identity, so giving it a transcript means ingesting the audio again
with the text, a new work beside the old one — and the hash proves the
stored transcript (for an .srt, the converted one), never that the
text matches the audio. Only you know that.

**Share only what you have the right to share.** A recording can be
protected by copyright even when the words being read are public
domain. When in doubt, ask the person who made the recording, or record
your own reading.

## 5. Share a work between computers (bundles)

The truth first, because this manual used to promise more: today a
phone can neither make nor open a bundle. Bundles are made and received
only in the app installed on a computer (or the command line). If a VOX
.zip reaches you by message on your phone, keep the file and open it in
VOX on the computer, under "Import a bundle" -- do not unzip it. On a
phone this page plays the shelf and downloads tracks; a file door in the
browser does not exist yet, and nothing here promises when it comes.

A bundle is a single file containing a work, made to travel without a
server — by cable, memory card, local network, or any way you can move
a file to another device.

**In the installed app, no commands needed.** A work wholly on your
device has a "Bundle for another device" button on its card, with the
size said before the tap; the verified file downloads on that device,
ready to carry however you like. On the other device, "Import a bundle
from another device" (in the VOX network section, which is there
whether the network is on or off) takes the file -- first as a preview, storing and removing nothing: the work, its real size (a small zip can become hundreds of MB, and that is the number shown), chapters, transcript, whether you already hold it, and exactly which unpinned works would leave to make room, or that it does not fit. You tap "Import" or "Cancel"; if the shelf changes between preview and tap, VOX refuses and asks for a fresh preview, never removing more than was said. On import, every audio block,
the transcript and the manifest are checked before anything is stored,
so a damaged or tampered bundle does not get in, a work you already
hold complete is said so instead of duplicated, a partial copy is
completed, and a transcript the bundle does not carry is counted
aloud. The wait is said honestly: the bar shows only
the real percentage of the file sent to VOX on this device; checking
and storing then gets no invented number, because the app exposes no
such phase. "Cancel import" while sending throws the interrupted
bundle away (unless it had already arrived whole at the instant of
the tap); while checking, it only stops the waiting -- the work may
still land, and the list updates by itself. The work then appears ready to hear, under "From bundles you
imported" (or in the group a catalog already
had it in), and a "Listen now" button beside the success word plays
it at once if you tap it -- nothing starts unasked, a duplicate you
already held is offered the same, and if the work leaves the device
the button goes with it and the line says so. Neither direction switches the network on or announces
anything, and the file carries neither your shelf name nor your key.
One bundle carries one work, up to about 512 MB; a larger work gets no
bundle button at all -- its card says both sizes before any tap, that it
stays listenable here, and the real roads left: another device can try
downloading it over the VOX network with both connected, or you can add
a smaller copy, or the audio as separate smaller works. VOX does not
split a bundle for you, and it does not promise to. A whole work without its
optional transcript bundles too: the audio travels verified and the
lack is counted on screen, so the work can keep passing hand to hand.
Once the hash-proven manifest is on the device, it -- not a catalog
entry that may err or lie -- names title, author, license, chapters
and size on the card, in the player and in the auto-download budget.
The public site has no
backend, so this door exists only in the installed app.

The same journey by command line, for a node folder:

Export a work as a bundle:

```sh
python3 -m cypheraudio bundle-export node-data/manifest.json \
    --root node-data --out my-work.bundle.zip
```

Copy `my-work.bundle.zip` to the other device however you like. On
that device, inside its VOX folder:

```sh
python3 -m cypheraudio bundle-import my-work.bundle.zip --root node-data
```

Import checks every chunk against its hash before accepting anything.
If the file was damaged or altered on the way, the import refuses the
bad pieces instead of silently playing wrong audio. After a successful
import, the work is stored in that node directory, ready to serve
to others or export again. It is not yet a file the player can open:
inside `node-data` it lives as verifiable chunks with no extension.
To listen, turn the chunks back into playable audio files:

```sh
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir work-audio
```

This creates a `work-audio` folder with one file per chapter (plus
each chapter's `.vtt` transcript, when there is one), checking every
byte against its hash before writing. Open the player
(`web/index.html`), use "Choose audio", pick a file from
`work-audio`, and press play. This works with the origin device
switched off: after import, nothing is fetched from outside.

(`extract-audio` is the same command under its other name.)
## 6. Run a volunteer node

If you have a machine that can stay on, you can help others fetch
works by running a node:

```sh
python3 -m cypheraudio serve --root node-data --port 8765 --host 0.0.0.0
```

`--host 0.0.0.0` is what lets other devices on your network connect;
without it, the node answers only on this device. Network devices may
also upload works to your node, but only up to its storage budget
(1 GiB by default; adjust with `--max-store-mib`).

The node serves manifests and chunks of the works in your local store.
The address it prints is for other VOX devices to fetch works from,
not a page for you to open and listen to — opening that address in a
browser shows no player, and that is the correct behavior.
It does not need an account, and it cannot make anyone accept wrong
audio: every chunk a listener fetches is checked against its hash, so
a faulty or dishonest node is detected, not obeyed. Press Ctrl+C to
stop the node.

### Fetch a work from another node

On the receiving device, inside its VOX folder, fetch a work from a
node that is serving it. You need the node's address and the work's
identity (`<work-id>`, the hash the ingesting command printed):

```sh
python3 -m cypheraudio fetch http://<node-address>:8765 <work-id> --root node-data
```

`fetch` downloads the work's manifest, its audio chunks, and its
transcripts, checking every piece against its hash before accepting
it; wrong or altered bytes are refused, not played. The fetched work
becomes the current work in `node-data` (the `manifest.json` pointer
described in step 4). Then verify it and turn it into playable audio
files:

```sh
python3 -m cypheraudio verify node-data/manifest.json --root node-data
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir work-audio
```

After a successful fetch, the origin node can go offline: everything
needed is already on your device, hash-verified, and listening needs
no connection.

Running a node means other devices connect to yours. Only run one on a
network where that is acceptable to you, and remember that a node
reveals that your device holds the works it serves. If that is a
concern, do not serve; listening and bundle-sharing work fine without
it. See [`security.md`](security.md) and
[`threat-model.md`](threat-model.md) for the honest details.

## 7. Find a moment in a transcript

Where a work has a transcript (a WebVTT or SRT text file with
timestamps), you can search the words and jump to that minute. If you
created the demo in step 3, its Portuguese transcript is already on
disk, and this search really matches it (note: if you later ingested
another work into the same `node-data`, the demo transcript file is
still there, as step 4 explains — this searches the demo, not your
new work):

```sh
python3 -m cypheraudio transcript-search node-data/transcripts/chapter-01.vtt "conhecimento"
```

For your own work, search its transcript file instead, with a word
that is actually spoken in it.

In the player, searching the transcript shows matching lines; choosing
one moves playback to that point in the audio. This is the fastest way
to revisit one explanation inside a long lecture.

## 8. Verify a work

To check that a work on your device is complete and unaltered:

```sh
python3 -m cypheraudio verify node-data/manifest.json --root node-data
```

With `--root node-data`, verification validates the manifest,
recomputes the work identity, and checks every stored audio byte
against its hash (transcripts included): a missing or corrupted
chunk makes verification fail, saying what is missing. The same
audio check runs when the manifest sits inside its node directory
even without `--root`. Verifying a manifest copied on its own,
with no `chunks/` beside it and no `--root`, checks only the
manifest — the command says plainly that the audio was not checked.
## 9. Plan a selective sync before downloading anything

A catalog can hold far more than a cheap phone can keep. Before
fetching anything, you can ask which works a policy of yours would
replicate — by language, by a largest single work, and by a total
storage budget:

```sh
python3 -m cypheraudio sync-plan catalog.json --language pt-BR --max-total-bytes 500000000
```

The command downloads nothing. It prints the works it would take,
each skipped work with its reason (another language, over the
per-work limit, over the total budget), and a `plan sha256:` line:
two people with the same catalog and the same policy get the same
hash, so plans can be compared exactly. A catalog whose signature
does not verify is refused, exactly as in `catalog-search`; an
unsigned catalog is labelled as unsigned. `--order` chooses
`smallest_first` (the default), `fewest_chapters` or `work_id`.

## The network in the installed app (opt-in)

Open VOX and use **"Rede e pacotes"** ("Network and bundles") at the
top, or find **"Rede VOX"** below the shelf. The network is off
until you press **"Conectar à rede"**; the line above the button
says the essential part and the text just below explains what
connecting means (your shelf and IP become visible to
peers, the catalog syncs by itself, your audio is served within
limits, no account). Once connected, audio other people added
appears under "Novos na rede" — press **Ouvir** or **Baixar**; every
block is hash-verified. Put your own audio on your shelf with
"Colocar um áudio na minha prateleira". Follow a curator to receive
their future works automatically; block curators or works you do not
want. If automatic discovery cannot reach someone (router or
carrier NAT), add their peer address or a shared meeting point
manually in the same section. "My shelf's name", also there, lets
you name your shelf instead of showing a key code: optional, seen
by peers in your signed catalog when the network is on, and a label
only -- anyone may pick the same words, the key stays the identity,
and leaving it empty returns to the automatic name. Full design
and honest limits:
[`network.md`](network.md).

If you close the app in the middle of a download, the blocks that
already arrived stay on this device -- and so does your ask. Works
you tapped download on are remembered: one downloads at a time, in
the order you tapped, the rest show their place in the queue, and a
connection that drops is tried again by itself after a growing
wait (thirty seconds up to six hours), always resuming where it
stopped. Reopening the app shows the same queue. With the network
off nothing dials: the ask waits, and switching the network on is
what starts it. You can pause an ask and continue it later, cancel
it for good, or remove the blocks already here to free space -- it
asks first, naming them, and blocks another work uses stay. If a
work no longer fits, it stops and says so instead of evicting
anything new on its own; tapping again, after freeing space, is
the way on. Blocks left by older versions, with no remembered ask,
never start by themselves: their card says how many you have and
offers "Continue the download".

No ask of yours stays invisible. If a work you asked for leaves the
catalogs this device knows -- a new catalog edition without it, a
curator you blocked afterwards -- the ask appears under "Your waiting
asks", with the name the work had when you asked, the reason in plain
words, and the same pause, continue and cancel buttons. An old ask
with no name kept appears too, saying so. Waiting is no promise of
arrival: it depends on someone who holds the work being on the
network. The kept name stays on this device only; it never leaves in
a catalog, a bundle or an announcement.

Keep the device's date and time right -- on automatic, if you can.
Announcements are signed and short-lived, so a clock more than about
an hour off refuses other devices and the network can look empty.
When several signed devices, through more than one channel, are
refused only because of the time, the network card says your clock
looks behind or ahead and what to check; nothing is accepted out of
date because of that note, and one device alone never triggers it.
With only one channel reachable the note may never appear, so an
empty network is still worth a look at the clock yourself.

## Safety notes

- **No account, no telemetry.** If anything claiming to be VOX asks you
  to register before listening, it is not behaving like VOX.
- **A signature is not a guarantee of truth.** A signed catalog proves
  who published it and that it was not altered. It does not prove the
  audio is accurate, legal, or safe. Choose curators the way you choose
  who to trust in person.
- **Hashes prove sameness, not goodness.** Verification proves the
  audio is exactly the audio the manifest describes. It cannot tell
  you whether listening to it is wise or lawful where you are.
- **Serving reveals.** Running a node shows connecting devices which
  works you hold. Fetching from a node shows that node what you asked
  for. Bundles exchanged in person reveal the least.
- **Keep your keys private.** If you publish a catalog, your signing
  key is your identity as a curator. Anyone who copies it can publish
  as you. Never share it, and keep a backup somewhere only you control.
- **No independent review yet.** VOX v1.0 has not had an independent
  external security review. Do not rely on it where a failure would
  put you in danger.

## Troubleshooting

**`python3: command not found`** — Python is not installed, or not on
the path your terminal searches. Try `python --version`; if that works,
use `python` in place of `python3` everywhere. Otherwise install
Python 3.10 or newer from your system's usual software source and try
again.

**The version is older than 3.10** — VOX needs 3.10 or newer. Install a
newer Python alongside the old one; you do not need to remove the old
version.

**`No module named cypheraudio`** — You are probably not inside the VOX
folder. Move into it with `cd` (step 2) and repeat the command. The
folder must contain the `cypheraudio` subfolder.

**The player page opens but does not show my work** — The player does
not read the `node-data` folder by itself; it plays the built-in demo
or a file you choose. Run `export-audio` (step 3 or 5) to create the
playable files in `work-audio` and pick one with "Choose audio".

**The music shelf opens empty or with an error** — You probably
double-clicked `site/index.html`, and the browser blocked the track
list. Serve the folder to your own machine as in step 3 ("The music
shelf") and open `http://127.0.0.1:8000/`.

**Playback stops or a chapter will not start** — The chapter may not
have finished downloading; VOX plays what is present and keeps fetching
the rest when a network is available. On a weak link, give it time, or
get the work as a bundle from someone nearby (step 5). Run `verify`
(step 8) to check whether stored audio is complete. If the player
instead says this browser does not play a named format (Ogg Opus,
say), the file is whole and the browser is the limit: VOX measured
the chapter it holds, never took a manifest's or a peer's word for
it, and the download button in the player hands you that chapter's
file for another player -- or use another browser. A chapter in
another format plays normally, and your saved place is untouched.

**Import refuses a bundle** — Some chunk did not match its hash: the
file was damaged or changed in transit. Get a fresh copy of the bundle
and import again. Do not try to force it; the refusal is the protection
working.

**Ingest rejects my file** — VOX reads WAV, MP3, Ogg, FLAC, AAC, M4A,
and WebM audio (Opus or Vorbis, including a browser recorder's file
with no stated length), judged by its contents, never its name. A
WebM holding only video (or no reachable audio), and Matroska (`.mka`/`.mkv`, which no
browser player promises), are refused rather than stored as works
that may never play. A WebM that carries real audio together
with video -- a recorded talk, say -- is accepted, as with M4A,
and plays; be aware the whole file, video included, is what
occupies your disk and the shelf cap, so audio alone travels
farther. If your recording is in another format, convert
it to one of these first. If
the error mentions rights or provenance, it is reminding you to share
only what you have the right to share (step 4).

**My long audio went in whole, not in parts** — Splitting is
offered, ticked, for a file you add yourself that is over 25
minutes -- duration decides, so an hour of speech well compressed
counts however light it is, down to a 2 MiB floor under which the
whole file arrives about as fast as a first part would --
and is MP3, AAC-ADTS, WAV or Ogg Vorbis/Opus, cut without
re-encoding into parts of about 10 minutes that each play alone.
FLAC (including in an Ogg coat), M4A and WebM cannot be split here
yet; one too short or light, or one that cannot be cut safely -- an
Ogg made of chained or mixed streams, truncated, or with a clock
that lies -- also goes in whole, and the form says which. Ogg parts
carry no embedded tags or cover (the work itself already names the
title and author, and a cover-sized comment in every part would
tax a weak link).
A transcript added with the file is cut with the parts and rebased
to each part's real clock: a line crossing a cut is in both parts,
clipped there, a part with no words declares no transcript, and
words past the audio's end stay in the last part. Words, speaker
and times survive the cut; comments, cue settings and formatting
do not -- untick the split to keep a chosen .vtt byte for byte.
Unticking keeps the single original file,
byte for byte; split, the work keeps the parts instead, and no
seam is gapless -- a fraction of a second can blur where a part
begins (Opus is exact in length; Vorbis loses about twenty
milliseconds per seam). Nothing here needs a server, and there is still no live
volunteer network: parts help whoever downloads from a holder who
is actually reachable, NAT limits included.

**Everything worked, but slowly** — Audio is heavier than text, and
cheap devices and weak links are exactly what VOX is designed for, so
slowness is expected to be survivable, not absent: chapters arrive one
at a time, downloads resume instead of restarting, and playback starts
from what is already present.

If none of this helps, note the exact command you typed and the exact
message you saw, and report both to the project. A precise report is
the fastest route to a fix — and, for a manual bug, to a better manual.
