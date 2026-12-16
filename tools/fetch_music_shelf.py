#!/usr/bin/env python3
"""Fetch the VOX/CypherAudio music shelf from Wikimedia Commons.

Every track below was checked per file through the Commons API
(prop=imageinfo, iiprop=url|size|mime|extmetadata) and against the
licence templates on its Commons file page.  Only recordings whose
LicenseShortName is CC0, Public domain, or CC BY (with version) are
accepted; anything else aborts the run.  Note that LicenseShortName
sometimes reflects the composition licence while the file page states
the recording licence separately (e.g. a public-domain composition
with a CC0 or CC BY recording); the exact combined licence is recorded
per track in data/music_shelf.json, together with the raw API value.

Originals larger than 8 MiB are transcoded to Ogg Opus at ~96 kbps
(the licences allow this); the transcode is flagged per track.
No personal data is sent: requests carry only an identifying
User-Agent, as Wikimedia policy requires.
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "site" / "audio"
MANIFEST = ROOT / "data" / "music_shelf.json"
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = (
    "VOX-CypherAudio/1.0 (open-source public-domain music shelf; "
    "fetch script tools/fetch_music_shelf.py)"
)
ALLOWED_LICENSE_SHORT_NAMES = {
    "CC0",
    "Public domain",
    "CC BY",
    "CC BY 3.0",
    "CC BY 4.0",
}
TRANSCODE_THRESHOLD_BYTES = 8 * 1024 * 1024
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
CC_BY_3_URL = "https://creativecommons.org/licenses/by/3.0/"

# Curated shelf.  "commons_title" is the exact Commons file title;
# licence, source URLs, size and mime are re-verified live via the API
# on every run and the run aborts if the API licence is not allowed.
TRACKS = [
    {
        "id": "bach-goldberg-aria",
        "commons_title": "File:Goldberg Variations 01 Aria.ogg",
        "file_name": "bach-goldberg-aria.ogg",
        "title_pt": "Variações Goldberg, BWV 988 — Ária",
        "title_en": "Goldberg Variations, BWV 988 — Aria",
        "composer": "Johann Sebastian Bach",
        "composer_death_year": 1750,
        "performer": "Kimiko Ishizaka",
        "license": "Public domain (composition) / CC0 (performance)",
        "license_url": CC0_URL,
        "attribution_pt": "Johann Sebastian Bach, interpretado por Kimiko Ishizaka. Composição em domínio público; gravação em CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Johann Sebastian Bach, performed by Kimiko Ishizaka. Composition in the public domain; recording under CC0. Source: Wikimedia Commons.",
        "notes_pt": "Ária de abertura das Variações Goldberg, ao piano.",
        "notes_en": "Opening Aria of the Goldberg Variations, on piano.",
    },
    {
        "id": "bach-prelude-bwv-846",
        "commons_title": "File:Kimiko Ishizaka - Bach - Well-Tempered Clavier, Book 1 - 01 Prelude No. 1 in C major, BWV 846.ogg",
        "file_name": "bach-prelude-bwv-846.ogg",
        "title_pt": "O Cravo Bem Temperado, Livro 1 — Prelúdio nº 1 em Dó maior, BWV 846",
        "title_en": "The Well-Tempered Clavier, Book 1 — Prelude No. 1 in C major, BWV 846",
        "composer": "Johann Sebastian Bach",
        "composer_death_year": 1750,
        "performer": "Kimiko Ishizaka",
        "license": "CC0",
        "license_url": CC0_URL,
        "attribution_pt": "Johann Sebastian Bach, interpretado por Kimiko Ishizaka. Gravação em CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Johann Sebastian Bach, performed by Kimiko Ishizaka. Recording under CC0. Source: Wikimedia Commons.",
        "notes_pt": "O prelúdio de arpejos que abre O Cravo Bem Temperado.",
        "notes_en": "The arpeggiated prelude that opens The Well-Tempered Clavier.",
    },
    {
        "id": "bach-italian-concerto-bwv-971-1",
        "commons_title": "File:J. S. Bach - Italian Concerto, BWV. 971 - 1. Without tempo indication.ogg",
        "file_name": "bach-italian-concerto-bwv-971-1.ogg",
        "title_pt": "Concerto Italiano em Fá maior, BWV 971 — I. (sem indicação de andamento)",
        "title_en": "Italian Concerto in F major, BWV 971 — I. (no tempo indication)",
        "composer": "Johann Sebastian Bach",
        "composer_death_year": 1750,
        "performer": "Radek Materka",
        "license": "CC0",
        "license_url": CC0_URL,
        "attribution_pt": "Johann Sebastian Bach, interpretado por Radek Materka. Gravação em CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Johann Sebastian Bach, performed by Radek Materka. Recording under CC0. Source: Wikimedia Commons.",
        "notes_pt": "Primeiro movimento do Concerto Italiano, ao piano.",
        "notes_en": "First movement of the Italian Concerto, on piano.",
    },
    {
        "id": "beethoven-fur-elise",
        "commons_title": "File:FurElise.ogg",
        "file_name": "beethoven-fur-elise.ogg",
        "title_pt": "Para Elisa (Bagatela em Lá menor, WoO 59)",
        "title_en": "Für Elise (Bagatelle in A minor, WoO 59)",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Gaodifan",
        "license": "Public domain / CC0",
        "license_url": CC0_URL,
        "attribution_pt": "Ludwig van Beethoven, interpretado por Gaodifan. Gravação em domínio público/CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by Gaodifan. Recording in the public domain/CC0. Source: Wikimedia Commons.",
        "notes_pt": "A bagatela mais conhecida de Beethoven, ao piano.",
        "notes_en": "Beethoven's best-known bagatelle, on piano.",
    },
    {
        "id": "beethoven-pathetique-adagio",
        "commons_title": "File:Beethoven, Sonata No. 8 in C Minor Pathetique, Op. 13 - II. Adagio cantabile.ogg",
        "file_name": "beethoven-pathetique-adagio.ogg",
        "title_pt": "Sonata para piano nº 8 em Dó menor, Op. 13 “Patética” — II. Adagio cantabile",
        "title_en": "Piano Sonata No. 8 in C minor, Op. 13 “Pathétique” — II. Adagio cantabile",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Paul Pitman",
        "license": "CC0",
        "license_url": CC0_URL,
        "attribution_pt": "Ludwig van Beethoven, interpretado por Paul Pitman. Gravação em CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by Paul Pitman. Recording under CC0. Source: Wikimedia Commons.",
        "notes_pt": "O movimento lento e cantável da Sonata Patética.",
        "notes_en": "The slow, songlike movement of the Pathétique Sonata.",
    },
    {
        "id": "beethoven-32-variations-woo-80",
        "commons_title": "File:Beethoven - 32 Variations in C Minor, WoO 80.ogg",
        "file_name": "beethoven-32-variations-woo-80.ogg",
        "title_pt": "32 Variações em Dó menor, WoO 80",
        "title_en": "32 Variations in C minor, WoO 80",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "La Pianista",
        "license": "Public domain (composition) / CC0 (performance)",
        "license_url": CC0_URL,
        "attribution_pt": "Ludwig van Beethoven, interpretado por La Pianista. Composição em domínio público; gravação em CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by La Pianista. Composition in the public domain; recording under CC0. Source: Wikimedia Commons.",
        "notes_pt": "Tema curto e 32 variações dramáticas em Dó menor.",
        "notes_en": "A short theme and 32 dramatic variations in C minor.",
    },
    {
        "id": "chopin-nocturne-op15-no1",
        "commons_title": "File:Chopin - Nocturne Op. 15 no. 1 in F major.ogg",
        "file_name": "chopin-nocturne-op15-no1.ogg",
        "title_pt": "Noturno em Fá maior, Op. 15 nº 1",
        "title_en": "Nocturne in F major, Op. 15 No. 1",
        "composer": "Frédéric Chopin",
        "composer_death_year": 1849,
        "performer": "Luke Faulkner",
        "license": "CC0",
        "license_url": CC0_URL,
        "attribution_pt": "Frédéric Chopin, interpretado por Luke Faulkner. Gravação em CC0. Fonte: Wikimedia Commons.",
        "attribution_en": "Frédéric Chopin, performed by Luke Faulkner. Recording under CC0. Source: Wikimedia Commons.",
        "notes_pt": "Noturno lírico com seção central agitada.",
        "notes_en": "A lyrical nocturne with an agitated middle section.",
    },
    {
        "id": "chopin-ballade-no1-op23",
        "commons_title": "File:Frederic Chopin - ballade no. 1 in g minor, op. 23.ogg",
        "file_name": "chopin-ballade-no1-op23.ogg",
        "title_pt": "Balada nº 1 em Sol menor, Op. 23",
        "title_en": "Ballade No. 1 in G minor, Op. 23",
        "composer": "Frédéric Chopin",
        "composer_death_year": 1849,
        "performer": None,
        "license": "Public domain",
        "license_url": None,
        "attribution_pt": "Frédéric Chopin. Gravação em domínio público; intérprete não creditado na página do arquivo. Fonte: Wikimedia Commons.",
        "attribution_en": "Frédéric Chopin. Public-domain recording; performer not credited on the file page. Source: Wikimedia Commons.",
        "notes_pt": "A primeira balada de Chopin, do sussurro ao clímax final.",
        "notes_en": "Chopin's first ballade, from a whisper to the final climax.",
    },
    {
        "id": "satie-gymnopedie-no1",
        "commons_title": "File:Erik Satie - gymnopedies - la 1 ere. lent et douloureux.ogg",
        "file_name": "satie-gymnopedie-no1.ogg",
        "title_pt": "Gymnopédie nº 1 (Lent et douloureux)",
        "title_en": "Gymnopédie No. 1 (Lent et douloureux)",
        "composer": "Erik Satie",
        "composer_death_year": 1925,
        "performer": "Robin Alciatore",
        "license": "Public domain",
        "license_url": None,
        "attribution_pt": "Erik Satie, interpretado por Robin Alciatore. Gravação em domínio público. Fonte: Wikimedia Commons.",
        "attribution_en": "Erik Satie, performed by Robin Alciatore. Public-domain recording. Source: Wikimedia Commons.",
        "notes_pt": "A melodia lenta e flutuante mais famosa de Satie.",
        "notes_en": "Satie's famous slow, floating melody.",
    },
    {
        "id": "pachelbel-canon-in-d",
        "commons_title": "File:Kevin MacLeod - Canon in D Major.ogg",
        "file_name": "pachelbel-canon-in-d.ogg",
        "title_pt": "Cânone em Ré maior, P. 37",
        "title_en": "Canon in D major, P. 37",
        "composer": "Johann Pachelbel",
        "composer_death_year": 1706,
        "performer": "Kevin MacLeod",
        "license": "CC BY 3.0",
        "license_url": CC_BY_3_URL,
        "attribution_pt": "Johann Pachelbel, gravação de Kevin MacLeod, licenciada em CC BY 3.0. Fonte: Wikimedia Commons.",
        "attribution_en": "Johann Pachelbel, recording by Kevin MacLeod, licensed under CC BY 3.0. Source: Wikimedia Commons.",
        "notes_pt": "O cânone barroco presente em cerimônias no mundo todo.",
        "notes_en": "The Baroque canon heard at ceremonies worldwide.",
    },
    {
        "id": "grieg-in-the-hall-of-the-mountain-king",
        "commons_title": "File:Musopen - In the Hall Of The Mountain King.ogg",
        "file_name": "grieg-in-the-hall-of-the-mountain-king.ogg",
        "title_pt": "Peer Gynt, Op. 46 — Na caverna do rei da montanha",
        "title_en": "Peer Gynt, Op. 46 — In the Hall of the Mountain King",
        "composer": "Edvard Grieg",
        "composer_death_year": 1907,
        "performer": "Czech National Symphony Orchestra",
        "license": "Public domain",
        "license_url": None,
        "attribution_pt": "Edvard Grieg, interpretado pela Czech National Symphony Orchestra. Gravação em domínio público. Fonte: Wikimedia Commons.",
        "attribution_en": "Edvard Grieg, performed by the Czech National Symphony Orchestra. Public-domain recording. Source: Wikimedia Commons.",
        "notes_pt": "O tema que acelera até a fuga de Peer Gynt.",
        "notes_en": "The theme that accelerates through Peer Gynt's escape.",
    },
    {
        "id": "debussy-clair-de-lune",
        "commons_title": "File:Clair de lune (Claude Debussy) Suite bergamasque.ogg",
        "file_name": "debussy-clair-de-lune.ogg",
        "title_pt": "Suite bergamasque — Clair de lune (Luar)",
        "title_en": "Suite bergamasque — Clair de lune (Moonlight)",
        "composer": "Claude Debussy",
        "composer_death_year": 1918,
        "performer": "Laurens Goedhart",
        "license": "CC BY 3.0 (recording) / Public domain (composition)",
        "license_url": CC_BY_3_URL,
        "attribution_pt": "Claude Debussy, interpretado por Laurens Goedhart, gravação licenciada em CC BY 3.0; arquivo transcodificado para Ogg Opus. Fonte: Wikimedia Commons.",
        "attribution_en": "Claude Debussy, performed by Laurens Goedhart, recording licensed under CC BY 3.0; file transcoded to Ogg Opus. Source: Wikimedia Commons.",
        "notes_pt": "O luar impressionista de Debussy, ao piano.",
        "notes_en": "Debussy's impressionist moonlight, on piano.",
    },
    {
        "id": "nazareth-odeon-1913",
        "commons_title": "File:Odeon.ogg",
        "file_name": "nazareth-odeon-1913.ogg",
        "title_pt": "Odeon",
        "title_en": "Odeon",
        "composer": "Ernesto Nazareth",
        "composer_death_year": 1934,
        "performer": "Ernesto Nazareth (piano), Pedro de Alcântara (piccolo)",
        "license": "Public domain",
        "license_url": None,
        "attribution_pt": "Ernesto Nazareth ao piano, com Pedro de Alcântara ao flautim. Gravação de 1913 em domínio público. Fonte: Wikimedia Commons.",
        "attribution_en": "Ernesto Nazareth on piano, with Pedro de Alcântara on piccolo. 1913 recording in the public domain. Source: Wikimedia Commons.",
        "notes_pt": "Choro gravado em 1913 pelo próprio compositor.",
        "notes_en": "Choro recorded in 1913 by the composer himself.",
    },
    {
        "id": "chiquinha-gonzaga-corta-jaca",
        "commons_title": "File:Corta jaca 1912.ogg",
        "file_name": "chiquinha-gonzaga-corta-jaca.ogg",
        "title_pt": "Corta-jaca (maxixe)",
        "title_en": "Corta-jaca (maxixe)",
        "composer": "Chiquinha Gonzaga",
        "composer_death_year": 1935,
        "performer": "Grupo Chiquinha Gonzaga",
        "license": "Public domain",
        "license_url": None,
        "attribution_pt": "Chiquinha Gonzaga, interpretado pelo Grupo Chiquinha Gonzaga (Antonio Passos, flauta; Tute, violão; Nelson Alves, cavaquinho). Gravação de 1910–1912 em domínio público. Fonte: Wikimedia Commons.",
        "attribution_en": "Chiquinha Gonzaga, performed by Grupo Chiquinha Gonzaga (Antonio Passos, flute; Tute, guitar; Nelson Alves, cavaquinho). 1910–1912 recording in the public domain. Source: Wikimedia Commons.",
        "notes_pt": "Maxixe de 1895 em gravação mecânica de 1910–1912.",
        "notes_en": "An 1895 maxixe in a 1910–1912 acoustic recording.",
    },
]


def api_query(params):
    params = dict(params, action="query", format="json", formatversion="2")
    url = API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def clean_html(value):
    import html
    import re

    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def fetch_imageinfo(titles):
    data = api_query(
        {
            "titles": "|".join(titles),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
        }
    )
    pages = (data.get("query") or {}).get("pages") or []
    info = {}
    for page in pages:
        entries = page.get("imageinfo") or []
        if entries:
            info[page["title"]] = entries[0]
    return info


def download(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=300) as response:
        with open(destination, "wb") as handle:
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)


def probe_duration(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json", str(path),
        ],
        check=True, capture_output=True, text=True,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    info = fetch_imageinfo([track["commons_title"] for track in TRACKS])

    manifest_tracks = []
    for track in TRACKS:
        entry = info.get(track["commons_title"])
        if entry is None:
            sys.exit(f"Commons file not found: {track['commons_title']}")
        metadata = entry.get("extmetadata") or {}
        license_short_name = clean_html(
            (metadata.get("LicenseShortName") or {}).get("value", "")
        )
        if license_short_name not in ALLOWED_LICENSE_SHORT_NAMES:
            sys.exit(
                f"Refusing {track['commons_title']}: "
                f"LicenseShortName={license_short_name!r} is not allowed"
            )
        mime = entry.get("mime", "")
        if mime not in ("application/ogg", "audio/ogg", "audio/mpeg"):
            sys.exit(f"Refusing {track['commons_title']}: unexpected mime {mime!r}")
        source_file_url = entry["url"].split("?")[0]
        source_page = entry["descriptionurl"]
        original_bytes = int(entry["size"])

        destination = AUDIO_DIR / track["file_name"]
        transcoded = original_bytes > TRANSCODE_THRESHOLD_BYTES
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / ("original" + Path(source_file_url).suffix)
            download(source_file_url, original)
            if original.stat().st_size != original_bytes:
                print(
                    f"warning: {track['id']} downloaded "
                    f"{original.stat().st_size} bytes, API said {original_bytes}",
                    file=sys.stderr,
                )
            if transcoded:
                subprocess.run(
                    [
                        "ffmpeg", "-v", "error", "-y", "-i", str(original),
                        "-vn", "-c:a", "libopus", "-b:a", "96k", "-vbr", "on",
                        str(destination),
                    ],
                    check=True,
                )
                audio_format = "ogg-opus"
            else:
                destination.write_bytes(original.read_bytes())
                audio_format = "ogg-vorbis" if mime != "audio/mpeg" else "mp3"

        manifest_tracks.append(
            {
                "id": track["id"],
                "title_pt": track["title_pt"],
                "title_en": track["title_en"],
                "composer": track["composer"],
                "composer_death_year": track["composer_death_year"],
                "performer": track["performer"],
                "source_page": source_page,
                "source_file_url": source_file_url,
                "license": track["license"],
                "license_short_name_api": license_short_name,
                "license_url": track["license_url"],
                "attribution_pt": track["attribution_pt"],
                "attribution_en": track["attribution_en"],
                "file": f"site/audio/{track['file_name']}",
                "bytes": destination.stat().st_size,
                "sha256": sha256_of(destination),
                "duration_seconds": round(probe_duration(destination), 3),
                "format": audio_format,
                "transcoded": transcoded,
                "original_bytes": original_bytes,
                "chapters": [
                    {
                        "title_pt": track["title_pt"],
                        "title_en": track["title_en"],
                        "start_seconds": 0,
                    }
                ],
                "notes_pt": track["notes_pt"],
                "notes_en": track["notes_en"],
            }
        )
        print(
            f"{track['id']}: {license_short_name} "
            f"{original_bytes} -> {destination.stat().st_size} bytes"
            f"{' (transcoded)' if transcoded else ''}"
        )

    manifest = {
        "shelf_pt": "Prateleira musical",
        "shelf_en": "Music shelf",
        "source": "Wikimedia Commons",
        "license_policy_pt": (
            "Somente gravações comprovadamente em domínio público, CC0 ou "
            "CC BY, verificadas arquivo a arquivo na API do Wikimedia "
            "Commons e nos modelos de licença da página de cada arquivo. "
            "Nada de CC BY-SA nem de fonte duvidosa."
        ),
        "license_policy_en": (
            "Only recordings verifiably in the public domain, CC0, or "
            "CC BY, checked file by file through the Wikimedia Commons "
            "API and the licence templates on each file page. "
            "No CC BY-SA and no doubtful sources."
        ),
        "track_count": len(manifest_tracks),
        "total_bytes": sum(t["bytes"] for t in manifest_tracks),
        "total_duration_seconds": round(
            sum(t["duration_seconds"] for t in manifest_tracks), 3
        ),
        "tracks": manifest_tracks,
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {MANIFEST} with {len(manifest_tracks)} tracks")


if __name__ == "__main__":
    main()
