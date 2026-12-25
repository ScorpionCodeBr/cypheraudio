# The VOX music shelf

*Knowledge no one can silence — and music anyone may share.*

The music shelf is a small starter collection of recordings that
anyone may copy, share and mirror without asking permission: at least
eight tracks, each one small enough for a cheap phone (no file over
10 MiB), each one identified by its SHA-256 hash so any copy can be
checked against the catalog.

The shelf exists so VOX is useful from the first minute. You do not
need an account, you do not need to find your own audio first, and you
do not need to wonder whether sharing a track is allowed: every track
on the shelf is free to share, with its provenance and license written
down next to it.

The catalog lives in `data/music_shelf.json`. The page reads its
mirror, `site/shelf.json`, and the audio files live under
`site/audio/`. For each track the catalog records, among other
fields: an `id`, titles in Portuguese and English (`title_pt`,
`title_en`), the `composer` and `composer_death_year`, the
`performer`, where the recording came from (`source_page` and
`source_file_url`), its `license` and `license_url`, attribution text
in both languages (`attribution_pt`, `attribution_en`), the `file`
path, its size in `bytes`, its `sha256`, its `duration_seconds`, its
`format`, and any `chapters`.

## The license rule: an old composition is not enough

Only two licenses may enter the shelf:

- **CC0** (for example, "CC0 1.0"), and
- **Public domain** — full public domain, with performer, orchestra
  and recording rights extinct or expressly renounced.

Anything else stays out — including CC BY, even with attribution,
licenses with non-commercial, no-derivatives or share-alike
conditions, and anything whose license is unclear. The shelf carries
no performer or orchestra rights at all: nobody has to pay anyone.

The important part: **an old composition does not make a recording
free.** A piece written centuries ago may be in the public domain as
a composition, while a modern recording of it still belongs to the
performer or to whoever produced the recording. The same applies to
a modern arrangement or edition of an old piece. So the question is
never only "when did the composer die?" — it is "under what license
was *this recording* released?" A track enters the shelf only when
the recording itself is CC0 or full public domain, and the catalog
points to the source page that says so.

## Listening on the site and downloading

Open the shelf page, `site/index.html`, in a browser. Each track can
be played right there and downloaded as a file for offline listening.
The page loads nothing from outside: no external scripts, styles,
fonts or images, so it works on a slow connection, on a cheap phone,
and from a local copy of the folder with no connection at all. The
only outward links are plain text links to each track's source and
license pages, and those are fetched only if you choose to click
them.

On the public site, after one online visit the shelf page itself
opens with no connection (the music does not come along). The
network is still asked first: with a kept copy it gets three
seconds to start answering; if nothing starts in that time, the
copy from your last visit opens instead of a blank page -- but if
the answer starts and then drips in slowly, the page waits for the
network, not the copy -- and the copy updates itself as soon as
the network answers. A first visit waits for the
network however slow it is, and a file the site removed stays
removed.

After downloading, a track is yours to keep, copy to another device,
and pass on — that is the point of the shelf. Attribution text is
kept as provenance and courtesy, never as a license condition.

The recordings were made decades and continents apart, and their
volumes differ by almost 20 dB: the player levels between tracks by
attenuation only, using a loudness measurement of each exact file
pinned in the shelf record (`gain_db`, built by
`tools/build_shelf_gains.py`), so the next track no longer starts
with a startling jump. Nothing is ever amplified, and the files
themselves are never altered — a downloaded track sounds exactly
as recorded.

## Verifying a file's hash

Every track in the catalog carries the SHA-256 hash and the exact
size of its file. To check that a copy is intact and is really the
catalogued recording, compare both.

On Linux:

```sh
sha256sum site/audio/<file>
ls -l site/audio/<file>
```

On macOS:

```sh
shasum -a 256 site/audio/<file>
```

On Windows:

```bat
certutil -hashfile site\audio\<file> SHA256
```

The printed hash must match the track's `sha256` field in
`data/music_shelf.json` exactly, and the size must match its `bytes`
field. If either differs, the copy is damaged or is not the
catalogued recording — download it again from a copy you trust. The
shelf's automated tests (`tests/test_music_shelf.py`) check the same
things for every track: license, size, hash, duration, titles and
attribution.

## Proposing a new track

New tracks are welcome, but provenance is not optional. A proposal
must include everything the catalog needs, so that anyone can retrace
where the recording came from and why it may be shared:

1. **The recording's license, with evidence.** A link to the source
   page (`source_page`) that states the license of the recording
   itself, the direct file link it came from (`source_file_url`), the
   license name (`license`) and its text (`license_url`). Only CC0,
   public domain or CC0. If the source page does not clearly free
   the recording, the track does not enter — no exceptions for famous
   pieces or old composers.
2. **Who made it.** The `composer`, the `composer_death_year`, and
   the `performer` of this recording. If a modern arrangement or
   edition is involved, say so and show that layer is free too.
3. **Attribution, exactly as required.** `attribution_pt` and
   `attribution_en`, ready to display next to the track as provenance
   and courtesy.
4. **Titles in both languages.** `title_pt` and `title_en`.
5. **The file itself.** One audio file of at most 10 MiB, with its
   `format`, `duration_seconds`, size in `bytes`, `sha256` hash, and
   `chapters` if the recording has natural parts. Prefer a format
   that plays everywhere and stays small; if the source file is
   larger than the limit, say what was converted and how, and keep
   the source link so the original remains reachable.

If any of these cannot be shown, the honest answer is to leave the
track out until it can. A short shelf that is certainly free is worth
more than a long one that is probably fine.
