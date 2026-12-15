"""Opt-in, KB-scoped snapshot management and version-aware RAG API."""
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from time import perf_counter

from fastapi import APIRouter, HTTPException

from src.generation.ollama import OllamaProvider
from src.generation.verified_qa import DecisionPolicy, VerifiedAnswer, run_verified_qa
from src.knowledge_bases import KnowledgeBaseRegistry
from src.retrieval.versioned import VersionQuery, VersionResult, claim_in_version, version_search
from src.versioned_sources import (
    Edition,
    Snapshot,
    SnapshotConflict,
    SnapshotInput,
    SnapshotStore,
    read_upload,
)


class VersionAsk(VersionQuery):
    policy: DecisionPolicy = DecisionPolicy()


def make_router(
    get_registry: Callable[[], KnowledgeBaseRegistry], get_provider: Callable[[], OllamaProvider],
) -> APIRouter:
    router = APIRouter(prefix="/knowledge-bases/{kb_id}/versions", tags=["versions"])

    @contextmanager
    def catalog(kb_id: str):
        registry = get_registry()
        try:
            with registry.lock_for(kb_id):
                kb = registry.get(kb_id)
                folder = registry.root / kb.id
                if folder.resolve() != folder:
                    raise ValueError("unsafe knowledge-base path")
                yield folder, SnapshotStore(folder)
        except KeyError as exc:
            raise HTTPException(404, "Knowledge base, snapshot or upload not found") from exc
        except SnapshotConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(404, "Snapshot or original upload not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(503, "Snapshot storage unavailable") from exc

    def metadata(snapshot):
        return snapshot.model_dump(exclude={"text"})

    @router.get("")
    def list_versions(kb_id: str):
        with catalog(kb_id) as (_, store):
            return [metadata(snapshot) for snapshot in store.list()]

    @router.post("", status_code=201)
    def add_version(kb_id: str, payload: SnapshotInput):
        with catalog(kb_id) as (_, store):
            return metadata(store.add(payload))

    @router.post("/migrate/{document_id}", status_code=201)
    def migrate(kb_id: str, document_id: str, edition: Edition):
        with catalog(kb_id) as (folder, store):
            body, filename, digest = read_upload(folder, document_id)
            return metadata(store.add(SnapshotInput(
                **edition.model_dump(), source=filename, text=body), digest))

    @router.get("/snapshots/{snapshot_id}", response_model=Snapshot)
    def read_snapshot(kb_id: str, snapshot_id: str):
        with catalog(kb_id) as (_, store):
            return store.get(snapshot_id)

    @router.get("/compare/{left}/{right}")
    def compare_snapshots(kb_id: str, left: str, right: str):
        with catalog(kb_id) as (_, store):
            before, after = store.get(left), store.get(right)
        if (before.library, before.document_key) != (after.library, after.document_key):
            raise HTTPException(422, "Snapshots must describe the same library document")
        old_lines, new_lines = Counter(before.text.splitlines()), Counter(after.text.splitlines())
        return {"before": metadata(before), "after": metadata(after),
                "content_changed": before.source_sha256 != after.source_sha256,
                "added_lines": sum((new_lines-old_lines).values()),
                "removed_lines": sum((old_lines-new_lines).values())}

    @router.post("/search", response_model=VersionResult)
    def search(kb_id: str, payload: VersionQuery):
        with catalog(kb_id) as (_, store):
            snapshots = store.list()
        return version_search(snapshots, payload)

    @router.post("/ask")
    def ask(kb_id: str, payload: VersionAsk):
        deadline = perf_counter()+payload.policy.timeout_seconds
        with catalog(kb_id) as (_, store):
            snapshots = store.list()
        selection = version_search(snapshots, payload)
        originals = {row.snapshot_id: row.text for row in snapshots}
        answers: list[VerifiedAnswer | None] = []
        for position, group in enumerate(selection.groups):
            remaining = deadline-perf_counter()
            if remaining <= 0:
                answers.append(None)
                continue
            trusted = {row["doc_id"]: originals[row["doc_id"]] for row in group.results}
            scope = group.scope
            instruction = (
                f"For {scope.library} version {scope.version} only, answer from this edition. "
                "Answer only this edition's part of a comparison. "
                "Do not infer compatibility or deprecation from release order."
            )
            answers.append(run_verified_qa(
                payload.question, lambda: group.results, get_provider().generate,
                source_texts=trusted, edition_instruction=instruction,
                policy=payload.policy.model_copy(update={
                    "timeout_seconds": remaining / (len(selection.groups) - position),
                }),
                claim_scope=lambda claim: claim_in_version(claim, scope),
            ))
        return {"selection": selection, "answers": answers,
                "citation_scope": "Each answer uses its own edition and source numbering."}

    return router
