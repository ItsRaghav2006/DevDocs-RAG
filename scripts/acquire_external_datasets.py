"""Acquire approved external artifacts at pinned revisions with upstream hash checks."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from src.evaluation.research_index import canonical_bytes, digest

REPOSITORIES = {
    "BeIR/scifact": "b3b5335604bf5ee3c4447671af975ea25143d4f5",
    "BeIR/scifact-qrels": "2938d17dc3b09882fdb8c12bbbe2e2dc0e75a029",
    "CoIR-Retrieval/stackoverflow-qa-queries-corpus": "c3489d969c2ee1c8dc07dc70566c0f92db99848e",
    "CoIR-Retrieval/stackoverflow-qa-qrels": "33d4a6f7f40e230708ff418f37444caa1b9767fc",
}
EVALUATORS = {
    "beir": ("beir-cellar/beir", "ef83d29307061c65d04b035b4f4e7c18bd8374af",
             "beir/retrieval/evaluation.py"),
    "coir": ("CoIR-team/coir", "89d0e769c18f0576a766072ba1071d4e04cca3dd",
             "coir/beir/retrieval/evaluation.py"),
}


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "DevDocs-RAG-research"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(50_000_001)
    if len(data) > 50_000_000:
        raise ValueError("approved artifact exceeds acquisition size limit")
    return data


def store_file(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"existing file differs: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".acquire-")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def acquire(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    records = []
    for repository, revision in REPOSITORIES.items():
        metadata_url = f"https://huggingface.co/api/datasets/{repository}/tree/{revision}?recursive=true"
        metadata = json.loads(fetch(metadata_url))
        prefix = repository.replace("/", "--")
        store_file(root / "raw" / prefix / "tree.json", canonical_bytes(metadata))
        for item in metadata:
            if item["type"] != "file" or item["path"] == ".gitattributes":
                continue
            filename = item["path"]
            if filename.startswith("/") or ".." in filename.split("/") or "\\" in filename:
                raise ValueError("unsafe upstream path")
            url = f"https://huggingface.co/datasets/{repository}/resolve/{revision}/{filename}"
            path = root / "raw" / prefix / filename
            data = path.read_bytes() if path.is_file() else fetch(url)
            if len(data) != item["size"]:
                raise ValueError(f"upstream size mismatch: {filename}")
            if "lfs" in item:
                if digest(data) != item["lfs"]["oid"]:
                    raise ValueError(f"upstream SHA-256 mismatch: {filename}")
            else:
                blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
                if blob != item["oid"]:
                    raise ValueError(f"upstream Git blob mismatch: {filename}")
            store_file(path, data)
            records.append({
                "repository": repository, "revision": revision, "source_url": url,
                "path": path.relative_to(root).as_posix(),
                "size_bytes": len(data), "sha256": digest(data),
                "upstream_git_blob": item["oid"],
                "upstream_lfs_sha256": item.get("lfs", {}).get("oid"),
            })
    for name, (repository, revision, filename) in EVALUATORS.items():
        for kind, source_path in (("evaluation.py", filename), ("LICENSE", "LICENSE")):
            url = f"https://raw.githubusercontent.com/{repository}/{revision}/{source_path}"
            path = root / "raw/evaluators" / name / kind
            data = path.read_bytes() if path.is_file() else fetch(url)
            store_file(path, data)
            records.append({
                "repository": repository, "revision": revision, "source_url": url,
                "path": path.relative_to(root).as_posix(),
                "size_bytes": len(data), "sha256": digest(data),
            })
    manifest = {
        "schema_version": "1.0", "acquired_at": datetime.now(UTC).isoformat(),
        "files": records,
        "licenses": {
            "scifact": {
                "declared": "CC-BY-SA-4.0",
                "attribution": "SciFact authors and BEIR dataset maintainers",
                "source": f"https://huggingface.co/datasets/BeIR/scifact/blob/{REPOSITORIES['BeIR/scifact']}/README.md",
            },
            "stackoverflow": {
                "declared": "CC-BY-SA-3.0 (CoIR paper declaration)",
                "attribution": "Original Stack Overflow contributors and CoIR dataset authors",
                "source": "https://aclanthology.org/2025.acl-long.1072.pdf#page=9",
                "limitation": (
                    "Hub license field absent; native exports may omit original post URLs"
                ),
            },
        },
    }
    manifest_path = root / "acquisition.json"
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_bytes())
        if previous["files"] != records:
            raise ValueError("acquisition manifest differs from the existing artifact inventory")
        return previous
    store_file(manifest_path, canonical_bytes(manifest))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/research/external/frozen-v1"))
    args = parser.parse_args()
    allowed = (Path(__file__).resolve().parents[1] / "data/research/external").resolve()
    if allowed not in args.root.resolve().parents:
        raise ValueError("acquisition root must be below data/research/external")
    manifest = acquire(args.root)
    print(f"Verified {len(manifest['files'])} pinned source files")


if __name__ == "__main__":
    main()
