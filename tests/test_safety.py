"""Testes de antispam e proteção contra conteúdo indesejado ou ilegal no VOX."""

import pytest

from cypheraudio.catalog import CatalogEntry
from cypheraudio.network import NetworkService
from cypheraudio.safety import (
    CONTENT_DENYLIST_FILE,
    AdmissionLedger,
    AdmissionPolicy,
    ContentDenylist,
    ContentFilter,
    SafetyError,
)
from cypheraudio.sync_policy import SyncPolicy, select_works


def _entry(work_id: str, title: str = "Obra", author: str = "Autor",
           language: str = "pt-br", size: int = 1024) -> CatalogEntry:
    return CatalogEntry(
        work_id=work_id,
        title=title,
        author=author,
        language=language,
        license="Public domain",
        chapter_count=1,
        total_size_bytes=size,
        manifest_hash=work_id,
    )


def test_vox_admission_ledger_quotas_and_sybil_budget(tmp_path):
    now = [1_700_000_000.0]
    policy = AdmissionPolicy(
        max_works_per_source_per_hour=2,
        max_works_per_source_per_day=3,
        max_new_sources_per_day=2,
        exempt_sources=frozenset({"trusted_curator"}),
    )
    ledger = AdmissionLedger(policy=policy, path=tmp_path, clock=lambda: now[0])

    for _ in range(5):
        assert ledger.admit("trusted_curator") == (True, "exempt")

    assert ledger.admit("src_a") == (True, "ok")
    assert ledger.admit("src_a") == (True, "ok")
    assert ledger.admit("src_a") == (False, "hourly_quota")

    now[0] += 3660.0
    assert ledger.admit("src_a") == (True, "ok")
    assert ledger.admit("src_a") == (False, "daily_quota")

    assert ledger.admit("src_b") == (True, "ok")
    assert ledger.admit("src_c") == (False, "new_source_budget")


def test_vox_denylist_fail_closed_and_bundle_exchange(tmp_path):
    wid = "b" * 64
    src = ContentDenylist(tmp_path / "src")
    assert src.deny(wid, reason="illegal", note="hash confirmado")
    assert src.is_denied(wid)

    bundle = src.export_bundle()
    dst = ContentDenylist(tmp_path / "dst")
    assert dst.import_bundle(bundle) == 1
    assert dst.is_denied(wid)
    assert dst.import_bundle(bundle) == 0

    (tmp_path / "dst" / CONTENT_DENYLIST_FILE).write_text("{corrupt", encoding="utf-8")
    with pytest.raises(SafetyError):
        ContentDenylist(tmp_path / "dst")


def test_vox_select_works_respects_denylist_and_content_filter(tmp_path):
    w_ok = "1" * 64
    w_bad = "2" * 64
    w_spam = "3" * 64

    denylist = ContentDenylist(tmp_path)
    denylist.deny(w_bad, reason="illegal")
    cfilter = ContentFilter(blocked_terms=frozenset({"promocao cassino"}))

    entries = [
        _entry(w_ok, title="Dom Casmurro"),
        _entry(w_bad, title="Material Proibido"),
        _entry(w_spam, title="Promoção Cassino 24h"),
    ]
    result = select_works(
        entries, SyncPolicy(), denylist=denylist, content_filter=cfilter)
    assert result["selected_work_ids"] == [w_ok]
    reasons = {item["work_id"]: item["reason"] for item in result["skipped"]}
    assert reasons[w_bad] == "content_denied"
    assert reasons[w_spam] == "content_filtered"


def test_vox_network_service_ban_content_purges_and_blocks(tmp_path):
    svc = NetworkService(
        tmp_path / "vox", enable_lan=False, enable_dht=False,
        enable_upnp=False, seed_starter=False)
    wid = "c" * 64
    audio_dir = svc.audio_dir / wid
    audio_dir.mkdir(parents=True)
    (audio_dir / "ch01.opus").write_bytes(b"fake-audio")

    report = svc.ban_content(wid, reason="illegal", note="proibido")
    assert report["newly_banned"] is True
    assert report["purged_audio"] is True
    assert not audio_dir.exists()
    assert wid in svc._direct_blocked_ids()
    assert svc.content_denylist.is_denied(wid)
