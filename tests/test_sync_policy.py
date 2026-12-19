"""Testes unitários para cypheraudio.sync_policy."""
from __future__ import annotations

import pytest

from cypheraudio.catalog import CatalogEntry
from cypheraudio.sync_policy import SyncPolicy, select_works


def _entry(ch: str, title: str, lang: str, size: int, chapters: int) -> CatalogEntry:
    digest = (ch * 64)[:64]
    return CatalogEntry(
        work_id=digest,
        title=title,
        author="Autor",
        language=lang,
        license="public-domain",
        total_size_bytes=size,
        chapter_count=chapters,
        manifest_hash=digest,
    )


def test_select_works_filtra_idioma_teto_por_obra_e_orcamento_total():
    e_pt_small = _entry("a", "Pequeno PT", "pt-BR", 1000, 2)
    e_pt_mid = _entry("b", "Médio PT", "pt-br", 2500, 4)
    e_pt_huge = _entry("c", "Enorme PT", "pt-BR", 10000, 12)
    e_en = _entry("d", "English", "en", 500, 1)

    policy = SyncPolicy(
        languages=("pt-BR",),
        max_work_bytes=5000,
        max_total_bytes=3000,
        order="smallest_first",
    )
    r1 = select_works([e_pt_huge, e_en, e_pt_mid, e_pt_small], policy)
    r2 = select_works([e_pt_small, e_pt_mid, e_en, e_pt_huge], policy)

    assert r1["sha256"] == r2["sha256"]
    assert r1["selected_work_ids"] == [e_pt_small.work_id]
    assert r1["selected_total_bytes"] == 1000
    reasons = {item["work_id"]: item["reason"] for item in r1["skipped"]}
    assert reasons[e_en.work_id] == "language"
    assert reasons[e_pt_huge.work_id] == "max_work_bytes"
    assert reasons[e_pt_mid.work_id] == "max_total_bytes"


def test_select_works_fewest_chapters_e_validacao():
    e1 = _entry("1", "Um", "pt", 2000, 10)
    e2 = _entry("2", "Dois", "pt", 3000, 2)
    res = select_works([e1, e2], SyncPolicy(order="fewest_chapters"))
    assert res["selected_work_ids"] == [e2.work_id, e1.work_id]

    with pytest.raises(ValueError):
        SyncPolicy(max_work_bytes=-1)
    with pytest.raises(ValueError):
        SyncPolicy(max_total_bytes=True)
    with pytest.raises(ValueError):
        SyncPolicy(order="aleatorio")
