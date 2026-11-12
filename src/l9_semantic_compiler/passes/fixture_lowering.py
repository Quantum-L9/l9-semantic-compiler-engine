"""Stage 8 lowering (coordinator ruling L1): a fixture IR derived from the product's fixture cases.

The product supplies ``fixture_cases`` and ``unresolved``. The compiler derives every other block:

* ``subject`` -- the product ref and the closure digest of the compiler's own ProductManifest;
* ``authority`` -- the compiler's authority revision for this compilation;
* ``interface_surface`` -- actions and forbidden actions lowered from the manifest ``interfaces``, and
  the harness entries of the product's l9.harness-surface/v1 document without ``implementation_ref``.
  The fixture-IR schema names no manifest source for ``problem_contract_refs`` or ``setup_ports``, so
  they are derived empty and any product-declared entry is refused as not lowerable;
* ``law_index`` -- assembled from verified law sources only (ruling (i), interim law input U0, not
  ``l9.law-ir/v1``);
* ``provenance`` -- the closure digest, the law index digest and the compiler version.

A block the product document also carries is checked for equality with the derived one; any difference
is a typed refusal naming the first differing field. Nothing the product restates is trusted.

Law verification (ruling (i)): a ``product_invariant`` source ``{artifact, revision, digest}`` resolves
through the RepositorySpec exactly as a product file ref does (raw bytes). The resolved document must
declare ``revision`` equal to the source revision, and carry an entry whose ``id`` is the law ref with
``statement`` and ``verification_class`` stated verbatim; no other field is read in their place. An
``admitted_*`` source is verified against the admitted ledger in the compiler's authority closure,
which this lowering does not yet carry, so it is refused as unavailable. Every refusal fails closed.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest
from ..engine.errors import SemanticCompilerError
from .declared_sources import resolve_declared_source

_DERIVED_BLOCKS = (
    "subject",
    "authority",
    "interface_surface",
    "law_index",
    "provenance",
)
_PRODUCT_BLOCKS = ("fixture_cases", "unresolved")
_LAW_ENTRY_LISTS = ("invariants", "laws")


@dataclass(frozen=True)
class Refusal:
    code: str
    field: str
    detail: str


@dataclass
class Lowering:
    fixture_ir: dict[str, Any] | None
    refusals: list[Refusal] = field(default_factory=list)

    @property
    def refused(self) -> bool:
        return bool(self.refusals)


def lower_interface_surface(
    manifest: Mapping[str, Any], harness_surface: Mapping[str, Any] | None
) -> dict[str, Any]:
    interfaces = manifest.get("interfaces") or {}
    surface = harness_surface or {}

    def strip(entries: Any) -> list[Any]:
        return [
            {k: v for k, v in e.items() if k != "implementation_ref"}
            for e in entries or []
        ]

    return {
        "actions": [
            {
                "action_ref": a["id"],
                "request_contract_ref": a["contract_ref"],
                "result_contract_ref": a["result_contract_ref"],
                "effect_class": a["effect_class"],
            }
            for a in interfaces.get("actions") or []
        ],
        "problem_contract_refs": [],
        "setup_ports": [],
        "forbidden_actions": list(interfaces.get("forbidden_actions") or []),
        "harness_controls": strip(surface.get("harness_controls")),
        "harness_observations": strip(surface.get("harness_observations")),
    }


def _first_difference(a: Any, b: Any, path: str) -> str | None:
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        for key in sorted(set(a) | set(b), key=str):
            if key not in a or key not in b:
                return f"{path}.{key}"
            found = _first_difference(a[key], b[key], f"{path}.{key}")
            if found:
                return found
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}[len {len(a)} != {len(b)}]"
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            found = _first_difference(x, y, f"{path}[{i}]")
            if found:
                return found
        return None
    return None if a == b else path


def _verify_law(
    entry: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> tuple[dict[str, Any] | None, list[Refusal]]:
    ref = entry.get("law_ref")
    where = f"law_index({ref})"
    kind = entry.get("law_kind")
    raw_source = entry.get("source")
    source: Mapping[str, Any] = raw_source if isinstance(raw_source, Mapping) else {}
    if kind != "product_invariant":
        return None, [
            Refusal(
                "admitted_law_verification_unavailable",
                f"{where}.law_kind",
                f"{kind} is verified only against the admitted ledger, which this lowering does not carry",
            )
        ]
    try:
        resolved = resolve_declared_source(
            repository,
            repo_root,
            source.get("artifact"),
            expected_digest=source.get("digest"),
            basis="raw_bytes",
        )
    except SemanticCompilerError as exc:
        code = (exc.diagnostics or {}).get("refusal", "law_source_unresolved")
        return None, [Refusal(str(code), f"{where}.source", str(exc))]
    document = yaml.safe_load(resolved.content)
    refusals: list[Refusal] = []
    if not isinstance(document, Mapping) or document.get("revision") != source.get(
        "revision"
    ):
        refusals.append(
            Refusal(
                "law_source_revision_not_declared",
                f"{where}.source.revision",
                f"{resolved.path} declares no revision {source.get('revision')!r}",
            )
        )
    entries = [
        e
        for key in _LAW_ENTRY_LISTS
        for e in (document.get(key) or [] if isinstance(document, Mapping) else [])
        if isinstance(e, Mapping) and e.get("id") == ref
    ]
    if len(entries) != 1:
        refusals.append(
            Refusal(
                "law_source_entry_unresolved",
                where,
                f"{resolved.path} has {len(entries)} entries with id {ref}",
            )
        )
        return None, refusals
    stated = entries[0]
    for name in ("statement", "verification_class"):
        if name not in stated:
            refusals.append(
                Refusal(
                    "law_source_field_not_declared",
                    f"{where}.{name}",
                    f"{resolved.path} entry {ref} declares no {name}",
                )
            )
    if refusals:
        return None, refusals
    return {
        "law_ref": ref,
        "law_kind": kind,
        "statement": stated["statement"],
        "verification_class": stated["verification_class"],
        "source": {
            "artifact": source["artifact"],
            "revision": source["revision"],
            "digest": resolved.digest,
        },
    }, []


def lower_fixture_ir(
    product_document: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any],
    closure_digest: str,
    authority_revision: str,
    harness_surface: Mapping[str, Any] | None,
    repository: Mapping[str, Any],
    repo_root: Path,
    compiler_version: str,
) -> Lowering:
    """Derive the fixture IR; refuse every block that differs and every law that does not verify."""
    refusals: list[Refusal] = []
    for name in _PRODUCT_BLOCKS:
        if not isinstance(product_document.get(name), list):
            refusals.append(
                Refusal("fixture_document_block_missing", name, f"{name} is not a list")
            )
    if refusals:
        return Lowering(None, refusals)
    law_index: list[dict[str, Any]] = []
    declared_laws = product_document.get("law_index")
    if not isinstance(declared_laws, list):
        refusals.append(
            Refusal(
                "law_index_source_not_declared",
                "law_index",
                "no law source is declared, so no law entry can be assembled",
            )
        )
    else:
        for entry in declared_laws:
            verified, problems = _verify_law(entry, repository, repo_root)
            refusals.extend(problems)
            if verified is not None:
                law_index.append(verified)
    product_ref = (manifest.get("product") or {}).get("id")
    derived: dict[str, Any] = {
        "schema": "l9.fixture-ir/v1",
        "subject": {"product_ref": product_ref, "closure_digest": closure_digest},
        "authority": {
            "authority_revision": authority_revision,
            "compilation_profile_ref": "l9.compilation/product-build@1",
            "stage": "fixtures",
        },
        "interface_surface": lower_interface_surface(manifest, harness_surface),
        "law_index": law_index,
        "fixture_cases": copy.deepcopy(product_document["fixture_cases"]),
        "unresolved": copy.deepcopy(product_document["unresolved"]),
        "provenance": {
            "closure_digest": closure_digest,
            "law_index_digest": digest(law_index),
            "compiler": {"compiler_version": compiler_version},
        },
    }
    for name in _DERIVED_BLOCKS:
        if name not in product_document:
            continue
        if name == "law_index" and refusals:
            continue  # its entries are already refused one by one
        difference = _first_difference(product_document[name], derived[name], name)
        if difference is not None:
            refusals.append(
                Refusal(
                    "derived_block_differs",
                    difference,
                    f"the product document's {name} differs from the derived {name}",
                )
            )
    return Lowering(None if refusals else derived, refusals)


def refusal_records(refusals: Sequence[Refusal]) -> list[dict[str, str]]:
    return [{"code": r.code, "field": r.field, "detail": r.detail} for r in refusals]
