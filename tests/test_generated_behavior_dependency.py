"""``l9.binding/python-dependency-package@2``: a Dependency whose surfaces are generated (docs/adr/0020).

The candidate, ``l9.schema/implementation-ir@3`` included, is the carried one, read from a Git store that
``tests/synthetic_behavior_node.py`` writes. Nothing here needs another checkout.
"""

from __future__ import annotations

import ast
import copy
import json
import shutil
import sys
import venv
import zipfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
import synthetic_dependency_product as sdp
import yaml
from test_behavior_limits import _from_a_deep_stack
from test_product import _canonical_authority_store
from test_python_dependency_package_install import _BUILD, _run
from test_python_node_lint import _assert_core_preset_accepts, _lay_out

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidRequest,
    InvalidSpec,
    LoweringUnavailable,
    SemanticCompilerError,
    StructuralValidationFailed,
    TargetBindingMissing,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.binding_selection import (
    applicable_bindings,
    product_target_binding,
)
from l9_semantic_compiler.passes.implementation import (
    IMPLEMENTATION_IR_V3_SCHEMA,
    IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT,
    V3_RULE_CHECKS,
    ImplementationAuthority,
    implementation_ir_violations,
)
from l9_semantic_compiler.product import behavior_candidate
from l9_semantic_compiler.product.behavior_candidate import candidate_behavior_authority
from l9_semantic_compiler.product.compiler import (
    _with_product_behavior,
    compile_implementation,
    compile_package,
    compile_product,
    verify_implementation_build,
    verify_package_build,
)

ERROR = "l9.semantic-compiler.error/"
PACKAGE = sdp.PACKAGE
SURFACE_PATH = f"src/{PACKAGE}/__init__.py"
GENERATED = [
    "evidence/behavior-contracts/behavior_bump_counter.yaml",
    "evidence/behavior-contracts/behavior_coverage_judge.yaml",
    "pyproject.toml",
    SURFACE_PATH,
    f"src/{PACKAGE}/behavior_bump_counter.py",
    f"src/{PACKAGE}/behavior_coverage_judge.py",
    f"src/{PACKAGE}/py.typed",
]
STALE = "each_provenance_behavior_contract_digest_is_the_semantic_digest_of_that_contracts_resolved_content_and_a_mismatch_makes_the_implementation_ir_and_its_target_artifacts_stale"


@pytest.fixture(scope="module")
def authority(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


@pytest.fixture(scope="session")
def foundation() -> Path:
    return sbd.foundation()


def _paths(product: sdp.Product) -> dict[str, Path]:
    return {
        "topology_path": product.root / "product-topology.yaml",
        "repository_path": product.root / "repository-spec.yaml",
        "workflow_path": product.root / "workflow-spec.yaml",
        "authority_lock_path": product.root / "semantics.lock.yaml",
        "contract_catalog_path": product.root / "contracts/compiler-core.yaml",
    }


def _command(
    capsys, command: str, product: sdp.Product, authority: Path, out: Path, *extra: str
) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(
        [
            command,
            *product.inputs(),
            "--authority-lock",
            str(product.root / "semantics.lock.yaml"),
            "--contract-catalog",
            str(product.root / "contracts/compiler-core.yaml"),
            "--authority-root",
            str(authority),
            "--output-dir",
            str(out),
            *extra,
        ]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


def _stages(
    product: sdp.Product, foundation: Path, authority: Path | None = None
) -> SimpleNamespace:
    """Stage 13 and Stage 14 under the gate."""
    paths = _paths(product)
    built = compile_product(**paths, authority_root=authority)
    candidate = candidate_behavior_authority(
        paths["authority_lock_path"],
        gate=sbd.GATE,
        authority_root=foundation,
        candidate_revision=sbd.REVISION,
        target_binding=sbd.BINDING,
    )
    implementation = compile_implementation(
        built,
        authority_lock_path=paths["authority_lock_path"],
        repository_path=paths["repository_path"],
        target_binding=sbd.BINDING,
        candidate=candidate,
    )
    return SimpleNamespace(
        paths=paths, product=built, candidate=candidate, implementation=implementation
    )


def _package(stages: SimpleNamespace, **changed: Any) -> Any:
    given = {"candidate": stages.candidate, **changed}
    return compile_package(
        stages.product,
        stages.implementation,
        authority_lock_path=stages.paths["authority_lock_path"],
        repository_path=stages.paths["repository_path"],
        **given,
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory, authority, foundation) -> SimpleNamespace:
    """The mixed product, built once through the command and once through the API."""
    base = tmp_path_factory.mktemp("dependency")
    product = sbd.write_product(base, authority)
    out = base / "out"
    code = main(
        [
            "package-build",
            *product.inputs(),
            "--authority-lock",
            str(product.root / "semantics.lock.yaml"),
            "--contract-catalog",
            str(product.root / "contracts/compiler-core.yaml"),
            "--authority-root",
            str(authority),
            "--output-dir",
            str(out),
            *sbd.flags(foundation),
        ]
    )
    assert code == 0
    stages = _stages(product, foundation, authority)
    return SimpleNamespace(
        root=product.root,
        spec=product,
        package=out / "package",
        out=out,
        manifest=verify_package_build(out / "package"),
        **vars(stages),
    )


def _unresolved(ir: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {u["obligation_ref"]: (u["result"], u["reason"]) for u in ir["unresolved"]}


def _dispositions(ir: dict[str, Any]) -> dict[str, str]:
    found = {p["port_ref"]: p["disposition"] for p in ir["ports"]}
    found.update({a["adapter_ref"]: a["disposition"] for a in ir["adapters"]})
    return found


def _tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


# ── what is built ────────────────────────────────────────────────────────────


def test_the_ir_carries_each_surface_and_what_generates_it(built):
    ir = built.implementation.implementation_ir
    assert ir["schema"] == IMPLEMENTATION_IR_V3_SCHEMA and ir["unresolved"] == []
    topology = yaml.safe_load((built.root / "product-topology.yaml").read_text())
    surfaces = topology["interfaces"]["public_programmatic_surfaces"]
    assert ir["interfaces"]["public_programmatic_surfaces"] == surfaces
    assert [s.get("behavior_contract_ref") for s in surfaces] == [
        None,
        "example.behavior/coverage-judge@1",
        "example.behavior/counter-bump@1",
    ]
    found = _dispositions(ir)
    assert found.pop("l9.semantic-compiler.port/semantic-compilation") == "bound"
    assert found == {
        sbd.INBOUND: "generable",
        sbd.STORE_PORT: "bound",
        sbd.STORE_ADAPTER: "bound",
    }
    assert ir["composition"]["root"]["disposition"] == "consumer_owned"
    # The command and the API lower the same document.
    written = yaml.safe_load(
        (built.out / "implementation/implementation-ir.yaml").read_text()
    )
    assert written == ir


def test_the_contract_digests_and_the_label_bind_every_record(built):
    expected = [
        {"ref": ref, "digest": digest(sbd.document(surface))}
        for ref, surface in (
            ("example.behavior/counter-bump@1", "bump_counter"),
            ("example.behavior/coverage-judge@1", "coverage_judge"),
        )
    ]
    provenance = built.implementation.implementation_ir["provenance"]
    assert provenance["behavior_contracts"] == expected
    receipt = yaml.safe_load(
        (built.package / "evidence/compilation-receipt.yaml").read_text()
    )
    for inputs in (built.implementation.receipt["inputs"], receipt["inputs"]):
        assert [i for i in inputs if i["ref"].startswith("example.behavior/")] == (
            expected
        )
    manifest = built.manifest
    assert manifest["implementation_ir_schema"] == IMPLEMENTATION_IR_V3_SCHEMA
    assert manifest["realized"] is False
    assert manifest["emission"]["realization"]["status"] == "not_claimed"
    assert manifest["binding_admission"] == "pending_admission"
    for label in (
        manifest["pending_admission"],
        receipt["governing_coordinates"]["pending_admission"],
        built.implementation.receipt["governing_coordinates"]["pending_admission"],
    ):
        assert label == built.candidate.label
    catalogs = {
        c["artifact_id"]: c["authority_status"]
        for c in built.candidate.label["candidate_catalogs"]
    }
    assert catalogs[IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT] == "candidate"


def test_each_generated_surface_is_one_export_and_nothing_is_composed(built, tmp_path):
    emission = built.manifest["emission"]
    assert [a["path"] for a in emission["artifacts"]] == GENERATED
    assert emission["generated_inbound_ports"] == [sbd.INBOUND]
    judge, bump = emission["generated_behavior"]
    assert (judge["exported_as"], judge["awaitable"], judge["ports"]) == (
        f"{PACKAGE}:coverage_judge",
        False,
        [],
    )
    assert bump["exported_as"] == f"{PACKAGE}:bump_counter" and bump["awaitable"]
    assert bump["parameters"] == ["request", "ports"]
    adapter = f"src/{PACKAGE}/core/counters.py::MemoryCounterStore"
    assert bump["ports"] == [
        {
            "port_ref": sbd.STORE_PORT,
            "operations": ["read_counter", "commit_bump"],
            "supplied_by": "consumer",
            "offered": [
                {
                    "adapter_ref": sbd.STORE_ADAPTER,
                    "implementation_ref": adapter,
                    "problem": None,
                }
            ],
        }
    ]
    # Only the surface without a contract still lacks a link to what realizes it.
    owed = [u.get("surface") for u in emission["unresolved_realizations"]]
    assert [s for s in owed if s] == ["tally"]
    source = (built.package / SURFACE_PATH).read_text()
    tree = ast.parse(source)
    imported = [
        (n.level, n.module) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
    ]
    assert imported == [(1, "behavior_bump_counter"), (1, "behavior_coverage_judge")]
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.Call))]
    for path in GENERATED[1:]:
        text = (built.package / path).read_text()
        assert "constellation_node_sdk" not in text and "://" not in text
    artifacts = {p: b for p, b in _tree(built.package).items() if p.startswith("src/")}
    _assert_core_preset_accepts(_lay_out(tmp_path, artifacts), PACKAGE)


def test_two_builds_are_identical(built, capsys, tmp_path, authority, foundation):
    code, _ = _command(
        capsys,
        "package-build",
        built.spec,
        authority,
        tmp_path / "again",
        *sbd.flags(foundation),
    )
    assert code == 0
    assert _tree(tmp_path / "again/package") == _tree(built.package)


# ── the installed package, used by a consumer ────────────────────────────────

_CONSUMER = """
import asyncio, inspect, json, sys
import synthetic_tally as product
from synthetic_tally.core.counters import MemoryCounterStore

given = json.load(open(sys.argv[1]))
judged = [product.coverage_judge(request=r)._asdict() for r in given["judge"]]

store = MemoryCounterStore({"c": 5})
ports = {"example.port/counter-store": store}

def bump(request, ports=ports):
    return asyncio.run(product.bump_counter(request=request, ports=ports))._asdict()

first = {"operation_id": "op-1", "counter": "c", "by": 2}

class Lost(MemoryCounterStore):
    async def commit_bump(self, **arguments):
        await super().commit_bump(**arguments)
        raise ConnectionError("the answer was lost")

lost = Lost({"c": 1})
calls = {
    "first": bump(first),
    "again": bump(first),
    "noted": bump({**first, "operation_id": "op-2", "note": None}),
    "missing": bump({**first, "counter": "other"}),
    "refused": bump({**first, "by": 0}),
    "undecided": bump(first, {"example.port/counter-store": lost}),
}
try:
    bump(first, {})
except TypeError:
    calls["unsupplied"] = "TypeError"
print(json.dumps({
    "file": product.__file__,
    "judged": judged,
    "calls": calls,
    "notes": store.notes,
    "lost": lost.counters,
    "asynchronous": [inspect.iscoroutinefunction(product.coverage_judge),
                     inspect.iscoroutinefunction(product.bump_counter)],
    "gate": sorted(m for m in sys.modules if m.startswith("constellation")),
}))
"""


def test_the_wheel_is_installed_and_every_example_holds_outside_the_repository(
    built, tmp_path
):
    tree = tmp_path / "tree"
    shutil.copytree(built.root / "src", tree / "src")
    # What a package carries for its consumers is evidence, and no part of what is installed.
    shipped = [path for path in GENERATED if not path.startswith("evidence/")]
    assert len(shipped) == len(GENERATED) - 2
    for path in shipped:
        assert not (tree / path).exists()
        shutil.copy(built.package / path, tree / path)
    dist = tmp_path / "dist"
    dist.mkdir()
    wheel = dist / _run([sys.executable, "-c", _BUILD, str(dist)], tree).split()[-1]
    with zipfile.ZipFile(wheel) as archive:
        assert set(archive.namelist()) >= {p.removeprefix("src/") for p in shipped[1:]}
    environment = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(environment)
    python = str(environment / "bin/python")
    offline = ["--no-index", "--no-deps", "--disable-pip-version-check"]
    _run([python, "-m", "pip", "install", *offline, str(wheel)], tmp_path)

    pack = yaml.safe_load((sbd.SPECIMENS / "coverage.judge.examples.yaml").read_text())
    examples = pack["examples"]
    assert len(examples) >= 10
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    given = elsewhere / "given.json"
    given.write_text(json.dumps({"judge": [e["request"] for e in examples]}))
    # -I: neither the source tree nor the working directory is importable, only the install.
    found = json.loads(_run([python, "-I", "-c", _CONSUMER, str(given)], elsewhere))
    assert Path(found["file"]).is_relative_to(environment)
    for example, judged in zip(examples, found["judged"], strict=True):
        assert judged == example["expect"], example["id"]
    assert found["asynchronous"] == [False, True] and found["gate"] == []
    calls = found["calls"]
    assert calls["first"] == {
        "outcome": "raised_once",
        "outcome_class": "success",
        "reason_code": None,
        "contract": "result",
        "value": {"counter": "c", "value": 7},
    }
    # The repeated operation returns what the first one stored, although the counter moved on.
    assert calls["again"]["outcome"] == "known_before"
    assert calls["again"]["value"] == {"counter": "c", "value": 7}
    assert calls["noted"]["value"] == {"counter": "c", "value": 9}
    assert calls["missing"]["reason_code"] == "COUNTER_MISSING"
    assert calls["refused"]["reason_code"] == "INVALID_REQUEST"
    # The commit happened and its answer was lost: unknown, never a success or a refusal.
    assert calls["undecided"]["outcome_class"] == "unknown" and found["lost"] == {
        "c": 3
    }
    assert calls["unsupplied"] == "TypeError"
    assert found["notes"] == [None, None]


# ── selection ────────────────────────────────────────────────────────────────


def _catalog() -> ImplementationAuthority:
    """The carried candidate binding catalog; no schema is needed to select a binding."""
    catalog = yaml.safe_load((sbn.CANDIDATE / "binding_catalog.yaml").read_text())
    return ImplementationAuthority(sbd.REVISION, {}, catalog, {})


def test_the_new_binding_is_chosen_only_by_name():
    catalog = _catalog()
    assert [b["id"] for b in applicable_bindings(catalog, "dependency")] == [
        sbd.ADMITTED_BINDING
    ]
    for named in (None, [], [sbd.ADMITTED_BINDING], "not a list"):
        chosen = product_target_binding(catalog, "dependency", named)
        assert chosen["binding"] == sbd.ADMITTED_BINDING
        assert chosen["selection"] == "unique_applicable_catalog_entry"
    chosen = product_target_binding(catalog, "dependency", [sbd.BINDING])
    assert (chosen["binding"], chosen["selection"]) == (
        sbd.BINDING,
        "named_by_the_product",
    )
    for named in (
        [sbd.ADMITTED_BINDING, sbd.BINDING],
        [sbd.BINDING, sbd.ADMITTED_BINDING],
        [sbd.BINDING, sbn.BINDING],
    ):
        with pytest.raises(AmbiguousSemantics):
            product_target_binding(catalog, "dependency", named)
    with pytest.raises(TargetBindingMissing):
        product_target_binding(catalog, "dependency", ["l9.binding/unknown@1"])


def test_a_product_that_names_the_new_binding_gets_it_alone_or_is_refused(
    capsys, tmp_path, authority
):
    """The implied binding never replaces it, and it is never one of two."""
    product = sbd.write_product(tmp_path, authority)
    both = sbd.write_product(
        tmp_path / "both",
        authority,
        topology=lambda t: t["build"].update(
            target_binding_refs=[sbd.ADMITTED_BINDING, sbd.BINDING]
        ),
    )
    for command in ("package-build", "implementation-build"):
        for extra in ((), ("--target-binding", sbd.BINDING)):
            code, report = _command(
                capsys, command, product, authority, tmp_path / "out", *extra
            )
            assert code == 0, report
            assert sbd.BINDING in json.dumps(report)
        for spec, extra in (
            (product, ("--target-binding", sbd.ADMITTED_BINDING)),
            (both, ()),
            (both, ("--target-binding", sbd.ADMITTED_BINDING)),
        ):
            code, report = _command(
                capsys, command, spec, authority, tmp_path / "out", *extra
            )
            assert code == 2, report
            assert report["typed_failure"] == ERROR + "AMBIGUOUS_SEMANTICS"


def test_a_candidate_that_does_not_hold_the_v3_contract_is_refused(tmp_path, authority):
    """A candidate that holds the binding and not the l9.schema/implementation-ir@3 it consumes."""
    product = sbd.write_product(tmp_path, authority)
    (tmp_path / "store").mkdir()
    store, revision = sbn.candidate_store(
        tmp_path / "store", without=("implementation_ir_v3.schema.yaml",)
    )
    lock = product.root / "semantics.lock.yaml"
    given = {"gate": sbd.GATE, "authority_root": store, "candidate_revision": revision}
    # The same store serves the node binding, whose contract is the admitted one.
    assert candidate_behavior_authority(lock, **given, target_binding=sbn.BINDING)
    with pytest.raises(SemanticCompilerError):
        candidate_behavior_authority(lock, **given, target_binding=sbd.BINDING)
    with pytest.raises(InvalidRequest):
        candidate_behavior_authority(lock, **given, target_binding=sbd.ADMITTED_BINDING)


def test_the_gate_selects_by_name_and_never_builds_the_admitted_binding(
    capsys, tmp_path, authority, foundation
):
    def refused(spec, *extra: str) -> str:
        code, report = _command(
            capsys,
            "package-build",
            spec,
            authority,
            tmp_path / "out",
            *sbd.flags(foundation),
            *extra,
        )
        assert code == 2, report
        return report["typed_failure"].removeprefix(ERROR)

    def named(refs):
        return lambda t: t["build"].update(target_binding_refs=refs)

    both = sbd.write_product(
        tmp_path / "both",
        authority,
        topology=named([sbd.ADMITTED_BINDING, sbd.BINDING]),
    )
    assert refused(both) == "AMBIGUOUS_SEMANTICS"
    # A caller cannot settle what the product leaves open.
    assert refused(both, "--target-binding", sbd.BINDING) == "AMBIGUOUS_SEMANTICS"
    first = sbd.write_product(
        tmp_path / "first", authority, topology=named([sbd.ADMITTED_BINDING])
    )
    assert refused(first) == "INVALID_REQUEST"
    assert refused(first, "--target-binding", sbd.BINDING) == "AMBIGUOUS_SEMANTICS"

    def unnamed(t):
        del t["build"]["target_binding_refs"]
        python = "technology_capabilities.yaml#technologies[python]"
        t["technology"]["language_constraints"] = [python]

    silent = sbd.write_product(tmp_path / "silent", authority, topology=unnamed)
    assert refused(silent) == "INVALID_REQUEST"
    code, report = _command(
        capsys,
        "package-build",
        silent,
        authority,
        tmp_path / "explicit",
        *sbd.flags(foundation),
        "--target-binding",
        sbd.BINDING,
    )
    assert code == 0, report
    assert report["target_binding_selection"] == {"selection": "explicit"}


@pytest.mark.parametrize(
    ("named", "option"),
    [
        ([sbd.ADMITTED_BINDING], sbd.BINDING),
        ([sbd.ADMITTED_BINDING, sbd.BINDING], sbd.BINDING),
        ([sbd.BINDING], sbd.ADMITTED_BINDING),
        ([sbd.ADMITTED_BINDING, sbd.BINDING], None),
    ],
)
def test_every_command_refuses_an_option_the_product_contradicts(
    capsys, tmp_path, authority, foundation, named, option
):
    product = sbd.write_product(
        tmp_path,
        authority,
        topology=lambda t: t["build"].update(target_binding_refs=named),
    )
    extra = ("--target-binding", option) if option else ()
    out = tmp_path / "out"
    for command in ("implementation-build", "package-build", "birth-closure"):
        source = ("--source-revision", product.commit)
        code, report = _command(
            capsys,
            command,
            product,
            authority,
            out,
            *sbd.flags(foundation),
            *extra,
            *(source if command == "birth-closure" else ()),
        )
        assert code == 2, (command, report)
        assert report["typed_failure"] == ERROR + "AMBIGUOUS_SEMANTICS", command
    assert not list(out.rglob("implementation-ir.yaml"))


def test_the_commands_refuse_another_gate_and_ungated_candidate_inputs(
    built, capsys, tmp_path, authority, foundation
):
    root = str(foundation)
    for extra in (
        sbd.flags(foundation, gate="l9.semantic-compiler.gate/other@1"),
        ("--candidate-authority-root", root),
        ("--candidate-authority-revision", sbd.REVISION),
        sbd.flags(foundation, revision=sbd.REVISION[:12]),
    ):
        code, report = _command(
            capsys, "package-build", built.spec, authority, tmp_path / "out", *extra
        )
        assert code == 2 and report["typed_failure"] == ERROR + "INVALID_REQUEST"
    code, report = _command(
        capsys,
        "implementation-build",
        built.spec,
        authority,
        tmp_path / "ib",
        *sbd.flags(foundation),
    )
    assert code == 0 and report["status"] == "pending_admission"
    assert report["target_binding"] == sbd.BINDING
    # No admitted consumer reads either gated output.
    with pytest.raises(UnsatisfiedPrecondition):
        verify_implementation_build(tmp_path / "ib")
    with pytest.raises((UnsatisfiedPrecondition, UnresolvedReference)):
        _package(built, candidate=None)


def test_a_v3_contract_with_another_rule_is_refused(built):
    schema = built.candidate.authority.schema
    assert set(schema["semantic_rules"]) == set(V3_RULE_CHECKS)
    arguments = (
        IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT,
        IMPLEMENTATION_IR_V3_SCHEMA,
        V3_RULE_CHECKS,
    )
    behavior_candidate._require_schema(schema, *arguments)
    amended = {**schema, "semantic_rules": [*schema["semantic_rules"], "a_new_rule"]}
    for changed in (
        amended,
        {**schema, "artifact_id": "l9.schema/implementation-ir@2"},
    ):
        with pytest.raises(InvalidSpec):
            behavior_candidate._require_schema(changed, *arguments)


# ── a surface without a contract ─────────────────────────────────────────────


def _uncontracted(t: dict[str, Any]) -> None:
    """Only the tally surface, as the admitted binding knows it."""
    del t["contracts"]["behavior"]
    t["interfaces"]["public_programmatic_surfaces"][1:] = []
    t["ports"]["inbound"][1:] = []
    t["ports"]["outbound"] = t["adapters"]["outbound"] = []


def test_a_product_without_contracts_is_built_as_the_admitted_binding_builds_it(
    capsys, tmp_path, authority, foundation
):
    def admitted(t):
        _uncontracted(t)
        t["build"]["target_binding_refs"] = [sbd.ADMITTED_BINDING]

    old = sbd.write_product(tmp_path / "old", authority, topology=admitted)
    new = sbd.write_product(tmp_path / "new", authority, topology=_uncontracted)
    assert _command(capsys, "package-build", old, authority, tmp_path / "a")[0] == 0
    gated = sbd.flags(foundation)
    code, report = _command(
        capsys, "package-build", new, authority, tmp_path / "b", *gated
    )
    assert code == 0 and "generated_behavior" not in report
    first, second = (_tree(tmp_path / d / "package") for d in ("a", "b"))
    assert first.keys() == second.keys()
    assert first["pyproject.toml"] == second["pyproject.toml"]
    before, after = (verify_package_build(tmp_path / d / "package") for d in ("a", "b"))
    assert before["emission"].keys() == after["emission"].keys()
    # The module differs only in the coordinates of its first lines.
    text = first[SURFACE_PATH].decode()
    for old_text, new_text in (
        (sbd.ADMITTED_BINDING, sbd.BINDING),
        (before["implementation_ir_digest"], after["implementation_ir_digest"]),
        (before["authority_revision"], after["authority_revision"]),
    ):
        assert old_text in text
        text = text.replace(old_text, new_text)
    assert text.encode() == second[SURFACE_PATH]


# ── stale and mutated ImplementationIRs ──────────────────────────────────────


def _violated(built: SimpleNamespace, ir: Any, **changed: Any) -> set[str]:
    contracts = {d["contract"]["ref"]: d for d in map(sbd.document, sbd.SURFACES)}
    authority = replace(
        built.candidate.authority, **{"behavior_contracts": contracts, **changed}
    )
    return {
        v["rule"]
        for v in implementation_ir_violations(
            ir,
            manifest=built.product.product_manifest,
            resolved=built.product.resolved,
            authority=authority,
            repo_root=built.root,
        )
    }


def _rule(start: str) -> str:
    (found,) = [rule for rule in V3_RULE_CHECKS if rule.startswith(start)]
    return found


def _drop_reference(ir):
    del ir["interfaces"]["public_programmatic_surfaces"][1]["behavior_contract_ref"]


def _unlist(ir):
    ir["provenance"]["behavior_contracts"].pop()


def _list_generable_surface(ir):
    ir["unresolved"].append(
        {"obligation_ref": "bump_counter", "result": "unresolved", "reason": "r"}
    )


def _bind_inbound(ir):
    port = next(p for p in ir["ports"] if p["port_ref"] == sbd.INBOUND)
    port["disposition"] = "bound"
    port["implementation_ref"] = f"src/{PACKAGE}/core/service.py::TallyService"


def _generate(ref: str):
    def edit(ir):
        entry = next(
            e
            for e in ir["ports"] + ir["adapters"]
            if ref in (e.get("port_ref"), e.get("adapter_ref"))
        )
        entry["disposition"] = "generable"
        entry.pop("implementation_ref")

    return edit


def _move_contract(ir):
    port = next(p for p in ir["ports"] if p["port_ref"] == sbd.INBOUND)
    port["contract_refs"].pop()


def _digest(ir):
    ir["provenance"]["behavior_contracts"][0]["digest"] = "sha256:" + "0" * 64


@pytest.mark.parametrize(
    ("edit", "rule"),
    [
        (_drop_reference, "public_programmatic_surfaces_are_exactly"),
        (_unlist, "a_public_programmatic_surface_is_generable_exactly"),
        (_unlist, "a_behavior_contract_ref_supports_generable_only"),
        (_list_generable_surface, "a_public_programmatic_surface_is_generable_exactly"),
        (_list_generable_surface, "unresolved_obligations_are_listed"),
        (_bind_inbound, "an_inbound_port_or_its_adapter_is_generable_exactly"),
        (_move_contract, "an_inbound_port_serves_exactly"),
        (_generate(sbd.STORE_PORT), "an_outbound_or_extension_port"),
        (_generate(sbd.STORE_ADAPTER), "an_outbound_or_extension_port"),
        (_digest, "each_provenance_behavior_contract_digest"),
    ],
)
def test_a_changed_ir_breaks_the_rule_that_states_it(built, edit, rule):
    ir = copy.deepcopy(built.implementation.implementation_ir)
    assert _violated(built, ir) == set()
    edit(ir)
    assert _rule(rule) in _violated(built, ir)


def test_an_ir_that_hides_what_is_not_generable_breaks_the_rules_that_list_it(
    tmp_path, authority, foundation
):
    """The IR of a product with an undetermined surface and an inbound port realized twice."""

    def draft(found: dict[str, Any]) -> None:
        found["contract"]["status"] = "candidate"

    def both(t: dict[str, Any]) -> None:
        _bound_inbound(t)
        first, port = t["ports"]["inbound"]
        port["contract_refs"] = ["example.contract/coverage-judge@1"]
        first["contract_refs"].append("example.contract/counter-bump@1")

    product = sbd.write_product(
        tmp_path, authority, topology=both, contracts={"bump_counter": draft}
    )
    stages = _stages(product, foundation)
    # What the product's own documents support, as every stage resolves it.
    authority_used = _with_product_behavior(
        stages.candidate.authority,
        stages.product,
        target_binding=sbd.BINDING,
        repo_root=product.root,
    )
    ir = stages.implementation.implementation_ir
    listed = {e["obligation_ref"]: e["result"] for e in ir["unresolved"]}
    assert listed == {"bump_counter": "unresolved", sbd.INBOUND: "ambiguous"}

    def violated(changed: Any) -> set[str]:
        return {
            v["rule"]
            for v in implementation_ir_violations(
                changed,
                manifest=stages.product.product_manifest,
                resolved=stages.product.resolved,
                authority=authority_used,
                repo_root=product.root,
            )
        }

    def broken(edit: Any) -> set[str]:
        changed = copy.deepcopy(ir)
        edit(changed["unresolved"])
        return violated(changed)

    assert violated(ir) == set()

    def drop(entries: list[dict[str, Any]]) -> None:
        entries[:] = [e for e in entries if e["obligation_ref"] != "bump_counter"]

    def soften(entries: list[dict[str, Any]]) -> None:
        for entry in entries:
            entry["result"] = "unresolved"

    assert _rule("a_public_programmatic_surface_whose_behavior") in broken(drop)
    assert _rule("an_inbound_port_or_its_adapter_with_a_manifest") in broken(soften)


def test_a_generated_surface_no_inbound_port_serves_is_refused(
    tmp_path, authority, foundation
):
    """As one bound to product code: nothing of the product publishes its contract."""

    def unserved(t: dict[str, Any]) -> None:
        t["ports"]["inbound"][1]["contract_refs"].remove(
            "example.contract/counter-bump@1"
        )

    with pytest.raises(UnresolvedReference) as refused:
        _stages(sbd.write_product(tmp_path, authority, topology=unserved), foundation)
    assert [s["id"] for s in refused.value.diagnostics["surfaces"]] == ["bump_counter"]


def test_a_manifest_surface_with_another_key_is_never_lowered(built):
    manifest = copy.deepcopy(built.product.product_manifest)
    manifest["interfaces"]["public_programmatic_surfaces"][0]["extra"] = "x"
    changed = SimpleNamespace(
        root=built.root,
        candidate=built.candidate,
        product=SimpleNamespace(product_manifest=manifest, resolved=True),
    )
    violated = _violated(changed, built.implementation.implementation_ir)
    assert _rule("a_manifest_public_programmatic_surface_entry") in violated


def test_a_changed_contract_digest_makes_the_ir_stale(built):
    ref = "example.behavior/counter-bump@1"
    changed = sbd.document("bump_counter")
    changed["contract"]["statement"] += " Changed."
    contracts = {
        ref: changed,
        "example.behavior/coverage-judge@1": sbd.document("coverage_judge"),
    }
    ir = built.implementation.implementation_ir
    assert _violated(built, ir, behavior_contracts=contracts) == {STALE}


def test_a_contract_changed_after_stage_14_refuses_the_package(
    tmp_path, authority, foundation
):
    product = sbd.write_product(tmp_path, authority)
    stages = _stages(product, foundation)
    path = product.root / sbd.contract_path("bump_counter")
    path.write_bytes(path.read_bytes() + b"# one more byte\n")
    with pytest.raises(StructuralValidationFailed) as refused:
        _package(stages)
    assert STALE in {v["rule"] for v in refused.value.diagnostics["violations"]}


@pytest.mark.parametrize("part", ["maps", "rules"])
def test_a_binding_whose_text_changed_is_refused(built, part):
    """The maps are prose, so a text this lowering was not written against is never lowered."""
    catalog = copy.deepcopy(built.candidate.authority.binding_catalog)
    (binding,) = [b for b in catalog["bindings"] if b["id"] == sbd.BINDING]
    if part == "maps":
        binding["maps"]["generated_behavior"] += " Each outcome is a success."
    else:
        binding["rules"].append("a_rule_this_lowering_does_not_know")
    changed = replace(
        built.candidate,
        authority=replace(built.candidate.authority, binding_catalog=catalog),
    )
    with pytest.raises(LoweringUnavailable) as refused:
        _package(built, candidate=changed)
    assert refused.value.diagnostics["binding_ref"] == sbd.BINDING


def test_the_largest_documents_are_built_whatever_stack_the_caller_has(
    tmp_path, authority, foundation
):
    """A 24,000-operand sum and a record 123 levels deep, lowered from a nearly full stack."""

    def deep(found: dict[str, Any]) -> None:
        value: Any = {"const": 1}
        for _ in range(123):
            value = {"record": {"r": value}}
        found["outcomes"][0]["result"]["record"]["deep"] = value

    def wide(found: dict[str, Any]) -> None:
        (step,) = [s["derive"] for s in found["steps"] if "derive" in s]
        step["value"]["args"] += [{"const": 0}] * 24_000

    product = sbd.write_product(
        tmp_path, authority, contracts={"coverage_judge": deep, "bump_counter": wide}
    )
    stages = _stages(product, foundation)
    package = _from_a_deep_stack(lambda: _package(stages), left=120)
    assert [
        b["surface"] for b in package.manifest["emission"]["generated_behavior"]
    ] == [
        "coverage_judge",
        "bump_counter",
    ]


# ── what stays unresolved, and what is refused ───────────────────────────────


def _bound_inbound(t: dict[str, Any]) -> None:
    t["ports"]["inbound"][1]["implementation_ref"] = (
        f"src/{PACKAGE}/core/service.py::TallyService"
    )


def _inbound_adapter(**more: str):
    def edit(t: dict[str, Any]) -> None:
        t["adapters"]["inbound"] = [
            {"adapter_ref": "example.adapter/in", "realizes_port": sbd.INBOUND, **more}
        ]

    return edit


@pytest.mark.parametrize(
    ("edits", "expected"),
    [
        pytest.param(
            {
                "contracts": {
                    "bump_counter": lambda d: d["contract"].update(status="candidate")
                }
            },
            {
                "bump_counter": ("unresolved", "status is candidate"),
                sbd.INBOUND: ("unresolved", "not every operation its port serves"),
            },
            id="candidate-contract",
        ),
        pytest.param(
            {
                "contracts": {
                    "coverage_judge": lambda d: d["contract"].update(owner="other")
                }
            },
            {
                "coverage_judge": ("incompatible", "contract.owner"),
                sbd.INBOUND: ("unresolved", "not every operation its port serves"),
            },
            id="another-owner",
        ),
        pytest.param(
            {"topology": _bound_inbound},
            {
                sbd.INBOUND: (
                    "ambiguous",
                    "every operation its port serves is generable",
                )
            },
            id="generated-port-with-an-implementation",
        ),
        pytest.param(
            {"topology": _inbound_adapter()},
            {"example.adapter/in": ("unresolved", "declares no implementation_ref")},
            id="adapter-the-binding-does-not-generate",
        ),
    ],
)
def test_what_a_contract_does_not_determine_is_unresolved_and_never_built(
    tmp_path, authority, foundation, edits, expected
):
    stages = _stages(sbd.write_product(tmp_path, authority, **edits), foundation)
    found = _unresolved(stages.implementation.implementation_ir)
    assert found.keys() == expected.keys()
    for ref, (result, reason) in expected.items():
        assert found[ref][0] == result and reason in found[ref][1]
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        _package(stages)
    assert set(refused.value.diagnostics["blockers"]) == expected.keys()


def test_a_bound_adapter_of_a_generated_port_stays_bound(
    tmp_path, authority, foundation
):
    """Ambiguous exactly where the binding generates the obligation: this one generates no adapter."""
    edit = _inbound_adapter(implementation_ref=f"src/{PACKAGE}/api.py::tally")
    stages = _stages(sbd.write_product(tmp_path, authority, topology=edit), foundation)
    ir = stages.implementation.implementation_ir
    assert ir["unresolved"] == []
    (adapter,) = [a for a in ir["adapters"] if a["adapter_ref"] == "example.adapter/in"]
    assert adapter["disposition"] == "bound"
    (port,) = [p for p in ir["ports"] if p["port_ref"] == sbd.INBOUND]
    assert port["disposition"] == "generable"
    assert _package(stages).manifest["emission"]["generated_inbound_ports"] == [
        sbd.INBOUND
    ]


def test_a_port_that_also_serves_a_bound_surface_keeps_its_implementation(
    tmp_path, authority, foundation
):
    def shared(t):
        first, second = t["ports"]["inbound"]
        first["contract_refs"] += second["contract_refs"]
        t["ports"]["inbound"] = [first]

    stages = _stages(
        sbd.write_product(tmp_path, authority, topology=shared), foundation
    )
    ir = stages.implementation.implementation_ir
    assert ir["unresolved"] == [] and ir["ports"][0]["disposition"] == "bound"
    emission = _package(stages).manifest["emission"]
    assert emission["generated_inbound_ports"] == []
    assert [b["surface"] for b in emission["generated_behavior"]] == [
        "coverage_judge",
        "bump_counter",
    ]


def test_an_action_of_a_dependency_is_never_generated(tmp_path, authority, foundation):
    """The binding maps public surfaces; an interface action has no realization in it."""

    def acting(t):
        surface = t["interfaces"]["public_programmatic_surfaces"].pop()
        t["interfaces"]["actions"] = [
            {**surface, "effect_class": "derived_artifact_production"}
        ]
        t["effects"]["consequential_operations"] = [surface["id"]]

    def contract(d):
        d["operation"]["kind"] = "interface_action"

    def routed(t):
        acting(t)
        t["interfaces"]["actions"][0]["result_contract_ref"] = (
            "example.contract/counter-bump@1"
        )

    product = sbd.write_product(
        tmp_path, authority, topology=routed, contracts={"bump_counter": contract}
    )
    ir = _stages(product, foundation).implementation.implementation_ir
    result, reason = _unresolved(ir)["bump_counter"]
    assert result == "unresolved" and "maps no realization" in reason


def _renamed(new: str):
    """bump_counter under another id, in the topology and in its contract."""

    def topology(t):
        t["interfaces"]["public_programmatic_surfaces"][2]["id"] = new

    def contract(d):
        d["operation"]["ref"] = new
        d["effects"][0]["reconciled_by"] = new

    return {"topology": topology, "contracts": {"bump_counter": contract}}


@pytest.mark.parametrize(
    ("new", "error"),
    [
        ("bump-counter", LoweringUnavailable),
        ("counter.bump", LoweringUnavailable),
        ("class", LoweringUnavailable),
        ("async", LoweringUnavailable),
        ("None", LoweringUnavailable),
        ("core", AmbiguousSemantics),
        ("api", AmbiguousSemantics),
        ("GENERATED_BEHAVIOR", AmbiguousSemantics),
        ("behavior_coverage_judge", AmbiguousSemantics),
        ("__all__", AmbiguousSemantics),
    ],
)
def test_an_id_that_cannot_be_the_exported_name_is_refused(
    tmp_path, authority, foundation, new, error
):
    stages = _stages(
        sbd.write_product(tmp_path, authority, **_renamed(new)), foundation
    )
    # The behavior itself is determined; only its export is not.
    assert stages.implementation.realizable
    with pytest.raises(error) as refused:
        _package(stages)
    assert refused.value.diagnostics["surfaces"] == [new]


@pytest.mark.parametrize(
    ("declared", "accepted"),
    [
        (">=3.10", True),
        (">=3.11,<4", True),
        ("~=3.12.1", True),
        (">=3.9", False),
        (">=3", False),
        ("<4", False),
        (">3.9", False),
        ("!=3.10.*", False),
    ],
)
def test_the_declared_python_must_run_the_generated_modules(declared, accepted):
    from l9_semantic_compiler.passes import python_dependency

    assert python_dependency._requires_minimum_python(declared) is accepted


def test_a_package_for_an_older_python_is_refused(tmp_path, authority, foundation):
    product = sbd.write_product(
        tmp_path,
        authority,
        repository=lambda r: r["packaging"].update(requires_python=">=3.9"),
    )
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        _package(_stages(product, foundation))
    assert refused.value.diagnostics["field"] == "/packaging/requires_python"


@pytest.mark.parametrize("value", [[], {}, [[]], {"a": 1}, 7], ids=repr)
@pytest.mark.parametrize(
    "field",
    [
        ("interfaces", "public_programmatic_surfaces", 1, "id"),
        ("interfaces", "public_programmatic_surfaces", 1, "contract_ref"),
        ("interfaces", "public_programmatic_surfaces", 1, "behavior_contract_ref"),
        ("ports", "inbound", 1, "port_ref"),
        ("ports", "inbound", 1, "contract_refs", 0),
        ("ports", "outbound", 0, "port_ref"),
        ("adapters", "outbound", 0, "adapter_ref"),
        ("adapters", "outbound", 0, "realizes_port"),
        ("contracts", "behavior", 0, "ref"),
    ],
    ids=lambda v: ".".join(map(str, v)) if isinstance(v, tuple) else repr(v),
)
def test_a_malformed_field_never_ends_in_an_untyped_error(
    tmp_path, authority, foundation, field, value
):
    """A list or mapping where a text belongs is refused, or leaves its surface unresolved."""

    def edit(t: dict[str, Any]) -> None:
        for step in field[:-1]:
            t = t[step]
        t[field[-1]] = value

    product = sbd.write_product(tmp_path, authority, topology=edit)
    with pytest.raises(SemanticCompilerError):
        _package(_stages(product, foundation))


def test_product_source_at_a_generated_path_is_refused(tmp_path, authority, foundation):
    def source(root: Path) -> None:
        (root / f"src/{PACKAGE}/behavior_bump_counter.py").write_text("VALUE = 1\n")

    product = sbd.write_product(tmp_path, authority, source=source)
    with pytest.raises(AmbiguousSemantics) as refused:
        _package(_stages(product, foundation))
    assert refused.value.diagnostics["paths"] == [
        f"src/{PACKAGE}/behavior_bump_counter.py"
    ]


@pytest.mark.parametrize("bound", ["find", None], ids=["beside-find", "alone"])
def test_an_id_python_would_read_as_another_is_refused(
    tmp_path, authority, foundation, bound
):
    """Python normalizes an imported name to NFKC: both ids would be exported as ``find``."""
    ligature = "\ufb01nd"
    edits = _renamed(ligature)
    rename = edits["topology"]

    def topology(t: dict[str, Any]) -> None:
        rename(t)
        if bound:
            t["interfaces"]["public_programmatic_surfaces"][1]["id"] = bound

    def judge(d: dict[str, Any]) -> None:
        d["operation"]["ref"] = bound or "coverage_judge"

    edits["topology"] = topology
    edits["contracts"]["coverage_judge"] = judge
    stages = _stages(sbd.write_product(tmp_path, authority, **edits), foundation)
    assert stages.implementation.realizable
    with pytest.raises(LoweringUnavailable) as refused:
        _package(stages)
    assert refused.value.diagnostics["surfaces"] == [ligature]
    assert refused.value.diagnostics["read_as"] == {ligature: "find"}


def _bound_id(new: str):
    """coverage_ratio, a surface with code of its own, under another id."""

    def topology(t: dict[str, Any]) -> None:
        (surface,) = [
            s
            for s in t["interfaces"]["public_programmatic_surfaces"]
            if "behavior_contract_ref" not in s
        ]
        surface["id"] = new

    return topology


@pytest.mark.parametrize("new", ["\uff42ump_counter", "bump_counte\U0001d42b"])
def test_a_bound_surface_python_would_read_as_a_generated_one_is_refused(
    tmp_path, authority, foundation, new
):
    """Asking for the bound surface by name would run the behavior of the generated one."""
    product = sbd.write_product(tmp_path, authority, topology=_bound_id(new))
    stages = _stages(product, foundation)
    assert stages.implementation.realizable
    with pytest.raises(AmbiguousSemantics) as refused:
        _package(stages)
    assert refused.value.diagnostics["read_as"] == {
        "bump_counter": sorted(["bump_counter", new])
    }


def test_a_bound_surface_id_that_collides_with_nothing_generated_is_kept(
    tmp_path, authority, foundation
):
    """It is no exported name, so its form is its owner's business, as under the admitted binding."""
    product = sbd.write_product(tmp_path, authority, topology=_bound_id("\ufb01nd"))
    assert _package(_stages(product, foundation)).manifest


def test_ids_that_differ_only_in_case_have_files_that_do_not(
    tmp_path, authority, foundation
):
    """Two exports and two modules, on a file system that folds case too."""
    edits = _renamed("Judge")
    rename = edits["topology"]

    def topology(t: dict[str, Any]) -> None:
        rename(t)
        t["interfaces"]["public_programmatic_surfaces"][1]["id"] = "judge"

    edits["topology"] = topology
    edits["contracts"]["coverage_judge"] = lambda d: d["operation"].update(ref="judge")
    stages = _stages(sbd.write_product(tmp_path, authority, **edits), foundation)
    emission = _package(stages).manifest["emission"]
    paths = [b["path"] for b in emission["generated_behavior"]]
    assert [b["surface"] for b in emission["generated_behavior"]] == ["judge", "Judge"]
    assert len({p.casefold() for p in paths}) == 2


@pytest.mark.parametrize(
    "name",
    [
        "Behavior_bump_counter.py",
        "behavior_bump_counter/__init__.py",
        "behavior_bump_counter.cpython-312-x86_64-linux-gnu.so",
    ],
)
def test_product_code_that_would_replace_a_generated_module_is_refused(
    tmp_path, authority, foundation, name
):
    """One file where case is folded, or a package or extension Python imports before the module."""

    def source(root: Path) -> None:
        path = root / f"src/{PACKAGE}/{name}"
        path.parent.mkdir(exist_ok=True)
        path.write_text("")

    product = sbd.write_product(tmp_path, authority, source=source)
    with pytest.raises(AmbiguousSemantics) as refused:
        _package(_stages(product, foundation))
    assert refused.value.diagnostics["paths"] == [f"src/{PACKAGE}/{name.split('/')[0]}"]


def test_a_called_port_without_an_implementation_is_still_the_consumers(
    tmp_path, authority, foundation
):
    def bare(t):
        del t["ports"]["outbound"][0]["implementation_ref"]
        t["adapters"]["outbound"] = []

    stages = _stages(sbd.write_product(tmp_path, authority, topology=bare), foundation)
    assert stages.implementation.realizable
    emission = _package(stages).manifest["emission"]
    assert emission["optional_ports_unrealized"] == [sbd.STORE_PORT]
    assert emission["generated_behavior"][1]["ports"][0]["offered"] == []


def test_an_offered_adapter_that_does_not_fit_the_call_says_so(
    tmp_path, authority, foundation
):
    def source(root: Path) -> None:
        path = root / f"src/{PACKAGE}/core/counters.py"
        old = "async def read_counter(self, *, counter: str) -> tuple[str, dict[str, Any]]:\n        if"
        text = path.read_text()
        assert text.count(old) == 1
        path.write_text(text.replace(old, old.replace("counter: str", "name: str")))

    stages = _stages(sbd.write_product(tmp_path, authority, source=source), foundation)
    (port,) = _package(stages).manifest["emission"]["generated_behavior"][1]["ports"]
    assert "method read_counter takes ['name']" in port["offered"][0]["problem"]


def test_a_refused_behavior_is_explained_in_the_report_of_each_command(
    tmp_path, capsys, authority, foundation
):
    """CG-2, core attempt 1: the reason stood in one file under the output, and the report had names only."""

    def missing(found: dict[str, Any]) -> None:
        value = {
            "op": "digest",
            "canonicalization": "rfc8785",
            "encoding": "prefixed",
            "of": {"record": {"by": {"var": "input.by"}}},
        }
        found["steps"].insert(
            0, {"derive": {"name": "bound", "sort": "digest", "value": value}}
        )

    product = sbd.write_product(
        tmp_path / "p", authority, contracts={"bump_counter": missing}
    )
    flags = sbd.flags(foundation)
    for command in ("package-build", "implementation-build"):
        out = tmp_path / command
        code, report = _command(capsys, command, product, authority, out, *flags)
        assert code == 2
        surface, port = report["blocker_diagnostics"]
        assert surface["obligation_ref"] == "bump_counter"
        assert surface["source"] == sbd.contract_path("bump_counter")
        (violation,) = surface["violations"]
        branch = violation["failure_branch"]
        assert (branch["step"], branch["state"]) == ("bound", "missing")
        assert [v["value"] for v in branch["refusable_values"]] == ["input.by"]
        # The port is open only because of the surface, and stands after it.
        assert port["obligation_ref"] == sbd.INBOUND
        assert port["follows_from"] == ["bump_counter"]
        assert report["realization_blockers"][0] == sbd.INBOUND
