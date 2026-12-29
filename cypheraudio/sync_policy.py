"""Política declarativa de sincronização seletiva offline para o CypherAudio.

Permite que uma prateleira escolha quais audiolivros do catálogo replicar
sem contas e sem servidor central, filtrando por:
- idiomas aceitos (case-insensitive, ex.: ``("pt", "pt-br")``);
- tamanho máximo por obra (em bytes);
- orçamento total de armazenamento (em bytes);
- ordem determinística (menor obra primeiro ou mais capítulos primeiro,
  desempate por ``work_id``).

Também inclui exportação/validação portátil de resumo de política com
``SHA-256`` canônico.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Iterable

from .catalog import CatalogEntry

VALID_ORDERS = ("smallest_first", "fewest_chapters", "work_id")


@dataclass(frozen=True)
class SyncPolicy:
    """Critérios declarativos para filtrar obras elegíveis a replicação."""

    languages: tuple[str, ...] = ()
    max_work_bytes: int | None = None
    max_total_bytes: int | None = None
    order: str = "smallest_first"

    def __post_init__(self) -> None:
        if self.max_work_bytes is not None and (
            isinstance(self.max_work_bytes, bool)
            or not isinstance(self.max_work_bytes, int)
            or self.max_work_bytes < 0
        ):
            raise ValueError("max_work_bytes deve ser um inteiro >= 0 ou None")
        if self.max_total_bytes is not None and (
            isinstance(self.max_total_bytes, bool)
            or not isinstance(self.max_total_bytes, int)
            or self.max_total_bytes < 0
        ):
            raise ValueError("max_total_bytes deve ser um inteiro >= 0 ou None")
        if self.order not in VALID_ORDERS:
            raise ValueError(f"order inválida: {self.order!r} (esperado {VALID_ORDERS})")

    def normalized_languages(self) -> frozenset[str]:
        return frozenset(lang.strip().lower() for lang in self.languages if lang.strip())


def _canonical_sha256(payload: dict) -> str:
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def select_works(
    entries: Iterable[CatalogEntry],
    policy: SyncPolicy,
    *,
    denylist=None,
    content_filter=None,
) -> dict:
    """Seleciona obras compatíveis com ``policy`` e explica cada descarte."""
    accepted_langs = policy.normalized_languages()
    candidates: list[CatalogEntry] = []
    skipped: list[dict[str, str]] = []

    for entry in entries:
        if denylist is not None and denylist.is_denied(entry.work_id):
            skipped.append({"work_id": entry.work_id, "reason": "content_denied"})
            continue
        if content_filter is not None and content_filter.match_reason(
            title=getattr(entry, "title", ""),
            author=getattr(entry, "author", ""),
            tags=getattr(entry, "tags", ()) or (),
            description=getattr(entry, "description", ""),
        ) is not None:
            skipped.append({"work_id": entry.work_id, "reason": "content_filtered"})
            continue
        lang = entry.language.strip().lower()
        if accepted_langs and lang not in accepted_langs:
            skipped.append({"work_id": entry.work_id, "reason": "language"})
            continue
        if (
            policy.max_work_bytes is not None
            and entry.total_size_bytes > policy.max_work_bytes
        ):
            skipped.append({"work_id": entry.work_id, "reason": "max_work_bytes"})
            continue
        candidates.append(entry)

    if policy.order == "smallest_first":
        candidates.sort(key=lambda e: (e.total_size_bytes, e.work_id))
    elif policy.order == "fewest_chapters":
        candidates.sort(key=lambda e: (e.chapter_count, e.total_size_bytes, e.work_id))
    else:
        candidates.sort(key=lambda e: e.work_id)

    selected_ids: list[str] = []
    total_bytes = 0
    for entry in candidates:
        if (
            policy.max_total_bytes is not None
            and total_bytes + entry.total_size_bytes > policy.max_total_bytes
        ):
            skipped.append({"work_id": entry.work_id, "reason": "max_total_bytes"})
            continue
        selected_ids.append(entry.work_id)
        total_bytes += entry.total_size_bytes

    skipped.sort(key=lambda item: (item["work_id"], item["reason"]))
    core = {
        "schema_version": 1,
        "policy": {
            "languages": sorted(accepted_langs),
            "max_work_bytes": policy.max_work_bytes,
            "max_total_bytes": policy.max_total_bytes,
            "order": policy.order,
        },
        "selected_work_ids": selected_ids,
        "selected_count": len(selected_ids),
        "selected_total_bytes": total_bytes,
        "skipped": skipped,
    }
    return {**core, "sha256": _canonical_sha256(core)}
