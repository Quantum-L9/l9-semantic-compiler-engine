"""Stage 15 for a target binding that realizes a published static site (docs/adr/0024).

The binding declares two output forms and reads one product-owned document, the site realization
contract. This module adds no renderer: an output is lowered and rendered by
``passes/templated_text.py`` and planned by ``passes/plan.py``. What it adds is the law around them:

* the contract is the one document, named by a capability the ProductManifest provides and bound by
  the RepositorySpec's coordinate digest, that has the parts the binding states;
* every semantic input, template and asset is read inside the product root at its declared digest;
* an input names its semantic owner and revision;
* the pages and endpoints that are served and the declared routes are the same set.

The site source is derived and never reported realized: the binding reserves that for independent
conformance. No claim, page, asset or default value originates here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidRequest,
    LoweringUnavailable,
    OutputPathForbidden,
    RevisionMismatch,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.loader import load_document_bytes
from ..engine.models import ArtifactPlan, TargetIR
from .implementation import (
    CONSUMER_LIFECYCLE_RULE,
    CONSUMER_OWNED,
    realization_blockers,
)
from .plan import construct_artifact_plan
from .projection import _eval_shape
from .templated_text import (
    OPAQUE_ASSET_TARGET,
    TEMPLATED_TEXT_TARGET,
    lower_pinned_output,
    read_pinned,
)

EMISSION_SCHEMA = "l9.semantic-compiler.static-site-source/v1"
TARGET_IR_SCHEMA = "l9.target-ir/v1"
CONTRACT_BLOCK = "site_realization_contract"
CONTRACT_PARTS = ("semantic_inputs", "outputs", "routes")
# binding map -> (the key an output declares, the renderer that realizes it)
OUTPUT_FORMS: Mapping[str, tuple[str, str]] = {
    "site_output_from_template": ("template", TEMPLATED_TEXT_TARGET),
    "site_output_from_asset": ("asset", OPAQUE_ASSET_TARGET),
}
REALIZATION_RULES = (
    "selection_is_not_realization_and_no_operational_realization_is_claimed_before_independent_conformance",
    "final_conformance_is_required_before_generated_artifacts_count_as_realized",
)
# technology -> how its file-based routing serves a source file. Only what the technology documents.
_PAGES = PurePosixPath("src/pages")
_COPIED = PurePosixPath("public")
_MARKDOWN = {".md", ".markdown", ".mdown", ".mkdn", ".mkd", ".mdwn"}
_PAGE_SUFFIXES = {".astro", ".mdx", ".html"} | _MARKDOWN
_ENDPOINT_SUFFIXES = {".ts", ".js"}
_EVIDENCE = "evidence"


@dataclass(frozen=True)
class SiteSource:
    """One emitted site: its lowered payload, its artifact plan and its record."""

    payload: Mapping[str, Any]
    plan: ArtifactPlan
    record: Mapping[str, Any]

    @property
    def artifacts(self):
        return self.plan.artifacts


def applies(binding: Mapping[str, Any] | None) -> bool:
    """True when *binding* declares a static site read from a site realization contract."""
    if not isinstance(binding, Mapping):
        return False
    maps, contract = binding.get("maps"), binding.get(CONTRACT_BLOCK)
    return (
        isinstance(maps, Mapping)
        and isinstance(contract, Mapping)
        and set(contract.get("states") or ()) == set(CONTRACT_PARTS)
        and set(OUTPUT_FORMS) <= set(maps)
        and CONSUMER_LIFECYCLE_RULE in (binding.get("rules") or ())
    )


def served_path(path: str) -> str | None:
    """The one path Astro serves the page or endpoint *path* at, or None when it is neither.

    A page's index file serves its directory; an endpoint keeps the name before its script suffix. A
    name that starts with ``_``, or with ``.`` other than ``.well-known``, is excluded. An HTML
    document under ``public`` is a page too: it is copied and served under its own name. A dynamic
    segment names no exact path and is refused.
    """
    posix = PurePosixPath(path)
    if _COPIED in posix.parents:
        names = posix.relative_to(_COPIED).parts
        if posix.suffix not in {".html", ".htm"}:
            return None
    elif _PAGES in posix.parents:
        parts = posix.relative_to(_PAGES).parts
        if any(p[0] == "_" or (p[0] == "." and p != ".well-known") for p in parts):
            return None
        if posix.suffix not in _PAGE_SUFFIXES | _ENDPOINT_SUFFIXES:
            return None
        if "[" in path:
            raise InvalidRequest(
                "a dynamic route file names no exact public path",
                diagnostics={"path": path},
            )
        names = (*parts[:-1], posix.stem)
    else:
        return None
    # Both forms of a directory's index file are written to, and served from, one place.
    if names and names[-1] in {"index", "index.html"}:
        names = names[:-1]
    return "/" + "/".join(names)


def _confined(root: Path, declared: Any, what: Mapping[str, Any]) -> Path:
    """*declared* as a file inside *root*; a symlink that leaves the root is outside it."""
    if isinstance(declared, str) and declared and not Path(declared).is_absolute():
        try:
            resolved = (root / declared).resolve()
            # Python 3.13 no longer raises from resolve() for a symlink loop; looking at it does.
            with suppress(FileNotFoundError, NotADirectoryError):
                resolved.stat()
        except (OSError, RuntimeError, ValueError):  # a symlink loop, or no path at all
            resolved = root
        if root in resolved.parents:
            return resolved
    raise OutputPathForbidden(
        "a site input is not a relative path inside the product root",
        diagnostics={**what, "path": declared},
    )


def _rows(document: Mapping[str, Any], part: str) -> list[Mapping[str, Any]]:
    rows = document.get(part)
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        raise InvalidRequest(
            "a part of the site realization contract is not a list of mappings",
            diagnostics={"part": part},
        )
    if not rows:
        raise UnsatisfiedPrecondition(
            "a part of the site realization contract states nothing",
            diagnostics={"part": part},
        )
    return rows


def _unique(rows: Sequence[Mapping[str, Any]], key: str, part: str) -> None:
    seen: set[str] = set()
    for row in rows:
        value = row.get(key)
        if not isinstance(value, str) or not value.strip():
            raise InvalidRequest(
                "a site realization contract entry lacks a required name",
                diagnostics={"part": part, "field": key, "entry": dict(row)},
            )
        if value in seen:
            raise AmbiguousSemantics(
                "a site realization contract names one thing twice",
                diagnostics={"part": part, "field": key, "value": value},
            )
        seen.add(value)


def _output_paths(outputs: Sequence[Mapping[str, Any]]) -> None:
    """Every output path is one file's only spelling, on every file system, outside the evidence."""
    _unique(outputs, "path", "outputs")
    paths = [row["path"] for row in outputs]
    malformed = [
        p
        for p in paths
        if str(PurePosixPath(p)) != p
        or PurePosixPath(p).is_absolute()
        or not PurePosixPath(p).name
        or ".." in PurePosixPath(p).parts
        or any(c == "\\" or not c.isprintable() for c in p)
    ]
    held = [
        p
        for p in paths
        if p not in malformed and PurePosixPath(p).parts[0] == _EVIDENCE
    ]
    if malformed or held:
        raise OutputPathForbidden(
            "a site output path is not a normal relative path, or stands where this stage writes "
            "its evidence",
            diagnostics={"malformed": malformed, "evidence": held},
        )
    folded = [p.casefold() for p in paths]
    colliding = sorted(p for p in paths if folded.count(p.casefold()) > 1)
    if colliding:
        raise AmbiguousSemantics(
            "two site outputs differ only in letter case",
            diagnostics={"paths": colliding},
        )


def _site_contract(
    capabilities: Mapping[str, Any],
    repository: Mapping[str, Any],
    contracts: Mapping[str, str],
    root: Path,
) -> tuple[str, str, Mapping[str, Any]]:
    """(coordinate, raw digest, document) of the one contract with the parts the binding states."""
    named = {
        ref
        for capability in capabilities.get("provides") or ()
        for ref in capability.get("contract_refs") or ()
    }
    groups = (repository.get("source_surfaces") or {}).get("authoritative") or {}
    found = []
    for entries in groups.values():
        for entry in entries if isinstance(entries, list) else ():
            ref = entry.get("coordinate") if isinstance(entry, Mapping) else None
            if not isinstance(ref, str) or ref not in named or ref not in contracts:
                continue
            raw = read_pinned(
                {
                    "path": str(_confined(root, entry.get("path"), {"contract": ref})),
                    "digest": contracts[ref],
                },
                role="site realization contract",
                output_id=ref,
            )
            document = load_document_bytes(str(entry["path"]), raw).document
            if isinstance(document, Mapping) and set(CONTRACT_PARTS) <= set(document):
                found.append((ref, contracts[ref], document))
    if not found:
        raise UnresolvedReference(
            "no provided capability names a site realization contract",
            diagnostics={"contract_refs": sorted(named), "parts": list(CONTRACT_PARTS)},
        )
    if len(found) > 1:
        raise AmbiguousSemantics(
            "more than one site realization contract is named",
            diagnostics={"contracts": sorted(ref for ref, _, _ in found)},
        )
    return found[0]


def _inputs(
    rows: Sequence[Mapping[str, Any]], root: Path
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """({ref: document}, [coordinate]) of every semantic input, each read at its declared digest."""
    _unique(rows, "ref", "semantic_inputs")
    documents: dict[str, Any] = {}
    coordinates = []
    for row in rows:
        ref = str(row["ref"])
        for field in ("path", "revision", "semantic_owner", "digest"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise UnresolvedReference(
                    "a semantic input does not state where, whose or which it is",
                    diagnostics={"ref": ref, "field": field},
                )
        path = _confined(root, row["path"], {"ref": ref})
        raw = read_pinned(
            {"path": str(path), "digest": row["digest"]},
            role="semantic input",
            output_id=ref,
        )
        document = load_document_bytes(row["path"], raw).document
        if (
            isinstance(document, Mapping)
            and document.get("schema") == "l9.semantic-spec/v1"
        ):
            stated = {"ref": document.get("id"), "revision": document.get("revision")}
            if stated != {"ref": ref, "revision": row["revision"]}:
                raise RevisionMismatch(
                    "a semantic input is another document or revision than the contract names",
                    diagnostics={
                        "declared": {"ref": ref, "revision": row["revision"]},
                        "stated": stated,
                    },
                )
        documents[ref] = document
        coordinates.append(
            {k: row[k] for k in ("ref", "path", "revision", "semantic_owner", "digest")}
        )
    return documents, sorted(coordinates, key=lambda c: c["ref"])


def _selected(shape: Any) -> set[str]:
    """Every semantic input *shape* selects from."""
    if isinstance(shape, Mapping):
        if set(shape) == {"$literal"}:
            return set()
        if set(shape) == {"$select"} and isinstance(shape["$select"], Mapping):
            return {str(shape["$select"].get("source"))}
        return set().union(*map(_selected, shape.values()))
    if isinstance(shape, list):
        return set().union(*map(_selected, shape))
    return set()


def _lower_output(
    row: Mapping[str, Any], documents: Mapping[str, Any], root: Path
) -> tuple[str, dict[str, Any]]:
    forms = [(role, target) for role, target in OUTPUT_FORMS.values() if role in row]
    if len(forms) != 1:
        raise InvalidRequest(
            "a site output is neither one pinned template nor one pinned asset",
            diagnostics={"output_id": row["id"]},
        )
    role, target = forms[0]
    pin = row[role]
    path = pin.get("path") if isinstance(pin, Mapping) else None
    where = _confined(root, path, {"output_id": row["id"], "role": role})
    if target == OPAQUE_ASSET_TARGET and "values" in row:
        raise InvalidRequest(
            "a copied asset takes no values", diagnostics={"output_id": row["id"]}
        )
    payload = lower_pinned_output(
        target,
        {**row, role: {**pin, "path": str(where)}},
        evaluate_values=lambda shape: _eval_shape(shape, dict(documents)),
    )
    # The product-relative path: two clean roots give one payload.
    payload["inputs"][0]["path"] = path
    return target, payload


def _routes(
    rows: Sequence[Mapping[str, Any]], outputs: Sequence[Mapping[str, Any]]
) -> list[dict[str, str]]:
    """Each declared route with its file; refused unless routes and serving files are one set."""
    _unique(rows, "path", "routes")
    files = {row["id"]: row["path"] for row in outputs}
    declared = {}
    for row in rows:
        output = row.get("output")
        if not isinstance(output, str) or output not in files:
            raise UnresolvedReference(
                "a route names no emitted output",
                diagnostics={"route": row["path"], "output": output},
            )
        declared[row["path"]] = files[output]
    serving = {path: served_path(path) for path in files.values()}
    problems = {
        "misrouted": sorted(
            route for route, path in declared.items() if serving[path] != route
        ),
        "undeclared": sorted(
            path
            for path, route in serving.items()
            if route is not None and path not in declared.values()
        ),
    }
    if any(problems.values()):
        raise UnsatisfiedPrecondition(
            "the declared routes and the files that serve a path differ",
            diagnostics=problems,
        )
    return [{"path": k, "output": declared[k]} for k in sorted(declared)]


def _require_realizable(ir: Mapping[str, Any], binding: Mapping[str, Any]) -> None:
    subject, target = ir["subject"], ir["target"]
    if not applies(binding) or binding.get("id") != target["binding_ref"]:
        raise LoweringUnavailable(
            "the target binding declares no static site source",
            diagnostics={"binding_ref": target["binding_ref"]},
        )
    if subject["product_kind"] != (binding.get("applies_to") or {}).get("product_kind"):
        raise LoweringUnavailable(
            "the target binding does not apply to this product kind",
            diagnostics={"product_kind": subject["product_kind"]},
        )
    owed = [b["obligation_ref"] for b in realization_blockers(ir)]
    # The binding maps no action, port or adapter, so one here has nothing to realize it.
    owed += [a["action_ref"] for a in ir["interfaces"]["actions"]]
    owed += [p["port_ref"] for p in ir["ports"]]
    owed += [a["adapter_ref"] for a in ir["adapters"]]
    if ir["composition"]["root"]["disposition"] != CONSUMER_OWNED:
        owed.append("composition_root")
    if owed:
        raise UnsatisfiedPrecondition(
            "the ImplementationIR holds obligations a static site cannot realize",
            diagnostics={"obligations": sorted(set(owed))},
        )


def emit_static_site(
    ir: Mapping[str, Any],
    *,
    binding: Mapping[str, Any],
    capabilities: Mapping[str, Any],
    repository: Mapping[str, Any],
    contracts: Mapping[str, str],
    repo_root: Path,
    ir_digest: str,
    compiler_version: str,
) -> SiteSource:
    """Lower and render one site's source: its artifacts and the record of what they were read from.

    *contracts* is the target-contract index the ProductManifest closed over, so the contract read
    here is the one the consumed ImplementationIR covers. Same inputs, same bytes, same record.
    """
    _require_realizable(ir, binding)
    root = Path(repo_root).resolve()
    ref, contract_digest, document = _site_contract(
        capabilities, repository, contracts, root
    )
    documents, coordinates = _inputs(_rows(document, "semantic_inputs"), root)
    outputs = _rows(document, "outputs")
    _unique(outputs, "id", "outputs")
    _output_paths(outputs)
    routes = _routes(_rows(document, "routes"), outputs)

    binding_ref = str(binding["id"])
    product_ref = str(ir["subject"]["product_ref"])
    lowered = []
    for row in sorted(outputs, key=lambda o: o["path"]):
        target, payload = _lower_output(row, documents, root)
        reads = sorted(_selected(row.get("values", {})))
        lowered.append((row, target, payload, reads))
    plan = construct_artifact_plan(
        tuple(
            TargetIR(TARGET_IR_SCHEMA, product_ref, ir_digest, (binding_ref,), t, p)
            for _, t, p, _ in lowered
        ),
        [
            {"id": f"{binding_ref}#{row['path']}", "path": row["path"]}
            for row, *_ in lowered
        ],
    )
    record: dict[str, Any] = {
        "schema": EMISSION_SCHEMA,
        "product_ref": product_ref,
        "binding": binding_ref,
        "authority_revision": ir["authority"]["authority_revision"],
        "implementation_ir_digest": ir_digest,
        "compiler_version": compiler_version,
        "site_realization_contract": {"ref": ref, "digest": contract_digest},
        "semantic_inputs": coordinates,
        "routes": routes,
        "public_programmatic_surfaces": [],
        "artifacts": [
            {
                "path": art.relative_path,
                "classification": "generated",
                "artifact_ref": art.artifact_ref,
                "binding": binding_ref,
                "target": art.target,
                "target_ir_digest": art.target_ir_digest,
                "digest": digest_bytes(art.content),
                # What a change of one input reaches: the pinned file, and the inputs selected from.
                "read_from": {**payload["inputs"][0], "semantic_inputs": reads},
            }
            for art, (_, _, payload, reads) in zip(plan.artifacts, lowered, strict=True)
        ],
        "residual": [],
        "optional_ports_unrealized": [],
        "unresolved_realizations": [],
        "realization": {
            "status": "not_claimed",
            "rules": [
                r for r in REALIZATION_RULES if r in (binding.get("rules") or ())
            ],
        },
    }
    record["record_digest"] = digest(record)
    return SiteSource({"bound": []}, plan, record)
