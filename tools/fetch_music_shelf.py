#!/usr/bin/env python3
"""Fetch the VOX/CypherAudio music shelf from Wikimedia Commons.

Every track below was checked per file through the Commons API
(prop=imageinfo, iiprop=url|size|mime|extmetadata) and against the
licence templates on its Commons file page.  Only recordings in full public domain or CC0 are accepted --
CC BY does not enter, even with attribution, because the shelf must
carry no performer/orchestra/recording rights at all.  Anything else
aborts the run.  Note that LicenseShortName sometimes reflects the
composition licence while the file page states the recording licence
separately; every curated track was checked on its file page too,
layer by layer, and the exact combined licence is recorded per track
in data/music_shelf.json, together with the raw API value.

Originals larger than 8 MiB are transcoded to Ogg Opus at ~96 kbps
(the licences allow this); the transcode is flagged per track.
No personal data is sent: requests carry only an identifying
User-Agent, as Wikimedia policy requires.
"""

import hashlib
import json
import shutil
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
}
TRANSCODE_THRESHOLD_BYTES = 8 * 1024 * 1024
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"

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
        "license": "CC0",
        "license_detail": "Public domain (composition) / CC0 (performance)",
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
        "license": "CC0",
        "license_detail": "Public domain / CC0",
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
        "license": "CC0",
        "license_detail": "Public domain (composition) / CC0 (performance)",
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
        "performer": "Intérprete não creditado na fonte",
        "performer_en": "Performer not credited at the source",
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
        "commons_title": "File:Canon (2004) - Strolling Strings - United States Air Force Band.mp3",
        "file_name": "pachelbel-canon-in-d.ogg",
        "title_pt": "Cânone em Ré maior, P. 37",
        "title_en": "Canon in D major, P. 37",
        "composer": "Johann Pachelbel",
        "composer_death_year": 1706,
        "performer": "United States Air Force Band, Strolling Strings",
        "license": "Public domain",
        "license_detail": "Public domain (composition, arrangement, performance and recording; US federal government work)",
        "license_url": None,
        "attribution_pt": "Johann Pachelbel, interpretado pela United States Air Force Band (Strolling Strings), arranjo de Frank Hudson. Composição, arranjo, interpretação e gravação em domínio público pleno. Fonte: Wikimedia Commons.",
        "attribution_en": "Johann Pachelbel, performed by the United States Air Force Band (Strolling Strings), arranged by Frank Hudson. Composition, arrangement, performance and recording in full public domain. Source: Wikimedia Commons.",
        "notes_pt": "O cânone barroco presente em cerimônias no mundo todo, em cordas.",
        "notes_en": "The Baroque canon heard at ceremonies worldwide, on strings.",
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
        "commons_title": "File:Clair de Lune - Wright Brass - United States Air Force Band of Flight.mp3",
        "file_name": "debussy-clair-de-lune.ogg",
        "title_pt": "Suite bergamasque — Clair de lune (Luar)",
        "title_en": "Suite bergamasque — Clair de lune (Moonlight)",
        "composer": "Claude Debussy",
        "composer_death_year": 1918,
        "performer": "United States Air Force Band of Flight, Wright Brass",
        "license": "Public domain",
        "license_detail": "Public domain (composition, performance and recording; US federal government work)",
        "license_url": None,
        "attribution_pt": "Claude Debussy, interpretado pela United States Air Force Band of Flight (Wright Brass). Composição, interpretação e gravação em domínio público pleno. Fonte: Wikimedia Commons.",
        "attribution_en": "Claude Debussy, performed by the United States Air Force Band of Flight (Wright Brass). Composition, performance and recording in full public domain. Source: Wikimedia Commons.",
        "notes_pt": "O luar impressionista de Debussy, em metais.",
        "notes_en": "Debussy's impressionist moonlight, on brass.",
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
    # --- Vivaldi (full public domain / CC0 only) ---
    {
        "id": "vivaldi-winter-rv297-1",
        "commons_title": "File:Vivaldi - Four Seasons 4 Winter Air Force Strings - United States Air Force Band.mp3",
        "file_name": "vivaldi-winter-rv297-1.ogg",
        "title_pt": "As Quatro Estações, Op. 8 nº 4 — Inverno, RV 297: I. Allegro non molto",
        "title_en": "The Four Seasons, Op. 8 No. 4 — Winter, RV 297: I. Allegro non molto",
        "composer": "Antonio Vivaldi",
        "composer_death_year": 1741,
        "performer": "United States Air Force Band, Air Force Strings; Jessica Dan (violino)",
        "performer_en": "United States Air Force Band, Air Force Strings; Jessica Dan (violin)",
        "license": "Public domain",
        "license_detail": "Public domain (composition, performance and recording; US federal government work)",
        "license_url": None,
        "attribution_pt": "Antonio Vivaldi, interpretado pela United States Air Force Band (Air Force Strings), com Jessica Dan ao violino. Composição, interpretação e gravação em domínio público pleno. Fonte: Wikimedia Commons.",
        "attribution_en": "Antonio Vivaldi, performed by the United States Air Force Band (Air Force Strings), with Jessica Dan on violin. Composition, performance and recording in full public domain. Source: Wikimedia Commons.",
        "notes_pt": "O frio cortante do Inverno de Vivaldi, em cordas de verdade.",
        "notes_en": "The biting cold of Vivaldi's Winter, on real strings.",
    },
    {
        "id": "vivaldi-estro-armonico-rv549",
        "commons_title": "File:RV 549 L'Estro Armonico, Op. 3, Concerto No. 1.ogg",
        "file_name": "vivaldi-estro-armonico-rv549.ogg",
        "title_pt": "L'estro armonico, Op. 3 nº 1 em Ré maior, RV 549 (realização MIDI)",
        "title_en": "L'estro armonico, Op. 3 No. 1 in D major, RV 549 (MIDI realization)",
        "composer": "Antonio Vivaldi",
        "composer_death_year": 1741,
        "performer": "Felix Janda (realização MIDI via Mutopia)",
        "performer_en": "Felix Janda (MIDI realization via Mutopia)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation (MIDI realization)",
        "license_url": None,
        "attribution_pt": "Antonio Vivaldi, realização MIDI de Felix Janda renunciada ao domínio público. Sem orquestra nem intérprete com direitos. Fonte: Wikimedia Commons.",
        "attribution_en": "Antonio Vivaldi, MIDI realization by Felix Janda renounced to the public domain. No orchestra or performer rights. Source: Wikimedia Commons.",
        "notes_pt": "Concerto de abertura de L'estro armonico, em síntese MIDI declarada.",
        "notes_en": "The opening concerto of L'estro armonico, in declared MIDI synthesis.",
    },
    {
        "id": "vivaldi-estro-armonico-rv519",
        "commons_title": "File:L'Estro Armonico, Op. 3, Concerto No. 5 in A major for two violins and strings, RV 519.ogg",
        "file_name": "vivaldi-estro-armonico-rv519.ogg",
        "title_pt": "L'estro armonico, Op. 3 nº 5 em Lá maior, RV 519 (realização MIDI)",
        "title_en": "L'estro armonico, Op. 3 No. 5 in A major, RV 519 (MIDI realization)",
        "composer": "Antonio Vivaldi",
        "composer_death_year": 1741,
        "performer": "Felix Janda (realização MIDI via Mutopia)",
        "performer_en": "Felix Janda (MIDI realization via Mutopia)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation (MIDI realization)",
        "license_url": None,
        "attribution_pt": "Antonio Vivaldi, realização MIDI de Felix Janda renunciada ao domínio público. Sem orquestra nem intérprete com direitos. Fonte: Wikimedia Commons.",
        "attribution_en": "Antonio Vivaldi, MIDI realization by Felix Janda renounced to the public domain. No orchestra or performer rights. Source: Wikimedia Commons.",
        "notes_pt": "Concerto para dois violinos e cordas, em síntese MIDI declarada.",
        "notes_en": "Concerto for two violins and strings, in declared MIDI synthesis.",
    },
    {
        "id": "vivaldi-estro-armonico-rv356",
        "commons_title": "File:L'Estro Armonico, Op. 3, Concerto No. 6 in A minor for a violin and strings, RV 356.ogg",
        "file_name": "vivaldi-estro-armonico-rv356.ogg",
        "title_pt": "L'estro armonico, Op. 3 nº 6 em Lá menor, RV 356 (realização MIDI)",
        "title_en": "L'estro armonico, Op. 3 No. 6 in A minor, RV 356 (MIDI realization)",
        "composer": "Antonio Vivaldi",
        "composer_death_year": 1741,
        "performer": "Felix Janda (realização MIDI via Mutopia)",
        "performer_en": "Felix Janda (MIDI realization via Mutopia)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation (MIDI realization)",
        "license_url": None,
        "attribution_pt": "Antonio Vivaldi, realização MIDI de Felix Janda renunciada ao domínio público. Sem orquestra nem intérprete com direitos. Fonte: Wikimedia Commons.",
        "attribution_en": "Antonio Vivaldi, MIDI realization by Felix Janda renounced to the public domain. No orchestra or performer rights. Source: Wikimedia Commons.",
        "notes_pt": "Concerto para violino e cordas em Lá menor, em síntese MIDI declarada.",
        "notes_en": "Concerto for violin and strings in A minor, in declared MIDI synthesis.",
    },
    # --- Mozart (full public domain / CC0 only) ---
    {
        "id": "mozart-sonata-k545-1",
        "commons_title": "File:Wolfgang Amadeus Mozart - sonata no. 16 in c major, k.545 'sonata facile' - i. allegro.ogg",
        "file_name": "mozart-sonata-k545-1.ogg",
        "title_pt": "Sonata para piano nº 16 em Dó maior, K. 545 “Sonata fácil” — I. Allegro",
        "title_en": "Piano Sonata No. 16 in C major, K. 545 “Sonata facile” — I. Allegro",
        "composer": "Wolfgang Amadeus Mozart",
        "composer_death_year": 1791,
        "performer": "Robin Alciatore (Musopen)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Wolfgang Amadeus Mozart, interpretado por Robin Alciatore. Gravação renunciada ao domínio público pelo Musopen. Fonte: Wikimedia Commons.",
        "attribution_en": "Wolfgang Amadeus Mozart, performed by Robin Alciatore. Recording renounced to the public domain by Musopen. Source: Wikimedia Commons.",
        "notes_pt": "A sonata mais famosa de Mozart, ao piano.",
        "notes_en": "Mozart's most famous sonata, on piano.",
    },
    {
        "id": "mozart-sonata-k333-1",
        "commons_title": "File:Wolfgang Amadeus Mozart - sonata no. 13 in b flat major, k.333 - i. allegro.ogg",
        "file_name": "mozart-sonata-k333-1.ogg",
        "title_pt": "Sonata para piano nº 13 em Si bemol maior, K. 333 — I. Allegro",
        "title_en": "Piano Sonata No. 13 in B-flat major, K. 333 — I. Allegro",
        "composer": "Wolfgang Amadeus Mozart",
        "composer_death_year": 1791,
        "performer": "Brendan Kinsella (Musopen)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Wolfgang Amadeus Mozart, interpretado por Brendan Kinsella. Gravação renunciada ao domínio público pelo Musopen. Fonte: Wikimedia Commons.",
        "attribution_en": "Wolfgang Amadeus Mozart, performed by Brendan Kinsella. Recording renounced to the public domain by Musopen. Source: Wikimedia Commons.",
        "notes_pt": "Allegro luminoso de uma sonata de maturidade, ao piano.",
        "notes_en": "The luminous Allegro of a mature sonata, on piano.",
    },
    {
        "id": "mozart-symphony40-k550-1",
        "commons_title": "File:Mozart - Symphony No. 40 in G minor, K550 - I. Molto allegro (Musopen Symphony).flac",
        "file_name": "mozart-symphony40-k550-1.ogg",
        "title_pt": "Sinfonia nº 40 em Sol menor, K. 550 — I. Molto allegro",
        "title_en": "Symphony No. 40 in G minor, K. 550 — I. Molto allegro",
        "composer": "Wolfgang Amadeus Mozart",
        "composer_death_year": 1791,
        "performer": "Musopen Symphony",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Wolfgang Amadeus Mozart, interpretado pela Musopen Symphony. Gravação renunciada ao domínio público pelo Musopen; sem direito de orquestra. Fonte: Wikimedia Commons.",
        "attribution_en": "Wolfgang Amadeus Mozart, performed by the Musopen Symphony. Recording renounced to the public domain by Musopen; no orchestra rights. Source: Wikimedia Commons.",
        "notes_pt": "O tema urgente que abre a Sinfonia nº 40.",
        "notes_en": "The urgent theme that opens Symphony No. 40.",
    },
    {
        "id": "mozart-symphony40-k550-4",
        "commons_title": "File:Mozart - Symphony No. 40 in G minor, K550 - IV. Finale. Allegro assai (Musopen Symphony).flac",
        "file_name": "mozart-symphony40-k550-4.ogg",
        "title_pt": "Sinfonia nº 40 em Sol menor, K. 550 — IV. Finale. Allegro assai",
        "title_en": "Symphony No. 40 in G minor, K. 550 — IV. Finale. Allegro assai",
        "composer": "Wolfgang Amadeus Mozart",
        "composer_death_year": 1791,
        "performer": "Musopen Symphony",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Wolfgang Amadeus Mozart, interpretado pela Musopen Symphony. Gravação renunciada ao domínio público pelo Musopen; sem direito de orquestra. Fonte: Wikimedia Commons.",
        "attribution_en": "Wolfgang Amadeus Mozart, performed by the Musopen Symphony. Recording renounced to the public domain by Musopen; no orchestra rights. Source: Wikimedia Commons.",
        "notes_pt": "O finale veloz que fecha a Sinfonia nº 40.",
        "notes_en": "The fast finale that closes Symphony No. 40.",
    },
    {
        "id": "mozart-figaro-k492-overture",
        "commons_title": "File:Mozart - Le nozze di Figaro, K492 - Overture (Musopen Symphony).flac",
        "file_name": "mozart-figaro-k492-overture.ogg",
        "title_pt": "As Bodas de Fígaro, K. 492 — Abertura",
        "title_en": "The Marriage of Figaro, K. 492 — Overture",
        "composer": "Wolfgang Amadeus Mozart",
        "composer_death_year": 1791,
        "performer": "Musopen Symphony",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Wolfgang Amadeus Mozart, interpretado pela Musopen Symphony. Gravação renunciada ao domínio público pelo Musopen; sem direito de orquestra. Fonte: Wikimedia Commons.",
        "attribution_en": "Wolfgang Amadeus Mozart, performed by the Musopen Symphony. Recording renounced to the public domain by Musopen; no orchestra rights. Source: Wikimedia Commons.",
        "notes_pt": "A abertura mais agitada da ópera cômica.",
        "notes_en": "The most bustling overture in comic opera.",
    },
    {
        "id": "mozart-gran-partita-k361-3",
        "commons_title": 'File:Mozart\'s Serenade No. 10 "Grand Partita" - III. Adagio. Andante - United States Marine Band.mp3',
        "file_name": "mozart-gran-partita-k361-3.ogg",
        "title_pt": "Serenata nº 10 em Si bemol maior, K. 361 “Gran Partita” — III. Adagio",
        "title_en": "Serenade No. 10 in B-flat major, K. 361 “Gran Partita” — III. Adagio",
        "composer": "Wolfgang Amadeus Mozart",
        "composer_death_year": 1791,
        "performer": "United States Marine Band",
        "license": "Public domain",
        "license_detail": "Public domain (composition, performance and recording; US federal government work)",
        "license_url": None,
        "attribution_pt": "Wolfgang Amadeus Mozart, interpretado pela United States Marine Band. Composição, interpretação e gravação em domínio público pleno. Fonte: Wikimedia Commons.",
        "attribution_en": "Wolfgang Amadeus Mozart, performed by the United States Marine Band. Composition, performance and recording in full public domain. Source: Wikimedia Commons.",
        "notes_pt": "O Adagio de sopros que o cinema tornou inesquecível.",
        "notes_en": "The wind Adagio that film made unforgettable.",
    },
    # --- Beethoven, additional (full public domain / CC0 only) ---
    {
        "id": "beethoven-moonlight-op27no2-1",
        "commons_title": "File:Ludwig van Beethoven - sonata no. 14 in c sharp minor 'moonlight', op. 27 no. 2 - i. adagio sostenuto.ogg",
        "file_name": "beethoven-moonlight-op27no2-1.ogg",
        "title_pt": "Sonata para piano nº 14 em Dó sustenido menor, Op. 27 nº 2 “Ao luar” — I. Adagio sostenuto",
        "title_en": "Piano Sonata No. 14 in C-sharp minor, Op. 27 No. 2 “Moonlight” — I. Adagio sostenuto",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Paul Pitman (Musopen)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation via Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Ludwig van Beethoven, interpretado por Paul Pitman. Gravação renunciada ao domínio público via Musopen. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by Paul Pitman. Recording renounced to the public domain via Musopen. Source: Wikimedia Commons.",
        "notes_pt": "Os arpejos noturnos da Sonata ao Luar.",
        "notes_en": "The nocturnal arpeggios of the Moonlight Sonata.",
    },
    {
        "id": "beethoven-moonlight-op27no2-2",
        "commons_title": "File:Moonlight Sonata Allegretto.ogg",
        "file_name": "beethoven-moonlight-op27no2-2.ogg",
        "title_pt": "Sonata para piano nº 14 em Dó sustenido menor, Op. 27 nº 2 “Ao luar” — II. Allegretto",
        "title_en": "Piano Sonata No. 14 in C-sharp minor, Op. 27 No. 2 “Moonlight” — II. Allegretto",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Paul Pitman (Musopen)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Paul Pitman (recording)",
        "license_url": None,
        "attribution_pt": "Ludwig van Beethoven, interpretado por Paul Pitman. Gravação renunciada ao domínio público pelo intérprete. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by Paul Pitman. Recording renounced to the public domain by the performer. Source: Wikimedia Commons.",
        "notes_pt": "O Allegretto breve entre os dois movimentos extremos.",
        "notes_en": "The brief Allegretto between the two outer movements.",
    },
    {
        "id": "beethoven-moonlight-op27no2-3",
        "commons_title": "File:Moonlight Sonata Presto.ogg",
        "file_name": "beethoven-moonlight-op27no2-3.ogg",
        "title_pt": "Sonata para piano nº 14 em Dó sustenido menor, Op. 27 nº 2 “Ao luar” — III. Presto agitato",
        "title_en": "Piano Sonata No. 14 in C-sharp minor, Op. 27 No. 2 “Moonlight” — III. Presto agitato",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Paul Pitman (Musopen)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by Paul Pitman (recording)",
        "license_url": None,
        "attribution_pt": "Ludwig van Beethoven, interpretado por Paul Pitman. Gravação renunciada ao domínio público pelo intérprete. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by Paul Pitman. Recording renounced to the public domain by the performer. Source: Wikimedia Commons.",
        "notes_pt": "A tempestade final da Sonata ao Luar.",
        "notes_en": "The closing storm of the Moonlight Sonata.",
    },
    {
        "id": "beethoven-symphony5-op67-1",
        "commons_title": "File:Ludwig van Beethoven - symphony no. 5 in c minor, op. 67 - i. allegro con brio.ogg",
        "file_name": "beethoven-symphony5-op67-1.ogg",
        "title_pt": "Sinfonia nº 5 em Dó menor, Op. 67 — I. Allegro con brio",
        "title_en": "Symphony No. 5 in C minor, Op. 67 — I. Allegro con brio",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Skidmore College orchestra (Musopen)",
        "license": "Public domain",
        "license_detail": "Public domain (composition) / PD-author renunciation by the orchestra via Musopen (recording)",
        "license_url": None,
        "attribution_pt": "Ludwig van Beethoven, interpretado pela Skidmore College orchestra. Gravação renunciada ao domínio público via Musopen; sem direito de orquestra. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by the Skidmore College orchestra. Recording renounced to the public domain via Musopen; no orchestra rights. Source: Wikimedia Commons.",
        "notes_pt": "As quatro notas mais famosas da música.",
        "notes_en": "The four most famous notes in music.",
    },
    {
        "id": "beethoven-egmont-op84-overture",
        "commons_title": "File:Beethoven EgmontOvertureOp.84 LudwigVanBeethoven-EgmontOvertureOp.84.ogg",
        "file_name": "beethoven-egmont-op84-overture.ogg",
        "title_pt": "Egmont, Op. 84 — Abertura",
        "title_en": "Egmont, Op. 84 — Overture",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Czech National Symphony Orchestra (Musopen Symphony)",
        "license": "CC0",
        "license_detail": "Public domain (composition) / CC0 (recording)",
        "license_url": CC0_URL,
        "attribution_pt": "Ludwig van Beethoven, interpretado pela Czech National Symphony Orchestra (Musopen Symphony). Gravação em CC0; sem direito de orquestra. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by the Czech National Symphony Orchestra (Musopen Symphony). Recording under CC0; no orchestra rights. Source: Wikimedia Commons.",
        "notes_pt": "Da opressão ao triunfo, em nove minutos.",
        "notes_en": "From oppression to triumph in nine minutes.",
    },
    {
        "id": "beethoven-coriolan-op62-overture",
        "commons_title": 'File:Ouvertüre "Coriolan" (c-moll, op. 62).ogg',
        "file_name": "beethoven-coriolan-op62-overture.ogg",
        "title_pt": "Abertura Coriolano em Dó menor, Op. 62",
        "title_en": "Coriolan Overture in C minor, Op. 62",
        "composer": "Ludwig van Beethoven",
        "composer_death_year": 1827,
        "performer": "Czech National Symphony Orchestra (Musopen)",
        "license": "CC0",
        "license_detail": "Public domain (composition) / CC0 (recording)",
        "license_url": CC0_URL,
        "attribution_pt": "Ludwig van Beethoven, interpretado pela Czech National Symphony Orchestra. Gravação em CC0; sem direito de orquestra. Fonte: Wikimedia Commons.",
        "attribution_en": "Ludwig van Beethoven, performed by the Czech National Symphony Orchestra. Recording under CC0; no orchestra rights. Source: Wikimedia Commons.",
        "notes_pt": "O herói trágico de Shakespeare, em abertura sinfônica.",
        "notes_en": "Shakespeare's tragic hero in a symphonic overture.",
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
            shutil.which("ffprobe") or "ffprobe", "-v", "error",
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
        if mime not in ("application/ogg", "audio/ogg", "audio/mpeg", "audio/flac", "audio/x-flac"):
            sys.exit(f"Refusing {track['commons_title']}: unexpected mime {mime!r}")
        source_file_url = entry["url"].split("?")[0]
        source_page = entry["descriptionurl"]
        original_bytes = int(entry["size"])

        destination = AUDIO_DIR / track["file_name"]
        transcoded = original_bytes > TRANSCODE_THRESHOLD_BYTES or mime not in ("application/ogg", "audio/ogg")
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
                        shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-i", str(original),
                        "-vn", "-c:a", "libopus", "-b:a", "96k", "-vbr", "on",
                        str(destination),
                    ],
                    check=True,
                )
                audio_format = "ogg-opus"
            else:
                destination.write_bytes(original.read_bytes())
                audio_format = "ogg-vorbis"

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
                **(
                    {"license_detail": track["license_detail"]}
                    if track.get("license_detail")
                    else {}
                ),
                **(
                    {"performer_en": track["performer_en"]}
                    if track.get("performer_en")
                    else {}
                ),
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
            "Somente gravações em domínio público pleno ou CC0, sem "
            "nenhum direito de intérprete, orquestra ou gravadora, "
            "verificadas arquivo a arquivo na API do Wikimedia Commons "
            "e nos modelos de licença da página de cada arquivo. "
            "CC BY não entra, nem com atribuição; nada de fonte duvidosa."
        ),
        "license_policy_en": (
            "Only recordings in full public domain or CC0, with no "
            "performer, orchestra, or recording rights at all, checked "
            "file by file through the Wikimedia Commons API and the "
            "licence templates on each file page. CC BY does not enter, "
            "even with attribution; no doubtful sources."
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
    site_shelf = ROOT / "site" / "shelf.json"
    site_tracks = [
        {**track, "file": track["file"].removeprefix("site/")}
        for track in manifest_tracks
    ]
    site_shelf.write_text(
        json.dumps(site_tracks, ensure_ascii=False,
                   separators=(",", ":")) + "\n",  # compact: the cheap phone pays these bytes; data/ stays readable
        encoding="utf-8",
    )
    print(f"Wrote {MANIFEST} with {len(manifest_tracks)} tracks")
    print(f"Wrote {site_shelf} mirror")


if __name__ == "__main__":
    main()
