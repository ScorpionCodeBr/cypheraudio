# VOX release packaging

*Knowledge no one can silence.* Portuguese: [`release.pt-BR.md`](release.pt-BR.md).

## For non-technical users (no terminal)

1. Download the release archive (`cypheraudio-vox-<version>.zip`) and
   unzip it anywhere you can find again.
2. **Windows:** open the `packaging` folder and double-click
   `VOX-Windows.bat`. It finds Python for you, starts VOX on this
   computer only (127.0.0.1), and opens your browser. No administrator
   rights, no account. If Python 3.10+ is missing, the window explains
   in Portuguese and English how to install it, and stays open so you
   can read it.
3. **Linux/macOS:** double-click or run `packaging/VOX-Linux-mac.sh`.
4. **No Python at all:** open `packaging/VOX.html` in any browser. It is
   the complete offline player in a single file — demo tones, your own
   audio files, chapters, speed, bookmarks, transcripts — with zero
   external requests.
5. To stop VOX, close the launcher window (or press Ctrl+C in it).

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

- The Windows launcher is verified by inspection and by running its
  Python target locally; it has not run on a physical Windows machine
  in this environment (emulation, labelled as such).
- The single-file player cannot use the service worker, so it does not
  install as an app; the `web/` folder served locally does.
- No installer signing: checksums prove the bytes match the published
  release, not who published them.
