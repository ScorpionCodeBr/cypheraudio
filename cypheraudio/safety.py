"""Controles locais de antispam e proteção contra conteúdo indesejado/ilegal no VOX."""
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
HOUR_SECONDS, DAY_SECONDS = 3600.0, 86400.0
ADMISSION_FILE, ADMISSION_FORMAT = "admission.json", "cypheraudio-admission/1"
CONTENT_DENYLIST_FILE, CONTENT_DENYLIST_FORMAT = "content_denylist.json", "cypheraudio-content-denylist/1"
CONTENT_FILTER_FILE, CONTENT_FILTER_FORMAT = "content_filter.json", "cypheraudio-content-filter/1"
MAX_TRACKED_SOURCES, MAX_DENYLIST_ENTRIES, MAX_FILTER_ENTRIES = 10_000, 100_000, 512
MAX_FILTER_TERM_LENGTH, MAX_REASON_NOTE_LENGTH, MAX_STATE_BYTES = 120, 240, 16 * 1024 * 1024
VALID_DENY_REASONS = frozenset({"illegal", "csam", "malware", "spam", "unwanted", "custom"})


class SafetyError(ValueError):
    """Erro lançado quando um arquivo ou pacote de segurança é inválido."""


def _fold_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).lower().split())


def _is_valid_work_id(work_id: str) -> bool:
    return bool(isinstance(work_id, str) and _HEX64.match(work_id))


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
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
        if path.stat().st_size > MAX_STATE_BYTES:
            raise SafetyError(f"{label} excede limite")
        data = json.loads(path.read_text(encoding="utf-8"))
    except SafetyError:
        raise
    except (OSError, ValueError, UnicodeDecodeError) as err:
        raise SafetyError(f"{label} ilegível em {path}: {err}") from err
    if not isinstance(data, dict):
        raise SafetyError(f"{label} em {path} deve ser um objeto JSON")
    return data


@dataclass(frozen=True)
class AdmissionPolicy:
    """Cotas antispam por fonte/curador e orçamento diário de novas fontes."""

    max_works_per_source_per_hour: int = 1000
    max_works_per_source_per_day: int = 5000
    max_new_sources_per_day: int = 100
    exempt_sources: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        for attr in ("max_works_per_source_per_hour", "max_works_per_source_per_day", "max_new_sources_per_day"):
            val = getattr(self, attr)
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                raise ValueError(f"{attr} deve ser inteiro >= 0")
        object.__setattr__(self, "exempt_sources", frozenset(str(k).strip().lower() for k in (self.exempt_sources or ()) if str(k).strip()))


class AdmissionLedger:
    """Controle antispam persistente por janela deslizante.

    Persistência coalescida (ciclo 105): gravar o livro inteiro com
    fsync a cada obra admitida custava ~39 ms por obra nesta VM — um
    catálogo novo de 750 obras pagava ~29 s só de fsync, e o custo
    cresce com o tamanho do livro. As decisões de admissão vivem na
    memória e não mudam; o disco é gravado no máximo a cada
    ``SAVE_INTERVAL_SECONDS`` ou ``SAVE_EVERY_EVENTS`` eventos, e
    ``flush()`` força a gravação. Limite honesto: uma queda de energia
    pode perder as admissões da última janela ainda não gravada —
    cota antispam é dissuasão, não contabilidade.
    """

    SAVE_INTERVAL_SECONDS = 2.0
    SAVE_EVERY_EVENTS = 64

    def __init__(self, policy: AdmissionPolicy | None = None, path: Path | None = None, clock=time.time) -> None:
        self.policy = policy or AdmissionPolicy()
        self.path = (Path(path) / ADMISSION_FILE) if path is not None else None
        self._clock = clock
        self._lock = threading.Lock()
        self._events: dict[str, collections.deque[float]] = {}
        self._new_sources: collections.deque[float] = collections.deque()
        self.refused_total = self.refused_quota = self.refused_new_source = 0
        self._dirty = False
        self._unsaved_events = 0
        self._last_save_at = float(self._clock())
        if self.path is not None and os.path.lexists(self.path):
            self._load()

    def _prune_locked(self, now: float) -> None:
        cutoff = now - DAY_SECONDS
        while self._new_sources and self._new_sources[0] <= cutoff:
            self._new_sources.popleft()
        for src in list(self._events):
            dq = self._events[src]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                del self._events[src]

    def _load(self) -> None:
        try:
            data = _read_bounded_json(self.path, "admission ledger")
            if data.get("format") != ADMISSION_FORMAT:
                return
            cutoff = float(self._clock()) - DAY_SECONDS
            for ts in (data.get("new_sources") or [])[-MAX_TRACKED_SOURCES:]:
                if isinstance(ts, (int, float)) and ts > cutoff:
                    self._new_sources.append(float(ts))
            for src, times in list((data.get("events") or {}).items())[:MAX_TRACKED_SOURCES]:
                if isinstance(src, str) and isinstance(times, list):
                    kept = [float(t) for t in times[-10_000:] if isinstance(t, (int, float)) and t > cutoff]
                    if kept:
                        self._events[src.strip().lower()] = collections.deque(kept)
        except SafetyError:
            self._events.clear()
            self._new_sources.clear()

    def _save_locked(self) -> None:
        if self.path is None:
            self._dirty = False
            self._unsaved_events = 0
            return
        try:
            _atomic_write_json(self.path, {"format": ADMISSION_FORMAT, "new_sources": list(self._new_sources), "events": {k: list(dq) for k, dq in self._events.items()}})
            self._dirty = False
            self._unsaved_events = 0
            self._last_save_at = float(self._clock())
        except OSError:
            pass

    def _save_coalesced_locked(self, now: float) -> None:
        """Marca o livro sujo e grava só ao fim da janela/lote."""
        self._dirty = True
        self._unsaved_events += 1
        if (self._unsaved_events >= self.SAVE_EVERY_EVENTS
                or now - self._last_save_at >= self.SAVE_INTERVAL_SECONDS):
            self._save_locked()

    def flush(self) -> None:
        """Grava agora qualquer admissão ainda só na memória."""
        with self._lock:
            if self._dirty:
                self._save_locked()

    def admit(self, source_key: str, *, extra_exempt: frozenset[str] = frozenset()) -> tuple[bool, str]:
        key = (source_key or "").strip().lower()
        if not key:
            return False, "invalid_source"
        if key in self.policy.exempt_sources or key in extra_exempt:
            return True, "exempt"
        now = float(self._clock())
        with self._lock:
            self._prune_locked(now)
            dq = self._events.get(key)
            if dq is None:
                if len(self._events) >= MAX_TRACKED_SOURCES:
                    self.refused_total += 1
                    self.refused_new_source += 1
                    return False, "tracked_cap"
                if self.policy.max_new_sources_per_day > 0 and len(self._new_sources) >= self.policy.max_new_sources_per_day:
                    self.refused_total += 1
                    self.refused_new_source += 1
                    return False, "new_source_budget"
                dq = collections.deque()
                self._events[key] = dq
                self._new_sources.append(now)
            else:
                if self.policy.max_works_per_source_per_day > 0 and len(dq) >= self.policy.max_works_per_source_per_day:
                    self.refused_total += 1
                    self.refused_quota += 1
                    return False, "daily_quota"
                if self.policy.max_works_per_source_per_hour > 0 and sum(1 for ts in dq if ts > now - HOUR_SECONDS) >= self.policy.max_works_per_source_per_hour:
                    self.refused_total += 1
                    self.refused_quota += 1
                    return False, "hourly_quota"
            dq.append(now)
            self._save_coalesced_locked(now)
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
        if data.get("format") != CONTENT_DENYLIST_FORMAT or not isinstance(data.get("entries"), dict):
            raise SafetyError(f"denylist inválida em {self.path}")
        entries = data["entries"]
        if len(entries) > MAX_DENYLIST_ENTRIES:
            raise SafetyError("denylist excede o limite")
        loaded: dict[str, dict] = {}
        for wid, meta in entries.items():
            if not _is_valid_work_id(wid) or not isinstance(meta, dict):
                raise SafetyError(f"entrada inválida: {wid!r}")
            reason = str(meta.get("reason", "illegal")).strip().lower()
            if reason not in VALID_DENY_REASONS:
                raise SafetyError(f"motivo inválido: {reason!r}")
            loaded[wid] = {"reason": reason, "note": str(meta.get("note", ""))[:MAX_REASON_NOTE_LENGTH], "added_at": int(meta.get("added_at", 0))}
        self._entries = loaded

    def _save_locked(self) -> None:
        if self.path is not None:
            _atomic_write_json(self.path, {"format": CONTENT_DENYLIST_FORMAT, "entries": self._entries})

    def is_denied(self, work_id: str) -> bool:
        with self._lock:
            return work_id in self._entries

    def reason_for(self, work_id: str) -> str | None:
        with self._lock:
            entry = self._entries.get(work_id)
            return entry["reason"] if entry else None

    def deny(self, work_id: str, reason: str = "illegal", note: str = "") -> bool:
        if not _is_valid_work_id(work_id):
            raise SafetyError(f"work_id inválido: {work_id!r}")
        clean = (reason or "illegal").strip().lower()
        if clean not in VALID_DENY_REASONS:
            raise SafetyError(f"motivo inválido: {reason!r}")
        with self._lock:
            if work_id not in self._entries and len(self._entries) >= MAX_DENYLIST_ENTRIES:
                raise SafetyError("denylist cheia")
            already = work_id in self._entries
            self._entries[work_id] = {"reason": clean, "note": (note or "").strip()[:MAX_REASON_NOTE_LENGTH], "added_at": int(time.time())}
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
            return frozenset(self._entries)

    def export_bundle(self) -> dict:
        with self._lock:
            return {"format": CONTENT_DENYLIST_FORMAT, "entries": {w: dict(m) for w, m in sorted(self._entries.items())}}

    def import_bundle(self, bundle: dict) -> int:
        if not isinstance(bundle, dict) or bundle.get("format") != CONTENT_DENYLIST_FORMAT or not isinstance(bundle.get("entries"), dict):
            raise SafetyError("pacote denylist inválido")
        entries = bundle["entries"]
        if len(entries) > MAX_DENYLIST_ENTRIES:
            raise SafetyError("pacote excede o limite")
        added = 0
        with self._lock:
            for wid, meta in entries.items():
                if not _is_valid_work_id(wid) or not isinstance(meta, dict):
                    raise SafetyError(f"work_id inválido no pacote: {wid!r}")
                reason = str(meta.get("reason", "illegal")).strip().lower()
                if reason not in VALID_DENY_REASONS:
                    raise SafetyError(f"motivo inválido no pacote: {reason!r}")
                if wid in self._entries:
                    continue
                if len(self._entries) >= MAX_DENYLIST_ENTRIES:
                    raise SafetyError("denylist cheia")
                self._entries[wid] = {"reason": reason, "note": str(meta.get("note", ""))[:MAX_REASON_NOTE_LENGTH], "added_at": int(meta.get("added_at", int(time.time())))}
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
                if folded:
                    if len(folded) > MAX_FILTER_TERM_LENGTH:
                        raise SafetyError(f"entrada em {attr} longa demais")
                    cleaned.add(folded)
            object.__setattr__(self, attr, frozenset(cleaned))

    @property
    def is_empty(self) -> bool:
        return not self.blocked_tags and not self.blocked_terms

    def match_reason(self, *, title: str = "", author: str = "", tags: tuple[str, ...] | list[str] = (), description: str = "") -> str | None:
        if self.is_empty:
            return None
        for tag in (tags or ()):
            folded = _fold_text(str(tag))
            if folded in self.blocked_tags:
                return f"tag:{folded}"
        if self.blocked_terms:
            hay = " ".join(_fold_text(p) for p in (title, author, description, " ".join(str(t) for t in (tags or ()))) if p)
            for term in sorted(self.blocked_terms):
                if term in hay:
                    return f"term:{term}"
        return None

    def to_dict(self) -> dict:
        return {"format": CONTENT_FILTER_FORMAT, "blocked_tags": sorted(self.blocked_tags), "blocked_terms": sorted(self.blocked_terms)}

    @classmethod
    def from_dict(cls, data: dict) -> "ContentFilter":
        if not isinstance(data, dict) or data.get("format") != CONTENT_FILTER_FORMAT:
            raise SafetyError("formato de filtro inválido")
        return cls(blocked_tags=frozenset(data.get("blocked_tags") or ()), blocked_terms=frozenset(data.get("blocked_terms") or ()))

    def save(self, directory: Path) -> None:
        _atomic_write_json(Path(directory) / CONTENT_FILTER_FILE, self.to_dict())

    @classmethod
    def load(cls, directory: Path) -> "ContentFilter":
        path = Path(directory) / CONTENT_FILTER_FILE
        return cls() if not os.path.lexists(path) else cls.from_dict(_read_bounded_json(path, "content filter"))
