"""Local persistent dictation history store with automatic retention pruning and search."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

from voicetype.config import HISTORY_PATH


@dataclass
class HistoryEntry:
    id: str
    timestamp: float
    text: str
    language: str = ""
    app_name: str = ""


class DictationHistoryStore:
    """Stores recent dictations in local JSON (never logged) with retention pruning & search."""

    MAX_ENTRIES = 1000

    def __init__(self, path: Path = HISTORY_PATH, retention_days: int = 7) -> None:
        self._path = Path(path)
        self._retention_days = int(retention_days)
        self._entries: List[HistoryEntry] = []
        self.load()

    @property
    def retention_days(self) -> int:
        return self._retention_days

    def set_retention_days(self, days: int) -> None:
        self._retention_days = int(days)
        if self._retention_days == 0:
            self.clear()
        else:
            if self._prune():
                self.save()

    def load(self) -> None:
        if not self._path.is_file():
            self._entries = []
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            items = raw if isinstance(raw, list) else []
            loaded: List[HistoryEntry] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                txt = str(item.get("text") or "").strip()
                if not txt:
                    continue
                loaded.append(
                    HistoryEntry(
                        id=str(item.get("id") or uuid.uuid4().hex[:12]),
                        timestamp=float(item.get("timestamp") or 0.0),
                        text=txt,
                        language=str(item.get("language") or ""),
                        app_name=str(item.get("app_name") or ""),
                    )
                )
            loaded.sort(key=lambda e: e.timestamp, reverse=True)
            self._entries = loaded[: self.MAX_ENTRIES]
            if self._prune():
                self.save()
        except Exception:
            self._entries = []

    def _prune(self) -> bool:
        if self._retention_days < 0:
            return False
        if self._retention_days == 0:
            changed = bool(self._entries)
            self._entries = []
            return changed
        cutoff = time.time() - (self._retention_days * 86400.0)
        before = len(self._entries)
        self._entries = [e for e in self._entries if e.timestamp >= cutoff]
        return len(self._entries) != before

    def save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            payload = [asdict(e) for e in self._entries[: self.MAX_ENTRIES]]
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self._path)
        except Exception:
            pass

    def add(self, text: str, *, language: str = "", app_name: str = "") -> Optional[HistoryEntry]:
        clean = (text or "").strip()
        if not clean:
            return None
        entry = HistoryEntry(
            id=uuid.uuid4().hex[:12],
            timestamp=time.time(),
            text=clean,
            language=(language or "").strip(),
            app_name=(app_name or "").strip(),
        )
        if self._retention_days == 0:
            # History storage disabled, but still return transient entry for "paste last"
            return entry
        self._prune()
        self._entries.insert(0, entry)
        self._entries = self._entries[: self.MAX_ENTRIES]
        self.save()
        return entry

    def entries(self) -> List[HistoryEntry]:
        self._prune()
        return list(self._entries)

    def recent_texts(self, limit: int = 12) -> List[str]:
        seen: set[str] = set()
        out: List[str] = []
        for e in self.entries():
            if e.text not in seen:
                seen.add(e.text)
                out.append(e.text)
                if len(out) >= limit:
                    break
        return out

    def search(self, query: str) -> List[HistoryEntry]:
        q = (query or "").strip().lower()
        items = self.entries()
        if not q:
            return items
        return [
            e
            for e in items
            if q in e.text.lower() or q in e.app_name.lower() or q in e.language.lower()
        ]

    def delete(self, entry_id: str) -> bool:
        before = len(self._entries)
        self._entries = [e for e in self._entries if e.id != entry_id]
        if len(self._entries) != before:
            self.save()
            return True
        return False

    def clear(self) -> None:
        self._entries = []
        try:
            if self._path.is_file():
                self._path.unlink()
        except OSError:
            pass
