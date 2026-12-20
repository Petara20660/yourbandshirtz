from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .config import Config
from .errors import BackendError, SafetyError
from .paths import (
    PROJECT_MARKERS,
    SKIP_DIRECTORY_NAMES,
    absolute_path,
    ensure_allowed,
    ensure_separate_trees,
    expand_path,
    is_protected,
    is_within,
)

CONFIRMATION = "VAHVISTA"
PLAN_VERSION = 1
CATEGORY_BY_SUFFIX = {
    ".pdf": "Asiakirjat",
    ".txt": "Asiakirjat",
    ".md": "Asiakirjat",
    ".doc": "Asiakirjat",
    ".docx": "Asiakirjat",
    ".pages": "Asiakirjat",
    ".rtf": "Asiakirjat",
    ".odt": "Asiakirjat",
    ".jpg": "Kuvat",
    ".jpeg": "Kuvat",
    ".png": "Kuvat",
    ".gif": "Kuvat",
    ".webp": "Kuvat",
    ".heic": "Kuvat",
    ".svg": "Kuvat",
    ".tif": "Kuvat",
    ".tiff": "Kuvat",
    ".mp3": "Ääni",
    ".wav": "Ääni",
    ".m4a": "Ääni",
    ".flac": "Ääni",
    ".aac": "Ääni",
    ".ogg": "Ääni",
    ".mp4": "Videot",
    ".mov": "Videot",
    ".mkv": "Videot",
    ".avi": "Videot",
    ".m4v": "Videot",
    ".py": "Koodi",
    ".js": "Koodi",
    ".ts": "Koodi",
    ".tsx": "Koodi",
    ".jsx": "Koodi",
    ".html": "Koodi",
    ".css": "Koodi",
    ".json": "Koodi",
    ".java": "Koodi",
    ".c": "Koodi",
    ".cpp": "Koodi",
    ".h": "Koodi",
    ".swift": "Koodi",
    ".go": "Koodi",
    ".rs": "Koodi",
    ".rb": "Koodi",
    ".php": "Koodi",
    ".sh": "Koodi",
    ".sql": "Koodi",
    ".zip": "Arkistot",
    ".tar": "Arkistot",
    ".gz": "Arkistot",
    ".bz2": "Arkistot",
    ".xz": "Arkistot",
    ".7z": "Arkistot",
    ".rar": "Arkistot",
    ".csv": "Data",
    ".tsv": "Data",
    ".db": "Data",
    ".sqlite": "Data",
    ".sqlite3": "Data",
    ".parquet": "Data",
}
CATEGORIES = {"Asiakirjat", "Kuvat", "Ääni", "Videot", "Koodi", "Arkistot", "Data", "Muut"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class MoveAction:
    action_id: str
    source: Path
    destination: Path
    category: str
    size: int
    sha256: str

    def to_dict(self) -> dict[str, object]:
        return {
            "action_id": self.action_id,
            "source": str(self.source),
            "destination": str(self.destination),
            "category": self.category,
            "size": self.size,
            "sha256": self.sha256,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> MoveAction:
        try:
            return cls(
                action_id=str(data["action_id"]),
                source=absolute_path(str(data["source"])),
                destination=absolute_path(str(data["destination"])),
                category=str(data["category"]),
                size=int(data["size"]),
                sha256=str(data["sha256"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SafetyError("Siirtosuunnitelman tietue on virheellinen.") from error


@dataclass(frozen=True)
class MovePlan:
    plan_id: str
    created_at: str
    source: Path
    destination: Path
    actions: tuple[MoveAction, ...]
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "version": PLAN_VERSION,
            "plan_id": self.plan_id,
            "created_at": self.created_at,
            "source": str(self.source),
            "destination": str(self.destination),
            "actions": [action.to_dict() for action in self.actions],
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> MovePlan:
        try:
            if int(data["version"]) != PLAN_VERSION:
                raise SafetyError("Siirtosuunnitelman versiota ei tueta.")
            return cls(
                plan_id=str(data["plan_id"]),
                created_at=str(data["created_at"]),
                source=absolute_path(str(data["source"])),
                destination=absolute_path(str(data["destination"])),
                actions=tuple(MoveAction.from_dict(item) for item in data["actions"]),
                warnings=tuple(str(item) for item in data.get("warnings", [])),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SafetyError("Siirtosuunnitelman lukeminen epäonnistui.") from error

    def save(self, path: str | os.PathLike[str]) -> Path:
        destination = expand_path(path)
        if destination.exists():
            raise SafetyError(f"Suunnitelmatiedosto on jo olemassa: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return destination

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> MovePlan:
        source = expand_path(path)
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise SafetyError(f"Siirtosuunnitelman lukeminen epäonnistui: {error}") from error
        if not isinstance(data, dict):
            raise SafetyError("Siirtosuunnitelman juuritason on oltava objekti.")
        return cls.from_dict(data)


@dataclass(frozen=True)
class LogRecord:
    operation_id: str
    plan_id: str
    action: MoveAction
    status: str
    timestamp: str

    def to_dict(self) -> dict[str, object]:
        return {
            "operation_id": self.operation_id,
            "plan_id": self.plan_id,
            "action": self.action.to_dict(),
            "status": self.status,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> LogRecord:
        try:
            action_data = data["action"]
            if not isinstance(action_data, dict):
                raise TypeError("action")
            return cls(
                operation_id=str(data["operation_id"]),
                plan_id=str(data["plan_id"]),
                action=MoveAction.from_dict(action_data),
                status=str(data["status"]),
                timestamp=str(data["timestamp"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise SafetyError("Operaatiolokin tietue on virheellinen.") from error


class Organizer:
    def __init__(self, config: Config) -> None:
        self.config = config

    def plan(
        self,
        source_value: str | os.PathLike[str],
        destination_value: str | os.PathLike[str],
        *,
        recursive: bool = False,
    ) -> MovePlan:
        source = ensure_allowed(source_value, self.config, must_exist=True)
        destination = ensure_allowed(destination_value, self.config)
        if source.is_symlink() or not source.is_dir():
            raise SafetyError("Lähteen on oltava oikea hakemisto, ei symbolinen linkki tai tiedosto.")
        if destination.is_symlink():
            raise SafetyError("Kohde ei saa olla symbolinen linkki.")
        if destination.exists() and not destination.is_dir():
            raise SafetyError("Kohteen on oltava hakemisto.")
        ensure_separate_trees(source, destination)
        files, warnings = self._files(source, recursive=recursive)
        actions = []
        reserved: set[Path] = set()
        for path in files:
            category = CATEGORY_BY_SUFFIX.get(path.suffix.lower(), "Muut")
            target = self._available_destination(destination, category, path.name, reserved)
            reserved.add(target)
            actions.append(
                MoveAction(
                    action_id=uuid.uuid4().hex,
                    source=path,
                    destination=target,
                    category=category,
                    size=path.stat().st_size,
                    sha256=sha256_file(path),
                )
            )
        return MovePlan(
            plan_id=uuid.uuid4().hex,
            created_at=utc_now(),
            source=source,
            destination=destination,
            actions=tuple(actions),
            warnings=warnings,
        )

    def _files(self, source: Path, *, recursive: bool) -> tuple[list[Path], tuple[str, ...]]:
        warnings: list[str] = []
        if self._is_project(source):
            return [], (f"Projektikansio ohitettu: {source}",)
        if not recursive:
            files = []
            for candidate in source.iterdir():
                if self._valid_file(candidate):
                    files.append(candidate)
            return sorted(files), tuple(warnings)
        files = []
        for root, directories, filenames in os.walk(source, topdown=True, followlinks=False):
            root_path = expand_path(root)
            if self._is_project(root_path):
                warnings.append(f"Projektikansio ohitettu: {root_path}")
                directories[:] = []
                continue
            kept = []
            for name in directories:
                candidate = root_path / name
                if name in SKIP_DIRECTORY_NAMES or candidate.is_symlink() or is_protected(candidate):
                    continue
                if not any(is_within(candidate, root) for root in self.config.allowed_roots):
                    continue
                kept.append(name)
            directories[:] = kept
            for name in filenames:
                candidate = root_path / name
                if self._valid_file(candidate):
                    files.append(candidate)
        return sorted(files), tuple(warnings)

    def _valid_file(self, candidate: Path) -> bool:
        return (
            candidate.is_file()
            and not candidate.is_symlink()
            and not is_protected(candidate)
            and any(is_within(candidate, root) for root in self.config.allowed_roots)
        )

    @staticmethod
    def _is_project(path: Path) -> bool:
        return any((path / marker).exists() for marker in PROJECT_MARKERS)

    @staticmethod
    def _available_destination(
        destination: Path,
        category: str,
        filename: str,
        reserved: set[Path],
    ) -> Path:
        original = Path(filename)
        counter = 1
        while True:
            suffix = f"-{counter}" if counter > 1 else ""
            candidate = destination / category / f"{original.stem}{suffix}{original.suffix}"
            if candidate not in reserved and not candidate.exists():
                return candidate
            counter += 1

    def apply(self, plan: MovePlan, *, confirmation: str) -> tuple[LogRecord, ...]:
        if confirmation != CONFIRMATION:
            raise SafetyError("Siirtoja ei tehty: vahvistussana on väärin.")
        self._validate_plan(plan)
        if not plan.actions:
            raise SafetyError("Suunnitelmassa ei ole siirrettäviä tiedostoja.")
        self._preflight(plan.actions)
        self._prepare_log()
        operation_id = uuid.uuid4().hex
        records = []
        for action in plan.actions:
            try:
                action.destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(action.source), str(action.destination))
            except OSError as error:
                status = "applied" if action.destination.exists() and not action.source.exists() else "error"
                self._append_log(
                    LogRecord(operation_id, plan.plan_id, action, status, utc_now())
                )
                raise BackendError(f"Tiedoston siirto epäonnistui: {action.source}: {error}") from error
            record = LogRecord(operation_id, plan.plan_id, action, "applied", utc_now())
            self._append_log(record)
            records.append(record)
        return tuple(records)

    def _validate_plan(self, plan: MovePlan) -> None:
        source = ensure_allowed(plan.source, self.config, must_exist=True)
        destination = ensure_allowed(plan.destination, self.config)
        ensure_separate_trees(source, destination)
        if source != plan.source or destination != plan.destination:
            raise SafetyError("Siirtosuunnitelman polut eivät ole normalisoituja.")
        action_ids = set()
        for action in plan.actions:
            if action.action_id in action_ids:
                raise SafetyError("Siirtosuunnitelmassa on päällekkäisiä tunnisteita.")
            action_ids.add(action.action_id)
            if action.category not in CATEGORIES:
                raise SafetyError("Siirtosuunnitelmassa on tuntematon kategoria.")
            if not is_within(action.source, source) or not is_within(action.destination, destination):
                raise SafetyError("Siirtosuunnitelma sisältää sallittujen puiden ulkopuolisen polun.")
            if action.destination.parent.parent != destination or action.destination.parent.name != action.category:
                raise SafetyError("Siirtosuunnitelman kohdepolku on virheellinen.")

    def _preflight(self, actions: Iterable[MoveAction]) -> None:
        destinations = set()
        for action in actions:
            ensure_allowed(action.source, self.config, must_exist=True)
            ensure_allowed(action.destination, self.config)
            if action.source.is_symlink() or not action.source.is_file():
                raise SafetyError(f"Lähdetiedosto on muuttunut tai se on symbolinen linkki: {action.source}")
            if action.destination.exists() or action.destination in destinations:
                raise SafetyError(f"Kohdetiedosto on jo olemassa: {action.destination}")
            destinations.add(action.destination)
            if action.source.stat().st_size != action.size or sha256_file(action.source) != action.sha256:
                raise SafetyError(f"Lähdetiedosto on muuttunut suunnitelman laatimisen jälkeen: {action.source}")

    def _log_path(self, *, must_exist: bool = False) -> Path:
        return ensure_allowed(self.config.log_path, self.config, must_exist=must_exist)

    def _prepare_log(self) -> None:
        path = self._log_path()
        if is_protected(path):
            raise SafetyError("Operaatioloki ei voi olla suojatussa sijainnissa.")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8"):
                pass
        except OSError as error:
            raise BackendError(f"Operaatiolokiin ei voi kirjoittaa: {error}") from error

    def _append_log(self, record: LogRecord) -> None:
        self._prepare_log()
        path = self._log_path()
        try:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as error:
            raise BackendError(f"Operaatiolokin kirjoittaminen epäonnistui: {error}") from error

    def pending_rollback(self, operation_id: str) -> tuple[LogRecord, ...]:
        path = self._log_path(must_exist=True)
        latest: dict[str, LogRecord] = {}
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            raise SafetyError(f"Operaatiolokin lukeminen epäonnistui: {error}") from error
        for line_number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                if not isinstance(data, dict):
                    raise TypeError("record")
                record = LogRecord.from_dict(data)
            except (json.JSONDecodeError, TypeError, SafetyError) as error:
                raise SafetyError(f"Operaatiolokin rivi {line_number} on virheellinen.") from error
            if record.operation_id == operation_id and record.status in {"applied", "rolled_back"}:
                latest[record.action.action_id] = record
        return tuple(record for record in latest.values() if record.status == "applied")

    def rollback(
        self,
        records: tuple[LogRecord, ...],
        *,
        confirmation: str,
    ) -> tuple[LogRecord, ...]:
        if confirmation != CONFIRMATION:
            raise SafetyError("Palautusta ei tehty: vahvistussana on väärin.")
        if not records:
            raise SafetyError("Operaatiossa ei ole palautettavia siirtoja.")
        if any(record.status != "applied" for record in records):
            raise SafetyError("Vain toteutettuja siirtoja voidaan palauttaa.")
        operation_ids = {record.operation_id for record in records}
        if len(operation_ids) != 1:
            raise SafetyError("Palautuksen on kuuluttava yhteen operaatioon.")
        sources = set()
        for record in records:
            action = record.action
            ensure_allowed(action.source, self.config)
            ensure_allowed(action.destination, self.config, must_exist=True)
            if action.source.exists() or action.source in sources:
                raise SafetyError(f"Alkuperäinen kohde on jo olemassa: {action.source}")
            sources.add(action.source)
            if action.destination.is_symlink() or not action.destination.is_file():
                raise SafetyError(f"Palautettava tiedosto puuttuu: {action.destination}")
            if sha256_file(action.destination) != action.sha256:
                raise SafetyError(f"Palautettava tiedosto on muuttunut: {action.destination}")
        completed = []
        for record in records:
            action = record.action
            try:
                action.source.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(action.destination), str(action.source))
            except OSError as error:
                raise BackendError(f"Tiedoston palautus epäonnistui: {action.destination}: {error}") from error
            completed_record = LogRecord(
                record.operation_id,
                record.plan_id,
                action,
                "rolled_back",
                utc_now(),
            )
            self._append_log(completed_record)
            completed.append(completed_record)
        return tuple(completed)


def format_action(action: MoveAction) -> str:
    return f"[{action.category}] {action.source} -> {action.destination}"
