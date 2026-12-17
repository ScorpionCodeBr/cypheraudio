# VOX release packaging

*Knowledge no one can silence.* Portuguese: [`release.pt-BR.md`](release.pt-BR.md).

## For non-technical users (no terminal)

1. **Windows:** download `CypherAudio-Setup-<version>.exe` from the
   project site (the sha256 is printed beside the button) and follow
   the step-by-step wizard in Portuguese. No administrator rights, no
   Python to install, no account: everything VOX needs is inside the
   installer, including a starter shelf of 8 full-public-domain/CC0
   tracks. It leaves a "VOX — Áudio" icon on the desktop and in the
   Start Menu; one click opens the player in your browser, on this
   computer only, with no black terminal window. Installing a newer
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
4. To stop VOX on Windows, close the browser tab; the player keeps
   running quietly for the next click on the icon. On Linux/macOS,
   close the launcher window (or press Ctrl+C in it).

The small archive does not carry the ~122 MB music-shelf audio; the
shelf plays on the project site, and the `-full` archive
(`--with-audio`, below) carries every track for fully offline listening.
Every shelf recording is full public domain or CC0, with source and
license shown on its card.

## Verifying a download

`SHA256SUMS.txt` ships next to the archives. On Linux/macOS:
`sha256sum -c SHA256SUMS.txt`. On Windows PowerShell:
`Get-FileHash cypheraudio-vox-<version>.zip`. The hash must match the
line in `SHA256SUMS.txt` exactly; if it does not, do not run it —
download again. Each archive also contains `RELEASE-MANIFEST.json`
with the SHA-256 of every file inside it.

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
