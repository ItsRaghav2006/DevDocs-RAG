"""Eligibility checks for fenced Python examples. The container is the security boundary."""
import ast
import re
from dataclasses import dataclass

from src.generation.claims import extract_claims

ALLOWED_IMPORTS = frozenset({
    "__future__", "collections", "dataclasses", "datetime", "decimal", "enum",
    "fastapi", "functools", "itertools", "json", "math", "operator", "pydantic",
    "re", "statistics", "typing",
})
BLOCKED_NAMES = frozenset({
    "open", "exec", "eval", "compile", "input", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "breakpoint", "help", "exit", "quit", "resource",
})
_REQUIREMENT = re.compile(r"^\s*#\s*requires:\s*(\w+)\s*==\s*([\w.+-]+)\s*$", re.M)


@dataclass(frozen=True)
class CodeBlock:
    claim_id: str
    language: str
    code: str


def code_blocks(answer: str) -> list[CodeBlock]:
    blocks = []
    for claim in extract_claims(answer):
        if claim.kind != "code":
            continue
        tag = re.match(r"[`~]{3,}\s*([^\s`~]*)", claim.text.splitlines()[0])
        language = ((tag[1] if tag else "") or "python").lower()
        blocks.append(CodeBlock(claim.claim_id, language, claim.content))
        if claim.parse_notes:
            blocks[-1] = CodeBlock(claim.claim_id, "incomplete", claim.content)
    return blocks


def analyze(block: CodeBlock) -> tuple[str, str, list[str], dict[str, str]]:
    if block.language not in {"py", "python", "python3", "fastapi"}:
        return "unsupported", "unsupported_language_or_incomplete_fence", [], {}
    try:
        tree = ast.parse(block.code)
    except (SyntaxError, ValueError, RecursionError):
        return "unsupported", "incomplete_pseudocode_or_invalid_python", [], {}
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level or not node.module:
                return "unsupported", "relative_import", [], {}
            imports.add(node.module.split(".")[0])
        if (isinstance(node, ast.Name) and
            (node.id in BLOCKED_NAMES or node.id.startswith("__") and node.id != "__name__")
            or isinstance(node, ast.Attribute) and node.attr.startswith("_")):
            return "unsafe", "restricted_python_operation", sorted(imports), {}
        if isinstance(node, ast.Constant) and node.value is Ellipsis:
            return "unsupported", "ellipsis_placeholder", sorted(imports), {}
    requirements = {}
    for name, version in _REQUIREMENT.findall(block.code):
        name = name.lower()
        if name in requirements and requirements[name] != version:
            return "unsupported", "conflicting_version_requirements", sorted(imports), {}
        requirements[name] = version
    if imports-ALLOWED_IMPORTS:
        restricted = {"os", "sys", "socket", "subprocess", "ctypes", "pathlib", "importlib"}
        status = "unsafe" if imports & restricted else "dependency_unavailable"
        return status, "import_outside_allowlist", sorted(imports), requirements
    if not tree.body or all(isinstance(n, ast.Pass) for n in tree.body):
        return "unsupported", "empty_or_placeholder", sorted(imports), requirements
    return "eligible", "eligible_python", sorted(imports), requirements
