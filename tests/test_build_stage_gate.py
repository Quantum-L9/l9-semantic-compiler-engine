"""Building is not admitting -- and building is not trusting incomplete evidence.

A ProductManifest is ``resolved`` only when every gate passes and no material unknown remains.
That is the admission rule and it does not move. A build is a narrower question: can the artifact
be produced, and will it then say what it does not claim? A material unknown whose own ``blocks``
names only stages after the build therefore no longer refuses ``implementation-build`` or
``node-build``.

The gate may set aside exactly one failed gate -- ``unresolved_hard_semantic_gaps_empty`` -- and
only when stage-classified records completely explain every ``unresolved`` entry. Everything the
records do not explain stays a hard gap: a missing authority revision, a string-form unknown with
no stage evidence, a malformed or unrecognized classification, a contradiction between records,
gate and ``resolved``. Each of those refuses here, first on a hand-built manifest and then through
the real compiler.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import synthetic_behavior_node as sbn
import test_birth_closure as tbc
import test_dependency_realization_seam as seam
import yaml
from test_birth_ready import STATE_RUNTIME, _catalog, _declared

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import (
    StructuralValidationFailed,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.birth_ready import verify_birth_ready
from l9_semantic_compiler.passes.implementation import (
    BUILD_STAGES,
    RECOGNIZED_STAGES,
    UNKNOWNS_GATE,
    manifest_gate_failures,
)
from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_node,
    compile_product,
    write_product_build,
)

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"
LATER = {
    "id": "CTR_FINAL_CONFORMANCE",
    "subject": "conformance.profile_refs",
    "status": "owner-admitted profiles not yet bound",
    "blocks": ["final_conformance", "product_admission"],
}
BUILD_BLOCKER = {
    "id": "CTR_IMPLEMENTATION_BINDINGS",
    "subject": "ports_and_adapters_implementation_refs",
    "status": "bound-adapter factories not yet implemented",
    "blocks": ["implementation_build", "node_build"],
}
AUTHORITY_GAP = "authority-lock: authority.effective_revision"
GATE = {
    "product_kind_resolved": True,
    "repository_structure_realized": True,
    UNKNOWNS_GATE: False,
}


# ─────────────────────────────────────────────────────────────────────────────
# The predicate, on hand-built manifests shaped exactly as compile_product emits them
# ─────────────────────────────────────────────────────────────────────────────


def _record(item, source="product-topology"):
    record = {"source": source, "entry": f"{source}: {item}"}
    if isinstance(item, dict):
        record["id"] = item.get("id")
        record.update(
            {
                k: copy.deepcopy(item[k])
                for k in ("subject", "status", "blocks")
                if k in item
            }
        )
    else:
        record["id"] = None
    return record


def _manifest(*items, extra_unresolved=(), gate=None, records=None):
    built = [_record(item) for item in items] if records is None else records
    unresolved = [_record(item)["entry"] for item in items] + list(extra_unresolved)
    return {
        "resolved_manifest_gate": dict(GATE if gate is None else gate),
        "unresolved": unresolved + [f"resolved_manifest_gate:{UNKNOWNS_GATE}"],
        "unresolved_unknowns": built,
    }


def test_a_later_stage_unknown_permits_the_build():
    assert manifest_gate_failures(_manifest(LATER), resolved=False) == []


def test_an_explicit_node_build_blocker_refuses_and_names_itself():
    assert manifest_gate_failures(_manifest(LATER, BUILD_BLOCKER), resolved=False) == [
        "unknown_blocks_stage:CTR_IMPLEMENTATION_BINDINGS"
    ]


def test_a_missing_authority_revision_refuses_even_beside_a_valid_staged_unknown():
    """P1: the only failed gate was set aside while the authority revision was unbound."""
    alone = manifest_gate_failures(
        _manifest(extra_unresolved=[AUTHORITY_GAP]), resolved=False
    )
    assert f"unresolved_unaccounted:{AUTHORITY_GAP}" in alone
    assert UNKNOWNS_GATE in alone
    beside = _manifest(LATER, extra_unresolved=[AUTHORITY_GAP])
    assert manifest_gate_failures(beside, resolved=False) == [
        f"unresolved_unaccounted:{AUTHORITY_GAP}"
    ]


def test_a_string_form_unknown_without_stage_evidence_refuses():
    """P1: a string unknown was recorded as ``blocks: []`` -- read as blocking nothing."""
    item = "content access is unverified"
    record = _record(item)
    assert "blocks" not in record
    assert manifest_gate_failures(_manifest(item), resolved=False) == [
        "unknown_unidentified:0"
    ]
    # Even an identified record cannot place an unknown that names no stage.
    named = dict(record, id="CTR_STRING")
    assert manifest_gate_failures(_manifest(item, records=[named]), resolved=False) == [
        "unknown_unclassified:CTR_STRING"
    ]


@pytest.mark.parametrize(
    ("blocks", "expected"),
    [
        (None, "unknown_unclassified:U"),
        ([], "unknown_unclassified:U"),
        ("node_build", "unknown_unclassified:U"),
        (
            ["final_conformance", "final_conformance"],
            "unknown_classification_malformed:U",
        ),
        (["final_conformance", ""], "unknown_classification_malformed:U"),
        (["final_conformance", 7], "unknown_classification_malformed:U"),
        (["node-build"], "unknown_stage_unrecognized:U:node-build"),
        (
            ["live_write_enablement"],
            "unknown_stage_unrecognized:U:live_write_enablement",
        ),
    ],
)
def test_a_malformed_or_unrecognized_classification_refuses(blocks, expected):
    item: dict = {"id": "U", "subject": "s", "status": "t"}
    if blocks is not None:
        item["blocks"] = blocks
    assert manifest_gate_failures(_manifest(item), resolved=False) == [expected]


@pytest.mark.parametrize(
    "entry",
    [
        AUTHORITY_GAP,
        "authority_lock:effective_revision",
        "product_kind_exception:product_kind_resolved",
        "resolved_manifest_gate:not_a_failing_gate",
        "workflow-spec: an entry no record explains",
    ],
)
def test_an_unaccounted_unresolved_entry_refuses(entry):
    assert manifest_gate_failures(
        _manifest(LATER, extra_unresolved=[entry]), resolved=False
    ) == [f"unresolved_unaccounted:{entry}"]


def test_contradictory_records_refuse():
    twin = dict(LATER, status="a different claim")
    assert "unknown_duplicate:CTR_FINAL_CONFORMANCE" in manifest_gate_failures(
        _manifest(LATER, twin), resolved=False
    )
    unbound = _manifest(LATER)
    unbound["unresolved_unknowns"][0]["entry"] = (
        "product-topology: a gap that is not listed"
    )
    failures = manifest_gate_failures(unbound, resolved=False)
    assert "unknown_record_unbound:CTR_FINAL_CONFORMANCE" in failures
    assert f"unresolved_unaccounted:{_record(LATER)['entry']}" in failures
    gate_says_none = _manifest(LATER, gate=dict(GATE, **{UNKNOWNS_GATE: True}))
    assert "unknown_records_contradict_gate" in manifest_gate_failures(
        gate_says_none, resolved=False
    )
    no_gate = _manifest(LATER, gate={"product_kind_resolved": True})
    assert f"{UNKNOWNS_GATE}_missing" in manifest_gate_failures(no_gate, resolved=False)
    assert "product_build_resolved_contradiction" in manifest_gate_failures(
        _manifest(LATER), resolved=True
    )
    malformed = dict(_manifest(LATER), unresolved_unknowns={"id": "x"})
    assert manifest_gate_failures(malformed, resolved=False) == [
        "unknown_records_malformed"
    ]
    assert "unknown_record_malformed:1" in manifest_gate_failures(
        _manifest(LATER, records=[_record(LATER), "x"]), resolved=False
    )


def test_a_resolved_product_keeps_its_manifest_shape(tmp_path):
    """No material unknown, no new field: every existing manifest digest is unchanged."""
    product = _product(_declared(tmp_path))
    # W2-3: the fixture's declared roots are unrealized; that named gate is its only gap.
    assert product.unresolved == (REALIZATION_GAP,), product.unresolved
    assert "unresolved_unknowns" not in product.product_manifest


def test_a_failed_unknowns_gate_with_no_record_is_never_set_aside():
    manifest = {
        "resolved_manifest_gate": GATE,
        "unresolved": [f"resolved_manifest_gate:{UNKNOWNS_GATE}"],
        "unresolved_unknowns": [],
    }
    assert manifest_gate_failures(manifest, resolved=False) == [UNKNOWNS_GATE]


def test_any_other_failing_gate_still_refuses():
    # W2-3: repository_structure_realized is now a post-build gate; another gate stands in.
    manifest = _manifest(LATER, gate=dict(GATE, capability_closure_resolved=False))
    manifest["unresolved"].append("resolved_manifest_gate:capability_closure_resolved")
    assert manifest_gate_failures(manifest, resolved=False) == [
        "capability_closure_resolved"
    ]


def test_a_manifest_without_records_keeps_the_original_fail_closed_rule():
    """An older manifest cannot say which stage an unknown blocks, so nothing is assumed."""
    manifest = {
        "resolved_manifest_gate": GATE,
        "unresolved": ["product-topology: {'id': 'X'}"],
    }
    assert manifest_gate_failures(manifest, resolved=False) == [
        "product_build_unresolved",
        UNKNOWNS_GATE,
        "manifest_unresolved_not_empty",
    ]


def test_a_missing_gate_still_refuses():
    manifest = {"unresolved": [], "unresolved_unknowns": []}
    assert "resolved_manifest_gate_missing" in manifest_gate_failures(
        manifest, resolved=True
    )


def test_the_stage_vocabulary_is_closed_and_partitioned():
    assert BUILD_STAGES <= RECOGNIZED_STAGES
    assert RECOGNIZED_STAGES - BUILD_STAGES == {
        "final_conformance",
        "product_admission",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Through the real compiler: the State specimen with a declared material unknown
# ─────────────────────────────────────────────────────────────────────────────


def _with_unknowns(args, *material, drop_authority_revision=False):
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    topology.setdefault("unknowns", {})["material"] = [
        copy.deepcopy(m) for m in material
    ]
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    topology_path.write_bytes(raw)
    repository_path = Path(args["repository_path"])
    repository = yaml.safe_load(repository_path.read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(raw).hexdigest()
    )
    repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))
    if drop_authority_revision:
        lock_path = Path(args["authority_lock_path"])
        lock = yaml.safe_load(lock_path.read_text())
        lock["authority"].pop("effective_revision")
        lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    return args


def _product(args):
    return compile_product(
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        workflow_path=args["workflow_path"],
        authority_lock_path=args["authority_lock_path"],
        contract_catalog_path=_catalog(args),
    )


def _implementation(args, product):
    return compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding="l9.binding/python-gate-node@1",
    )


def _refusal(args, product):
    with pytest.raises(UnsatisfiedPrecondition) as caught:
        _implementation(args, product)
    return caught.value.diagnostics["failed"]


def test_compiled_records_bind_the_exact_unresolved_entries(tmp_path):
    product = _product(_with_unknowns(_declared(tmp_path), LATER, "a string unknown"))
    manifest = product.product_manifest
    entries = [r["entry"] for r in manifest["unresolved_unknowns"]]
    assert len(entries) == 2 and set(entries) <= set(manifest["unresolved"])
    assert "blocks" not in manifest["unresolved_unknowns"][1]


def test_compiled_later_stage_unknown_builds_but_stays_unresolved_and_visible(tmp_path):
    args = _with_unknowns(_declared(tmp_path, runtime=STATE_RUNTIME), LATER)
    product = _product(args)
    assert product.resolved is False
    assert product.product_manifest["resolved_manifest_gate"][UNKNOWNS_GATE] is False
    node = compile_node(
        product,
        _implementation(args, product),
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
        topology_path=args["topology_path"],
        workflow_path=args["workflow_path"],
    )
    # The unknown survives in the written evidence the build ships next to its artifact.
    out = tmp_path / "out"
    write_product_build(product, out)
    written = yaml.safe_load((out / "product-manifest.yaml").read_text())
    (record,) = written["unresolved_unknowns"]
    assert record["id"] == "CTR_FINAL_CONFORMANCE"
    assert record["blocks"] == ["final_conformance", "product_admission"]
    assert record["entry"] in written["unresolved"]
    # A build is not birth readiness, and never admission.
    topology = yaml.safe_load(Path(args["topology_path"]).read_text())
    verdict = verify_birth_ready(
        node, topology=topology, product_manifest=product.product_manifest
    )
    assert verdict["ready"] is False
    assert {
        "obligation": "product.unresolved",
        "field": record["entry"],
        "detail": "the ProductManifest is not resolved; a build does not discharge it",
    } in verdict["missing"]
    assert verdict["grants_authority"] is False


def test_compiled_node_build_blocker_refuses(tmp_path):
    args = _with_unknowns(_declared(tmp_path), LATER, BUILD_BLOCKER)
    assert _refusal(args, _product(args)) == [
        "unknown_blocks_stage:CTR_IMPLEMENTATION_BINDINGS"
    ]


def test_compiled_missing_authority_revision_refuses(tmp_path):
    args = _with_unknowns(_declared(tmp_path), LATER, drop_authority_revision=True)
    product = _product(args)
    assert AUTHORITY_GAP in product.product_manifest["unresolved"]
    assert f"unresolved_unaccounted:{AUTHORITY_GAP}" in _refusal(args, product)


def test_compiled_missing_authority_revision_refuses_with_no_unknown_at_all(tmp_path):
    args = _with_unknowns(_declared(tmp_path), drop_authority_revision=True)
    product = _product(args)
    # No material unknown: no records, so the original fail-closed rule judges the manifest.
    assert "unresolved_unknowns" not in product.product_manifest
    assert _refusal(args, product) == [
        "product_build_unresolved",
        UNKNOWNS_GATE,
        "manifest_unresolved_not_empty",
    ]


def test_compiled_string_unknown_refuses(tmp_path):
    args = _with_unknowns(_declared(tmp_path), "content access is unverified")
    assert _refusal(args, _product(args)) == ["unknown_unidentified:0"]


def test_compiled_unrecognized_stage_refuses(tmp_path):
    item = dict(LATER, id="CTR_LIVE_WRITE", blocks=["live_write_enablement"])
    args = _with_unknowns(_declared(tmp_path), item)
    assert _refusal(args, _product(args)) == [
        "unknown_stage_unrecognized:CTR_LIVE_WRITE:live_write_enablement"
    ]


# ── SCE-3: an unknown that blocks only a later build stage does not hide the analysis ──


def _blocking(tmp_path: Path, *blocks: str) -> Path:
    def unknown(t: dict) -> None:
        t["unknowns"]["material"] = [
            {
                "id": "WHO_AUTHORIZES",
                "subject": "authorization owner",
                "status": "not decided",
                "blocks": list(blocks),
            }
        ]

    root = tmp_path / "product"
    sbn.write_product(root, "orders", topology=unknown)
    return root


def _command(capsys, command: str, root: Path, out: Path) -> tuple[int, dict]:
    capsys.readouterr()
    code = main(
        [command, "--source-root", str(root), "--output-dir", str(out)]
        + ["--target-binding", sbn.BINDING]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


def test_an_unknown_of_node_build_leaves_the_analysis_available(capsys, tmp_path):
    root, out = _blocking(tmp_path, "node_build"), tmp_path / "out"
    code, report = _command(capsys, "implementation-build", root, out)
    assert (code, report["status"]) == (0, "realizable")
    assert (out / "implementation-ir.yaml").is_file()
    # The report does not hide that the next stage refuses.
    assert report["later_stages_refused_by"] == ["unknown_blocks_stage:WHO_AUTHORIZES"]


def test_and_node_build_still_refuses_it(capsys, tmp_path):
    root, out = _blocking(tmp_path, "node_build"), tmp_path / "out"
    code, report = _command(capsys, "node-build", root, out)
    assert (code, report["status"]) == (2, "refused")
    assert "unknown_blocks_stage:WHO_AUTHORIZES" in report["diagnostics"]["failed"]
    assert not (out / "node").exists()


def test_an_analysis_of_it_is_never_built_into_a_node(tmp_path):
    root = _blocking(tmp_path, "node_build")
    given = {
        "authority_lock_path": root / "semantics.lock.yaml",
        "repository_path": root / "repository-spec.yaml",
    }
    product = compile_product(
        topology_path=root / "product-topology.yaml",
        workflow_path=root / "workflow-spec.yaml",
        **given,
    )
    analysis = compile_implementation(
        product,
        target_binding=sbn.BINDING,
        binding_declared_ir=True,
        stages=frozenset({"implementation_build"}),
        **given,
    )
    with pytest.raises(StructuralValidationFailed) as caught:
        compile_node(
            product, analysis, packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE, **given
        )
    assert "WHO_AUTHORIZES" in str(caught.value.diagnostics)


@pytest.mark.parametrize(
    "blocks",
    [("implementation_build",), ("implementation_build", "node_build")],
)
def test_an_unknown_of_the_analysis_itself_still_refuses_it(capsys, tmp_path, blocks):
    root, out = _blocking(tmp_path, *blocks), tmp_path / "out"
    code, report = _command(capsys, "implementation-build", root, out)
    assert (code, report["status"]) == (2, "refused")
    assert not (out / "implementation-ir.yaml").exists()


def test_cli_why_a_blocker_is_one_is_said_beside_the_frozen_refusal(
    tmp_path: Path,
) -> None:
    """The reason of each blocker is on standard error, what to correct first; the refusal keeps its text."""
    argv = tbc._cli_args(seam._dependency(), tmp_path / "out")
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
