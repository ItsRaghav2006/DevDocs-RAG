"""Opt-in Markdown blocks, section parents and exact source-slice child chunks."""
from __future__ import annotations

import hashlib
import json
import re
from bisect import bisect_right
from dataclasses import asdict, dataclass, field

from src.ingestion.chunker import Chunk, ChunkingConfig, count_tokens
from src.ingestion.parser import _stable_id


@dataclass(frozen=True)
class StructureChunkingConfig(ChunkingConfig):
    strategy: str = field(default="structure", init=False)
    schema_version: str = field(default="1.0", init=False)
    token_counter: str = field(default="whitespace", init=False)

    def to_dict(self) -> dict:
        return asdict(self)


def stable_id(*values: object) -> str:
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class StructuredChunk(Chunk):
    parent_id: str
    source_start_char: int
    source_end_char: int
    source_start_line: int
    source_end_line: int
    source_sha256: str
    source_token_offsets: list[list[int]]
    block_kinds: list[str]
    split_reason: str | None
    chunking: dict


@dataclass
class ParentSection:
    parent_id: str
    parent_section_id: str | None
    heading_path: list[str]
    source_start_line: int
    source_end_line: int
    source_start_char: int
    source_end_char: int
    child_chunk_ids: list[str] = field(default_factory=list)
    doc_id: str = ""
    source: str = ""
    source_sha256: str = ""
    text: str = ""


@dataclass
class StructuredDocument:
    parents: list[ParentSection]
    chunks: list[StructuredChunk]


@dataclass(frozen=True)
class Block:
    start: int
    end: int
    kind: str
    parent: str
    path: tuple[str, ...]
    fragment: bool = False


def chunk_markdown(content: str, source: str, config: StructureChunkingConfig | None = None,
                   doc_id: str | None = None) -> StructuredDocument:
    config = config or StructureChunkingConfig()
    source = source.replace("\\", "/")
    doc_id = doc_id or _stable_id(source)
    source_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    lines = content.splitlines(keepends=True)
    starts, offset = [], 0
    for line in lines:
        starts.append(offset)
        offset += len(line)

    def line_number(position: int) -> int:
        return bisect_right(starts, position)

    root_id = stable_id(doc_id, source_hash, "root")
    parents = [ParentSection(root_id, None, [], 1, max(1, len(lines)), 0, len(content))]
    stack: list[tuple[int, ParentSection]] = []
    blocks: list[Block] = []
    current_id, path = root_id, ()
    index = 0
    while index < len(lines):
        raw = lines[index]
        if not raw.strip():
            index += 1
            continue
        start = index
        syntax = raw.lstrip("\ufeff") if index == 0 else raw
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", syntax.rstrip("\r\n"))
        heading = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*$", syntax)
        setext = (index+1 < len(lines) and
                  re.fullmatch(r" {0,3}(=+|-+)\s*", lines[index+1].rstrip("\r\n")))
        if index == 0 and syntax.strip() == "---":
            closing = next((i for i in range(1, len(lines))
                            if lines[i].strip() in {"---", "..."}), None)
            index = closing+1 if closing is not None else len(lines)
            kind = "front_matter"
        elif fence:
            marker = fence.group(1)
            index += 1
            while index < len(lines):
                close = re.fullmatch(r" {0,3}" + re.escape(marker[0]) +
                                     "{" + str(len(marker)) + r",}\s*", lines[index].rstrip("\r\n"))
                index += 1
                if close:
                    break
            kind = "code"
        elif heading or setext:
            level = len(heading.group(1)) if heading else (1 if "=" in lines[index+1] else 2)
            title = (re.sub(r"[ \t]+#+[ \t]*$", "", heading.group(2)).strip()
                     if heading else raw.strip())
            while stack and stack[-1][0] >= level:
                _, finished = stack.pop()
                finished.source_end_char = starts[index]
                finished.source_end_line = index
            path = tuple(stack[-1][1].heading_path if stack else []) + (title,)
            parent = ParentSection(stable_id(doc_id, source_hash, starts[index], "section"),
                                   stack[-1][1].parent_id if stack else root_id, list(path),
                                   index+1, len(lines), starts[index], len(content))
            parents.append(parent)
            stack.append((level, parent))
            current_id = parent.parent_id
            index += 1 if heading else 2
            kind = "heading"
        else:
            def classify(line: str) -> str:
                if line.startswith(("    ", "\t")):
                    return "indented_code"
                if re.match(r"^\s*(?:[-+*]|\d+[.)])\s", line):
                    return "list"
                if "|" in line:
                    return "table"
                return "paragraph"

            kind = classify(raw)
            index += 1
            while index < len(lines) and lines[index].strip():
                following = lines[index]
                if re.match(r"^ {0,3}(?:#{1,6}\s|`{3,}|~{3,})", following):
                    break
                if index+1 < len(lines) and re.fullmatch(r" {0,3}(=+|-+)\s*", lines[index+1]):
                    break
                next_kind = classify(following)
                if next_kind != kind and not (kind == "list" and following.startswith("  ")):
                    break
                index += 1
        end = starts[index] if index < len(lines) else len(content)
        blocks.append(Block(starts[start], end, kind, current_id, path))

    def fragments(block: Block) -> list[Block]:
        tokens = list(re.finditer(r"\S+", content[block.start:block.end]))
        if len(tokens) <= config.chunk_size:
            return [block]
        pieces, first = [], 0
        while first < len(tokens):
            last = min(first+config.chunk_size, len(tokens))
            begin = block.start if first == 0 else block.start+tokens[first].start()
            line_start = content.rfind("\n", block.start, begin)+1
            if line_start >= block.start and not content[line_start:begin].strip():
                begin = line_start
            end = block.end if last == len(tokens) else block.start+tokens[last].start()
            # Prefer complete source lines. Token windows are the final oversized-line fallback.
            boundary = content.rfind("\n", begin, end)
            if last < len(tokens) and boundary >= begin:
                count = sum(t.end()+block.start <= boundary+1 for t in tokens[first:last])
                if count:
                    last = first+count
                    end = boundary+1
            pieces.append(Block(begin, end, block.kind, block.parent, block.path, True))
            if last == len(tokens):
                break
            first = max(first+1, last-config.chunk_overlap)
        return pieces

    chunks: list[StructuredChunk] = []

    def emit(group: list[Block]) -> None:
        if not group:
            return
        start, end = group[0].start, group[-1].end
        text = content[start:end]
        if not text.strip():
            return
        chunks.append(StructuredChunk(
            chunk_id=stable_id(doc_id, source_hash, config.to_dict(), start, end),
            doc_id=doc_id, source=source, heading_path=list(group[0].path), text=text,
            token_count=count_tokens(text), parent_id=group[0].parent,
            source_start_char=start, source_end_char=end, source_start_line=line_number(start),
            source_end_line=line_number(max(start, end-1)), source_sha256=source_hash,
            source_token_offsets=[[start+t.start(), start+t.end()]
                                  for t in re.finditer(r"\S+", text)],
            block_kinds=list(dict.fromkeys(b.kind for b in group)),
            split_reason="oversized_"+group[0].kind if group[0].fragment else None,
            chunking=config.to_dict(),
        ))

    group: list[Block] = []
    for block in blocks:
        if count_tokens(content[block.start:block.end]) > config.chunk_size:
            emit(group)
            group = []
            for piece in fragments(block):
                emit([piece])
            continue
        if group and (group[0].parent != block.parent or
                      count_tokens(content[group[0].start:block.end]) > config.chunk_size):
            emit(group)
            overlap: list[Block] = []
            if group[0].parent == block.parent:
                for old in reversed(group):
                    candidate = [old]+overlap
                    if (count_tokens(content[old.start:candidate[-1].end]) <= config.chunk_overlap
                            and count_tokens(content[old.start:block.end]) <= config.chunk_size):
                        overlap = candidate
                    else:
                        break
            group = overlap
        group.append(block)
    emit(group)
    for parent in parents:
        parent.doc_id, parent.source, parent.source_sha256 = doc_id, source, source_hash
        parent.text = content[parent.source_start_char:parent.source_end_char]
    by_id = {parent.parent_id: parent for parent in parents}
    for chunk in chunks:
        by_id[chunk.parent_id].child_chunk_ids.append(chunk.chunk_id)
    return StructuredDocument(parents, chunks)


def chunking_contract(records: list[dict]) -> dict:
    """Validate a homogeneous versioned chunk family; unlabeled rows remain legacy."""
    legacy = {"strategy": "fixed", "schema_version": "legacy"}
    contracts = []
    for record in records:
        contract = record.get("chunking", legacy)
        if not isinstance(contract, dict):
            raise ValueError("chunking configuration must be an object")
        if contract != legacy:
            if contract.get("strategy") != "structure" or contract.get("schema_version") != "1.0":
                raise ValueError("unsupported chunking strategy/version")
            expected = StructureChunkingConfig(
                contract.get("chunk_size", 0), contract.get("chunk_overlap", -1)
            ).to_dict()
            if contract != expected:
                raise ValueError("invalid chunking configuration")
        contracts.append(contract)
    if any(contract != contracts[0] for contract in contracts[1:]):
        raise ValueError("mixed chunking configurations are incompatible")
    return dict(contracts[0]) if contracts else legacy
