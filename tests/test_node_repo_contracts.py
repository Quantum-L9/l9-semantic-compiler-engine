"""Emitted repository contracts of the birth package (ADR-0004, "Emitted repository contracts").

``node-build`` emits ``.l9/architecture.yaml``, ``.l9/ownership.yaml`` and
``.l9/repo-contracts.json`` from its declared inputs only. Acceptance runs on the real l9-state
specimen through the same overlays as ``test_node_birth`` (a temporary copy, never the specimen);
the hand-made State ``.l9/architecture.yaml`` is reproduced in meaning, not in prose.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_node_birth import _birth_args
from test_python_node import _cli, _node
from workflow_calculus_overlay import overlaid_root, overlay_calculus_ref

from l9_semantic_compiler.engine.errors import AmbiguousSemantics, UnresolvedReference
from l9_semantic_compiler.passes.node_birth import (
    ARCHITECTURE_FILE,
    CI_FILE,
    GATE_REGISTRATION_FILE,
    NODE_BIRTH_BINDING,
    OWNERSHIP_FILE,
    RUNTIME_CONTRACT_FILE,
)
from l9_semantic_compiler.product.compiler import verify_node_build
from l9_semantic_compiler.repo_contracts import (
    BLOCK_BEGIN,
    BLOCK_END,
    COMPILED_DOCUMENTS,
    REPO_CONTRACTS_FILE,
    apply_agents_contracts_block,
    render_agents_contracts_block,
)

_CONTRACT_FILES = (ARCHITECTURE_FILE, OWNERSHIP_FILE, REPO_CONTRACTS_FILE)
_STATE_OWNS = [
    "state_implementation_source",
    "state_contract_schemas",
    "state_reason_code_catalog",
    "state_invariant_catalog",
    "state_validation_tests",
    "state_semantic_fixtures",
]


def _rewrite_repository(args, mutate):
    path = Path(args["repository_path"])
    repository = yaml.safe_load(path.read_text())
    mutate(repository)
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


def _state_build(tmp_path, capsys):
    out = tmp_path / "build"
    assert _cli(_birth_args(tmp_path / "state"), out) == 0
    capsys.readouterr()
    return out / "node"


def test_state_repository_contracts_are_emitted_from_declared_inputs(tmp_path, capsys):
    node = _state_build(tmp_path, capsys)
    manifest = verify_node_build(node)
    assert set(_CONTRACT_FILES) <= {a["path"] for a in manifest["birth"]["artifacts"]}
    # Every value below is copied from the RepositorySpec, ProductManifest or authority lock.
    architecture = yaml.safe_load((node / ARCHITECTURE_FILE).read_text())
    assert architecture["schema"] == "l9.architecture-spec/v1"
    assert architecture["metadata"] == {
        "repository": "Quantum-L9/l9-state",
        "status": "candidate",
        "role": "l9-product-node",
    }
    assert architecture["identity"]["role"] == "l9-product-node"
    semantics = architecture["product_semantics"]
    assert semantics["position"] == "product_owned"
    assert semantics["product_ref"] == "l9.state"
    # The input files node-build actually read, by repository path.
    assert semantics["authority"] == {
        "product_topology": "product-topology.yaml",
        "repository_spec": "repository-spec.yaml",
        "workflow_spec": "workflow-spec.yaml",
    }
    assert semantics["derived_compiler_inputs"] == ["semantics.lock.yaml"]
    assert semantics["upstream_semantic_authority"] == "Quantum-L9/.github"
    assert architecture["boundaries"]["owns"] == _STATE_OWNS
    assert "Gate_transport_or_routing" in architecture["boundaries"]["does_not_own"]
    assert architecture["provenance"] == {
        "generated_by": "l9-semantic-compiler",
        "binding": NODE_BIRTH_BINDING,
        "authority_status": "candidate_not_admitted",
    }

    ownership = yaml.safe_load((node / OWNERSHIP_FILE).read_text())
    assert ownership["schema"] == "l9.ownership-spec/v1"
    assert ownership["repository"] == "Quantum-L9/l9-state"
    assert ownership["product_ref"] == "l9.state"
    assert ownership["product_owns"] == _STATE_OWNS
    assert ownership["upstream_owns"] == {
        "product_meaning": "l9-state",
        "global_semantics": "Quantum-L9/.github",
    }
    assert ownership["core_runtime_owns"] == [
        ".l9/repo-workflow.json",
        "Makefile",
        "requirements-ci.txt",
    ]
    assert ARCHITECTURE_FILE in ownership["compiler_derived"]
    # No Core-owned file is ever claimed as compiler-derived.
    assert not set(ownership["core_runtime_owns"]) & set(ownership["compiler_derived"])

    index = json.loads((node / REPO_CONTRACTS_FILE).read_text())
    assert index["schema"] == "l9.repo-contracts/v1"
    assert index["authority_status"] == "candidate_not_admitted"
    assert index["contracts"] == [
        {"path": ARCHITECTURE_FILE, "schema": "l9.architecture-spec/v1"},
        {"path": CI_FILE, "schema": "l9.ci-consumer/v1"},
        {"path": GATE_REGISTRATION_FILE, "schema": "l9.gate-registration-manifest/v1"},
        {"path": RUNTIME_CONTRACT_FILE, "schema": "l9.node-runtime-contract/v1"},
        {"path": OWNERSHIP_FILE, "schema": "l9.ownership-spec/v1"},
        {"path": REPO_CONTRACTS_FILE, "schema": "l9.repo-contracts/v1"},
    ]
    # Each listed schema is the schema the emitted file itself declares.
    for entry in index["contracts"]:
        raw = (node / entry["path"]).read_text()
        loaded = (
            json.loads(raw) if entry["path"].endswith(".json") else yaml.safe_load(raw)
        )
        assert loaded["schema"] == entry["schema"]
    # Core-owned contracts are never emitted, so never indexed.
    assert ".l9/repo-workflow.json" not in {c["path"] for c in index["contracts"]}


def test_state_repository_contracts_are_byte_identical_across_runs(tmp_path, capsys):
    one = _state_build(tmp_path / "one", capsys)
    two = _state_build(tmp_path / "two", capsys)
    for path in _CONTRACT_FILES:
        assert (one / path).read_bytes() == (two / path).read_bytes()


def test_missing_repository_coordinate_is_refused(tmp_path, capsys):
    args = _rewrite_repository(
        _birth_args(tmp_path / "state"), lambda r: r["repository"].pop("id")
    )
    with pytest.raises(UnresolvedReference) as caught:
        _node(args)
    assert caught.value.diagnostics["field"] == "repository.id"
    out = tmp_path / "build"
    assert _cli(args, out) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["diagnostics"]["field"] == "repository.id"
    assert not (out / "node" / ARCHITECTURE_FILE).exists()


def test_disagreeing_repository_coordinates_are_ambiguous(tmp_path):
    args = _rewrite_repository(
        _birth_args(tmp_path),
        lambda r: r["repository"].update(canonical_repository="Quantum-L9/elsewhere"),
    )
    with pytest.raises(AmbiguousSemantics) as caught:
        _node(args)
    assert caught.value.diagnostics["field"] == "repository.canonical_repository"


def test_undeclared_ownership_entries_are_typed_unknowns_not_defaults(tmp_path):
    # The RepositorySpec seed requires an ownership block, not its owns/does_not_own entries.
    build = _node(
        _rewrite_repository(_birth_args(tmp_path), lambda r: r.update(ownership={}))
    )
    files = {a.relative_path: a.content for a in build.plan.artifacts}
    architecture = yaml.safe_load(files[ARCHITECTURE_FILE])
    ownership = yaml.safe_load(files[OWNERSHIP_FILE])
    assert "boundaries" not in architecture
    assert "product_owns" not in ownership and "product_does_not_own" not in ownership
    unknown = {u["field"]: u for u in build.manifest["birth"]["unknowns"]}
    assert ARCHITECTURE_FILE in unknown["ownership.owns"]["blocks"]
    assert OWNERSHIP_FILE in unknown["ownership.does_not_own"]["blocks"]


def test_contradictory_ownership_is_ambiguous(tmp_path):
    def mutate(repository):
        repository["ownership"]["does_not_own"].append(
            repository["ownership"]["owns"][0]
        )

    with pytest.raises(AmbiguousSemantics):
        _node(_rewrite_repository(_birth_args(tmp_path), mutate))


def test_unsupplied_input_paths_are_typed_unknowns(tmp_path):
    # compile_node called without the topology and workflow paths (the library default).
    build = _node(_birth_args(tmp_path))
    files = {a.relative_path: a.content for a in build.plan.artifacts}
    authority = yaml.safe_load(files[ARCHITECTURE_FILE])["product_semantics"][
        "authority"
    ]
    assert authority == {"repository_spec": "repository-spec.yaml"}
    fields = {u["field"] for u in build.manifest["birth"]["unknowns"]}
    assert {"authority.product_topology", "authority.workflow_spec"} <= fields


# ─────────────────────────────────────────────────────────────────────────────
# AGENTS.md contracts block
# ─────────────────────────────────────────────────────────────────────────────

_CONTRACTS = [
    {"path": OWNERSHIP_FILE, "schema": "l9.ownership-spec/v1"},
    {"path": ARCHITECTURE_FILE, "schema": "l9.architecture-spec/v1"},
]


def test_block_lists_contracts_sorted_between_markers():
    block = render_agents_contracts_block(_CONTRACTS)
    lines = block.splitlines()
    assert lines[0] == BLOCK_BEGIN and lines[-1] == BLOCK_END
    assert [line for line in lines if line.startswith("- ")] == [
        "- `.l9/architecture.yaml` (`l9.architecture-spec/v1`)",
        "- `.l9/ownership.yaml` (`l9.ownership-spec/v1`)",
    ]
    # The emitted index document renders the same block as its contracts list.
    document = {"schema": "l9.repo-contracts/v1", "contracts": _CONTRACTS}
    assert render_agents_contracts_block(document) == block


def test_block_is_created_appended_and_replaced_in_place_idempotently():
    block = render_agents_contracts_block(_CONTRACTS)
    created = apply_agents_contracts_block(None, block)
    assert created == "# Agent contract\n\n" + block
    assert apply_agents_contracts_block(created, block) == created

    prose = "# State agents\n\nProduct-authored rules.\n\n\n"
    appended = apply_agents_contracts_block(prose, block)
    assert appended == "# State agents\n\nProduct-authored rules.\n\n" + block
    assert apply_agents_contracts_block(appended, block) == appended

    surrounded = "# Title\n\nBefore.\n\n" + block + "\nAfter the block.\n"
    newer = render_agents_contracts_block(
        [*_CONTRACTS, {"path": CI_FILE, "schema": "l9.ci-consumer/v1"}]
    )
    replaced = apply_agents_contracts_block(surrounded, newer)
    assert replaced == "# Title\n\nBefore.\n\n" + newer + "\nAfter the block.\n"
    assert apply_agents_contracts_block(replaced, newer) == replaced


@pytest.mark.parametrize(
    "text",
    [
        f"{BLOCK_BEGIN}\nno end\n",
        f"{BLOCK_END}\n{BLOCK_BEGIN}\n",
        f"{BLOCK_BEGIN}\n{BLOCK_END}\n{BLOCK_BEGIN}\n{BLOCK_END}\n",
    ],
)
def test_malformed_markers_are_refused_not_repaired(text):
    with pytest.raises(ValueError):
        apply_agents_contracts_block(text, render_agents_contracts_block(_CONTRACTS))


@pytest.mark.parametrize(
    "contracts",
    [
        [{"path": "/abs", "schema": "l9.x/v1"}],
        [{"path": "../up", "schema": "l9.x/v1"}],
        [{"path": "a.json", "schema": "no-version"}],
        [{"path": "a.json", "schema": "l9.x/v1", "extra": 1}],
        [
            {"path": "a.json", "schema": "l9.x/v1"},
            {"path": "a.json", "schema": "l9.y/v1"},
        ],
        {"schema": "other/v1", "contracts": []},
    ],
)
def test_malformed_contract_lists_are_refused(contracts):
    with pytest.raises(ValueError):
        render_agents_contracts_block(contracts)


# ─────────────────────────────────────────────────────────────────────────────
# Standalone `repo-contracts`: declared product inputs only, no implementation stage
# ─────────────────────────────────────────────────────────────────────────────

_AE0 = Path(__file__).resolve().parent / "specimens" / "l9-state-ae0c3f8"
_AGENTS_BLOCK_FILES = [ARCHITECTURE_FILE, OWNERSHIP_FILE, REPO_CONTRACTS_FILE]


def _specimen_bytes(root):
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _repo_contracts(root, out, *extra):
    root = overlaid_root(
        root
    )  # G10: temporary overlaid copy (tests/workflow_calculus_overlay.py)
    from l9_semantic_compiler.cli import main

    return main(
        [
            "repo-contracts",
            "--topology",
            str(root / "product-topology.yaml"),
            "--repository-spec",
            str(root / "repository-spec.yaml"),
            "--workflow-spec",
            str(root / "workflow-spec.yaml"),
            "--authority-lock",
            str(root / "semantics.lock.yaml"),
            "--output-dir",
            str(out),
            *extra,
        ]
    )


def _tree(out):
    return {
        p.relative_to(out).as_posix(): p.read_bytes()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }


def test_ae0c3f8_specimen_bytes_match_their_record():
    import hashlib

    record = yaml.safe_load((_AE0 / "SPECIMEN.yaml").read_text())
    carried = {k: v for k, v in _specimen_bytes(_AE0).items() if k != "SPECIMEN.yaml"}
    assert set(carried) == set(record["files"])
    for path, raw in carried.items():
        assert "sha256:" + hashlib.sha256(raw).hexdigest() == record["files"][path]


def test_repo_contracts_emits_state_contracts_from_declared_inputs_alone(
    tmp_path, capsys
):
    before = _specimen_bytes(_AE0)
    out = tmp_path / "out"
    assert _repo_contracts(_AE0, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "emitted"
    # Exactly the three contract files and the four compiled root documents (ADR-0005); nothing
    # else, and the source is unchanged.
    assert sorted(_tree(out)) == sorted([*_AGENTS_BLOCK_FILES, *COMPILED_DOCUMENTS])
    assert report["files"] == sorted(_tree(out))
    assert _specimen_bytes(_AE0) == before
    architecture = yaml.safe_load((out / ARCHITECTURE_FILE).read_text())
    assert architecture["metadata"] == {
        "repository": "Quantum-L9/l9-state",
        "status": "candidate",
        "role": "l9-product-node",
    }
    semantics = architecture["product_semantics"]
    assert semantics["product_ref"] == "l9.state"
    assert semantics["authority"] == {
        "product_topology": "product-topology.yaml",
        "repository_spec": "repository-spec.yaml",
        "workflow_spec": "workflow-spec.yaml",
    }
    assert semantics["upstream_semantic_authority"] == "Quantum-L9/.github"
    assert "state_operation_semantics" in architecture["boundaries"]["owns"]
    ownership = yaml.safe_load((out / OWNERSHIP_FILE).read_text())
    assert ownership["compiler_derived"] == sorted(
        [*_AGENTS_BLOCK_FILES, *COMPILED_DOCUMENTS]
    )
    index = json.loads((out / REPO_CONTRACTS_FILE).read_text())
    assert [c["path"] for c in index["contracts"]] == _AGENTS_BLOCK_FILES
    # AGENTS.md is compiled (ADR-0005, superseding ADR-0004's product-authored AGENTS.md); it
    # still carries exactly one contracts block listing the index.
    agents = (out / "AGENTS.md").read_text()
    assert agents.count(BLOCK_BEGIN) == 1
    assert render_agents_contracts_block(index) in agents


def test_repo_contracts_is_byte_identical_and_idempotent_across_runs(tmp_path, capsys):
    one, two = tmp_path / "one", tmp_path / "two"
    assert _repo_contracts(_AE0, one) == 0
    assert _repo_contracts(_AE0, two) == 0
    assert _tree(one) == _tree(two)
    capsys.readouterr()
    # Recompiling into its own output rewrites nothing.
    assert _repo_contracts(_AE0, one) == 0
    assert yaml.safe_load(capsys.readouterr().out)["rewritten"] == []
    assert _tree(one) == _tree(two)


def test_repo_contracts_refuses_the_retired_agents_md_input(tmp_path, capsys):
    # ADR-0005: hand-written AGENTS.md text is no input; prose is declared, not passed.
    out = tmp_path / "out"
    assert _repo_contracts(_AE0, out, "--agents-md", str(_AE0 / "AGENTS.md")) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["diagnostics"] == {"field": "agents_md", "adr": "ADR-0005"}
    assert not out.exists() or _tree(out) == {}


def test_repo_contracts_refuses_a_missing_repository_coordinate(tmp_path, capsys):
    import shutil

    root = tmp_path / "state"
    shutil.copytree(_AE0, root)
    overlay_calculus_ref(root / "workflow-spec.yaml")  # G10: temporary copy only
    _rewrite_repository(
        {"repository_path": root / "repository-spec.yaml"},
        lambda r: r["repository"].pop("id"),
    )
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["typed_failure"] == UnresolvedReference("x").typed_ref
    assert report["diagnostics"]["field"] == "repository.id"
    assert not out.exists() or _tree(out) == {}


def test_repo_contracts_refuses_output_inside_the_source_tree(tmp_path, capsys):
    import shutil

    root = tmp_path / "state"
    shutil.copytree(_AE0, root)
    overlay_calculus_ref(root / "workflow-spec.yaml")  # G10: temporary copy only
    before = _specimen_bytes(root)
    assert _repo_contracts(root, root / "out") == 2
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "refused"
    assert _specimen_bytes(root) == before


def test_node_build_and_repo_contracts_share_one_builder(tmp_path, capsys):
    # Same declared inputs, two commands: the architecture spec is byte-identical.
    args = _birth_args(tmp_path / "state")
    assert _cli(args, tmp_path / "build") == 0
    root = Path(args["repository_path"]).parent
    assert _repo_contracts(root, tmp_path / "contracts") == 0
    capsys.readouterr()
    assert (tmp_path / "build" / "node" / ARCHITECTURE_FILE).read_bytes() == (
        tmp_path / "contracts" / ARCHITECTURE_FILE
    ).read_bytes()
