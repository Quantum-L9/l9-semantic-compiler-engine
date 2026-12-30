"""Per-class conformance (ADR-0008): one profile and one fixture-case set per conformance class.

A node with several conformance classes (State: core, capability, runtime, adapter) declares one
fixture profile per class and one fixture-case set per class. The lock binds one coordinate per
profile ref (``resolved_product_closure.conformance_profiles``); rehearsal and the birth closure
combine the sets deterministically into one fixture IR / conformance IR and record each set,
digest-bound, under ``fixture_case_sets``. These profiles stay ``candidate_not_admitted``: the ledger
admits their ids under other bytes (``tests/test_profile_ledger.py``).

Evidence: the four candidate authoritative-state profiles of Quantum-L9/l9-conformance@e273995
(``tests/specimens/l9-conformance-e273995``) and the A10 State specimen, overlaid on temporary
copies only. Each law goes to the class its profile assigns it; each case goes to the set of its
first cited law; the State lane owns the real split.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from test_birth_closure import REVISION, _state
from test_product import (
    _CANONICAL_AUTHORITY_REVISION,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.engine.errors import InvalidRequest, UnresolvedReference
from l9_semantic_compiler.product.birth_closure import (
    BirthClosureRefused,
    compile_birth_closure,
)
from l9_semantic_compiler.product.compiler import compile_product, generate_product_lock
from l9_semantic_compiler.product.rehearsal import (
    _keyed_fixture_sets,
    combine_fixture_sets,
)

CONFORMANCE = Path(__file__).parent / "specimens" / "l9-conformance-e273995"
CLASSES = ("core", "capability", "runtime", "adapter")
PROFILES = {c: f"l9.fixture-profile/authoritative-state-{c}@1" for c in CLASSES}
PROFILE_FILES = {
    c: f"catalog/fixture-profile-authoritative-state-{c}-1.yaml" for c in CLASSES
}
FIXTURES = "fixtures/conformance/STATE_FIXTURE_CASES.yaml"
GATE_CHECKS = (
    "conformance_profile_coordinate_bound",
    "conformance_profile_artifact_current",
)

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _rebind_topology(topology_path: Path, repository_path: Path, mutate) -> None:
    """Edit the topology and re-bind the RepositorySpec to its new exact bytes."""
    topology = yaml.safe_load(topology_path.read_text())
    mutate(topology)
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    topology_path.write_bytes(raw)
    repository = yaml.safe_load(repository_path.read_text())
    repository["product_binding"]["topology"]["digest"] = _sha(raw)
    repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))


def _conformance_store(
    tmp_path: Path, roots: tuple[str, ...] = ("",)
) -> tuple[Path, str]:
    """A real git repository holding the specimen catalog under each catalog root, and its commit.

    Root ``""`` is the repository layout through e273995; ``l9_conformance/`` is the installable
    package layout from af00129, where catalog paths are relative to the package.
    """
    root = tmp_path / "l9-conformance"
    for prefix in roots:
        shutil.copytree(CONFORMANCE / "catalog", root / prefix / "catalog")
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
    }
    for args in (
        ["init", "-q"],
        ["add", "."],
        ["commit", "-q", "--no-gpg-sign", "-m", "specimen"],
    ):
        subprocess.run(["git", *args], cwd=root, env=env, check=True)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return root, sha


# ── product lock + compiler gate ─────────────────────────────────────────────


def _derived_four_class(tmp_path: Path, **lock_args):
    args = _derived_state(tmp_path, generate=False)

    def declare(topology):
        topology["conformance"]["profile_refs"] = [PROFILES[c] for c in CLASSES]

    _rebind_topology(args["topology_path"], args["repository_path"], declare)
    store, sha = _conformance_store(tmp_path)
    generate_product_lock(
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        workflow_path=args["workflow_path"],
        authority_root=args["authority_root"],
        authority_revision=_CANONICAL_AUTHORITY_REVISION,
        lock_path=args["authority_lock_path"],
        **({"conformance_root": store, "conformance_revision": sha} | lock_args),
    )
    return args, sha


def test_product_lock_binds_one_verified_profile_coordinate_per_class(tmp_path):
    args, sha = _derived_four_class(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    bindings = lock["resolved_product_closure"]["conformance_profiles"]
    lock_dir = Path(args["authority_lock_path"]).parent
    assert [b["conformance_class"] for b in bindings] == list(CLASSES)
    for cls, binding in zip(CLASSES, bindings, strict=True):
        specimen = (CONFORMANCE / PROFILE_FILES[cls]).read_bytes()
        assert binding == {
            "semantic_ref": PROFILES[cls],
            "conformance_class": cls,
            "owner_repository": "Quantum-L9/l9-conformance",
            "owner_revision": sha,
            "path": f"conformance/{Path(PROFILE_FILES[cls]).name}",
            "digest": _sha(specimen),
            "authority_status": "candidate_not_admitted",
        }
        assert (lock_dir / binding["path"]).read_bytes() == specimen
    assert _lock_failures(args) == []

    build = compile_product(**args)
    gate = build.product_manifest["resolved_manifest_gate"]
    assert all(gate[check] for check in GATE_CHECKS), gate
    # W2-3: the specimen's declared roots are unrealized; that named gap is its only one.
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved
    conformance = build.product_manifest["conformance"]
    assert conformance["resolved_profile_binding"] is None
    assert [
        b["conformance_class"] for b in conformance["resolved_profile_bindings"]
    ] == list(CLASSES)
    assert {
        b["authority_status"] for b in conformance["resolved_profile_bindings"]
    } == {"candidate_not_admitted"}


def test_a_product_without_declared_profiles_keeps_the_single_binding_shape(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert set(lock) == {"schema", "authority"}
    manifest = compile_product(**args).product_manifest
    assert "resolved_profile_bindings" not in manifest["conformance"]
    assert "conformance_profile_paths" not in manifest["provenance"]
    assert not set(GATE_CHECKS) & set(manifest["resolved_manifest_gate"])


@pytest.mark.parametrize(
    ("mutate", "failure"),
    [
        (
            lambda bs: bs[0].update(authority_status="admitted"),
            "conformance_profiles_coordinates",
        ),
        (lambda bs: bs.pop(), "conformance_profiles_coordinates"),
        (
            lambda bs: bs[1].update(conformance_class="core"),
            "conformance_profiles_coordinates",
        ),
        (
            lambda bs: bs[0].update(path="../escape.yaml"),
            "conformance_profiles_coordinates",
        ),
        (
            lambda bs: bs[2].update(digest="sha256:" + "0" * 64),
            "conformance_profiles_artifacts",
        ),
    ],
    ids=["claims_admission", "class_missing", "class_duplicated", "escapes", "stale"],
)
def test_a_tampered_profile_binding_fails_verification_and_the_gate(
    tmp_path, mutate, failure
):
    args, _ = _derived_four_class(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: mutate(lock["resolved_product_closure"]["conformance_profiles"]),
    )
    assert failure in _lock_failures(args)
    build = compile_product(**args)
    assert build.resolved is False
    assert f"authority_lock:{failure}" in build.unresolved


def test_altered_materialized_profile_bytes_are_not_current(tmp_path):
    args, _ = _derived_four_class(tmp_path)
    path = (
        Path(args["authority_lock_path"]).parent
        / "conformance"
        / Path(PROFILE_FILES["runtime"]).name
    )
    path.write_bytes(path.read_bytes() + b"\n# altered\n")
    assert "conformance_profiles_artifacts" in _lock_failures(args)


def test_a_closure_key_beyond_profile_bindings_is_not_a_derived_lock(tmp_path):
    args, _ = _derived_four_class(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["resolved_product_closure"].update(
            conformance_profile={"semantic_ref": PROFILES["core"]}
        ),
    )
    assert "resolved_product_closure_shape_not_derived" in _lock_failures(args)


def test_product_lock_refuses_a_profile_the_owner_catalog_does_not_name(tmp_path):
    args = _derived_state(tmp_path, generate=False)
    _rebind_topology(
        args["topology_path"],
        args["repository_path"],
        lambda t: t["conformance"].update(
            profile_refs=["l9.fixture-profile/authoritative-state-unknown@1"]
        ),
    )
    store, sha = _conformance_store(tmp_path)
    with pytest.raises(UnresolvedReference):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANONICAL_AUTHORITY_REVISION,
            lock_path=args["authority_lock_path"],
            conformance_root=store,
            conformance_revision=sha,
        )
    assert not Path(args["authority_lock_path"]).exists()


def test_the_packaged_catalog_layout_binds_the_same_profile_coordinates(tmp_path):
    """Regression: from af00129 the owner ships the catalog at l9_conformance/catalog/INDEX.yaml."""
    args = _derived_state(tmp_path, generate=False)
    _rebind_topology(
        args["topology_path"],
        args["repository_path"],
        lambda t: t["conformance"].update(profile_refs=[PROFILES[c] for c in CLASSES]),
    )
    store, sha = _conformance_store(tmp_path, roots=("l9_conformance/",))
    generate_product_lock(
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        workflow_path=args["workflow_path"],
        authority_root=args["authority_root"],
        authority_revision=_CANONICAL_AUTHORITY_REVISION,
        lock_path=args["authority_lock_path"],
        conformance_root=store,
        conformance_revision=sha,
    )
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    bindings = lock["resolved_product_closure"]["conformance_profiles"]
    assert [b["conformance_class"] for b in bindings] == list(CLASSES)
    for cls, binding in zip(CLASSES, bindings, strict=True):
        specimen = (CONFORMANCE / PROFILE_FILES[cls]).read_bytes()
        assert binding["digest"] == _sha(specimen)
        assert binding["authority_status"] == "candidate_not_admitted"
    assert _lock_failures(args) == []


def test_a_catalog_present_under_both_roots_is_refused_as_ambiguous(tmp_path):
    args = _derived_state(tmp_path, generate=False)
    _rebind_topology(
        args["topology_path"],
        args["repository_path"],
        lambda t: t["conformance"].update(profile_refs=[PROFILES[c] for c in CLASSES]),
    )
    store, sha = _conformance_store(tmp_path, roots=("", "l9_conformance/"))
    with pytest.raises(UnresolvedReference, match="ambiguous"):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANONICAL_AUTHORITY_REVISION,
            lock_path=args["authority_lock_path"],
            conformance_root=store,
            conformance_revision=sha,
        )
    assert not Path(args["authority_lock_path"]).exists()


def test_product_lock_refuses_a_conformance_root_without_a_revision(tmp_path):
    with pytest.raises(InvalidRequest):
        _derived_four_class(tmp_path, conformance_revision=None)


# ── fixture-case sets: pure combination ──────────────────────────────────────


def _set(cls: str, laws: list[str], cases: dict[str, list[str]], **extra) -> dict:
    return {
        "schema": "l9.fixture-ir/v1",
        "law_index": [{"law_ref": law} for law in laws],
        "fixture_cases": [
            {"id": c, "source_law_refs": refs} for c, refs in cases.items()
        ],
        "unresolved": [],
        **extra,
    }


def test_sets_combine_in_declared_class_order_and_cases_may_cite_any_class():
    sets = [
        ("core", _set("core", ["L1"], {"c1": ["L1", "L2"]})),
        ("runtime", _set("runtime", ["L2"], {"c2": ["L2"]})),
    ]
    combined, summaries, refusals = combine_fixture_sets(sets)
    assert refusals == []
    assert combined is not None
    assert [e["law_ref"] for e in combined["law_index"]] == ["L1", "L2"]
    assert [c["id"] for c in combined["fixture_cases"]] == ["c1", "c2"]
    assert combined["schema"] == "l9.fixture-ir/v1"
    assert summaries == [
        {"conformance_class": "core", "case_ids": ["c1"], "law_refs": ["L1"]},
        {"conformance_class": "runtime", "case_ids": ["c2"], "law_refs": ["L2"]},
    ]
    assert combine_fixture_sets(sets) == (combined, summaries, [])


@pytest.mark.parametrize(
    ("sets", "code"),
    [
        (
            [
                ("core", _set("core", ["L1"], {})),
                ("runtime", _set("runtime", ["L1"], {})),
            ],
            "fixture_case_set_law_duplicate",
        ),
        (
            [
                ("core", _set("core", ["L1"], {"c": ["L1"]})),
                ("runtime", _set("runtime", ["L2"], {"c": ["L2"]})),
            ],
            "fixture_case_set_case_duplicate",
        ),
        (
            [
                ("core", _set("core", ["L1"], {}, interface_surface={"a": 1})),
                ("runtime", _set("runtime", ["L2"], {}, interface_surface={"a": 2})),
            ],
            "fixture_case_sets_block_differs",
        ),
        (
            [("core", {**_set("core", [], {}), "unresolved": [{"case_ref": "x"}]})],
            "fixture_case_set_unresolved_foreign_case",
        ),
        (
            [("core", {**_set("core", [], {}), "fixture_cases": {}})],
            "fixture_case_set_malformed",
        ),
    ],
    ids=[
        "law_twice",
        "case_twice",
        "surface_differs",
        "foreign_unresolved",
        "malformed",
    ],
)
def test_combination_refuses_fail_closed(sets, code):
    combined, _, refusals = combine_fixture_sets(sets)
    assert combined is None
    assert code in {r["code"] for r in refusals}


def _keyed(entries, classes=CLASSES, profiles=tuple(PROFILES.values())):
    return {
        "required_classes": list(classes),
        "profile_refs": list(profiles),
        "fixture_case_refs": entries,
    }


def _entry(cls, profile=None):
    return {
        "conformance_class": cls,
        "profile_ref": profile or PROFILES.get(cls, "x"),
        "ref": f"urn:{cls}",
        "digest": "sha256:" + "0" * 64,
    }


@pytest.mark.parametrize(
    ("entries", "code"),
    [
        ([_entry(c) for c in CLASSES[:3]], "fixture_case_set_missing"),
        (
            [_entry(c) for c in CLASSES] + [_entry("provider")],
            "fixture_case_set_class_undeclared",
        ),
        ([_entry(c) for c in CLASSES] + [_entry("core")], "fixture_case_set_duplicate"),
        (
            [_entry(c) for c in CLASSES[:3]] + [_entry("adapter", PROFILES["core"])],
            "fixture_case_set_duplicate",
        ),
        (
            [_entry(c) for c in CLASSES[:3]]
            + [_entry("adapter", "l9.fixture-profile/other@1")],
            "fixture_case_set_profile_undeclared",
        ),
        (
            [_entry(c) for c in CLASSES[:3]]
            + [
                {k: v for k, v in _entry("adapter").items() if k != "conformance_class"}
            ],
            "fixture_case_set_class_missing",
        ),
    ],
    ids=[
        "missing",
        "undeclared",
        "duplicate_class",
        "duplicate_profile",
        "foreign_profile",
        "unkeyed",
    ],
)
def test_keyed_sets_refuse_fail_closed(entries, code):
    bound = {PROFILES[c]: c for c in CLASSES}
    sets, refusals = _keyed_fixture_sets(_keyed(entries), bound)
    assert code in {r["code"] for r in refusals}, refusals
    assert len(sets) < len(CLASSES) or refusals


def test_a_set_whose_profile_the_lock_binds_to_another_class_is_refused():
    bound = {PROFILES[c]: c for c in CLASSES} | {PROFILES["adapter"]: "runtime"}
    _, refusals = _keyed_fixture_sets(_keyed([_entry(c) for c in CLASSES]), bound)
    assert {r["code"] for r in refusals} == {"fixture_case_set_profile_class_mismatch"}


def test_keyed_sets_follow_required_classes_order():
    bound = {PROFILES[c]: c for c in CLASSES}
    sets, refusals = _keyed_fixture_sets(
        _keyed([_entry(c) for c in reversed(CLASSES)]), bound
    )
    assert refusals == []
    assert [cls for cls, _ in sets] == list(CLASSES)


# ── birth closure over the four-class State product ─────────────────────────


def _class_of_laws() -> dict[str, str]:
    owner = {}
    for cls in CLASSES:
        profile = yaml.safe_load((CONFORMANCE / PROFILE_FILES[cls]).read_text())
        owner.update({o["law_ref"]: cls for o in profile["obligations"]})
    return owner


def _four_class_state(tmp_path: Path, mutate_entries=None) -> dict:
    args = _state(tmp_path)
    root = Path(args["topology_path"]).parent
    document = yaml.safe_load((root / FIXTURES).read_text())
    owner = _class_of_laws()
    case_class = {
        c["id"]: owner[c["source_law_refs"][0]] for c in document["fixture_cases"]
    }
    repository = yaml.safe_load(args["repository_path"].read_text())
    sources = repository["source_surfaces"]["authoritative"]["state_domain"]
    entries = []
    for cls in CLASSES:
        part = {
            "schema": document["schema"],
            "interface_surface": document["interface_surface"],
            "law_index": [
                e for e in document["law_index"] if owner[e["law_ref"]] == cls
            ],
            "fixture_cases": [
                c for c in document["fixture_cases"] if case_class[c["id"]] == cls
            ],
            "unresolved": [
                u for u in document["unresolved"] if case_class[u["case_ref"]] == cls
            ],
        }
        relative = f"fixtures/conformance/STATE_FIXTURE_CASES.{cls}.yaml"
        raw = yaml.safe_dump(part, sort_keys=False).encode()
        (root / relative).write_bytes(raw)
        coordinate = f"urn:l9:state:fixtures:OperationConformance:{cls}:1.0"
        sources.append(
            {
                "path": relative,
                "semantic_role": "state_conformance_fixture_cases",
                "coordinate": coordinate,
            }
        )
        entries.append(
            {
                "conformance_class": cls,
                "profile_ref": PROFILES[cls],
                "ref": coordinate,
                "digest": _sha(raw),
            }
        )
    if mutate_entries is not None:
        mutate_entries(entries)
    args["repository_path"].write_text(yaml.safe_dump(repository, sort_keys=False))

    def declare(topology):
        topology["conformance"]["profile_refs"] = [PROFILES[c] for c in CLASSES]
        topology["conformance"]["fixture_case_refs"] = entries

    _rebind_topology(args["topology_path"], args["repository_path"], declare)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    bindings = []
    for cls in CLASSES:
        raw = (CONFORMANCE / PROFILE_FILES[cls]).read_bytes()
        relative = f"conformance/{Path(PROFILE_FILES[cls]).name}"
        (lock_path.parent / relative).parent.mkdir(exist_ok=True)
        (lock_path.parent / relative).write_bytes(raw)
        bindings.append(
            {
                "semantic_ref": PROFILES[cls],
                "conformance_class": cls,
                "owner_repository": "Quantum-L9/l9-conformance",
                "owner_revision": "e273995628b5b93f0756806087860e42693deca9",
                "path": relative,
                "digest": _sha(raw),
                "authority_status": "candidate_not_admitted",
            }
        )
    lock["resolved_product_closure"] = {"conformance_profiles": bindings}
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    return args


@pytest.fixture(scope="module")
def four_class(tmp_path_factory):
    args = _four_class_state(tmp_path_factory.mktemp("four-class"))
    return args, compile_birth_closure(source_revision=REVISION, **args)


def test_the_closure_binds_one_digest_bound_fixture_set_and_profile_per_class(
    four_class,
):
    args, built = four_class
    root = Path(args["topology_path"]).parent
    closure = json.loads(built.files["closure.json"])
    sets = closure["fixture_case_sets"]
    assert [s["conformance_class"] for s in sets] == list(CLASSES)
    original = yaml.safe_load((root / FIXTURES).read_text())
    for entry in sets:
        cls = entry["conformance_class"]
        raw = (
            root / f"fixtures/conformance/STATE_FIXTURE_CASES.{cls}.yaml"
        ).read_bytes()
        assert entry["fixture_case_digest"] == _sha(raw)
        assert entry["profile_ref"] == PROFILES[cls]
        assert entry["profile_digest"] == _sha(
            (CONFORMANCE / PROFILE_FILES[cls]).read_bytes()
        )
        assert entry["authority_status"] == "candidate_not_admitted"
    assert sorted(c for s in sets for c in s["case_ids"]) == sorted(
        c["id"] for c in original["fixture_cases"]
    )
    laws = [law for s in sets for law in s["law_refs"]]
    assert sorted(laws) == sorted(e["law_ref"] for e in original["law_index"])
    assert len(set(laws)) == len(laws)
    assert closure["authority_status"] == "candidate_not_admitted"
    assert closure["profile_refs"] == [PROFILES[c] for c in CLASSES]


def test_the_combined_conformance_ir_declares_every_class_profile(four_class):
    _, built = four_class
    ir = json.loads(built.files["conformance-ir.json"])
    fixture_ir = json.loads(built.files["fixture-ir.json"])
    assert ir["fixture_profile"] == {
        "status": "declared",
        "profile_refs": [PROFILES[c] for c in CLASSES],
    }
    assert len(ir["obligations"]) == len(fixture_ir["law_index"]) == 31
    assert [c["id"] for c in fixture_ir["fixture_cases"]] == [
        c
        for s in json.loads(built.files["closure.json"])["fixture_case_sets"]
        for c in s["case_ids"]
    ]


def test_a_declared_class_without_a_fixture_set_refuses_the_closure(tmp_path):
    args = _four_class_state(tmp_path, mutate_entries=lambda entries: entries.pop())
    with pytest.raises(BirthClosureRefused) as refused:
        compile_birth_closure(source_revision=REVISION, **args)
    codes = {r["code"] for r in refused.value.diagnostics["refusals"]}
    assert "fixture_case_set_missing" in codes
