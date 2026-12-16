"""Validation for the VOX music shelf (prateleira de música).

The shelf is built by other fronts: ``data/music_shelf.json`` is the
catalog, the audio files live under ``site/audio/``, ``site/shelf.json``
mirrors the catalog for the page, and ``site/index.html`` is the page.

During integration the shelf may not exist yet, so every test here
skips with a clear message while there is no catalog at all. Once a
catalog exists, however, it must be complete: a half-built shelf
fails instead of skipping.

Catalog shape accepted: either a JSON list of tracks, or a JSON object
whose track list is under ``tracks`` (``faixas``/``items``/``shelf``
are also accepted). Each track carries: id, title_pt, title_en,
composer, composer_death_year, performer, source_page,
source_file_url, license, license_url, attribution_pt, attribution_en,
file (``site/audio/...``), bytes, sha256, duration_seconds, format and
chapters.
"""

import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "data" / "music_shelf.json"
SITE_SHELF = ROOT / "site" / "shelf.json"
SITE_INDEX = ROOT / "site" / "index.html"

MIN_TRACKS = 8
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MiB: cheap phones, easy sharing

REQUIRED_TEXT_FIELDS = [
    "id",
    "title_pt",
    "title_en",
    "composer",
    "performer",
    "source_page",
    "source_file_url",
    "license",
    "attribution_pt",
    "attribution_en",
    "file",
    "format",
]

# Only these licenses may enter the shelf. An old composition is not
# enough: the recording itself must be free, so anything with NC, ND
# or SA conditions -- or no clear license at all -- stays out.
_ALLOWED_LICENSE_PATTERNS = [
    re.compile(r"^(creative commons )?cc0( 1\.0)?( universal)?$"),
    re.compile(r"^public domain( mark( 1\.0)?)?$"),
    re.compile(r"^dom[ií]nio p[uú]blico$"),
    re.compile(r"^cc by( \d\.\d)?( international)?$"),
    re.compile(r"^creative commons attribution( \d\.\d)?( international)?$"),
]


def _normalize_license(value):
    """Fold spelling variants: 'CC-BY-4.0', 'CC BY 4.0', 'cc by 4.0'."""
    text = str(value).strip().lower()
    text = text.replace("-", " ").replace("_", " ")
    text = re.sub(r"\s+", " ", text)
    return text


def _license_allowed(value):
    normalized = _normalize_license(value)
    return any(p.match(normalized) for p in _ALLOWED_LICENSE_PATTERNS)


def _extract_tracks(payload, path):
    """Return the track list from a catalog payload, or fail loudly."""
    if isinstance(payload, list):
        tracks = payload
    elif isinstance(payload, dict):
        tracks = None
        for key in ("tracks", "faixas", "items", "shelf"):
            if isinstance(payload.get(key), list):
                tracks = payload[key]
                break
        if tracks is None:
            pytest.fail(
                f"{path} is a JSON object without a track list under "
                "'tracks' (or 'faixas'/'items'/'shelf')"
            )
    else:
        pytest.fail(f"{path} must contain a list of tracks or an object "
                    "holding one")
    for track in tracks:
        if not isinstance(track, dict):
            pytest.fail(f"{path}: every track must be a JSON object, "
                        f"got {type(track).__name__}")
    return tracks


def _load_tracks(path):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        pytest.fail(f"{path} exists but is not valid JSON: {exc}")
    return _extract_tracks(payload, path)


def _shelf_tracks():
    """Catalog tracks, skipping clearly while the shelf is unbuilt.

    A site mirror without the catalog is a half-built shelf, not an
    unbuilt one, so that fails instead of skipping.
    """
    if not CATALOG.is_file():
        if SITE_SHELF.is_file():
            pytest.fail(
                "site/shelf.json exists but data/music_shelf.json is "
                "missing: the shelf exists but is incomplete"
            )
        pytest.skip(
            "music shelf not built yet: data/music_shelf.json does not "
            "exist (integration pending)"
        )
    return _load_tracks(CATALOG)


def _track_label(track):
    return str(track.get("id") or track.get("title_en") or "<no id>")


def _sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def test_catalog_exists_with_at_least_eight_tracks():
    tracks = _shelf_tracks()
    assert len(tracks) >= MIN_TRACKS, (
        f"music shelf has {len(tracks)} track(s), "
        f"expected at least {MIN_TRACKS}"
    )


def test_track_ids_are_present_and_unique():
    tracks = _shelf_tracks()
    ids = [track.get("id") for track in tracks]
    assert all(isinstance(i, str) and i.strip() for i in ids), (
        f"every track needs a non-empty string id, got {ids}"
    )
    assert len(set(ids)) == len(ids), f"duplicate track ids: {ids}"


def test_required_fields_titles_and_attribution_present():
    for track in _shelf_tracks():
        label = _track_label(track)
        for field in REQUIRED_TEXT_FIELDS:
            value = track.get(field)
            assert isinstance(value, str) and value.strip(), (
                f"track {label}: field '{field}' must be a non-empty "
                f"string, got {value!r}"
            )
        # Provenance must point somewhere checkable.
        for field in ("source_page", "source_file_url"):
            assert track[field].strip().lower().startswith(
                ("http://", "https://")
            ), f"track {label}: '{field}' must be an http(s) URL"
        # license_url is required as a key; when filled it must be a URL.
        assert "license_url" in track, (
            f"track {label}: missing 'license_url' key"
        )
        license_url = track["license_url"]
        if license_url:
            assert isinstance(license_url, str) and license_url.strip(
            ).lower().startswith(("http://", "https://")), (
                f"track {label}: 'license_url' must be an http(s) URL"
            )
        assert "composer_death_year" in track, (
            f"track {label}: missing 'composer_death_year' key"
        )
        death_year = track["composer_death_year"]
        assert death_year is None or (
            isinstance(death_year, int) and not isinstance(death_year, bool)
        ), f"track {label}: 'composer_death_year' must be an int or null"
        assert isinstance(track.get("chapters"), list), (
            f"track {label}: 'chapters' must be a list"
        )


def test_only_free_licenses_allowed():
    for track in _shelf_tracks():
        label = _track_label(track)
        license_value = track.get("license")
        assert _license_allowed(license_value), (
            f"track {label}: license {license_value!r} is not allowed; "
            "only CC0, Public domain or CC BY may enter the shelf "
            "(the recording itself must be free, not just the "
            "composition)"
        )


def test_duration_is_positive():
    for track in _shelf_tracks():
        label = _track_label(track)
        duration = track.get("duration_seconds")
        assert isinstance(duration, (int, float)) and not isinstance(
            duration, bool
        ), f"track {label}: 'duration_seconds' must be a number"
        assert duration > 0, (
            f"track {label}: 'duration_seconds' must be > 0, "
            f"got {duration}"
        )


def test_audio_files_exist_with_matching_bytes_and_sha256():
    for track in _shelf_tracks():
        label = _track_label(track)
        rel = str(track.get("file") or "")
        assert rel.startswith("site/audio/"), (
            f"track {label}: 'file' must live under site/audio/, "
            f"got {rel!r}"
        )
        assert ".." not in Path(rel).parts, (
            f"track {label}: 'file' must not escape the shelf: {rel!r}"
        )
        path = ROOT / rel
        assert path.is_file(), f"track {label}: missing audio file {rel}"

        declared_bytes = track.get("bytes")
        assert isinstance(declared_bytes, int) and not isinstance(
            declared_bytes, bool
        ), f"track {label}: 'bytes' must be an integer"
        actual_bytes = path.stat().st_size
        assert actual_bytes == declared_bytes, (
            f"track {label}: {rel} is {actual_bytes} bytes on disk, "
            f"catalog says {declared_bytes}"
        )
        assert actual_bytes <= MAX_FILE_BYTES, (
            f"track {label}: {rel} is {actual_bytes} bytes, over the "
            f"10 MiB shelf limit"
        )

        declared_sha = str(track.get("sha256") or "").strip().lower()
        assert re.fullmatch(r"[0-9a-f]{64}", declared_sha), (
            f"track {label}: 'sha256' must be 64 hex characters"
        )
        actual_sha = _sha256_of(path)
        assert actual_sha == declared_sha, (
            f"track {label}: sha256 of {rel} is {actual_sha}, "
            f"catalog says {declared_sha}"
        )


def test_site_shelf_mirrors_catalog_ids():
    tracks = _shelf_tracks()
    if not SITE_SHELF.is_file():
        pytest.skip(
            "site/shelf.json not built yet (page front pending); "
            "catalog ids will be mirrored against it once it exists"
        )
    site_tracks = _load_tracks(SITE_SHELF)
    catalog_ids = [track.get("id") for track in tracks]
    site_ids = [track.get("id") for track in site_tracks]
    assert set(site_ids) == set(catalog_ids), (
        "site/shelf.json must mirror the catalog ids; "
        f"only in catalog: {sorted(set(catalog_ids) - set(site_ids))}, "
        f"only in site: {sorted(set(site_ids) - set(catalog_ids))}"
    )
    assert len(site_ids) == len(catalog_ids), (
        "site/shelf.json has duplicate or missing ids compared with "
        "data/music_shelf.json"
    )


class _ResourceRefParser(HTMLParser):
    """Collect src/href of resource-loading tags only.

    Plain <a href="https://..."> provenance/license links are not
    requests -- nothing is fetched until a person clicks -- so they
    are deliberately not collected here.
    """

    RESOURCE_ATTRS = {"link": "href", "script": "src", "img": "src"}

    def __init__(self):
        super().__init__()
        self.refs = []  # (tag, attr, value)

    def handle_starttag(self, tag, attrs):
        attr = self.RESOURCE_ATTRS.get(tag)
        if attr is None:
            return
        for name, value in attrs:
            if name == attr and value:
                self.refs.append((tag, name, value.strip()))
            if tag == "img" and name == "srcset" and value:
                for candidate in value.split(","):
                    url = candidate.strip().split()[0] if candidate.strip() else ""
                    if url:
                        self.refs.append((tag, "srcset", url))


def test_site_page_loads_no_external_resources():
    _shelf_tracks()  # skip while the shelf itself is unbuilt
    if not SITE_INDEX.is_file():
        if SITE_SHELF.is_file():
            pytest.fail(
                "site/shelf.json exists but site/index.html is missing: "
                "the shelf page exists but is incomplete"
            )
        pytest.skip(
            "site/index.html not built yet (page front pending)"
        )
    parser = _ResourceRefParser()
    parser.feed(SITE_INDEX.read_text(encoding="utf-8"))
    for tag, attr, value in parser.refs:
        lowered = value.lower()
        assert not lowered.startswith(("http://", "https://", "//")), (
            f"site/index.html: <{tag} {attr}={value!r}> loads an "
            "external resource; the shelf page must make zero external "
            "requests (provenance/license links belong in plain <a> "
            "text links, which are only fetched on click)"
        )
