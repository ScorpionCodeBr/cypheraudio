# CypherAudio (VOX) — security-review package

This document exists so that an independent reviewer — and any careful
reader — can see exactly what VOX claims to protect, how, and where the
protection stops. It is part of the v1.0 denominator (slice 14:
manuals and security-review package) in [`spec-v1.md`](spec-v1.md).

**Status honesty.** VOX is early software building toward v1.0. An
independent external review is a post-1.0 honest limit: it has not
happened yet, and nothing in this document should be read as "audited"
or "proven safe." The adversarial pass, human-use acceptance, and
hidden rigorous clients (denominator slices 17–19) are also still
ahead. Where this document says "VOX does X," it means "the design and
the code under review intend X, and the test suite is where that claim
must be checked" — not "X has been established by outside experts."

Companion document: [`threat-model.md`](threat-model.md) names the
adversaries and residual risks. Reporting: [`../SECURITY.md`](../SECURITY.md).

## Assets

What is worth protecting, in rough order of harm if lost:

1. **Listener safety and privacy.** Who listens to what, and the mere
   fact of listening, can be sensitive. VOX has no mandatory account
   and no telemetry by design; protecting this asset mostly means
   *not collecting* the data in the first place, and being honest about
   what network activity reveals (see the threat model).
2. **Integrity of audio.** A listener who asked for a specific work —
   identified by hash — must receive exactly that audio, or a clear
   refusal, never silently substituted bytes.
3. **Curator identity.** A curator's signing key is their identity.
   If it is copied, anyone can publish catalogs as that curator.
4. **Availability of works.** Works should remain obtainable when any
   single node, host, or network path disappears — through volunteer
   replication per chapter and device-to-device bundles.
5. **The device itself.** Crafted manifests, catalogs, bundles, chunks,
   transcripts, and audio files must not crash, hang, or exhaust a
   cheap phone, and must never execute code.

Out of scope as assets: the truth of any work's content, the legality
of sharing any particular recording, and the security of the device or
network VOX runs on. VOX cannot decide those, and does not claim to.

## Trust boundaries

- **Untrusted bytes in, verified bytes used.** Everything arriving from
  a node, a bundle, a catalog, or a file is untrusted until checked:
  chunks against their SHA-256 hashes and Merkle proofs, manifests by
  validation and by the work identity derived from their content,
  catalogs against the curator signature the listener chose to trust.
- **The curator boundary.** Trust in a catalog is trust in a key,
  chosen by the listener. VOX verifies signatures; it does not vouch
  for curators, rank them, or maintain a central list of approved ones.
  There is no root of trust operated by the project.
- **The node boundary.** A volunteer node is a source of bytes, never
  an authority. Fetching is hash-checked, so a node can withhold or
  delay data but cannot silently substitute it. Conversely, a node
  operator learns what connecting devices ask for, and listeners learn
  what a node holds; neither side is anonymous to the other by default.
- **The device boundary.** The offline web player makes zero external
  requests and needs no account; player state (resume position,
  bookmarks) stays on the device. The core is Python 3.10+ standard
  library only, which keeps the dependency surface a reviewer must
  audit small and explicit.
- **The human boundary.** Choosing curators, deciding what audio one
  has the right to share, and judging whether listening is safe in a
  given place are human decisions. The software surfaces evidence
  (hashes, signatures, provenance) and refuses on mismatch; it does
  not make those judgments.

## What hashes prove — and do not prove

Works and chapters are identified by SHA-256 hashes over canonical
JSON manifests (strict JSON types, NFC-normalized text, integral
floats spelled as ints, sorted keys, compact separators — one
definition in `manifest.canonical_json`, delegated to by node and
bundle code); audio is split into chunks (256 KiB by default), each
hashed, with domain-separated Merkle proofs (leaf/internal/empty/
padding prefixes, so an internal node can never pose as a leaf)
tying chunks to their chapter. A volunteer node verifies manifest
identity on store, serve, and fetch exactly as it verifies chunk
hashes, and a bundle verifies manifest, signed catalog agreement,
transcript binding, and true sizes before acceptance, in both
directions.

A matching hash proves:

- the bytes received are the bytes the manifest describes;
- corruption or substitution in transit or at rest is detected, whether
  accidental or deliberate, as long as the manifest itself is the one
  the listener intended;
- two devices holding the same work identity hold the same work, so
  they can exchange chunks and bundles without trusting each other.

A matching hash does **not** prove:

- that the audio is true, accurate, legal to share, or safe to listen
  to;
- that the manifest came from who it claims — that is what signatures
  and curator choice are for, and even then only about origin, not
  merit;
- that the work is the *only* work with that title, or the version a
  listener "should" want. Identity is content, not endorsement.

## What signatures prove — and do not prove

Catalogs and curator collections are signed with Ed25519, implemented
in pure standard library and checked against the RFC 8032 test
vectors (denominator slice 3).

A valid signature proves:

- the catalog was signed by whoever holds the corresponding private
  key;
- the catalog has not been altered since signing; any change fails
  verification.

A valid signature does **not** prove:

- that the key holder is who they say they are in the real world —
  keys are self-generated; binding a key to a person happens outside
  VOX, by whatever channel the listener already trusts;
- that the catalog's works are true, legal, complete, or safe;
- that the key has not been copied or stolen — a stolen key signs
  perfectly. Key handling (below) is therefore part of the security
  story, not an afterthought;
- anything about works obtained outside that catalog. A bundle from a
  stranger is verified by hash against its manifest, not blessed by
  any curator.

## Key handling

- **Generation.** Curator keys are generated locally, on the curator's
  own device. No key is ever created by, sent to, or recoverable from
  the project or any server; there is no account to recover it through.
- **Storage.** The private key stays on the curator's device, protected
  by whatever protects that device. VOX's duty is to never transmit it,
  never log it, and never include it in a catalog, bundle, or export.
  Reviewers should grep for exactly that.
- **Sharing.** The private key is never shared. The public key is the
  curator's public identity and is meant to travel — in catalogs, and
  ideally also through a channel the listener already trusts, so a
  fake catalog with a fresh key cannot impersonate a known curator to
  someone who checks.
- **Loss and theft.** A lost key means a new identity; a stolen key
  means the old identity can be impersonated until listeners learn,
  out of band, to stop trusting it. VOX v1.0 does not claim a
  revocation system; pretending otherwise would be worse than stating
  the limit. This is a named residual risk in the threat model.
- **Listeners need no keys.** Listening, verifying, and bundle-sharing
  require no identity at all. Keys exist only for publishing catalogs.

## Input handling expectations

A reviewer should be able to confirm, from code and tests:

- invalid input raises `ValueError` with a plain-language message,
  rather than crashing with a traceback or being silently accepted;
- manifests, catalogs, bundles, and transcripts are validated for
  structure and bounds before use, with sizes a cheap phone can
  survive;
- no input — audio, transcript, manifest, bundle — is ever executed as
  code, and the web player renders work metadata as text, not markup;
- verification failures are refusals with explanations, never partial
  acceptance of unverified audio;
- downloads resume and playback starts from verified, present chunks;
  unverified bytes are never played "provisionally."

## Emulation honesty

There is no physical-hardware testing behind v1.0 claims, by standing
project decision: no real cheap-phone fleet, no real weak-network
field measurements, no real device-to-device radio trials. Bad-days
behaviour (corruption, offline nodes, partial downloads, storage
pressure, clock skew — denominator slice 15) is emulated and labelled
as emulation, with parameters taken from public documentation.
Emulation can prove the software reacts correctly to the conditions
modelled; it cannot prove real hardware behaves as modelled. Any
security or performance claim that depends on physical reality is a
post-1.0 limit, and documents must say so wherever the claim appears.

## What a reviewer should look at first

1. Chunk and manifest verification paths (`cypheraudio/chunks.py`,
   `cypheraudio/manifest.py`): is there any route by which unverified
   bytes reach playback or the store?
2. Signing (`cypheraudio/signing.py`): RFC 8032 vectors, and the
   honest limits of a pure-standard-library implementation (timing
   behaviour is not claimed to be constant-time).
3. Catalog verification (`cypheraudio/catalog.py`): signature checked
   before any entry is trusted or displayed as curated.
4. Node protocol (`cypheraudio/node.py`): hash-checked fetch, bounded
   responses, no information leaked beyond what serving implies.
5. Bundle import (`cypheraudio/bundle.py`): full hash verification
   before acceptance; hostile bundle contents (oversized, malformed,
   path tricks) refused safely.
6. The web player (`web/`): zero external requests, metadata rendered
   as text, offline behaviour with the origin gone.

Findings are welcome through the process in
[`../SECURITY.md`](../SECURITY.md).
