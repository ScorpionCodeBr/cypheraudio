# CypherAudio (VOX) manual

*Knowledge no one can silence.*

This manual takes you from nothing to listening, step by step, assuming
no technical background. VOX is early software building toward v1.0, so
some screens and commands may still change; if what you see differs
from this manual, the software is newer than the page — please tell the
project so the manual can catch up.

You do not need an account. You do not need to be online to listen.
Nothing in this manual sends your data anywhere.

## 1. Check that Python is present

VOX runs on Python 3.10 or newer, and nothing else — no extra packages
to install.

1. Open a terminal (the app where you type commands).
2. Type this and press Enter:

   ```sh
   python3 --version
   ```

3. You should see something like `Python 3.11.2`. Any version from 3.10
   upward is fine.

If you see an error instead, Python is not installed yet, or it is
installed under a different name. Try `python --version`. If that also
fails, install Python 3 from your system's usual software source, then
repeat this step. Use `python3` in every command below; if only
`python` works on your machine, use that word instead — the rest of
each command stays the same.

## 2. Download VOX

Download the VOX folder (the release archive or a copy of the project
folder) and unpack it somewhere you can find again, such as your home
folder or your documents. You should end up with a folder containing,
among other things, a `cypheraudio` folder, a `web` folder, and a
`README.md` file.

In your terminal, move into that folder. For example, if it is in your
home folder:

```sh
cd ~/cypheraudio-vox
```

Every command below is typed from inside this folder.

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
try every control with no files at all. To hear a real audio file,
use the player's file picker (audio plus an optional transcript). Try the controls:
pause and resume, move between chapters, change the playback speed,
and set a bookmark. Close the player, open it again, and check that it
remembers where you stopped — that resume position is yours, stored on
your device, not on a server.

## 4. Add a recording of your own

You can turn an audio file you have the right to share — your own
voice, a lesson you recorded, a public-domain or openly licensed
recording — into a VOX work:

```sh
python3 -m cypheraudio ingest my-recording.wav --title "My lesson" \
    --author "Your name" --license CC0 --out node-data
```

Replace `my-recording.wav` with your file's name and location. VOX
reads the audio, stores it as one chapter of small verified chunks, and
creates a manifest that identifies the work by its hash. The command
prints the work's identity; anyone who later receives the audio can
check, from that identity, that the bytes are exactly the ones you
ingested.

**Share only what you have the right to share.** A recording can be
protected by copyright even when the words being read are public
domain. When in doubt, ask the person who made the recording, or record
your own reading.

## 5. Share a work phone to phone (bundles)

A bundle is a single file containing a work, made to travel without a
server — by cable, memory card, local network, or any way you can move
a file to another device.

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
to others or export again. To listen, extract the chapters as playable
audio files (no player opens the stored chunks directly):

```sh
python3 -m cypheraudio extract-audio node-data/manifest.json \
    --root node-data --out-dir audio
```

That writes one hash-verified audio file per chapter into `audio`;
open one in the player with the file picker, or in any audio player.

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
It does not need an account, and it cannot make anyone accept wrong
audio: every chunk a listener fetches is checked against its hash, so
a faulty or dishonest node is detected, not obeyed. Press Ctrl+C to
stop the node.

Running a node means other devices connect to yours. Only run one on a
network where that is acceptable to you, and remember that a node
reveals that your device holds the works it serves. If that is a
concern, do not serve; listening and bundle-sharing work fine without
it. See [`security.md`](security.md) and
[`threat-model.md`](threat-model.md) for the honest details.

## 7. Find a moment in a transcript

Where a work has a transcript (a WebVTT or SRT text file with
timestamps), you can search the words and jump to that minute:

```sh
python3 -m cypheraudio transcript-search node-data/transcripts/chapter-01.vtt "the words you remember"
```

In the player, searching the transcript shows matching lines; choosing
one moves playback to that point in the audio. This is the fastest way
to revisit one explanation inside a long lecture.

## 8. Verify a work

To check that a work on your device is complete and unaltered:

```sh
python3 -m cypheraudio verify node-data/manifest.json
```

Verification validates the manifest, recomputes the work identity
from it, and — when the manifest sits in its node directory, as above —
checks every stored chunk against its hash: missing or corrupted
audio fails the check with a count, instead of being waved through.
Verifying a manifest copied on its own, with no `chunks/` beside it,
says plainly that the audio was not checked.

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
- **Early software.** VOX is building toward v1.0 and has not had an
  independent external security review yet. Do not rely on it where a
  failure would put you in danger.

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

**The player page opens but shows no works** — Run the demo first
(step 3) so there is a work to show, and make sure you opened
`web/index.html` from the same VOX folder where you ran the commands.

**Playback stops or a chapter will not start** — The chapter may not
have finished downloading; VOX plays what is present and keeps fetching
the rest when a network is available. On a weak link, give it time, or
get the work as a bundle from someone nearby (step 5). Run `verify`
(step 8) to check whether stored audio is complete.

**Import refuses a bundle** — Some chunk did not match its hash: the
file was damaged or changed in transit. Get a fresh copy of the bundle
and import again. Do not try to force it; the refusal is the protection
working.

**Ingest rejects my file** — VOX reads WAV, MP3, and Ogg audio. If your
recording is in another format, convert it to one of these first. If
the error mentions rights or provenance, it is reminding you to share
only what you have the right to share (step 4).

**Everything worked, but slowly** — Audio is heavier than text, and
cheap devices and weak links are exactly what VOX is designed for, so
slowness is expected to be survivable, not absent: chapters arrive one
at a time, downloads resume instead of restarting, and playback starts
from what is already present.

If none of this helps, note the exact command you typed and the exact
message you saw, and report both to the project. A precise report is
the fastest route to a fix — and, for a manual bug, to a better manual.
