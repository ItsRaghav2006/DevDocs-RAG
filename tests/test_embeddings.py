"""Offline unit tests for the embedding service."""

import numpy as np
import pytest

from src.retrieval.embeddings import BGE_QUERY_INSTRUCTION, EmbeddingError, EmbeddingService


class FakeSentenceTransformer:
    """Deterministic stand-in that records requests instead of downloading a model."""

    def __init__(self) -> None:
        self.requests: list[tuple[list[str], int]] = []

    def encode(
        self,
        texts: list[str],
        *,
        batch_size: int,
        convert_to_numpy: bool,
        normalize_embeddings: bool,
        show_progress_bar: bool,
    ) -> np.ndarray:
        assert convert_to_numpy is True
        assert normalize_embeddings is True
        assert show_progress_bar is False
        self.requests.append((texts, batch_size))
        return np.asarray([[3.0, 4.0] for _ in texts], dtype=np.float32)


def test_document_embeddings_are_normalized_and_batched() -> None:
    """Document chunks are passed through without BGE's query prefix."""
    fake_model = FakeSentenceTransformer()
    service = EmbeddingService("test-model", model=fake_model)

    embeddings = service.embed_documents(["first document", "second document"], batch_size=2)

    assert fake_model.requests == [(["first document", "second document"], 2)]
    assert embeddings.dtype == np.float32
    assert np.allclose(np.linalg.norm(embeddings, axis=1), [1.0, 1.0])


def test_query_embedding_uses_bge_instruction_prefix() -> None:
    """Only queries receive the documented BGE retrieval instruction."""
    fake_model = FakeSentenceTransformer()
    service = EmbeddingService("test-model", model=fake_model)

    service.embed_query("How do dependencies work?")

    assert fake_model.requests[0][0] == [
        f"{BGE_QUERY_INSTRUCTION}How do dependencies work?"
    ]


@pytest.mark.parametrize("texts", [[], [""], ["   "], [1]])
def test_embedding_service_rejects_invalid_document_inputs(texts: list[object]) -> None:
    """Invalid inputs fail before model invocation."""
    service = EmbeddingService("test-model", model=FakeSentenceTransformer())

    with pytest.raises(EmbeddingError):
        service.embed_documents(texts)  # type: ignore[arg-type]
