"""G1-D: ``l9.harness-surface/v2`` declares the product files a conformance harness reads.

Quantum-L9/.github#306 adds the optional ``data_files`` to ``l9.schema/harness-surface@2``
(Semantic Foundation v3.51.0; admitted through v3.55.0 at 88f6f96c, ADR-046). The compiler:

* checks every added rule (form, existence outside the harness root without a symlink, emission);
* emits exactly the declared files into the closure's ``driver_factory.data_files``, each bound by
  the sha256 of its raw bytes, and so closes the ``harness_data_files_undeclared`` unknown;
* reads the v2 pin only for a v2 surface: a v1 closure is unchanged (``test_harness_data_files``).

Witness: l9-state@354a177, whose driver reads ``product-topology.yaml`` and the two harness
contracts at ``Path(__file__).parents[2]`` (``driver.py:56-59``). The product files are never
named here by the compiler: the test is the product, declaring them.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
import yaml
from test_harness_data_files import REVISION, SPECIMEN, _prepared  # noqa: E402

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.driver_factory import (
    DATA_FILES_UNDECLARED,
    declared_harness_data_files,
)
from l9_semantic_compiler.passes.harness_surface import (
    HARNESS_SURFACE_SCHEMA_V2,
    harness_surface_violations,
)
from l9_semantic_compiler.product.birth_closure import (
    HARNESS_SURFACE_V2_KEY,
    bound_harness_surface_v2,
    bound_schemas,
)

SURFACE = "contracts/STATE_HARNESS_SURFACE.yaml"
HARNESS_ROOT = "src/l9_state_conformance_harness"
DATA_FILES = [
    "product-topology.yaml",
    "contracts/STATE_HARNESS_SURFACE.yaml",
    "contracts/STATE_HARNESS_CONTRACTS.yaml",
]
FORM = "data_files_are_unique_repository_relative_posix_paths_that_name_a_file_and_never_escape_the_repository"
EXISTS = (
    "every_data_file_names_an_existing_regular_product_file_that_is_not_a_symlink_lies_outside_"
    "the_harness_root_and_is_bound_by_the_sha256_of_its_raw_bytes_at_realization"
)
EMITTED = "only_declared_data_files_are_emitted_and_no_data_file_is_inferred"


def _sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _v2_schema() -> dict:
    _, schema = bound_harness_surface_v2()
    return schema


def _v2_surface(data_files=None) -> dict:
    doc = yaml.safe_load((SPECIMEN / SURFACE).read_text())
    doc["schema"] = HARNESS_SURFACE_SCHEMA_V2
    doc["data_files"] = list(DATA_FILES if data_files is None else data_files)
    return doc


_EXTRACTED: dict[str, Path] = {}


@pytest.fixture(scope="module", autouse=True)
def _extracted(tmp_path_factory):
    # The specimen's src/ (the harness code) lives in source.tar.gz; rule checks need it.
    _EXTRACTED["root"] = _prepared(tmp_path_factory.mktemp("g1d-product"))


_DEFAULT = object()


def _violations(doc, root=_DEFAULT, harness_root=HARNESS_ROOT, **kw):
    if root is _DEFAULT:
        root = _EXTRACTED["root"]
    return harness_surface_violations(
        doc,
        _v2_schema(),
        repo_root=root,
        interface_actions=[],
        harness_root=harness_root,
        **kw,
    )


def _rules(violations) -> set[str]:
    return {v["rule"] for v in violations}


# --- the candidate pin -------------------------------------------------------------------------


def test_the_v2_pin_is_byte_exact_and_candidate():
    record, schema = bound_harness_surface_v2()
    pin = record["schemas"][HARNESS_SURFACE_V2_KEY]
    raw = (
        Path(__file__).resolve().parents[1]
        / "src/l9_semantic_compiler/resources/conformance"
        / pin["path"]
    ).read_bytes()
    blob = hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()
    assert blob == pin["git_blob_sha1"]
    assert _sha256(raw) == pin["digest"]
    # SCE-REPIN: admitted through v3.55.0 at 88f6f96c (ADR-046:50); the bytes are unchanged.
    assert record["authority_status"] == "admitted"
    assert record["source"]["revision"] == "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
    assert record["source"]["release"] == "v3.55.0"
    assert schema["artifact_id"] == "l9.schema/harness-surface@2"
    assert schema["properties"]["schema"]["const"] == HARNESS_SURFACE_SCHEMA_V2
    # Every declared rule has a check, so none is silently skipped.
    assert _violations(_v2_surface()) == []


def test_bound_schemas_stay_v1_and_the_rehearsal_adds_v2():
    from l9_semantic_compiler.product.birth_closure import rehearsal_schemas

    _, schemas = bound_schemas()
    assert HARNESS_SURFACE_V2_KEY not in schemas
    both = rehearsal_schemas(schemas)
    assert (
        both["harness_surface"]["properties"]["schema"]["const"]
        == "l9.harness-surface/v1"
    )
    assert (
        both[HARNESS_SURFACE_V2_KEY]["properties"]["schema"]["const"]
        == HARNESS_SURFACE_SCHEMA_V2
    )


# --- v1 compatibility --------------------------------------------------------------------------


def test_v1_surface_is_still_valid_under_v1():
    _, schemas = bound_schemas()
    doc = yaml.safe_load((SPECIMEN / SURFACE).read_text())
    assert (
        harness_surface_violations(
            doc,
            schemas["harness_surface"],
            repo_root=_EXTRACTED["root"],
            interface_actions=[],
        )
        == []
    )


def test_v1_surface_may_not_declare_data_files():
    _, schemas = bound_schemas()
    doc = yaml.safe_load((SPECIMEN / SURFACE).read_text())
    doc["data_files"] = ["product-topology.yaml"]
    assert (
        harness_surface_violations(
            doc, schemas["harness_surface"], repo_root=SPECIMEN, interface_actions=[]
        )
        != []
    )


# --- rule checks: positive and negative witnesses ----------------------------------------------


def test_the_state_declaration_passes_every_v2_rule():
    assert _violations(_v2_surface()) == []


@pytest.mark.parametrize(
    "bad",
    [
        "/etc/passwd",
        "../outside.yaml",
        "contracts/../../outside.yaml",
        "./product-topology.yaml",
        "contracts\\STATE_HARNESS_CONTRACTS.yaml",
        "contracts/",
        "",
    ],
)
def test_malformed_paths_are_refused(bad):
    # An empty string is already refused by the shape check; every other form by the rule.
    assert _rules(_violations(_v2_surface(DATA_FILES + [bad]))) & {FORM, "shape"}


def test_duplicate_paths_are_refused():
    violations = _violations(_v2_surface(DATA_FILES + [DATA_FILES[0]]))
    assert any(v["rule"] == FORM and "not unique" in v["detail"] for v in violations)


def test_a_nonexistent_file_is_refused():
    assert EXISTS in _rules(_violations(_v2_surface(["contracts/NO_SUCH_FILE.yaml"])))


def test_a_directory_is_refused():
    assert EXISTS in _rules(_violations(_v2_surface(["contracts/schemas"])))


def test_a_file_inside_the_harness_root_is_refused():
    violations = _violations(_v2_surface(DATA_FILES), harness_root="contracts")
    assert any(
        v["rule"] == EXISTS and "inside the harness root" in v["detail"]
        for v in violations
    )


def test_a_symlinked_file_is_refused(tmp_path):
    root = tmp_path / "product"
    shutil.copytree(_EXTRACTED["root"], root, symlinks=True)
    (root / "linked.yaml").symlink_to(root / "contracts/STATE_HARNESS_CONTRACTS.yaml")
    (root / "linkdir").symlink_to(root / "contracts", target_is_directory=True)
    for path in ("linked.yaml", "linkdir/STATE_HARNESS_CONTRACTS.yaml"):
        violations = _violations(_v2_surface([path]), root=root)
        assert any(
            v["rule"] == EXISTS and "symlink" in v["detail"] for v in violations
        ), path


def test_existence_fails_closed_without_the_product_or_harness_root():
    assert EXISTS in _rules(_violations(_v2_surface(), root=None))
    assert EXISTS in _rules(_violations(_v2_surface(), harness_root=None))
    # Nothing declared: nothing to decide, so this rule demands no evidence.
    assert EXISTS not in _rules(
        _violations(_v2_surface([]), root=None, harness_root=None)
    )


def test_a_pattern_is_never_a_data_file():
    assert EMITTED in _rules(_violations(_v2_surface(["contracts/*.yaml"])))


def test_emission_must_equal_the_declaration():
    assert _violations(_v2_surface(), emitted_data_files=DATA_FILES) == []
    extra = _violations(
        _v2_surface(), emitted_data_files=DATA_FILES + ["invariants.yaml"]
    )
    assert any(v["rule"] == EMITTED and "not declared" in v["detail"] for v in extra)
    missing = _violations(_v2_surface(), emitted_data_files=DATA_FILES[:1])
    assert any(v["rule"] == EMITTED and "not emitted" in v["detail"] for v in missing)


# --- the emitter -------------------------------------------------------------------------------


def _product_with_v2_surface(
    tmp_path: Path, data_files=None
) -> tuple[Path, dict, dict]:
    root = tmp_path / "product"
    shutil.copytree(SPECIMEN, root)
    raw = yaml.safe_dump(_v2_surface(data_files), sort_keys=False).encode()
    (root / SURFACE).write_bytes(raw)
    topology = yaml.safe_load((root / "product-topology.yaml").read_text())
    topology["conformance"]["harness_surface_ref"]["digest"] = _sha256(raw)
    repository = yaml.safe_load((root / "repository-spec.yaml").read_text())
    return root, topology, repository


def test_v2_emits_exactly_the_declared_files_and_closes_the_unknown(tmp_path):
    root, topology, repository = _product_with_v2_surface(tmp_path)
    entries, unknowns = declared_harness_data_files(
        topology, repository, root, HARNESS_ROOT
    )
    assert entries == [
        {"path": p, "sha256": _sha256((root / p).read_bytes())}
        for p in sorted(DATA_FILES)
    ]
    assert unknowns == []


def test_v2_emission_binds_current_bytes(tmp_path):
    root, topology, repository = _product_with_v2_surface(tmp_path)
    (root / "contracts/STATE_HARNESS_CONTRACTS.yaml").write_bytes(b"changed: true\n")
    entries, _ = declared_harness_data_files(topology, repository, root, HARNESS_ROOT)
    by_path = {e["path"]: e["sha256"] for e in entries}
    assert by_path["contracts/STATE_HARNESS_CONTRACTS.yaml"] == _sha256(
        b"changed: true\n"
    )


def test_v2_emitter_refuses_rather_than_skips(tmp_path):
    root, topology, repository = _product_with_v2_surface(
        tmp_path, ["contracts/NO_SUCH.yaml"]
    )
    with pytest.raises(SemanticCompilerError):
        declared_harness_data_files(topology, repository, root, HARNESS_ROOT)
    root2, topology2, repository2 = _product_with_v2_surface(
        tmp_path / "b", ["../x.yaml"]
    )
    with pytest.raises(SemanticCompilerError):
        declared_harness_data_files(topology2, repository2, root2, HARNESS_ROOT)


def test_a_v2_surface_with_a_mismatched_digest_declares_no_data_file(tmp_path):
    # SCE-HSV2 negative: a v2 surface is trusted only through its bound raw-bytes digest. With
    # the digest mismatched, none of its data_files is emitted and the undeclared-files unknown
    # stays open: the declaration is never read past the digest that binds it.
    root, topology, repository = _product_with_v2_surface(tmp_path)
    topology["conformance"]["harness_surface_ref"]["digest"] = "sha256:" + "0" * 64
    entries, unknowns = declared_harness_data_files(
        topology, repository, root, HARNESS_ROOT
    )
    assert entries == []
    assert [u["code"] for u in unknowns] == [DATA_FILES_UNDECLARED]


def test_v1_emitter_is_unchanged():
    topology = yaml.safe_load((SPECIMEN / "product-topology.yaml").read_text())
    repository = yaml.safe_load((SPECIMEN / "repository-spec.yaml").read_text())
    entries, unknowns = declared_harness_data_files(
        topology, repository, SPECIMEN, HARNESS_ROOT
    )
    assert [e["path"] for e in entries] == [SURFACE]
    assert [u["code"] for u in unknowns] == [DATA_FILES_UNDECLARED]


def _declare_v2(root: Path, data_files) -> None:
    """The product upgrading its surface to v2: rebind the surface and topology digests."""
    from l9_semantic_compiler.engine.loader import load_document  # noqa: PLC0415

    raw = yaml.safe_dump(
        {
            **yaml.safe_load((root / SURFACE).read_text()),
            "schema": HARNESS_SURFACE_SCHEMA_V2,
            "data_files": list(data_files),
        },
        sort_keys=False,
    ).encode()
    (root / SURFACE).write_bytes(raw)
    text = (root / "product-topology.yaml").read_text()
    old = yaml.safe_load(text)["conformance"]["harness_surface_ref"]["digest"]
    (root / "product-topology.yaml").write_text(text.replace(old, _sha256(raw)))
    spec = (root / "repository-spec.yaml").read_text()
    old_t = yaml.safe_load(spec)["product_binding"]["topology"]["digest"]
    new_t = load_document(root / "product-topology.yaml").digest
    (root / "repository-spec.yaml").write_text(spec.replace(old_t, new_t))


# --- birth-closure on a State copy declaring v2 ------------------------------------------------


@pytest.fixture(scope="module")
def built_v2(tmp_path_factory) -> tuple[Path, Path]:
    base = tmp_path_factory.mktemp("g1d")
    root = _prepared(base)
    _declare_v2(root, DATA_FILES)
    out = base / "out"
    code = main(
        [
            "birth-closure",
            "--output-dir",
            str(out),
            "--source-root",
            str(root),
            "--source-revision",
            REVISION,
        ]
    )
    assert code == 0, (
        (out / "birth-requirements.json").read_text() if out.exists() else code
    )
    return root, out


def test_the_state_v2_closure_carries_every_declared_data_file(built_v2):
    root, out = built_v2
    closure = json.loads((out / "conformance/closure.json").read_text())
    factory = closure["driver_factory"]
    assert factory["harness_root"] == HARNESS_ROOT
    assert factory["data_files"] == [
        {"path": p, "sha256": _sha256((root / p).read_bytes())}
        for p in sorted(DATA_FILES)
    ]
    pin = closure["schema_binding"]["schemas"][HARNESS_SURFACE_V2_KEY]
    assert pin["ref"] == HARNESS_SURFACE_SCHEMA_V2
    assert pin["authority_status"] == "admitted"
    assert pin["source"]["revision"] == "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
    assert closure["authority_status"] == "candidate_not_admitted"


def test_the_state_v2_requirements_record_no_undeclared_unknown(built_v2):
    _, out = built_v2
    requirements = json.loads((out / "birth-requirements.json").read_text())
    assert requirements["conformance"]["unknowns"] == []


def test_two_v2_closures_are_byte_identical(built_v2, tmp_path):
    root, out = built_v2
    again = tmp_path / "again"
    assert (
        main(
            [
                "birth-closure",
                "--output-dir",
                str(again),
                "--source-root",
                str(root),
                "--source-revision",
                REVISION,
            ]
        )
        == 0
    )
    assert (out / "conformance/closure.json").read_bytes() == (
        again / "conformance/closure.json"
    ).read_bytes()


def _birth_closure(root: Path, out: Path) -> int:
    return main(
        [
            "birth-closure",
            "--output-dir",
            str(out),
            "--source-root",
            str(root),
            "--source-revision",
            REVISION,
        ]
    )


def test_a_v2_surface_whose_bytes_drift_from_its_digest_refuses_the_closure(
    tmp_path, capsys
):
    # SCE-HSV2 negative: the surface bytes change after the topology bound their digest, so
    # the declared data_files cannot be trusted. The closure is refused, never built without them.
    root = _prepared(tmp_path)
    _declare_v2(root, DATA_FILES)
    (root / SURFACE).write_bytes((root / SURFACE).read_bytes() + b"# drift\n")
    out = tmp_path / "out"
    assert _birth_closure(root, out) == 2
    assert not (out / "conformance/closure.json").exists()
    refusals = yaml.safe_load(capsys.readouterr().out)["diagnostics"]["refusals"]
    assert {(r["code"], r["field"]) for r in refusals} == {
        ("product_file_digest_mismatch", "harness_surface")
    }


def test_a_v2_declared_but_absent_data_file_refuses_the_closure(tmp_path, capsys):
    # SCE-HSV2 negative: a declared data file the product does not carry is refused, not skipped.
    root = _prepared(tmp_path)
    _declare_v2(root, [*DATA_FILES, "contracts/NOT_IN_THE_PRODUCT.yaml"])
    out = tmp_path / "out"
    assert _birth_closure(root, out) == 2
    assert not (out / "conformance/closure.json").exists()
    refusals = yaml.safe_load(capsys.readouterr().out)["diagnostics"]["refusals"]
    assert [(r["code"], r["stage"]) for r in refusals] == [(EXISTS, "harness_surface")]
    assert "contracts/NOT_IN_THE_PRODUCT.yaml" in refusals[0]["detail"]


def test_a_v2_symlinked_data_file_refuses_the_closure(tmp_path):
    root = _prepared(tmp_path)
    (root / "contracts/LINKED.yaml").symlink_to(
        root / "contracts/STATE_HARNESS_CONTRACTS.yaml"
    )
    _declare_v2(root, ["contracts/LINKED.yaml"])
    out = tmp_path / "out"
    assert (
        main(
            [
                "birth-closure",
                "--output-dir",
                str(out),
                "--source-root",
                str(root),
                "--source-revision",
                REVISION,
            ]
        )
        == 2
    )
    assert not (out / "conformance/closure.json").exists()
