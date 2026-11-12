"""Stage 8 lowering (ruling L1) and law-source verification (ruling (i)), on synthetic inputs."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from test_fixture_ir import SCHEMA as FIXTURE_SCHEMA
from test_fixture_ir import FixtureEvidence

from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.passes.fixture_ir import fixture_ir_violations
from l9_semantic_compiler.passes.fixture_lowering import lower_fixture_ir

CLOSURE = "sha256:" + "1" * 64
AUTHORITY = "Quantum-L9/.github@" + "2" * 40
LAW_FILE = "laws/invariants.yaml"
LAW_COORD = "urn:example:product:counter/invariants.yaml"

MANIFEST = {
    "product": {"id": "urn:example:product:counter"},
    "interfaces": {
        "actions": [
            {
                "id": "counter.create",
                "contract_ref": "urn:example:CounterCreate:1",
                "result_contract_ref": "urn:example:CounterReceipt:1",
                "effect_class": "state_mutation",
            },
            {
                "id": "counter.get",
                "contract_ref": "urn:example:CounterRead:1",
                "result_contract_ref": "urn:example:CounterValue:1",
                "effect_class": "read_observation",
            },
        ],
        "forbidden_actions": ["counter.hard_delete"],
    },
}
SURFACE = {
    "schema": "l9.harness-surface/v1",
    "product_ref": "urn:example:product:counter",
    "owner": "urn:example:owner",
    "harness_controls": [],
    "harness_observations": [
        {
            "observation_ref": "urn:example:harness:receipt-count",
            "result_contract_ref": "urn:example:harness:ReceiptCount:1",
            "implementation_ref": "tests/harness/receipts.py::count",
        }
    ],
}
LAW_SOURCE = {
    "revision": "urn:example:rev:1",
    "invariants": [
        {
            "id": "urn:example:law:create-starts-at-zero",
            "statement": "A committed create yields value zero.",
            "verification_class": "fixture_replay",
        }
    ],
}
CASES = [
    {
        "id": "create_starts_at_zero",
        "disposition": "executable",
        "source_law_refs": ["urn:example:law:create-starts-at-zero"],
        "given": {"steps": []},
        "when": {
            "mode": "single",
            "operation": "counter.create",
            "request": {"counter_id": "c1", "operation_id": "op.1"},
        },
        "expect": {
            "observations": [],
            "assertions": [
                {
                    "id": "zero",
                    "law_ref": "urn:example:law:create-starts-at-zero",
                    "target": {"kind": "step", "ref": "when", "path": "value"},
                    "predicate": "equals",
                    "operand": 0,
                }
            ],
        },
        "provenance": {"derived_from": "law_index", "derivation_ref": "urn:example:x"},
    }
]


def _repo(
    tmp_path: Path, law_source=LAW_SOURCE, coordinate=LAW_COORD
) -> tuple[dict, Path]:
    raw = yaml.safe_dump(law_source, sort_keys=False).encode()
    (tmp_path / "laws").mkdir()
    (tmp_path / LAW_FILE).write_bytes(raw)
    entry = {"path": LAW_FILE, "semantic_role": "invariants"}
    if coordinate:
        entry["coordinate"] = coordinate
    return {"source_surfaces": {"authoritative": {"laws": [entry]}}}, tmp_path


def _document(tmp_path: Path, **extra) -> dict:
    raw = (tmp_path / LAW_FILE).read_bytes() if (tmp_path / LAW_FILE).exists() else b""
    return {
        "law_index": [
            {
                "law_ref": "urn:example:law:create-starts-at-zero",
                "law_kind": "product_invariant",
                "statement": "A committed create yields value zero.",
                "verification_class": "fixture_replay",
                "source": {
                    "artifact": LAW_COORD,
                    "revision": "urn:example:rev:1",
                    "digest": digest_bytes(raw),
                },
            }
        ],
        "fixture_cases": copy.deepcopy(CASES),
        "unresolved": [],
        **extra,
    }


def _lower(tmp_path, document, repository, root):
    return lower_fixture_ir(
        document,
        manifest=MANIFEST,
        closure_digest=CLOSURE,
        authority_revision=AUTHORITY,
        harness_surface=SURFACE,
        repository=repository,
        repo_root=root,
        compiler_version="l9-semantic-compiler@test",
    )


def test_cases_only_document_lowers_to_a_valid_fixture_ir(tmp_path):
    repository, root = _repo(tmp_path)
    lowering = _lower(tmp_path, _document(tmp_path), repository, root)
    assert lowering.refusals == []
    ir = lowering.fixture_ir
    assert ir["subject"] == {
        "product_ref": "urn:example:product:counter",
        "closure_digest": CLOSURE,
    }
    assert ir["law_index"][0]["statement"] == "A committed create yields value zero."
    evidence = FixtureEvidence(
        closure_digest=CLOSURE,
        interface_surface={
            k: ir["interface_surface"][k]
            for k in (
                "actions",
                "problem_contract_refs",
                "setup_ports",
                "forbidden_actions",
            )
        },
        law_closure={
            e["law_ref"]: {"law_kind": e["law_kind"], "source": e["source"]}
            for e in ir["law_index"]
        },
        harness_surface=SURFACE,
    )
    assert fixture_ir_violations(ir, FIXTURE_SCHEMA, evidence=evidence) == []


def test_product_copies_equal_to_the_derived_blocks_are_accepted(tmp_path):
    repository, root = _repo(tmp_path)
    derived = _lower(tmp_path, _document(tmp_path), repository, root).fixture_ir
    document = _document(
        tmp_path, subject=derived["subject"], authority=derived["authority"]
    )
    assert _lower(tmp_path, document, repository, root).refusals == []


@pytest.mark.parametrize(
    "block, value, field",
    [
        (
            "subject",
            {
                "product_ref": "urn:example:product:counter",
                "closure_digest": "sha256:" + "e" * 64,
            },
            "subject.closure_digest",
        ),
        (
            "authority",
            {
                "authority_revision": "Quantum-L9/.github@" + "d" * 40,
                "compilation_profile_ref": "l9.compilation/product-build@1",
                "stage": "fixtures",
            },
            "authority.authority_revision",
        ),
    ],
)
def test_a_product_block_that_differs_is_refused_naming_the_field(
    tmp_path, block, value, field
):
    repository, root = _repo(tmp_path)
    lowering = _lower(tmp_path, _document(tmp_path, **{block: value}), repository, root)
    assert lowering.fixture_ir is None
    assert [(r.code, r.field) for r in lowering.refusals] == [
        ("derived_block_differs", field)
    ]


def test_a_declared_setup_port_is_not_lowerable_and_refused(tmp_path):
    repository, root = _repo(tmp_path)
    derived = _lower(tmp_path, _document(tmp_path), repository, root).fixture_ir
    surface = copy.deepcopy(derived["interface_surface"])
    surface["setup_ports"] = [{"port_ref": "urn:x:port", "contract_refs": ["urn:x:c"]}]
    lowering = _lower(
        tmp_path, _document(tmp_path, interface_surface=surface), repository, root
    )
    assert [r.field for r in lowering.refusals] == [
        "interface_surface.setup_ports[len 1 != 0]"
    ]


@pytest.mark.parametrize(
    "law_source, coordinate, code",
    [
        (LAW_SOURCE, None, "product_file_ref_unresolved"),
        (
            {**LAW_SOURCE, "revision": "urn:example:rev:2"},
            LAW_COORD,
            "law_source_revision_not_declared",
        ),
        (
            {
                "revision": "urn:example:rev:1",
                "invariants": [
                    {
                        "id": "urn:example:law:create-starts-at-zero",
                        "assertion": "A committed create yields value zero.",
                    }
                ],
            },
            LAW_COORD,
            "law_source_field_not_declared",
        ),
        (
            {"revision": "urn:example:rev:1", "invariants": []},
            LAW_COORD,
            "law_source_entry_unresolved",
        ),
    ],
)
def test_an_unverifiable_law_source_is_refused(tmp_path, law_source, coordinate, code):
    repository, root = _repo(tmp_path, law_source, coordinate)
    lowering = _lower(tmp_path, _document(tmp_path), repository, root)
    assert lowering.fixture_ir is None
    assert code in {r.code for r in lowering.refusals}


def test_a_restated_statement_is_never_trusted(tmp_path):
    repository, root = _repo(tmp_path)
    document = _document(tmp_path)
    document["law_index"][0]["statement"] = "Something else."
    lowering = _lower(tmp_path, document, repository, root)
    assert [(r.code, r.field) for r in lowering.refusals] == [
        ("derived_block_differs", "law_index[0].statement")
    ]


def test_an_admitted_law_is_refused_until_the_ledger_is_carried(tmp_path):
    repository, root = _repo(tmp_path)
    document = _document(tmp_path)
    document["law_index"][0]["law_kind"] = "admitted_contract"
    lowering = _lower(tmp_path, document, repository, root)
    assert [r.code for r in lowering.refusals] == [
        "admitted_law_verification_unavailable"
    ]


def test_no_law_source_fails_closed(tmp_path):
    repository, root = _repo(tmp_path)
    document = _document(tmp_path)
    del document["law_index"]
    assert [r.code for r in _lower(tmp_path, document, repository, root).refusals] == [
        "law_index_source_not_declared"
    ]
