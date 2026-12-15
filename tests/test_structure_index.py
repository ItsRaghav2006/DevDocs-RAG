"""Tiny synthetic vectors test chunk-family compatibility without model inference."""
import json

import numpy as np
import pytest

from src.ingestion.structured import StructureChunkingConfig, chunk_markdown
from src.retrieval.build_vector_index import read_chunks
from src.retrieval.vector_store import IndexArtifactError, VectorStore


def test_structure_index_roundtrip_and_reject_incompatible_config(tmp_path):
    config = StructureChunkingConfig(10, 2)
    records = [c.to_dict() for c in chunk_markdown("# H\n\nbody text", "a.md", config).chunks]
    store = VectorStore(2, "fixture")
    store.add(np.ones((len(records), 2), dtype=np.float32), records)
    store.save(tmp_path)
    loaded = VectorStore.load(tmp_path, expected_chunking=config.to_dict())
    assert loaded.search(np.ones(2), 1)[0].metadata["parent_id"] == records[0]["parent_id"]
    with pytest.raises(IndexArtifactError, match="chunking"):
        VectorStore.load(tmp_path, expected_chunking=StructureChunkingConfig(20, 2).to_dict())
    manifest_path = tmp_path / "fastapi.manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["chunking"]["schema_version"] = "unknown"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndexArtifactError, match="chunking"):
        VectorStore.load(tmp_path)


def test_mixed_records_rejected_before_embedding_or_index_mutation(tmp_path):
    record = chunk_markdown("body text", "a.md").chunks[0].to_dict()
    old = {k: record[k] for k in ["chunk_id", "doc_id", "source", "heading_path", "text",
                                 "token_count"]}
    store = VectorStore(2, "fixture")
    store.add(np.ones((1, 2)), [record])
    with pytest.raises(ValueError, match="mix"):
        store.add(np.ones((1, 2)), [old])
    assert store.vector_count == 1
    path = tmp_path / "mixed.jsonl"
    path.write_text(json.dumps(record)+"\n"+json.dumps(old)+"\n")
    with pytest.raises(ValueError, match="mixed"):
        read_chunks(path)


def test_legacy_index_still_loads_without_chunking_manifest(tmp_path):
    record = chunk_markdown("body", "a.md").chunks[0].to_dict()
    old = {k: record[k] for k in ["chunk_id", "doc_id", "source", "heading_path", "text",
                                 "token_count"]}
    store = VectorStore(2, "fixture")
    store.add(np.ones((1, 2)), [old])
    store.save(tmp_path)
    assert "chunking" not in json.loads((tmp_path / "fastapi.manifest.json").read_bytes())
    assert VectorStore.load(tmp_path).vector_count == 1
