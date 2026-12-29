"""How an adapter calls a consumed product: the Foundation's own cases (docs/adr/0031).

``fixtures/http-service/adapter-composition.yaml`` is a byte copy of
``ops/fixtures/compositional-realization/composition.yaml`` at the current pin. Every case of it runs here.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.passes import adapter_composition as ac
from l9_semantic_compiler.passes.behavior_contract import behavior_contract_digest

SUITE = yaml.safe_load(
    (
        Path(__file__).parent / "fixtures/http-service/adapter-composition.yaml"
    ).read_text()
)


def _edit(document: Any, path: str, value: Any) -> None:
    *parents, last = path.split("|")
    for key in parents:
        document = document[int(key) if isinstance(document, list) else key]
    key: Any = int(last) if isinstance(document, list) else last
    if value == "@delete":
        del document[key]
    elif value == "@duplicate":
        document.append(copy.deepcopy(document[key]))
    else:
        document[key] = copy.deepcopy(value)


def _judge(case: dict[str, Any]) -> tuple[ac.Composed, dict[str, Any]]:
    """The outcome of one case; ``set`` edits come before the digests are taken, ``tamper`` after."""
    base = copy.deepcopy(SUITE["base"])
    for path, value in (case.get("set") or {}).items():
        _edit(base, path, value)
    for package in base["packages"]:
        for entry in package["manifest"]["emission"]["generated_behavior"]:
            document = package["documents"].get(entry["behavior_contract_ref"])
            if document is not None:
                entry["behavior_contract_digest"] = behavior_contract_digest(document)
        package["manifest_digest"] = digest(package["manifest"])
    for path, value in (case.get("tamper") or {}).items():
        _edit(base, path, value)
    given = {k: v for k, v in base.items() if k not in ("adapter", "packages")}
    packages = [ac.ProvidedPackage(**p) for p in base["packages"]]
    return ac.compose(base["adapter"], packages=packages, **given), base


@pytest.mark.parametrize(
    "case", [*SUITE["positive"], *SUITE["negative"]], ids=lambda c: c["id"]
)
def test_the_foundation_s_own_cases(case):
    composed, _ = _judge(case)
    codes = sorted({code for code, _ in (*composed.refusals, *composed.unresolved)})
    assert codes == sorted(case.get("codes", []))
    assert (composed.record is None) == bool(codes)


def test_the_record_is_the_declaration_plus_what_the_package_attests():
    composed, base = _judge({})
    declared, (package,) = base["adapter"]["composition"], base["packages"]
    (operation,) = composed.record["operations"]
    (attested,) = package["manifest"]["emission"]["generated_behavior"]
    assert composed.record["package_manifest_digest"] == package["manifest_digest"]
    assert operation == {
        **declared["operations"][0],
        "behavior_contract_ref": attested["behavior_contract_ref"],
        "behavior_contract_digest": attested["behavior_contract_digest"],
    }
