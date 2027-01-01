"""What a refused build leaves beside its refusal, and that nothing takes it for a product (ADR-0040)."""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
import synthetic_http_service as shs
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
from l9_semantic_compiler.engine.partial_output import (
    PARTIAL_MODEL_SCHEMA,
    PARTIAL_SCHEMA,
    PARTIAL_STAGES_SCHEMA,
    clear_partial_output,
    refuse_partial_output,
)
from l9_semantic_compiler.product import compiler as pc

NOT_CONSUMABLE = {
    "status": "partial",
    "consumable": False,
    "admission": "refused",
    "deployment": "refused",
    "realized": False,
}
OPEN_QUESTION = "who approves it"


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


def _run(capsys, command: str, root: Path, out: Path, *extra: Any) -> tuple[int, dict]:
    capsys.readouterr()
    code = main(
        [command, "--source-root", str(root), "--output-dir", str(out)]
        + [str(e) for e in extra]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


def _listing(out: Path) -> dict[str, Any]:
    return yaml.safe_load((out / "partial/partial-build.yaml").read_text())


def _undecided(document: dict[str, Any]) -> None:
    document["unresolved"] = [OPEN_QUESTION]


# ── a composed service with one refused operation and one sound one ──────────


def _two_operations(root: Path, store: Path, *, sound: bool = False) -> Path:
    """The composed service with a second operation, ``review``, refused unless *sound*."""
    review = shs.behavior()
    review["contract"]["ref"] = "example.behavior/review@1"
    review["operation"]["ref"] = "review"
    if not sound:
        _undecided(review)
    text = yaml.safe_dump(review, sort_keys=False)

    def topology(t: dict[str, Any]) -> None:
        shs.composes(t)
        surfaces = t["interfaces"]["public_programmatic_surfaces"]
        surfaces.append(
            surfaces[0]
            | {"id": "review", "behavior_contract_ref": review["contract"]["ref"]}
        )
        t["contracts"]["behavior"].append(
            {
                "ref": review["contract"]["ref"],
                "digest": "sha256:" + hashlib.sha256(text.encode()).hexdigest(),
            }
        )
        t["effects"]["consequential_operations"].append("review")

    def repository(r: dict[str, Any]) -> None:
        shs.pins(r)
        r["source_surfaces"]["authoritative"]["domain"].append(
            {
                "path": "behavior/review.yaml",
                "semantic_role": "behavior_contract",
                "coordinate": review["contract"]["ref"],
            }
        )

    return shs.write_service(
        root,
        store,
        edit_topology=topology,
        edit_repository=repository,
        more_source=lambda at: (at / "behavior/review.yaml").write_text(text) and None,
    )


@pytest.fixture(scope="module")
def provider(store, tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("provider")
    root = shs.write_provider(base / "product", store)
    assert (
        main(
            ["package-build", "--source-root", str(root)]
            + ["--output-dir", str(base / "out")]
        )
        == 0
    )
    return base / "out" / "package"


@pytest.fixture(scope="module")
def service(store, tmp_path_factory) -> Path:
    return _two_operations(tmp_path_factory.mktemp("service") / "p", store)


@pytest.mark.parametrize("command", ["product-build", "package-build"])
def test_one_refused_contract_leaves_the_model_and_the_accepted_operations(
    capsys, tmp_path, service, provider, command
):
    """RC-2: the composition check refuses, and used to leave nothing at all."""
    out = tmp_path / "out"
    code, report = _run(capsys, command, service, out, "--consumed-package", provider)

    assert (code, report["status"]) == (2, "refused")
    assert "example.behavior/review@1" in report["diagnostics"]["refused"]
    assert report["partial"]["status"] == "partial"
    assert report["partial"]["accepted_operations"] == ["order"]
    assert report["partial"]["refused_operations"] == ["review"]
    assert not (out / "package").exists()
    assert {p.name for p in out.iterdir()} == {"partial"}

    listing = _listing(out)
    assert listing.items() >= NOT_CONSUMABLE.items()
    assert listing["schema"] == PARTIAL_SCHEMA
    assert listing["command"] == command
    assert listing["refusal"]["message"] == report["message"]
    (accepted,) = listing["accepted_operations"]
    assert accepted["behavior_contract_ref"] == "example.behavior/order@1"
    (refused,) = listing["refused_operations"]
    assert "unresolved" in refused["reason"]

    model = yaml.safe_load((out / "partial/product-model.partial.yaml").read_text())
    assert model.items() >= NOT_CONSUMABLE.items()
    assert model["schema"] == PARTIAL_MODEL_SCHEMA
    manifest = model["model"]["product_manifest"]
    assert manifest["product"]["id"] == shs.PRODUCT
    assert (
        "behavior_contract:example.behavior/review@1:refused"
        in (manifest["unresolved"])
    )


def test_a_partial_output_attests_every_file_it_holds(
    capsys, tmp_path, service, provider
):
    out = tmp_path / "out"
    _run(capsys, "package-build", service, out, "--consumed-package", provider)
    listing = _listing(out)
    body = {k: v for k, v in listing.items() if k != "document_digest"}
    assert listing["document_digest"] == digest(body)
    held = {
        str(p.relative_to(out / "partial")): digest_bytes(p.read_bytes())
        for p in (out / "partial").rglob("*")
        if p.is_file() and p.name != "partial-build.yaml"
    }
    assert held == {e["path"]: e["digest"] for e in listing["files"]}


def test_the_sound_service_has_no_partial_output(capsys, tmp_path, store, provider):
    root = _two_operations(tmp_path / "p", store, sound=True)
    out = tmp_path / "out"
    code, report = _run(
        capsys, "package-build", root, out, "--consumed-package", provider
    )
    assert (code, report["status"]) == (0, "built_unrealized")
    assert "partial" not in report
    assert not (out / "partial").exists()


# ── a dependency: no composition, one of two operations refused ──────────────


def test_a_core_with_one_refused_contract_leaves_the_others(capsys, tmp_path, store):
    product = sbd.write_product(
        tmp_path / "p", store, contracts={"coverage_judge": _undecided}
    )
    out = tmp_path / "out"
    code, report = _run(capsys, "package-build", product.root, out)
    assert (code, report["status"]) == (2, "refused")
    assert not (out / "package").exists()
    assert report["partial"]["accepted_operations"] == ["bump_counter"]
    assert report["partial"]["refused_operations"] == ["coverage_judge"]
    (accepted,) = _listing(out)["accepted_operations"]
    assert "waits_for" not in accepted


# ── a node: every contract sound, one adapter open ───────────────────────────


def _open_adapter(t: dict[str, Any]) -> None:
    called = t["adapters"]["integration"][0]
    del called["implementation_ref"]


def test_an_open_adapter_does_not_hide_the_generated_behavior(capsys, tmp_path):
    """SCE-2: the code of a complete behavior was written only when the whole node was."""
    root = tmp_path / "p"
    sbn.write_product(root, "orders", topology=_open_adapter)
    out = tmp_path / "out"
    code, report = _run(
        capsys, "node-build", root, out, "--target-binding", sbn.BINDING
    )
    assert (code, report["status"]) == (2, "unresolved")
    assert not (out / "node").exists()
    actions = list(sbn.PRODUCTS["orders"]["actions"])
    assert report["partial"]["accepted_operations"] == actions
    listing = _listing(out)
    waiting = [e for e in listing["accepted_operations"] if "waits_for" in e]
    assert waiting and all(
        "example.port/order-store" in e["waits_for"] for e in waiting
    )
    for entry in listing["accepted_operations"]:
        source = (out / "partial" / entry["module"]).read_text()
        assert source.startswith("# PARTIAL OUTPUT of a refused build.")
        assert entry["behavior_contract_ref"] in source
        compile(source, entry["module"], "exec")


# ── nothing takes it for a product ───────────────────────────────────────────


@pytest.fixture(scope="module")
def partial(store, tmp_path_factory) -> Path:
    """The output directory of a refused core; its product is what a consumer would compose with."""
    base = tmp_path_factory.mktemp("partial")

    root = shs.write_service(
        base / "p",
        store,
        document=next(
            iter(shs._composition_base()["packages"][0]["documents"].values())
        ),
        edit_topology=_with_a_refused_twin(base),
        edit_repository=_with_the_twin_declared,
        more_source=lambda at: _twin_file(at),
    )
    assert (
        main(
            ["package-build", "--source-root", str(root)]
            + ["--output-dir", str(base / "out")]
        )
        == 2
    )
    assert (base / "out/partial/partial-build.yaml").is_file()
    return base / "out"


def _twin() -> dict[str, Any]:
    (document,) = shs._composition_base()["packages"][0]["documents"].values()
    twin = copy.deepcopy(document)
    twin["contract"]["ref"] = "example.behavior/quote-twin@1"
    twin["operation"]["ref"] = "quote_twin"
    _undecided(twin)
    return twin


def _twin_file(at: Path) -> None:
    (at / "behavior/twin.yaml").write_text(yaml.safe_dump(_twin(), sort_keys=False))


def _with_a_refused_twin(base: Path):
    def edit(t: dict[str, Any]) -> None:
        shs._provides(t)
        surfaces = t["interfaces"]["public_programmatic_surfaces"]
        surfaces.append(
            surfaces[0]
            | {
                "id": "quote_twin",
                "behavior_contract_ref": "example.behavior/quote-twin@1",
            }
        )
        raw = yaml.safe_dump(_twin(), sort_keys=False).encode()
        t["contracts"]["behavior"].append(
            {"ref": "example.behavior/quote-twin@1", "digest": sbn.sha256(raw)}
        )

    return edit


def _with_the_twin_declared(r: dict[str, Any]) -> None:
    shs._provider_repository(r)
    r["source_surfaces"]["authoritative"]["domain"].append(
        {
            "path": "behavior/twin.yaml",
            "semantic_role": "behavior_contract",
            "coordinate": "example.behavior/quote-twin@1",
        }
    )


# The directory itself, the build around it, and the package that is not there.
GIVEN = ("partial", ".", "package")


@pytest.mark.parametrize("given", GIVEN)
@pytest.mark.parametrize("command", ["product-build", "package-build", "birth-closure"])
def test_no_command_composes_with_a_partial_package(
    capsys, tmp_path, store, partial, given, command
):
    consumer = _two_operations(tmp_path / "consumer", store, sound=True)
    extra: list[Any] = ["--consumed-package", partial / given]
    if command == "birth-closure":
        extra += ["--source-revision", "0" * 40]
    code, report = _run(capsys, command, consumer, tmp_path / "out", *extra)
    assert (code, report["status"]) == (2, "refused")
    assert report["diagnostics"]["problem"] == "build_is_partial"
    # The product that would consume it is not described by a partial output of its own.
    assert not (tmp_path / "out/partial").exists()


@pytest.mark.parametrize(
    "reader",
    [
        pc.verify_package_build,
        pc.package_files,
        pc.verify_node_build,
        pc.verify_implementation_build,
    ],
)
def test_no_reader_of_a_finished_output_takes_a_partial_one(partial, reader):
    with pytest.raises(UnsatisfiedPrecondition) as caught:
        reader(partial / "partial")
    assert caught.value.diagnostics["problem"] == "build_is_partial"


def test_no_file_of_it_has_the_name_or_the_schema_of_a_finished_one(partial):
    """A reader outside this compiler looks for a name or a schema, and finds neither."""
    files = [p for p in (partial / "partial").rglob("*") if p.is_file()]
    assert files
    for path in files:
        assert ".partial" in path.name or path.name == "partial-build.yaml"
        assert path.suffix != ".py"
        if path.suffix == ".yaml":
            schema = yaml.safe_load(path.read_text())["schema"]
            assert schema in (
                PARTIAL_SCHEMA,
                PARTIAL_MODEL_SCHEMA,
                PARTIAL_STAGES_SCHEMA,
            )


def test_the_partial_product_model_is_never_lowered(service, provider):
    paths = {
        "topology_path": service / "product-topology.yaml",
        "repository_path": service / "repository-spec.yaml",
        "workflow_path": service / "workflow-spec.yaml",
        "authority_lock_path": service / "semantics.lock.yaml",
    }
    product = pc.compile_product(
        **paths, consumed_packages=[provider], over_refused_behavior=True
    )
    assert product.resolved is False
    with pytest.raises(UnsatisfiedPrecondition) as caught:
        pc.compile_implementation(
            product,
            authority_lock_path=paths["authority_lock_path"],
            repository_path=paths["repository_path"],
            target_binding=shs.BINDING,
        )
    assert "manifest_unresolved_not_empty" in caught.value.diagnostics["failed"]


# ── its place on disk ────────────────────────────────────────────────────────


def test_a_later_run_removes_it_and_keeps_what_it_did_not_write(
    capsys, tmp_path, store
):
    root, out = tmp_path / "p", tmp_path / "out"
    product = sbd.write_product(root, store, contracts={"coverage_judge": _undecided})
    _run(capsys, "package-build", product.root, out)
    note = out / "partial/note.txt"
    note.write_text("mine")
    sound = sbd.write_product(tmp_path / "q", store)
    code, report = _run(capsys, "package-build", sound.root, out)
    assert (code, "partial" in report) == (0, False)
    assert [p.name for p in (out / "partial").rglob("*")] == ["note.txt"]


def test_a_listing_cannot_name_a_file_outside_its_directory(tmp_path):
    keep = tmp_path / "keep.txt"
    keep.write_text("x")
    (tmp_path / "partial").mkdir()
    (tmp_path / "partial/partial-build.yaml").write_text(
        yaml.safe_dump({"schema": PARTIAL_SCHEMA, "files": [{"path": "../keep.txt"}]})
    )
    clear_partial_output(tmp_path)
    assert keep.read_text() == "x"
    assert not (tmp_path / "partial").exists()


def test_a_finished_output_beside_a_partial_one_is_still_read(tmp_path):
    (tmp_path / "partial").mkdir()
    (tmp_path / "partial/partial-build.yaml").write_text("{}")
    (tmp_path / "package").mkdir()
    refuse_partial_output(tmp_path / "package")


# ── what stands in its way never replaces the refusal (audit F286-2) ─────────


def _a_file(out: Path) -> None:
    (out / "partial").write_text("mine")


def _a_folder_with_the_name_of_the_model(out: Path) -> None:
    (out / "partial/product-model.partial.yaml").mkdir(parents=True)


def _a_listing_cut_short(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/partial-build.yaml").write_text("files: [")


def _a_listing_of_no_files(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/partial-build.yaml").write_text(
        yaml.safe_dump({"schema": PARTIAL_SCHEMA, "files": 3})
    )


OBSTACLES = (
    _a_file,
    _a_folder_with_the_name_of_the_model,
    _a_listing_cut_short,
    _a_listing_of_no_files,
)


@pytest.mark.parametrize("obstacle", OBSTACLES, ids=lambda o: o.__name__.strip("_"))
@pytest.mark.parametrize("sound", [True, False], ids=["sound", "refused"])
def test_an_obstacle_leaves_the_answer_of_the_build_as_it_is(
    capsys, tmp_path, store, obstacle, sound
):
    contracts = {} if sound else {"coverage_judge": _undecided}
    product = sbd.write_product(tmp_path / "p", store, contracts=contracts)
    out = tmp_path / "out"
    out.mkdir()
    obstacle(out)
    code, report = _run(capsys, "package-build", product.root, out)
    expected = (0, "built_unrealized") if sound else (2, "refused")
    assert (code, report["status"]) == expected


def test_a_partial_folder_that_leads_elsewhere_is_not_written_through(
    capsys, tmp_path, store
):
    product = sbd.write_product(
        tmp_path / "p", store, contracts={"coverage_judge": _undecided}
    )
    out, elsewhere = tmp_path / "out", tmp_path / "elsewhere"
    out.mkdir()
    elsewhere.mkdir()
    (out / "partial").symlink_to(elsewhere, target_is_directory=True)
    code, report = _run(capsys, "package-build", product.root, out)
    assert (code, report["status"]) == (2, "refused")
    assert list(elsewhere.iterdir()) == []
