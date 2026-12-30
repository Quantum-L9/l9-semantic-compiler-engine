"""The ``local-witness/v1`` suite of a product consumed in-process (docs/adr/0034).

Contract: l9-conformance ADR-003 section 4. A product with ports cannot be exercised by a table of plain
calls. Its suite is its own witness modules and an index that names a module, a registry and the cases.

The product declares the suite in its RepositorySpec, ``repository_structure.conformance_witnesses:
<module>:<registry>``, the form ``conformance_driver`` has (:mod:`.driver_factory`). It is a field this
compiler reads; the Foundation defines none. The fixture document says which laws each witness proves:
a ``witnesses`` entry with an ``id`` and ``cites`` and neither ``input`` nor ``expected`` is carried by the
registry under that id.

Nothing is imported. The registry is read from the module's source, in the three forms :func:`_registered`
knows; an entry filled in any other way is not seen, and a law that cites it is refused.

The suite is the whole declared harness root the module lies in, exactly as the named commit holds it, so
what a witness imports or reads beside itself is bound by digest with it.
"""

from __future__ import annotations

import ast
import copy
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import InvalidSpec
from .fixture_lowering import Refusal
from .harness_roots import FIELD as HARNESS_ROOTS_FIELD
from .harness_roots import check_disjoint, declared_harness_roots
from .source_revision import CommittedSource

WITNESS_FIELD = "repository_structure.conformance_witnesses"
WITNESS_BINDING = "local-witness/v1"
INDEX_FILE = "l9_witness_index.json"
# The one value the runner accepts: it starts no provider, so a witness is never evidence about one.
PORT_EVIDENCE = "reference_ports"
CASE_NOT_RUN = "local_witness_suite_runs_no_case_table"
# The runner lays its own files beside the suite and loads it on the import path.
_RUNNER_FILES = frozenset(
    {INDEX_FILE, "conftest.py", "test_l9_local_call.py", "test_l9_witness.py"}
)
_RUNNER_MODULES = sys.stdlib_module_names | {"pytest", "_pytest", "pluggy", "iniconfig"}
_SPEC = re.compile(r"([A-Za-z_]\w*):([A-Za-z_]\w*)", flags=re.ASCII)

WITNESS_IR_GAP: dict[str, str] = {
    "code": "fixture_ir_states_no_composed_witness",
    "field": "fixture_ir.fixture_cases",
    "owner": "Quantum-L9/.github",
    "detail": "l9.schema/fixture-ir states a case as calls with declared expectations, and a witness that "
    "composes the product with reference ports is code. The conformance IR therefore names witnesses that "
    "are no fixture case; the suite index binds each to the law that cites it",
}


@dataclass(frozen=True)
class WitnessSuite:
    """A declared witness module, checked: its registry's names and the files bound with it."""

    module: str
    registry: str
    harness_root: str
    names: tuple[str, ...]
    # path under the harness root -> the committed bytes
    files: Mapping[str, bytes]

    def record(self) -> dict[str, Any]:
        """What the birth requirements say about the suite."""
        path = f"{self.module}.py"
        return {
            "declaration": f"{self.module}:{self.registry}",
            "field": WITNESS_FIELD,
            "module_path": f"{self.harness_root}/{path}",
            "digest": digest_bytes(self.files[path]),
            "harness_root": self.harness_root,
        }


def _strings(keys: Iterable[Any]) -> list[str]:
    return [
        k.value
        for k in keys
        if isinstance(k, ast.Constant) and isinstance(k.value, str)
    ]


def _stores(function: ast.FunctionDef, registry: str) -> bool:
    """Whether *function* is a decorator factory that stores under its first argument in *registry*."""
    if not function.args.args:
        return False
    key = function.args.args[0].arg
    return any(
        isinstance(node, ast.Subscript)
        and isinstance(node.ctx, ast.Store)
        and isinstance(node.value, ast.Name)
        and node.value.id == registry
        and isinstance(node.slice, ast.Name)
        and node.slice.id == key
        for node in ast.walk(function)
    )


def _registered(tree: ast.Module, registry: str) -> list[str] | None:
    """The names in *registry*, in source order, or None when the module assigns no such mapping.

    Read are the keys of the mapping it is assigned, ``registry["name"] = ...`` at the top level, and a
    top-level function decorated by a function of the module that stores its first argument there.
    """
    names: list[str] | None = None
    factories = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and _stores(node, registry)
    }
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and target.id == registry:
                    if not isinstance(node.value, ast.Dict):
                        return None
                    names = _strings(node.value.keys)
                elif (
                    isinstance(target, ast.Subscript)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == registry
                    and names is not None
                ):
                    names.extend(_strings([target.slice]))
        elif isinstance(node, ast.FunctionDef) and names is not None:
            for mark in node.decorator_list:
                if (
                    isinstance(mark, ast.Call)
                    and isinstance(mark.func, ast.Name)
                    and mark.func.id in factories
                ):
                    names.extend(_strings(mark.args[:1]))
    return names


def _bound_files(
    committed: CommittedSource, repo_root: Path, root: str, commit: str
) -> tuple[dict[str, bytes], list[Refusal]]:
    """The files of the harness root *commit* holds; refused where the source differs from it."""
    held = committed.tree_files(root)
    present = {
        p.relative_to(repo_root / root).as_posix()
        for p in (repo_root / root).rglob("*")
        if (p.is_symlink() or not p.is_dir()) and "__pycache__" not in p.parts
    }
    problems: dict[str, str] = {}
    for path in sorted(present | set(held)):
        content, source = held.get(path), repo_root / root / path
        if path not in held:
            problems[path] = f"{commit} holds no such file"
        elif content is None or source.is_symlink():
            problems[path] = "it is not a regular file"
        elif not source.is_file() or source.read_bytes() != content:
            problems[path] = f"its bytes are not those {commit} holds"
    return {p: raw for p, raw in held.items() if raw is not None}, [
        Refusal(
            "witness_file_differs_from_revision",
            f"{root}/{path}",
            f"{why}; the closure binds the witnesses of exactly that commit",
        )
        for path, why in problems.items()
    ]


def resolve_witness_suite(
    declared: Any,
    repository: Mapping[str, Any],
    repo_root: Path,
    committed: CommittedSource,
    commit: str,
) -> tuple[WitnessSuite | None, list[Refusal]]:
    """The checked suite of *declared*, or None and the typed refusals."""

    def refuse(code: str, detail: str) -> tuple[None, list[Refusal]]:
        return None, [Refusal(code, WITNESS_FIELD, detail)]

    match = _SPEC.fullmatch(declared) if isinstance(declared, str) else None
    if match is None:
        return refuse(
            "conformance_witnesses_malformed",
            f"{declared!r} is not module:registry, a module at the top of a conformance harness root",
        )
    module, registry = match.groups()
    structure = repository.get("repository_structure") or {}
    try:
        roots = declared_harness_roots(structure)
        check_disjoint(roots or (), structure)
    except InvalidSpec as exc:
        return refuse("witness_harness_roots_not_declared", str(exc))
    if not roots:
        return refuse(
            "witness_harness_roots_not_declared",
            f"{HARNESS_ROOTS_FIELD} is not declared",
        )
    candidates = [
        "/".join(root)
        for root in roots
        if (repo_root.joinpath(*root) / f"{module}.py").is_file()
    ]
    if len(candidates) != 1:
        return refuse(
            "witness_module_unresolved",
            f"{module}.py is directly in {len(candidates)} of the declared conformance harness roots",
        )
    root = candidates[0]
    files, refusals = _bound_files(committed, repo_root, root, commit)
    if refusals:
        return None, refusals
    taken = sorted(
        path
        for path in files
        if path in _RUNNER_FILES
        or path.partition("/")[0].partition(".")[0] in _RUNNER_MODULES
    )
    if taken:
        return refuse(
            "witness_file_replaces_the_runner_s_own",
            f"{', '.join(taken)} in {root} would be loaded in place of a file or module the runner needs",
        )
    try:
        names = _registered(ast.parse(files[f"{module}.py"]), registry)
    except (SyntaxError, ValueError) as exc:
        return refuse("witness_registry_not_defined", f"{root}/{module}.py: {exc}")
    if names is None:
        return refuse(
            "witness_registry_not_defined",
            f"{root}/{module}.py assigns no mapping display to {registry} at its top level",
        )
    if not names:
        return refuse(
            "witness_registry_empty",
            f"{root}/{module}.py registers no witness in {registry}",
        )
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        return refuse(
            "witness_name_repeated",
            f"{registry} registers {', '.join(repeated)} more than once",
        )
    return WitnessSuite(module, registry, root, tuple(names), files), []


def shadowed_packages(suite: WitnessSuite, packages: Iterable[str]) -> list[Refusal]:
    """A suite file an import would load in place of a package under test."""
    top = {path.partition("/")[0].partition(".")[0] for path in suite.files}
    return [
        Refusal(
            "witness_file_shadows_a_package",
            suite.harness_root,
            f"it holds {name}, the import name of a bound package",
        )
        for name in sorted(top & set(packages))
    ]


def is_registry_witness(witness: Any) -> bool:
    """A declared witness that states neither its input nor its expectation: the registry's code does."""
    return isinstance(witness, Mapping) and not {"input", "expected"} & set(witness)


def cited_witnesses(
    witnesses: Sequence[Mapping[str, Any]],
    names: Iterable[str],
    law_refs: Iterable[str],
) -> tuple[list[dict[str, Any]], list[Refusal]]:
    """``{id, source_law_refs}`` of every declared registry witness, or a refusal for each defect."""
    known, laws = set(names), set(law_refs)
    cited: list[dict[str, Any]] = []
    refusals: list[Refusal] = []
    for position, witness in enumerate(witnesses):
        name, cites = witness.get("id"), witness.get("cites")
        where = f"witnesses[{position}]"
        if not isinstance(name, str) or name not in known:
            refusals.append(
                Refusal(
                    "witness_not_registered", where, f"the registry holds no {name!r}"
                )
            )
        elif any(name == c["id"] for c in cited):
            refusals.append(Refusal("witness_id_duplicate", where, f"{name} repeats"))
        elif (
            not isinstance(cites, list)
            or not cites
            or not all(isinstance(c, str) for c in cites)
            or len(set(cites)) != len(cites)
        ):
            refusals.append(
                Refusal(
                    "witness_clause_not_cited",
                    where,
                    f"{name} cites no law, or one twice",
                )
            )
        elif not set(cites) <= laws:
            unknown = ", ".join(sorted(set(cites) - laws))
            refusals.append(
                Refusal("witness_clause_not_declared", where, f"{name} cites {unknown}")
            )
        else:
            cited.append({"id": name, "source_law_refs": list(cites)})
    return cited, refusals


def mark_table_cases(document: Mapping[str, Any]) -> dict[str, Any]:
    """*document* with every executable case unresolved: one closure has one suite, and this one is code."""
    cases, unresolved = document.get("fixture_cases"), document.get("unresolved")
    if not isinstance(cases, list) or not isinstance(unresolved, list):
        return dict(document)
    marked, listed = copy.deepcopy(cases), copy.deepcopy(unresolved)
    for case in marked:
        if isinstance(case, dict) and case.get("disposition") == "executable":
            case.update(disposition="unresolved", blocked_by=[CASE_NOT_RUN])
            listed.append(
                {
                    "case_ref": case.get("id"),
                    "result": "unresolved",
                    "reason": f"the closure's suite is {WITNESS_BINDING}, which runs no case table",
                }
            )
    return {**document, "fixture_cases": marked, "unresolved": listed}


def without_minimum(schema: Mapping[str, Any]) -> dict[str, Any]:
    """The fixture-IR *schema* without its demand for a case, for a product whose cases are witnesses."""
    relaxed = copy.deepcopy(dict(schema))
    relaxed["properties"]["fixture_cases"].pop("min_items", None)
    return relaxed


def witness_view(
    fixture_ir: Mapping[str, Any], cited: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """*fixture_ir* with the witnesses where the conformance rules look for cases; never emitted."""
    return {
        **fixture_ir,
        "fixture_cases": [
            *fixture_ir["fixture_cases"],
            *({**w, "disposition": "executable"} for w in cited),
        ],
    }


def bind_fixture_ir(
    conformance_ir: Mapping[str, Any], fixture_ir: Mapping[str, Any]
) -> dict[str, Any]:
    """*conformance_ir*, derived and checked over :func:`witness_view`, naming the emitted fixture IR."""
    bound = copy.deepcopy(dict(conformance_ir))
    for block in ("subject", "provenance"):
        bound[block]["fixture_ir_digest"] = digest(fixture_ir)
    return bound


def witness_index(
    fixture_ir: Mapping[str, Any],
    suite: WitnessSuite,
    cited: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The ``local-witness/v1`` index: every cited witness, and every table case with why it does not run."""
    return {
        "binding": WITNESS_BINDING,
        "product_ref": fixture_ir["subject"]["product_ref"],
        "closure_digest": fixture_ir["subject"]["closure_digest"],
        "module": suite.module,
        "registry": suite.registry,
        "port_evidence": PORT_EVIDENCE,
        "cases": [
            *(
                {"id": w["id"], "disposition": "executable", "witness": w["id"]}
                for w in cited
            ),
            *(
                {
                    "id": c["id"],
                    "disposition": "unresolved",
                    "blocked_by": list(c["blocked_by"]),
                }
                for c in fixture_ir["fixture_cases"]
            ),
        ],
    }


__all__ = [
    "CASE_NOT_RUN",
    "INDEX_FILE",
    "WITNESS_BINDING",
    "WITNESS_FIELD",
    "WITNESS_IR_GAP",
    "WitnessSuite",
    "bind_fixture_ir",
    "cited_witnesses",
    "is_registry_witness",
    "mark_table_cases",
    "resolve_witness_suite",
    "shadowed_packages",
    "witness_index",
    "witness_view",
    "without_minimum",
]
