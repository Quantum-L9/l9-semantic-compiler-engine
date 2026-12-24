"""Candidate-only hardening for exact-revision canonical authority inputs.

This module does not change the v1 ``CanonicalAuthority``. Git objects are read
through the existing identity-verifying object store, never the working tree.
The parser preflight rejects ambiguous keys, YAML merges and unsafe alias graphs
before the legacy parser constructs values. Limits intentionally fail closed;
they are implementation bounds, not canonical grammar or admission decisions.
"""

from __future__ import annotations

import json
import math
import re
import struct
import zlib
from pathlib import Path
from typing import Any

import yaml
from yaml.events import (
    AliasEvent,
    MappingEndEvent,
    MappingStartEvent,
    SequenceEndEvent,
    SequenceStartEvent,
)
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from .errors import (
    InvalidSpec,
    RevisionMismatch,
    SemanticCompilerError,
    UnresolvedReference,
)
from .loader import load_document_bytes
from .registry import (
    DEFAULT_COMPILER_MANIFEST_PATH,
    AuthorityIdentity,
    CanonicalAuthority,
    CanonicalDocument,
    ResolvedSource,
    _GitObjectStore,
)

__all__ = [
    "CandidateCanonicalAuthority",
    "safe_candidate_blob_at",
    "strict_candidate_preflight",
]

# Enforced on every candidate authority document and both parsing approaches.
MAX_DOCUMENT_BYTES = 4 * 1024 * 1024
MAX_EVENTS = 250_000
MAX_NODES = 100_000
MAX_DEPTH = 96
MAX_EXPANDED_NODES = 200_000
MAX_ALIASES = 25_000
MAX_TREE_BYTES = 16 * 1024 * 1024
_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_STR_TAG = "tag:yaml.org,2002:str"
_MERGE_TAG = "tag:yaml.org,2002:merge"


def _invalid_path(path: Any, *, context: str) -> None:
    raise UnresolvedReference(
        "unsafe or non-normalized candidate repository path",
        diagnostics=(
            {"path": path, "context": context}
            if type(path) is str
            else {"path_type": type(path).__name__, "context": context}
        ),
    )


def _path(path: Any, *, context: str = "artifact") -> str:
    """Check the raw spelling, before PurePosixPath or any other normalization."""
    if (
        type(path) is not str
        or not path
        or path != path.strip()
        or path.startswith("/")
        or "\\" in path
        or ":" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
        or any(part in ("", ".", "..") for part in path.split("/"))
    ):
        _invalid_path(path, context=context)
    try:
        path.encode("utf-8")
    except UnicodeError:
        _invalid_path(path, context=context)
    return path


def safe_candidate_blob_at(store: _GitObjectStore, tree: str, path: str) -> bytes:
    """Read one verified regular-file blob at *tree* and the exact raw *path*.

    Every traversed tree is fully checked for malformed or duplicate entry
    names. Intermediate entries must be directories, and the leaf must be a
    regular file. Missing objects, paths, and unsafe modes raise typed errors;
    this function never uses ``blob_at`` or falls back to a checkout.
    ``store`` must be the identity-verifying ``_GitObjectStore`` implementation.
    """
    path = _path(path)
    if not isinstance(tree, str) or _SHA1.fullmatch(tree) is None:
        raise UnresolvedReference(
            "invalid Git tree identity", diagnostics={"tree": tree}
        )
    try:
        current = tree
        parts = path.split("/")
        for index, part in enumerate(parts):
            kind, content = store.read(current)
            if kind != b"tree":
                raise UnresolvedReference(
                    "candidate path traverses a non-tree object",
                    diagnostics={"path": path},
                )
            if len(content) > MAX_TREE_BYTES:
                raise UnresolvedReference(
                    "candidate Git tree exceeds the supported limit",
                    diagnostics={"path": path},
                )
            wanted = part.encode("utf-8")
            seen: set[bytes] = set()
            found: tuple[bytes, str] | None = None
            pos = 0
            while pos < len(content):
                space = content.find(b" ", pos)
                nul = content.find(b"\0", space + 1) if space >= 0 else -1
                if space <= pos or nul <= space + 1 or nul + 21 > len(content):
                    raise UnresolvedReference(
                        "malformed candidate Git tree", diagnostics={"path": path}
                    )
                mode, name = content[pos:space], content[space + 1 : nul]
                if (
                    any(char not in b"01234567" for char in mode)
                    or b"/" in name
                    or name in (b".", b"..")
                    or name in seen
                ):
                    raise UnresolvedReference(
                        "ambiguous or malformed candidate Git tree entry",
                        diagnostics={"path": path},
                    )
                seen.add(name)
                if name == wanted:
                    found = (mode, content[nul + 1 : nul + 21].hex())
                pos = nul + 21
            if found is None:
                raise UnresolvedReference(
                    "candidate artifact absent at the authority revision",
                    diagnostics={"path": path},
                )
            mode, current = found
            if index < len(parts) - 1:
                if mode not in (b"40000", b"040000"):
                    raise UnresolvedReference(
                        "candidate path has an unsafe intermediate Git mode",
                        diagnostics={"path": path, "mode": mode.decode("ascii")},
                    )
            elif mode not in (b"100644", b"100755"):
                raise UnresolvedReference(
                    "candidate path is not a regular Git blob",
                    diagnostics={"path": path, "mode": mode.decode("ascii")},
                )
        kind, content = store.read(current)
        if kind != b"blob":
            raise UnresolvedReference(
                "candidate regular-file entry does not name a blob",
                diagnostics={"path": path},
            )
        return content
    except SemanticCompilerError:
        raise
    except (
        OSError,
        ValueError,
        TypeError,
        UnicodeError,
        IndexError,
        OverflowError,
        RecursionError,
        struct.error,
        zlib.error,
    ) as exc:
        raise UnresolvedReference(
            "candidate Git object cannot be safely read",
            diagnostics={"path": path, "reason": type(exc).__name__},
        ) from None


def _bad(message: str, path: str, **found: Any) -> None:
    raise InvalidSpec(message, diagnostics={"path": path, **found})


def _yaml_preflight(text: str, path: str, max_depth: int, max_aliases: int) -> Any:
    # Event-level bounds apply before composing a graph or constructing any values.
    depth = aliases = count = 0
    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        count += 1
        if count > MAX_EVENTS:
            _bad("candidate YAML event limit exceeded", path)
        if isinstance(event, (MappingStartEvent, SequenceStartEvent)):
            depth += 1
            if depth > max_depth:
                _bad("candidate YAML depth limit exceeded", path)
        elif isinstance(event, (MappingEndEvent, SequenceEndEvent)):
            depth -= 1
        elif isinstance(event, AliasEvent):
            aliases += 1
            if aliases > max_aliases:
                _bad("candidate YAML alias limit exceeded", path)

    # compose represents aliases as shared nodes, without expanding merge keys or
    # constructing values. Check semantic keys, cycles, expansion cost and the
    # alias-expanded depth before passing anything to a constructor.
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    if root is None:
        _bad("empty candidate document", path)
    active: set[int] = set()
    memo: dict[int, tuple[int, int]] = {}

    def visit(node: Node, depth: int) -> tuple[int, int]:
        if depth > max_depth:
            _bad("candidate YAML alias-expanded depth limit exceeded", path)
        ident = id(node)
        if ident in active:
            _bad("candidate YAML contains a recursive alias", path)
        if ident in memo:
            work, height = memo[ident]
            if depth + height - 1 > max_depth:
                _bad("candidate YAML alias-expanded depth limit exceeded", path)
            return work, height
        if len(memo) + len(active) >= MAX_NODES:
            _bad("candidate YAML node limit exceeded", path)
        active.add(ident)
        children: list[Node] = []
        if isinstance(node, MappingNode):
            keys: set[str] = set()
            for key, value in node.value:
                if key.tag == _MERGE_TAG:
                    _bad("candidate YAML merge keys are unsupported", path)
                if not isinstance(key, ScalarNode) or key.tag != _STR_TAG:
                    _bad("candidate mapping keys must be strings", path)
                try:
                    key.value.encode("utf-8")
                except UnicodeError:
                    _bad("candidate mapping key is not valid UTF-8", path)
                if key.value in keys:
                    _bad(
                        "candidate mapping contains duplicate semantic keys",
                        path,
                        key=key.value,
                        line=key.start_mark.line + 1,
                    )
                keys.add(key.value)
                children.extend((key, value))
        elif isinstance(node, SequenceNode):
            children.extend(node.value)
        elif not isinstance(node, ScalarNode):
            _bad("unsupported candidate YAML node", path)
        work = height = 1
        for child in children:
            child_work, child_height = visit(child, depth + 1)
            work += child_work
            height = max(height, 1 + child_height)
            if work > MAX_EXPANDED_NODES:
                _bad("candidate YAML alias expansion limit exceeded", path)
        active.remove(ident)
        memo[ident] = (work, height)
        return work, height

    visit(root, 1)
    # The ordinary SafeLoader is deliberate: after the graph proof above there
    # are no mappings for its merge/duplicate behavior to silently reinterpret.
    return yaml.safe_load(text)


def _json_preflight(text: str, path: str, max_depth: int) -> Any:
    # Bound structure *before* json.loads builds containers. JSON has no aliases
    # or merge expansion. String contents are skipped while counting syntax.
    stack: list[str] = []
    count = 0
    i = 0
    while i < len(text):
        char = text[i]
        if char.isspace() or char in ",:":
            i += 1
            continue
        count += 1
        if count > MAX_EVENTS or count > MAX_NODES * 2:
            _bad("candidate JSON node/event limit exceeded", path)
        if char == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                i += 1
            if i >= len(text):
                _bad("malformed candidate JSON string", path)
            i += 1
        elif char in "[{":
            stack.append(char)
            if len(stack) > max_depth:
                _bad("candidate JSON depth limit exceeded", path)
            i += 1
        elif char in "]}":
            if not stack or (stack.pop(), char) not in (("[", "]"), ("{", "}")):
                _bad("malformed candidate JSON nesting", path)
            i += 1
        else:
            start = i
            while i < len(text) and not text[i].isspace() and text[i] not in '{}[],:"':
                i += 1
            if i == start:
                _bad("malformed candidate JSON", path)
    if stack:
        _bad("malformed candidate JSON nesting", path)

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if type(key) is not str or key in result:
                _bad(
                    "candidate mapping contains duplicate semantic keys",
                    path,
                    key=str(key),
                )
            try:
                key.encode("utf-8")
            except UnicodeError:
                _bad("candidate mapping key is not valid UTF-8", path)
            result[key] = value
        return result

    return json.loads(text, object_pairs_hook=pairs)


def strict_candidate_preflight(
    path: str,
    raw: bytes,
    *,
    max_depth: int | None = None,
    max_aliases: int | None = None,
) -> Any:
    """Return a strictly preflighted representation of exact YAML/JSON bytes.

    Raises ``InvalidSpec`` for ambiguity, unsupported constructs, malformed
    documents and configured resource limits. Parsing dispatch matches the
    legacy loader: only ``.json`` selects JSON; all other suffixes select YAML.
    The representation is suitable for comparison with the legacy parse; it
    does not establish document schema, source ownership or admission.

    The limits are those of a catalog. A document whose schema states its own maximum passes that
    one, with room for one level more, so that the schema's rule is what refuses it.
    """
    max_depth = MAX_DEPTH if max_depth is None else max_depth
    max_aliases = MAX_ALIASES if max_aliases is None else max_aliases
    if type(raw) is not bytes or len(raw) > MAX_DOCUMENT_BYTES:
        _bad(
            "candidate document exceeds supported byte limit or is not bytes", str(path)
        )
    try:
        text = raw.decode("utf-8")
        result = (
            _json_preflight(text, str(path), max_depth)
            if Path(path).suffix.lower() == ".json"
            else _yaml_preflight(text, str(path), max_depth, max_aliases)
        )
        if result is None:
            _bad("empty candidate document", str(path))
        return result
    except SemanticCompilerError:
        raise
    except (
        ValueError,
        TypeError,
        UnicodeError,
        OverflowError,
        RecursionError,
        yaml.YAMLError,
        # PyYAML scalar constructors raise these for explicitly tagged scalars.
        KeyError,
        AttributeError,
        IndexError,
    ) as exc:
        raise InvalidSpec(
            "candidate document is malformed or unsupported",
            diagnostics={"path": str(path), "reason": type(exc).__name__},
        ) from None


def _same_value(left: Any, right: Any) -> bool:
    """Compare values and types without expanding shared alias subgraphs."""
    pending = [(left, right)]
    seen: set[tuple[int, int]] = set()
    while pending:
        a, b = pending.pop()
        if type(a) is not type(b):
            return False
        if isinstance(a, dict):
            pair = (id(a), id(b))
            if pair in seen:
                continue
            seen.add(pair)
            if list(a) != list(b):
                return False
            pending.extend((value, b[key]) for key, value in a.items())
        elif isinstance(a, (list, tuple)):
            pair = (id(a), id(b))
            if pair in seen:
                continue
            seen.add(pair)
            if len(a) != len(b):
                return False
            pending.extend(zip(a, b))
        elif isinstance(a, float) and math.isnan(a) and math.isnan(b):
            continue
        elif a != b:
            return False
    return True


def _inspect_declared_paths(document: Any, path: str, schema: str | None) -> None:
    """Inspect only the explicit path-bearing fields used by the authority."""
    if not isinstance(document, dict):
        return
    if schema == "l9.generic-compiler-manifest/v1":
        requires = document.get("requires")
        if isinstance(requires, dict):
            for key, values in requires.items():
                if not isinstance(values, list):
                    raise UnresolvedReference(
                        "manifest requirements must be path lists",
                        diagnostics={"path": path, "field": key},
                    )
                for value in values:
                    _path(value, context=f"requires.{key}")
    if document.get("artifact_id") == "l9.compiler/generic@1":
        inputs = document.get("inputs")
        if not isinstance(inputs, dict):
            raise UnresolvedReference("compiler contract inputs must be a mapping")
        sources = inputs.get("canonical_sources")
        if not isinstance(sources, dict):
            raise UnresolvedReference(
                "compiler contract canonical_sources must be a mapping"
            )
        _path(sources.get("registry"), context="inputs.canonical_sources.registry")
        for key in ("profiles", "catalogs"):
            values = inputs.get(key)
            if values is None and key == "catalogs":
                continue
            if not isinstance(values, list):
                raise UnresolvedReference(
                    "compiler contract input paths must be a list",
                    diagnostics={"field": key},
                )
            for value in values:
                _path(value, context=f"inputs.{key}")
    classes = document.get("source_classes")
    if classes is not None and not isinstance(classes, dict):
        raise UnresolvedReference(
            "source_classes must be a mapping", diagnostics={"path": path}
        )
    if isinstance(classes, dict):
        for source_class, entry in classes.items():
            if isinstance(entry, dict) and "canonical_artifact" in entry:
                _path(
                    entry["canonical_artifact"],
                    context=f"source_classes.{source_class}.canonical_artifact",
                )


class CandidateCanonicalAuthority(CanonicalAuthority):
    """V1-compatible authority interface with candidate-only input preflight."""

    def __init__(
        self,
        root: str | Path,
        revision: str,
        *,
        repository: str,
        manifest_path: str = DEFAULT_COMPILER_MANIFEST_PATH,
        mode: str = "current",
        expected_identity: AuthorityIdentity | dict[str, Any] | None = None,
    ) -> None:
        try:
            super().__init__(
                root,
                revision,
                repository=repository,
                manifest_path=manifest_path,
                mode=mode,
                expected_identity=expected_identity,
            )
        except SemanticCompilerError:
            raise
        except (
            OSError,
            ValueError,
            TypeError,
            UnicodeError,
            IndexError,
            KeyError,
            AttributeError,
            OverflowError,
            RecursionError,
            struct.error,
            zlib.error,
        ) as exc:
            raise UnresolvedReference(
                "candidate authority cannot be safely initialized",
                diagnostics={"reason": type(exc).__name__},
            ) from None

    @staticmethod
    def _names(document: dict[str, Any], key: str) -> list[str]:
        names = CanonicalAuthority._names(document, key)
        for name in names:
            _path(name, context=f"requires.{key}")
        return names

    def load(self, path: str, *, schema: str | None = None) -> CanonicalDocument:
        path = _path(path)
        cached = self._cache.get(path)
        if cached is None:
            raw = safe_candidate_blob_at(self._objects, self._tree, path)
            strict = strict_candidate_preflight(path, raw)
            loaded = load_document_bytes(path, raw)
            if not _same_value(strict, loaded.document):
                raise RevisionMismatch(
                    "candidate preflight and legacy parser interpretations differ",
                    diagnostics={"path": path},
                )
            _inspect_declared_paths(loaded.document, path, schema)
            artifact_id = (
                loaded.document.get("artifact_id")
                if isinstance(loaded.document, dict)
                else None
            )
            cached = CanonicalDocument(path, artifact_id, loaded)
            self._cache[path] = cached
        if schema is not None and (
            not isinstance(cached.document, dict)
            or cached.document.get("schema") != schema
        ):
            raise UnresolvedReference(
                "canonical artifact has an unexpected schema",
                diagnostics={"path": path, "expected_schema": schema},
            )
        if (
            not isinstance(cached.document, dict)
            or cached.document.get("canonical") is not True
        ):
            raise UnresolvedReference(
                "artifact is not declared canonical", diagnostics={"path": path}
            )
        return cached

    def resolve_source(
        self, catalog: CanonicalDocument, source_class: str
    ) -> ResolvedSource:
        # Never allow callers to inject an unpreflighted catalog. Recheck the
        # exact raw field immediately before the inherited _sibling call.
        if (
            not isinstance(catalog, CanonicalDocument)
            or self._cache.get(catalog.path) is not catalog
        ):
            raise UnresolvedReference(
                "source catalog was not loaded by candidate authority"
            )
        classes = catalog.document.get("source_classes")
        if classes is not None and not isinstance(classes, dict):
            raise UnresolvedReference("source_classes must be a mapping")
        if isinstance(classes, dict):
            entry = classes.get(source_class)
            if isinstance(entry, dict) and "canonical_artifact" in entry:
                _path(
                    entry["canonical_artifact"],
                    context=f"source_classes.{source_class}.canonical_artifact",
                )
        return super().resolve_source(catalog, source_class)
