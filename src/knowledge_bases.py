from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import RLock


@dataclass(frozen=True)
class KnowledgeBase:
    id: str
    name: str
    built_in: bool = False


class KnowledgeBaseRegistry:
    BUILT_IN_ID = "fastapi"
    BUILT_IN_NAME = "FastAPI Documentation"
    ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

        self.registry_path = self.root / "registry.json"
        self._lock = RLock()
        self._kb_locks: dict[str, RLock] = {}

        self._initialize()

    def _initialize(self) -> None:
        with self._lock:
            if not self.registry_path.exists():
                self._write(
                    [
                        asdict(
                            KnowledgeBase(
                                id=self.BUILT_IN_ID,
                                name=self.BUILT_IN_NAME,
                                built_in=True,
                            )
                        )
                    ]
                )
                return

            records = self._read()

            if not any(
                record.get("id") == self.BUILT_IN_ID
                for record in records
            ):
                records.append(
                    asdict(
                        KnowledgeBase(
                            id=self.BUILT_IN_ID,
                            name=self.BUILT_IN_NAME,
                            built_in=True,
                        )
                    )
                )
                self._write(records)

    def _read(self) -> list[dict]:
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError("Knowledge-base registry contains invalid JSON.") from error

        if not isinstance(data, list):
            raise ValueError("Knowledge-base registry must contain a JSON list.")

        return data

    def _write(self, records: list[dict]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

        temporary_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.root,
                prefix=".registry-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                json.dump(records, temporary_file, indent=2)
                temporary_file.write("\n")
                temporary_path = Path(temporary_file.name)

            os.replace(temporary_path, self.registry_path)

        finally:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()

    @classmethod
    def _validate_id(cls, kb_id: str) -> str:
        if not isinstance(kb_id, str) or not cls.ID_PATTERN.fullmatch(kb_id):
            raise ValueError(
                "Knowledge-base ID must contain lowercase letters, "
                "numbers, and single hyphens only."
            )

        return kb_id

    @staticmethod
    def _to_model(record: dict) -> KnowledgeBase:
        try:
            return KnowledgeBase(
                id=record["id"],
                name=record["name"],
                built_in=record.get("built_in", False),
            )
        except (KeyError, TypeError) as error:
            raise ValueError(
                "Knowledge-base registry contains an invalid record."
            ) from error

    def list(self) -> list[KnowledgeBase]:
        with self._lock:
            records = self._read()
            knowledge_bases = [self._to_model(record) for record in records]

            return sorted(
                knowledge_bases,
                key=lambda kb: (not kb.built_in, kb.name.lower()),
            )

    def get(self, kb_id: str) -> KnowledgeBase:
        kb_id = self._validate_id(kb_id)

        with self._lock:
            for record in self._read():
                if record.get("id") == kb_id:
                    return self._to_model(record)

        raise KeyError(kb_id)

    def create(self, kb_id: str, name: str) -> KnowledgeBase:
        kb_id = self._validate_id(kb_id)

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Knowledge-base name cannot be empty.")

        name = name.strip()

        if len(name) > 100:
            raise ValueError("Knowledge-base name cannot exceed 100 characters.")

        with self._lock:
            records = self._read()

            if any(record.get("id") == kb_id for record in records):
                raise ValueError("A knowledge base with this ID already exists.")

            if any(
                record.get("name", "").casefold() == name.casefold()
                for record in records
            ):
                raise ValueError("A knowledge base with this name already exists.")

            knowledge_base = KnowledgeBase(
                id=kb_id,
                name=name,
                built_in=False,
            )

            folder = self.root / kb_id
            folder.mkdir(parents=False, exist_ok=False)

            try:
                (folder / "documents").mkdir()
                (folder / "processed").mkdir()
                (folder / "index").mkdir()
                (folder / "jobs").mkdir()

                manifest = {
                    "id": kb_id,
                    "name": name,
                    "built_in": False,
                    "document_count": 0,
                }

                (folder / "manifest.json").write_text(
                    json.dumps(manifest, indent=2) + "\n",
                    encoding="utf-8",
                )

                records.append(asdict(knowledge_base))
                self._write(records)

            except Exception:
                shutil.rmtree(folder, ignore_errors=True)
                raise

            self._kb_locks.setdefault(kb_id, RLock())

            return knowledge_base

    def delete(self, kb_id: str) -> None:
        """Delete a knowledge base while holding its lock against active indexing."""
        kb_id = self._validate_id(kb_id)
        kb_lock = self.lock_for(kb_id)

        with kb_lock, self._lock:
            records = self._read()
            matching_record = next(
                (
                    record
                    for record in records
                    if record.get("id") == kb_id
                ),
                None,
            )

            if matching_record is None:
                raise KeyError(kb_id)

            knowledge_base = self._to_model(matching_record)

            if knowledge_base.built_in:
                raise PermissionError("Built-in knowledge bases cannot be deleted.")

            folder = self.root / kb_id

            if folder.resolve().parent != self.root:
                raise ValueError("Invalid knowledge-base directory.")

            tombstone: Path | None = None

            if folder.exists():
                tombstone = self.root / f".deleting-{kb_id}"
                if tombstone.exists():
                    raise ValueError("Knowledge-base deletion is already in progress.")

                folder.rename(tombstone)

            try:
                updated_records = [
                    record
                    for record in records
                    if record.get("id") != kb_id
                ]
                self._write(updated_records)

            except Exception:
                if tombstone and tombstone.exists():
                    tombstone.rename(folder)
                raise

            if tombstone and tombstone.exists():
                shutil.rmtree(tombstone)

        self._kb_locks.pop(kb_id, None)

    def lock_for(self, kb_id: str) -> RLock:
        kb_id = self._validate_id(kb_id)

        with self._lock:
            if not any(
                record.get("id") == kb_id
                for record in self._read()
            ):
                raise KeyError(kb_id)

            return self._kb_locks.setdefault(kb_id, RLock())