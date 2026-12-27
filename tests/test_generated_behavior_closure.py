"""``birth-closure`` of a Dependency under ``python-dependency-package@2`` (docs/adr/0020).

The admitted lock does not hold that binding, so the closure and its documents read it from the candidate
authority the package was built under: the carried one, as tests/test_generated_behavior_dependency.py says.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
import synthetic_dependency_product as sdp
import yaml
from test_dependency_closure import _build
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import TargetBindingMissing
from l9_semantic_compiler.passes.python_dependency import (
    ONE_NFKC_FORM_RULE,
    SURFACE_ID_RULE,
)
from l9_semantic_compiler.product import dependency_closure as dc
from l9_semantic_compiler.product.behavior_candidate import BehaviorCandidate
from l9_semantic_compiler.product.compiler import implementation_authority

ERROR = "l9.semantic-compiler.error/"


@pytest.fixture(scope="module")
def authority(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


@pytest.fixture(scope="session")
def foundation() -> Path:
    return sbd.foundation()


def _product(base: Path, authority: Path, **edits: Any) -> sdp.Product:
    return sbd.write_product(
        base,
        authority,
        bind_profile=True,
        laws=sbd.LAWS,
        fixture=sbd.conformance_cases,
        **edits,
    )


@pytest.fixture(scope="module")
def closed(tmp_path_factory, authority, foundation) -> SimpleNamespace:
    base = tmp_path_factory.mktemp("closure")
    product = _product(base, authority)
    out = base / "out"
    code = main(
        _build(
            product,
            authority,
            out,
            "--source-revision",
            product.commit,
            *sbd.flags(foundation),
        )
    )
    assert code == 0
    return SimpleNamespace(product=product, out=out)


def _json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def _refused(capsys, argv: list[str]) -> dict[str, Any]:
    capsys.readouterr()
    assert main(argv) == 2
    return yaml.safe_load(capsys.readouterr().out)


def test_the_documents_state_the_rules_of_the_binding_the_package_was_built_under(
    closed,
):
    held = yaml.safe_load((sbn.CANDIDATE / "binding_catalog.yaml").read_text())
    (binding,) = [b for b in held["bindings"] if b["id"] == sbd.BINDING]
    assert {SURFACE_ID_RULE, ONE_NFKC_FORM_RULE} <= set(binding["rules"])
    for name in ("AGENTS.md", "ARCHITECTURE.md"):
        text = (closed.out / "birth-package" / name).read_text("utf-8")
        assert sbd.BINDING in text
        for rule in binding["rules"]:
            assert rule in text, (name, rule)


def test_the_closure_calls_the_products_surfaces_and_the_requirements_say_what_is_pending(
    closed,
):
    label = _json(closed.out / "birth-requirements.json")["pending_admission"]
    assert label["admitted"] is False
    assert label["operational_realization"] == "not_claimed"
    assert label["candidate_authority_revision"] == sbd.REVISION
    manifest = yaml.safe_load(
        (closed.out / "conformance/package/evidence/artifact-manifest.yaml").read_text()
    )
    assert manifest["pending_admission"] == label
    assert manifest["target_binding"] == sbd.BINDING
    closure = _json(closed.out / "conformance/closure.json")
    assert closure["schema"] == "l9.conformance-closure/v2"
    # A build that read an unadmitted candidate never states an admitted authority, or binds a package.
    assert not {"package", "consumed_packages"} & set(closure)
    assert closure["authority_status"] == "candidate_not_admitted"
    assert closure["schema_binding"]["authority_status"] == "candidate_not_admitted"
    # The closure contract has no field for the label (an open question for l9-conformance).
    assert "pending" not in json.dumps(closure)


def test_a_candidate_closure_is_never_birth_ready(
    capsys, closed, authority, foundation, tmp_path
):
    base = _build(
        closed.product,
        authority,
        tmp_path / "out",
        "--source-revision",
        closed.product.commit,
    )
    strict = _refused(capsys, [*base, *sbd.flags(foundation), "--birth-ready"])
    assert strict["typed_failure"] == ERROR + "INVALID_REQUEST"
    assert strict["diagnostics"]["birth_ready"] is True
    assert not (tmp_path / "out/conformance").exists()


def test_the_admitted_route_closes_the_same_subject_without_a_label(
    capsys, closed, authority, tmp_path
):
    out = tmp_path / "out"
    base = _build(
        closed.product, authority, out, "--source-revision", closed.product.commit
    )
    assert main(base) == 0, capsys.readouterr().out
    for path in out.rglob("*"):
        if path.is_file():
            assert b"pending_admission" not in path.read_bytes(), path
    names = sorted(p.name for p in (out / "conformance").rglob("behavior_*.py"))
    assert names and len(set(names)) == 2


@pytest.mark.parametrize("held", ["nothing", "no rules", "empty rules"])
@pytest.mark.parametrize("gated", [True, False])
def test_documents_are_never_written_with_empty_rules(
    monkeypatch, tmp_path, held, gated
):
    """Hermetic: whatever authority is asked, a binding without rules is refused, not left blank."""
    admitted = implementation_authority(sdp.ROOT / "semantics.lock.yaml")
    entry: dict[str, Any] = {"id": sbd.BINDING}
    if held == "empty rules":
        entry["rules"] = []
    catalog = {"bindings": [] if held == "nothing" else [entry]}
    empty = replace(admitted, binding_catalog=catalog)
    monkeypatch.setattr(dc, "implementation_authority", lambda *_, **__: empty)
    package = SimpleNamespace(
        manifest={
            "target_binding": sbd.BINDING,
            "emission": {"installable_artifact": {"fields": {}}},
        }
    )
    product = SimpleNamespace(product_manifest={"product": {"kind": "dependency"}})
    candidate = BehaviorCandidate(empty, {}) if gated else None
    with pytest.raises(TargetBindingMissing) as refused:
        dc._birth_package(
            product,  # type: ignore[arg-type]
            package,  # type: ignore[arg-type]
            {},
            {"authority_lock_path": tmp_path},
            candidate,
        )
    assert refused.value.diagnostics == {"binding_ref": sbd.BINDING}
