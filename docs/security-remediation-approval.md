> Current status: see [final security validation](phase10-security-final.md). Earlier results and approval text below are retained as historical records.

# Consolidated Phase 10 dependency approval

Status: **awaiting one consolidated download/install approval**. No proposed binary
updates have been downloaded or installed. Release HEAD remains `f918247`.

## Exact scope

Approve **27 artifacts totaling 194,340,661 bytes**
(185.34 MiB): 17 Python wheels, 9 Debian packages, and one
pinned vulnerability-database layer. The [machine-readable manifest](security-remediation-manifest.json)
contains every exact version, source URL, SHA-256 and byte count.

| Package | Version | Scope | Bytes | SHA-256 |
| --- | --- | --- | ---: | --- |
| coverage | `7.18.0` | development | 222,287 | `b4f867fe47373534b6caed43cbe3882a0f14766aa272e448a1cfc78595538185` |
| fastapi | `0.133.0` | production | 104,787 | `0a78878483d60702a1dde864c24ab349a1a53ef4db6b6f74f8cd4a2b2bc67d2f` |
| filelock | `4.3.0` | production | 244,553 | `f933f39f7e01249a4a49b9abab30edc6d4b874624c3de5dd0b0d137aa8adb979` |
| httpcore | `1.0.9` | production | 78,784 | `2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55` |
| httpx | `0.28.1` | production | 73,517 | `d909fcccc110f8c7faf814ca82a9a4d816bc5a6dbfea25d6591d6985b8ba59ad` |
| huggingface-hub | `1.5.0` | production | 596,261 | `c9c0b3ab95a777fc91666111f3b3ede71c0cdced3614c553a64e98920585c4ee` |
| markdown-it-py | `4.3.0` | production | 96,951 | `7aa1511a46c39138de78d9eba92ce47e63124d8003fc98b3a351909e04239efa` |
| mdurl | `0.1.2` | production | 9,979 | `84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8` |
| pip | `26.2` | build/tooling | 1,816,475 | `931c303696af6fa3417112103b1cad26890e5a07eccb5b99783700e33f2b8aad` |
| pytest-cov | `7.0.0` | development | 22,424 | `3b8e9558b16cc1479da72058bdecf8073661c7f57f7d3c5f22a1c23507f2d861` |
| rich | `15.0.0` | production | 310,654 | `33bd4ef74232fb73fe9279a257718407f169c09b78a87ad3d296f548e27de0bb` |
| ruff | `0.14.13` | development | 13,859,207 | `4acdf009f32b46f6e8864af19cbf6841eaaed8638e65c8dac845aea0d703c841` |
| setuptools | `84.1.0` | build/tooling | 819,380 | `5231689c6ac8156cd155cfb98c3fd6fb252c3e7e9bd3d78b64d3c55f132624c9` |
| shellingham | `1.5.4` | production | 9,755 | `7ecfff8f2fd72616f7481040475a65b2bf8af90a56c89140852d1120324e8686` |
| starlette | `1.3.1` | production | 73,632 | `c7372aae11c3c3f26a42df7bd626cec2f47d03483d261d369516a615a53714c6` |
| transformers | `5.10.0` | production | 10,923,423 | `eae143e46d8e521da604bc4fdc45af7dd90e96eacbbc27f68d2754150aa5175a` |
| typer | `0.29.3` | production | 121,082 | `1fd37275046faecc86caa2e0e313978c10db71533fc0fe1a48f4e03a60efc23c` |
| libc-bin | `2.41-12+deb13u6` | container OS | 640,492 | `dd40c7d860e114b554160c0c2834b91dd2d8f01d0ed20c7c429621aee15dd3b0` |
| libc6 | `2.41-12+deb13u6` | container OS | 2,852,508 | `e9bb3497fa0def62266ef6300d07ce830ef52d52922352723417d3719ef87f0e` |
| libzstd1 | `1.5.7+dfsg-1+deb13u1` | container OS | 304,140 | `23a6f8a774d5dceda5f759b4ecdcdd652dfbefbf8271912e6a7ab0ee3250dc75` |
| libssl3t64 | `3.5.10-1~deb13u1` | container OS | 2,472,404 | `0637cf06d62cb22ef7b285b2e9b43a2ad6c27efcd6cc477e4b17115ded573031` |
| openssl | `3.5.10-1~deb13u1` | container OS | 1,524,276 | `e525d011b6f9911b831260b9204e421c0fc1c3bf007b0070d4928ee7f7f4b890` |
| openssl-provider-legacy | `3.5.10-1~deb13u1` | container OS | 325,656 | `15c713d20c7a6793d71cd1fc701410d4dd263ca4dd993361387dce1d48bb0bda` |
| login.defs | `1:4.17.4-2+deb13u1` | container OS | 186,196 | `5573474d7bdfab60b27abdb6cbd5c5d4bf898e86d17fd8956eed6a4ebf1a4246` |
| passwd | `1:4.17.4-2+deb13u1` | container OS | 1,228,272 | `e7f364ab275542ba9cfdf0c6bec9276fbac3ef6fe27d3a65674bd29ba3d32096` |
| zlib1g | `1:1.3.dfsg+really1.3.1-1+deb13u1` | container OS | 88,720 | `8c27c342230503b73dfde629642c3b352e87b554e06d60cf58772f236a305ceb` |
| trivy-db | `sha256:a40b73b40eebcc684930eda334c92e24212be95f1ad252c714208d8a47c0832b` | security scanner database | 155,334,846 | `8f02319e1f55f4d237bd29ebdb225283308a14a754738d7dd48d335a6b78f85e` |

## Compatibility and minimum change rationale

- FastAPI 0.128.0 forbids Starlette >=0.51.0. Published minor-release metadata shows
  0.129?0.132 still cap Starlette below 1.0; 0.133.0 permits patched 1.3.1.
  This is the smallest verified minor-line update, not a claim that every historical
  patch release was exhaustively searched. Full API/upload/TestClient regression is required.
- Transformers 5.10.0 is the highest listed fix boundary in the earlier findings.
  It requires Hub >=1.5; choose 1.5.0, not latest 1.33.0. Existing tokenizers 0.22.2
  satisfies its <=0.23.0 bound. CPU Torch, FAISS, NumPy and cached model identities stay unchanged.
- Hub 1.5 adds HTTPX and Typer dependency paths. HTTPX/httpcore and CLI rendering
  packages are dependency requirements, not a new application framework or hosted LLM.
- Ruff, pytest-cov and coverage supply the already-declared complete development checks.
  Pip/setuptools update build tooling; they are not exposed as API features.
- Debian APT simulation accepts all nine exact upgrades: **9 upgraded, 0 newly installed,
  0 removed**. No apt update or package installation was performed in the live image.
- The refreshed scanner database is needed because the cached DB was last updated
  2026-12-11 and expired its next-update time on 2026-12-12. It is scanner data, not an app dependency.
- No CUDA wheels, models, images or unlisted package payloads are part of this approval.

## Audit coverage, severity and applicability

The prior resolved Linux inventory, declared development/build requirements, all
active proposed Python dependency bounds and 88 Debian OS packages were inspected.
Metadata-only closure validation passes. All proposed Python versions have no
reported advisories in primary PyPI version metadata at this check; this is not
a post-install security clearance. The final actual tree and fresh scanner DB
must be audited after approval. Frontend npm audit was zero in the preceding run;
frontend dependencies have not changed. Bundled/native libraries and the CPython
interpreter are not comprehensively cleared by the Debian/PyPI scan alone.

The offline scan of the **old existing image** reported 283 OS package/advisory
pairs: 57 HIGH, 117 MEDIUM, 92 LOW and 17 UNKNOWN; there were no CRITICAL OS
pairs in that scan. It also found 58 Python package/advisory pairs, including
previously fixed source pins absent from that old image. Counts are not unique CVEs,
not verified exploits, and not results for the proposed patched environment.

| Finding family | Applicability and release impact |
| --- | --- |
| Starlette parsing/resource exhaustion | Production upload/form boundary; high priority and coupled FastAPI migration |
| Transformers loading/training/custom generation | Some high/critical records involve Trainer or custom generation, not BGE inference; update package and retest rather than claiming all paths are reachable |
| filelock | Cache/locking boundary; platform and attacker-writable-path conditions vary; patch applies without assuming every record is exploitable |
| pip/setuptools | Build/install or local tooling exposure; lower direct request exposure, but relevant to reproducible image supply chain |
| Debian libc/OpenSSL/zlib/zstd/login tools | Production native/runtime and OS tools; apply available vendor fixes and re-scan |
| Unfixed Debian findings | Multiple HIGH records remain in util-linux-related libraries/tools, ncurses, SQLite, systemd/udev, Perl and libacl; no blanket waiver or zero-vulnerability claim |

Some records have no fixed version. Whether the affected interface is invoked
by this API, requires local access, or is vendor-accepted needs per-advisory review.
Do not delete essential OS packages or bypass security checks merely to lower counts.

## Primary references

- [FastAPI 0.133.0 requirements](https://pypi.org/pypi/fastapi/0.133.0/json)
- [Transformers 5.10.0 requirements/advisories](https://pypi.org/pypi/transformers/5.10.0/json)
- [Starlette form limits advisory](https://github.com/advisories/GHSA-82w8-qh3p-5jfq)
- [Transformers Trainer advisory](https://github.com/advisories/GHSA-69w3-r845-3855)
- [Transformers custom-generation advisory](https://github.com/advisories/GHSA-x9r9-c232-4q39)
- [Setuptools legacy-install advisory](https://github.com/advisories/GHSA-xmj3-9gf7-h52w)
- [Filelock metadata and advisory list](https://pypi.org/pypi/filelock/4.2.4/json)
- [Pip metadata and advisory list](https://pypi.org/pypi/pip/24.0/json)
- [Debian security repository](https://security.debian.org/debian-security/dists/trixie-security/)

## Authorized-next-step proposal

After approval: verify every binary hash, stage only these artifacts in a disposable
production-equivalent image derived from the exact local CPU image, apply Debian
updates with APT dependency/signature checks, install the constrained Python set,
and run pip consistency plus current database audits. Use isolated KB/index storage
and read-only models. Stop on missing dependencies, unexpected downloads or failed
compatibility. Do not change unrelated services or the production deployment.

Then run full Linux regression, Docker sandbox enforcement/cleanup, old-index and
model/ranking parity, affected browser workflows, clean-checkout build/import checks
and standard/verified Ollama smoke where RAM permits. Record numerical differences
and assess remaining findings before assigning a verdict or committing remediation.

Existing README, diagrams, screenshots, data and indexes stay preserved. Apache-2.0
is not assigned; ownership/contribution permission remains a separate confirmation.
No push, merge, tag or publication is authorized.
