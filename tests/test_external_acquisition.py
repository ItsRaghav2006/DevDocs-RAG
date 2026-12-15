"""Network-free acquisition integrity, deterministic conversion and split validation."""

import hashlib
import json

import pytest

from scripts import acquire_external_datasets as acquisition
from scripts.verify_external_datasets import jsonl_bytes, validate_membership


def test_pinned_download_validation_resume_and_corruption(tmp_path, monkeypatch):
    raw = b"fixture metadata"
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    metadata = [{"type": "file", "path": "README.md", "size": len(raw), "oid": blob}]
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return json.dumps(metadata).encode() if "/api/datasets/" in url else raw

    monkeypatch.setattr(acquisition, "fetch", fake_fetch)
    monkeypatch.setattr(acquisition, "EVALUATORS", {})
    manifest = acquisition.acquire(tmp_path)
    assert len(manifest["files"]) == 4
    assert all(item["revision"] in acquisition.REPOSITORIES.values()
               for item in manifest["files"])
    assert acquisition.acquire(tmp_path) == manifest
    assert len(calls) == 12  # Four metadata fetches on each run, four initial files.
    (tmp_path / manifest["files"][0]["path"]).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="size mismatch"):
        acquisition.acquire(tmp_path)


def test_original_file_never_overwritten(tmp_path):
    path = tmp_path / "original"
    acquisition.store_file(path, b"original")
    with pytest.raises(ValueError, match="differs"):
        acquisition.store_file(path, b"changed")
    assert path.read_bytes() == b"original"


def test_jsonl_is_deterministic_and_preserves_text():
    first = [{"text": "code\n  spaces and Unicode \u03bb", "_id": "01", "extra": None}]
    second = [{"extra": None, "_id": "01", "text": first[0]["text"]}]
    assert jsonl_bytes(first) == jsonl_bytes(second)
    assert json.loads(jsonl_bytes(first)) == first[0]
    assert jsonl_bytes(first).endswith(b"\n")


def test_native_partition_validation_and_unpublished_validation_rows():
    rows = [{"_id": "a", "partition": "train"}, {"_id": "b", "partition": "val"},
            {"_id": "c", "partition": "test"}]
    result = validate_membership(rows, {"train": ["a"], "test": ["c"]})
    assert result["unjudged_query_count"] == 1
    assert result["native_partition_counts"] == {"train": 1, "val": 1, "test": 1}
    with pytest.raises(ValueError, match="native query partition"):
        validate_membership(rows, {"train": ["c"]})
    with pytest.raises(ValueError, match="overlap"):
        validate_membership(rows, {"train": ["a"], "test": ["a"]})
