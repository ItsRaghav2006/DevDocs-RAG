"""CPU-only adapters around the production retrieval components."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter

from src.evaluation.research_index import canonical_bytes
from src.retrieval.adaptive import AdaptiveConfig, AdaptiveSearcher
from src.retrieval.resources import InferenceConfig, InferenceRuntime, record_resources
from src.retrieval.tracing import RetrievalTrace

BASELINES = ("bm25", "dense", "hybrid", "reranked")
EVALUATION_STRATEGIES = (*BASELINES, "adaptive")


class RetrievalBaseline:
    def __init__(
        self, chunks: list[dict], directory: Path, strategy: str,
        candidate_limit: int = 50, rerank_limit: int = 30, rrf_k: int = 60,
        batch_size: int = 32, embedding_revision: str | None = None,
        reranker_revision: str | None = None, seed: int = 0, threads: int = 1,
        reuse_index: bool = False,
        trace_enabled: bool = False,
        inference_config: InferenceConfig | None = None,
    ) -> None:
        started = perf_counter()
        from src.retrieval.bm25_search import BM25Searcher

        self.build_timings_ms = {"sparse_import": (perf_counter() - started) * 1000}
        started = perf_counter()
        self.strategy = strategy
        self.trace_enabled = trace_enabled
        self.last_trace: RetrievalTrace | None = None
        self.adaptive_config = None
        self.inference_runtime = None
        self.candidate_limit = candidate_limit
        self.rerank_limit = rerank_limit
        self.rrf_k = rrf_k
        self.vector = None
        self.bm25 = BM25Searcher(chunks) if strategy != "dense" else None
        self.build_timings_ms["bm25_index"] = (perf_counter() - started) * 1000
        self.reranker = None
        self.models: dict = {}
        if self.bm25 is not None:
            self.models["bm25"] = {
                "identity": "rank_bm25.BM25Okapi",
                "tokenizer": "production lowercase Unicode word regex",
                "k1": self.bm25.index.k1, "b": self.bm25.index.b,
                "epsilon": self.bm25.index.epsilon,
            }
        if strategy not in EVALUATION_STRATEGIES:
            raise ValueError("unknown baseline")
        started = perf_counter()
        if not reuse_index:
            (directory / "chunks.json").write_bytes(canonical_bytes(chunks))
        self.build_timings_ms["chunk_persistence"] = (perf_counter() - started) * 1000
        if strategy != "bm25":
            started = perf_counter()
            import faiss
            import numpy as np
            import torch
            from sentence_transformers import CrossEncoder, SentenceTransformer

            from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingService
            from src.retrieval.reranker import DEFAULT_RERANK_MODEL, CrossEncoderReranker
            from src.retrieval.search import VectorSearcher
            from src.retrieval.vector_store import VectorStore

            self.build_timings_ms["dense_import"] = (perf_counter() - started) * 1000
            if inference_config is not None:
                self.inference_runtime = InferenceRuntime(inference_config)
                threads = inference_config.cpu_threads or threads
            np.random.seed(seed)
            torch.manual_seed(seed)
            torch.set_num_threads(threads)
            faiss.omp_set_num_threads(threads)
            started = perf_counter()
            model = SentenceTransformer(
                DEFAULT_EMBEDDING_MODEL, device="cpu", revision=embedding_revision,
                local_files_only=True,
            )
            self.build_timings_ms["embedding_model_load"] = (perf_counter() - started) * 1000
            embedder = EmbeddingService(model=model, resources=self.inference_runtime,
                                        model_revision=embedding_revision)
            if reuse_index:
                started = perf_counter()
                store = VectorStore.load(
                    directory, name="research", expected_embedding_model=embedder.model_name
                )
                if [item["chunk_id"] for item in store.metadata] != [
                    item["chunk_id"] for item in chunks
                ]:
                    raise ValueError("persisted index differs from the selected corpus")
                self.build_timings_ms["faiss_load"] = (perf_counter() - started) * 1000
            else:
                started = perf_counter()
                vectors = embedder.embed_documents([chunk["text"] for chunk in chunks], batch_size)
                self.build_timings_ms["document_embedding"] = (perf_counter() - started) * 1000
                started = perf_counter()
                store = VectorStore(vectors.shape[1], embedder.model_name)
                store.add(vectors, chunks)
                self.build_timings_ms["faiss_index"] = (perf_counter() - started) * 1000
                started = perf_counter()
                store.save(directory, name="research")
                self.build_timings_ms["faiss_persistence"] = (perf_counter() - started) * 1000
            self.vector = VectorSearcher(embedder, store)
            self.models["embedding"] = {
                "identity": DEFAULT_EMBEDDING_MODEL, "requested_revision": embedding_revision,
                "resolved_revision": getattr(model[0].auto_model.config, "_commit_hash", None),
                "device": "cpu",
            }
            if strategy in {"reranked", "adaptive"}:
                started = perf_counter()
                model = CrossEncoder(
                    DEFAULT_RERANK_MODEL, device="cpu", revision=reranker_revision,
                    local_files_only=True,
                )
                self.build_timings_ms["reranker_model_load"] = (perf_counter() - started) * 1000
                self.reranker = CrossEncoderReranker(
                    model=model, resources=self.inference_runtime, model_revision=reranker_revision
                )
                self.models["reranker"] = {
                    "identity": DEFAULT_RERANK_MODEL, "requested_revision": reranker_revision,
                    "resolved_revision": getattr(model.model.config, "_commit_hash", None),
                    "device": "cpu",
                }

    def search(self, query: str) -> tuple[list[dict], dict[str, float]]:
        from src.retrieval.fusion import reciprocal_rank_fusion
        from src.retrieval.hybrid_search import HybridSearcher

        self.last_trace = RetrievalTrace(configuration={
            "strategy": self.strategy, "candidate_limit": self.candidate_limit,
            "rerank_limit": self.rerank_limit, "rrf_k": self.rrf_k,
        }) if self.trace_enabled else None
        if self.strategy == "adaptive":
            config = self.adaptive_config or AdaptiveConfig(
                initial_limit=min(20, self.candidate_limit), candidate_limit=self.candidate_limit,
                rerank_limit=self.rerank_limit,
                max_total_candidates=max(2*self.candidate_limit, self.rerank_limit),
                rrf_k=self.rrf_k,
            )
            response = AdaptiveSearcher(self.vector, self.bm25, self.reranker, config).search(
                query, top_k=(getattr(self, "adaptive_top_k", self.rerank_limit)
                              if config.reranking_policy is not None else self.rerank_limit),
                trace=self.last_trace
            )
            return response.results, response.timings_ms
        if self.strategy == "reranked":
            response = HybridSearcher(
                self.vector, self.bm25, self.reranker,
                self.candidate_limit, self.rerank_limit, self.rrf_k,
            ).search(query, top_k=self.rerank_limit, trace=self.last_trace)
            return response.results, response.timings_ms
        rankings = []
        timings = {}
        for name, searcher in (("vector", self.vector), ("bm25", self.bm25)):
            if searcher is None:
                continue
            started = perf_counter()
            results = searcher.search(query, self.candidate_limit)
            rankings.append(HybridSearcher._metadata(results))
            timings[name] = (perf_counter() - started) * 1000
            if self.last_trace is not None:
                self.last_trace.record("dense" if name == "vector" else name,
                                       rankings[-1], timings[name])
        if len(rankings) == 2:
            started = perf_counter()
            all_fused = reciprocal_rank_fusion(rankings, self.rrf_k)
            results = all_fused[:self.rerank_limit]
            timings["fusion"] = (perf_counter() - started) * 1000
            if self.last_trace is not None:
                self.last_trace.record("rrf", all_fused, timings["fusion"],
                                       rankings={"dense": rankings[0], "bm25": rankings[1]},
                                       rrf_k=self.rrf_k)
                self.last_trace.reject(all_fused[self.rerank_limit:], "rrf", "rerank_limit")
        else:
            results = rankings[0]
        record_resources(self.last_trace, getattr(self.vector, "embedder", None), self.reranker)
        return results, timings
