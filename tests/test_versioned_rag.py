"""Small two-edition fixtures with no model downloads or external index builds."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.versioned import make_router
from src.evaluation.version_metrics import version_metrics
from src.generation.verified_qa import VerifiedAnswer
from src.knowledge_base_records import DocumentStore
from src.knowledge_bases import KnowledgeBaseRegistry
from src.retrieval.versioned import Scope, VersionQuery, version_search
from src.versioned_sources import (
    SnapshotConflict,
    SnapshotInput,
    SnapshotStore,
    resolve_legacy,
    sha,
)

OLD = "Query accepts limit parameter.\n\n```python\ndef Query(limit=10): pass\n```"
NEW = "The limit parameter is deprecated.\n\n```python\ndef Query(size=10): pass\n```"


def entry(version, text, revision=None):
    return SnapshotInput(library="example", version=version, release_id="release-"+version,
                         source_revision=revision or "rev-"+version, document_key="query",
                         source="query.md", text=text)


@pytest.fixture
def catalog(tmp_path):
    store = SnapshotStore(tmp_path)
    return store, [store.add(entry("1.0.0", OLD)), store.add(entry("2.0.0", NEW))]


def test_snapshot_identity_integrity_and_immutable_retries(catalog):
    store, (old, new) = catalog
    assert old.snapshot_id != new.snapshot_id and old.source_sha256 != new.source_sha256
    assert store.add(entry("1.0.0", OLD)) == old
    with pytest.raises(SnapshotConflict):
        store.add(entry("1.0.0", NEW))
    assert SnapshotStore(store.directory.parent).get(old.snapshot_id) == old
    path = store.directory / (old.snapshot_id+".json")
    path.write_text(old.model_copy(update={"text": NEW}).model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity"):
        store.get(old.snapshot_id)
    with pytest.raises(ValueError, match="identifier"):
        store.get("../escape")


@pytest.mark.parametrize(("question", "reason"), [
    ("How does Query work?", "version_required"),
    ("What does Query accept in v3.0?", "version_unavailable"),
    ("What does Query accept in v1.0 and v2.0?", "ambiguous_or_invalid_version_request"),
])
def test_unresolved_version_requests(catalog, question, reason):
    result = version_search(catalog[1], VersionQuery(question=question))
    assert result.reason == reason and not result.groups


def test_ambiguous_revisions_and_explicit_metadata_filters(catalog):
    store, snapshots = catalog
    snapshots.append(store.add(entry("1.0.0", OLD, revision="another")))
    query = VersionQuery(question="Query signature in version 1.0.0")
    assert version_search(snapshots, query).reason == "version_ambiguous"
    result = version_search(snapshots, query.model_copy(update={"source_revision": "another"}))
    assert result.groups[0].scope.source_revision == "another"
    conflict = query.model_copy(update={"versions": ["2.0.0"]})
    assert version_search(snapshots, conflict).reason == "conflicting_version_constraints"


def test_comparison_isolated_and_measured_against_declared_scopes(catalog):
    request = VersionQuery(question="Compare Query in v1.0 and v2.0")
    result = version_search(catalog[1], request)
    labels = [Scope(library="example", version=v, release_id="release-"+v,
                    source_revision="rev-"+v) for v in ("1.0.0", "2.0.0")]
    assert [group.scope for group in result.groups] == labels
    assert not result.groups[0].lifecycle_evidence
    assert result.groups[1].lifecycle_evidence
    assert version_metrics(result, expected=labels, outdated=[True, False]) == {
        "version_selection_accuracy": 1, "version_retrieval_accuracy": 1,
        "cross_version_contamination": 0, "outdated_evidence_label_agreement": 1,
        "version_answer_exact_match": None,
    }
    result.groups[0].results[0]["version"] = "2.0.0"
    assert version_metrics(result, expected=labels)["cross_version_contamination"] > 0
    latest = version_search(catalog[1], VersionQuery(question="Query limit",
                            unspecified="highest_stable"))
    assert latest.groups[0].scope.version == "2.0.0"


def test_legacy_provenance_binds_to_original_upload_and_never_rewrites_rows(tmp_path):
    store = DocumentStore(tmp_path)
    text = "Query accepts limit parameter."
    record = store.create("query.md", ".md", sha(text), len(text))
    path = store.directory / record.internal_filename
    path.write_bytes(text.encode())
    row = {"chunk_id": "c", "doc_id": record.id, "text": text, "source": "query.md"}
    resolved, originals = resolve_legacy(tmp_path, [row])
    assert resolved[0]["source_sha256"] == sha(text)
    assert "source_sha256" not in row and originals == {record.id: text}
    path.write_bytes(b"tampered")
    assert resolve_legacy(tmp_path, [row]) == ([row], {})


def test_existing_verified_ask_uses_legacy_snapshot_loader(tmp_path, monkeypatch):
    import src.api.main as api

    registry = KnowledgeBaseRegistry(tmp_path)
    registry.create("demo", "Demo")
    store = DocumentStore(tmp_path / "demo")
    body = "Query accepts limit parameter."
    record = store.create("query.md", ".md", sha(body), len(body))
    path = store.directory / record.internal_filename
    path.write_bytes(body.encode())
    row = {"chunk_id": "legacy", "doc_id": record.id, "source": "query.md", "text": body,
           "score": 1.0, "heading_path": []}
    model = Mock(return_value=body+" [S1]")
    monkeypatch.setattr(api, "_get_registry", lambda: registry)
    monkeypatch.setattr(api, "_get_llm_provider", lambda: SimpleNamespace(generate=model))
    monkeypatch.setattr(api, "_get_kb_hybrid_searcher", lambda *args: SimpleNamespace(
        search=lambda *a, **kw: SimpleNamespace(results=[row])))
    monkeypatch.setattr(api.app.state, "kb_service", object(), raising=False)
    client = TestClient(api.app)
    req = {"question": "What parameter does Query accept?", "kb_id": "demo"}
    response = client.post("/ask/verified", json=req)
    assert response.json()["decision"] == "full"
    assert response.json()["verification"]["sources"][0]["provenance"] == "verified"
    path.write_bytes(b"tampered")
    assert client.post("/ask/verified", json=req).json()["decision"] == "abstain"


def test_versioned_api_migration_and_comparison_answers(tmp_path):
    from src.generation.grounded import REFUSAL

    registry = KnowledgeBaseRegistry(tmp_path)
    registry.create("demo", "Demo")
    model = Mock(side_effect=[REFUSAL, "Query accepts limit parameter. [S1]",
                              "The limit parameter is deprecated. [S1]"])
    app = FastAPI()
    app.include_router(make_router(lambda: registry, lambda: SimpleNamespace(generate=model)))
    client = TestClient(app)
    path = "/knowledge-bases/demo/versions"
    store = DocumentStore(tmp_path / "demo")
    record = store.create("query.md", ".md", sha(OLD), len(OLD))
    (store.directory / record.internal_filename).write_bytes(OLD.encode())
    first = client.post(path+"/migrate/"+record.id, json=entry("1.0.0", OLD).model_dump(
        exclude={"source", "text"}))
    second = client.post(path, json=entry("2.0.0", NEW).model_dump())
    assert first.status_code == second.status_code == 201
    assert first.json()["original_upload_sha256"] == sha(OLD)
    diff = client.get(path+"/compare/"+first.json()["snapshot_id"]+"/"+second.json()["snapshot_id"])
    assert diff.json()["content_changed"]
    snapshot = client.get(path+"/snapshots/"+first.json()["snapshot_id"]).json()
    assert sha(snapshot["text"]) == snapshot["source_sha256"]
    assert len(client.get(path).json()) == 2
    response = client.post(path+"/ask", json={"question": "Compare Query in v1.0 and v2.0"})
    assert response.status_code == 200
    payload = response.json()
    answers = [VerifiedAnswer.model_validate(answer) for answer in payload["answers"]]
    assert [answer.decision for answer in answers] == ["full", "full"]
    assert answers[0].corrections[0].accepted
    assert 0 < answers[0].policy.timeout_seconds <= 60
    assert answers[1].policy.timeout_seconds > answers[0].policy.timeout_seconds
    assert "version 1.0.0 only" in model.call_args_list[1].args[0]
    assert "version 2.0.0 only" in model.call_args_list[2].args[0]
    assert "deprecated" not in model.call_args_list[1].args[0]
    assert [answer.verification.citations[0].source.version for answer in answers] == [
        "1.0.0", "2.0.0",
    ]
    from src.retrieval.versioned import VersionResult
    result = VersionResult.model_validate(payload["selection"])
    metrics = version_metrics(result, expected=[group.scope for group in result.groups],
                              answers=answers, expected_answers=[
                                  "Query accepts limit parameter. [S1]",
                                  "The limit parameter is deprecated. [S1]",
                              ])
    assert metrics["version_answer_exact_match"] == 1


@pytest.mark.parametrize("draft", [
    "```python\nQuery(limit=10)\n```\n[S1]",
    "Example v1.0.0 accepts limit parameter. [S1]",
])
def test_counterfactual_old_parameter_and_wrong_edition_abstain(tmp_path, draft):
    registry = KnowledgeBaseRegistry(tmp_path)
    registry.create("demo", "Demo")
    store = SnapshotStore(tmp_path / "demo")
    store.add(entry("2.0.0", NEW))
    app = FastAPI()
    model = Mock(return_value=draft)
    app.include_router(make_router(lambda: registry, lambda: SimpleNamespace(generate=model)))
    result = TestClient(app).post("/knowledge-bases/demo/versions/ask", json={
        "question": "Query parameters in v2.0.0", "policy": {"max_corrections": 0},
    }).json()
    answer = result["answers"][0]
    assert answer["decision"] == "abstain"
    claim = answer["initial_verification"]["claims"][0]
    assert claim["status"] == ("potentially_contradicted" if draft.startswith("```")
                               else "unsupported")


def test_slow_first_edition_leaves_time_for_the_second(tmp_path, monkeypatch):
    registry = KnowledgeBaseRegistry(tmp_path)
    registry.create("demo", "Demo")
    store = SnapshotStore(tmp_path / "demo")
    store.add(entry("1.0.0", OLD))
    store.add(entry("2.0.0", NEW))
    now = 0.0
    monkeypatch.setattr("src.api.versioned.perf_counter", lambda: now)
    monkeypatch.setattr("src.generation.verified_qa.perf_counter", lambda: now)

    def generate(prompt, *, deadline):
        nonlocal now
        if "version 1.0.0 only" in prompt:
            assert deadline == 60.0
            now = deadline
            raise TimeoutError
        assert "version 2.0.0 only" in prompt
        assert deadline == 120.0
        return "The limit parameter is deprecated. [S1]"

    app = FastAPI()
    app.include_router(make_router(lambda: registry, lambda: SimpleNamespace(generate=generate)))
    response = TestClient(app).post(
        "/knowledge-bases/demo/versions/ask",
        json={"question": "Compare Query", "versions": ["1.0.0", "2.0.0"], "compare": True},
    )
    assert response.status_code == 200
    first, second = response.json()["answers"]
    assert first["reasons"] == ["generation_failure:TimeoutError"]
    assert second["decision"] == "full"
    assert second["verification"]["citations"][0]["source"]["version"] == "2.0.0"
