"""Cycle 105: safety controls that arrived from origin, hardened.

Two real defects in the external safety layer (admission ledger,
content denylist, content filter):

1. AdmissionLedger.admit() rewrote the whole ledger file with an
   fsync on every admitted work. A fresh 750-work catalog paid ~29 s
   of fsync on this VM (measured), and the cost grows with the
   ledger. Admission decisions are unchanged; persistence is now
   coalesced and flush() forces a write.
2. A corrupt content_denylist.json or content_filter.json made
   NetworkService fail to construct at all -- a truncated local
   file bricked the node. The service now quarantines the corrupt
   file as ``<name>.corrupt`` and starts with an empty control.
"""

import json
import os

from cypheraudio.network import NetworkService
from cypheraudio.safety import (
    ADMISSION_FILE,
    CONTENT_DENYLIST_FILE,
    CONTENT_FILTER_FILE,
    AdmissionLedger,
    AdmissionPolicy,
)


def test_admissions_stay_counted_before_any_flush(tmp_path):
    policy = AdmissionPolicy(max_works_per_source_per_hour=2,
                             max_works_per_source_per_day=3,
                             max_new_sources_per_day=0)
    ledger = AdmissionLedger(policy=policy, path=tmp_path)
    assert ledger.admit("src") == (True, "ok")
    assert ledger.admit("src") == (True, "ok")
    assert ledger.admit("src") == (False, "hourly_quota")


def test_flush_persists_and_reload_sees_the_admissions(tmp_path):
    policy = AdmissionPolicy(max_works_per_source_per_hour=10,
                             max_works_per_source_per_day=10,
                             max_new_sources_per_day=0)
    ledger = AdmissionLedger(policy=policy, path=tmp_path)
    for _ in range(5):
        assert ledger.admit("src") == (True, "ok")
    ledger.flush()
    saved = json.loads((tmp_path / ADMISSION_FILE).read_text("utf-8"))
    assert len(saved["events"]["src"]) == 5
    reloaded = AdmissionLedger(policy=policy, path=tmp_path)
    for _ in range(5):
        assert reloaded.admit("src") == (True, "ok")
    # 5 persisted + 5 new = 10: the daily quota bites, which only
    # happens if the persisted admissions were really counted.
    assert reloaded.admit("src") == (False, "daily_quota")


def test_many_admits_write_the_file_rarely(tmp_path, monkeypatch):
    import cypheraudio.safety as safety
    writes = []
    real_write = safety._atomic_write_json

    def counting_write(path, payload):
        writes.append(1)
        return real_write(path, payload)

    monkeypatch.setattr(safety, "_atomic_write_json", counting_write)
    policy = AdmissionPolicy(max_works_per_source_per_hour=100000,
                             max_works_per_source_per_day=100000,
                             max_new_sources_per_day=0)
    ledger = AdmissionLedger(policy=policy, path=tmp_path)
    for _ in range(750):
        assert ledger.admit("src") == (True, "ok")
    ledger.flush()
    # 750 admissions, coalesced: a handful of writes, never one
    # fsync-heavy rewrite per admission.
    assert 0 < len(writes) <= 20


def _service(tmp_path):
    return NetworkService(
        tmp_path / "vox", enable_lan=False, enable_dht=False,
        enable_upnp=False, seed_starter=False)


def test_corrupt_denylist_quarantined_and_node_opens(tmp_path):
    svc = _service(tmp_path)
    root = svc.root
    (root / CONTENT_DENYLIST_FILE).write_text("{corrupt", encoding="utf-8")
    svc2 = _service(tmp_path)
    assert (root / (CONTENT_DENYLIST_FILE + ".corrupt")).exists()
    assert not (root / CONTENT_DENYLIST_FILE).exists()
    # The fresh control is bound to the real path: banning persists.
    wid = "d" * 64
    svc2.ban_content(wid, reason="illegal")
    assert (root / CONTENT_DENYLIST_FILE).exists()
    svc3 = _service(tmp_path)
    assert svc3.content_denylist.is_denied(wid)


def test_corrupt_filter_quarantined_and_node_opens(tmp_path):
    svc = _service(tmp_path)
    root = svc.root
    (root / CONTENT_FILTER_FILE).write_text("[not a dict", encoding="utf-8")
    svc2 = _service(tmp_path)
    assert (root / (CONTENT_FILTER_FILE + ".corrupt")).exists()
    assert svc2.content_filter.is_empty
