"""Draft the non-admitted schema-synthesis governance pack inside a .github clone.

The pack lives in ``Quantum-L9/.github`` at ``PACK_DIR``, beside the sources
it describes; this tool only writes it. ``.github`` is both the authority
(source ledgers) and the governance root (grammars, catalog) of the request.

The pair is any source-namespaced projection/composition pair: name it with
``--projection`` and ``--composition`` on the ``grammars`` phase (defaults:
the architecture-intelligence@1 pair this tool was written for). Its pack
directory defaults to ``docs/candidates/schema-grammar-<name>``. The draft
report records the pair, and the ``catalog`` and ``request`` phases read it
from there (``--pack-dir``), so all three phases stay bound to one pair.

Three phases, each run separately so every pin names a real commit:

  grammars  one source-field grammar per source class of the profile, pinned to
            --authority-revision (commit the result in .github: that commit is
            the grammar revision, G1)
  catalog   operation, dialect and binding catalog pinned to G1
            (commit the result: that commit is the governance revision, G2)
  request   the schema-synthesize request pinned to G2

Every grammar has two layers:

* a STRUCTURAL layer (type / fields / items only) scaffolded from the pinned
  source bytes at the authority revision. It carries no normative constraint,
  is not independent evidence, and trivially admits the bytes it came from;
* a NORMATIVE layer: only the constraints ``OVERLAY`` lists for that
  projection profile, each citing the canonical text it encodes.

A whole-document ``$`` selector scaffolds the entire source document. A
top-level ``schema`` field it carries is drafted like any other string field
(``type: string``): source data, never an output-identity ``const``.

No ``required``, ``const``, ``enum`` or ``min_items`` is ever inferred from
observed values. A path whose observed kinds cannot be expressed in the
closed candidate algebra (mixed kinds, null beside a value) is reported and
the grammar for that source is not written: it stays unknown.

This is a draft for owner review. It grants no admission, registration,
qualification or canonical status.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, NamedTuple

import yaml

from l9_semantic_compiler.engine.candidate_authority import CandidateCanonicalAuthority
from l9_semantic_compiler.passes.projection import (
    resolve_composition_profile,
    resolve_projection_profile,
)

PACK_DIR = "docs/candidates/schema-grammar-architecture-intelligence"
REPORT = f"{PACK_DIR}/grammar-draft-report.yaml"

GITHUB_REPOSITORY = "Quantum-L9/.github"
COMPILER_REPOSITORY = "Quantum-L9/l9-semantic-compiler-engine"
PROJECTION = "l9.projection/architecture-intelligence@1"
COMPOSITION = "l9.compose/architecture-intelligence@1"
SELECTOR_MODEL_REF = "l9.selector-model/global@1"

OWNER = "Quantum-L9/.github code owners (candidate; owner review pending)"
REF_PREFIX = "l9.candidate.schema-synthesis/architecture-intelligence"
OPERATION_REF = f"{REF_PREFIX}/operation@1"
DIALECT_REF = "l9.schema-dialect/candidate-v2@1"
BINDINGS_REF = f"{REF_PREFIX}/bindings@1"
OPERATORS = [
    "type",
    "fields",
    "items",
    "required",
    "const",
    "enum",
    "min_items",
    "additional_properties",
]

# Normative layer. Each entry: source class -> list of (descriptor path,
# keyword, value, citation). The descriptor path is a tuple of field names
# from the grammar root; the keyword is applied to the descriptor there.
ADR_026 = (
    "Quantum-L9/.github docs/adr/"
    "ADR-026-manifest-interface-surface-and-python-gate-node-binding.md "
    "(v3.29.0, merged as 9488d8f); semantics/product_manifest.schema.yaml"
)
# Keyed by projection profile, then source class: a constraint cited for one
# pair never reaches another pair's grammar for a same-named source class.
OVERLAY: dict[str, dict[str, list[tuple[tuple[str, ...], str, Any, str]]]] = {
    PROJECTION: {
        "product_manifest": [
            (
                ("properties",),
                "required",
                ["interfaces", "effects"],
                ADR_026 + ": properties.interfaces and properties.effects are admitted "
                "manifest properties",
            ),
            (
                ("properties", "interfaces", "type"),
                "const",
                "object",
                ADR_026 + ": properties.interfaces.type: object",
            ),
            (
                ("properties", "effects", "type"),
                "const",
                "object",
                ADR_026 + ": properties.effects.type: object",
            ),
        ],
    },
}

# SCU P2 (CTO decision on F117-1): the /v2 successor of strategic-planner-value carries the
# NORMATIVE consts its admitted v1 payload schema declares (P1 census §6). Membership enums
# and consts are not carried: P1 classes them SELECTION-MEMBERSHIP, which closure computes.
_SPV_V1 = (
    "Quantum-L9/.github semantics/strategic_planner_value_projection.schema.yaml "
    "(l9.schema/strategic-planner-value-projection@1, admitted; @95015fcb)"
)
_RECORD_CONSTS = [
    (
        (collection, "[*]", field),
        "const",
        value,
        f"{_SPV_V1}: properties.{collection}.items.properties.{field}.const {value}",
    )
    for collection in ("contracts",)
    for field, value in (("scope", "global"), ("owner", "Quantum-L9/.github"))
]
# A grammar ``const`` constrains the whole source ledger. invariants.yaml holds
# INV-VALIDATION-MONOTONICITY (scope semantic_foundation_release, no owner), so the
# invariant-record consts use ``selection_const`` (F117-2): not checked against the source,
# lowered to ``const`` in the descriptor, and binding on every selected record, so a closure
# that pulls in a non-global invariant fails closed exactly as v1 refuses it.
OVERLAY["l9.projection/strategic-planner-value@2"] = {
    "invariants": [
        (
            ("invariants", "[*]", field),
            "selection_const",
            value,
            f"{_SPV_V1}: properties.invariants.items.properties.{field}.const {value}",
        )
        for field, value in (("scope", "global"), ("owner", "Quantum-L9/.github"))
    ],
    "contracts": _RECORD_CONSTS,
    "authority_model": [
        (
            ("strategic_cognition_authority", field),
            "const",
            value,
            f"{_SPV_V1}: properties.strategic_cognition_authority.properties.{field}.const "
            f"{value}",
        )
        for field, value in (
            ("global_semantics_owner", "Quantum-L9/.github"),
            ("strategic_plan_owner", "plan_keeper"),
            (
                "strategic_plan_reasoning_analysis_owner",
                "strategic_plan_metacognitive_reasoner",
            ),
        )
    ],
}


class Pair(NamedTuple):
    """One source-namespaced projection/composition pair and its pack identity."""

    projection: str
    composition: str
    pack_dir: str

    @property
    def report(self) -> str:
        return f"{self.pack_dir}/grammar-draft-report.yaml"

    @property
    def ref_prefix(self) -> str:
        return f"l9.candidate.schema-synthesis/{_pair_name(self.projection)}"

    @property
    def operation_ref(self) -> str:
        return f"{self.ref_prefix}/operation@1"

    @property
    def bindings_ref(self) -> str:
        return f"{self.ref_prefix}/bindings@1"


def _pair_name(projection: str) -> str:
    match = re.fullmatch(
        r"l9\.projection/([a-z0-9][a-z0-9-]*)@([1-9][0-9]*)", projection
    )
    if match is None:
        raise SystemExit(f"--projection must be l9.projection/<name>@<n>: {projection}")
    return (
        match.group(1)
        if match.group(2) == "1"
        else f"{match.group(1)}-v{match.group(2)}"
    )


def default_pack_dir(projection: str) -> str:
    return f"docs/candidates/schema-grammar-{_pair_name(projection)}"


DEFAULT_PAIR = Pair(PROJECTION, COMPOSITION, PACK_DIR)


class _NoAliasDumper(yaml.SafeDumper):
    """Candidate preflight rejects YAML aliases; never emit them."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def _dump(document: dict[str, Any]) -> bytes:
    return yaml.dump(
        document,
        Dumper=_NoAliasDumper,
        sort_keys=False,
        allow_unicode=True,
        width=100,
    ).encode("utf-8")


def _digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


_EMPTY = "__empty_list__"
_COMMIT = re.compile(r"[0-9a-f]{40}\Z")


class Inexpressible(Exception):
    def __init__(self, conflicts: list[tuple[str, list[str]]]) -> None:
        super().__init__(conflicts[0][0])
        self.conflicts = conflicts


# Mixed-kind paths found while scaffolding one source. Every conflict is
# collected, so a second one is never hidden behind the first.
_CONFLICTS: list[tuple[str, list[str]]] = []


def _kind(value: Any) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if type(value) is int:
        return "integer"
    if type(value) is float:
        return "number"
    if type(value) is str:
        return "string"
    if type(value) is list:
        return "array"
    if type(value) is dict:
        return "object"
    raise Inexpressible([("<value>", [type(value).__name__])])


def _scaffold(value: Any, path: str) -> dict[str, Any]:
    kind = _kind(value)
    if kind == "object":
        return {
            "type": "object",
            # Openness must be explicit for synthesis. Open is the weakest
            # declaration and infers nothing from observed keys; closing an
            # object is a normative choice left to owner review.
            "additional_properties": True,
            "fields": {
                key: _scaffold(child, f"{path}.{key}") for key, child in value.items()
            },
        }
    if kind == "array":
        if not value:
            # No item kind is observable. Drafted as string_list unless a
            # sibling occurrence shows a typed list; owner review must confirm.
            return {"type": "string_list", _EMPTY: True}
        if all(type(item) is str for item in value):
            return {"type": "string_list"}
        merged: dict[str, Any] | None = None
        for index, item in enumerate(value):
            descriptor = _scaffold(item, f"{path}[{index}]")
            merged = (
                descriptor
                if merged is None
                else _merge(merged, descriptor, path + "[*]")
            )
        assert merged is not None
        return {"type": "array", "items": merged}
    return {"type": kind}


def _merge(left: dict[str, Any], right: dict[str, Any], path: str) -> dict[str, Any]:
    lk, rk = left["type"], right["type"]
    if left.get(_EMPTY) and rk in ("array", "string_list"):
        return right
    if right.get(_EMPTY) and lk in ("array", "string_list"):
        return left
    if lk != rk:
        if {lk, rk} == {"integer", "number"}:
            return {"type": "number"}
        _CONFLICTS.append((path, sorted({lk, rk})))
        return left
    if lk == "object":
        fields = dict(left["fields"])
        for key, descriptor in right["fields"].items():
            fields[key] = (
                _merge(fields[key], descriptor, f"{path}.{key}")
                if key in fields
                else descriptor
            )
        return {"type": "object", "additional_properties": True, "fields": fields}
    if lk == "array":
        return {
            "type": "array",
            "items": _merge(left["items"], right["items"], path + "[*]"),
        }
    return left


_HEAD = re.compile(r"\$((?:\.[A-Za-z0-9_]+)*)")


def _head(selector: str) -> list[str]:
    match = _HEAD.match(selector)
    assert match is not None, selector
    return [part for part in match.group(1).split(".") if part]


def _open_object() -> dict[str, Any]:
    return {"type": "object", "additional_properties": True, "fields": {}}


def _grammar_for(document: dict[str, Any], selectors: list[str]) -> dict[str, Any]:
    _CONFLICTS.clear()
    root: dict[str, Any] = _open_object()
    for selector in selectors:
        keys = _head(selector)
        if not keys:
            # Whole-document selection: the grammar covers every field of the
            # source, structurally, exactly as a field selector covers one.
            whole = _scaffold(document, "$")
            if whole["type"] != "object":
                raise Inexpressible([("$", [whole["type"]])])
            root["fields"].update(whole["fields"])
            continue
        node, value, path = root, document, "$"
        for key in keys[:-1]:
            value = value[key]
            path += "." + key
            if type(value) is not dict:
                raise Inexpressible([(path, [_kind(value)])])
            node = node["fields"].setdefault(key, _open_object())
        last = keys[-1]
        node["fields"][last] = _scaffold(value[last], f"{path}.{last}")
    if _CONFLICTS:
        raise Inexpressible(sorted(set((p, tuple(k)) for p, k in _CONFLICTS)))
    return _strip_marker(root)


def _strip_marker(descriptor: dict[str, Any]) -> dict[str, Any]:
    descriptor.pop(_EMPTY, None)
    for child in descriptor.get("fields", {}).values():
        _strip_marker(child)
    if "items" in descriptor:
        _strip_marker(descriptor["items"])
    return descriptor


def _apply_overlay(
    grammar: dict[str, Any], source_class: str, projection: str = PROJECTION
) -> list[dict[str, Any]]:
    applied = []
    for path, keyword, value, citation in OVERLAY.get(projection, {}).get(
        source_class, []
    ):
        node = grammar
        for key in path:
            # "[*]" steps into an array descriptor's items (a per-record constraint).
            node = node["items"] if key == "[*]" else node["fields"][key]
        node[keyword] = deepcopy(value)
        applied.append(
            {
                "descriptor_path": "$"
                + "".join("[*]" if k == "[*]" else f".{k}" for k in path),
                "keyword": keyword,
                "value": deepcopy(value),
                "citation": citation,
            }
        )
    return applied


def _authority(root: Path, revision: str, pair: Pair) -> tuple[Any, Any, Any]:
    authority = CandidateCanonicalAuthority(
        str(root), revision, repository=GITHUB_REPOSITORY
    )
    projection = resolve_projection_profile(authority, pair.projection)
    composition = resolve_composition_profile(authority, pair.composition)
    return authority, projection, composition


def _sources(authority: Any, projection: Any, revision: str) -> list[dict[str, Any]]:
    result = []
    for cls in projection.record["sources"]:
        registered = authority.resolve_source(projection.catalog, cls)
        result.append(
            {
                "source_class": cls,
                "source_ref": registered.ref,
                "source_path": registered.document.path,
                "source_revision": revision,
                "source_digest": registered.document.digest,
                "document": registered.document.document,
                "selectors": list(projection.record["sources"][cls]["selectors"]),
            }
        )
    return result


def _grammar_ref(cls: str, pair: Pair = DEFAULT_PAIR) -> str:
    return f"{pair.ref_prefix}/grammar/{cls.replace('_', '-')}@1"


def _grammar_path(cls: str, pair: Pair = DEFAULT_PAIR) -> str:
    return f"{pair.pack_dir}/grammars/{cls}.yaml"


def _commit(value: str, name: str) -> str:
    if not _COMMIT.match(value):
        raise SystemExit(f"{name} must be a full lowercase 40-hex commit")
    return value


def _report(root: Path, pack_dir: str) -> tuple[dict[str, Any], Pair]:
    """The pack's draft report and the pair it was drafted for."""
    report = yaml.safe_load(
        (root / pack_dir / "grammar-draft-report.yaml").read_text("utf-8")
    )
    pair = Pair(
        report.get("projection_profile", PROJECTION),
        report.get("composition_profile", COMPOSITION),
        report.get("pack_dir", PACK_DIR),
    )
    if pair.pack_dir != pack_dir:
        raise SystemExit(
            f"draft report was written for pack {pair.pack_dir}, not --pack-dir {pack_dir}"
        )
    return report, pair


def phase_grammars(args: argparse.Namespace) -> int:
    root = Path(args.github_root)
    revision = _commit(args.authority_revision, "--authority-revision")
    pair = Pair(
        args.projection,
        args.composition,
        args.pack_dir or default_pack_dir(args.projection),
    )
    authority, projection, _ = _authority(root, revision, pair)
    report: dict[str, Any] = {
        "authority_repository": GITHUB_REPOSITORY,
        "authority_revision": revision,
        "projection_profile": pair.projection,
        "composition_profile": pair.composition,
        "written": [],
        "inexpressible": [],
    }
    if pair.pack_dir != PACK_DIR:
        report["pack_dir"] = pair.pack_dir
    for source in _sources(authority, projection, revision):
        cls = source["source_class"]
        try:
            grammar = _grammar_for(source["document"], source["selectors"])
        except Inexpressible as exc:
            report["inexpressible"].extend(
                {"source_class": cls, "path": path, "kinds_observed": list(kinds)}
                for path, kinds in exc.conflicts
            )
            continue
        applied = _apply_overlay(grammar, cls, pair.projection)
        document = {
            "document_kind": "source_field_grammar_candidate",
            "artifact_id": _grammar_ref(cls, pair),
            "owner": OWNER,
            "approval_status": "candidate",
            "canonical": False,
            "admission": "not_granted",
            "source_class": cls,
            "source_ref": source["source_ref"],
            "source_path": source["source_path"],
            "source_revision": source["source_revision"],
            "source_digest": source["source_digest"],
            "applies_to_selectors": source["selectors"],
            "grammar": grammar,
        }
        raw = _dump(document)
        target = root / _grammar_path(cls, pair)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        report["written"].append(
            {
                "source_class": cls,
                "path": _grammar_path(cls, pair),
                "digest": _digest(raw),
                "normative_overlay": applied,
            }
        )
    (root / pair.report).parent.mkdir(parents=True, exist_ok=True)
    (root / pair.report).write_bytes(_dump(report))
    print(
        f"authority_revision={revision} written={len(report['written'])} "
        f"inexpressible={len(report['inexpressible'])}"
    )
    return 3 if report["inexpressible"] else 0


def _grammar_pins(root: Path, revision: str, pack_dir: str) -> list[dict[str, str]]:
    pins = []
    report, pair = _report(root, pack_dir)
    for item in report["written"]:
        raw = (root / item["path"]).read_bytes()
        if _digest(raw) != item["digest"]:
            raise SystemExit(f"grammar bytes changed since drafting: {item['path']}")
        pins.append(
            {
                "source_class": item["source_class"],
                "ref": _grammar_ref(item["source_class"], pair),
                "path": item["path"],
                "revision": revision,
                "owner": OWNER,
                "digest": item["digest"],
            }
        )
    return pins


def phase_catalog(args: argparse.Namespace) -> int:
    root = Path(args.github_root)
    grammar_revision = _commit(args.grammar_revision, "--grammar-revision")
    report, pair = _report(root, args.pack_dir)
    revision = report["authority_revision"]
    authority, projection, _ = _authority(root, revision, pair)
    pins = {
        p["source_class"]: p
        for p in _grammar_pins(root, grammar_revision, pair.pack_dir)
    }
    bindings = []
    for source in _sources(authority, projection, revision):
        pin = pins.get(source["source_class"])
        if pin is None:
            # No grammar was drafted (inexpressible): bind nothing, so the
            # resolver fails closed on this source instead of guessing.
            continue
        bindings.append(
            {
                "source_class": source["source_class"],
                "source_ref": source["source_ref"],
                "source_path": source["source_path"],
                "source_revision": source["source_revision"],
                "source_digest": source["source_digest"],
                "grammar_ref": pin["ref"],
                "grammar_path": pin["path"],
                "grammar_revision": pin["revision"],
                "grammar_digest": pin["digest"],
                "grammar_owner": OWNER,
                "applies_to_selectors": source["selectors"],
                "approval_status": "candidate",
            }
        )
    common = {
        "owner": OWNER,
        "approval_status": "candidate",
        "canonical": False,
        "admission": "not_granted",
    }
    documents = {
        "operation.yaml": {
            "document_kind": "schema_synthesis_operation_candidate",
            "artifact_id": pair.operation_ref,
            **common,
            "dialect_ref": DIALECT_REF,
        },
        "dialect.yaml": {
            "document_kind": "schema_synthesis_dialect_candidate",
            "artifact_id": DIALECT_REF,
            **common,
            "protocol": "source-dispatched-candidate/v2",
            "supported_operators": OPERATORS,
        },
        "bindings.yaml": {
            "document_kind": "source_field_grammar_bindings_candidate",
            "artifact_id": pair.bindings_ref,
            **common,
            "bindings": bindings,
        },
    }
    for name, document in documents.items():
        (root / pair.pack_dir / name).write_bytes(_dump(document))
    print(f"bindings={len(bindings)} grammar_revision={grammar_revision}")
    return 0


def phase_request(args: argparse.Namespace) -> int:
    root = Path(args.github_root)
    report, pair = _report(root, args.pack_dir)
    revision = report["authority_revision"]
    authority, projection, composition = _authority(root, revision, pair)
    model = authority.compiler_catalog(SELECTOR_MODEL_REF).coordinate()
    catalog = yaml.safe_load(
        (root / pair.pack_dir / "bindings.yaml").read_text("utf-8")
    )
    grammar_revision = catalog["bindings"][0]["grammar_revision"]

    def coordinate(name: str, ref: str) -> dict[str, str]:
        return {
            "ref": ref,
            "path": f"{pair.pack_dir}/{name}",
            "owner": OWNER,
            "digest": _digest((root / pair.pack_dir / name).read_bytes()),
        }

    request = {
        "mode": "candidate",
        "authority": {
            "root": str(root),
            "repository": GITHUB_REPOSITORY,
            "revision": revision,
        },
        "projection_profile": {"ref": projection.ref, "digest": projection.digest},
        "composition_profile": {"ref": composition.ref, "digest": composition.digest},
        "selector_model": {
            "ref": model["ref"],
            "path": model["path"],
            "digest": model["digest"],
        },
        "source_order": list(projection.record["sources"]),
        "sources": [
            {
                "source_class": s["source_class"],
                "ref": s["source_ref"],
                "path": s["source_path"],
                "revision": s["source_revision"],
                "digest": s["source_digest"],
            }
            for s in _sources(authority, projection, revision)
        ],
        "governance": {
            "root": str(root),
            "repository": GITHUB_REPOSITORY,
            "revision": _commit(args.governance_revision, "--governance-revision"),
            "operation": coordinate("operation.yaml", pair.operation_ref),
            "dialect": coordinate("dialect.yaml", DIALECT_REF),
            "bindings": coordinate("bindings.yaml", pair.bindings_ref),
            "grammars": [
                {k: v for k, v in pin.items() if k != "source_class"}
                for pin in _grammar_pins(root, grammar_revision, pair.pack_dir)
            ],
        },
        "compiler": {
            "repository": COMPILER_REPOSITORY,
            "revision": _commit(args.compiler_revision, "--compiler-revision"),
            "executable_digest": args.compiler_executable_digest,
        },
    }
    Path(args.output).write_bytes(_dump(request))
    print(f"request={args.output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="phase", required=True)
    for name in ("grammars", "catalog", "request"):
        p = sub.add_parser(name)
        p.add_argument("--github-root", required=True, help="Quantum-L9/.github clone")
    grammars = sub.choices["grammars"]
    grammars.add_argument("--authority-revision", required=True)
    grammars.add_argument("--projection", default=PROJECTION)
    grammars.add_argument("--composition", default=COMPOSITION)
    grammars.add_argument(
        "--pack-dir", help="default: docs/candidates/schema-grammar-<name>"
    )
    for name in ("catalog", "request"):
        sub.choices[name].add_argument(
            "--pack-dir",
            default=PACK_DIR,
            help="pack whose draft report binds the pair",
        )
    sub.choices["catalog"].add_argument("--grammar-revision", required=True)
    req = sub.choices["request"]
    req.add_argument("--governance-revision", required=True)
    req.add_argument("--compiler-revision", required=True)
    req.add_argument("--compiler-executable-digest", required=True)
    req.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    return {
        "grammars": phase_grammars,
        "catalog": phase_catalog,
        "request": phase_request,
    }[args.phase](args)


if __name__ == "__main__":
    sys.exit(main())
