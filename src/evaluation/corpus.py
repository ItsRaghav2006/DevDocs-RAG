"""Pinned, byte-preserving documentation corpus acquisition and validation."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

SCHEMA_VERSION = "1.0"
FASTAPI_REVISION = "8322a4445a3b25acd9b26b61192571b2d92f9bcd"
FASTAPI_VERSION = "0.128.0"
FASTAPI_REPOSITORY = "https://github.com/fastapi/fastapi"
FASTAPI_FILES = {
    "docs/en/docs/tutorial/body.md": "2d0dfcbb598bc54b5a928a301ae61768131c73be",
    "docs/en/docs/tutorial/first-steps.md": "df8e91ecd4a1926c66d33d3d32356adf78ab8dcb",
    "docs/en/docs/tutorial/handling-errors.md": "0e43d7f6f173fba18994072a2a4c8fd1af4d32ed",
    "docs/en/docs/tutorial/path-params.md": "ea4307900c56f8b03ffd5f206cec861ef34ba85e",
    "docs/en/docs/tutorial/query-params.md": "3c9c225fb0c9b8bde5508cce45d7172784d1035c",
    "docs/en/docs/tutorial/response-model.md": "b287cdf50abab04596ae5d78e1eb5d0ab3d14ee6",
    "docs/en/docs/tutorial/dependencies/index.md": "d1116b2be00dd2e1807252f0c43c533e1971359d",
}


@dataclass(frozen=True)
class CorpusSpec:
    source: str
    version: str
    revision: str
    repository_url: str
    license_id: str
    license_url: str
    attribution: str
    files: dict[str, str]

    @property
    def corpus_id(self) -> str:
        return f"{self.source}-{self.version}-{self.revision}"


FASTAPI_SPEC = CorpusSpec(
    source="fastapi",
    version=FASTAPI_VERSION,
    revision=FASTAPI_REVISION,
    repository_url=FASTAPI_REPOSITORY,
    license_id="MIT",
    license_url=f"{FASTAPI_REPOSITORY}/blob/{FASTAPI_REVISION}/LICENSE",
    attribution="FastAPI contributors",
    files=FASTAPI_FILES,
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode()
    return hashlib.sha1(header + data).hexdigest()


def _safe_path(value: str) -> Path:
    path = PurePosixPath(value)
    parts = value.split("/")
    if (
        not value
        or path.is_absolute()
        or "\\" in value
        or any(
            part in {"", ".", ".."}
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part)
            or part.endswith(".")
            or PureWindowsPath(part).is_reserved()
            for part in parts
        )
        or path.suffix != ".md"
    ):
        raise ValueError(f"unsafe Markdown source path: {value!r}")
    return Path(*path.parts)


def validate_spec(spec: CorpusSpec) -> None:
    """Reject ambiguous or unpinned source definitions before any IO."""
    if not re.fullmatch(r"[a-z][a-z0-9-]*", spec.source):
        raise ValueError("source must be a safe slug")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", spec.version):
        raise ValueError("version must be a safe slug")
    if not re.fullmatch(r"[0-9a-f]{40}", spec.revision):
        raise ValueError("revision must be a full Git commit SHA")
    if not spec.files:
        raise ValueError("corpus must contain at least one file")
    if not all(
        [spec.repository_url.startswith("https://"), spec.license_id,
         spec.license_url.startswith("https://"), spec.attribution]
    ):
        raise ValueError("repository, license, and attribution are required")
    for path, blob in spec.files.items():
        _safe_path(path)
        if not re.fullmatch(r"[0-9a-f]{40}", blob):
            raise ValueError(f"invalid Git blob SHA for {path}")


def document_id(spec: CorpusSpec, source_path: str) -> str:
    _safe_path(source_path)
    return _sha256(f"{spec.source}\0{spec.revision}\0{source_path}".encode())


def raw_url(spec: CorpusSpec, source_path: str) -> str:
    _safe_path(source_path)
    return (
        f"https://raw.githubusercontent.com/{spec.repository_url.removeprefix('https://github.com/')}/"
        f"{spec.revision}/{source_path}"
    )


def _default_fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("source document exceeds 2 MB limit")
    return data


def _document_entry(spec: CorpusSpec, source_path: str, data: bytes) -> dict:
    expected_blob = spec.files[source_path]
    if _git_blob_sha1(data) != expected_blob:
        raise ValueError(f"upstream content does not match pinned blob: {source_path}")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"source is not UTF-8: {source_path}") from exc
    return {
        "document_id": document_id(spec, source_path),
        "source_path": source_path,
        "source_url": f"{spec.repository_url}/blob/{spec.revision}/{source_path}",
        "raw_url": raw_url(spec, source_path),
        "git_blob_sha1": expected_blob,
        "sha256": _sha256(data),
        "size_bytes": len(data),
        "line_count": len(data.splitlines()),
    }


def _manifest(spec: CorpusSpec, documents: list[dict]) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "corpus_id": spec.corpus_id,
        "source": spec.source,
        "documentation_version": spec.version,
        "source_revision": spec.revision,
        "repository_url": spec.repository_url,
        "license_id": spec.license_id,
        "license_url": spec.license_url,
        "attribution": spec.attribution,
        "documents": documents,
    }


def _json_bytes(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def corpus_directory(root: Path, spec: CorpusSpec) -> Path:
    validate_spec(spec)
    return root / spec.source / spec.version / spec.revision


def validate_corpus(root: Path, spec: CorpusSpec) -> dict:
    """Validate every source byte, provenance field, and deterministic manifest byte."""
    base = corpus_directory(root, spec)
    manifest_path = base / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    documents = []
    for source_path in sorted(spec.files):
        data = (base / "source" / _safe_path(source_path)).read_bytes()
        documents.append(_document_entry(spec, source_path, data))
    expected = _manifest(spec, documents)
    if manifest != expected or manifest_path.read_bytes() != _json_bytes(expected):
        raise ValueError("manifest does not match pinned corpus contents")
    return expected


def acquire_corpus(
    root: Path,
    spec: CorpusSpec = FASTAPI_SPEC,
    fetch: Callable[[str], bytes] = _default_fetch,
) -> dict:
    """Fetch a small pinned corpus into an isolated directory; existing data is validated."""
    destination = corpus_directory(root, spec)
    if destination.exists():
        return validate_corpus(root, spec)
    root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="corpus-", dir=root))
    try:
        documents = []
        for source_path in sorted(spec.files):
            data = fetch(raw_url(spec, source_path))
            if not isinstance(data, bytes) or len(data) > 2_000_000:
                raise ValueError(f"invalid or oversized source document: {source_path}")
            documents.append(_document_entry(spec, source_path, data))
            target = staging / "source" / _safe_path(source_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        manifest = _manifest(spec, documents)
        (staging / "manifest.json").write_bytes(_json_bytes(manifest))
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            return validate_corpus(root, spec)
        staging.replace(destination)
        return manifest
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def source_span(data: bytes, doc_id: str, start_line: int, end_line: int) -> dict:
    """Create a line-based evidence locator independent of any chunking scheme."""
    lines = data.splitlines(keepends=True)
    if start_line < 1 or end_line < start_line or end_line > len(lines):
        raise ValueError("invalid source line range")
    selection = b"".join(lines[start_line - 1 : end_line])
    digest = _sha256(selection)
    locator = _sha256(f"{doc_id}\0{start_line}\0{end_line}\0{digest}".encode())
    return {
        "span_id": locator,
        "document_id": doc_id,
        "start_line": start_line,
        "end_line": end_line,
        "sha256": digest,
    }
