"""FastAPI application entry point."""
import asyncio
import hashlib
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from functools import lru_cache, partial
from pathlib import Path
from time import perf_counter

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.api.diagnostics import DiagnosticsRequest, DiagnosticsResponse, diagnose
from src.api.evaluation_lab import router as evaluation_router
from src.api.schemas import (
    AskRequest,
    AskResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
    JobResponse,
    KnowledgeBaseRequest,
    KnowledgeBaseResponse,
    SearchRequest,
    SearchResponse,
    SearchResultResponse,
)
from src.api.versioned import make_router
from src.generation.grounded import REFUSAL, generate_grounded_answer
from src.generation.ollama import OllamaError, OllamaProvider, OllamaTimeoutError
from src.generation.verified_qa import DecisionPolicy, VerifiedAnswer, run_verified_qa
from src.ingestion.extractors import SUPPORTED_EXTENSIONS, validate_upload
from src.knowledge_base_indexing import IndexingError
from src.knowledge_base_records import DocumentRecord, DocumentStore, JobStore
from src.knowledge_base_service import (
    DocumentBusyError,
    JobDispatchError,
    KnowledgeBaseBusyError,
    KnowledgeBaseService,
)
from src.knowledge_bases import KnowledgeBase, KnowledgeBaseRegistry
from src.retrieval.bm25_search import BM25Searcher
from src.retrieval.embeddings import (
    DEFAULT_EMBEDDING_MODEL,
    EmbeddingError,
    get_embedding_service,
)
from src.retrieval.hybrid_search import HybridSearcher
from src.retrieval.reranker import DEFAULT_RERANK_MODEL, CrossEncoderReranker
from src.retrieval.search import VectorSearcher
from src.retrieval.vector_store import IndexArtifactError, VectorStore

_LLM_PROVIDER_CLASS = OllamaProvider
ASK_BUDGET_SECONDS = 300
DEFAULT_MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024
UPLOAD_READ_CHUNK_SIZE = 64 * 1024
MAX_CACHED_KB_SEARCHERS = 4


class HealthResponse(BaseModel):
    """Response returned when the service is available."""

    status: str


class ConfigResponse(BaseModel):
    """Public, non-secret retrieval settings used by the application."""

    embedding_model: str
    rerank_model: str
    chunk_size: int
    chunk_overlap: int
    top_n_candidates: int
    rerank_candidates: int
    final_top_k: int
    rrf_k: int
    llm_provider: str


def _get_int_setting(name: str, default: int) -> int:
    """Read a non-secret integer setting, falling back to its documented default."""
    raw_value = os.getenv(name)
    return int(raw_value) if raw_value is not None else default


def _validate_upload_filename(filename: str | None) -> str:
    if not filename or len(filename) > 255 or filename != filename.strip():
        raise HTTPException(status_code=400, detail="Invalid filename")
    if (
        filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
        or any(ord(character) < 32 or ord(character) == 127 for character in filename)
        or any(character in filename for character in '<>:"|?*')
        or filename.endswith((".", " "))
    ):
        raise HTTPException(status_code=400, detail="Invalid filename")

    stem = filename.split(".", 1)[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL"} or (
        len(stem) == 4 and stem[:3] in {"COM", "LPT"} and stem[3] in "123456789"
    ):
        raise HTTPException(status_code=400, detail="Invalid filename")

    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported document extension")
    return extension


def _document_response(record: DocumentRecord) -> DocumentResponse:
    return DocumentResponse(
        id=record.id,
        original_filename=record.original_filename,
        internal_filename=record.internal_filename,
        extension=record.extension,
        sha256=record.sha256,
        size_bytes=record.size_bytes,
        uploaded_at=record.uploaded_at,
        status=record.status,
        chunk_count=record.chunk_count,
        error=record.error,
    )


def _knowledge_base_or_404(
    registry: KnowledgeBaseRegistry, kb_id: str
) -> KnowledgeBase:
    try:
        return registry.get(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error


def _knowledge_base_directory(registry: KnowledgeBaseRegistry, kb_id: str) -> Path:
    directory = (registry.root / kb_id).resolve()
    if directory.parent != registry.root or not directory.is_dir():
        raise HTTPException(status_code=404, detail="Knowledge base storage not found")
    return directory


def _job_response(job: object) -> JobResponse:
    return JobResponse(
        id=job.id,
        knowledge_base_id=job.knowledge_base_id,
        document_ids=job.document_ids,
        status=job.status,
        created_at=job.created_at,
        updated_at=job.updated_at,
        error=job.error,
    )


def get_public_config() -> ConfigResponse:
    """Return experiment settings while deliberately excluding credentials and URLs."""
    return ConfigResponse(
        embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
        rerank_model=os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
        chunk_size=_get_int_setting("CHUNK_SIZE", 400),
        chunk_overlap=_get_int_setting("CHUNK_OVERLAP", 50),
        top_n_candidates=_get_int_setting("TOP_N_CANDIDATES", 50),
        rerank_candidates=_get_int_setting("RERANK_CANDIDATES", 30),
        final_top_k=_get_int_setting("FINAL_TOP_K", 5),
        rrf_k=_get_int_setting("RRF_K", 60),
        llm_provider=_LLM_PROVIDER_CLASS.provider_name,
    )


@lru_cache(maxsize=1)
def _get_vector_searcher() -> VectorSearcher:
    """Load the local vector search artifacts once, after they have been built."""
    index_directory = Path(os.getenv("VECTOR_INDEX_DIR", "data/index"))
    model_name = os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
    return VectorSearcher.from_directory(index_directory, model_name=model_name)


@lru_cache(maxsize=1)
def _get_hybrid_searcher() -> HybridSearcher:
    corpus_path = Path(os.getenv("PROCESSED_CHUNKS_PATH", "data/processed/fastapi_chunks.jsonl"))
    return HybridSearcher(
        _get_vector_searcher(),
        BM25Searcher.from_jsonl(corpus_path),
        CrossEncoderReranker(os.getenv("RERANK_MODEL", DEFAULT_RERANK_MODEL)),
        candidate_limit=_get_int_setting("TOP_N_CANDIDATES", 50),
        rerank_limit=_get_int_setting("RERANK_CANDIDATES", 30),
        rrf_k=_get_int_setting("RRF_K", 60),
    )


@lru_cache(maxsize=1)
def _get_kb_reranker() -> CrossEncoderReranker:
    return CrossEncoderReranker(os.getenv("RERANK_MODEL", DEFAULT_RERANK_MODEL))


@lru_cache(maxsize=MAX_CACHED_KB_SEARCHERS)
def _load_kb_hybrid_searcher(
    root: str,
    kb_id: str,
    generation: int,
    embedding_model: str,
    candidate_limit: int,
    rerank_limit: int,
    rrf_k: int,
) -> HybridSearcher:
    """Load a bounded, generation-keyed retriever isolated to one writable KB."""
    registry = _get_registry()
    if str(registry.root) != root:
        raise FileNotFoundError("Knowledge-base storage is unavailable")
    knowledge_base = registry.get(kb_id)
    if knowledge_base.built_in:
        raise PermissionError("Built-in knowledge bases use the global corpus")
    folder = (registry.root / knowledge_base.id).resolve()
    if folder.parent != registry.root or not folder.is_dir():
        raise FileNotFoundError("Knowledge-base storage is unavailable")

    vector_store = VectorStore.load(
        folder / "index" / "current",
        name=knowledge_base.id,
        expected_embedding_model=embedding_model,
    )
    try:
        bm25_searcher = BM25Searcher.from_jsonl(
            folder / "processed" / "chunks.jsonl"
        )
    except ValueError as error:
        raise IndexArtifactError(
            "Knowledge-base keyword index is invalid"
        ) from error
    vector_chunk_ids = {item["chunk_id"] for item in vector_store.metadata}
    bm25_chunk_ids = {item.get("chunk_id") for item in bm25_searcher.chunks}
    if not vector_chunk_ids or vector_chunk_ids != bm25_chunk_ids:
        raise IndexArtifactError("Knowledge-base vector and keyword indexes disagree")

    return HybridSearcher(
        VectorSearcher(get_embedding_service(vector_store.embedding_model), vector_store),
        bm25_searcher,
        _get_kb_reranker(),
        candidate_limit=candidate_limit,
        rerank_limit=rerank_limit,
        rrf_k=rrf_k,
    )


def _get_kb_hybrid_searcher(
    registry: KnowledgeBaseRegistry,
    service: KnowledgeBaseService,
    kb_id: str,
) -> HybridSearcher:
    return _load_kb_hybrid_searcher(
        str(registry.root),
        kb_id,
        service.generation(kb_id),
        os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        _get_int_setting("TOP_N_CANDIDATES", 50),
        _get_int_setting("RERANK_CANDIDATES", 30),
        _get_int_setting("RRF_K", 60),
    )


@lru_cache(maxsize=1)
def _get_llm_provider() -> OllamaProvider:
    return _LLM_PROVIDER_CLASS(
        os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
        os.getenv("LLM_MODEL", "qwen2.5:3b"),
        _get_int_setting("LLM_TIMEOUT_SECONDS", 120),
    )


@lru_cache(maxsize=1)
def _get_registry() -> KnowledgeBaseRegistry:
    "Knowledge base registry at project-level data/kbs/."
    root = os.getenv(
        "KB_ROOT",
        str(Path(__file__).resolve().parents[2] / "data" / "kbs"),
    )
    return KnowledgeBaseRegistry(root)

@asynccontextmanager
async def lifespan(app: FastAPI):
    registry = _get_registry()
    service = KnowledgeBaseService(registry)

    service.start()
    app.state.kb_service = service

    try:
        yield
    finally:
        service.stop()


app = FastAPI(
    title="DevDocs RAG",
    version="0.1.0",
    description="Hybrid developer-documentation search and cited Q&A system.",
    lifespan=lifespan,
)
cors_allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check() -> HealthResponse:
    """Return a lightweight liveness response without loading future indexes."""
    return HealthResponse(status="healthy")


@app.get("/config", response_model=ConfigResponse, tags=["system"])
def get_config() -> ConfigResponse:
    """Expose active, safe configuration for retrieval experiment reproducibility."""
    return get_public_config()


@app.post("/search", response_model=SearchResponse, tags=["search"])
def vector_search(request: SearchRequest) -> SearchResponse:
    """Run vector-only or Phase 4 hybrid retrieval."""
    start = perf_counter()
    try:
        if request.mode == "vector":
            results = _get_vector_searcher().search(request.query, top_k=request.top_k)
            timings = {"total": (perf_counter() - start) * 1_000}
        else:
            response = _get_hybrid_searcher().search(request.query, top_k=request.top_k)
            results = response.results
            timings = response.timings_ms
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail="Vector index is not built") from error
    except IndexArtifactError as error:
        detail = f"Vector index is incompatible: {error}"
        raise HTTPException(status_code=503, detail=detail) from error
    except (EmbeddingError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return SearchResponse(
        results=[
            SearchResultResponse(score=result.score, **result.metadata)
            if hasattr(result, "metadata")
            else SearchResultResponse(**result)
            for result in results
        ],
        timings_ms=timings,
    )


@app.post("/search/diagnostics", response_model=DiagnosticsResponse, tags=["diagnostics"])
def retrieval_diagnostics(
    request: DiagnosticsRequest, download: bool = False
) -> JSONResponse:
    try:
        searcher = _get_vector_searcher() if request.mode == "vector" else _get_hybrid_searcher()
        return diagnose(searcher, request, download)
    except (FileNotFoundError, IndexArtifactError) as error:
        raise HTTPException(status_code=503, detail="Retrieval index unavailable") from error
    except (EmbeddingError, ValueError) as error:
        raise HTTPException(
            status_code=422, detail="Invalid diagnostic request or limits"
        ) from error


@app.post(
    "/knowledge-bases/{kb_id}/search/diagnostics",
    response_model=DiagnosticsResponse,
    tags=["diagnostics"],
)
def kb_retrieval_diagnostics(
    kb_id: str, diagnostic: DiagnosticsRequest, request: Request, download: bool = False
) -> JSONResponse:
    registry = _get_registry()
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Invalid knowledge-base ID") from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error
    with lock:
        kb = _knowledge_base_or_404(registry, kb_id)
        try:
            hybrid = (
                _get_hybrid_searcher() if kb.built_in else
                _get_kb_hybrid_searcher(registry, request.app.state.kb_service, kb_id)
            )
            searcher = hybrid.vector_searcher if diagnostic.mode == "vector" else hybrid
            return diagnose(searcher, diagnostic, download)
        except (FileNotFoundError, IndexArtifactError) as error:
            raise HTTPException(
                status_code=503, detail="Knowledge-base index unavailable"
            ) from error
        except (EmbeddingError, ValueError) as error:
            raise HTTPException(
                status_code=422, detail="Invalid diagnostic request or limits"
            ) from error


@app.post("/ask", response_model=AskResponse, tags=["generation"])
def ask(request: AskRequest) -> AskResponse:
    """Retrieve evidence and generate a citation-validated local answer."""
    started = perf_counter()
    try:
        retrieval = _get_hybrid_searcher().search(request.question, top_k=request.top_k)
        sources = retrieval.results
        answer, answerable = generate_grounded_answer(
            request.question,
            sources,
            partial(_get_llm_provider().generate, deadline=started + ASK_BUDGET_SECONDS),
        )
    except (FileNotFoundError, IndexArtifactError) as error:
        raise HTTPException(
            status_code=503, detail="Retrieval artifacts are unavailable"
        ) from error
    except OllamaTimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OllamaError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return AskResponse(
        answer=answer,
        answerable=answerable,
        sources=[SearchResultResponse(**source) for source in sources],
        timings_ms={**retrieval.timings_ms, "total": (perf_counter() - started) * 1_000},
    )


@app.post(
    "/knowledge-bases/{kb_id}/search",
    response_model=SearchResponse,
    tags=["search", "knowledge-bases"],
)
def search_knowledge_base(
    kb_id: str,
    search_request: SearchRequest,
    request: Request,
) -> SearchResponse:
    """Search only the selected knowledge base's vector and keyword indexes."""
    registry = _get_registry()
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    started = perf_counter()
    with lock:
        knowledge_base = _knowledge_base_or_404(registry, kb_id)
        try:
            if knowledge_base.built_in:
                searcher = (
                    _get_vector_searcher()
                    if search_request.mode == "vector"
                    else _get_hybrid_searcher()
                )
            else:
                service: KnowledgeBaseService = request.app.state.kb_service
                hybrid_searcher = _get_kb_hybrid_searcher(registry, service, kb_id)
                searcher = (
                    hybrid_searcher.vector_searcher
                    if search_request.mode == "vector"
                    else hybrid_searcher
                )

            if search_request.mode == "vector":
                results = searcher.search(
                    search_request.query, top_k=search_request.top_k
                )
                timings = {"total": (perf_counter() - started) * 1_000}
            else:
                retrieval = searcher.search(
                    search_request.query, top_k=search_request.top_k
                )
                results = retrieval.results
                timings = retrieval.timings_ms
        except FileNotFoundError as error:
            raise HTTPException(
                status_code=503, detail="Knowledge-base search index is not built"
            ) from error
        except IndexArtifactError as error:
            raise HTTPException(
                status_code=503, detail="Knowledge-base search index is unavailable"
            ) from error
        except (EmbeddingError, ValueError) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    return SearchResponse(
        results=[
            SearchResultResponse(score=result.score, **result.metadata)
            if hasattr(result, "metadata")
            else SearchResultResponse(**result)
            for result in results
        ],
        timings_ms=timings,
    )


@app.post(
    "/knowledge-bases/{kb_id}/ask",
    response_model=AskResponse,
    tags=["generation", "knowledge-bases"],
)
def ask_knowledge_base(
    kb_id: str,
    ask_request: AskRequest,
    request: Request,
) -> AskResponse:
    """Generate an answer using evidence retrieved only from the selected KB."""
    registry = _get_registry()
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    started = perf_counter()
    with lock:
        knowledge_base = _knowledge_base_or_404(registry, kb_id)
        try:
            if knowledge_base.built_in:
                hybrid_searcher = _get_hybrid_searcher()
            else:
                service: KnowledgeBaseService = request.app.state.kb_service
                hybrid_searcher = _get_kb_hybrid_searcher(registry, service, kb_id)
            retrieval = hybrid_searcher.search(
                ask_request.question, top_k=ask_request.top_k
            )
        except FileNotFoundError as error:
            raise HTTPException(
                status_code=503, detail="Knowledge-base search index is not built"
            ) from error
        except IndexArtifactError as error:
            raise HTTPException(
                status_code=503, detail="Knowledge-base search index is unavailable"
            ) from error
        except (EmbeddingError, ValueError) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    sources = retrieval.results
    if not sources:
        answer, answerable = REFUSAL, False
    else:
        try:
            answer, answerable = generate_grounded_answer(
                ask_request.question,
                sources,
                partial(_get_llm_provider().generate, deadline=started + ASK_BUDGET_SECONDS),
            )
        except OllamaTimeoutError as error:
            raise HTTPException(status_code=504, detail=str(error)) from error
        except OllamaError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    return AskResponse(
        answer=answer,
        answerable=answerable,
        sources=[SearchResultResponse(**source) for source in sources],
        timings_ms={**retrieval.timings_ms, "total": (perf_counter() - started) * 1_000},
    )


# --- Knowledge base management endpoints ---

@app.get(
    "/knowledge-bases",
    response_model=list[KnowledgeBaseResponse],
    tags=["knowledge-bases"],
)
def list_knowledge_bases() -> list[KnowledgeBaseResponse]:
    registry = _get_registry()
    return [
        KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            built_in=kb.built_in,
        )
        for kb in registry.list()
    ]


@app.post(
    "/knowledge-bases",
    response_model=KnowledgeBaseResponse,
    status_code=201,
    tags=["knowledge-bases"],
)
def create_knowledge_base(kb: KnowledgeBaseRequest) -> KnowledgeBaseResponse:
    registry = _get_registry()

    try:
        created = registry.create(kb.id, kb.name)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    return KnowledgeBaseResponse(
        id=created.id,
        name=created.name,
        built_in=created.built_in,
    )


@app.get(
    "/knowledge-bases/{kb_id}",
    response_model=KnowledgeBaseResponse,
    tags=["knowledge-bases"],
)
def get_knowledge_base(kb_id: str) -> KnowledgeBaseResponse:
    registry = _get_registry()

    try:
        kb = registry.get(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    return KnowledgeBaseResponse(
        id=kb.id,
        name=kb.name,
        built_in=kb.built_in,
    )


@app.get(
    "/knowledge-bases/{kb_id}/documents",
    response_model=list[DocumentListResponse],
    tags=["knowledge-bases"],
)
def list_knowledge_base_documents(kb_id: str) -> list[DocumentListResponse]:
    registry = _get_registry()
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    with lock:
        knowledge_base = _knowledge_base_or_404(registry, kb_id)
        if knowledge_base.built_in:
            return []
        folder = _knowledge_base_directory(registry, kb_id)
        store = DocumentStore(folder, lock=lock)
        return [
            DocumentListResponse(
                id=record.id,
                original_filename=record.original_filename,
                extension=record.extension,
                size_bytes=record.size_bytes,
                uploaded_at=record.uploaded_at,
                status=record.status,
                chunk_count=record.chunk_count,
                error=record.error,
            )
            for record in store.list()
        ]


@app.delete(
    "/knowledge-bases/{kb_id}/documents/{document_id}",
    status_code=204,
    tags=["knowledge-bases"],
)
def delete_knowledge_base_document(
    kb_id: str,
    document_id: str,
    request: Request,
) -> Response:
    service: KnowledgeBaseService = request.app.state.kb_service
    try:
        service.delete_document(kb_id, document_id)
    except DocumentBusyError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except PermissionError as error:
        raise HTTPException(status_code=403, detail="Knowledge base is read-only") from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(
            status_code=404, detail="Knowledge base or document not found"
        ) from error
    except IndexingError as error:
        raise HTTPException(
            status_code=503, detail="Document was deleted but its index could not be rebuilt"
        ) from error
    return Response(status_code=204)


@app.get(
    "/knowledge-bases/{kb_id}/jobs",
    response_model=list[JobResponse],
    tags=["knowledge-bases"],
)
def list_knowledge_base_jobs(kb_id: str) -> list[JobResponse]:
    registry = _get_registry()
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    with lock:
        knowledge_base = _knowledge_base_or_404(registry, kb_id)
        if knowledge_base.built_in:
            return []
        folder = _knowledge_base_directory(registry, kb_id)
        jobs = JobStore(folder, lock=lock).list()
        return [
            _job_response(job)
            for job in jobs
            if job.knowledge_base_id == knowledge_base.id
        ]


@app.get(
    "/knowledge-bases/{kb_id}/jobs/{job_id}",
    response_model=JobResponse,
    tags=["knowledge-bases"],
)
def get_knowledge_base_job(kb_id: str, job_id: str) -> JobResponse:
    registry = _get_registry()
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    with lock:
        knowledge_base = _knowledge_base_or_404(registry, kb_id)
        if knowledge_base.built_in:
            raise HTTPException(status_code=404, detail="Job not found")
        folder = _knowledge_base_directory(registry, kb_id)
        job = next(
            (
                item
                for item in JobStore(folder, lock=lock).list()
                if item.id == job_id and item.knowledge_base_id == knowledge_base.id
            ),
            None,
        )
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return _job_response(job)


def _commit_knowledge_base_upload(
    registry: KnowledgeBaseRegistry,
    service: KnowledgeBaseService,
    kb_id: str,
    filename: str,
    extension: str,
    sha256: str,
    size_bytes: int,
    temporary_path: Path,
) -> DocumentUploadResponse:
    try:
        lock = registry.lock_for(kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    with lock:
        knowledge_base = _knowledge_base_or_404(registry, kb_id)
        if knowledge_base.built_in:
            raise HTTPException(status_code=403, detail="Knowledge base is read-only")
        kb_directory = _knowledge_base_directory(registry, knowledge_base.id)
        store = DocumentStore(kb_directory, lock=lock)
        documents_directory = store.directory.resolve()
        if documents_directory.parent != kb_directory:
            raise HTTPException(
                status_code=500, detail="Knowledge-base storage unavailable"
            )
        if any(existing.sha256 == sha256 for existing in store.list()):
            raise HTTPException(status_code=409, detail="Duplicate document content")

        job_store: JobStore | None = None
        record: DocumentRecord | None = None
        stored_path: Path | None = None
        staging_path: Path | None = None
        existing_job_ids: set[str] = set()
        try:
            try:
                record = store.create(filename, extension, sha256, size_bytes)
            except ValueError as error:
                raise HTTPException(status_code=409, detail=str(error)) from error

            stored_path = documents_directory / record.internal_filename
            if stored_path.resolve().parent != documents_directory:
                raise HTTPException(status_code=500, detail="Invalid document storage path")

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=documents_directory,
                prefix=".upload-",
                suffix=".tmp",
                delete=False,
            ) as staged_file:
                staging_path = Path(staged_file.name)
                with temporary_path.open("rb") as source:
                    shutil.copyfileobj(source, staged_file)
            os.replace(staging_path, stored_path)
            staging_path = None

            job_store = JobStore(kb_directory, lock=lock)
            existing_job_ids = {job.id for job in job_store.list()}
            job = service.create_job(kb_id, [record.id])
            return DocumentUploadResponse(
                document=_document_response(record),
                job=_job_response(job),
            )
        except Exception:
            if job_store is not None:
                for created_job in job_store.list():
                    if (
                        created_job.id not in existing_job_ids
                        and record is not None
                        and record.id in created_job.document_ids
                    ):
                        job_store.delete(created_job.id)
            if staging_path is not None:
                staging_path.unlink(missing_ok=True)
            if stored_path is not None:
                stored_path.unlink(missing_ok=True)
            if record is not None:
                store.delete(record.id)
            raise


@app.post(
    "/knowledge-bases/{kb_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=201,
    tags=["knowledge-bases"],
)
async def upload_knowledge_base_document(
    kb_id: str,
    request: Request,
    file: UploadFile = File(...),
) -> DocumentUploadResponse:
    """Persist a bounded upload and dispatch its knowledge-base indexing job."""
    temporary_path: Path | None = None
    try:
        registry = _get_registry()
        try:
            knowledge_base = registry.get(kb_id)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except KeyError as error:
            raise HTTPException(
                status_code=404, detail="Knowledge base not found"
            ) from error
        if knowledge_base.built_in:
            raise HTTPException(status_code=403, detail="Knowledge base is read-only")

        filename = file.filename
        extension = _validate_upload_filename(filename)
        if filename is None:
            raise HTTPException(status_code=400, detail="Invalid filename")
        try:
            max_bytes = _get_int_setting(
                "MAX_UPLOAD_SIZE_BYTES", DEFAULT_MAX_UPLOAD_SIZE_BYTES
            )
        except ValueError as error:
            raise HTTPException(
                status_code=500, detail="Invalid upload size configuration"
            ) from error
        if max_bytes <= 0:
            raise HTTPException(
                status_code=500, detail="Invalid upload size configuration"
            )

        digest = hashlib.sha256()
        size_bytes = 0
        signature = bytearray()
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=registry.root,
            prefix=".upload-",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            while True:
                read_size = min(
                    UPLOAD_READ_CHUNK_SIZE,
                    max_bytes - size_bytes + 1,
                )
                content = await file.read(read_size)
                if not content:
                    break
                size_bytes += len(content)
                if size_bytes > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Upload exceeds the configured size limit",
                    )
                digest.update(content)
                if len(signature) < 8:
                    signature.extend(content[: 8 - len(signature)])
                temporary_file.write(content)

        if size_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded document is empty")
        try:
            extension = validate_upload(
                filename,
                bytes(signature),
                max_bytes,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        service: KnowledgeBaseService = request.app.state.kb_service
        return await asyncio.to_thread(
            _commit_knowledge_base_upload,
            registry,
            service,
            kb_id,
            filename,
            extension,
            digest.hexdigest(),
            size_bytes,
            temporary_path,
        )
    except Exception as error:
        if isinstance(error, JobDispatchError):
            raise HTTPException(
                status_code=503, detail="Unable to queue indexing job"
            ) from error
        if isinstance(error, DocumentBusyError):
            raise HTTPException(status_code=409, detail=str(error)) from error
        raise
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        await file.close()


@app.delete(
    "/knowledge-bases/{kb_id}",
    status_code=204,
    tags=["knowledge-bases"],
)
def delete_knowledge_base(kb_id: str, request: Request) -> Response:
    service: KnowledgeBaseService = request.app.state.kb_service

    try:
        service.delete_knowledge_base(kb_id)
    except KnowledgeBaseBusyError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except PermissionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    return Response(status_code=204)


class VerifiedAskRequest(AskRequest):
    policy: DecisionPolicy = DecisionPolicy()
    kb_id: str = "fastapi"


@app.post("/ask/verified", response_model=VerifiedAnswer, tags=["generation"])
def ask_verified(payload: VerifiedAskRequest, request: Request) -> VerifiedAnswer:
    """Opt-in static verification; legacy endpoints and defaults are unchanged."""
    registry = _get_registry()
    try:
        lock = registry.lock_for(payload.kb_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Knowledge base not found") from error

    from src.versioned_sources import resolve_legacy

    originals: dict[str, str] = {}

    def retrieve():
        with lock:
            kb = _knowledge_base_or_404(registry, payload.kb_id)
            searcher = (_get_hybrid_searcher() if kb.built_in else
                        _get_kb_hybrid_searcher(
                            registry, request.app.state.kb_service, payload.kb_id))
            rows = searcher.search(payload.question, top_k=payload.top_k).results
            rows, sources = resolve_legacy(registry.root / kb.id, rows)
            originals.update(sources)
            return rows

    return run_verified_qa(payload.question, retrieve, _get_llm_provider().generate,
                           policy=payload.policy, source_texts=originals)


app.include_router(make_router(lambda: _get_registry(), lambda: _get_llm_provider()))

app.include_router(evaluation_router)
