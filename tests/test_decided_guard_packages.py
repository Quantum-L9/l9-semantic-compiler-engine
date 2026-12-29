"""The behavior document a compiled package carries, and the guard it decides (docs/adr/0029)."""

from __future__ import annotations

import copy
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_consumed_packages import PROVIDER, built

from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.passes import decided_guard as dg
from l9_semantic_compiler.passes import workflow_lowering as wl
from l9_semantic_compiler.passes.behavior_contract import behavior_contract_digest
from l9_semantic_compiler.product.compiler import compile_product, verify_package_build

__all__ = ["built"]


def _carried(package: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = verify_package_build(package)
    (entry, *_) = manifest["emission"]["generated_behavior"]
    return manifest, entry


def test_a_package_carries_each_behavior_document_it_attests(built):
    manifest, _ = _carried(built["package"])
    documents = dg.attested_behaviors(manifest, built["package"])
    listed = {a["path"]: a["digest"] for a in manifest["emission"]["artifacts"]}
    entries = manifest["emission"]["generated_behavior"]
    assert set(documents) == {e["behavior_contract_ref"] for e in entries} != set()
    for entry in entries:
        document = documents[entry["behavior_contract_ref"]]
        assert behavior_contract_digest(document) == entry["behavior_contract_digest"]
        assert entry["behavior_contract_path"] in listed


def test_a_changed_document_is_refused(built, tmp_path):
    package = tmp_path / "package"
    shutil.copytree(built["package"], package)
    manifest, entry = _carried(package)
    path = package / entry["behavior_contract_path"]
    document = yaml.safe_load(path.read_text())
    document["contract"]["statement"] = "Another."
    path.write_text(yaml.safe_dump(document))
    with pytest.raises(RevisionMismatch):
        verify_package_build(package)
    with pytest.raises(RevisionMismatch, match="does not attest"):
        dg.attested_behaviors(manifest, package)


def test_an_older_package_attests_a_digest_and_answers_for_nothing(built):
    manifest, _ = _carried(built["package"])
    older = copy.deepcopy(manifest)
    for entry in older["emission"]["generated_behavior"]:
        del entry["behavior_contract_path"]
    assert dg.attested_behaviors(older, built["package"]) == {}


def _success(document: Mapping[str, Any]) -> str:
    return next(o["id"] for o in document["outcomes"] if o["class"] == "success")


def _compiled(root: Path, transition: Mapping[str, Any], *packages: Path):
    path = root / "workflow-spec.yaml"
    workflow = yaml.safe_load(path.read_text())
    states = workflow["state_machine"]["states"]
    names = (
        list(states)
        if isinstance(states, dict)
        else [s["id"] if isinstance(s, dict) else s for s in states]
    )
    initial = workflow["state_machine"]["initial_state"]
    other = next(s for s in names if s != initial)
    workflow["transitions"]["event.sent"] = {
        "from": initial,
        "to": other,
        "guard": "event.sent",
        **transition,
    }
    path.write_text(yaml.safe_dump(workflow, sort_keys=False))
    build = compile_product(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=path,
        authority_lock_path=root / "semantics.lock.yaml",
        contract_catalog_path=root / "contracts/compiler-core.yaml",
        consumed_packages=packages,
    )
    (edge,) = [
        t
        for t in build.workflow_lowering["transitions"]
        if t["origin"].get("field") == "transitions.event.sent"
    ]
    return edge["guard"]


@pytest.fixture
def consumer(built, tmp_path) -> Path:
    root = tmp_path / "consumer"
    shutil.copytree(built["consumer"].root, root)
    return root


def test_the_product_s_own_document_decides_before_a_package(built, consumer):
    manifest, entry = _carried(built["package"])
    ref = entry["behavior_contract_ref"]
    document = dg.attested_behaviors(manifest, built["package"])[ref]
    decision = {"decided_by": {"behavior": ref, "outcome": _success(document)}}
    guard = _compiled(consumer, decision, built["package"])
    # The synthetic consumer declares a behavior of the same ref.
    assert (guard["kind"], guard["attested_by"]) == (wl.DECIDED_GUARD, None)


def test_a_consumed_package_decides_and_without_it_the_guard_stays(built, consumer):
    manifest, entry = _carried(built["package"])
    ref = entry["behavior_contract_ref"]
    document = dg.attested_behaviors(manifest, built["package"])[ref]
    topology = yaml.safe_load((consumer / "product-topology.yaml").read_text())
    topology["contracts"].pop("behavior")
    for surface in topology["consumption"].get("public_programmatic_surfaces") or []:
        surface.pop("behavior_contract_ref", None)
    for surface in topology.get("interfaces", {}).get(
        "public_programmatic_surfaces", []
    ):
        surface.pop("behavior_contract_ref", None)
    (consumer / "product-topology.yaml").write_text(
        yaml.safe_dump(topology, sort_keys=False)
    )
    decision = {"decided_by": {"behavior": ref, "outcome": _success(document)}}
    guard = _compiled(consumer, decision, built["package"])
    assert (guard["kind"], guard["attested_by"]) == (wl.DECIDED_GUARD, PROVIDER)
    alone = _compiled(consumer, decision)
    assert alone["kind"] == "declared_predicate"
