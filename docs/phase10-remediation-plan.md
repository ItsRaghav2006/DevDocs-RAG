> Update: the three approved patches have now been tested. See [remediation results](phase10-remediation-results.md) for current results and newly found transitive blockers. Earlier findings below are historical.

# Phase 10 security remediation checkpoint

Status: prepared, not installed or validated. Base commit: `1b94000`.
No Docker startup, dependency installation, model inference, or release publication
has been performed in this remediation step.

## Minimum proposed pins

| Package | Current release pin | Proposed patch boundary | Wheel bytes |
| --- | --- | --- | ---: |
| sentence-transformers | 3.4.1 | 5.6.0 | 596,411 |
| python-multipart | 0.0.20 | 0.0.31 | 29,996 |
| pytest | 9.0.2 | 9.0.3 | 375,249 |

All three proposed versions have no reported vulnerabilities in their primary
PyPI version metadata at this check. This is not a complete transitive security
clearance. The reported fixes are verified against upstream advisories linked
in [the security audit](security.md). The proposed wheel total is 1,001,656 bytes.
Hashes and metadata are preserved locally in the ignored Phase 10 audit directory.
Downloads and installation require explicit approval.

Sentence Transformers 5.6.0 permits Python >=3.10, Torch >=1.11, NumPy >=1.20,
and Transformers >=4.41,<6. The existing Python 3.11, Torch 2.15.0+cpu,
NumPy 2.2.2 and Transformers 4.57.6 satisfy those declared bounds. No change to
Torch, FAISS, NumPy, model identities or index format is proposed. This establishes
metadata compatibility only. CrossEncoder score defaults, embedding equivalence,
cache loading and existing-index interoperability require real-model regression.
If a further package is needed, stop and request approval rather than resolving
an unrestricted dependency upgrade.

## Environment diagnosis

System Python has no Torch; the repository `.venv` has CPU Torch 2.15.0.
The earlier missing-Torch failures used the former interpreter. The `.venv`
contains FAISS's LLVM OpenMP DLL, Torch's Intel OpenMP DLL, and sklearn's Microsoft
OpenMP DLL. The recorded native abort occurs at `faiss.omp_set_num_threads` after
Torch configuration. Multiple native runtimes are a plausible explanation, not a
proven root cause. No security protection or duplicate-runtime safety check has
been disabled. Authoritative regression must use the isolated Linux environment.
The installed `.venv` multipart version is 0.0.33, different from the declared
0.0.20 release pin; passing local upload tests cannot validate that older pin.

Docker Desktop is stopped. Historical startup resumed 13 unrelated containers
through restart policies. Current policies cannot be enumerated through a stopped
daemon. Approval must cover this potential side effect before startup. Do not
manually stop unrelated containers. Use isolated data, a read-only model cache,
an existing compatible local image, and exact temporary sandbox containers.

## Validation after approval

1. Inspect containers, images, package versions, memory and cache mounts after startup.
2. Download only the three approved wheels and verify their exact SHA-256 digests.
3. Install in a disposable Linux test environment, not host Python or production.
4. Check dependency consistency and the full installed dependency advisory inventory.
5. Run full backend regression and explicitly enabled sandbox/isolation/cleanup tests.
6. Verify pinned cached embeddings, hybrid retrieval, cross-encoder ordering/scores,
   existing index loading and one bounded real Ollama request on isolated data.
7. Repeat clean-source packaging, Git integrity and credential/artifact checks.
8. Update measured results and commit only after authoritative validation passes.

## License recommendation

Recommend **Apache-2.0** for original project code because it includes an explicit
patent grant and notice provisions suitable for a reusable developer/ML tool.
MIT is a simpler alternative if that is the maintainer's preference. Neither is
assigned here. The maintainer must confirm ownership/contributor permission.
See the [Apache license](https://www.apache.org/licenses/LICENSE-2.0).

A project license does not relicense dependencies, models or documentation.
Retain the existing FastAPI MIT notice. Preserve applicable Apache/BSD/MIT notices
when distributing libraries/images, check copyleft/source obligations for bundled
components, and retain model-card terms for separately downloaded weights.
Do not redistribute external StackOverflowQA rows without resolving post-level
attribution; CC BY-SA dataset materials have attribution and share-alike obligations.
Keep external payloads out of the release. See [notices](third-party-notices.md)
and the [CC BY-SA terms](https://creativecommons.org/licenses/by-sa/4.0/).
A full dependency/image notice inventory remains part of Linux validation.
