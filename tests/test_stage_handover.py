"""A closure made from the package build an earlier command recorded (docs/adr/0043).

``package-build --stage-store`` records what it built and everything it was made from;
``birth-closure --stage-store`` uses it in place of Stages 14 and 15, or refuses it by name. The products are
synthetic: a dependency, one that composes with it, and a service that composes with another.
"""

from __future__ import annotations

import contextlib
import io
import shutil
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_layers as sl
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.compiler import SemanticCompiler
from l9_semantic_compiler.engine.partial_output import write_partial_output
from l9_semantic_compiler.engine.source_reads import recording
from l9_semantic_compiler.engine.stage_handover import StageHandover
from l9_semantic_compiler.engine.stages import StageCheckpointStore
from l9_semantic_compiler.product import birth_closure, dependency_closure
from l9_semantic_compiler.product import compiler as pc

ALPHA = sl.Layer("alpha", own=1, limit=30)
BETA = sl.Layer("beta", own=10, limit=15, upstream=(ALPHA,))
STAGE = "product.package-build"
# The release before the pinned one. No catalog a product reads differs between the two.
EARLIER_REVISION = "4926bd02"


@dataclass(frozen=True)
class Case:
    """A product, the packages it consumes, and the store its package build was recorded in."""

    product: sdp.Product
    authority: Path
    consumed: tuple[Path, ...] = ()
    store: Path | None = None

    def run(
        self, command: str, out: Path, *extra: Any
    ) -> tuple[int, dict[str, Any], str]:
        argv = sl.arguments(command, self.product, self.authority, out, self.consumed)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = main([*argv, *map(str, extra)])
        return code, yaml.safe_load(printed.getvalue()), printed.getvalue()

    def recorded(self, base: Path) -> Case:
        code, report, _ = self.run(
            "package-build", base / "built", "--stage-store", base / "store"
        )
        assert code == 0, report
        assert list(report["recorded_stages"]) == [STAGE]
        return replace(self, store=base / "store")

    def close(self, out: Path) -> tuple[int, dict[str, Any]]:
        return self.run("birth-closure", out, "--stage-store", self.store)[:2]


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _quiet(call: Callable[[], Any]) -> Any:
    with contextlib.redirect_stdout(io.StringIO()):
        return call()


@pytest.fixture(scope="module")
def authority(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


@pytest.fixture(scope="module")
def cases(authority, tmp_path_factory) -> dict[str, Case]:
    base = tmp_path_factory.mktemp("products")

    def service() -> sdp.Product:
        root = shs.write_conforming_service(base / "service", authority)
        return sdp.Product(root, sdp.commit(root), "example/order-service", None)

    def package(product: sdp.Product, out: Path) -> Path:
        code, report, _ = Case(product, authority).run("package-build", out)
        assert code == 0, report
        return out / "package"

    provider = _quiet(lambda: shs.write_provider(base / "provider", authority))
    dependency = _quiet(lambda: sl.write(ALPHA, base / "alpha", authority))
    composed = _quiet(lambda: sl.write(BETA, base / "beta", authority))
    priced = package(sdp.Product(provider, "", shs.PROVIDER, None), base / "priced")
    found = {
        "dependency": Case(dependency, authority),
        "composed": Case(composed, authority, (package(dependency, base / "below"),)),
        "service": Case(_quiet(service), authority, (priced,)),
    }
    return {name: case.recorded(base / f"of-{name}") for name, case in found.items()}


@pytest.fixture
def dependency(cases, tmp_path) -> Case:
    """The recorded dependency in a folder and a store of its own, for a test that changes them."""
    held = cases["dependency"]
    shutil.copytree(held.product.root, tmp_path / "product")
    shutil.copytree(held.store, tmp_path / "store")
    product = replace(held.product, root=tmp_path / "product")
    return replace(held, product=product, store=tmp_path / "store")


# ── the same bytes, and no stage made twice ──────────────────────────────────


def _never(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("a stage that was given is made again")


@pytest.mark.parametrize("name", ["dependency", "composed", "service"])
def test_a_closure_from_the_recorded_package_is_the_closure_from_source(
    cases, name, tmp_path, monkeypatch
):
    case = cases[name]
    code, cold, _ = case.run("birth-closure", tmp_path / "cold")
    assert code == 0, cold
    monkeypatch.setattr(birth_closure, "compile_implementation", _never)
    monkeypatch.setattr(dependency_closure, "compile_package", _never)
    code, warm = case.close(tmp_path / "warm")
    assert code == 0, warm
    assert _files(tmp_path / "warm") == _files(tmp_path / "cold")
    (checkpoint,) = StageCheckpointStore(case.store).load_all()
    assert warm.pop("reused_stages") == {STAGE: checkpoint["checkpoint_digest"]}
    assert warm == cold


def test_a_closure_from_source_makes_both_stages(cases, tmp_path, monkeypatch):
    """What the test above forbids does happen without a store, so it can fail."""
    monkeypatch.setattr(birth_closure, "compile_implementation", _never)
    with pytest.raises(AssertionError, match="made again"):
        cases["dependency"].run("birth-closure", tmp_path / "out")


def test_the_closure_holds_what_was_recorded_and_not_something_equal(
    dependency, tmp_path, monkeypatch
):
    """Another package under the same coordinates arrives in the closure: its content is used, not only named."""
    marker = b"# from the store\n"
    plain = pc.record_package_stage

    def marked(product: Any, package: Any, *args: Any, **kwargs: Any) -> str:
        artifacts = []
        manifest = yaml.safe_load(yaml.safe_dump(package.manifest))
        for artifact in package.plan.artifacts:
            if artifact.relative_path.endswith("behavior_alpha.py"):
                artifact = replace(artifact, content=artifact.content + marker)
                for entry in manifest["emission"]["artifacts"]:
                    if entry["path"] == artifact.relative_path:
                        entry["digest"] = pc.digest_bytes(artifact.content)
            artifacts.append(artifact)
        record = manifest["emission"]
        record["record_digest"] = digest(
            {k: v for k, v in record.items() if k != "record_digest"}
        )
        receipt = yaml.safe_load(yaml.safe_dump(package.receipt))
        receipt["output"]["digest"] = digest(manifest)
        body = {k: v for k, v in receipt.items() if not k.startswith("receipt_d")}
        body["receipt_identity"] = "pending"
        receipt["receipt_identity"] = "l9.receipt-instance/" + digest(body)[7:]
        receipt["receipt_digest"] = digest(
            {k: v for k, v in receipt.items() if k != "receipt_digest"}
        )
        written = {
            "evidence/artifact-manifest.yaml": manifest,
            "evidence/compilation-receipt.yaml": receipt,
        }
        plan = replace(
            package.plan,
            artifacts=tuple(
                replace(a, content=yaml.safe_dump(written[a.relative_path]).encode())
                if a.relative_path in written
                else a
                for a in artifacts
            ),
        )
        return plain(
            product,
            replace(package, plan=plan, manifest=manifest, receipt=receipt),
            *args,
            **kwargs,
        )

    monkeypatch.setattr("l9_semantic_compiler.cli.record_package_stage", marked)
    case = replace(dependency, store=None).recorded(tmp_path / "marked")
    code, report = case.close(tmp_path / "out")
    assert code == 0, report
    module = "conformance/package/src/layer_alpha/behavior_alpha.py"
    assert (tmp_path / "out" / module).read_bytes().endswith(marker)


def test_recording_changes_no_file_and_no_other_line(cases, tmp_path):
    case = cases["composed"]
    code, plain, _ = case.run("package-build", tmp_path / "plain")
    assert code == 0
    code, told, _ = case.run(
        "package-build", tmp_path / "told", "--stage-store", tmp_path / "store"
    )
    assert code == 0
    assert _files(tmp_path / "told") == _files(tmp_path / "plain")
    assert told.pop("recorded_stages") and told == plain


# ── what is not the predecessor of this closure is refused ───────────────────


def _refused(case: Case, out: Path) -> dict[str, Any]:
    """The diagnostics of the refusal; nothing is written and no earlier closure is left."""
    out.mkdir(exist_ok=True)
    (out / "birth-requirements.json").write_text("an earlier run")
    held = _files(case.store) if case.store and case.store.is_dir() else {}
    code, report = case.close(out)
    assert code == 2, report
    assert not _files(out)
    assert (_files(case.store) if held else {}) == held
    return report["diagnostics"]


def _object(case: Case) -> Path:
    (path,) = (case.store / "objects").glob("*.yaml")
    return path


@pytest.mark.parametrize(
    "damage",
    [
        lambda text: text.replace("TAKES_LESS", "TAKES_MORE", 1),
        lambda text: text.replace("source:product/src/", "source:product/new/", 1),
        lambda text: text[: len(text) // 2],
        lambda text: text + "\0",
    ],
    ids=["edited", "coordinates edited", "cut short", "not yaml"],
)
def test_a_damaged_predecessor_is_refused(dependency, tmp_path, damage):
    path = _object(dependency)
    text = path.read_text()
    assert damage(text) != text
    path.write_text(damage(text))
    assert _refused(dependency, tmp_path / "out")["problem"] == "predecessor_damaged"


@pytest.mark.parametrize("value", ["!!int ''", "!!bool maybe", "!!timestamp later"])
def test_an_object_the_parser_fails_on_is_refused(dependency, tmp_path, value):
    """Audit F291-2. PyYAML raises more than ``YAMLError`` for malformed text (``engine/loader.py``)."""
    _object(dependency).write_text(f"stage_ref: {value}\n")
    assert _refused(dependency, tmp_path / "out")["problem"] == "predecessor_damaged"


def _without_receipt(artifacts: list[dict[str, Any]]) -> None:
    artifacts[:] = [a for a in artifacts if "receipt" not in a["relative_path"]]


def _other_code(artifacts: list[dict[str, Any]]) -> None:
    module = next(a for a in artifacts if a["relative_path"].endswith(".py"))
    module["content"] += "# other\n"


def _no_files(artifacts: list[dict[str, Any]]) -> None:
    artifacts[:] = [{"relative_path": "a"}]


@pytest.mark.parametrize("change", [_without_receipt, _other_code, _no_files])
def test_a_record_that_only_agrees_with_itself_is_refused(
    dependency, tmp_path, monkeypatch, change
):
    """Every digest of the store is right, and what it holds is not the package its evidence attests."""
    plain = StageHandover.record

    def record(self: Any, payload: Any, **kwargs: Any) -> str:
        change(payload)
        return plain(self, payload, **kwargs)

    monkeypatch.setattr(StageHandover, "record", record)
    case = replace(dependency, store=None).recorded(tmp_path / "again")
    code, report = case.close(tmp_path / "out")
    assert code == 2 and not _files(tmp_path / "out")
    assert report["diagnostics"]["problem"] == "predecessor_damaged"


def test_an_absent_predecessor_is_refused_and_not_made_from_source(cases, tmp_path):
    (tmp_path / "empty").mkdir()
    for store in (tmp_path / "nothing", tmp_path / "empty"):
        told = _refused(replace(cases["dependency"], store=store), tmp_path / "out")
        assert told["problem"] == "predecessor_absent"
        assert told["stage"] == STAGE


def test_the_predecessor_of_another_product_is_refused(cases, tmp_path):
    case = replace(cases["dependency"], store=cases["service"].store)
    told = _refused(case, tmp_path / "out")
    assert told["problem"] == "predecessor_of_another_product"
    assert told["product_ref"] == ALPHA.product
    assert told["recorded_products"] == [shs.PRODUCT]


def _edited(name: str) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        path = root / name
        path.write_text(path.read_text() + "\n# later\n")

    return edit


def _new_module(root: Path) -> None:
    (root / "src/layer_alpha/later.py").write_text("LATER = 1\n")


@pytest.mark.parametrize(
    ("edit", "changed"),
    [
        (_edited("src/layer_alpha/calls.py"), "product/src/layer_alpha/calls.py"),
        (_edited("src/layer_alpha/adapters.py"), "product/src/layer_alpha/adapters.py"),
        (_edited("contracts/alpha.yaml"), "product/contracts/alpha.yaml"),
        (_new_module, "product/src/layer_alpha/later.py"),
        (
            lambda root: (root / "src/layer_alpha/behavior_alpha").mkdir(),
            "product/src/layer_alpha/behavior_alpha",
        ),
    ],
    ids=["own module", "own adapter", "contract", "new module", "new directory"],
)
def test_changed_source_makes_the_predecessor_stale(
    dependency, tmp_path, edit, changed
):
    """Also a change that leaves every byte of the package as it was."""
    edit(dependency.product.root)
    told = _refused(dependency, tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert changed in told["differs_in"]["source"]


@pytest.mark.parametrize("later", ["support.py", "tools/support.py"])
def test_a_file_stage_14_looked_for_and_did_not_find_is_part_of_its_input(
    cases, tmp_path, later
):
    """Audit F291-1. The base class of an adapter is looked for up to the root of the repository.

    While no file holds it, the adapter counts as realized. With the file it only raises, so the product is
    refused from source. The record was made before, and nothing it names has changed.
    """
    held = cases["composed"]
    root = tmp_path / "product"
    shutil.copytree(held.product.root, root)
    module = later.removesuffix(".py").replace("/", ".")
    (root / "src/layer_beta/adapters.py").write_text(
        f"from {module} import Base\n\n\nclass AlphaPort(Base):\n"
        "    async def answer(self, *, units):\n        raise NotImplementedError\n"
    )

    def at_its_commit() -> Case:
        commit = _quiet(lambda: sdp.commit(root))
        return replace(held, product=replace(held.product, root=root, commit=commit))

    store = ("--stage-store", tmp_path / "store")
    code, _, _ = at_its_commit().run("package-build", tmp_path / "built", *store)
    if code == 2:
        return  # to record nothing is an answer too
    (root / later).parent.mkdir(exist_ok=True)
    (root / later).write_text("class Base:\n    pass\n")
    case = at_its_commit()
    assert case.run("birth-closure", tmp_path / "cold")[0] == 2
    assert case.run("birth-closure", tmp_path / "warm", *store)[0] == 2


def test_a_changed_declaration_makes_the_predecessor_stale(dependency, tmp_path):
    path = dependency.product.root / "repository-spec.yaml"
    document = yaml.safe_load(path.read_text())
    document["packaging"]["version"] = "0.2.0"
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    told = _refused(dependency, tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert "repository-spec" in told["differs_in"]["declaration"]


def test_a_predecessor_of_another_compiler_version_is_refused(
    cases, tmp_path, monkeypatch
):
    before = SemanticCompiler.version
    monkeypatch.setattr(SemanticCompiler, "version", "999.0.0")
    told = _refused(cases["dependency"], tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert told["differs_in"]["compiler_version"] == {
        "recorded": before,
        "expected": "999.0.0",
    }


def test_a_predecessor_of_another_authority_revision_is_refused(dependency, tmp_path):
    """Both revisions are pinned and complete: with the earlier lock the product builds on its own."""
    (earlier,) = (
        r for r in pc._HISTORICAL_REPLAY_CATALOG_PINS if r.startswith(EARLIER_REVISION)
    )
    lock = dependency.product.root / "semantics.lock.yaml"
    lock.write_text(lock.read_text().replace(pc._CANONICAL_AUTHORITY_REVISION, earlier))
    given = [
        *("--source-root", str(dependency.product.root)),
        *("--output-dir", str(tmp_path / "out")),
    ]
    assert _quiet(lambda: main(["package-build", *given])) == 0
    shutil.rmtree(tmp_path / "out")
    printed = io.StringIO()
    given += ["--source-revision", dependency.product.commit]
    with contextlib.redirect_stdout(printed):
        code = main(["birth-closure", *given, "--stage-store", str(dependency.store)])
    told = yaml.safe_load(printed.getvalue())["diagnostics"]
    assert code == 2 and not (tmp_path / "out").exists()
    assert told["problem"] == "predecessor_stale"
    revision = told["differs_in"]["authority_revision"]
    assert revision["recorded"].endswith(pc._CANONICAL_AUTHORITY_REVISION)
    assert revision["expected"].endswith(earlier)


def test_a_predecessor_built_against_other_packages_is_refused(
    cases, authority, tmp_path
):
    other = _quiet(lambda: sl.write(replace(ALPHA, own=2), tmp_path / "a", authority))
    code, report, _ = Case(other, authority).run("package-build", tmp_path / "other")
    assert code == 0, report
    case = replace(cases["composed"], consumed=(tmp_path / "other/package",))
    told = _refused(case, tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert told["differs_in"]["consumed_package"] == [ALPHA.product]
    told = _refused(replace(case, consumed=()), tmp_path / "out")
    assert told["differs_in"]["consumed_package"] == [ALPHA.product]


def test_the_closest_of_several_predecessors_is_the_one_told_of(dependency, tmp_path):
    """After two rebuilds the store holds three, and the refusal names the one change since the last."""
    root = dependency.product.root
    _edited("src/layer_alpha/calls.py")(root)
    _new_module(root)
    code, report, _ = dependency.run(
        "package-build", tmp_path / "b", "--stage-store", dependency.store
    )
    assert code == 0, report
    _edited("src/layer_alpha/later.py")(root)
    told = _refused(dependency, tmp_path / "out")
    assert told["differs_in"] == {"source": ["product/src/layer_alpha/later.py"]}


# ── a refused build is no predecessor ────────────────────────────────────────


def test_a_refused_build_records_nothing(dependency, tmp_path):
    path = dependency.product.root / "behavior/order.yaml"
    document = yaml.safe_load(path.read_text())
    document["finish"] = {"outcome": "nobody_declares_this"}
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    code, report, _ = dependency.run(
        "package-build", tmp_path / "out", "--stage-store", tmp_path / "later"
    )
    assert code == 2 and "recorded_stages" not in report
    assert not (tmp_path / "later").exists()


def _partial(base: Path) -> Path:
    write_partial_output(base / "p", document={}, model={}, modules={})
    return base / "p/partial"


@pytest.mark.parametrize("given", ["partial", ".", "package"])
def test_a_partial_output_is_never_a_predecessor(cases, tmp_path, given):
    _partial(tmp_path)
    case = replace(cases["dependency"], store=tmp_path / "p" / given)
    assert _refused(case, tmp_path / "out")["problem"] == "build_is_partial"


# ── where a store does not apply, and where it may not lie ───────────────────


def test_a_store_in_the_product_source_or_the_output_is_refused(dependency, tmp_path):
    inside = dependency.product.root / "src/store"
    for command in ("package-build", "birth-closure"):
        code, report, _ = dependency.run(
            command, tmp_path / "out", "--stage-store", inside
        )
        assert code == 2 and report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
        assert not inside.exists()
    held = tmp_path / "out/conformance/store"
    shutil.copytree(dependency.store, held)
    code, report, _ = dependency.run(
        "birth-closure", tmp_path / "out", "--stage-store", held
    )
    assert code == 2 and report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
    assert _files(held) == _files(dependency.store)


def test_a_product_that_needs_no_closure_takes_no_store(dependency, tmp_path):
    path = dependency.product.root / "product-topology.yaml"
    document = yaml.safe_load(path.read_text())
    document["conformance"]["final_conformance_required"] = False
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    told = _refused(dependency, tmp_path / "out")
    assert [r["code"] for r in told["refusals"]] == ["stage_store_not_applicable"]


def test_a_store_that_is_a_file_is_refused(dependency, tmp_path):
    (tmp_path / "file").write_text("")
    code, report, _ = dependency.run(
        "package-build", tmp_path / "out", "--stage-store", tmp_path / "file"
    )
    assert code == 2
    assert report["diagnostics"]["problem"] == "stage_store_unusable"


# ── the coordinates name every product file the two stages read ──────────────


def test_a_file_the_record_would_not_name_stops_it(dependency, tmp_path, monkeypatch):
    """If a pass ever reads a product file the coordinates leave out, recording says so."""
    (dependency.product.root / "notes.txt").write_text("unnamed")
    plain = pc.compile_package

    def reads_more(*args: Any, **kwargs: Any) -> Any:
        (dependency.product.root / "notes.txt").read_text()
        return plain(*args, **kwargs)

    monkeypatch.setattr("l9_semantic_compiler.cli.compile_package", reads_more)
    code, report, _ = dependency.run(
        "package-build", tmp_path / "out", "--stage-store", tmp_path / "s"
    )
    assert code == 2
    assert report["diagnostics"] == {
        "problem": "stage_input_not_bound",
        "files": ["notes.txt"],
    }
    assert not (tmp_path / "s").exists()


def test_a_recording_lists_what_was_read_below_a_directory(tmp_path):
    (tmp_path / "in").mkdir()
    for name in ("in/a", "in/b", "c"):
        (tmp_path / name).write_text(name)
    with recording() as reads:
        (tmp_path / "in/a").read_text()
        (tmp_path / "c").read_text()
    assert reads.below(tmp_path / "in") == {Path("a")}
