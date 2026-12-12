"""Offline tests for pinned corpus integrity and stable source locators."""

from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from src.evaluation.corpus import (
    CorpusSpec,
    acquire_corpus,
    corpus_directory,
    document_id,
    source_span,
    validate_corpus,
    validate_spec,
)

PATH = "docs/en/docs/example.md"
CONTENT = b"# Example\n\nA paragraph.\n\n```python\nprint('hello')\n```\n"


def _blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


@pytest.fixture
def spec() -> CorpusSpec:
    return CorpusSpec(
        source="sample",
        version="1.0",
        revision="a" * 40,
        repository_url="https://github.com/example/sample",
        license_id="MIT",
        license_url="https://github.com/example/sample/blob/" + "a" * 40 + "/LICENSE",
        attribution="Example authors",
        files={PATH: _blob(CONTENT)},
    )


def test_acquisition_preserves_bytes_and_metadata(tmp_path, spec):
    seen = []

    def fetch(url: str) -> bytes:
        seen.append(url)
        return CONTENT

    manifest = acquire_corpus(tmp_path, spec, fetch)
    doc = manifest["documents"][0]
    assert seen == [f"https://raw.githubusercontent.com/example/sample/{spec.revision}/{PATH}"]
    assert (corpus_directory(tmp_path, spec) / "source" / PATH).read_bytes() == CONTENT
    assert doc["document_id"] == document_id(spec, PATH)
    assert doc["sha256"] == hashlib.sha256(CONTENT).hexdigest()
    assert doc["git_blob_sha1"] == _blob(CONTENT)
    assert doc["line_count"] == 7
    assert doc["source_url"].endswith(f"/{spec.revision}/{PATH}")
    assert manifest["license_id"] == "MIT"
    assert manifest["source_revision"] == spec.revision
    assert validate_corpus(tmp_path, spec) == manifest


def test_manifest_is_deterministic_and_existing_corpus_is_not_overwritten(tmp_path, spec):
    first = tmp_path / "first"
    second = tmp_path / "second"
    acquire_corpus(first, spec, lambda _: CONTENT)
    acquire_corpus(second, spec, lambda _: CONTENT)
    first_bytes = (corpus_directory(first, spec) / "manifest.json").read_bytes()
    second_bytes = (corpus_directory(second, spec) / "manifest.json").read_bytes()
    assert first_bytes == second_bytes
    assert acquire_corpus(first, spec, lambda _: pytest.fail("unexpected fetch"))
    assert (corpus_directory(first, spec) / "manifest.json").read_bytes() == first_bytes


def test_content_tampering_is_detected(tmp_path, spec):
    acquire_corpus(tmp_path, spec, lambda _: CONTENT)
    source = corpus_directory(tmp_path, spec) / "source" / PATH
    source.write_bytes(CONTENT + b"changed")
    with pytest.raises(ValueError, match="pinned blob"):
        validate_corpus(tmp_path, spec)
    with pytest.raises(ValueError, match="pinned blob"):
        acquire_corpus(tmp_path, spec, lambda _: CONTENT)


def test_manifest_tampering_is_detected(tmp_path, spec):
    acquire_corpus(tmp_path, spec, lambda _: CONTENT)
    manifest = corpus_directory(tmp_path, spec) / "manifest.json"
    manifest.write_bytes(manifest.read_bytes().replace(b"Example authors", b"Other authors"))
    with pytest.raises(ValueError, match="manifest"):
        validate_corpus(tmp_path, spec)


def test_pinned_blob_mismatch_rejects_download(tmp_path, spec):
    with pytest.raises(ValueError, match="pinned blob"):
        acquire_corpus(tmp_path, spec, lambda _: b"different")
    assert not corpus_directory(tmp_path, spec).exists()


@pytest.mark.parametrize(
    "path", ["../bad.md", "/bad.md", "a/../../bad.md", "a\\bad.md", "C:/bad.md"]
)
def test_unsafe_paths_rejected(spec, path):
    with pytest.raises(ValueError, match="unsafe"):
        validate_spec(replace(spec, files={path: _blob(CONTENT)}))


def test_unpinned_revision_rejected(spec):
    with pytest.raises(ValueError, match="full Git commit"):
        validate_spec(replace(spec, revision="main"))


def test_source_span_is_stable_and_chunk_independent(spec):
    doc_id = document_id(spec, PATH)
    span = source_span(CONTENT, doc_id, 5, 6)
    assert span == source_span(CONTENT, doc_id, 5, 6)
    assert span["sha256"] == hashlib.sha256(b"```python\nprint('hello')\n").hexdigest()
    assert span["document_id"] == doc_id
    with pytest.raises(ValueError, match="line range"):
        source_span(CONTENT, doc_id, 5, 99)
