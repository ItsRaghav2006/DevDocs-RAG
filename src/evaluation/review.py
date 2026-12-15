"""Standalone loopback benchmark review application with atomic decision storage."""

from __future__ import annotations

import hashlib
import html
import json
import os
import secrets
import tempfile
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from src.evaluation.corpus import FASTAPI_SPEC, corpus_directory, source_span, validate_corpus
from src.evaluation.pilot import validate_pilot_snapshot
from src.evaluation.schemas import BenchmarkDataset


class ReviewSession:
    """One reviewer and one immutable dataset, served by a single local process."""

    def __init__(self, dataset: Path, corpus_root: Path, records: Path) -> None:
        raw = dataset.read_bytes()
        self.dataset = BenchmarkDataset.model_validate_json(raw)
        validate_pilot_snapshot(self.dataset)
        manifest = validate_corpus(corpus_root, FASTAPI_SPEC)
        base = corpus_directory(corpus_root, FASTAPI_SPEC) / "source"
        self.documents = {doc["document_id"]: doc for doc in manifest["documents"]}
        self.sources = {
            key: (base / doc["source_path"]).read_bytes() for key, doc in self.documents.items()
        }
        self.excerpts: dict[str, str] = {}
        for query in self.dataset.queries:
            for span in query.evidence_spans:
                source = self.sources[span.document_id]
                locator = source_span(source, span.document_id, span.start_line, span.end_line)
                if locator["span_id"] != span.span_id or locator["sha256"] != span.source_sha256:
                    raise ValueError("evidence does not match the pinned source")
                lines = source.decode("utf-8").splitlines()
                self.excerpts[span.span_id] = "\n".join(lines[span.start_line - 1:span.end_line])
        self.records = records
        self.token = secrets.token_urlsafe(32)
        self.identity = {
            "dataset_id": self.dataset.dataset_id,
            "dataset_version": self.dataset.dataset_version,
            "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        }
        self.decisions: dict[str, dict[str, str]] = {}
        self.load()

    def load(self) -> None:
        """Resume only records bound to this exact snapshot."""
        records = self.records
        if records.exists():
            saved = json.loads(records.read_bytes())
            if saved.get("dataset") != self.identity:
                raise ValueError("review records belong to a different dataset snapshot")
            for query_id, decision in saved["decisions"].items():
                self._validate(
                    query_id, decision["decision"], decision["notes"], decision["reviewer"]
                )
            self.decisions = saved["decisions"]

    def _validate(self, query_id: str, decision: str, notes: str, reviewer: str) -> None:
        if query_id not in {query.query_id for query in self.dataset.queries}:
            raise ValueError("unknown query")
        if decision not in {"Accept", "Revise", "Reject"}:
            raise ValueError("choose Accept, Revise, or Reject")
        if not reviewer.strip() or len(reviewer) > 100:
            raise ValueError("reviewer name is required and limited to 100 characters")
        if len(notes) > 20_000 or (decision != "Accept" and not notes.strip()):
            raise ValueError(
                "Revise and Reject require notes; notes are limited to 20000 characters"
            )

    def save(self, query_id: str, decision: str, notes: str, reviewer: str) -> None:
        self._validate(query_id, decision, notes, reviewer)
        updated = dict(self.decisions)
        updated[query_id] = {
            "decision": decision, "notes": notes, "reviewer": reviewer.strip(),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        self.records.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=self.records.parent, prefix=".review-")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump({"dataset": self.identity, "decisions": updated}, stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.records)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        self.decisions = updated

    def page(self, split: str, position: int, message: str = "") -> str:
        queries = [query for query in self.dataset.queries if query.split == split]
        if not queries or position < 0 or position >= len(queries):
            raise ValueError("invalid split or position")
        query = queries[position]
        saved = self.decisions.get(query.query_id, {})
        escape = html.escape
        done = sum(item.query_id in self.decisions for item in queries)
        reference = chr(10).join(query.reference_answers) or "Abstain: missing evidence"
        parts = [
            '<!doctype html><html lang="en"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width">',
            "<title>DevDocs benchmark review</title><style>",
            "body{font:17px system-ui;max-width:960px;margin:2rem auto;padding:0 1rem}",
            "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eee;padding:1rem}",
            "textarea{width:100%;min-height:8rem}table{border-collapse:collapse}",
            "td,th{border:1px solid #999;padding:.4rem}a,button,input{margin:.3rem}",
            "</style><h1>Provisional benchmark review</h1>",
            '<nav><a href="/?split=dev">Development</a>'
            '<a href="/?split=test">Held-out test</a></nav>',
            f"<p>{escape(split)} progress {done}/{len(queries)} recorded. "
            f"Total {len(self.decisions)}/50. Item {position + 1}/{len(queries)}.</p>",
            f"<p role=\"status\">{escape(message)}</p>",
            f"<h2>{escape(query.query_id)} — {escape(query.category)}</h2>",
            f"<p>{escape(query.question)}</p>",
            f"<p>Answerable within corpus: {query.answerable}</p><h3>Reference answer</h3>",
            f"<pre>{escape(reference)}</pre>",
            "<h3>Supporting evidence</h3>",
        ]
        for span in query.evidence_spans:
            doc = self.documents[span.document_id]
            parts.extend([
                f"<p>{escape(doc['source_path'])}, lines {span.start_line}–{span.end_line}"
                f" (required: {span.required})</p>",
                f"<pre>{escape(self.excerpts[span.span_id])}</pre>",
            ])
        parts.append("<h3>Document judgments</h3><table><tr><th>Document</th><th>Grade</th></tr>")
        for judgment in query.relevance_judgments:
            path = self.documents[judgment.document_id]["source_path"]
            parts.append(f"<tr><td>{escape(path)}</td><td>{judgment.grade}</td></tr>")
        parts.extend([
            '</table><form method="post" action="/decision">',
            f'<input type="hidden" name="token" value="{self.token}">',
            f'<input type="hidden" name="split" value="{split}">',
            f'<input type="hidden" name="position" value="{position}">',
            f'<input type="hidden" name="query_id" value="{query.query_id}">',
            '<p><label>Reviewer <input name="reviewer" required maxlength="100" value="'
            + escape(saved.get("reviewer", ""), quote=True) + '"></label></p><fieldset>',
            "<legend>Reviewer decision</legend>",
        ])
        for decision in ("Accept", "Revise", "Reject"):
            checked = " checked" if saved.get("decision") == decision else ""
            parts.append(f'<label><input type="radio" name="decision" value="{decision}"'
                         f'{checked} required>{decision}</label>')
        parts.extend([
            '</fieldset><label>Reviewer notes<textarea name="notes" maxlength="20000">'
            + escape(saved.get("notes", "")) + "</textarea></label>",
            "<button>Save decision</button></form><nav>",
        ])
        for index in range(len(queries)):
            marker = "*" if queries[index].query_id in self.decisions else ""
            parts.append(f'<a href="/?split={split}&position={index}">{index + 1}{marker}</a>')
        return "".join(parts) + "</nav></html>"


def serve(session: ReviewSession, port: int) -> None:
    """Serve on loopback using an unguessable form token and escaped source text."""

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status: int, page: str) -> None:
            data = page.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                             "frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            try:
                params = parse_qs(self.path.partition("?")[2])
                self.respond(200, session.page(params.get("split", ["dev"])[0],
                                              int(params.get("position", ["0"])[0])))
            except (ValueError, KeyError) as exc:
                self.respond(400, html.escape(str(exc)))

        def do_POST(self) -> None:
            try:
                if self.path != "/decision":
                    raise ValueError("unknown action")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 100_000:
                    raise ValueError("invalid request size")
                params = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
                def get(key: str) -> str:
                    return params[key][0]
                if not secrets.compare_digest(get("token"), session.token):
                    raise ValueError("invalid form token")
                split, position = get("split"), int(get("position"))
                session.page(split, position)
                expected = [q for q in session.dataset.queries if q.split == split][position]
                if get("query_id") != expected.query_id:
                    raise ValueError("question does not match page")
                session.save(get("query_id"), get("decision"), get("notes"), get("reviewer"))
                self.respond(200, session.page(split, position, "Decision saved."))
            except (ValueError, KeyError, OSError) as exc:
                self.respond(400, html.escape(str(exc)))

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Review at http://127.0.0.1:{port} — Ctrl+C to stop")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
