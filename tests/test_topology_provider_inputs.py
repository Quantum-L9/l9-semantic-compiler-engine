"""Candidate topology provider inputs: verdict parity with the Foundation reference checker.

The fixtures under ``tests/fixtures/topology-provider-inputs/`` are byte copies of the Foundation
candidate's ``ops/fixtures/topology-provider-inputs/`` (v3.66.0, ADR-056; not admitted).
``foundation_verdicts.json`` is the whole answer of the Foundation's own checker
(``scripts/topology_provider_inputs.py``) for each case, recorded for the blobs it names: the
candidate revision moves, its content does not. Parity is equality of the whole answer, not of a pass mark.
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
            }
            for e in providers["entries"]
        ],
        "not_applicable": providers["not_applicable"],
        "port_capabilities_unjudged": providers["port_capabilities_unjudged"],
        "substitutable": providers["substitutable"],
        "placements": roles["placements"],
    }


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
    assert ti.undeclared_or_unimplemented(_load(schema)) == []
    assert sorted(GOLDEN["cases"]) == sorted(CASES)
    assert len(CASES) == 73


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_whole_answer_equals_the_foundation_checkers(name):
    assert _answer(name) == GOLDEN["cases"][name]


def test_every_implemented_code_is_exercised_by_a_parity_case():
    seen: set[str] = set()
    for answer in GOLDEN["cases"].values():
        seen |= {r["code"] for r in answer["refusals"]}
        seen |= {code for e in answer["entries"] for code in e["unresolved"]}
        if answer["port_capabilities_unjudged"]:
            seen.add("port_capabilities_unjudged")
    assert seen == set().union(*ti.CODES.values())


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


def test_the_module_names_no_product_provider_or_pattern():
    source = (ROOT / "src/l9_semantic_compiler/passes/topology_inputs.py").read_text()
    for marker in ("mongodb", "postgres", "l9.state", "cognitive", "l9.pattern/"):
        assert marker not in source.lower()


@pytest.mark.parametrize("gate", [None, "", "admitted"])
def test_an_unknown_gate_is_refused(gate):
    with pytest.raises(InvalidRequest):
        ti.topology_inputs_gate(gate)
