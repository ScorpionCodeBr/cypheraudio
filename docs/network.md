# The VOX network (opt-in mesh)

Portuguese: [`network.pt-BR.md`](network.pt-BR.md)

The installed VOX can connect to a peer mesh so audio other people
put on their shelves appears in your catalog to listen and download.
It is **off by default** — an update never switches it on — and the
button in the app ("Conectar à rede" / "Connect to the network")
explains, before you press it, that your shelf becomes visible to
other nodes, your IP address becomes visible to peers and meeting
points, the catalog syncs by itself, and your VOX serves your audio
within disk and bandwidth limits. No account, no personal data.
Switching off stops announcing, serving, and syncing; the choice
persists between openings.

## How the mesh converges

This is gossip, not all-to-all (which would not scale):

- Each connected node holds an Ed25519 identity generated locally.
  It publishes a **signed, expiring announcement** (where its shelf
  is reachable, until when) and a **signed catalog** of its own
  works. Catalogs are metadata only.
- Every 5 minutes (and on connect, and on "sync now") a node syncs
  with up to 8 known peers in rotation, least-recently-synced first.
  From each peer it learns that peer's announcement and catalog,
  **the third-party catalogs that peer knows, and the announcements
  that peer knows** — and re-serves them onward.
- So a work added by A reaches C through B even after A switches
  off. C downloads the audio from whoever is online holding the
  verified chunks (B, if B downloaded/pinned it). **The catalog can
  converge while the audio waits for a holder to come back**; the
  app says so in plain language instead of failing silently.
- Audio itself is never bulk-downloaded: it moves on demand (you
  press listen/download) or automatically only for curators you
  follow, byte-capped per session. Downloads verify every chunk by
  hash, resume where they stopped, try several peers per chunk, and
  fall back to a meeting-point relay.
- No round is a hostage. One gossip round ends by a three-minute
  wall budget (discovery capped first, one peer at most half the
  round); a peer the clock cut keeps its turn spent but earns no
  failure, and peers never reached are first next round. Followed
  audio travels after the round, outside its lock, so sync answers
  while it downloads: a session starts no new work past its wall, a
  work making no verified progress for three minutes is deferred
  and said so on its card (every verified block, and a busy
  source's pause, renew that wall), and a failed work waits,
  doubling, before the automatic path asks again. A download you
  asked for has none of these walls.
- A wrong device clock is named, never obeyed. The one-hour
  announcement window does not move, but a live announcement valid
  in everything except time (signature and address policy included,
  re-checked by the real validator at its own moment) is evidence:
  at least three distinct identities, through at least two distinct
  delivery channels, agreeing on roughly one moment, and the card
  says the clock looks behind or ahead. One peer minting identities
  never accuses alone, a directory file is never evidence, evidence
  decays in half an hour on a monotonic clock and is re-judged
  against the current clock, and signature checks for refusals are
  budgeted. Limits: one reachable channel may never earn the note,
  colluding channels can raise a false one (it accepts nothing),
  and catalogs are not evidence yet.

## Discovery without an owner

No central server of ours exists, and no single point is
indispensable:

1. **Same network**: UDP broadcast discovery finds VOX shelves on
   your home Wi-Fi with zero infrastructure.
2. **Public distributed hash table**: several replaceable public
   bootstrap addresses (in config) introduce nodes over the
   internet. Any subset may be down or removed; discovery degrades,
   nothing breaks.
3. **Meeting points** ("pontos de encontro"): small HTTP services
   anyone can run (`python3 -m cypheraudio rendezvous`) that carry
   signed announcements and relay fetches for nodes behind
   carrier-grade NAT. None is configured by default and none is
   ours; add several if people you trust run them — each is
   replaceable, and a meeting point cannot forge announcements or
   substitute audio (signatures and hashes are checked end to end).
4. **Manual reserve**: type a peer address, or import/export a
   directory file of announcements and catalogs (pen drive, e-mail,
   chat — the file carries no personal data).

Reachability, honestly: behind a home router the app asks the
router to forward its port (UPnP, best effort; Windows may ask you
to allow the connection on private networks the first time).
Behind carrier-grade NAT no inbound connection is possible at all;
then a meeting-point relay is the path for being reached, and
without one the node still syncs and downloads outbound — it just
cannot be dialed directly. There is no live volunteer network to
promise today: the mesh is as alive as the nodes people switch on.

## Trust and anti-spam policy

- Catalogs and announcements must be signed and fresh; a newer
  catalog replaces an older one per curator, never the reverse
  (no rollback). Counts, entries, and bytes are capped.
- **New curators are deferred**: their works appear in a separate
  "new on the network (waiting for your trust)" group, nothing
  downloads from them automatically, and you choose to follow or
  block. Blocked curators are dropped and never re-served onward.
- Works can be blocked individually. A work you download by name,
  add, or import is pinned (kept and served) until you unpin or
  remove it; a work that arrives by itself from a curator you
  follow is born unpinned, so the oldest such works make room
  first instead of filling the shelf with untouchables nobody
  chose -- pin the ones you want to keep. The network panel says
  how much of the shelf you use, counting the stored blocks and
  manifests plus the playable copies (about twice a work's audio,
  which is all a card badge shows), with room held by writers in
  flight named apart; catalogs, state and proof sidecars are
  bounded metadata outside that cap and those numbers. While the
  program is open, the work the player last asked a chapter of is
  never evicted to make room, buffered chapter and long pause
  included; that shelter is in-process only (a restart, or playing
  another work, hands it over) and fakes no pin in your name. Blocking a
  work directly wins always: it leaves your list, stops being
  served and announced onward, and cannot be downloaded, whoever
  offers it. Blocking a curator is weaker on purpose: a work
  another, non-blocked curator also offers stays available.
- Serving is capped: concurrency, per-address request rate, and
  aggregate upload pacing; the network shelf has a 2 GiB disk cap
  kept in one shared account — every writer (a download's audio
  and transcript chunks, a fetched manifest, audio you add, the
  starter shelf, the playable copy a chapter rebuild writes, and
  the upload temporary while it exists) reserves its room before
  writing, so concurrent writers that each fit alone can never
  overflow it together, and a cancel or a failure gives its room
  back. A download claims its missing blocks and the playable
  copy together, before the first block: a work that cannot fit
  whole is refused at zero bytes, with the sizes named, evicting
  nobody -- never downloaded entire and failed at the end -- and
  a chapter you play mid-download lands inside that same room.
  Unpinned downloads are evicted before it bites; catalogs,
  state and proof sidecars are bounded metadata outside this cap,
  and the account is in-process, so a second process on the same
  data folder is outside it. The request cap is one a long work
  always meets (about 60 MiB of blocks a minute from one device),
  so a refusal names its own pause and the downloading side waits
  it out -- cancellably, within declared caps per block, the card
  saying the other device asked for a short pause -- and carries
  on by itself for what is still missing. Busy is never reported
  as nobody being on, and the cap itself never softens. Peers cannot
  upload anything to your node — the shelf is read-only for them.
  Every server also drops a request whose headers do not arrive
  complete within 10 seconds, dripping included, so a flood of
  incomplete connections can occupy the connection cap for at
  most that long; the honest limit is that a sustained local
  flood can still delay the interface while it lasts, but it
  cannot trap it — slots return on their own.
- Relay proofs are single use. A shelf polling a meeting point
  signs a fresh random nonce into every poll, and the point
  spends it on first use, so a poll captured in flight cannot be
  replayed to drain the shelf's queue and starve its requesters;
  the answer's status is signed too, and the first answer to a
  request wins. Nodes and meeting points from before nonces
  still work with current ones, honestly weaker: at a legacy
  point (or from a legacy node) a captured poll stays replayable
  for its five-minute freshness window, which is why upgrading
  both sides is the fix. A point that has seen a nonce poll from
  an identity refuses legacy proofs for it for an hour. The
  point's own run name is signed in too, so a captured poll fits
  no other meeting point and a restart retires it along with the
  queues. HTTPS in front of a meeting point removes the
  in-flight position entirely.
- Announcements from the open network may not point at loopback or
  private addresses, so a hostile announcement cannot turn your
  node into a probe of your home network. Private addresses are
  accepted only from same-network discovery or the exact address
  you typed: a typed peer's announcement cannot redirect your
  node to any other private or loopback address, and extra
  addresses it names are accepted only when public. A relay is
  dialed only if it is publicly addressed or a meeting point you
  configured.

- **A shelf name is a label, never an identity.** You may name your
  shelf (optional, up to 64 visible characters; empty returns to
  the generated key-code name). It rides only your signed catalog
  -- announcements carry no name -- so with the network on, peers
  see it when they sync, and whoever holds an older catalog may
  see the old name until they sync again. Anyone may choose the
  same words, with no account or registry, and the generated
  shapes cannot be typed by hand to wear another key's code. The
  key identifies the shelf: follow and block work by key, the
  curator list always shows its fragment, and a card whose name
  another key also wears says which key it is. Look-alike letters
  from other alphabets can still resemble a name; the fragment,
  not the words, is the check.

## Trying it with another person

1. Both install VOX and open it.
2. Both press **"Conectar à rede"** and read the explanation.
3. On the same Wi-Fi, each should see the other's shelf within a
   sync round (or press "Sincronizar agora"). Across the internet,
   discovery uses the public distributed network; if a router or
   carrier blocks inbound connections, exchange a peer address
   manually (shown in the network section) or add the same meeting
   point on both sides.
4. One person puts audio on their shelf ("Colocar um áudio na
   minha prateleira": file, title, author, license). After the next
   sync it appears on the other side under "Novos na rede"; press
   **Ouvir** or **Baixar** — blocks are hash-verified as they
   arrive, and playback starts from the downloaded file with seek.
5. Follow the curator if you want their future works to arrive
   (and download) by themselves.
