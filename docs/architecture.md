# Architecture and workflows

These diagrams describe the implemented release branch. Solid paths describe
current components; labels identify experimental or offline-only paths. They do
not imply that all policies are enabled by default. See [setup](setup.md),
[API contracts](api.md), and the [security boundary](security.md).

## 1. Complete system

```mermaid
flowchart TB
    UI[React, TypeScript and Vite] --> API[FastAPI on loopback]
    API --> Registry[KnowledgeBaseRegistry]
    Registry --> Records[DocumentStore and JobStore]
    Records --> Worker[Bounded process-local JobWorker]
    Worker --> Indexer[KnowledgeBaseIndexer]
    Indexer --> KBFiles[Per-KB processed chunks and index generations]
    API --> Retrieval[Vector, hybrid or experimental versioned BM25]
    KBFiles --> Retrieval
    Retrieval --> Generation[Ollama and grounding]
    Generation --> Verification[Optional claim checks and correction]
    API --> Snapshots[Immutable source snapshots]
    Snapshots --> Verification
    API --> Catalog[Bounded read-only Lab summaries]
    HF[Persistent Hugging Face cache] --> Retrieval
    HF --> Indexer
    Offline[Offline experiment and execution CLIs] --> Reports[Saved research artifacts]
    Reports --> Projection[Validated sanitized report projection]
    Projection --> Catalog
```

Frontend service modules use typed HTTP contracts. Ordinary Chat uses Ollama;
the verified path uses `run_verified_qa`. Versioned snapshot retrieval uses BM25
and does not filter the production FAISS index. The API has no Docker socket.

## 2. Ingestion and indexing

```mermaid
flowchart LR
    Upload[Upload to writable KB] --> Validate[Filename, extension and byte limits]
    Validate --> Hash[SHA-256 and same-KB duplicate check]
    Hash --> Store[Original file and persistent records]
    Store --> Job[Queued job]
    Job --> Worker[Bounded worker and per-KB lock]
    Worker --> Extract[TXT, Markdown, text PDF or DOCX extraction]
    Extract --> Chunk[Fixed baseline or opt-in structured chunks]
    Chunk --> Embed[BGE normalized embeddings]
    Embed --> Staging[New FAISS generation and metadata]
    Staging --> Check[Counts, dimensions and model checks]
    Check --> Publish[Safe generation publication]
    Publish --> Ready[Ready records and reloaded searcher]
    Worker --> Failure[Persistent failure details on error]
```

The original fixed chunker remains a baseline. Structured chunks add section,
parent, hash, line and character metadata; selecting a strategy requires a
compatible index. No release operation rebuilds existing user indexes.
See [structure-aware chunking](structure-aware-chunking.md).

## 3. Hybrid retrieval and reranking

```mermaid
flowchart LR
    Query[Query] --> Dense[Cached BGE query embedding]
    Query --> Sparse[BM25 tokens]
    Dense --> FAISS[Normalized IndexFlatIP candidates]
    Sparse --> BM25[Keyword candidates]
    FAISS --> RRF[Reciprocal rank fusion]
    BM25 --> RRF
    RRF --> Budget[Candidate budget]
    Budget --> CE[MiniLM cross-encoder]
    CE --> Results[Ranked chunks and timings]
    FAISS -. opt-in .-> Trace[Bounded diagnostics]
    BM25 -. opt-in .-> Trace
    RRF -. opt-in .-> Trace
    CE -. opt-in .-> Trace
```

Offline adaptive, recovery and selective-reranking controllers reuse these
components, with heuristic routing, strict budgets and explicit fallbacks.
They are not additional browser-selectable live adaptive endpoints.
See [tracing](retrieval-tracing.md), [adaptive retrieval](adaptive-retrieval.md),
[recovery](retrieval-recovery.md), and [selective reranking](selective-reranking.md).

## 4. Standard question answering

```mermaid
flowchart LR
    Ask[Question and selected KB] --> Search[Existing hybrid search]
    Search --> Sources[Ordered passages and source list]
    Sources --> Prompt[Question plus untrusted evidence]
    Prompt --> LLM[Local Ollama]
    LLM --> Validate[Citation validation]
    Validate -->|Usable grounded output| Answer[Answer and matching source markers]
    Validate -->|Repairable missing citations| Retry[One bounded citation retry]
    Retry --> ValidateAgain[Validate again]
    ValidateAgain --> Answer
    ValidateAgain --> Refuse[Unanswerable or service error]
    Validate -->|Invalid or insufficient| Refuse
```

Retrieval and generation share the standard answer request budget; retries do
not grant an unlimited new budget. The UI keeps sources distinct from pending
generation and displays timeout, missing-index and network states separately.

## 5. Verified answer, correction and abstention

```mermaid
flowchart TB
    Retrieval[Retrieved chunks and independently resolved originals] --> Context[Budgeted context and provenance]
    Context --> Draft[Ollama draft]
    Draft --> Claims[Extract claims and map citations]
    Claims --> Checks[Source hashes, ranges, identifiers and heuristic support]
    Checks -->|All extracted claims pass| Full[Full answer: static checks only]
    Checks -->|Repairable and budget remains| Correct[Targeted bounded correction]
    Correct --> Reverify[Reverify and preserve supported claims]
    Reverify --> Full
    Reverify --> Partial[Reverified supported subset if policy permits]
    Checks -->|Supported subset and policy permits| Partial
    Checks -->|Missing evidence or provenance| Abstain[Explicit abstention and reasons]
    Reverify -->|No safe improvement| Abstain
```

`full` means passing the implemented checks, not proven semantic truth.
Correction loops and new unsupported claims are rejected. See
[verified answers](verified-answer-pipeline.md) and [context](context-optimization.md).

## 6. Version-aware retrieval and comparison

```mermaid
flowchart LR
    Original[Intact upload or explicit source text] --> Snapshot[Immutable hash-checked snapshot]
    Metadata[Library, version, release and revision] --> Snapshot
    Request[Explicit edition or comparison request] --> Scope[Resolve available unambiguous editions]
    Snapshot --> Scope
    Scope -->|Unavailable or ambiguous| Unavailable[Explain selection failure]
    Scope --> BM25[BM25 separately within each edition]
    BM25 --> Verify[Verified answers with per-edition citations]
    Snapshot --> Diff[Same-document hash and line-count comparison]
    Verify --> Compare[Separate edition groups; no mixed numbering]
```

Version ordering alone never proves compatibility or deprecation. Snapshot
integrity does not authenticate the operator's upstream identity claim.
See [version-aware RAG and migration](version-aware-rag.md).

## 7. Executable verification and sandbox

```mermaid
flowchart LR
    Saved[Saved answer, evidence and operator checks] --> Authorize[Offline CLI explicit authorization]
    Authorize --> AST[Python fence extraction and AST eligibility]
    AST -->|Unsafe or unsupported| Report[Structured unavailable or failure report]
    AST --> Inspect[Inspect existing compatible local image]
    Inspect --> Isolate[Disposable non-root Docker container]
    Isolate --> Limits[No network or mounts; read-only; dropped caps; resource limits]
    Limits --> Run[Trusted bootstrap then snippet and checks]
    Run --> Kill[Deadline termination and exact-container cleanup]
    Kill --> Report
    Report --> Optional[Optional bounded correction, claim checks and same tests]
```

AST checks do not establish isolation. The trusted Docker bootstrap independently
checks controls. No Docker API, socket, image download or code-execution endpoint
is exposed through FastAPI. See [sandbox threat model](executable-code-verification.md).

## 8. Evaluation and benchmarking

```mermaid
flowchart LR
    Frozen[Pinned corpus and benchmark manifests] --> Validate[Validate IDs, hashes, splits and judgments]
    Validate --> Runner[Offline runner and isolated research indexes]
    Config[Models, seed, budgets and configuration] --> Runner
    Runner --> Strategies[BM25, dense, hybrid and experimental policies]
    Strategies --> Metrics[Defined retrieval metrics and per-query failures]
    Strategies --> Cost[Response and settled latency, CPU and available RSS]
    Metrics --> Raw[Raw JSON, CSV, Markdown and provenance]
    Cost --> Raw
    Raw --> Project[Sanitized bounded LabReport projection]
    Project --> Lab[Read-only Evaluation Lab and export]
```

Held-out evaluation requires explicit authorization. Missing metrics remain
undefined. Human labels are independent of system checks; AI-assisted annotations
are provisional. Historical results are preserved, not recomputed for release.
