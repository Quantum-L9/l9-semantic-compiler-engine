"""Compiled node documentation: README.md, AGENTS.md, llm.txt, ARCHITECTURE.md (ADR-0005).

Golden evidence is State at Quantum-L9/l9-wip ec92985b (PR #40): ``repo-contracts`` over its
declared inputs (``tests/specimens/l9-state-ec92985``) must reproduce ``tests/golden/
l9-state-ec92985`` byte for byte. The node-build path runs on the State implementation specimen
through ``test_node_birth``'s overlays. Every test works on a temporary copy, never a specimen.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
import yaml
from test_node_birth import _birth_args
from test_python_node import _cli
from workflow_calculus_overlay import overlaid_root, overlay_calculus_ref

from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    RevisionMismatch,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.node_docs import (
    PROSE_BEGIN,
    PROSE_END,
    PROSE_ROLE,
    declared_prose,
)
from l9_semantic_compiler.product.compiler import verify_node_build
from l9_semantic_compiler.repo_contracts import (
    COMPILED_DOCUMENTS,
    REPO_CONTRACTS_FILE,
    check_compiled_documents,
    compiled_document_entries,
)

_HERE = Path(__file__).resolve().parent
_EC9 = _HERE / "specimens" / "l9-state-ec92985"
_GOLDEN = _HERE / "golden" / "l9-state-ec92985"


def _bytes(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _repo_contracts(root: Path, out: Path, *extra: str) -> int:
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


def _state(tmp_path: Path) -> Path:
    root = tmp_path / "state"
    shutil.copytree(_EC9, root)
    overlay_calculus_ref(
        root / "workflow-spec.yaml"
    )  # G10: temporary copy only (tests/workflow_calculus_overlay.py)
    (root / "SPECIMEN.yaml").unlink()
    return root


def _mutate(root: Path, mutate) -> None:
    path = root / "repository-spec.yaml"
    repository = yaml.safe_load(path.read_text())
    mutate(repository)
    path.write_text(yaml.safe_dump(repository, sort_keys=False))


def _declare_prose(root: Path, document: str, text: str, rel: str | None = None) -> str:
    rel = rel or f"docs/prose/{document}"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)

    def add(repository):
        repository["repository_structure"]["documentation_roots"] = ["docs/"]
        repository["source_surfaces"]["authoritative"]["repository"].append(
            {"path": rel, "semantic_role": PROSE_ROLE}
        )

    _mutate(root, add)
    return rel


# ─────────────────────────────────────────────────────────────────────────────
# Specimen and golden evidence
# ─────────────────────────────────────────────────────────────────────────────


def test_ec92985_specimen_bytes_match_their_record():
    record = yaml.safe_load((_EC9 / "SPECIMEN.yaml").read_text())
    carried = {k: v for k, v in _bytes(_EC9).items() if k != "SPECIMEN.yaml"}
    assert set(carried) == set(record["files"])
    for path, raw in carried.items():
        assert _sha(raw) == record["files"][path]


def test_state_documents_match_the_golden_fixture(tmp_path, capsys):
    out = tmp_path / "out"
    before = _bytes(_EC9)
    assert _repo_contracts(_EC9, out) == 0
    capsys.readouterr()
    assert _bytes(out) == _bytes(_GOLDEN)
    assert _bytes(_EC9) == before


def test_golden_index_records_every_compiled_document_digest():
    index = json.loads((_GOLDEN / REPO_CONTRACTS_FILE).read_text())
    assert [e["path"] for e in index["compiled_documents"]] == sorted(
        COMPILED_DOCUMENTS
    )
    for entry in index["compiled_documents"]:
        assert entry["sha256"] == _sha((_GOLDEN / entry["path"]).read_bytes())
    assert check_compiled_documents(_GOLDEN) == []


def test_state_documents_state_only_declared_facts():
    readme = (_GOLDEN / "README.md").read_text()
    # Identity and mission are copied verbatim from the declared inputs.
    assert "# l9-state" in readme
    assert "- Repository: `Quantum-L9/l9-state`" in readme
    assert "- Repository status: `candidate`" in readme
    assert "| `state.create` | `urn:l9:state:StateCreateRequest:1.0` |" in readme
    assert "- `state.hard_erase`" in readme
    architecture = (_GOLDEN / "ARCHITECTURE.md").read_text()
    assert "- `gate_routed_inter_product_work`" in architecture
    assert "- `direct_peer_routing_when_gate_is_required`" in architecture
    # Undeclared identity dimensions and node facts are unresolved, never invented.
    assert "| `release` | `unresolved` |" in architecture
    assert "Target binding: `unresolved`" in architecture
    agents = (_GOLDEN / "AGENTS.md").read_text()
    assert "- `make setup` -> `repo-setup`" in agents
    assert "`Makefile`, `.l9/repo-workflow.json`, `requirements-ci.txt`" in agents
    # State's hand-written prose is not carried: none is declared.
    for name in COMPILED_DOCUMENTS:
        assert PROSE_BEGIN not in (_GOLDEN / name).read_text()


# ─────────────────────────────────────────────────────────────────────────────
# Determinism
# ─────────────────────────────────────────────────────────────────────────────


def test_documents_are_byte_identical_across_runs_and_rewrite_nothing(tmp_path, capsys):
    one, two = tmp_path / "one", tmp_path / "two"
    assert _repo_contracts(_EC9, one) == 0
    assert _repo_contracts(_EC9, two) == 0
    assert _bytes(one) == _bytes(two)
    capsys.readouterr()
    assert _repo_contracts(_EC9, one) == 0
    assert yaml.safe_load(capsys.readouterr().out)["rewritten"] == []


def test_node_build_emits_the_documents_at_the_package_root(tmp_path, capsys):
    builds = []
    for name in ("a", "b"):
        out = tmp_path / name / "build"
        assert _cli(_birth_args(tmp_path / name / "state"), out) == 0
        capsys.readouterr()
        builds.append(out / "node")
    node = builds[0]
    manifest = verify_node_build(node)
    birth = {a["path"]: a["digest"] for a in manifest["birth"]["artifacts"]}
    index = json.loads((node / REPO_CONTRACTS_FILE).read_text())
    for entry in compiled_document_entries(index["compiled_documents"]):
        raw = (node / entry["path"]).read_bytes()
        assert entry["sha256"] == _sha(raw) == birth[entry["path"]]
    assert check_compiled_documents(node) == []
    # Node facts the product-only path leaves unresolved are compiled here.
    readme = (node / "README.md").read_text()
    assert "- Package: `l9_state_node`" in readme
    assert "- Entrypoint: l9_state_node.asgi:build_app (health /v1/health" in readme
    architecture = (node / "ARCHITECTURE.md").read_text()
    assert "Target binding `l9.binding/python-gate-node@1` rules:" in architecture
    assert (
        "- `registered_actions_are_reached_only_through_gate_sdk_transport`"
        in architecture
    )
    assert "- CI consumer metadata: `.l9/ci.json`" in (node / "AGENTS.md").read_text()
    for name in COMPILED_DOCUMENTS:
        assert (builds[0] / name).read_bytes() == (builds[1] / name).read_bytes()


# ─────────────────────────────────────────────────────────────────────────────
# Unresolved marking
# ─────────────────────────────────────────────────────────────────────────────


def test_undeclared_inputs_are_marked_unresolved_not_invented(tmp_path, capsys):
    root = _state(tmp_path)

    def strip(repository):
        repository["mission"].pop("summary")
        repository["commands"].pop("repository_execution")

    _mutate(root, strip)
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 0
    capsys.readouterr()
    readme = (out / "README.md").read_text()
    assert "`unresolved`: the RepositorySpec declares no mission.summary" in readme
    assert "Serve as the canonical source repository" not in readme
    agents = (out / "AGENTS.md").read_text()
    assert (
        "- Phases: `unresolved`: the RepositorySpec declares no "
        "commands.repository_execution.phases" in agents
    )
    assert "make setup" not in agents


# ─────────────────────────────────────────────────────────────────────────────
# Product prose region
# ─────────────────────────────────────────────────────────────────────────────


def test_declared_prose_is_carried_into_one_region_with_provenance(tmp_path, capsys):
    root = _state(tmp_path)
    plain = tmp_path / "plain"
    assert _repo_contracts(root, plain) == 0
    text = (
        "State keeps one durable receipt per operation.\n\nRead the invariants first.\n"
    )
    rel = _declare_prose(root, "README.md", text)
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 0
    capsys.readouterr()
    readme = (out / "README.md").read_text()
    begin = f"{PROSE_BEGIN} source={rel} digest={_sha(text.encode())} -->"
    assert readme.count(PROSE_BEGIN) == 1 and readme.count(PROSE_END) == 1
    region = f"{begin}\n{text.strip()}\n{PROSE_END}\n\n"
    assert region in readme
    # Outside the region the document is the compiler-owned text, unchanged.
    assert readme.replace(region, "") == (plain / "README.md").read_text()
    # Only the README carries prose; the other documents are untouched.
    for name in ("AGENTS.md", "ARCHITECTURE.md", "llm.txt"):
        assert (out / name).read_bytes() == (plain / name).read_bytes()


@pytest.mark.parametrize(
    ("rel", "document", "text", "error"),
    [
        (
            "notes/README.md",
            "README.md",
            "x\n",
            UnresolvedReference,
        ),  # outside docs roots
        (
            "docs/prose/CHANGELOG.md",
            "README.md",
            "x\n",
            UnresolvedReference,
        ),  # no document
        ("docs/prose/README.md", "README.md", "<!-- l9:x -->\n", UnresolvedReference),
    ],
)
def test_malformed_prose_declarations_are_refused(tmp_path, rel, document, text, error):
    root = _state(tmp_path)
    _declare_prose(root, document, text, rel)
    repository = yaml.safe_load((root / "repository-spec.yaml").read_text())
    with pytest.raises(error):
        declared_prose(repository, root)


def test_two_prose_files_for_one_document_are_ambiguous(tmp_path):
    root = _state(tmp_path)
    _declare_prose(root, "README.md", "one\n", "docs/a/README.md")
    _declare_prose(root, "README.md", "two\n", "docs/b/README.md")
    repository = yaml.safe_load((root / "repository-spec.yaml").read_text())
    with pytest.raises(AmbiguousSemantics):
        declared_prose(repository, root)


def test_prose_without_a_documentation_root_is_refused(tmp_path):
    root = _state(tmp_path)
    _declare_prose(root, "README.md", "x\n")
    _mutate(root, lambda r: r["repository_structure"].pop("documentation_roots"))
    repository = yaml.safe_load((root / "repository-spec.yaml").read_text())
    with pytest.raises(UnresolvedReference):
        declared_prose(repository, root)


# ─────────────────────────────────────────────────────────────────────────────
# Drift detection
# ─────────────────────────────────────────────────────────────────────────────


def test_hand_edits_and_deletions_are_drift(tmp_path, capsys):
    out = tmp_path / "out"
    assert _repo_contracts(_EC9, out) == 0
    assert _repo_contracts(_EC9, out, "--check") == 0
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "current"
    readme = out / "README.md"
    readme.write_text(readme.read_text() + "\nA hand-written line.\n")
    (out / "llm.txt").unlink()
    expected = [
        {"path": "README.md", "status": "modified"},
        {"path": "llm.txt", "status": "missing"},
    ]
    assert check_compiled_documents(out) == expected
    before = _bytes(out)
    assert _repo_contracts(_EC9, out, "--check") == 1
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "drift"
    assert report["drift"] == expected
    # --check is observational: it repairs nothing.
    assert _bytes(out) == before


def test_check_detects_drift_from_changed_inputs(tmp_path, capsys):
    root = _state(tmp_path)
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 0
    _mutate(root, lambda r: r["mission"].update(summary="A different mission."))
    assert _repo_contracts(root, out, "--check") == 1
    drifted = {d["path"] for d in yaml.safe_load(capsys.readouterr().out)["drift"]}
    assert {"README.md", "llm.txt", REPO_CONTRACTS_FILE} <= drifted


def test_node_build_verification_refuses_an_edited_document(tmp_path, capsys):
    out = tmp_path / "build"
    assert _cli(_birth_args(tmp_path / "state"), out) == 0
    capsys.readouterr()
    agents = out / "node" / "AGENTS.md"
    agents.write_text(agents.read_text().replace("Agent contract", "Agent notes"))
    with pytest.raises(RevisionMismatch):
        verify_node_build(out / "node")
    assert check_compiled_documents(out / "node") == [
        {"path": "AGENTS.md", "status": "modified"}
    ]


@pytest.mark.parametrize(
    "entries",
    [
        [],
        [{"path": "README.md", "sha256": "sha256:" + "0" * 64}],
        [{"path": p, "sha256": "0" * 64} for p in COMPILED_DOCUMENTS],
        [
            {"path": p, "sha256": "sha256:" + "0" * 64}
            for p in (*COMPILED_DOCUMENTS, "x.md")
        ],
        "README.md",
    ],
)
def test_malformed_compiled_document_entries_are_refused(entries):
    with pytest.raises(ValueError):
        compiled_document_entries(entries)


def test_drift_check_refuses_an_index_without_compiled_documents(tmp_path):
    (tmp_path / ".l9").mkdir()
    (tmp_path / REPO_CONTRACTS_FILE).write_text(
        json.dumps({"schema": "l9.repo-contracts/v1", "contracts": []})
    )
    with pytest.raises(ValueError):
        check_compiled_documents(tmp_path)


def test_inline_constraints_are_written_beside_the_texts_and_none_is_dropped(
    tmp_path, capsys
):
    """The pinned schema admits both; one inline entry used to hide the whole list."""
    root = _state(tmp_path)
    path = root / "product-topology.yaml"
    topology = yaml.safe_load(path.read_text())
    texts = topology["requirements"]["hard_constraints"]
    inline = {"id": "example/limit", "statement": "At most one writer."}
    topology["requirements"]["hard_constraints"] = [*texts, inline]
    path.write_text(yaml.safe_dump(topology, sort_keys=False))
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 0
    capsys.readouterr()
    written = (out / "ARCHITECTURE.md").read_text()
    assert "declares no requirements.hard_constraints" not in written
    assert '- {"id":"example/limit","statement":"At most one writer."}' in written
    for text in texts:
        assert f"- {' '.join(text.split())}" in written


@pytest.mark.parametrize("empty", ["  ", {}])
def test_a_constraint_that_states_nothing_is_said_and_not_dropped(empty):
    from l9_semantic_compiler.passes.node_docs import _constraints

    found = _constraints({"r": {"c": ["one", empty]}}, "r.c", "it")
    assert "states nothing" in str(found)
