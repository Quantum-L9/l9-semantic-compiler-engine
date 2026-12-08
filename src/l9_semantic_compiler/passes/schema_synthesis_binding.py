"""Resolve pinned *candidate* synthesis inputs; this module grants no authority.

Governance uses a deliberately narrow, non-admitted fixture protocol. The
operation has ``dialect_ref``; the dialect has ``protocol`` equal to
``source-dispatched-candidate/v2`` and a ``supported_operators`` list naming
exactly the eight descriptor keywords below. These are implementation
conventions, not an assertion that any actual governance has adopted them.

All consumed authority blobs receive strict preflight and legacy-parse
equivalence checks. Governance blobs receive preflight and a separate strict
parse that rejects all YAML aliases.
No working-tree artifact bytes are read, no output is written, and no owner,
repository, status, or compiler identity is independently authenticated.
"""

from __future__ import annotations

import json
import math
import re
import struct
import zlib
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from yaml.nodes import MappingNode
from yaml.tokens import AliasToken

from ..engine.candidate_authority import (
    CandidateCanonicalAuthority,
    safe_candidate_blob_at,
    strict_candidate_preflight,
)
from ..engine.canonical import digest_bytes
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidProfile,
    InvalidRequest,
    RevisionMismatch,
    SemanticCompilerError,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from ..engine.registry import _GitObjectStore
from ..engine.schema_grammar_projection import (
    _require_json,
    _strict_selector_steps,
    project_selected_grammar,
)
from .projection import (
    _NAMESPACED_MERGE,
    MEMBERSHIP_CLOSURE_SELECTOR,
    SELECTOR_MODEL_REF,
    _require_selector_language,
    closure_execution_selectors,
    resolve_composition_profile,
    resolve_projection_profile,
)
from .schema_candidate_v2 import CANDIDATE_DIALECT_REF
from .schema_synthesis import _validate_profile_records_before_resolution

_COMMIT = re.compile(r"[0-9a-f]{40}\Z")
_SHA256 = re.compile(r"sha256:[0-9a-f]{64}\Z")
_PROTOCOL = "source-dispatched-candidate/v2"
# Per-source parsing and alias expansion are independently bounded; cap the
# selected source count as well so their aggregate work is bounded.
_MAX_CANDIDATE_SOURCES = 64
_OPERATORS = frozenset(
    {
        "type",
        "fields",
        "items",
        "required",
        "const",
        "enum",
        "min_items",
        "additional_properties",
    }
)
# Compatibility with the implementation's existing selector semantics, not
# an authority or admission allowlist. Even a caller-pinned new model version
# or changed bytes require review and an implementation update before use.
_SUPPORTED_SELECTOR_MODEL_DIGESTS = frozenset(
    {"sha256:2c2e221c3e5455f3359723d0e1b4da2cdbd02542782b7cd4bb22bfb7cd5aad56"}
)
_BASE = {"artifact_id", "owner", "approval_status", "document_kind"}
_SOURCE_FIELDS = {
    "source_class",
    "source_ref",
    "source_path",
    "source_revision",
    "source_digest",
}
_GRAMMAR_FIELDS = {
    "grammar_ref",
    "grammar_path",
    "grammar_revision",
    "grammar_digest",
    "grammar_owner",
}
_BINDING_FIELDS = (
    _SOURCE_FIELDS | _GRAMMAR_FIELDS | {"applies_to_selectors", "approval_status"}
)
_GOVERNANCE_KINDS = {
    "operation": "schema_synthesis_operation_candidate",
    "dialect": "schema_synthesis_dialect_candidate",
    "bindings": "source_field_grammar_bindings_candidate",
    "grammar": "source_field_grammar_candidate",
}


def _fail(message: str, *, context: str = "request") -> None:
    raise InvalidRequest(message, diagnostics={"context": context})


def _mapping(value: Any, keys: set[str], context: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        _fail("mapping must contain exactly the specified keys", context=context)
    return value


def _text(value: Any, context: str) -> str:
    if (
        type(value) is not str
        or not value
        or value != value.strip()
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        _fail(
            "expected a nonempty unpadded string without control characters",
            context=context,
        )
    try:
        value.encode("utf-8")
    except UnicodeError:
        _fail("expected a UTF-8 string", context=context)
    return value


def _ref(value: Any, context: str) -> str:
    value = _text(value, context)
    base, separator, version = value.rpartition("@")
    if not separator or not base or not version or "@" in base:
        _fail("expected an exact versioned reference", context=context)
    return value


def _commit(value: Any, context: str) -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        _fail("expected a full lowercase 40-hex commit", context=context)
    return value


def _digest(value: Any, context: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        _fail("expected a lowercase sha256 digest", context=context)
    return value


def _path(value: Any, context: str) -> str:
    value = _text(value, context)
    # Do not normalize: distinct spellings must never alias the same Git path.
    if (
        value.startswith("/")
        or "\\" in value
        or ":" in value
        or any(part in ("", ".", "..") for part in value.split("/"))
    ):
        _fail("unsafe or noncanonical repository-relative path", context=context)
    return value


def _selectors(value: Any, context: str, *, selected: bool = False) -> list[str]:
    if type(value) is not list or not value:
        raise UnknownSemanticOperator(
            "nonempty selector list required", diagnostics={"context": context}
        )
    for selector in value:
        _text(selector, context)
        # reference_closure is not an l9.selector/v1 path: resolve_projection_profile has
        # already admitted it only under the pending-admission switch, and synthesis executes
        # it as closure-expanded exact-id selectors (closure_execution_selectors).
        if selected and selector != MEMBERSHIP_CLOSURE_SELECTOR:
            _strict_selector_steps(selector)
    if len(set(value)) != len(value):
        raise AmbiguousSemantics("duplicate selector", diagnostics={"context": context})
    return list(value)


def _unique(
    records: list[dict[str, Any]], fields: tuple[str, ...], context: str
) -> None:
    for field in fields:
        values = [item[field] for item in records]
        if len(values) != len(set(values)):
            raise AmbiguousSemantics(
                "duplicate coordinate binding",
                diagnostics={"context": context, "field": field},
            )


def _unshare_source(value: Any) -> Any:
    """Boundedly copy JSON source trees, expanding aliases without changing values."""
    active: set[int] = set()
    nodes = 0

    def visit(item: Any, depth: int) -> Any:
        nonlocal nodes
        nodes += 1
        if nodes > 100_000 or depth > 128:
            raise UnknownSemanticOperator(
                "source JSON expansion exceeds supported bounds"
            )
        kind = type(item)
        if item is None or kind is bool:
            return item
        if kind is str:
            item.encode("utf-8")
            return item
        if kind is int:
            str(item)
            return item
        if kind is float:
            if not math.isfinite(item):
                raise UnknownSemanticOperator("non-finite source value")
            return item
        if kind not in (dict, list):
            raise UnknownSemanticOperator("source contains a non-JSON value")
        ident = id(item)
        if ident in active:
            raise UnknownSemanticOperator("source contains a cyclic alias")
        active.add(ident)
        try:
            if kind is list:
                return [visit(child, depth + 1) for child in item]
            output: dict[str, Any] = {}
            for key, child in item.items():
                if type(key) is not str:
                    raise UnknownSemanticOperator("source contains a non-string key")
                copied_key = visit(key, depth + 1)
                output[copied_key] = visit(child, depth + 1)
            return output
        finally:
            active.remove(ident)

    return visit(value, 0)


class _StrictCandidateLoader(yaml.SafeLoader):
    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        if not isinstance(node, MappingNode):
            raise ValueError("candidate mapping expected")
        result: dict[Hashable, Any] = {}
        for key_node, value_node in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise ValueError("YAML merge key is unsupported")
            key = self.construct_object(key_node, deep=deep)
            if type(key) is not str or key in result:
                raise ValueError("candidate mapping keys must be unique strings")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def _json_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if type(key) is not str or key in result:
            raise ValueError("candidate mapping keys must be unique strings")
        result[key] = value
    return result


def _parse_candidate(path: str, raw: bytes) -> dict[str, Any]:
    try:
        text = raw.decode("utf-8")
        suffix = Path(path).suffix.lower()
        if suffix == ".json":
            doc = json.loads(text, object_pairs_hook=_json_pairs)
        elif suffix in {".yaml", ".yml"}:
            if any(isinstance(token, AliasToken) for token in yaml.scan(text)):
                raise ValueError("YAML aliases are unsupported")
            doc = yaml.load(text, Loader=_StrictCandidateLoader)
        else:
            raise ValueError("unsupported document format")
        _require_json(doc, "candidate_governance")
    except (
        ValueError,
        TypeError,
        UnicodeError,
        yaml.YAMLError,
        RecursionError,
        # PyYAML scalar constructors raise these for explicitly tagged scalars.
        KeyError,
        AttributeError,
        IndexError,
    ) as exc:
        raise UnknownSemanticOperator(
            "candidate document is malformed or uses unsupported parsing features",
            diagnostics={"path": path, "reason": type(exc).__name__},
        ) from None
    if type(doc) is not dict:
        raise UnknownSemanticOperator(
            "candidate document must be a mapping", diagnostics={"path": path}
        )
    return doc


def _coordinate_request(
    value: Any, context: str, *, own_revision: bool = False
) -> dict[str, str]:
    keys = {"ref", "path", "owner", "digest"} | (
        {"revision"} if own_revision else set()
    )
    obj = _mapping(value, keys, context)
    result = {
        "ref": _ref(obj["ref"], context + ".ref"),
        "path": _path(obj["path"], context + ".path"),
        "owner": _text(obj["owner"], context + ".owner"),
        "digest": _digest(obj["digest"], context + ".digest"),
    }
    if own_revision:
        result["revision"] = _commit(obj["revision"], context + ".revision")
    return result


def _source_request(value: Any) -> dict[str, str]:
    obj = _mapping(
        value, {"source_class", "ref", "path", "revision", "digest"}, "source"
    )
    return {
        "source_class": _text(obj["source_class"], "source.source_class"),
        "source_ref": _ref(obj["ref"], "source.ref"),
        "source_path": _path(obj["path"], "source.path"),
        "source_revision": _commit(obj["revision"], "source.revision"),
        "source_digest": _digest(obj["digest"], "source.digest"),
    }


def _profile_request(value: Any, context: str) -> dict[str, str]:
    obj = _mapping(value, {"ref", "digest"}, context)
    return {
        "ref": _ref(obj["ref"], context + ".ref"),
        "digest": _digest(obj["digest"], context + ".digest"),
    }


def _selector_model_request(value: Any) -> dict[str, str]:
    obj = _mapping(value, {"ref", "path", "digest"}, "selector_model")
    return {
        "ref": _ref(obj["ref"], "selector_model.ref"),
        "path": _path(obj["path"], "selector_model.path"),
        "digest": _digest(obj["digest"], "selector_model.digest"),
    }


def _bound_source_count(count: int, context: str) -> None:
    if count > _MAX_CANDIDATE_SOURCES:
        raise UnknownSemanticOperator(
            "candidate source count exceeds the supported limit",
            diagnostics={
                "context": context,
                "count": count,
                "limit": _MAX_CANDIDATE_SOURCES,
            },
        )


def _source_order_request(value: Any) -> list[str]:
    if type(value) is not list or not value:
        _fail(
            "source_order must be a nonempty ordered class list", context="source_order"
        )
    _bound_source_count(len(value), "source_order")
    classes = [_text(item, "source_order") for item in value]
    if len(classes) != len(set(classes)):
        raise AmbiguousSemantics("duplicate source class in source_order")
    return classes


def _verify(expected: Any, actual: Any, context: str) -> None:
    if expected != actual:
        raise RevisionMismatch(
            "coordinate does not match pinned input",
            diagnostics={"context": context, "expected": expected, "observed": actual},
        )


def _read_candidate(
    store: _GitObjectStore, coordinate: dict[str, str], kind: str
) -> dict[str, Any]:
    tree = store.commit_tree(coordinate["revision"])
    raw = safe_candidate_blob_at(store, tree, coordinate["path"])
    strict_candidate_preflight(coordinate["path"], raw)
    _verify(coordinate["digest"], digest_bytes(raw), kind + ".digest")
    doc = _parse_candidate(coordinate["path"], raw)
    _verify(coordinate["ref"], doc.get("artifact_id"), kind + ".artifact_id")
    _verify(coordinate["owner"], doc.get("owner"), kind + ".owner")
    _verify(_GOVERNANCE_KINDS[kind], doc.get("document_kind"), kind + ".document_kind")
    _verify("candidate", doc.get("approval_status"), kind + ".approval_status")
    return doc


def _candidate_keys(doc: dict[str, Any], required: set[str], context: str) -> None:
    # Explicit negative status metadata is harmless; all other unimplemented fields fail closed.
    extra = set(doc) - required - {"canonical", "admission"}
    missing = required - set(doc)
    if extra or missing:
        raise UnknownSemanticOperator(
            "candidate document has missing or unsupported fields",
            diagnostics={
                "context": context,
                "missing": sorted(missing),
                "unsupported": sorted(extra),
            },
        )
    if "canonical" in doc and doc["canonical"] is not False:
        raise RevisionMismatch(
            "candidate document cannot claim canonical status",
            diagnostics={"context": context},
        )
    if "admission" in doc and doc["admission"] != "not_granted":
        raise RevisionMismatch(
            "candidate document cannot claim admission",
            diagnostics={"context": context},
        )


def _binding(value: Any) -> dict[str, Any]:
    if type(value) is not dict or set(value) != _BINDING_FIELDS:
        raise UnknownSemanticOperator("binding has missing or unsupported fields")
    source = {
        "source_class": _text(value["source_class"], "binding.source_class"),
        "source_ref": _ref(value["source_ref"], "binding.source_ref"),
        "source_path": _path(value["source_path"], "binding.source_path"),
        "source_revision": _commit(value["source_revision"], "binding.source_revision"),
        "source_digest": _digest(value["source_digest"], "binding.source_digest"),
    }
    grammar = {
        "grammar_ref": _ref(value["grammar_ref"], "binding.grammar_ref"),
        "grammar_path": _path(value["grammar_path"], "binding.grammar_path"),
        "grammar_revision": _commit(
            value["grammar_revision"], "binding.grammar_revision"
        ),
        "grammar_digest": _digest(value["grammar_digest"], "binding.grammar_digest"),
        "grammar_owner": _text(value["grammar_owner"], "binding.grammar_owner"),
    }
    _verify("candidate", value["approval_status"], "binding.approval_status")
    return {
        **source,
        **grammar,
        "applies_to_selectors": _selectors(
            value["applies_to_selectors"], "binding.applies_to_selectors"
        ),
        "approval_status": "candidate",
    }


def _public_coordinate(pin: dict[str, str]) -> dict[str, str]:
    return {
        **pin,
        "approval_status": "candidate",
        "owner_identity_basis": "caller_asserted_not_independently_verified",
        "approval_status_basis": "document_declared_not_authenticated",
    }


def resolve_candidate_inputs(request: dict[str, Any]) -> dict[str, Any]:
    """Bind exact candidate inputs or raise a typed compiler error, without writes.

    All consumed authority blobs are preflighted and compared with the legacy
    loader; bounded aliases are allowed there. Governance blobs are preflighted
    and parsed separately with a strict parser that rejects aliases. Neither
    parsing scope authenticates ownership or admission. The request is already
    a Python mapping; callers parsing bytes must reject duplicate request keys.
    """
    try:
        return _resolve_candidate_inputs(request)
    except SemanticCompilerError:
        raise
    except (
        OSError,
        ValueError,
        TypeError,
        UnicodeError,
        OverflowError,
        RecursionError,
        KeyError,
        IndexError,
        AttributeError,
        struct.error,
        zlib.error,
    ):
        raise UnknownSemanticOperator(
            "candidate input cannot be safely resolved",
            diagnostics={"reason": "invalid_or_unsupported_input"},
        ) from None


def _resolve_candidate_inputs(request: dict[str, Any]) -> dict[str, Any]:
    req = _mapping(
        request,
        {
            "mode",
            "authority",
            "projection_profile",
            "composition_profile",
            "selector_model",
            "source_order",
            "sources",
            "governance",
            "compiler",
        },
        "request",
    )
    if req["mode"] != "candidate":
        raise UnknownSemanticOperator("only candidate mode is supported")
    authority_pin = _mapping(
        req["authority"], {"root", "repository", "revision"}, "authority"
    )
    authority_root = _text(authority_pin["root"], "authority.root")
    authority_repo = _text(authority_pin["repository"], "authority.repository")
    authority_revision = _commit(authority_pin["revision"], "authority.revision")
    projection_pin = _profile_request(req["projection_profile"], "projection_profile")
    composition_pin = _profile_request(
        req["composition_profile"], "composition_profile"
    )
    selector_model_pin = _selector_model_request(req["selector_model"])
    source_order = _source_order_request(req["source_order"])
    if (
        projection_pin["ref"] == composition_pin["ref"]
        or projection_pin["digest"] == composition_pin["digest"]
    ):
        raise AmbiguousSemantics("projection and composition pins must be distinct")
    if type(req["sources"]) is not list or not req["sources"]:
        _fail("sources must be a nonempty list", context="sources")
    _bound_source_count(len(req["sources"]), "sources")
    source_pins = [_source_request(value) for value in req["sources"]]
    _unique(
        source_pins,
        ("source_class", "source_ref", "source_path", "source_digest"),
        "sources",
    )
    governance = _mapping(
        req["governance"],
        {
            "root",
            "repository",
            "revision",
            "operation",
            "dialect",
            "bindings",
            "grammars",
        },
        "governance",
    )
    gov_root = _text(governance["root"], "governance.root")
    gov_repo = _text(governance["repository"], "governance.repository")
    gov_revision = _commit(governance["revision"], "governance.revision")
    gov_pins = {
        kind: {
            **_coordinate_request(governance[kind], "governance." + kind),
            "revision": gov_revision,
        }
        for kind in ("operation", "dialect", "bindings")
    }
    if type(governance["grammars"]) is not list:
        _fail("grammars must be a list", context="governance.grammars")
    # Successful candidates use exactly one independent grammar per source.
    _bound_source_count(len(governance["grammars"]), "governance.grammars")
    grammar_pins = [
        _coordinate_request(item, "governance.grammar", own_revision=True)
        for item in governance["grammars"]
    ]
    _unique(
        [*gov_pins.values(), *grammar_pins], ("ref", "path", "digest"), "governance"
    )
    compiler_pin = _mapping(
        req["compiler"], {"repository", "revision", "executable_digest"}, "compiler"
    )
    compiler = {
        "repository": _text(compiler_pin["repository"], "compiler.repository"),
        "revision": _commit(compiler_pin["revision"], "compiler.revision"),
        "executable_digest": _digest(
            compiler_pin["executable_digest"], "compiler.executable_digest"
        ),
        "verification_basis": "caller_asserted_not_independently_verified",
    }
    if not grammar_pins:
        raise UnknownSemanticOperator("candidate source grammars are not supplied")

    authority = CandidateCanonicalAuthority(
        authority_root, authority_revision, repository=authority_repo
    )
    _validate_profile_records_before_resolution(
        authority, projection_pin["ref"], composition_pin["ref"]
    )
    projection = resolve_projection_profile(authority, projection_pin["ref"])
    _bound_source_count(len(projection.record["sources"]), "profile.sources")
    composition = resolve_composition_profile(authority, composition_pin["ref"])
    _verify(projection_pin["digest"], projection.digest, "projection_profile.digest")
    _verify(composition_pin["digest"], composition.digest, "composition_profile.digest")
    if composition.record.get("merge_strategy") != _NAMESPACED_MERGE:
        raise UnknownSemanticOperator(
            "candidate synthesis requires exact source-class namespace composition"
        )
    if composition.record.get("composes") != {"projection_profile": projection.ref}:
        raise InvalidProfile(
            "composition does not name exactly the requested projection"
        )
    # Resolve the implementation's model through the manifest-registered
    # catalog at the immutable authority commit, never via a caller path.
    model = authority.compiler_catalog(SELECTOR_MODEL_REF)
    model_coordinate = model.coordinate()
    _path(model_coordinate["path"], "resolved_selector_model.path")
    for field in ("ref", "path", "digest"):
        _verify(
            selector_model_pin[field],
            model_coordinate[field],
            "selector_model." + field,
        )
    if model.digest not in _SUPPORTED_SELECTOR_MODEL_DIGESTS:
        raise UnknownSemanticOperator(
            "selector model bytes are not supported by this candidate implementation",
            diagnostics={
                "context": "selector_model.digest",
                "observed_digest": model.digest,
                "fingerprint_basis": "raw_git_blob_bytes_implementation_compatibility_only",
            },
        )
    _require_selector_language(authority)
    classes = list(projection.record["sources"])
    if not all(
        type(cls) is str and cls.strip() and cls == cls.strip() for cls in classes
    ):
        raise InvalidProfile("invalid source class in projection")
    _verify(source_order, classes, "source_order")
    by_class = {pin["source_class"]: pin for pin in source_pins}
    if set(classes) != set(by_class):
        raise InvalidRequest(
            "source pins must cover exactly the projection source classes"
        )
    registered = authority.source_registry.document.get("sources")
    if type(registered) is not list:
        raise UnresolvedReference("source registry has no source list")
    resolved_sources = []
    for cls in classes:
        registered_source = authority.resolve_source(projection.catalog, cls)
        pin = by_class[cls]
        _path(registered_source.document.path, "resolved_source.path")
        _ref(registered_source.ref, "resolved_source.ref")
        if (
            sum(
                isinstance(item, dict) and item.get("id") == registered_source.ref
                for item in registered
            )
            != 1
        ):
            raise AmbiguousSemantics(
                "registered source ref is not unique",
                diagnostics={"source_ref": registered_source.ref},
            )
        actual = {
            "source_class": cls,
            "source_ref": registered_source.ref,
            "source_path": registered_source.document.path,
            "source_revision": authority_revision,
            "source_digest": registered_source.document.digest,
        }
        for field in _SOURCE_FIELDS:
            _verify(pin[field], actual[field], "source." + field)
        selectors = _selectors(
            projection.record["sources"][cls]["selectors"],
            "profile.selectors",
            selected=True,
        )
        resolved_sources.append(
            (actual, _unshare_source(registered_source.document.document), selectors)
        )
    _unique(
        [source for source, _, _ in resolved_sources],
        ("source_class", "source_ref", "source_path", "source_digest"),
        "resolved_sources",
    )

    store = _GitObjectStore(Path(gov_root))
    docs = {kind: _read_candidate(store, pin, kind) for kind, pin in gov_pins.items()}
    _candidate_keys(docs["operation"], _BASE | {"dialect_ref"}, "operation")
    _candidate_keys(
        docs["dialect"], _BASE | {"protocol", "supported_operators"}, "dialect"
    )
    _candidate_keys(docs["bindings"], _BASE | {"bindings"}, "bindings")
    _verify(
        gov_pins["dialect"]["ref"],
        docs["operation"]["dialect_ref"],
        "operation.dialect_ref",
    )
    if gov_pins["dialect"]["ref"] != CANDIDATE_DIALECT_REF:
        raise UnknownSemanticOperator("unsupported candidate dialect reference")
    if docs["dialect"]["protocol"] != _PROTOCOL:
        raise UnknownSemanticOperator("unsupported candidate dialect protocol")
    operators = docs["dialect"]["supported_operators"]
    if (
        type(operators) is not list
        or not all(type(item) is str for item in operators)
        or len(set(operators)) != len(operators)
        or set(operators) != _OPERATORS
    ):
        raise UnknownSemanticOperator(
            "candidate dialect operators are unsupported or incomplete"
        )
    raw_bindings = docs["bindings"]["bindings"]
    if type(raw_bindings) is not list or not raw_bindings:
        raise UnknownSemanticOperator("candidate binding catalog is empty or malformed")
    catalog = [_binding(value) for value in raw_bindings]
    source_keys = [
        (
            x["source_class"],
            x["source_ref"],
            x["source_path"],
            x["source_revision"],
            x["source_digest"],
        )
        for x in catalog
    ]
    if len(source_keys) != len(set(source_keys)):
        raise AmbiguousSemantics(
            "more than one grammar binding matches a source coordinate"
        )
    grammar_by_ref = {item["ref"]: item for item in grammar_pins}
    used_grammars: set[str] = set()
    results = []
    # reference_closure executes as its closure-expanded selectors; unchanged otherwise.
    execution = closure_execution_selectors(
        {
            source["source_class"]: selectors
            for source, _, selectors in resolved_sources
        },
        {source["source_class"]: document for source, document, _ in resolved_sources},
        projection.ref,
        authority,
    )
    for source, document, selectors in resolved_sources:
        matches = [
            item
            for item in catalog
            if all(item[field] == source[field] for field in _SOURCE_FIELDS)
        ]
        if not matches:
            raise UnknownSemanticOperator(
                "no applicable grammar binding for pinned source",
                diagnostics={"source_class": source["source_class"]},
            )
        if len(matches) != 1:
            raise AmbiguousSemantics(
                "ambiguous grammar binding",
                diagnostics={"source_class": source["source_class"]},
            )
        binding = matches[0]
        grammar_pin = grammar_by_ref.get(binding["grammar_ref"])
        if grammar_pin is None:
            raise UnknownSemanticOperator(
                "grammar has no independently supplied expected pin",
                diagnostics={"source_class": source["source_class"]},
            )
        for name in ("ref", "path", "revision", "digest", "owner"):
            _verify(
                grammar_pin[name], binding["grammar_" + name], "binding.grammar_" + name
            )
        if grammar_pin["ref"] in used_grammars:
            raise AmbiguousSemantics("grammar pin reused for multiple sources")
        used_grammars.add(grammar_pin["ref"])
        grammar_doc = _read_candidate(store, grammar_pin, "grammar")
        _candidate_keys(
            grammar_doc,
            _BASE | _SOURCE_FIELDS | {"applies_to_selectors", "grammar"},
            "grammar",
        )
        for field in _SOURCE_FIELDS:
            _verify(source[field], grammar_doc[field], "grammar." + field)
        grammar_applicability = _selectors(
            grammar_doc["applies_to_selectors"], "grammar.applies_to_selectors"
        )
        if any(
            selector not in binding["applies_to_selectors"]
            or selector not in grammar_applicability
            for selector in selectors
        ):
            raise UnknownSemanticOperator(
                "selected profile selector lacks exact grammar applicability",
                diagnostics={"source_class": source["source_class"]},
            )
        # Prove source/grammar scope and selector support without returning a schema.
        project_selected_grammar(
            document, execution[source["source_class"]], grammar_doc["grammar"]
        )
        results.append(
            {
                **source,
                "document": document,
                "document_normalization_basis": "bounded_alias_unsharing_preserving_json_values",
                "selectors": selectors,
                "grammar": grammar_doc["grammar"],
                "grammar_coordinate": _public_coordinate(grammar_pin),
                "applicability": list(selectors),
            }
        )
    if used_grammars != set(grammar_by_ref):
        raise InvalidRequest(
            "grammar pins must name exactly the grammars selected by the profile"
        )
    return {
        "canonical": False,
        "admission": "not_granted",
        "authority": {
            "repository": authority_repo,
            "revision": authority_revision,
            "repository_identity_basis": "caller_asserted",
            "parser_scope": "candidate_strict_preflight_legacy_parser_equivalence_bounded_aliases",
        },
        "governance": {
            "repository": gov_repo,
            "revision": gov_revision,
            "repository_identity_basis": "caller_asserted",
            "parser_scope": "candidate_preflight_strict_governance_parser_no_aliases",
        },
        "projection": {
            "ref": projection.ref,
            "digest": projection.digest,
            "record": projection.record,
        },
        "composition": {
            "ref": composition.ref,
            "digest": composition.digest,
            "record": composition.record,
        },
        "selector_model": {
            **model_coordinate,
            "revision": authority_revision,
            "digest_basis": "raw_git_blob_bytes",
            "fingerprint_basis": "raw_git_blob_bytes_implementation_compatibility_only",
        },
        "source_order": list(classes),
        "sources": results,
        "operation": _public_coordinate(gov_pins["operation"]),
        "dialect": _public_coordinate(gov_pins["dialect"]),
        "bindings": _public_coordinate(gov_pins["bindings"]),
        "compiler": compiler,
    }
