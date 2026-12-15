# Final Phase 10 security remediation and release verdict

**CONDITIONALLY READY for a trusted local/self-hosted source release**, subject to
maintainer acceptance of the residual risks below. **Not security-cleared for public
or multi-tenant deployment.** No push, merge, tag, release or production deployment
was performed. Apache-2.0 remains unassigned pending ownership/permission confirmation.

## Approved remediation and reproducibility

All **27 artifacts / 194,340,661 bytes** matched their exact SHA-256 and size before
the successful installation build. Only approved binaries were downloaded. The
three previously approved cached wheels and existing local pure-Python test tools
were reused. Metadata/auth requests were not extra package/model/image downloads.
The original image and production data remain unchanged.

The isolated image uses CPU Torch 2.15.0+cpu, FAISS 1.10.0, NumPy 2.2.2,
Sentence Transformers 5.6.0, Transformers 5.10.0, Hub 1.5.0, FastAPI 0.133.0,
Starlette 1.3.1, multipart 0.0.31, pytest 9.0.3, filelock 4.3.0,
pip 26.2 and setuptools 84.1.0. `pip check` passed. The exact resolved Linux
set is in [constraints](../constraints/security-linux-py311.txt); it is not a
cross-platform lock. Hatchling is pinned to the already tested 1.33.0.

The test image was derived from the existing CPU image and built with networking
disabled. Nine approved Debian upgrades were installed and checked. The first
APT invocation failed before installation because `--no-download` mishandled local
package paths; using the verified local packages with dpkg and `apt-get check`
resolved it without further downloads. Raw logs stay under ignored Phase 10 data.

Future normal Docker builds retain pip caching and CPU-only Torch, apply the
Python constraints, request upgrades for the nine OS packages and fail if the
result is below the manifest's vendor security floors. Those exact floor checks
passed against the validated image. Dockerfile structure was checked using the
local base/built-in frontend, without pulling a new image. The official floating
Python base and mirror-resolved packages can change: a normal networked production
build must be scanned anew. It is not claimed byte-identical to the offline image.

Validated image: `devdocs-phase10-security:validated`;
`sha256:d4adfff547395d9e96e9175556f6f782b697a390c743acc5594e55f702d27f8c`.
Recorded size: 599,323,415 bytes, including test/build tooling.

## Actual verification

| Check | Result |
| --- | --- |
| Full patched Linux suite | **428 passed, 11 skipped, 3 warnings, 7.26 s** |
| Clean-source Linux suite | **428 passed, 11 skipped, 3 warnings, 6.84 s** |
| Patched-image sandbox tests | **22 passed, 35.83 s**; cleanup verified |
| Ruff and dependency consistency | Passed |
| Clean-source offline wheel build | Passed; imports resolved to the clean tree |
| Frontend lint and production build | Passed; initial JS 386.32 kB / 120.41 kB gzip |
| Edge integration | Lab, Chat layout and Documents loading suites passed against isolated API |
| Responsive routes | All seven pages passed at 768x1024 and 390x800; Chat down to 320x480 |
| Existing production data, read-only | Registry readable, 2 document records, 4 job records, 5 FAISS indexes validated |
| Compose, Git whitespace/integrity and scoped secret scan | Passed |
| Frontend audit | Zero reported npm vulnerabilities |

The 11 ordinary-suite skips require explicit Docker execution opt-in. The separate
22-test offline operator run enabled them and selected the patched local image;
assertions were not weakened. Test-only image/version overrides preserve testing
of older baselines without retagging production. No Docker socket entered the API.
Three third-party warnings concern httpx TestClient compatibility, AnyIO's alias,
and FAISS's NumPy namespace; no unapproved httpx2 package was installed.

## Model, retrieval and existing data compatibility

Real cached BGE-small and MiniLM models were compared sequentially, on CPU with
two threads, against the old 3.4.1/4.57.6 library baseline. On three synthetic
passages, document and query vectors remained normalized with 384 dimensions;
maximum embedding/query delta was **0.0**. Maximum reranker-score delta was **0.0**.
The patched embedder retrieved the same order from a baseline-written index.
A copied historical FastAPI index produced identical real hybrid top-three IDs
and scores (5.1180334, 2.6509335, 2.1922302). This is a bounded compatibility smoke,
not a general ranking-invariance theorem or new benchmark result.

Existing KB/index storage was mounted read-only for schema/index validation.
Original records, model cache, indexes and historical experiment outputs were
not rebuilt, migrated or changed. Historical benchmark software versions remain
part of their provenance; no baseline result was rewritten for the new libraries.

## Live-model limit and supported Windows workflow

Ollama was reachable and `qwen2.5:3b` is cached, but no model was resident.
Available host RAM was about 2.5 GiB after unrelated containers resumed. Standard
and verified live generations were deferred rather than forcing memory pressure,
altering generation settings or stopping unrelated services. Browser answers used
controlled provider responses, clearly separate from real retrieval/index checks.
The earlier 6.175-second live smoke is historical, not a new patched result.

Windows system Python lacks Torch while `.venv` contains it. A bounded native
probe confirmed OpenMP Error #15 when PyTorch's Intel runtime and FAISS's LLVM
runtime initialize in one process. No OS policy or runtime safety checks were
bypassed. Use isolated Linux Docker for authoritative backend verification; do
not set unsafe duplicate-runtime flags or remove native DLLs to hide the issue.

## Refreshed security scan and applicability

The approved database is dated **2026-12-14 13:06 UTC**. Raw output was retained
without ignore rules or severity suppression. Counts are package/advisory pairs,
not unique flaws or demonstrated exploits. See [machine-readable findings](security-validation-summary.json).

### Debian: 197 residual pairs, no listed fixes

**47 HIGH, 65 MEDIUM, 69 LOW, 16 UNKNOWN; zero CRITICAL OS pairs.** None has a
fixed version in the selected Debian feed. The HIGH pairs represent 11 distinct
IDs across these families:

| Family | Preconditions and application relevance | Disposition |
| --- | --- | --- |
| util-linux mount/nsenter (4 IDs) | Privileged local helpers, authorized fstab entries or operator cgroup/namespace operations; not an HTTP endpoint | No such workflow exposed; sandbox drops capabilities, forbids privilege gain and host mounts; reassess if adding shell access |
| libacl (1 ID) | Privileged pathname ACL operations with attacker-controlled symlinks | No ACL-setting API; KB path validation and generated filenames limit this surface; local-user risk remains |
| ncurses/infocmp (1 ID) | Crafted terminal-description input to CLI tooling | Application does not invoke infocmp; do not run untrusted terminal inputs in the image |
| SQLite (3 IDs) | Crafted FTS5 databases, session changesets or specific SQL operations | No SQLite KB store or SQLite upload support; default file locks are not the optional SQLite backend; future SQLite adoption requires review |
| systemd-homed (1 ID) | Logged-in homed-managed users and home records | API runs Uvicorn, not homed; library package association is not proof of a running vulnerable service |
| Perl Archive::Tar (1 ID) | Crafted archive size fields consumed by Perl tooling | No Perl archive ingestion path; keep untrusted archives out of operator tooling |

These are documented residual local-use risks, **not fixed vulnerabilities**.
No blanket waiver is given for the MEDIUM/LOW/UNKNOWN findings. Their inventory
remains available for vendor updates and deployment-specific review. Do not grant
privileged containers, public shell access, extra host mounts or multi-tenant use.
Removing essential libraries or endlessly upgrading unapproved packages is not
an appropriate substitute for applicability review.

### Python: 9 pip-vendored component pairs

**1 CRITICAL, 5 HIGH, 2 MEDIUM, 1 LOW.** The scanner reports bundled certifi
2026.6.17, msgpack 1.1.2, setuptools 70.3.0 and urllib3 2.7.0. Their exact versions
are listed in `pip/_vendor/vendor.txt`; the code is shipped with approved pip 26.2.
These are real bundled components, not simply false-positive stale package metadata.

The active standalone application versions are certifi 2026.10.23, setuptools
84.1.0 and urllib3 2.8.0; standalone msgpack is absent. The earlier reported
Sentence Transformers, multipart, pytest, Transformers, Starlette and filelock
findings were not reported against their patched active packages in this scan.

The critical certificate-store finding concerns pip's bundled TLS roots; msgpack
findings concern attacker-controlled cache/deserialization data; the setuptools
and urllib3 findings concern installer/build or network paths. The API never
invokes pip and local Ollama uses the existing provider. The validated installation
was offline using exact verified artifacts, with no untrusted cache/network input.

**Mitigations:** keep package installation an operator-only build step; use verified
wheels and the offline recipe for sensitive builds; do not run pip against untrusted
indexes, caches, archives or repositories; do not enable public package-install or
execution endpoints. A fresh networked build is **not** covered by the offline
security claim. The bundled CRITICAL finding requires explicit maintainer risk
acceptance for shipping this test image, or a separately reviewed future tooling
fix/removal. It is not an application-request exploit demonstrated by this audit.

## Genuine gates versus documented limitations

**No known functional regression remains in the executed suites.** Local source
release readiness is conditional on accepting the stated trusted-machine/offline
build assumptions. Genuine gates are:

1. Maintainer review/acceptance of the remaining image risks, especially bundled
   installer TLS components. No claim of a clean image or public-deployment safety.
2. A production image rebuild/rescan and separately authorized deployment before
   representing the running installation as patched. The existing service was untouched.
3. Confirm ownership/contribution permissions before assigning Apache-2.0. A
   source-available publication without a license is distinct from an Apache release.

A new live Ollama smoke when sufficient RAM is available, hosted CI after an
approved push, and GitHub visual review are outstanding acceptance checks, not
failing unit tests. Windows OpenMP support, no OCR, no authentication, single-process
storage and heuristic verification remain documented product limitations.

## CI automatic review and next review

A proposed CI step adding a large CPU PyTorch download outside this artifact set
was rejected by automatic approval review. **CI was left unchanged.** No workaround
or indirect CI edit was attempted. Applying that CI change needs separate approval;
it is not required to retain the successful local Linux validation.

All current changes are local. The completed README, eight diagrams and ten
screenshots are retained. No additional binary/model/image downloads, Phase 9
research, push, merge, tag, release publication or unrelated-service modification
occurred. Apache-2.0 remains unassigned. Review [the changelog](../CHANGELOG.md)
and [approved artifact manifest](security-remediation-manifest.json) before publication.

## Maintainer disposition for v1.1.0 source publication (December 15, 2026)

The maintainer explicitly accepted the documented non-blocking residual risks for
this trusted-local portfolio/research **source** release. This resolves the risk
acceptance gate above; it does not remove any scanner finding or approve public
hosting. No unresolved remotely exploitable HIGH/CRITICAL path was identified in
the supported request handlers during this review. Absence of an identified path
is not proof of absence, and privileged operator workflows remain outside scope.

The certificate-store advisory is real: [Debian's CVE-2026-144304 record](https://security-tracker.debian.org/tracker/CVE-2026-144304)
describes TLS interception through compromised CA intermediates. The affected
copy in the retained scan is pip's vendor bundle, not the patched standalone
application certifi. The API does not run package installation. Do not mistake
this scope distinction for safe arbitrary networked pip use. [MessagePack's advisory](https://github.com/advisories/GHSA-6v7p-g79w-8964)
requires unpacking untrusted input and reusing a failed unpacker; no such API
path uses pip's copy. [The util-linux vendor advisory](https://github.com/util-linux/util-linux/security/advisories/GHSA-m25x-3hj9-m26f)
requires privileged mount-helper/hook conditions, which the API does not expose.
The family-by-family review above remains the disposition of all reported HIGHs;
there is no blanket waiver for other deployments or future code paths.

The previous scan is retained as dated evidence, not a new vulnerability-free
attestation. No further remediation, dependency download or scan suppression was
performed. Licensing is unchanged and no project-wide grant is assigned. The
owner authorized publication without assigning Apache-2.0. Post-fix live Ollama
regression is deferred for RAM constraints as disclosed in the release notes.
