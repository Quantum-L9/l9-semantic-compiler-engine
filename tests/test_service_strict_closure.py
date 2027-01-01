"""``birth-closure --birth-ready`` on a service, through the command (docs/adr/0044).

It lists what the admitted rules ask of a service in one run, wherever an earlier stage refused, and is always
refused. How each requirement is judged is covered by ``tests/test_service_requirements.py``.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import yaml
from test_service_closure import Built, _closure, _codes, built, store

from l9_semantic_compiler.passes.birth_ready import REQUIRED_PACKAGE_BIRTH_ARTIFACTS
from l9_semantic_compiler.product import birth_closure as bc
from l9_semantic_compiler.product import service_readiness as sr

__all__ = ["built", "store"]
STRICT = ("--birth-ready",)
Judged = dict[str, dict[str, Any]]


def _strict(
    built: Built, root: Path, out: Path, *extra: str
) -> tuple[dict[str, Any], Judged]:
    """The refusal and its requirements by name. Nothing is written."""
    code, report, _ = _closure(
        built.store, root, out, built.package, extra=(*STRICT, *extra)
    )
    assert code == 2 and report["status"] == "refused"
    assert not any(p.is_file() for p in out.rglob("*"))
    listed = report["diagnostics"]["birth_ready"]
    assert listed["ready"] is False
    assert report["diagnostics"]["refusals"][-1]["detail"] == sr.NO_READINESS_RULE
    assert [r["code"] for r in report["diagnostics"]["refusals"]].count(
        sr.NOT_DEFINED
    ) == 1
    return report, {e["requirement"]: e for e in listed["requirements"]}


@pytest.fixture(scope="module")
def strict(built, tmp_path_factory) -> tuple[dict[str, Any], Judged]:
    base = tmp_path_factory.mktemp("strict")
    return _strict(built, _copy(built, base), base / "out")


def _copy(built: Built, base: Path) -> Path:
    ignore = shutil.ignore_patterns(".git")
    return Path(shutil.copytree(built.service.root, base / "service", ignore=ignore))


def test_a_service_that_compiles_reads_what_is_fulfilled_missing_and_open(strict):
    report, judged = strict
    assert [e for e in judged.values() if e["verdict"] == "missing"] == []
    for name in (
        "direct_service_invocation",
        "declared_authentication_contract",
        "unresolved_hard_semantic_gaps_empty",
        "conformance_cases_are_resolved",
        "every_public_surface_is_realized",
        "asgi_server_is_declared",
    ):
        assert judged[name]["verdict"] == "fulfilled", name
        assert judged[name]["evidence"]
    health = judged["independent_health_and_readiness"]
    assert health["verdict"] == "not_decidable" and shs.ORDER in health["question"]
    assert _codes(report) == {
        "service_requirement_not_decidable",
        "service_birth_requirement_missing",
        "service_birth_requirement_not_decidable",
        sr.NOT_DEFINED,
    }


def test_each_open_or_missing_requirement_is_a_refusal_of_its_own(strict):
    report, judged = strict
    fields = [
        r["field"]
        for r in report["diagnostics"]["refusals"]
        if r["code"] == "service_requirement_not_decidable"
    ]
    assert fields == [n for n, e in judged.items() if e["verdict"] == "not_decidable"]


def test_the_files_of_the_birth_package_are_read_and_its_open_values_stand_apart(
    strict,
):
    report, _ = strict
    own = report["diagnostics"]["birth_ready"]["birth_requirements_of_this_compiler"]
    missing = {e["field"]: e["owner"] for e in own if e["verdict"] == "missing"}
    assert missing["commands.validate"] == "the product"
    assert missing["mission.summary"] == "the product"
    assert missing["repository.role"] == "Quantum-L9/.github"
    assert missing["deployment"] == "Quantum-L9/l9-deploy"
    # Repo.mk needs the command that is not declared; the others were made.
    assert set(missing) & set(REQUIRED_PACKAGE_BIRTH_ARTIFACTS) == {"Repo.mk"}


def _service(built: Built, base: Path, **edits: Any) -> Path:
    return shs.write_conforming_service(base / "service", built.store, **edits)


def _no_cases(t: dict[str, Any]) -> None:
    del t["conformance"]["fixture_case_refs"]


def _no_proof(t: dict[str, Any]) -> None:
    t["conformance"]["final_conformance_required"] = False


def _gate(t: dict[str, Any]) -> None:
    t["consumption"]["public_entry_modes"].append("gate_action")


def _no_sign_in(t: dict[str, Any]) -> None:
    del t["security"]


def _other_binding(t: dict[str, Any]) -> None:
    t["build"]["target_binding_refs"] = ["example.binding/none@1"]


@pytest.mark.parametrize(
    ("edit", "missing"),
    [
        (_no_cases, {"conformance_cases_are_resolved"}),
        (_no_proof, {"conformance_cases_are_resolved", "product_kind_resolved"}),
        (_gate, {"no_implicit_gate_registration"}),
        (_no_sign_in, {"declared_authentication_contract"}),
        (_other_binding, {"conformance_cases_are_resolved"}),
    ],
    ids=["no cases", "no proof", "gate", "no sign-in", "no binding"],
)
def test_no_requirement_is_dropped_wherever_the_closure_stops(
    built, strict, tmp_path, edit, missing
):
    root = _service(built, tmp_path, edit_topology=edit)
    _, judged = _strict(built, root, tmp_path / "out")
    assert set(judged) == set(strict[1])
    found = {n for n, e in judged.items() if e["verdict"] == "missing"}
    assert missing <= found


@pytest.mark.parametrize("value", ["text", ["order"]])
def test_effects_nobody_can_read_drop_no_requirement(built, strict, tmp_path, value):
    """Audit F294-2. The declarations are refused, and the four obligations of an effect are gone from the list."""
    root = _copy(built, tmp_path)
    path = root / "product-topology.yaml"
    document = yaml.safe_load(path.read_text())
    document["effects"] = value
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    _, judged = _strict(built, root, tmp_path / "out")
    assert set(strict[1]) - set(judged) == set()


def test_what_the_earlier_stages_refused_stays_and_comes_first(built, tmp_path):
    root = _service(built, tmp_path, edit_topology=_no_cases)
    again = shutil.copytree(root, tmp_path / "again")
    code, plain, _ = _closure(built.store, again, tmp_path / "plain", built.package)
    assert code == 2
    report, _ = _strict(built, root, tmp_path / "out")
    given = plain["diagnostics"]["refusals"]
    assert given and report["diagnostics"]["refusals"][: len(given)] == given


def test_the_package_is_judged_also_when_no_closure_is_made(built, tmp_path):
    root = _service(built, tmp_path, edit_topology=_no_cases)
    report, judged = _strict(built, root, tmp_path / "out")
    assert judged["asgi_server_is_declared"]["verdict"] == "fulfilled"
    own = report["diagnostics"]["birth_ready"]["birth_requirements_of_this_compiler"]
    assert "AGENTS.md" not in {e.get("field") for e in own}


def test_a_dependency_that_is_no_server_does_not_show_that_one_is_declared(
    built, tmp_path
):
    """Audit F294-1. Only the consumed package is left, and the list still says that the server is declared."""

    def no_server(r: dict[str, Any]) -> None:
        packaging = r["packaging"]
        packaging["runtime_dependencies"] = [
            d for d in packaging["runtime_dependencies"] if "uvicorn" not in d
        ]
        assert len(packaging["runtime_dependencies"]) == 1

    root = _service(built, tmp_path, edit_spec=no_server)
    _, judged = _strict(built, root, tmp_path / "out")
    assert judged["asgi_server_is_declared"]["verdict"] != "fulfilled"


def test_a_birth_package_that_cannot_be_made_is_named(built, tmp_path, monkeypatch):
    def refuses(*args: Any) -> Any:
        raise bc.UnsatisfiedPrecondition("no documents")

    monkeypatch.setattr(bc, "_birth_package", refuses)
    root = _copy(built, tmp_path)
    report, _ = _strict(built, root, tmp_path / "out")
    own = report["diagnostics"]["birth_ready"]["birth_requirements_of_this_compiler"]
    found = {e.get("field"): e.get("detail") for e in own}
    assert "no documents" in found["birth-package"]
    assert set(REQUIRED_PACKAGE_BIRTH_ARTIFACTS) <= set(found)


def test_an_empty_store_refuses_and_the_requirements_are_listed(
    built, strict, tmp_path
):
    (tmp_path / "store").mkdir()
    report, judged = _strict(
        built,
        _copy(built, tmp_path),
        tmp_path / "out",
        "--stage-store",
        str(tmp_path / "store"),
    )
    assert report["diagnostics"]["problem"] == "predecessor_absent"
    assert set(judged) == set(strict[1])
    assert judged["product_kind_resolved"]["verdict"] == "fulfilled"
    assert judged["asgi_server_is_declared"]["field"] == "package-build"


def test_a_rule_the_locked_authority_adds_is_listed(built, tmp_path, monkeypatch):
    plain = bc.admitted_kind_rules
    new = "product_kinds.yaml#kinds.service.requires.something_new"
    monkeypatch.setattr(bc, "admitted_kind_rules", lambda kinds: [*plain(kinds), new])
    _, judged = _strict(built, _copy(built, tmp_path), tmp_path / "out")
    assert judged["something_new"]["verdict"] == "not_decidable"


def test_no_input_makes_it_ready(built, tmp_path, monkeypatch):
    """Even if every check said fulfilled, no admitted rule says that this is enough."""
    monkeypatch.setattr(
        bc, "judge_service", lambda seen: _all_fulfilled(sr.judge_service(seen))
    )
    report, _ = _strict(built, _copy(built, tmp_path), tmp_path / "out")
    assert _codes(report) == {sr.NOT_DEFINED}


def _all_fulfilled(judged: dict[str, Any]) -> dict[str, Any]:
    for group in ("requirements", "birth_requirements_of_this_compiler"):
        for entry in judged[group]:
            entry["verdict"] = sr.FULFILLED
    return judged


# ── what does not change ─────────────────────────────────────────────────────


def _never(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("judged without --birth-ready, or for another kind")


def test_without_the_option_nothing_is_judged(built, tmp_path, monkeypatch):
    monkeypatch.setattr(bc, "judge_service", _never)
    root = _copy(built, tmp_path)
    code, report, _ = _closure(built.store, root, tmp_path / "out", built.package)
    assert code == 0 and report["birth_ready"] is None


def test_another_kind_is_not_judged(built, tmp_path, monkeypatch):
    monkeypatch.setattr(bc, "judge_service", _never)
    root = shs.write_provider(tmp_path / "provider", built.store)
    code, report, _ = _closure(built.store, root, tmp_path / "out", extra=STRICT)
    assert code == 2
    assert "birth_ready" not in report["diagnostics"]


@pytest.mark.parametrize("value", [[], None])
def test_a_malformed_topology_is_refused_by_name_and_listed(built, tmp_path, value):
    root = _copy(built, tmp_path)
    path = root / "product-topology.yaml"
    document = yaml.safe_load(path.read_text())
    document["security"] = value
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    _, judged = _strict(built, root, tmp_path / "out")
    assert judged["declared_authentication_contract"]["verdict"] == "missing"
