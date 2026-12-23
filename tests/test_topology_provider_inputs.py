"""Candidate topology provider inputs: verdict parity with the Foundation reference checker.

The fixtures under ``tests/fixtures/topology-provider-inputs/`` are byte copies of the Foundation
candidate's ``ops/fixtures/topology-provider-inputs/`` (v3.66.0, ADR-056; not admitted). The schema
under ``candidate/`` is not the v3.66.0 schema (blob 272f8802): it is blob b6606fd4, which also holds
the behavior-contract fields of v3.67.0. Every part this compiler reads is the same text in both.
``foundation_verdicts.json`` is the whole answer of the Foundation's own checker
(``scripts/topology_provider_inputs.py``) for each case, recorded for the blobs it names: the
candidate revision moves, its content does not. Parity is equality of the whole answer, not of a pass mark.

One difference is deliberate. The reference checker still evaluates an entry whose own input it refuses,
so its answer calls an entry with an invalid ``server_version`` compatible. Here such an entry carries no
result, and ``_expected`` states which entries those are from the recorded refusals alone.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import InvalidRequest
from l9_semantic_compiler.passes import topology_inputs as ti
from l9_semantic_compiler.passes.pattern_port_obligations import SOURCE_FIELD_OPERATORS
from l9_semantic_compiler.passes.provider_compatibility import TIERS_REF

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/topology-provider-inputs"
ADMITTED = ROOT / "authority/admitted/.github"
_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
GOLDEN = json.loads((FIXTURES / "foundation_verdicts.json").read_text())


def _load(path: Path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_LOADER)


PATTERNS = _load(ADMITTED / "architecture_patterns.yaml")


def _set(document, path: str, value) -> None:
    *parents, last = path.split(".")
    for key in parents:
        document = document[int(key) if isinstance(document, list) else key]
    key = int(last) if isinstance(document, list) else last
    if value == "@delete":
        del document[key]
    else:
        document[key] = copy.deepcopy(value)


def _cases():
    technologies = _load(ADMITTED / "technology_capabilities.yaml")
    bindings = _load(ADMITTED / "binding_catalog.yaml")
    for path in sorted(FIXTURES.glob("*.yaml")):
        doc = _load(path)
        synthetic = doc.get("synthetic_providers") or {}
        tech, bind = copy.deepcopy(technologies), copy.deepcopy(bindings)
        tech["technologies"] += synthetic.get("technologies") or []
        bind["bindings"] += synthetic.get("bindings") or []
        authority = ti.ProviderAuthority.from_catalogs(tech, bind)
        for case in [
            {"id": "base"},
            *(doc.get("positive") or []),
            *(doc.get("negative") or []),
        ]:
            topology = copy.deepcopy(doc["topology"])
            for target, value in (case.get("set") or {}).items():
                _set(topology, target, value)
            yield f"{path.stem}/{case['id']}", topology, authority, case


CASES = {name: rest for name, *rest in _cases()}


def _receipts(case: dict, authority: ti.ProviderAuthority) -> list[dict]:
    """The fixture convention: ``'@binding'`` stands for the named binding's own digest."""
    from l9_semantic_compiler.engine.canonical import digest

    receipts = copy.deepcopy(case.get("receipts") or [])
    for receipt in receipts:
        if receipt.get("provider_binding_digest_sha256") == "@binding":
            receipt["provider_binding_digest_sha256"] = digest(
                dict(authority.bindings[receipt["provider_binding_id"]])
            )
    return receipts


def _answer(name: str) -> dict:
    """This compiler's answer in the reference checker's shape."""
    topology, authority, case = CASES[name]
    named = ((topology.get("runtime") or {}).get("degradation_contract_refs")) or []
    providers = ti.resolve_providers(
        topology,
        authority,
        # The checker tests that a contract is named; its resolution is this compiler's own.
        resolved_contracts=named,
        receipts=_receipts(case, authority),
    )
    roles = ti.resolve_pattern_roles(topology, PATTERNS)
    return {
        "refusals": sorted(
            providers["refusals"] + roles["refusals"],
            key=lambda r: (r["code"], str(r["at"])),
        ),
        "entries": [
            {
                "adapter_ref": e["adapter_ref"],
                "port_ref": e["port_ref"],
                "result": e["result"],
                "unresolved": e["unresolved"],
                "required": {t: d["result"] for t, d in e["required"].items()},
                "optional": {t: d["state"] for t, d in e["optional"].items()},
                "invalid": e["invalid"],
            }
            for e in providers["entries"]
        ],
        "not_applicable": providers["not_applicable"],
        "port_capabilities_unjudged": providers["port_capabilities_unjudged"],
        "substitutable": providers["substitutable"],
        "placements": roles["placements"],
    }


def _expected(name: str) -> dict:
    """The recorded answer, with no result for an entry one of its refusals is about."""
    topology, _, _ = CASES[name]
    declared = (topology.get("bindings") or {}).get("provider_bindings") or []
    answer = copy.deepcopy(GOLDEN["cases"][name])
    for entry in answer["entries"]:
        about = {entry["adapter_ref"], entry["port_ref"]} | {
            d["provider_binding_ref"]
            for d in declared
            if d.get("adapter_ref") == entry["adapter_ref"]
            and "provider_binding_ref" in d
        }
        invalid = sorted({r["code"] for r in answer["refusals"] if r["at"] in about})
        if invalid:
            entry.update(result=None, unresolved=[], required={}, optional={})
        entry["invalid"] = invalid
    return answer


def test_the_vendored_fixtures_are_the_bytes_the_verdicts_were_recorded_for():
    source = GOLDEN["source"]
    assert source["authority_status"] == "candidate_not_admitted"

    def blob(path: Path) -> str:
        raw = path.read_bytes()
        named = b"blob %d\0" % len(raw) + raw
        return hashlib.sha1(named, usedforsecurity=False).hexdigest()

    assert {p.name: blob(p) for p in FIXTURES.glob("*.yaml")} == source["fixture_blobs"]
    schema = FIXTURES / "candidate/product_topology.schema.yaml"
    assert blob(schema) == source["schema_blob"]
    assert ti.unimplemented_parts(_load(schema)) == []
    assert sorted(GOLDEN["cases"]) == sorted(CASES)
    assert len(CASES) == 73


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_whole_answer_equals_the_foundation_checkers(name):
    assert _answer(name) == _expected(name)


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("an_unquoted_version_is_refused", "server_version_invalid"),
        ("a_version_range_is_not_a_version", "server_version_invalid"),
        ("an_undefined_deployment_profile_is_refused", "deployment_profile_undefined"),
        (
            "a_target_binding_is_not_a_provider_binding",
            "provider_binding_class_invalid",
        ),
        (
            "the_adapter_provider_name_contradicts_the_binding",
            "provider_name_contradicted",
        ),
        ("a_capability_in_both_lists_is_refused", "capability_list_invalid"),
    ],
)
def test_an_entry_with_an_invalid_input_carries_no_compatibility_result(case, code):
    topology, authority, _ = CASES[f"one-provider/{case}"]
    found = ti.resolve_providers(topology, authority, resolved_contracts=[])
    (entry,) = found["entries"]
    assert entry["invalid"] == [code]
    assert (entry["result"], entry["outcome"]) == (None, None)
    assert (entry["unresolved"], entry["required"], entry["optional"]) == ([], {}, {})
    assert found["substitutable"] == found["degradations"] == []


def test_an_adapter_without_an_entry_on_a_port_with_an_invalid_list_has_no_result():
    topology, authority, _ = CASES["one-provider/a_capability_in_both_lists_is_refused"]
    topology = copy.deepcopy(topology)
    topology["bindings"]["provider_bindings"] = []
    (entry,) = ti.resolve_providers(topology, authority, resolved_contracts=[])[
        "entries"
    ]
    assert (entry["result"], entry["invalid"]) == (None, ["capability_list_invalid"])


CANDIDATE = _load(FIXTURES / "candidate/product_topology.schema.yaml")


def _leaves(value, path=()):
    """The path of every scalar inside *value*."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from _leaves(inner, (*path, key))
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            yield from _leaves(inner, (*path, index))
    else:
        yield path


@pytest.mark.parametrize("part", sorted(ti.IMPLEMENTED_PARTS))
def test_every_sentence_of_an_implemented_part_is_bound(part):
    """Change any one scalar the resolver is bound by, or drop the part, and it is refused."""
    keys = part.split(".")
    consumed = set(_leaves(ti.candidate_parts(CANDIDATE)[part]))
    assert consumed
    # The value as the schema holds it: a shared part also has fields and rules of other subjects.
    whole = CANDIDATE
    for key in keys:
        whole = whole[key]
    bound = 0
    for leaf in _leaves(whole):
        schema = copy.deepcopy(CANDIDATE)
        holder, path = schema, [*keys, *leaf]
        for key in path[:-1]:
            holder = holder[key]
        value = holder[path[-1]]
        holder[path[-1]] = f"{value} not"
        found = ti.unimplemented_parts(schema)
        assert found in ([], [part])
        bound += found == [part]
        if found == []:
            assert part in ti.SHARED_PARTS
            assert not any(word in str(value) for word in ("provider", "capabilit"))
    assert bound == len(consumed)
    dropped = copy.deepcopy(CANDIDATE)
    holder = dropped
    for key in keys[:-1]:
        holder = holder[key]
    del holder[keys[-1]]
    assert ti.unimplemented_parts(dropped) == [part]


def test_the_module_implements_the_names_the_candidate_text_uses():
    providers = CANDIDATE["provider_input_resolution"]
    roles = CANDIDATE["pattern_role_resolution"]
    assert providers["evaluation"] == TIERS_REF
    assert roles["source_fields"] == {
        field: SOURCE_FIELD_OPERATORS[field][0] for field in ti.PLACEABLE_SOURCE_FIELDS
    }
    shape = CANDIDATE["entry_shapes"]["binding_requirement_list"]["fields"]
    assert set(shape) == {"adapter_ref", *ti.ENTRY_INPUTS, "technology_ref"}
    coordinate = CANDIDATE["entry_shapes"]["pattern_obligation_coordinate_list"]
    assert tuple(coordinate["required"]) == ti.COORDINATE


def test_every_code_of_the_candidate_is_exercised_by_a_parity_case():
    seen: set[str] = set()
    for answer in GOLDEN["cases"].values():
        seen |= {r["code"] for r in answer["refusals"]}
        seen |= {code for e in answer["entries"] for code in e["unresolved"]}
        if answer["port_capabilities_unjudged"]:
            seen.add("port_capabilities_unjudged")
    assert seen == {
        *CANDIDATE["provider_input_resolution"]["unresolved"],
        *CANDIDATE["provider_input_resolution"]["refusals"],
        *CANDIDATE["pattern_role_resolution"]["refusals"],
    }


def test_a_named_degradation_contract_the_product_does_not_resolve_accepts_nothing():
    name = "one-provider/a_missing_optional_capability_is_a_named_degradation_under_a_contract"
    topology, authority, _ = CASES[name]
    contract = topology["runtime"]["degradation_contract_refs"][0]
    accepted = ti.resolve_providers(topology, authority, resolved_contracts=[contract])
    assert accepted["degradations"] == [
        {
            "port_ref": "urn:fixture:port:Store:1.0",
            "adapter_ref": "urn:fixture:adapter:AlphaStore:1.0",
            "capability": "change_notifications",
            "contract_refs": [contract],
        }
    ]
    refused = ti.resolve_providers(topology, authority, resolved_contracts=[])
    assert refused["degradations"] == []
    assert refused["entries"][0]["result"] == "incompatible_until_resolved"
    assert refused["entries"][0]["unresolved"] == [
        "optional_capability_missing_without_degradation_contract"
    ]


@pytest.mark.parametrize(
    ("version", "result"),
    [
        ("2", "semantically_compatible"),
        ("2.0", "semantically_compatible"),
        ("2.0.0", "semantically_compatible"),
        ("3", "incompatible_until_resolved"),
        ("3.0", "incompatible_until_resolved"),
        ("1", "incompatible_until_resolved"),
        ("unknown", "incompatible_until_resolved"),
    ],
)
def test_a_version_line_states_its_missing_components_as_zero(version, result):
    """Ruling A1: `3` and `3.0` are one line. The fixture binding covers [2.0, 3.0)."""
    topology, authority, _ = CASES["one-provider/base"]
    topology = copy.deepcopy(topology)
    (entry,) = topology["bindings"]["provider_bindings"]
    entry["server_version"] = version
    (found,) = ti.resolve_providers(topology, authority, resolved_contracts=[])[
        "entries"
    ]
    assert found["result"] == result
    assert found["server_version"] == version  # the record keeps what is declared


@pytest.mark.parametrize(
    ("declared", "recorded", "result"),
    [
        ("2", "2.0", "runtime_qualified"),
        ("2.0", "2", "runtime_qualified"),
        ("2.0", "2.0.4", "semantically_compatible"),
    ],
)
def test_a_receipt_names_the_same_line_in_either_spelling(declared, recorded, result):
    name = (
        "one-provider/a_receipt_for_the_declared_version_qualifies_the_token_at_runtime"
    )
    topology, authority, case = CASES[name]
    topology = copy.deepcopy(topology)
    topology["bindings"]["provider_bindings"][0]["server_version"] = declared
    receipts = _receipts(case, authority)
    receipts[0]["provider_server_version"] = recorded
    (found,) = ti.resolve_providers(
        topology, authority, resolved_contracts=[], receipts=receipts
    )["entries"]
    assert found["result"] == result
    assert receipts[0]["provider_server_version"] == recorded


def test_the_module_names_no_product_provider_or_pattern():
    source = (ROOT / "src/l9_semantic_compiler/passes/topology_inputs.py").read_text()
    for marker in ("mongodb", "postgres", "l9.state", "cognitive", "l9.pattern/"):
        assert marker not in source.lower()


@pytest.mark.parametrize("gate", [None, "", "admitted"])
def test_an_unknown_gate_is_refused(gate):
    with pytest.raises(InvalidRequest):
        ti.topology_inputs_gate(gate)
