"""DEP-C: the compiler can realize an ordinary Dependency without Node realization (directive D11).

Binding selection and birth-closure become product-kind aware:

1. node: selection and the birth closure are byte-identical to before (digests captured at the stack
   base 085a58c over the existing l9-state-711da68 fixture);
   The v3.62.0 pin (218057b0, docs/adr/0012) moves only the pin-derived digests of that closure;
2. dependency against the admitted catalog: never a fallback to a Node binding. At @575ed15e the
   kind had no binding and selection was a typed UNRESOLVED_REFERENCE naming the kind, the catalog
   revision and Quantum-L9/.github#305. SCE-REPIN (CTO ANSWER B12 Q1): admitted v3.55.0 @88f6f96c
   carries l9.binding/python-dependency-package@1, so selection now resolves to that binding, and
   the compiler's own dependency stops at the realization stage on the ADR-046:87 composition-root
   gap. #305 activation (ADR-046:93) stays open; no selection code changed. At the v3.62.0 pin
   the Stage 14 command lowers this binding from the admitted implementation-ir@2, where that root
   is consumer_owned (tests/test_composition_root_consumer_lifecycle.py), and so does birth-closure
   (operator ruling 2026-12-22, docs/adr/0014), whose refusal shape is frozen below;
3. a dependency closure never calls ``compile_node``;
4. a TEST-ONLY ``synthetic_*`` dependency binding drives the dependency path through lowering and
   the closure with no node stage;
5. a dependency that declares Gate actions (an inbound adapter or a transport contract) is refused.

The dependency product is the compiler's own committed ``product-topology.yaml`` (kind
``dependency``), read unmodified except in test 5, which adds a Gate adapter to a temporary copy.
"""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    TargetCapabilityInsufficient,
    UnresolvedReference,
)
from l9_semantic_compiler.passes import binding_selection
from l9_semantic_compiler.product import birth_closure as bc
from l9_semantic_compiler.product import compiler as product_compiler

sys.path.insert(0, str(Path(__file__).parent))
import test_birth_closure as tbc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "semantics.lock.yaml"
ADMITTED_REVISION = "d00784301547a2e3fd97ff2fbb36b22093d7deff"
NODE_BINDING = "l9.binding/python-gate-node@1"
SYNTHETIC = (
    ROOT
    / "tests/fixtures/synthetic_dependency_catalog/synthetic_dependency_binding.yaml"
)
SYNTHETIC_ID = "l9.binding/synthetic-python-dependency@1"

# Captured at the stack base 085a58c (G1-C on G10 on T2; before this change) by building the
# existing node fixture twice in different temporary directories; both runs were identical.
BASE_NODE_SELECTION = {
    "binding": NODE_BINDING,
    "candidates": [NODE_BINDING],
    "catalog_revision": ADMITTED_REVISION,
    "product_kind": "node",
    "selection": "unique_applicable_catalog_entry",
}
# Release 0.19.0 version restamp: the closure, conformance IR, fixture IR, case file, requirements
# and manifest embed compiler_version, so these pins moved from their 0.18.0 values. Proof: with
# only SemanticCompiler.version set back to 0.18.0, this closure reproduces every 0.18.0 pin
# (docs/release/v0.19.0/NODE-IDENTITY.md). Values are tool output, not typed.
# W2-3 (scu-2026-12) re-pin: repository_structure_realized now reads false on this specimen, so
# the product manifest's only changed fields are that gate (true -> false) and its unresolved
# entry. Every pin moved here is a digest bound to that manifest: closure.json,
# conformance-ir.json, fixture-ir.json, suite/l9_conformance_cases.json and BASE_NODE_MANIFEST.
# The requirements and the other suite files are unchanged. Previous values (origin/main
# 9ce57a2), in that order: 6a5db6b94908564dba3945605b381a0943dac3e638e6062909ec46a50ca2e7f9,
# b407537518f1a15ed468e265d0e04fa491a362385cced90e7b78090f7a964b3d,
# ebb90aaf4caba8477ac59bb4db2efd13fa3b3ac0fb9a54133a2e388dd5f90350,
# 7c89f037fd5f489e962cf3828b30ac301d0256b98fe8b1f72ea8c8cdacd6b4c7,
# sha256:a8c0e81027037c6b3f420c9e5f8a4600e76e2037b53bc665ee97fbd333073880.
# SCE-REL AUTHORITY-REPIN: the pin moved 95015fcb -> 575ed15e; only the authority-revision
# fields and digests derived from them differ (field-diff proof: docs/evidence/sce-rel/AUTHORITY-REPIN.md).
# SCE-REL MR14 (A): then version 0.19.0 -> 0.20.0, version-only (same evidence file).
# SCE-REPIN: the pin moved 575ed15e -> 88f6f96c; revision fields and derived digests only. Previous
# values, same order: a4fe4ae4…, 37036fd5…, 693d8ba0…, 5ebe785e…, sha256:1defd694…
# (field-diff proof: docs/evidence/state-first/SCE-REPIN.md).
# SCE-G8-NODE-LINT re-pin, on top of SCE-REPIN: the generated node modules are now emitted in the
# Core Ruff layout, so their bytes, and therefore the node artifact manifest's digest, moved. Only
# closure.json and BASE_NODE_MANIFEST change, and closure.json differs only in fields derived from
# that manifest digest: artifact_manifest_digest, the node receipt's output digest, and
# receipt_digest and receipt_identity. Every other closure file and the requirements are unchanged.
# Proof: the closure built before and after this change, diffed field by field
# (docs/campaigns/state-first/SCE-G8-NODE-LINT.md). Previous values, in that order:
# 22132607c1c069c1c2424e07791fb7aca4abc30aa78168f8cc0cfb143252ed2b,
# sha256:4b4c7819d7c5bc1485d93cdb659077bbe9375b184138f771fce36e44f04a9543.
# R1 v0.21.0 (B17, CNV-16) restamp, on top of SCE-G8-NODE-LINT: version 0.20.0 -> 0.21.0. Every
# file that embeds compiler_version moved; conftest.py, the eval module and the suite test are
# unchanged. Proof: the same tree with only the version set back to 0.20.0 reproduces every
# SCE-G8-NODE-LINT value (docs/release/v0.21.0/VERSION-RESTAMP.md). Previous values: closure.json
# a928672c…, conformance-ir.json f88dcdf1…, fixture-ir.json e7cbfd00…, cases 8a3d453e…,
# requirements 02fd356a…, BASE_NODE_MANIFEST sha256:0cf82f92….
# v0.22.0 (B17) restamp: version 0.21.0 -> 0.22.0, version-only (docs/release/v0.22.0/VERSION-RESTAMP.md). Previous values: closure.json 6b683661…, conformance-ir.json f57f7907…, fixture-ir.json a02c62a9…, cases 66fab49b…, requirements 97d9c3f7…, BASE_NODE_MANIFEST sha256:72abe23b….
# SCE-10 run-subject re-pin, on top of v0.22.0: the Gate pytest/v2 conftest now also writes an
# optional run record naming the driver-reported subject. Only suite/conftest.py and the one
# closure.json field holding its digest move; every other file, the requirements and
# BASE_NODE_MANIFEST are unchanged. Proof: the closure built at 233f893 and with this change, diffed
# field by field (docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-10-RUN-SUBJECT.md). Previous
# values: closure.json 352e05c0…, suite/conftest.py de605ed4….
# v0.22.1 restamp: version 0.22.0 -> 0.22.1, version-only (docs/release/v0.22.1/VERSION-RESTAMP.md). Previous values: closure.json fc2aaa2d…, conformance-ir.json 69c66534…, fixture-ir.json 832556ee…, cases 09434268…, requirements 34ef29c8…, BASE_NODE_MANIFEST sha256:a8c82f76…. The suite files are unchanged.
# v0.23.0 restamp: version 0.22.1 -> 0.23.0, version-only (docs/release/v0.23.0/VERSION-RESTAMP.md). Previous values: closure.json cd353330…, conformance-ir.json 1f599e7e…, fixture-ir.json da6f91b1…, cases 6549b0d0…, requirements fc0940ce…, BASE_NODE_MANIFEST sha256:02a8fdd0…. The other suite files are unchanged.
# v3.62.0 pin (docs/adr/0012): the pin moved 88f6f96c -> 218057b0. The product manifest differs
# only in its authority-revision fields and the digests derived from them; the ImplementationIR also
# names the renamed transport technology (gate-sdk -> gate-sdk-transport), so the node artifact
# manifest moves with it. closure.json, conformance-ir.json, fixture-ir.json, the case file and
# BASE_NODE_MANIFEST move; the requirements and the other suite files are unchanged (field-diff
# proof: docs/evidence/authority-pin-v3.62.0/PIN-MOVE.md). Previous values: closure.json 3a6019db…,
# conformance-ir.json 5db6b12a…, fixture-ir.json bd51f4e4…, cases 2b991905…,
# BASE_NODE_MANIFEST sha256:da33c9f7….
# Repo.mk mypy roots (docs/adr/0014): the emitted repo-check leaf ran mypy with no path, which exits
# 2 under Core's stamped mypy.ini; it now names the declared source and test roots that hold Python.
# One line of the node's Repo.mk changes, so its digest in the artifact manifest, that manifest's
# digest and closure.json's artifact_manifest_digest move; nothing else does (proof: the closure
# built at 877e375 and with this change, diffed file by file). Previous values: closure.json
# bbc97d93…, BASE_NODE_MANIFEST sha256:b66c926c….
# Repo.mk again (audit of PR #232, docs/adr/0014 decision 8): repo-setup also installs the product's
# declared dev requirements, which repo-check needs, and the mypy roots follow ``--``. Only these two
# recipes and the leaf's help text change; the closure's other files are byte-identical (same proof).
# Previous values: closure.json cf49f0b6…, BASE_NODE_MANIFEST sha256:762f346c….
# v0.24.0 restamp: version 0.23.0 -> 0.24.0, version-only (docs/release/v0.24.0/VERSION-RESTAMP.md). Previous values: closure.json b90e0b54…, conformance-ir.json 7f50f159…, fixture-ir.json 6c3a536b…, cases 8725d807…, requirements f6e26dab…, BASE_NODE_MANIFEST sha256:313ea984…. The other suite files are unchanged.
# v3.63.0 pin (docs/adr/0021): the pin moved 218057b0 -> 1a98aa83. Only the authority revision, the digest of
# the re-vendored binding catalog and the digests derived from them differ; the requirements and the other
# suite files are unchanged (field-diff proof: docs/evidence/authority-pin-v3.63.0/PIN-MOVE.md). Previous values:
# closure.json c590fd74…, conformance-ir.json b2eee2fe…, fixture-ir.json b58d759a…,
# cases 66c76c84…, BASE_NODE_MANIFEST sha256:7a18c13d….
# v3.64.0 pin (docs/adr/0022): 1a98aa83 -> bd9cf664; the same fields differ and nothing else (field-diff
# proof: docs/evidence/authority-pin-v3.64.0/PIN-MOVE.md). Previous values: closure.json 991da971…,
# conformance-ir.json e2f857b8…, fixture-ir.json 62aef240…, cases 573e82fb…, BASE_NODE_MANIFEST
# sha256:9c430fa6….
# v0.25.0 restamp: version 0.24.0 -> 0.25.0, version-only (docs/release/v0.25.0/VERSION-RESTAMP.md). Previous values: closure.json 601e87f6…, conformance-ir.json 76563760…, fixture-ir.json 405c6db4…, suite/l9_conformance_cases.json ef657e11…, requirements 9189cf8f…, BASE_NODE_MANIFEST sha256:0687ac25….
# v3.66.0 pin (docs/adr/0026): bd9cf664 -> 6f4ab2cf; the same fields differ and nothing else (field-diff
# proof: docs/evidence/authority-pin-v3.66.0/PIN-MOVE.md). Previous values: closure.json 103596d2…,
# conformance-ir.json 213bf795…, fixture-ir.json eeca8347…, cases 2d0afdaa…, BASE_NODE_MANIFEST
# sha256:c0d4408c….
# v3.67.0 pin (docs/adr/0028): 6f4ab2cf -> 4926bd02; the same fields (field-diff proof:
# docs/evidence/authority-pin-v3.67.0/PIN-MOVE.md). Previous values: closure.json 247b7c48…,
# conformance-ir.json 53b746c7…, fixture-ir.json 661b881a…, cases ff521871…, BASE_NODE_MANIFEST
# sha256:e6540dff….
# v3.67.1 pin (docs/adr/0033): 4926bd02 -> d0078430; the same fields (field-diff proof:
# docs/evidence/authority-pin-v3.67.1/PIN-MOVE.md). Previous values: closure.json 14cec31c…,
# conformance-ir.json 69929a7d…, fixture-ir.json ae710828…, cases 894d3348…, BASE_NODE_MANIFEST
# sha256:93f5e5e7….
# v0.26.0 restamp: version 0.25.0 -> 0.26.0, version-only
# (docs/release/v0.26.0/VERSION-RESTAMP.md). Previous values: closure.json 77b83322…,
# conformance-ir.json 92674489…, fixture-ir.json 820977ed…, cases 6528d8c2…,
# requirements 2e94acde…, BASE_NODE_MANIFEST sha256:d18132f5….
# NODE-C2B (docs/adr/0039, addendum 7): the node carries py.typed. Compared field by field, the manifest gains
# that one entry and the new digest of pyproject.toml, and closure.json the new digest of the manifest; every other
# file is byte for byte the same. Previous values: closure.json a405f0ee…, BASE_NODE_MANIFEST sha256:88fdc80c….
BASE_NODE_CLOSURE_FILES = {
    "closure.json": (
        "c8ca50ee8f8b4e03b350d87162edfc84628de0565dccd9af07b5257cd62b21ad"
    ),
    "conformance-ir.json": (
        "a3e0133b7236984deb4d1312c1ce513eb4ec3337f942e0da9121d3f775687504"
    ),
    "fixture-ir.json": (
        "2611f84f90e0a7504cf11461f64e900fec897464f70d5389916cc96121ce1f3c"
    ),
    "suite/conftest.py": (
        "0ad9b58e216f9972b43fe27219bf39f795a105f70175c8f6a299f84266428544"
    ),
    "suite/l9_conformance_cases.json": (
        "affaf68ce1940c9b32f7a5e77b8134a579480700a9328c713c73e31bda13e338"
    ),
    "suite/l9_conformance_eval.py": (
        "004baaf7e72427fecf351770f59eb34310f83a918a0b573c7a5adebdf82f819f"
    ),
    "suite/test_l9_conformance.py": (
        "ad645da60715cee739865172f86b7486258f6cc241b27bb1431057df3d1639e1"
    ),
}
BASE_NODE_REQUIREMENTS = (
    "d08e566ce47c6f19993b7f8a033a13435fdf49e25456ba2eb198c80122b3d72f"
)
BASE_NODE_MANIFEST = (
    "sha256:96f40a067b345e0adb181eb8123f5ba13ec6482e3ec8d3100a768e6b9ee225e0"
)


def _admitted() -> Any:
    return product_compiler.implementation_authority(LOCK)


def _synthetic_entry() -> dict[str, Any]:
    return yaml.safe_load(SYNTHETIC.read_text("utf-8"))


def _with_synthetic(authority: Any) -> Any:
    catalog = copy.deepcopy(dict(authority.binding_catalog))
    catalog["bindings"] = [*catalog["bindings"], _synthetic_entry()]
    return replace(authority, binding_catalog=catalog)


@pytest.fixture
def synthetic_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    """The admitted authority plus the test-only synthetic dependency binding, in memory only."""
    real = product_compiler.implementation_authority
    monkeypatch.setattr(
        product_compiler,
        "implementation_authority",
        # Same signature as the real one: birth-closure names the target binding (docs/adr/0014).
        lambda lock, **kwargs: _with_synthetic(real(lock, **kwargs)),
    )


@pytest.fixture
def node_stage_forbidden(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def _forbidden(*_a: Any, **_k: Any) -> Any:
        calls.append("compile_node")
        raise AssertionError("compile_node must not run for a non-node product")

    monkeypatch.setattr(bc, "compile_node", _forbidden)
    return calls


def _dependency(**overrides: Any) -> dict[str, Any]:
    args = {
        "topology_path": ROOT / "product-topology.yaml",
        "repository_path": ROOT / "repository-spec.yaml",
        "workflow_path": ROOT / "workflow-spec.yaml",
        "authority_lock_path": LOCK,
        "source_revision": "6fa635d",
    }
    args.update(overrides)
    return args


def _refusal(exc: pytest.ExceptionInfo[bc.BirthClosureRefused]) -> list[dict[str, str]]:
    return exc.value.diagnostics["refusals"]


# --- 1. node: byte-identical to before -----------------------------------------------------


def test_1_node_selection_is_unchanged() -> None:
    assert (
        binding_selection.select_target_binding(_admitted(), "node")
        == BASE_NODE_SELECTION
    )


def test_1_node_selection_still_reads_the_binding_not_a_constant() -> None:
    entry = _admitted().binding(NODE_BINDING)
    assert entry["target"] == {
        "technology": "python",
        "transport_technology": "gate-sdk-transport",
        "semantic_profile": "gate_node_shell",
    }
    assert not hasattr(binding_selection, "TARGET_TECHNOLOGY")
    assert not hasattr(binding_selection, "TARGET_TRANSPORT")


def test_1_node_closure_is_byte_identical_to_before(tmp_path: Path) -> None:
    closure = bc.compile_birth_closure(
        source_revision=tbc.REVISION, **tbc._state(tmp_path)
    )
    files = {k: hashlib.sha256(v).hexdigest() for k, v in sorted(closure.files.items())}
    assert files == BASE_NODE_CLOSURE_FILES
    requirements = json.dumps(closure.requirements, sort_keys=True).encode()
    assert hashlib.sha256(requirements).hexdigest() == BASE_NODE_REQUIREMENTS
    assert closure.node.receipt["output"]["digest"] == BASE_NODE_MANIFEST


# --- 2. dependency against the admitted catalog: the typed refusal -------------------------


ADMITTED_DEPENDENCY_BINDING = "l9.binding/python-dependency-package@1"


def test_2_dependency_selects_the_admitted_dependency_binding() -> None:
    # SCE-REPIN re-baseline: at 575ed15e this was a typed UNRESOLVED_REFERENCE pending #305; the
    # admitted catalog at 88f6f96c carries exactly one dependency binding, selected uniquely.
    assert binding_selection.select_target_binding(_admitted(), "dependency") == {
        "binding": ADMITTED_DEPENDENCY_BINDING,
        "selection": "unique_applicable_catalog_entry",
        "product_kind": "dependency",
        "catalog_revision": ADMITTED_REVISION,
        "candidates": [ADMITTED_DEPENDENCY_BINDING],
    }


def test_2_a_catalog_older_than_the_dependency_binding_names_its_admission() -> None:
    # The 575ed15e catalog (v3.48.0) predates the binding. The refusal used to say the binding was
    # "pending admission at #305"; v3.55.0 (ADR-046) admitted it at 88f6f96c, so it now says that.
    old = yaml.safe_load(
        (ROOT / "authority/replay/575ed15e/binding_catalog.yaml").read_text("utf-8")
    )
    authority = replace(
        _admitted(),
        binding_catalog=old,
        revision="575ed15e534530ae9f94af3b50fbdd37a12535dc",
    )
    with pytest.raises(UnresolvedReference) as refused:
        binding_selection.select_target_binding(authority, "dependency")
    assert refused.value.diagnostics["admitted_since"] == {
        "binding_ref": ADMITTED_DEPENDENCY_BINDING,
        "revision": "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
        "release": "v3.55.0",
    }
    assert "pending" not in str(refused.value)
    assert "pending_admission" not in refused.value.diagnostics
    # A kind no revision admits a binding for names no admission.
    with pytest.raises(UnresolvedReference) as other:
        binding_selection.select_target_binding(_admitted(), "sdk")
    assert "admitted_since" not in other.value.diagnostics


def test_2_dependency_never_falls_back_to_a_node_binding() -> None:
    applicable = binding_selection.applicable_bindings(_admitted(), "dependency")
    assert [b["id"] for b in applicable] == [ADMITTED_DEPENDENCY_BINDING]
    (entry,) = applicable
    assert entry["applies_to"] == {"product_kind": "dependency"}
    assert entry["target"] == {
        "technology": "python",
        "semantic_profile": "dependency_package",
    }
    assert NODE_BINDING not in [b["id"] for b in applicable]


def test_2_dependency_closure_refuses_at_the_binding_stage(
    node_stage_forbidden: list[str],
) -> None:
    # Binding stage: the node binding named for a dependency is TARGET_CAPABILITY_INSUFFICIENT
    # naming the admitted dependency binding, before any other stage runs (SCE-REPIN re-baseline;
    # at 575ed15e it was UNRESOLVED_REFERENCE pending #305).
    with pytest.raises(TargetCapabilityInsufficient) as caught:
        bc.compile_birth_closure(target_binding=NODE_BINDING, **_dependency())
    assert (
        caught.value.typed_ref
        == "l9.semantic-compiler.error/TARGET_CAPABILITY_INSUFFICIENT"
    )
    assert caught.value.diagnostics == {
        "field": "--target-binding",
        "product_kind": "dependency",
        "binding_ref": NODE_BINDING,
        "revision": ADMITTED_REVISION,
        "binding_product_kind": "node",
    }
    assert str(caught.value) == (
        f"{NODE_BINDING} applies to product kind 'node', not 'dependency'; "
        f"applicable: {ADMITTED_DEPENDENCY_BINDING}"
    )
    assert node_stage_forbidden == []


# --- 3. a dependency closure never calls compile_node ---------------------------------------


@pytest.mark.usefixtures("synthetic_catalog")
def test_3_dependency_closure_never_calls_compile_node(
    node_stage_forbidden: list[str],
) -> None:
    with pytest.raises(bc.BirthClosureRefused) as caught:
        bc.compile_birth_closure(target_binding=SYNTHETIC_ID, **_dependency())
    assert node_stage_forbidden == []
    assert not [r for r in _refusal(caught) if r["stage"] in ("node", "binding")]


# --- 4. the synthetic dependency binding drives lowering and the closure, no node stage ------


@pytest.mark.usefixtures("synthetic_catalog")
def test_4_synthetic_dependency_selection_takes_technology_from_the_binding() -> None:
    # SCE-REPIN re-baseline: the admitted catalog now carries python-dependency-package@1, so with
    # the synthetic binding added two bindings apply and an omitted binding is ambiguous; the
    # explicit synthetic binding is still honoured (check_target_binding) and drives lowering
    # (test_4_synthetic_dependency_drives_lowering_…).
    authority = product_compiler.implementation_authority(LOCK)
    assert [
        b["id"] for b in binding_selection.applicable_bindings(authority, "dependency")
    ] == [ADMITTED_DEPENDENCY_BINDING, SYNTHETIC_ID]
    with pytest.raises(AmbiguousSemantics) as caught:
        binding_selection.select_target_binding(authority, "dependency")
    assert caught.value.typed_ref == "l9.semantic-compiler.error/AMBIGUOUS_SEMANTICS"
    assert caught.value.diagnostics == {
        "field": "--target-binding",
        "product_kind": "dependency",
        "candidates": [ADMITTED_DEPENDENCY_BINDING, SYNTHETIC_ID],
        "revision": ADMITTED_REVISION,
    }
    bc.check_target_binding(LOCK, "dependency", SYNTHETIC_ID)
    assert authority.binding(SYNTHETIC_ID)["target"]["technology"] == "python"
    assert (
        binding_selection.select_target_binding(authority, "node")
        == BASE_NODE_SELECTION
    )


@pytest.mark.usefixtures("synthetic_catalog")
def test_4_synthetic_dependency_drives_lowering_and_the_closure_without_a_node_stage(
    monkeypatch: pytest.MonkeyPatch, node_stage_forbidden: list[str]
) -> None:
    lowered: list[str] = []
    real = bc.compile_implementation

    def _spy(*args: Any, **kwargs: Any) -> Any:
        implementation = real(*args, **kwargs)
        lowered.append(implementation.implementation_ir["target"]["binding_ref"])
        assert implementation.implementation_ir["target"] == {
            "binding_ref": SYNTHETIC_ID,
            "technology": "python",
        }
        return implementation

    monkeypatch.setattr(bc, "compile_implementation", _spy)
    with pytest.raises(bc.BirthClosureRefused) as caught:
        bc.compile_birth_closure(target_binding=SYNTHETIC_ID, **_dependency())
    refusals = _refusal(caught)
    assert lowered == [SYNTHETIC_ID]
    assert node_stage_forbidden == []
    stages = {r["stage"] for r in refusals}
    # The compiler's own topology declares no conformance driver and its compile port has no bound
    # implementation: genuine product facts, refused, never omitted, never a node-stage refusal.
    assert "node" not in stages and "binding" not in stages
    assert "implementation" in stages
    assert "driver" in stages
    assert all(
        "gate" not in r["detail"].lower()
        for r in refusals
        if r["stage"] == "implementation"
    )


@pytest.mark.usefixtures("synthetic_catalog")
def test_4_a_dependency_closure_emits_no_node_artifact_or_constellation_identity(
    monkeypatch: pytest.MonkeyPatch, node_stage_forbidden: list[str], tmp_path: Path
) -> None:
    # Strict birth-ready is a node claim (verify_birth_ready reads node evidence): refused, not run.
    monkeypatch.setattr(
        bc, "verify_birth_ready", lambda *a, **k: pytest.fail("verify_birth_ready ran")
    )
    with pytest.raises(bc.BirthClosureRefused) as caught:
        bc.compile_birth_closure(
            target_binding=SYNTHETIC_ID, strict=True, **_dependency()
        )
    refusals = _refusal(caught)
    ready = [r for r in refusals if r["stage"] == "birth_ready"]
    assert ready and ready[0]["code"] == "birth_ready_not_defined_for_product_kind"
    text = json.dumps(refusals)
    assert "gate-registration" not in text and "constellation" not in text
    assert node_stage_forbidden == []


def test_the_synthetic_fixture_is_never_reachable_from_src() -> None:
    sources = "\n".join(p.read_text("utf-8") for p in (ROOT / "src").rglob("*.py"))
    assert "synthetic_dependency" not in sources
    assert SYNTHETIC_ID not in sources
    assert "#305" in SYNTHETIC.read_text("utf-8")


# --- 5. a dependency that declares Gate actions is refused ----------------------------------


def _gate_exposed_dependency(tmp_path: Path, how: str) -> Path:
    topology = yaml.safe_load((ROOT / "product-topology.yaml").read_text("utf-8"))
    if how == "inbound_adapter":
        topology.setdefault("adapters", {})["inbound"] = [
            {
                "adapter_ref": "urn:l9:test:adapter:GateSDK:1.0",
                "realizes_port": topology["ports"]["inbound"][0]["port_ref"],
                "implementation_ref": "src/l9_semantic_compiler/cli.py::main",
            }
        ]
    else:
        topology.setdefault("communication", {})["transport_contract_refs"] = [
            "urn:l9:test:contract:GateTransport:1.0"
        ]
    path = tmp_path / "product-topology.yaml"
    path.write_text(yaml.safe_dump(topology, sort_keys=False), "utf-8")
    for name in ("repository-spec.yaml", "workflow-spec.yaml"):
        shutil.copy(ROOT / name, tmp_path / name)
    return path


@pytest.mark.parametrize("how", ["inbound_adapter", "transport_contract"])
@pytest.mark.usefixtures("synthetic_catalog")
def test_5_a_dependency_that_declares_gate_actions_is_refused(
    tmp_path: Path, how: str, node_stage_forbidden: list[str]
) -> None:
    topology = _gate_exposed_dependency(tmp_path, how)
    with pytest.raises(bc.BirthClosureRefused) as caught:
        bc.compile_birth_closure(
            target_binding=SYNTHETIC_ID, **_dependency(topology_path=topology)
        )
    kind = [r for r in _refusal(caught) if r["stage"] == "kind"]
    assert kind and kind[0]["code"] == "dependency_declares_gate_actions"
    assert node_stage_forbidden == []


def test_5_the_compilers_own_dependency_declares_no_gate_actions() -> None:
    topology = yaml.safe_load((ROOT / "product-topology.yaml").read_text("utf-8"))
    assert bc.gate_exposure(topology) == []


@pytest.mark.usefixtures("synthetic_catalog")
def test_2_a_node_binding_supplied_for_a_dependency_is_refused_not_used(
    node_stage_forbidden: list[str],
) -> None:
    with pytest.raises(TargetCapabilityInsufficient) as caught:
        bc.compile_birth_closure(target_binding=NODE_BINDING, **_dependency())
    diagnostics = caught.value.diagnostics
    assert diagnostics["field"] == "--target-binding"
    assert diagnostics["product_kind"] == "dependency"
    assert diagnostics["binding_product_kind"] == "node"
    assert SYNTHETIC_ID in str(caught.value)
    assert node_stage_forbidden == []


@pytest.mark.usefixtures("synthetic_catalog")
def test_2_a_dependency_binding_supplied_for_a_node_is_refused_not_used(
    tmp_path: Path, node_stage_forbidden: list[str]
) -> None:
    with pytest.raises(TargetCapabilityInsufficient) as caught:
        bc.compile_birth_closure(
            source_revision=tbc.REVISION,
            **{**tbc._state(tmp_path), "target_binding": SYNTHETIC_ID},
        )
    diagnostics = caught.value.diagnostics
    assert diagnostics["field"] == "--target-binding"
    assert diagnostics["product_kind"] == "node"
    assert diagnostics["binding_product_kind"] == "dependency"
    assert node_stage_forbidden == []


def test_2_an_explicit_binding_is_honoured_when_several_apply_to_the_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review #107: two applicable bindings make an omitted binding ambiguous, never an explicit one."""
    second = {**_synthetic_entry(), "id": "l9.binding/synthetic-python-dependency-b@1"}
    real = product_compiler.implementation_authority

    def _two(lock: Any) -> Any:
        authority = _with_synthetic(real(lock))
        catalog = copy.deepcopy(dict(authority.binding_catalog))
        catalog["bindings"] = [*catalog["bindings"], second]
        return replace(authority, binding_catalog=catalog)

    monkeypatch.setattr(product_compiler, "implementation_authority", _two)
    bc.check_target_binding(LOCK, "dependency", SYNTHETIC_ID)
    with pytest.raises(AmbiguousSemantics):
        binding_selection.select_target_binding(_two(LOCK), "dependency")


# --- interface freeze (CTO DIRECTIVE DEP-C): the factory peer keys on this refusal shape --------


def test_cli_dependency_refusal_shape_is_frozen(tmp_path: Path) -> None:
    """``birth-closure`` with ``--target-binding`` omitted on the compiler's own dependency.

    Pinned for the l9-repo-template peer. At 575ed15e binding resolution refused (exit 2,
    UNRESOLVED_REFERENCE pending #305). SCE-REPIN re-baseline (CTO ANSWER B12 Q1): at 88f6f96c the
    admitted python-dependency-package@1 is selected, so the refusal moves past binding resolution
    to the conformance closure: exit 2, UNSATISFIED_PRECONDITION, with exactly these per-stage
    refusals.

    OPERATOR RULING 2026-12-22 (campaign COG-SEMANTIC-REBIRTH-01, explicit yes; docs/adr/0014):
    birth-closure lowers a dependency from ``l9.implementation-ir/v2``, where the composition root is
    ``consumer_owned``. The ruling covers exactly one change of this shape: the refusal
    ``(implementation, implementation_not_realizable,
    l9.binding/python-dependency-package@1#composition_root)`` is gone, and none is added. Every
    other line, the driver and harness-surface refusals included, stays frozen.
    """
    args = _dependency()
    argv = tbc._cli_args(args, tmp_path / "out")
    at = argv.index("--target-binding")
    del argv[at : at + 2]
    result = tbc._cli(*argv, "--source-revision", "6fa635d")
    assert result.returncode == 2, result.stderr
    report = yaml.safe_load(result.stdout)
    blocker = "a realization blocker leaves the product unrealized under its binding"
    assert report == {
        "status": "refused",
        "typed_failure": "l9.semantic-compiler.error/UNSATISFIED_PRECONDITION",
        "message": "the product requires a conformance closure that cannot be built",
        "diagnostics": {
            "product_ref": "l9.semantic-compiler",
            "requirement_basis": "product-topology: conformance.final_conformance_required",
            "refusals": [
                {
                    "code": "conformance_driver_not_declared",
                    "detail": (
                        "the rendered suite cannot run without the product's driver factory "
                        "(module:factory under a declared conformance harness root)"
                    ),
                    "field": "repository_structure.conformance_driver",
                    "stage": "driver",
                },
                {
                    "code": "product_file_ref_unresolved",
                    "detail": "not declared",
                    "field": "harness_surface",
                    "stage": "product_files",
                },
                {
                    "code": "implementation_not_realizable",
                    "detail": blocker,
                    "field": "l9.semantic-compiler.port/semantic-compilation",
                    "stage": "implementation",
                },
                {
                    "code": "implementation_not_realizable",
                    "detail": blocker,
                    "field": "semantic.compile",
                    "stage": "implementation",
                },
            ],
        },
    }
    assert "required_target" not in json.dumps(report)


def _tree(directory: Path) -> dict[str, bytes]:
    return {
        p.relative_to(directory).as_posix(): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file()
    }


def test_cli_explicit_node_binding_is_byte_identical_to_the_omitted_flag(
    tmp_path: Path,
) -> None:
    """The factory peer passes --target-binding for node and omits it otherwise; both agree."""
    args = tbc._state(tmp_path / "state")
    out = tmp_path / "out"
    explicit = tbc._cli(*tbc._cli_args(args, out), "--source-revision", tbc.REVISION)
    assert explicit.returncode == 0, explicit.stdout + explicit.stderr
    explicit_tree = _tree(out)
    argv = tbc._cli_args(args, out)
    at = argv.index("--target-binding")
    del argv[at : at + 2]
    omitted = tbc._cli(*argv, "--source-revision", tbc.REVISION)
    assert omitted.returncode == 0, omitted.stdout + omitted.stderr
    assert omitted.stdout == explicit.stdout
    assert _tree(out) == explicit_tree
    assert explicit_tree


def test_cli_explicit_node_binding_for_a_dependency_is_a_typed_refusal(
    tmp_path: Path,
) -> None:
    """The node binding named for a dependency is never used.

    At 575ed15e the kind had no binding, so the binding stage refused with UNRESOLVED_REFERENCE.
    SCE-REPIN re-baseline: the admitted catalog at 88f6f96c carries python-dependency-package@1,
    so the explicit node binding is TARGET_CAPABILITY_INSUFFICIENT naming it, as the API-level
    synthetic tests above already proved for an admitted dependency binding.
    """
    argv = tbc._cli_args(_dependency(), tmp_path / "out")
    assert NODE_BINDING in argv
    result = tbc._cli(*argv, "--source-revision", "6fa635d")
    assert result.returncode == 2, result.stderr
    report = yaml.safe_load(result.stdout)
    assert report == {
        "status": "refused",
        "typed_failure": "l9.semantic-compiler.error/TARGET_CAPABILITY_INSUFFICIENT",
        "message": (
            f"{NODE_BINDING} applies to product kind 'node', not 'dependency'; "
            f"applicable: {ADMITTED_DEPENDENCY_BINDING}"
        ),
        "diagnostics": {
            "field": "--target-binding",
            "product_kind": "dependency",
            "binding_ref": NODE_BINDING,
            "revision": ADMITTED_REVISION,
            "binding_product_kind": "node",
        },
    }


def test_cli_why_a_blocker_is_one_is_said_beside_the_frozen_refusal(
    tmp_path: Path,
) -> None:
    """The reason of each blocker is on standard error, what to correct first; the refusal keeps its text."""
    argv = tbc._cli_args(_dependency(), tmp_path / "out")
    at = argv.index("--target-binding")
    del argv[at : at + 2]
    result = tbc._cli(*argv, "--source-revision", "6fa635d")
    said = result.stderr.splitlines()
    assert [line.split(": ")[0] for line in said] == [
        "l9.semantic-compiler.port/semantic-compilation",
        "semantic.compile",
    ]
    assert "implementation_ref" in said[0]
    refusals = yaml.safe_load(result.stdout)["diagnostics"]["refusals"]
    assert not any(line.split(": ", 1)[1] in str(refusals) for line in said)
