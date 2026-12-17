# Contributing to CypherAudio (VOX)

Thank you for helping build knowledge no one can silence. VOX is early
software building toward v1.0; the specification and the v1.0
denominator in [`docs/spec-v1.md`](docs/spec-v1.md) are the source of
truth. If a change and the spec disagree, one of them must be fixed in
the same contribution — never silently.

## Helping without code

Most help VOX needs right now is not code:

- **Test the Windows installer** on a real machine and report the
  result (Windows version, what you clicked, what happened, exact
  error text if any). Use the bug template; "it worked" reports count
  too.
- **Run a node** with "Connect to the network" switched on sometimes,
  and report whether catalogs from elsewhere ever appeared. A living
  volunteer network does not exist yet; honest "nobody was online"
  reports are data, not failure.
- **Record or suggest audio** that is full public domain or CC0 only,
  with provenance: where the recording came from and the evidence it
  is free. Never CC BY. A recording can be protected even when the
  underlying text is public domain. Use the public-domain audio
  template.
- **Translate or review translations** (Portuguese/English first),
  aiming for plain language a non-technical person can follow.
- **Fix the help:** if the manual confused you, open an issue naming
  the exact step. Confusion is a bug in the manual.

Good starting points are labelled
[good first issue](https://github.com/ScorpionCodeBr/cypheraudio/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).
Each one states what "done" means. There is no mentorship program;
questions in the issue itself are welcome and answered as time allows.

## Ground rules

These come from the spec and are not negotiable in a contribution:

- **Python 3.10+, standard library only** for the core. No new runtime
  dependencies.
- **No mandatory account, no telemetry.** Nothing may require sign-up
  or phone home.
- **Reach over features.** Cheap phones, truly offline use, small
  resumable files, Portuguese audio as a first-class path, and
  device-to-device sharing without servers come before polish.
- **No personal data and no company or platform names** anywhere in the
  repository — code, docs, tests, fixtures, or commit messages.
- **Never bundle copyrighted audio.** Starter content is **full public domain or CC0 only**
  (never CC BY or any other license), with provenance recorded per work. A recording
  can be protected even when the underlying text is public domain.
- **American English** in code and docs, with `README.pt-BR.md` and
  `docs/manual.pt-BR.md` kept in sync with their English counterparts
  in the same change.
- **Honest status.** Do not claim a denominator slice is done, or a
  behaviour is field-proven, beyond what tests actually show. Emulated
  behaviour (weak networks, cheap hardware, device-to-device radios)
  is labelled as emulation.

## Conventions from the spec

- Canonical JSON:
  `json.dumps(obj, sort_keys=True, separators=(",", ":"),
  ensure_ascii=False).encode("utf-8")`.
- Hashes are SHA-256 hex, 64 lowercase hex characters. Default chunk
  size is 256 KiB so a cheap phone on a weak link resumes quickly.
- Invalid input raises `ValueError` with a plain-language message a
  non-technical person could act on.
- Module contracts are listed in `docs/spec-v1.md`; keep public names
  and signatures as specified, or update the spec in the same change
  with the reason.
- Verification must not be circular: tests check behaviour against
  independent oracles or invariants (published test vectors, recomputed
  hashes from raw bytes, round-trip properties), not against the same
  code path that produced the value.

## Running the tests

From the repository root:

```sh
python3 -m pytest        # if pytest is available
python3 -m unittest discover -s tests   # standard-library fallback
```

Run the full suite before proposing a change, and add tests for new
behaviour — including the bad days: corrupted chunks, offline nodes,
partial downloads, storage pressure, and clock skew, emulated and
labelled as emulation. A change that makes a test pass by weakening
what the test checks will not be accepted.

Try the demo the way a new user would:

```sh
python3 -m cypheraudio demo --out node-data
```

then open `web/index.html` in a browser and listen. If the manual
([`docs/manual.md`](docs/manual.md)) and the software disagree, that is
a bug in one of them; please report or fix it.

## Proposing a change

1. Say which named denominator slice in `docs/spec-v1.md` your change
   closes or advances, and how. Invisible work is welcome only when it
   unlocks a named slice, declared up front.
2. Keep the change to one slice or one clearly bounded fix, so it can
   be reviewed and, if needed, reverted cleanly.
3. Include tests, update the manuals and both READMEs if behaviour a
   user can see has changed, and keep the diff free of personal data,
   company or platform names, secrets, and copyrighted audio.
4. Describe what you verified and what you did not. "Tests pass" plus
   the actual output beats a summary; an honest "not tested on a real
   cheap phone" beats a silent assumption.

Security problems do not belong in public issues or contributions;
follow [`SECURITY.md`](SECURITY.md) instead.
