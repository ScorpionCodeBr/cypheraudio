# CypherAudio (VOX) — threat model

VOX exists so that spoken knowledge cannot be silenced by removing one
host, blocking one network path, or pressuring one publisher. This
document names who might try, what VOX does about it, and — just as
importantly — what remains possible anyway. A threat model that only
lists victories is marketing; this one lists residual risks on purpose.

**Status honesty.** VOX is early software building toward v1.0. The
adversarial pass, human-use acceptance, and hidden rigorous clients
(denominator slices 17–19 in [`spec-v1.md`](spec-v1.md)) have not
happened yet, and an independent external review is post-1.0. The
mitigations below are design commitments to be verified against code
and tests, not established facts about a deployed system. There is no
living volunteer network yet; availability claims are about what the
software makes possible, not about a network that exists.

Companion document: [`security.md`](security.md) defines assets, trust
boundaries, and what hashes and signatures do and do not prove.

## Adversaries

### 1. The censor blocking nodes

*Goal:* make a work, a catalog, or the whole system unreachable —
blocking node addresses, pressuring hosts, filtering traffic, or
removing the software from distribution channels.

*Mitigations:* works are identified by hash, not by location, so any
copy anywhere is the same work; replication is per chapter among
volunteer nodes, so no single node is the work's home; bundles move
device to device with no server at all; the player works fully offline
once a work is present; there is no mandatory account or central
service whose shutdown stops listening.

*Residual risks:* a censor who controls the listener's only network
and device can still block everything network-shaped; bundles and
in-person exchange are the fallback, and they are slower. If few
volunteers run nodes, availability is thin — a living network is
post-1.0, and v1.0 does not claim otherwise. Possession of the software
or of a work may itself be treated as an offence in some places; VOX
cannot change that, and no one should rely on it where discovery would
put them in danger.

### 2. The malicious node serving corrupt chunks

*Goal:* feed listeners altered audio — propaganda substituted for a
lecture, a doctored recording, or simply garbage that wastes a cheap
phone's storage and a weak link's bandwidth.

*Mitigations:* every chunk is checked against its SHA-256 hash and
Merkle proof before acceptance; fetching is hash-checked end to end;
wrong bytes are refused, never played provisionally; a work's identity
comes from its manifest, so substituted audio is a different work, not
a silent edit of the intended one.

*Residual risks:* a malicious node can still withhold chunks, answer
slowly, or waste some bandwidth and battery before being abandoned —
denial of service by rudeness is mitigated (resume, other nodes,
bundles), not eliminated. If a listener accepts a manifest from an
untrusted source without checking whose it is, hashes faithfully
protect the wrong work; integrity is not endorsement.

### 3. The fake catalog

*Goal:* impersonate a trusted curator, or flood listeners with
look-alike catalogs, so people listen to attacker-chosen audio while
believing a trusted curator vouched for it.

*Mitigations:* catalogs are signed with Ed25519; verification fails on
any alteration; trust attaches to a specific public key chosen by the
listener, not to a display name, so a fake catalog with a fresh key is
visibly a different curator to anyone who checks the key; there is no
central approved-curator list to capture or counterfeit.

*Residual risks:* key checking is a human act, and humans skip it. A
convincing name and artwork can fool listeners who never compare keys.
A stolen curator key signs perfectly until listeners learn, out of
band, to distrust it; v1.0 claims no revocation system. Binding a key
to a real-world person happens outside VOX, through channels the
listener already trusts — VOX cannot manufacture that trust.

### 4. The tracker watching listeners

*Goal:* learn who listens to what — for advertising, coercion, or
punishment — by observing accounts, telemetry, node requests, or
network traffic.

*Mitigations:* no mandatory account and no telemetry, by design;
listening is offline; player state (resume position, bookmarks) stays
on the device; the web player makes zero external requests; bundles
exchanged in person create no network record at all.

*Residual risks:* fetching from a node reveals to that node what was
asked for, and running a node reveals what the operator holds; network
observers can see that a device is talking to a node even when they
cannot see chunk contents, and traffic patterns may hint at chapter
sizes and timing. VOX v1.0 does not claim anonymity against a network
observer or against the node being fetched from. Listeners for whom
that matters should prefer bundles and in-person exchange, and treat
node fetching as visible to the node.

### 5. The hostile file

*Goal:* crash, hang, exhaust, or compromise a cheap phone through a
crafted manifest, catalog, bundle, transcript, or audio file.

*Mitigations:* structured validation with bounds before use; invalid
input raises `ValueError` with a plain-language message; nothing
received is executed as code; work metadata is rendered as text in the
player; chunk and storage budgets are sized for low-end devices;
bad-days behaviour (corruption, partial downloads, storage pressure,
clock skew) is a named denominator slice with its own test suite.

*Residual risks:* parsers are where bugs live, and the adversarial
pass that hunts for them is still ahead. Until slices 15–19 are done
and an external review has happened, hostile-input robustness is a
design goal with tests, not a guarantee.

### 6. The rights holder and the false takedown

*Goal:* suppress a work by claiming rights over it — legitimately or
as a pretext for censorship.

*Mitigations:* VOX never bundles copyrighted audio; starter content is
public-domain or openly licensed with provenance recorded per work;
hash identity and per-chapter replication mean removing one copy does
not remove the work; curator catalogs let communities, not a central
operator, decide what they list.

*Residual risks:* none of this decides what the law requires of a
person who ingests, serves, or listens to a particular recording in a
particular place. A recording can be protected even when the underlying
text is public domain. VOX is a tool for sharing what one has the right
to share; using it otherwise is the user's legal risk, and the manual
says so plainly.

## Cross-cutting residual risks

- **No anonymity claim.** VOX resists silencing and substitution; it
  does not hide who talks to whom. Do not confuse the two.
- **No truth claim.** Hashes prove sameness, signatures prove origin.
  Neither proves a work is accurate or a curator is wise.
- **Key loss and theft are unrecoverable by design.** No account, no
  recovery service, no revocation in v1.0. This protects against
  compelled recovery and central capture, at the cost of curator
  continuity.
- **Availability depends on people.** Software can make replication
  possible; only volunteers make it actual. A living network is
  post-1.0.
- **Audio is heavy.** Per-chapter replication and 256 KiB chunks keep
  costs survivable on cheap phones and weak links, but storage and
  bandwidth costs are real and shape who can participate.
- **Early software.** Denominator slices 15–20 (bad-days suite,
  low-end budgets, adversarial pass, human-use acceptance, hidden
  rigorous clients, release packaging) are pending. Claims in this
  document must be re-checked against their results, and this document
  updated where reality disagrees.

## Emulation honesty

By standing project decision, v1.0 involves no physical-hardware
testing: no fleet of real cheap phones, no field measurements on real
weak networks, no trials of real device-to-device radios, and no
dependence on a supplier, a regulator, or physical reality for any
milestone. Behaviour under bad conditions is emulated — modelled
corruption, offline nodes, partial downloads, storage pressure, clock
skew — and labelled as emulation wherever it is reported, with
parameters from public documentation.

Emulation proves the software reacts correctly to the conditions as
modelled. It does not prove that real hardware, real radios, or real
networks behave as modelled, and this project will not claim field
performance it has not measured. Whatever only physical reality could
prove is recorded as an honest post-1.0 limit, never as a gate that
silently blocks — and never as a claim silently made.
