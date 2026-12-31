"""The closure of a product that composes with another compiled package (docs/adr/0025).

Both products are written, locked, committed and built through the CLI. These tests check what the
compiler states and refuses; ``tests/test_dependency_closure_runner.py`` runs the same closure with
l9-conformance.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import synthetic_composed_product as scp
import synthetic_dependency_product as sdp
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
from l9_semantic_compiler.passes.fixture_lowering import (
    FIXTURE_IR_SCHEMA_V1,
    FIXTURE_IR_SCHEMA_V2,
)
from l9_semantic_compiler.product import birth_closure, compiler
from l9_semantic_compiler.product.compiler import verify_package_build


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[str, Any]:
    base = tmp_path_factory.mktemp("composed-closure")
    store = _canonical_authority_store(base / "authority")
    provider = scp.write_provider(base / "provider", store)
    consumer = scp.write_consumer(base / "consumer", store)
    package = scp.compiled_package(provider, store, base / "provider-out")
    return {"store": store, "consumer": consumer, "package": package}


def _close(
    capsys, product: sdp.Product, store: Path, out: Path, *consumed: Path
) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(scp.arguments("birth-closure", product, store, out, consumed))
    return code, yaml.safe_load(capsys.readouterr().out)


def _files(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


def _codes(report: dict[str, Any]) -> set[tuple[str, str]]:
    return {(r["stage"], r["code"]) for r in report["diagnostics"]["refusals"]}


# ── the consumed package ─────────────────────────────────────────────────────


def test_the_closure_names_and_carries_the_package_it_was_built_against(
    built, tmp_path, capsys
):
    code, report = _close(
        capsys, built["consumer"], built["store"], tmp_path, built["package"]
    )
    assert code == 0, report
    base = tmp_path / "conformance"
    closure = json.loads((base / "closure.json").read_text())
    manifest = verify_package_build(
        base / "package", consumed_packages=[base / "consumed/0"]
    )
    (record,) = manifest["consumed_packages"]
    # The manifest's own record, verbatim, and where its tree is.
    assert closure["consumed_packages"] == [{**record, "dir": "consumed/0"}]
    assert record["product_ref"] == scp.PROVIDER
    assert record["manifest_digest"] == digest(verify_package_build(built["package"]))
    assert _files(base / "consumed/0") == _files(built["package"])
    assert closure["package"]["manifest_digest"] == digest(manifest)


def test_a_package_that_does_not_fit_is_refused_as_package_build_refuses_it(
    built, tmp_path, capsys
):
    package = tmp_path / "edited"
    for path, raw in _files(built["package"]).items():
        (package / path).parent.mkdir(parents=True, exist_ok=True)
        (package / path).write_bytes(raw)
    init = package / f"src/{sdp.PACKAGE}/__init__.py"
    init.write_text(init.read_text() + "\n# edited\n")
    out = tmp_path / "out"
    code, report = _close(capsys, built["consumer"], built["store"], out, package)
    assert code == 2 and report["typed_failure"].endswith("/REVISION_MISMATCH")
    assert not (out / "conformance").exists()


def _with_its_own_capability(monkeypatch: pytest.MonkeyPatch, *, offered: bool) -> None:
    """The next product offers a capability of its own, or requires that one beside the provider's."""
    held, own = sdp.write_product, "example.capability/middle"

    def renamed(document: dict[str, Any]) -> None:
        document.update(json.loads(json.dumps(document).replace(scp.CAPABILITY, own)))

    def write(
        *args: Any, topology: sdp.Edit, repository: sdp.Edit, **kwargs: Any
    ) -> sdp.Product:
        def declares(t: dict[str, Any]) -> None:
            topology(t)
            (need,) = t["capabilities"]["requires"]
            if offered:
                renamed(t)
                t["capabilities"]["requires"] = [need]
            else:
                t["capabilities"]["requires"].append({**need, "capability_ref": own})

        def locates(r: dict[str, Any]) -> None:
            repository(r)
            if offered:
                renamed(r)

        return held(*args, topology=declares, repository=locates, **kwargs)

    monkeypatch.setattr(sdp, "write_product", write)


def test_what_a_consumed_package_needs_must_be_consumed_too(
    built, tmp_path, capsys, monkeypatch
):
    """The outer product consumes the middle one, which was compiled against the provider."""
    store = built["store"]
    # Every product offers the tally surface, so one contract can be asked of each.
    asks = {"contract": scp.TALLY}
    consumer = scp.write_consumer(tmp_path / "middle", store, **asks)
    middle = scp.compiled_package(
        consumer, store, tmp_path / "middle-out", built["package"]
    )
    names = {scp.CONSUMER: scp.CONSUMER_PACKAGE}
    outer = {"product": "l9.synthetic-outer", "package": "synthetic_outer", **asks}
    alone = scp.write_consumer(tmp_path / "alone", store, consumes=names, **outer)
    code, report = _close(capsys, alone, store, tmp_path / "alone-out", middle)
    assert code == 2
    assert _codes(report) == {("package", "consumed_package_needs_another_package")}
    assert scp.PROVIDER in report["diagnostics"]["refusals"][0]["detail"]

    # Both offer the tally contract, so the middle one offers it under a capability of its own (docs/adr/0042).
    with monkeypatch.context() as patched:
        _with_its_own_capability(patched, offered=True)
        consumer = scp.write_consumer(tmp_path / "middle-own", store, **asks)
    middle = scp.compiled_package(
        consumer, store, tmp_path / "middle-own-out", built["package"]
    )
    names[scp.PROVIDER] = sdp.PACKAGE
    with monkeypatch.context() as patched:
        _with_its_own_capability(patched, offered=False)
        both = scp.write_consumer(tmp_path / "both", store, consumes=names, **outer)
    out = tmp_path / "both-out"
    code, report = _close(capsys, both, store, out, middle, built["package"])
    assert code == 0, report
    closure = json.loads((out / "conformance/closure.json").read_text())
    assert [c["product_ref"] for c in closure["consumed_packages"]] == [
        scp.PROVIDER,
        scp.CONSUMER,
    ]


def test_a_product_that_ships_under_the_consumed_packages_name_is_refused(
    built, tmp_path, capsys
):
    product = scp.write_consumer(tmp_path / "p", built["store"], package=sdp.PACKAGE)
    code, report = _close(
        capsys, product, built["store"], tmp_path / "out", built["package"]
    )
    assert code == 2
    assert _codes(report) == {("package", "consumed_package_is_also_product_source")}


def test_a_product_without_a_field_for_consumed_packages_refuses_one(
    built, tmp_path, capsys
):
    """A dependency that declares no conformance cases gets no closure that could name it."""

    def no_cases(t: dict[str, Any]) -> None:
        t["conformance"].pop("fixture_case_refs")

    def no_witnesses(w: dict[str, Any]) -> None:
        w.get("validation", {}).pop("witnesses", None)

    product = sdp.write_product(
        tmp_path / "p", built["store"], topology=no_cases, workflow=no_witnesses
    )
    code, report = _close(
        capsys, product, built["store"], tmp_path / "out", built["package"]
    )
    assert code == 2
    assert ("inputs", "consumed_package_not_expressible") in _codes(report)


def test_a_product_that_needs_no_closure_refuses_one_too(tmp_path, built, capsys):
    """Refused before the path is read: one that does not exist was accepted in silence."""

    def not_required(t: dict[str, Any]) -> None:
        t["conformance"]["final_conformance_required"] = False

    product = sdp.write_product(tmp_path / "p", built["store"], topology=not_required)
    code, report = _close(capsys, product, built["store"], tmp_path / "plain")
    assert (code, report["status"]) == (0, "conformance_not_required")
    for given in (built["package"], tmp_path / "absent"):
        out = tmp_path / f"out-{given.name}"
        code, report = _close(capsys, product, built["store"], out, given)
        assert code == 2
        assert _codes(report) == {("inputs", "consumed_package_not_expressible")}
        assert not (out / "birth-requirements.json").exists()


def test_a_required_capability_without_a_package_is_reported(built, tmp_path, capsys):
    """Built without its provider: the closure names none, and the report says what is missing."""
    code, report = _close(capsys, built["consumer"], built["store"], tmp_path / "alone")
    assert code == 0, report
    needs = {"capability_ref": scp.CAPABILITY, "provided_by": None}
    assert report["required_capabilities"] == [needs]
    assert "consumed_packages" not in report

    code, report = _close(
        capsys, built["consumer"], built["store"], tmp_path / "with", built["package"]
    )
    assert code == 0, report
    assert report["required_capabilities"] == [{**needs, "provided_by": scp.PROVIDER}]


@pytest.mark.parametrize("command", ["birth-closure", "package-build"])
@pytest.mark.parametrize(
    ("package", "output"),
    [
        ("out/{stage}/package", "out"),  # the output holds the package
        ("out/{stage}", "out"),  # the output is the package
        ("given", "given"),  # the output lies in the package
    ],
)
def test_output_that_meets_a_consumed_package_leaves_it_alone(
    built, tmp_path, capsys, command, package, output
):
    stage = {"birth-closure": "conformance", "package-build": "package"}[command]
    held = tmp_path / package.format(stage=stage)
    shutil.copytree(built["package"], held)
    before = _files(held)
    capsys.readouterr()
    code = main(
        scp.arguments(
            command, built["consumer"], built["store"], tmp_path / output, (held,)
        )
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert code == 2
    assert report["typed_failure"] == "OUTPUT_PATH_FORBIDDEN"
    assert stage in report["diagnostics"]["meets_source_root"]
    assert _files(held) == before


# ── a compiled module is not replaced by product source ──────────────────────


def test_product_source_under_a_compiled_modules_name_is_refused(
    built, tmp_path, capsys, monkeypatch
):
    """``<package>/__init__`` is generated; a product file imported as ``<package>`` shadows it."""
    from l9_semantic_compiler.product import dependency_closure

    held = dependency_closure._subject

    def shadowed(*args: Any, **kwargs: Any):
        subject, refusals = held(*args, **kwargs)
        assert subject is not None
        subject.accounted.append(
            {"path": f"{sdp.PACKAGE}.py", "origin": "product_authored"}
        )
        return subject, refusals

    monkeypatch.setattr(dependency_closure, "_subject", shadowed)
    product = sdp.write_product(tmp_path / "p", built["store"])
    code, report = _close(capsys, product, built["store"], tmp_path / "out")
    assert code == 2
    assert _codes(report) == {("subject", "product_source_shadows_a_compiled_module")}


# ── admitted authority ───────────────────────────────────────────────────────


def test_an_admitted_build_states_the_release_and_its_schema_digests(
    built, tmp_path, capsys
):
    product = sdp.write_product(tmp_path / "p", built["store"])
    code, report = _close(capsys, product, built["store"], tmp_path / "out")
    assert code == 0, report
    closure = json.loads((tmp_path / "out/conformance/closure.json").read_text())
    record = birth_closure.admitted_release()
    binding = closure["schema_binding"]
    assert closure["authority_status"] == binding["authority_status"] == "admitted"
    assert binding["source"] == record["source"]
    assert closure["authority_revision"] == "{repository}@{revision}".format(
        **record["source"]
    )
    assert {k: v["digest"] for k, v in binding["schemas"].items()} == {
        k: record["schemas"][k]["digest"] for k in ("conformance_ir", "fixture_ir")
    }
    # An admitted authority admits no profile the ledger does not hold (docs/adr/0035).
    lock = yaml.safe_load((product.root / "semantics.lock.yaml").read_text())
    (profile,) = lock["resolved_product_closure"]["conformance_profiles"]
    assert profile["authority_status"] == "candidate_not_admitted"


def test_the_recorded_release_is_the_pinned_one():
    """Moving the authority pin needs this record moved too, or no build states ``admitted``."""
    record = birth_closure.admitted_release()
    assert record["source"]["revision"] == compiler._CANONICAL_AUTHORITY_REVISION
    assert record["source"]["repository"] == compiler._CANONICAL_AUTHORITY_REPOSITORY
    assert record["authority_status"] == "admitted"
    bound = birth_closure.bound_schemas()[0]["schemas"]
    assert all(pin == bound[key] for key, pin in record["schemas"].items())


def test_only_that_release_and_only_without_a_candidate_is_admitted():
    binding, _ = birth_closure.bound_schemas()
    source = birth_closure.admitted_release()["source"]
    pinned = f"{source['repository']}@{source['revision']}"

    def status(
        revision: str, candidate: Any = None, fixture: str = FIXTURE_IR_SCHEMA_V1
    ) -> str:
        return birth_closure._dependency_schema_binding(
            binding, fixture, revision, candidate
        )["authority_status"]

    assert status(pinned) == "admitted"
    assert status(pinned, object()) == "candidate_not_admitted"
    # l9-conformance 0.4.0 issues no receipt for an admitted closure of a v2 fixture IR.
    assert status(pinned, fixture=FIXTURE_IR_SCHEMA_V2) == "candidate_not_admitted"
    for other in (
        "",
        source["revision"],
        pinned[:-1],
        f"Quantum-L9/.github@{'0' * 40}",
    ):
        assert status(other) == "candidate_not_admitted"


def test_a_record_with_another_digest_is_refused(monkeypatch):
    binding, schemas = birth_closure.bound_schemas()
    changed = json.loads(json.dumps(binding))
    changed["schemas"]["fixture_ir"]["digest"] = "sha256:" + "0" * 64
    monkeypatch.setattr(birth_closure, "bound_schemas", lambda: (changed, schemas))
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        birth_closure.admitted_release()
    assert refused.value.diagnostics["schema"] == "fixture_ir"
