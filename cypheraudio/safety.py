"""Controles locais de antispam e proteção contra conteúdo indesejado ou ilegal no VOX (CypherAudio).

Fornece duas camadas locais controladas pelo operador (sem servidor central
e sem botão de censura global):

1. **Cota antispam persistente** (:class:`AdmissionPolicy`,
   :class:`AdmissionLedger`):
   - Limite deslizante por curador/fonte por hora e por dia, baseado
     estritamente no relógio local de recebimento (nunca no timestamp
     declarado pelo remetente).
   - Orçamento diário de novas identidades (proteção contra enxame Sybil).
   - Fontes isentas (ex.: chave local ou curadores seguidos).

2. **Defesa contra conteúdo indesejado ou ilegal** (:class:`ContentDenylist`,
   :class:`ContentFilter`):
   - Lista de bloqueio persistente por hash ``work_id`` (SHA-256 hex de 64
     caracteres) com motivo (``illegal``, ``csam``, ``malware``, ``spam``,
     ``unwanted``, ``custom``), **fail-closed** em caso de arquivo corrompido.
   - Exportação/importação de pacotes JSON canônicos de hashes bloqueados
     para troca voluntária entre operadores.
   - Filtro local de metadados (:class:`ContentFilter`) por termos e tags
     normalizados (sem acentos, case-insensitive).
"""

from __future__ import annotations

import collections
import json
import os
import re
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

_HEX64 = re.compile(r"^[0-9a-f]{64}$")

HOUR_SECONDS = 3600.0
DAY_SECONDS = 86400.0

ADMISSION_FILE = "admission.json"
ADMISSION_FORMAT = "cypheraudio-admission/1"
CONTENT_DENYLIST_FILE = "content_denylist.json"
CONTENT_DENYLIST_FORMAT = "cypheraudio-content-denylist/1"
CONTENT_FILTER_FILE = "content_filter.json"
CONTENT_FILTER_FORMAT = "cypheraudio-content-filter/1"

MAX_TRACKED_SOURCES = 10_000
MAX_DENYLIST_ENTRIES = 100_000
MAX_FILTER_ENTRIES = 512
MAX_FILTER_TERM_LENGTH = 120
MAX_REASON_NOTE_LENGTH = 240
MAX_STATE_BYTES = 16 * 1024 * 1024

VALID_DENY_REASONS = frozenset({
    "illegal", "csam", "malware", "spam", "unwanted", "custom",
})


class SafetyError(ValueError):
    """Erro lançado quando um arquivo ou pacote de segurança é inválido."""


def _fold_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.lower().split())


def _is_valid_work_id(work_id: str) -> bool:
    return bool(isinstance(work_id, str) and _HEX64.match(work_id))


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        try:
            os.write(fd, raw)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _read_bounded_json(path: Path, label: str) -> dict:
    try:
        if path.is_symlink():
            raise SafetyError(f"{label} não pode ser symlink: {path}")
        size = path.stat().st_size
        if size > MAX_STATE_BYTES:
            raise SafetyError(f"{label} excede limite ({size} bytes)")
        data = json.loads(path.read_text(encoding="utf-8"))
    except SafetyError:
        raise
    except (OSError, ValueError, UnicodeDecodeError) as error:
        raise SafetyError(f"{label} ilegível em {path}: {error}") from error
    if not isinstance(data, dict):
        raise SafetyError(f"{label} em {path} deve ser um objeto JSON")
    return data


@dataclass(frozen=True)
class AdmissionPolicy:
    """Cotas antispam por fonte/curador e orçamento diário de novas fontes."""

    max_works_per_source_per_hour: int = 200
    max_works_per_source_per_day: int = 1000
    max_new_sources_per_day: int = 100
    exempt_sources: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        for attr in ("max_works_per_source_per_hour",
                     "max_works_per_source_per_day",
                     "max_new_sources_per_day"):
            val = getattr(self, attr)
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                raise ValueError(f"{attr} deve ser inteiro >= 0")
        cleaned = frozenset(
            str(k).strip().lower() for k in (self.exempt_sources or ())
            if str(k).strip())
        object.__setattr__(self, "exempt_sources", cleaned)


class AdmissionLedger:
    """Controle antispam persistente por janela deslizante."""

    def __init__(self, policy: AdmissionPolicy | None = None,
                 path: Path | None = None,
                 clock=time.time) -> None:
        self.policy = policy or AdmissionPolicy()
        self.path = (Path(path) / ADMISSION_FILE) if path is not None else None
        self._clock = clock
        self._lock = threading.Lock()
        self._events: dict[str, collections.deque[float]] = {}
        self._new_sources: collections.deque[float] = collections.deque()
        self.refused_total: int = 0
        self.refused_quota: int = 0
        self.refused_new_source: int = 0
        if self.path is not None and os.path.lexists(self.path):
            self._load()

    def _prune_locked(self, now: float) -> None:
        cutoff = now - DAY_SECONDS
        while self._new_sources and self._new_sources[0] <= cutoff:
            self._new_sources.popleft()
        empty = []
        for source, dq in self._events.items():
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                empty.append(source)
        for source in empty:
            del self._events[source]

    def _load(self) -> None:
        try:
            data = _read_bounded_json(self.path, "admission ledger")
            if data.get("format") != ADMISSION_FORMAT:
                return
            now = float(self._clock())
            cutoff = now - DAY_SECONDS
            raw_new = data.get("new_sources", [])
            if isinstance(raw_new, list):
                for ts in raw_new[-MAX_TRACKED_SOURCES:]:
                    if isinstance(ts, (int, float)) and ts > cutoff:
                        self._new_sources.append(float(ts))
            raw_events = data.get("events", {})
            if isinstance(raw_events, dict):
                for src, times in list(raw_events.items())[:MAX_TRACKED_SOURCES]:
                    if not isinstance(src, str) or not isinstance(times, list):
                        continue
                    kept = [float(t) for t in times[-10_000:]
                            if isinstance(t, (int, float)) and t > cutoff]
                    if kept:
                        self._events[src.strip().lower()] = collections.deque(kept)
        except SafetyError:
            self._events.clear()
            self._new_sources.clear()

    def _save_locked(self) -> None:
        if self.path is None:
            return
        try:
            _atomic_write_json(self.path, {
                "format": ADMISSION_FORMAT,
                "new_sources": list(self._new_sources),
                "events": {k: list(dq) for k, dq in self._events.items()},
            })
        except OSError:
            pass

    def admit(self, source_key: str, *,
              extra_exempt: frozenset[str] = frozenset()) -> tuple[bool, str]:
        key = (source_key or "").strip().lower()
        if not key:
            return False, "invalid_source"
        if key in self.policy.exempt_sources or key in extra_exempt:
            return True, "exempt"
        now = float(self._clock())
        with self._lock:
            self._prune_locked(now)
            dq = self._events.get(key)
            is_new = dq is None
            if is_new:
                if len(self._events) >= MAX_TRACKED_SOURCES:
                    self.refused_total += 1
                    self.refused_new_source += 1
                    return False, "tracked_cap"
                if (self.policy.max_new_sources_per_day > 0
                        and len(self._new_sources)
                        >= self.policy.max_new_sources_per_day):
                    self.refused_total += 1
                    self.refused_new_source += 1
                    return False, "new_source_budget"
            else:
                if (self.policy.max_works_per_source_per_day > 0
                        and len(dq)
                        >= self.policy.max_works_per_source_per_day):
                    self.refused_total += 1
                    self.refused_quota += 1
                    return False, "daily_quota"
                if self.policy.max_works_per_source_per_hour > 0:
                    hour_cutoff = now - HOUR_SECONDS
                    in_hour = sum(1 for ts in dq if ts > hour_cutoff)
                    if in_hour >= self.policy.max_works_per_source_per_hour:
                        self.refused_total += 1
                        self.refused_quota += 1
                        return False, "hourly_quota"
            if is_new:
                dq = collections.deque()
                self._events[key] = dq
                self._new_sources.append(now)
            dq.append(now)
            self._save_locked()
            return True, "ok"


class ContentDenylist:
    """Lista fail-closed de hashes SHA-256 (``work_id``) banidos localmente."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = (Path(path) / CONTENT_DENYLIST_FILE) if path is not None else None
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}
        if self.path is not None and os.path.lexists(self.path):
            self._load()

    def _load(self) -> None:
        data = _read_bounded_json(self.path, "content denylist")
        if data.get("format") != CONTENT_DENYLIST_FORMAT:
            raise SafetyError(f"formato inválido em {self.path}")
        entries = data.get("entries")
        if not isinstance(entries, dict):
            raise SafetyError(f"entries inválidas em {self.path}")
        if len(entries) > MAX_DENYLIST_ENTRIES:
            raise SafetyError("denylist excede o limite de entradas")
        loaded: dict[str, dict] = {}
        for work_id, meta in entries.items():
            if not _is_valid_work_id(work_id) or not isinstance(meta, dict):
                raise SafetyError(f"entrada inválida: {work_id!r}")
            reason = str(meta.get("reason", "illegal")).strip().lower()
            if reason not in VALID_DENY_REASONS:
                raise SafetyError(f"motivo inválido: {reason!r}")
            loaded[work_id] = {
                "reason": reason,
                "note": str(meta.get("note", ""))[:MAX_REASON_NOTE_LENGTH],
                "added_at": int(meta.get("added_at", 0)),
            }
        self._entries = loaded

    def _save_locked(self) -> None:
        if self.path is None:
            return
        _atomic_write_json(self.path, {
            "format": CONTENT_DENYLIST_FORMAT,
            "entries": self._entries,
        })

    def is_denied(self, work_id: str) -> bool:
        with self._lock:
            return work_id in self._entries

    def reason_for(self, work_id: str) -> str | None:
        with self._lock:
            entry = self._entries.get(work_id)
            return entry["reason"] if entry else None

    def deny(self, work_id: str, reason: str = "illegal",
             note: str = "") -> bool:
        if not _is_valid_work_id(work_id):
            raise SafetyError(f"work_id inválido: {work_id!r}")
        clean_reason = (reason or "illegal").strip().lower()
        if clean_reason not in VALID_DENY_REASONS:
            raise SafetyError(f"motivo inválido: {reason!r}")
        clean_note = (note or "").strip()[:MAX_REASON_NOTE_LENGTH]
        with self._lock:
            if (work_id not in self._entries
                    and len(self._entries) >= MAX_DENYLIST_ENTRIES):
                raise SafetyError("denylist cheia")
            already = work_id in self._entries
            self._entries[work_id] = {
                "reason": clean_reason,
                "note": clean_note,
                "added_at": int(time.time()),
            }
            self._save_locked()
            return not already

    def allow(self, work_id: str) -> bool:
        with self._lock:
            removed = self._entries.pop(work_id, None) is not None
            if removed:
                self._save_locked()
            return removed

    def all_ids(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._entries.keys())

    def export_bundle(self) -> dict:
        with self._lock:
            return {
                "format": CONTENT_DENYLIST_FORMAT,
                "entries": {
                    wid: dict(meta)
                    for wid, meta in sorted(self._entries.items())
                },
            }

    def import_bundle(self, bundle: dict) -> int:
        if not isinstance(bundle, dict) or \
                bundle.get("format") != CONTENT_DENYLIST_FORMAT:
            raise SafetyError("formato de pacote denylist inválido")
        entries = bundle.get("entries")
        if not isinstance(entries, dict):
            raise SafetyError("entries do pacote devem ser um objeto JSON")
        if len(entries) > MAX_DENYLIST_ENTRIES:
            raise SafetyError("pacote excede o limite de entradas")
        added = 0
        with self._lock:
            for work_id, meta in entries.items():
                if not _is_valid_work_id(work_id) or not isinstance(meta, dict):
                    raise SafetyError(f"work_id inválido no pacote: {work_id!r}")
                reason = str(meta.get("reason", "illegal")).strip().lower()
                if reason not in VALID_DENY_REASONS:
                    raise SafetyError(f"motivo inválido no pacote: {reason!r}")
                if work_id in self._entries:
                    continue
                if len(self._entries) >= MAX_DENYLIST_ENTRIES:
                    raise SafetyError("denylist cheia")
                self._entries[work_id] = {
                    "reason": reason,
                    "note": str(meta.get("note", ""))[:MAX_REASON_NOTE_LENGTH],
                    "added_at": int(meta.get("added_at", int(time.time()))),
                }
                added += 1
            if added:
                self._save_locked()
        return added


@dataclass(frozen=True)
class ContentFilter:
    """Filtro local para recusar metadados com tags ou termos indesejados."""

    blocked_tags: frozenset[str] = field(default_factory=frozenset)
    blocked_terms: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        for attr in ("blocked_tags", "blocked_terms"):
            raw = getattr(self, attr) or ()
            if len(raw) > MAX_FILTER_ENTRIES:
                raise SafetyError(f"{attr} excede {MAX_FILTER_ENTRIES} entradas")
            cleaned = set()
            for item in raw:
                if not isinstance(item, str):
                    raise SafetyError(f"{attr} deve conter strings")
                folded = _fold_text(item)
                if not folded:
                    continue
                if len(folded) > MAX_FILTER_TERM_LENGTH:
                    raise SafetyError(f"entrada em {attr} longa demais")
                cleaned.add(folded)
            object.__setattr__(self, attr, frozenset(cleaned))

    @property
    def is_empty(self) -> bool:
        return not self.blocked_tags and not self.blocked_terms

    def match_reason(self, *, title: str = "", author: str = "",
                     tags: tuple[str, ...] | list[str] = (),
                     description: str = "") -> str | None:
        if self.is_empty:
            return None
        if self.blocked_tags and tags:
            for tag in tags:
                folded = _fold_text(str(tag))
                if folded in self.blocked_tags:
                    return f"tag:{folded}"
        if self.blocked_terms:
            haystack = " ".join(
                _fold_text(part)
                for part in (title, author, description,
                             " ".join(str(t) for t in (tags or ())))
                if part)
            for term in sorted(self.blocked_terms):
                if term in haystack:
                    return f"term:{term}"
        return None

    def to_dict(self) -> dict:
        return {
            "format": CONTENT_FILTER_FORMAT,
            "blocked_tags": sorted(self.blocked_tags),
            "blocked_terms": sorted(self.blocked_terms),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ContentFilter":
        if not isinstance(data, dict) or \
                data.get("format") != CONTENT_FILTER_FORMAT:
            raise SafetyError("formato de filtro inválido")
        return cls(
            blocked_tags=frozenset(data.get("blocked_tags") or ()),
            blocked_terms=frozenset(data.get("blocked_terms") or ()),
        )

    def save(self, directory: Path) -> None:
        _atomic_write_json(Path(directory) / CONTENT_FILTER_FILE,
                           self.to_dict())

    @classmethod
    def load(cls, directory: Path) -> "ContentFilter":
        path = Path(directory) / CONTENT_FILTER_FILE
        if not os.path.lexists(path):
            return cls()
        return cls.from_dict(_read_bounded_json(path, "content filter"))
