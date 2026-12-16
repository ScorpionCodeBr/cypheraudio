# CypherAudio (VOX) — v1.0 specification and denominator

VOX is the sister project of CypherLibrary (LIV): LIV keeps the books, VOX
speaks them. Slogan: "knowledge no one can silence" /
"conhecimento que ninguém pode calar".

Design principle: close the access gap. Cheap phones, truly offline,
no mandatory account, small resumable files (audio replicates per chapter),
Portuguese audio as a first-class path, device-to-device sharing without
servers. Reach over features.

## v1.0 denominator (20 slices, 5% each)

Complete software, buildable and testable without adoption. A living
volunteer network and an independent external review are post-1.0 honest
limits, never gates.

Status: all 20 slices below are done (100% of this denominator), as
stated in the README table. Independent post-acceptance checking found
flaws after v1.0 was declared; fixing them is ongoing post-1.0
hardening. The slice states therefore mean "denominator slice built",
not "flawless", and no claim beyond that evidence is made.

1. Hash-identified works and chapters (manifest, canonical JSON, validation)
2. Verifiable chunks (splitting, hashes, Merkle proofs, chunk store)
3. Signing (Ed25519, pure standard library, RFC 8032 vectors)
4. Signed catalog and curator collections
5. Volunteer node protocol (serve/fetch chunks and manifests, hash-checked)
6. Audio probing (WAV/MP3/Ogg duration, rate, channels; bitrate planning)
7. Play-while-downloading scheduler and resumable downloads
8. Player core (chapters/markers, resume position, speed, bookmarks)
9. Searchable transcript with jump-to-minute (WebVTT/SRT)
10. Device-to-device bundles (export/import, fully hash-verified)
11. Command line (demo, ingest, serve, fetch, verify, bundle, transcript search)
12. Installable offline web player (no account, no external requests)
13. Starter commons catalog with provenance (nothing copyrighted bundled)
14. Manuals (English and Portuguese) and security-review package
15. Bad-days behaviour suite (corruption, offline node, partial downloads,
    storage pressure, clock skew — emulated, labelled as emulation)
16. Accessibility and low-end budgets verified by tests
17. Adversarial pass and fixes
18. Human-use final acceptance (install from zero by the manual only, second
    node, origin off, work accessible and hash-verifiable, visible aesthetics)
19. Hidden rigorous clients (three personas) and fixes
20. Release packaging, site, and final verification

## Shared conventions

- Python 3.10+, standard library only. No mandatory account, no telemetry.
- Canonical JSON (single identity definition, `manifest.canonical_json`;
  node and bundle delegate to it, never a local dumps): strict JSON types
  only (no tuples/sets/bytes/non-string keys, no NaN/Infinity, numbers
  within 2^53, bounded depth), strings and keys NFC-normalized, integral
  floats spelled as ints (`60.0` is `60`, `-0.0` is `0`), then
  `json.dumps(obj, sort_keys=True, separators=(",", ":"),
  ensure_ascii=False).encode("utf-8")`. Same work, same identity,
  regardless of spelling.
- Merkle trees are domain-separated: leaf node `sha256(0x00 || leaf)`,
  internal node `sha256(0x01 || left || right)`, empty tree
  `sha256(0x02)`, odd levels padded with the fixed sentinel
  `sha256(0x03)` (never by duplicating the last leaf). Proof depth is
  capped; `verify_proof` optionally binds leaf count and index.
- Hashes are SHA-256 hex (64 lowercase hex chars). Chunk size default
  256 KiB so a cheap phone on a weak link resumes quickly.
- Invalid input raises `ValueError` with a plain-language message.
- American English in code and docs; `README.pt-BR.md` kept in sync.
- No personal data and no company names anywhere in the repository.
- Never bundle copyrighted audio; bundled shelf recordings are full
  public domain or CC0 only (no CC BY), with provenance recorded per
  work.

## Module contracts (parallel fronts, disjoint files)

- `cypheraudio/manifest.py` — `canonical_json`, `sha256_hex`, `Chapter`,
  `WorkManifest` (`work_id`, `to_dict`/`from_dict`, `validate`).
- `cypheraudio/chunks.py` — `split_bytes`, `chunk_hashes`, `verify_chunk`,
  `merkle_root`, `merkle_proof`, `verify_proof`, `MemoryChunkStore`,
  `FileChunkStore`.
- `cypheraudio/signing.py` — `generate_keypair`, `sign`, `verify` (Ed25519).
- `cypheraudio/catalog.py` — `CatalogEntry`, `Collection`, `SignedCatalog`
  (`sign`, `verify`, `search`, `to_dict`/`from_dict`).
- `cypheraudio/node.py` — `NodeStore`, `make_server`, `fetch_chunk`,
  `fetch_manifest`.
- `cypheraudio/audio_probe.py` — `AudioInfo`, `probe_bytes`, `probe_file`,
  `estimate_bytes`, `seconds_for_bytes`.
- `cypheraudio/scheduler.py` — `priority_order`, `BandwidthEstimator`,
  `ResumableDownloader`.
- `cypheraudio/player.py` — `Bookmark`, `PlayerState` (advance/seek/speed/
  bookmarks, atomic save/load).
- `cypheraudio/transcript.py` — `Cue`, `parse_vtt`, `parse_srt`, `search`,
  `cue_at`, `format_timestamp`.
- `cypheraudio/bundle.py` — `export_bundle`, `import_bundle`.
- `cypheraudio/starter.py` + `data/starter_commons.json` — provenance catalog
  and a generated (copyright-free) demo work.
- `cypheraudio/cli.py` — `main(argv=None) -> int`.
- `web/` — offline player (`index.html`, `app.js`, `style.css`,
  `manifest.webmanifest`, `sw.js`), zero external requests.
