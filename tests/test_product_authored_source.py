"""CNV-17 (C1 SCE-PROVENANCE): product-authored source provenance in ``repository_structure_realized``.

Foundation candidate Quantum-L9/.github#359 (head 621fe7c) proposes
``artifact_model.yaml#artifacts.product_authored_source``. These tests build throwaway git
repositories and check that, now the class is admitted (Semantic Foundation v3.57.0, admission commit
f2e8d0a5) or under the pending-admission gate, ``declared_root_failures``:

* provenances a State-shaped product's hand-authored contracts/, src/ and tests/ files by their
  committed raw bytes at the commit bound to the topology digest (positive);
* still fails ``unprovenanced_root`` for an untracked file, a file whose bytes differ from the commit,
  an unbound topology, a malformed root grammar, or a file in two roles (negatives);
* never provenances a directory the owner did not declare as a root;
* is exactly v1 without the gate whenever the admission record says pending (monkeypatched).

The repositories are built with git itself; nothing outside ``tmp_path`` is written.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.errors import InvalidRequest
from l9_semantic_compiler.passes.product_authored_source import (
    ADMISSION,
    ADMITTED,
    PENDING,
    PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE,
    ROLES,
    admission_record,
    bound_commit,
    product_authored_active,
    product_authored_records,
    root_grammar_violations,
)
from l9_semantic_compiler.product.compiler import (
    _declared_root_files,
    declared_root_failures,
)

GATE = PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE
TOPOLOGY = "product-topology.yaml"
FILES = {
    TOPOLOGY: "schema: l9.product-topology/v1\nproduct: {id: l9.example}\n",
    "contracts/OPERATION_SEMANTICS.yaml": "operations:\n- id: example.create\n",
    "src/example/service.py": "def serve():\n    return 1\n",
    "tests/test_service.py": "def test_serve():\n    assert True\n",
}
ROOTS = {
    "semantic_roots": ["contracts/"],
    "implementation_roots": ["src/"],
    "validation_roots": ["tests/"],
}


def _git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "witness",
        "GIT_AUTHOR_EMAIL": "witness@invalid",
        "GIT_COMMITTER_NAME": "witness",
        "GIT_COMMITTER_EMAIL": "witness@invalid",
        "GIT_AUTHOR_DATE": "2026-12-10T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-12-10T00:00:00Z",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _product(tmp_path: Path, files=None, roots=None, *, pack: bool = False):
    """A committed State-shaped product and its RepositorySpec (as a dict)."""
    repo = tmp_path / "product"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for rel, text in (FILES if files is None else files).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "hand-authored product")
    if pack:
        _git(repo, "gc", "-q")
    spec = {
        "repository": {"id": "l9.example.repository"},
        "product_binding": {
            "topology": {
                "source_path": TOPOLOGY,
                "digest": _sha((repo / TOPOLOGY).read_bytes()),
            }
        },
        "repository_structure": dict(ROOTS if roots is None else roots),
    }
    return repo, spec


def _records(repo: Path, spec: dict) -> dict:
    return product_authored_records(
        spec, repo, _declared_root_files(spec["repository_structure"], repo), set()
    )


# --- admission is data ---------------------------------------------------------------------------


ADMITTED_SUBJECT = {
    "vocabulary_terms": ["product_authored_source"],
    "canonical_sources": ["l9.source/artifact-model@1"],
    "subject_digest": "sha256:28c9e9dfcf64a35c7d529489aef11fc0db7b8b2818f649325c0661b8d917584a",
}


def test_the_class_is_admitted_and_bound_to_the_candidate():
    record = admission_record()
    assert record["status"] == ADMITTED
    assert record["admitted_subject"] == ADMITTED_SUBJECT
    # The admitted subject is the candidate's subject 2, unchanged.
    assert record["admitted_subject"] == record["candidate"]["subject"]
    candidate = record["candidate"]
    # The combined v3.57.0 release candidate carries CNV-17 as subject 2.
    assert candidate["repository"] == "Quantum-L9/.github"
    assert candidate["pull_request"] == "369"
    assert candidate["revision"] == "d8ad1454894df20046941ca3c7f4dc93a0ca067a"
    assert candidate["release"] == "v3.57.0"
    assert candidate["subject"]["subject_digest"] == (
        "sha256:28c9e9dfcf64a35c7d529489aef11fc0db7b8b2818f649325c0661b8d917584a"
    )
    assert candidate["subject"]["vocabulary_terms"] == ["product_authored_source"]
    assert candidate["subject"]["canonical_sources"] == ["l9.source/artifact-model@1"]
    # Its ledgers are the #359 registration.diff post-images (blob ids from that diff's index lines).
    assert candidate["ledgers"]["semantics/artifact_model.yaml"]["git_blob_sha1"] == (
        "8fc7018f228ca127d5b32f774e337d21466131f6"
    )
    assert candidate["ledgers"]["semantics/vocabulary.yaml"]["git_blob_sha1"] == (
        "768cb353cca322d6e9ca916a5854c1909c1cea8e"
    )
    assert candidate["origin"]["pull_request"] == "359"
    assert candidate["origin"]["revision"] == "621fe7c29e803ae247962dc0fca5aa3c6a2e6ea3"


def test_admitted_applies_without_the_gate_and_an_unknown_gate_is_refused():
    assert product_authored_active() is True
    assert product_authored_active(GATE) is True
    with pytest.raises(InvalidRequest):
        product_authored_active("l9.semantic-compiler.gate/something-else@1")


def test_pending_without_the_gate_is_inactive_and_an_unknown_gate_is_refused(
    monkeypatch,
):
    monkeypatch.setitem(ADMISSION, "status", PENDING)
    assert product_authored_active() is False
    assert product_authored_active(GATE) is True
    with pytest.raises(InvalidRequest):
        product_authored_active("l9.semantic-compiler.gate/something-else@1")


def test_admission_is_the_one_switch(tmp_path, monkeypatch):
    # The flip admission makes: status `admitted` applies the class with no gate, everywhere.
    repo, spec = _product(tmp_path)
    monkeypatch.setitem(ADMISSION, "status", PENDING)
    assert product_authored_active() is False
    assert len(declared_root_failures(spec, repo)) == 3
    monkeypatch.setitem(ADMISSION, "status", ADMITTED)
    assert product_authored_active() is True
    assert declared_root_failures(spec, repo) == []
    # A malformed status is refused, never read as either state.
    monkeypatch.setitem(ADMISSION, "status", "maybe")
    with pytest.raises(InvalidRequest):
        product_authored_active()


def test_the_admission_record_is_returned_as_a_copy():
    record = admission_record()
    record["status"] = PENDING
    record["admitted_subject"]["subject_digest"] = "sha256:" + "0" * 64
    assert admission_record()["status"] == ADMITTED
    assert admission_record()["admitted_subject"] == ADMITTED_SUBJECT


# --- positive ------------------------------------------------------------------------------------


@pytest.mark.parametrize("pack", [False, True], ids=["loose", "packed"])
def test_a_state_shaped_product_with_attested_roots_is_realized(tmp_path, pack):
    repo, spec = _product(tmp_path, pack=pack)
    assert declared_root_failures(spec, repo, product_authored_gate=GATE) == []
    records = _records(repo, spec)
    commit = _git(repo, "rev-parse", "HEAD").strip()
    assert {p: r["role"] for p, r in records.items()} == {
        "contracts/OPERATION_SEMANTICS.yaml": "semantic_contract",
        "src/example/service.py": "implementation",
        "tests/test_service.py": "verification",
    }
    record = records["src/example/service.py"]
    assert record == {
        "class": "product_authored_source",
        "repository": "l9.example.repository",
        "commit": commit,
        "product_topology_digest": spec["product_binding"]["topology"]["digest"],
        "path": "src/example/service.py",
        "digest": _sha(FILES["src/example/service.py"].encode()),
        "role": "implementation",
        "declared_by": "repository_structure.implementation_roots:src/",
    }


def test_a_compiler_attested_path_is_never_product_authored(tmp_path):
    repo, spec = _product(tmp_path)
    files = _declared_root_files(spec["repository_structure"], repo)
    records = product_authored_records(spec, repo, files, {"src/example/service.py"})
    assert "src/example/service.py" not in records
    assert "tests/test_service.py" in records


# --- v1 unchanged --------------------------------------------------------------------------------


def test_admitted_without_the_gate_a_hand_authored_product_is_realized(tmp_path):
    repo, spec = _product(tmp_path)
    assert declared_root_failures(spec, repo) == []
    assert declared_root_failures(spec, repo, product_authored_gate=None) == []


def test_pending_without_the_gate_a_hand_authored_product_is_still_unprovenanced(
    tmp_path, monkeypatch
):
    monkeypatch.setitem(ADMISSION, "status", PENDING)
    repo, spec = _product(tmp_path)
    expected = [
        "unprovenanced_root:contracts/",
        "unprovenanced_root:src/",
        "unprovenanced_root:tests/",
    ]
    assert declared_root_failures(spec, repo) == expected
    assert declared_root_failures(spec, repo, product_authored_gate=None) == expected


def test_without_declared_roots_nothing_is_judged_either_way(tmp_path):
    repo, spec = _product(tmp_path, roots={})
    assert declared_root_failures(spec, repo) == []
    assert declared_root_failures(spec, repo, product_authored_gate=GATE) == []
    assert _records(repo, spec) == {}


def test_other_reasons_are_unchanged_under_the_gate(tmp_path):
    repo, spec = _product(tmp_path)
    spec["repository_structure"]["implementation_roots"] = ["missing/"]
    (repo / "empty").mkdir()
    spec["repository_structure"]["validation_roots"] = ["empty/"]
    assert declared_root_failures(spec, repo, product_authored_gate=GATE) == [
        "missing_root:missing/",
        "empty_root:empty/",
    ]


# --- negatives -----------------------------------------------------------------------------------


def test_an_untracked_file_still_fails(tmp_path):
    repo, spec = _product(tmp_path)
    (repo / "src/example/extra.py").write_text("VALUE = 2\n")
    assert declared_root_failures(spec, repo, product_authored_gate=GATE) == [
        "unprovenanced_root:src/"
    ]
    assert "src/example/extra.py" not in _records(repo, spec)


def test_a_digest_mismatch_still_fails(tmp_path):
    # The working bytes are no longer the committed bytes, so no record matches them.
    repo, spec = _product(tmp_path)
    (repo / "contracts/OPERATION_SEMANTICS.yaml").write_text("operations: []\n")
    assert declared_root_failures(spec, repo, product_authored_gate=GATE) == [
        "unprovenanced_root:contracts/"
    ]


def test_an_unbound_topology_decides_nothing(tmp_path):
    repo, spec = _product(tmp_path)
    spec["product_binding"]["topology"]["digest"] = "sha256:" + "0" * 64
    assert bound_commit(spec, repo) is None
    assert len(declared_root_failures(spec, repo, product_authored_gate=GATE)) == 3


def test_a_directory_that_is_not_a_git_repository_decides_nothing(tmp_path):
    repo = tmp_path / "plain"
    for rel, text in FILES.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    spec = {
        "product_binding": {
            "topology": {
                "source_path": TOPOLOGY,
                "digest": _sha((repo / TOPOLOGY).read_bytes()),
            }
        },
        "repository_structure": dict(ROOTS),
    }
    assert len(declared_root_failures(spec, repo, product_authored_gate=GATE)) == 3


def _nested(tmp_path: Path, repo: Path) -> tuple[Path, Path]:
    outer = tmp_path / "outer"
    inner = outer / "payloads/product"
    shutil.copytree(repo, inner, ignore=shutil.ignore_patterns(".git"))
    _git(outer, "init", "-q", "-b", "main")
    return outer, inner


def test_a_product_in_a_subfolder_is_attested_by_the_enclosing_commit(tmp_path):
    repo, spec = _product(tmp_path)
    outer, inner = _nested(tmp_path, repo)
    # Inside a repository and committed by none of its commits: still unprovenanced.
    assert _records(inner, spec) == {}
    _git(outer, "add", "-A")
    _git(outer, "commit", "-q", "-m", "payload")
    assert declared_root_failures(spec, inner) == []
    own, enclosing = _records(repo, spec), _records(inner, spec)
    assert {p: r["digest"] for p, r in own.items()} == {
        p: r["digest"] for p, r in enclosing.items()
    }
    # The record names where in the committed tree its paths start, only when they do not start at it.
    assert {r["repository_subtree"] for r in enclosing.values()} == {"payloads/product"}
    assert not any("repository_subtree" in r for r in own.values())
    # F-236-1: the enclosing commit is never put beside the product's own repository id.
    assert not any("repository" in r for r in enclosing.values())
    assert all(r["repository"] == spec["repository"]["id"] for r in own.values())
    # The enclosing repository attests committed bytes only, as an own repository does.
    (inner / "src/example/service.py").write_text("def serve():\n    return 2\n")
    assert declared_root_failures(spec, inner) == ["unprovenanced_root:src/"]


@pytest.mark.parametrize("broken", ["non-text file", "non-text HEAD", "unreadable"])
def test_a_checkout_that_cannot_be_read_attests_nothing(tmp_path, monkeypatch, broken):
    """F-236-3: a parent directory's ``.git`` is not this product's to fail on."""
    repo, spec = _product(tmp_path)
    outer = tmp_path / "outer"
    inner = outer / "product"
    shutil.copytree(repo, inner, ignore=shutil.ignore_patterns(".git"))
    if broken == "non-text file":
        (outer / ".git").write_bytes(b"\xff\xfe\x00")
    else:
        (outer / ".git/objects").mkdir(parents=True)
        (outer / ".git/HEAD").write_bytes(b"\xff\xfe\x00")
    if broken == "unreadable":
        read = Path.read_text

        def refuse(path, *args, **kwargs):
            if path == outer / ".git/HEAD":
                raise PermissionError(13, "Permission denied", str(path))
            return read(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", refuse)
    assert bound_commit(spec, inner) is None
    assert len(declared_root_failures(spec, inner)) == 3


def test_objects_borrowed_through_several_stores_are_read(tmp_path):
    """F-236-4: a shared clone of a shared clone holds no object of its own."""
    repo, spec = _product(tmp_path)
    source = repo
    for name in ("one", "two", "three"):
        clone = tmp_path / name
        _git(tmp_path, "clone", "-q", "--shared", str(source), str(clone))
        assert _records(clone, spec) == _records(repo, spec) != {}
        source = clone


def test_an_undeclared_root_is_never_provenanced(tmp_path):
    # docs/ is committed but declared by no root, so no record names it.
    files = {**FILES, "docs/NOTES.md": "notes\n"}
    repo, spec = _product(tmp_path, files=files)
    records = _records(repo, spec)
    assert not any(path.startswith("docs/") for path in records)
    # Declaring it under a group the grammar does not map gives it no role either.
    spec["repository_structure"]["documentation_roots"] = ["docs/"]
    assert not any(path.startswith("docs/") for path in _records(repo, spec))


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param("/src/", id="absolute"),
        pytest.param("../src/", id="parent"),
        pytest.param("src\\", id="backslash"),
        pytest.param("src//x/", id="empty-segment"),
        pytest.param("", id="empty"),
        pytest.param(7, id="not-a-string"),
    ],
)
def test_a_malformed_root_grammar_provenances_nothing(tmp_path, bad):
    repo, spec = _product(tmp_path)
    spec["repository_structure"]["validation_roots"] = ["tests/", bad]
    violations = root_grammar_violations(spec["repository_structure"])
    assert violations and violations[0].startswith("validation_roots[1]")
    assert _records(repo, spec) == {}


def test_a_root_group_that_is_not_a_list_violates_the_grammar():
    assert root_grammar_violations({"semantic_roots": "contracts/"}) == [
        "semantic_roots: not a list"
    ]
    assert root_grammar_violations({}) == []
    assert set(ROLES) == {"semantic_roots", "implementation_roots", "validation_roots"}


def test_a_file_in_two_roles_is_unprovenanced(tmp_path):
    repo, spec = _product(tmp_path)
    spec["repository_structure"]["validation_roots"] = ["tests/", "src/"]
    records = _records(repo, spec)
    assert "src/example/service.py" not in records
    assert "unprovenanced_root:src/" in declared_root_failures(
        spec, repo, product_authored_gate=GATE
    )


def test_a_repository_authored_claim_provenances_nothing(tmp_path):
    # A hand-written claim list with the true digest is just another file, never provenance.
    repo, spec = _product(tmp_path)
    (repo / "src/example/extra.py").write_text("VALUE = 2\n")
    claim = {"path": "src/example/extra.py", "digest": _sha(b"VALUE = 2\n")}
    (repo / "provenance-claims.yaml").write_text(
        f"claims:\n- path: {claim['path']}\n  digest: {claim['digest']}\n"
    )
    assert "src/example/extra.py" not in _records(repo, spec)
    assert declared_root_failures(spec, repo, product_authored_gate=GATE) == [
        "unprovenanced_root:src/"
    ]
