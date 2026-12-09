"""A second real product through product-lock and product-build.

`tests/specimens/content-to-record` is the candidate semantic source pack for
`l9.content-to-record` (v1.1): a provider-neutral node that turns one content item into one target
record. It is a *candidate*, and it says so: six material unknowns are declared in the topology and
none of them are invented away here.

What this test holds is the compiler's side of that contract -- the pack compiles, the manifest
carries its identity, the exact topology binding is current, and the unresolved set is exactly the
one the pack declares. It does not assert that the node is resolvable, because it is not: the
implementation refs, conformance profiles, destination reconciliation and the product repository
itself are owned elsewhere.

Two edits were needed to compile the candidate, and both are recorded in the specimen:

* `repository-spec.yaml` had no `projection_compilation` block. `l9.repository-semantics/v1`
  requires it and no pass consumes it, so the block declares the authored-README projection and
  adds no domain meaning.
* `product-topology.yaml` had no `provenance.source_revision`, which the pinned
  `product_topology.schema.yaml` requires. The value is `Unknown` because the product repository
  does not exist yet. Adding it changes the topology bytes, so the revision label moves to 0.2.1
  and the repository spec's exact digest binding is recomputed -- the pack's own
  `stale_topology_binding_policy: fail_closed` is what makes that mandatory.

Two further corrections make the remaining blockers the product's, not its declarations':

* the five domain contracts were one custom YAML document the compiler cannot index, so the
  target-contract closure was empty. Each declaration now lives verbatim in its own file under
  `contracts/content_to_record/`, declared as a digest-bound `coordinate`; the shared invariants
  stay in `contracts/content_to_record.yaml`.
* the worker archetype inherits `l9.pattern/authority-candidate-admission@1`, which the topology
  omitted. It is declared, the revision moves to 0.2.2 and the digest binding is recomputed.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

import yaml
from test_product import _DERIVED_LOCK, _canonical_authority_store
from workflow_calculus_overlay import overlay_calculus_ref

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.product.compiler import target_contract_index

_SPECIMEN = Path(__file__).parent / "specimens" / "content-to-record"

_AUTHORITY_REVISION = "067fb47bf59d70fe17042a6a84574adc3eb94ce1"

# The pack's own declared unknowns (product-topology `unknowns.material` + repository-spec +
# workflow-spec). Every one of these is an owner action, not a compiler defect.
_DECLARED_UNKNOWNS = {
    "CTR_IMPLEMENTATION_BINDINGS",
    "CTR_FINAL_CONFORMANCE",
    "CTR_CONTENT_AND_DESTINATION_CAPABILITY",
    "CTR_CANDIDATE_REPO",
    "CTR_PROFILE_STATUS",
    "CTR_OPERATIONAL_IDEMPOTENCY",
}

# The only gates the pack leaves false, each owned by a named cause rather than a declaration
# defect: no implementation source exists yet (the declared `src/` root is absent, owned by
# CTR_CANDIDATE_REPO / CTR_IMPLEMENTATION_BINDINGS), and material unknowns are still declared.
# Contract identities, architecture obligations, ports and adapters all resolve.
_EXPECTED_FALSE_GATES = {
    "repository_structure_realized",
    "unresolved_hard_semantic_gaps_empty",
}

_DOMAIN_CONTRACTS = {
    "urn:l9:content-to-record:CreateRequest:1.0",
    "urn:l9:content-to-record:CreateResult:1.0",
    "urn:l9:content-to-record:contract:ContentPort:1.0",
    "urn:l9:content-to-record:contract:ExtractPort:1.0",
    "urn:l9:content-to-record:contract:RecordPort:1.0",
}


def _compile(base: Path, capsys: Any) -> tuple[Path, dict]:
    root = base / "content-to-record"
    shutil.copytree(_SPECIMEN, root)
    overlay_calculus_ref(
        root / "workflow-spec.yaml"
    )  # G10: temporary copy only (tests/workflow_calculus_overlay.py)
    authority = _canonical_authority_store(base)
    inputs = [
        "--topology",
        str(root / "product-topology.yaml"),
        "--repository-spec",
        str(root / "repository-spec.yaml"),
        "--workflow-spec",
        str(root / "workflow-spec.yaml"),
    ]
    assert (
        main(
            [
                "product-lock",
                *inputs,
                "--authority-root",
                str(authority),
                "--authority-revision",
                _AUTHORITY_REVISION,
                "--output",
                str(root / _DERIVED_LOCK),
            ]
        )
        == 0
    ), capsys.readouterr().out
    capsys.readouterr()
    out = base / "build"
    # Exit 2 is the CLI's "compiled, not resolved": the manifest and IR are written, and the
    # unresolved set is reported. A candidate with declared unknowns cannot exit 0.
    assert (
        main(
            [
                "product-build",
                *inputs,
                "--authority-lock",
                str(root / _DERIVED_LOCK),
                "--contract-catalog",
                str(root / "contracts/compiler-core.yaml"),
                "--authority-root",
                str(authority),
                "--output-dir",
                str(out),
            ]
        )
        == 2
    ), capsys.readouterr().out
    capsys.readouterr()
    return root, yaml.safe_load((out / "product-manifest.yaml").read_text())


def test_the_candidate_compiles_with_its_declared_identity(tmp_path, capsys) -> None:
    _, manifest = _compile(tmp_path, capsys)
    assert manifest["product"] == {
        "archetype_ref": "l9.node-archetype/worker@1",
        "id": "l9.content-to-record",
        "kind": "node",
    }
    assert manifest["authority"]["authority_revision"] == (
        f"Quantum-L9/.github@{_AUTHORITY_REVISION}"
    )
    assert manifest["resolved_manifest_gate"]["derived_authority_lock_verified"] is True


def test_the_exact_topology_binding_is_current(tmp_path, capsys) -> None:
    root, manifest = _compile(tmp_path, capsys)
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text())
    binding = spec["product_binding"]["topology"]
    topology = yaml.safe_load((root / "product-topology.yaml").read_text())

    # The binding the spec declares is the binding the compiler verified, and it is the revision
    # the topology names -- a stale digest fails closed rather than compiling against old meaning.
    assert binding["revision_ref"] == topology["provenance"]["current_revision"]
    assert (
        manifest["resolved_manifest_gate"]["product_topology_exact_binding_current"]
        is True
    )
    assert manifest["resolved_manifest_gate"]["product_topology_schema_valid"] is True


def test_the_candidate_stays_unresolved_on_exactly_its_declared_unknowns(
    tmp_path, capsys
) -> None:
    _, manifest = _compile(tmp_path, capsys)

    assert manifest["unresolved"], (
        "a candidate with declared unknowns cannot compile resolved"
    )
    declared = {
        match.group(1)
        for entry in manifest["unresolved"]
        for match in [re.search(r"'id': '([A-Z0-9_]+)'", entry)]
        if match
    }
    assert declared == _DECLARED_UNKNOWNS

    false_gates = {
        name for name, ok in manifest["resolved_manifest_gate"].items() if not ok
    }
    assert false_gates == _EXPECTED_FALSE_GATES


def test_the_candidate_declares_a_conformance_gap_rather_than_inventing_profiles(
    tmp_path, capsys
) -> None:
    _, manifest = _compile(tmp_path, capsys)
    # A conformance requirement that names no admitted profile must be visible as a gap; binding
    # one here would be the compiler inventing an owner's admission.
    assert (
        manifest["resolved_manifest_gate"]["conformance_requirements_resolved"] is True
    )
    assert "CTR_FINAL_CONFORMANCE" in {
        match.group(1)
        for entry in manifest["unresolved"]
        for match in [re.search(r"'id': '([A-Z0-9_]+)'", entry)]
        if match
    }


def _coordinate_entries(spec: dict) -> list[dict]:
    return [
        entry
        for group in spec["source_surfaces"]["authoritative"].values()
        for entry in group
        if isinstance(entry, dict) and "coordinate" in entry
    ]


def test_every_domain_contract_identity_resolves_to_its_authored_declaration() -> None:
    """A file digest proves file identity, so each file declares exactly the one identity it binds."""
    spec = yaml.safe_load((_SPECIMEN / "repository-spec.yaml").read_text())
    entries = _coordinate_entries(spec)
    assert {entry["coordinate"] for entry in entries} == _DOMAIN_CONTRACTS
    index = target_contract_index(spec, _SPECIMEN)
    assert index is not None
    for entry in entries:
        raw = (_SPECIMEN / entry["path"]).read_bytes()
        (declared,) = yaml.safe_load(raw)["contracts"]
        assert declared["id"] == entry["coordinate"]
        observed = "sha256:" + hashlib.sha256(raw).hexdigest()
        assert entry["digest"] == observed == index[entry["coordinate"]]
    # Every domain contract the topology and workflow reference is one of those declarations.
    referenced = {
        ref
        for name in ("product-topology.yaml", "workflow-spec.yaml")
        for ref in re.findall(
            r"urn:l9:content-to-record:(?:contract:)?[A-Za-z]+:1\.0",
            (_SPECIMEN / name).read_text(),
        )
        if ":port:" not in ref and ":adapter:" not in ref
    }
    assert referenced == _DOMAIN_CONTRACTS


def test_a_material_contract_change_invalidates_the_closure(tmp_path) -> None:
    root = tmp_path / "content-to-record"
    shutil.copytree(_SPECIMEN, root)
    spec_path = root / "repository-spec.yaml"
    spec = yaml.safe_load(spec_path.read_text())
    before = target_contract_index(spec, root)
    assert before is not None
    path = root / "contracts/content_to_record/RecordPort.yaml"
    changed = path.read_bytes() + b"  - an_added_obligation\n"
    path.write_bytes(changed)
    # The declared digest no longer matches the authored bytes: the closure fails closed.
    assert target_contract_index(spec, root) is None
    # Re-declaring the new bytes resolves again, under a different closure digest.
    entry = next(
        e for e in _coordinate_entries(spec) if e["path"].endswith("RecordPort.yaml")
    )
    entry["digest"] = "sha256:" + hashlib.sha256(changed).hexdigest()
    after = target_contract_index(spec, root)
    assert after is not None and digest(after) != digest(before)
    assert set(after) == set(before)


def test_each_remaining_false_gate_has_an_owner(tmp_path, capsys) -> None:
    root, manifest = _compile(tmp_path, capsys)
    gate = manifest["resolved_manifest_gate"]
    # No declaration defect remains: contracts, architecture, ports and adapters resolve.
    for name in (
        "architecture_obligations_resolved",
        "capability_closure_resolved",
        "required_ports_resolved",
        "required_adapters_resolved",
    ):
        assert gate[name] is True, name
    assert (
        "l9.pattern/authority-candidate-admission@1"
        in (manifest["architecture"]["required_pattern_refs"])
    )
    # Missing implementation source: the declared implementation root does not exist.
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text())
    roots = spec["repository_structure"]["implementation_roots"]
    assert roots and not any((root / r).exists() for r in roots)
    assert gate["repository_structure_realized"] is False
    # Missing external conformance and repository evidence are declared unknowns, not gates.
    ids = {
        match.group(1)
        for entry in manifest["unresolved"]
        for match in [re.search(r"'id': '([A-Z0-9_]+)'", entry)]
        if match
    }
    assert {"CTR_FINAL_CONFORMANCE", "CTR_CANDIDATE_REPO"} <= ids
    gate_entries = {
        e for e in manifest["unresolved"] if e.startswith("resolved_manifest_gate:")
    }
    assert gate_entries == {
        f"resolved_manifest_gate:{g}" for g in _EXPECTED_FALSE_GATES
    }


def test_the_committed_compiled_evidence_matches_a_fresh_compile(
    tmp_path, capsys
) -> None:
    """`compiled/` is compiler output, never hand-edited: its verdict is what the compiler says.

    G10: `compiled/` was produced from the raw specimen, whose WorkflowSpec omits
    `workflow.calculus_ref`; the raw specimen now refuses at Stage 1
    (tests/test_workflow_spec_seed_schema.py), so the fresh compile here runs on an overlaid
    temporary copy. Everything the compiler says is unchanged except the two values derived from
    the WorkflowSpec bytes: `provenance.workflow_spec_digest` (the raw vs the overlaid document)
    and `manifest_digest`, which binds it. The committed evidence is not regenerated.
    """
    _, fresh = _compile(tmp_path, capsys)
    committed = yaml.safe_load(
        (_SPECIMEN / "compiled/product-manifest.yaml").read_text()
    )
    assert committed["resolved_manifest_gate"] == fresh["resolved_manifest_gate"]
    assert committed["unresolved"] == fresh["unresolved"]
    assert committed.get("unresolved_unknowns") == fresh.get("unresolved_unknowns")
    for key in (
        "product_topology_digest",
        "repository_spec_digest",
        "target_contract_closure_digest",
    ):
        assert committed["provenance"][key] == fresh["provenance"][key], key
    raw = load_document(_SPECIMEN / "workflow-spec.yaml").digest
    overlaid = load_document(tmp_path / "content-to-record/workflow-spec.yaml").digest
    assert raw != overlaid
    assert committed["provenance"]["workflow_spec_digest"] == raw
    assert fresh["provenance"]["workflow_spec_digest"] == overlaid
    unbound = ("manifest_digest", "provenance")
    assert {k: v for k, v in committed.items() if k not in unbound} == {
        k: v for k, v in fresh.items() if k not in unbound
    }
    assert {
        k: v for k, v in committed["provenance"].items() if k != "workflow_spec_digest"
    } == {k: v for k, v in fresh["provenance"].items() if k != "workflow_spec_digest"}
