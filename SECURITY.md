# Security policy

CypherAudio (VOX) is early software building toward v1.0. It has not yet
had an independent external security review; that review is a post-1.0
honest limit, stated in the README. Please treat the cryptography and
the protocol accordingly.

## Reporting a problem

If you find a security problem — a way to make a client accept audio
that does not match its hash, forge or bypass a catalog signature, crash
or hang a node or player with crafted input, leak listener information,
or anything else that breaks the claims in
[`docs/security.md`](docs/security.md) and
[`docs/threat-model.md`](docs/threat-model.md) — please report it
privately to the project maintainers through the repository's private
vulnerability-reporting channel, if one is enabled, rather than opening
a public issue with exploit details.

A useful report includes:

- what you did, step by step, so it can be reproduced;
- what you expected to happen and what actually happened;
- the smallest input (file, manifest, catalog, or bundle) that triggers
  it, if you can share one safely;
- the version or commit you tested.

Please do not include other people's personal data in a report. If a
proof of concept needs audio, use a recording you made yourself or a
generated tone, never copyrighted material.

## What to expect

- An acknowledgement that the report was received and is being looked
  at. This is a volunteer project; there is no guaranteed response time,
  and we will not pretend otherwise.
- A fix, or an honest explanation of why the behaviour is a known,
  documented limit (see the residual risks in
  [`docs/threat-model.md`](docs/threat-model.md)).
- Credit in the release notes if you want it, under a name or pseudonym
  of your choosing.

## Scope

In scope: the code in this repository — manifest and chunk
verification, signing, catalogs, the node protocol, bundles, the
command line, and the offline web player.

Out of scope: the security of a device or network you run VOX on, the
trustworthiness of any particular curator or catalog (choosing curators
is a human decision; see [`docs/security.md`](docs/security.md)), and
the legality of audio someone chooses to share. VOX never bundles
copyrighted audio, and sharing audio you have no right to share is not
something the software can decide for you.

## Safe harbour

Good-faith security research on your own copies, your own nodes, and
your own recordings is welcome. Please do not attack nodes or devices
belonging to other people, and do not access or share other people's
private data while researching.
