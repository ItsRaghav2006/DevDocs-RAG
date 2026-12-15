> Current status: see [final security validation](phase10-security-final.md). Earlier results and approval text below are retained as historical records.

> Update: the three approved patches have now been tested. See [remediation results](phase10-remediation-results.md) for current results and newly found transitive blockers. Earlier findings below are historical.

# Security audit and deployment boundaries

Audit date: 2026-12-14. This is a scoped repository/dependency audit, not a
penetration test or security certification. **Unresolved dependency advisories
block an unqualified release recommendation.** No exploit was executed.

## Dependency findings

`npm audit` initially reported ten findings (one critical, nine moderate).
A compatible `npm audit fix --ignore-scripts` changed only the existing dependency
graph within declared ranges: 18 package changes, one addition, two removals.
The final audit reports **zero known npm vulnerabilities**. Application dependencies
and framework choices were not replaced. Lint, build and all three Edge regressions
passed afterward. This is a point-in-time advisory result, not a safety guarantee.

Primary PyPI JSON metadata for all 13 exact direct/runtime and development pins
was checked without installing packages. It identifies these unresolved findings:

| Pin | Finding and applicability | Required follow-up |
| --- | --- | --- |
| `sentence-transformers==3.4.1` | Critical local-model loader trust bypass: attacker-controlled model directories can execute custom Python even with `trust_remote_code=False` | Patched upstream in 5.6.0. Requires explicit major-upgrade review and model/index/ranking compatibility regression; protect the trusted cache meanwhile |
| `python-multipart==0.0.20` | Multiple parser CPU/availability and parser-differential advisories; some multipart header/preamble paths are relevant to FastAPI uploads | Review and test a patched pin covering all advisories; latest listed fix boundary is 0.0.31 |
| `pytest==9.0.2` (dev only) | UNIX temporary-directory handling advisory | Review a patched development pin, at least 9.0.3 |

Primary details: [Sentence Transformers advisory](https://github.com/advisories/GHSA-jhr6-gm9c-rqjv),
[multipart header parsing](https://github.com/advisories/GHSA-pp6c-gr5w-3c5g),
[multipart preamble parsing](https://github.com/advisories/GHSA-mj87-hwqh-73pj),
[pytest temporary directories](https://github.com/advisories/GHSA-6w46-j5rx-g56g).
The multipart arbitrary-write advisory requires non-default `UPLOAD_DIR` and
`UPLOAD_KEEP_FILENAME=True`; this application does not configure that storage
path. Its own generated internal filenames do not eliminate parser-level DoS.
The direct `parse_form` negative-length advisory is also a distinct interface
from Starlette's streaming multipart parser. Do not equate every package advisory
with a demonstrated exploit in this application.

No backend versions were silently upgraded: full exact-version Linux verification
was unavailable after reboot, and the model loader fix is a major change. A complete
transitive Python/OS image scan remains outstanding. Unlisted direct pins having no
PyPI-reported advisories does not establish that their full dependency graph is safe.

## Existing controls and residual exposure

- **Local access:** Compose publishes only `127.0.0.1:8000`. There is no authentication,
  authorization, tenant isolation, TLS termination, or rate limiting. CORS is not
  authentication. A trusted local machine is required; do not expose the API publicly.
- **Uploads:** filename/path checks, UUID internal filenames, extension restrictions,
  SHA-256 duplicate detection, default 10 MiB file cap, per-KB locking and atomic JSON
  replacement are implemented. Compressed document complexity and parser work can
  exceed compressed file size; the byte limit is not a complete extraction-work budget.
- **Storage:** registry and worker coordination is process-local. One API process
  is assumed. Multiple processes/containers sharing these files are unsupported.
  Back up persistent KB directories and retain index generations before maintenance.
- **Model trust:** use trusted cached model snapshots. Do not load unreviewed local
  model directories. Production Docker has no GPU requirement but runs as root;
  a non-root deployment needs a separately tested mount/permissions migration.
- **Prompts and claims:** retrieved passages are untrusted data, never system
  instructions. Citation and claim checks constrain output but do not prove
  prompt-injection resistance, semantic entailment, completeness, or source truth.
- **Provenance:** hashes and source ranges establish local correspondence, not
  upstream authorship. Operator-supplied library/revision labels remain assertions.
  Unresolvable legacy originals produce conservative verification failures.
- **Diagnostics:** API traces omit content and fingerprint identifiers, are bounded
  in memory/output, and are not persisted. Fingerprints are pseudonyms, not encryption.
- **Evaluation Lab:** restricted report IDs, schema validation, a configured root,
  linked-path rejection, at most 40 catalog entries and 2 MiB per report. No request
  supplies a filesystem path. Sanitized aggregates are shipped, not raw external datasets.
- **Markdown:** React Markdown renders with raw HTML disabled; no `rehype-raw`.
  Source citation links preserve the response's mapping and remain keyboard usable.
- **Execution:** offline explicit authorization only; no API execution route or
  Docker socket mount. Disposable non-root containers have no host mounts/network,
  read-only root, dropped capabilities and bounded time/CPU/RAM/process/output.
  Independent bootstrap checks fail closed. Shared-kernel/runtime escape remains
  a residual risk. See [the full threat model](executable-code-verification.md).
- **Timeouts:** browser cancellation alone does not prove synchronous inference
  stopped. Bounded admission, resource controllers, request deadlines and settled
  cost reporting prevent presenting response latency as all computational work.

## Repository hygiene and publication

Runtime KBs, indexes, downloaded weights, raw research, wheelhouses, logs, caches
and `.env` variants are excluded; `.env.example` remains eligible. Screenshots use
isolated demonstration data. Release source and examples are scanned without
printing any secret values. No project license is assigned by this audit.
See [third-party notices](third-party-notices.md) for dependency and dataset terms.

## Before publication

1. Approve/test patched backend pins and inspect the complete Python/OS dependency tree.
2. Re-run isolated Linux regression and explicitly authorized Docker sandbox tests.
3. Verify hosted CI and the eight Mermaid diagrams in GitHub's renderer.
4. Choose a project license or retain an explicit no-license status.
5. Review the [release acceptance checklist](phase10-release-audit.md#manual-acceptance-checklist).
