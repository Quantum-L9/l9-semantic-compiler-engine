"""What stands where a partial output goes is named beside the build's own answer and left alone (ADR-0040).

The auditor's cases of finding F286-2 are in ``tests/test_partial_build.py``. These add every command, what is
reported, and that nothing of someone else's is changed: neither in the folder nor where a link leads.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
import synthetic_http_service as shs
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine import partial_output
from l9_semantic_compiler.engine.partial_output import (
    PARTIAL_SCHEMA,
    clear_partial_output,
    write_partial_output,
)


def _run(capsys, command: str, root: Path, out: Path, *extra: Any) -> tuple[int, dict]:
    capsys.readouterr()
    argv = [command, "--source-root", root, "--output-dir", out, *extra]
    code = main([str(a) for a in argv])
    return code, yaml.safe_load(capsys.readouterr().out)


def _undecided(document: dict[str, Any]) -> None:
    document["unresolved"] = ["who approves it"]


def _tree(root: Path) -> dict[str, Any]:
    """Every entry below *root*: a link by where it leads, a file by its bytes, a folder by None."""
    return {
        p.relative_to(root).as_posix(): os.readlink(p)
        if p.is_symlink()
        else p.read_bytes()
        if p.is_file()
        else None
        for p in sorted(root.rglob("*"))
    }


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


@pytest.fixture(scope="module")
def dependency(store, tmp_path_factory) -> Path:
    return sbd.write_product(tmp_path_factory.mktemp("sound") / "p", store).root


@pytest.fixture(scope="module")
def refused(store, tmp_path_factory) -> tuple[Path, Path]:
    """A composed service whose own operation is refused beside a sound one, and the package it consumes."""
    base = tmp_path_factory.mktemp("refused")
    provider = shs.write_provider(base / "provider", store)
    argv = ["package-build", "--source-root", provider, "--output-dir", base / "built"]
    assert main([str(a) for a in argv]) == 0
    review = shs.behavior()
    review["contract"]["ref"] = "example.behavior/review@1"
    review["operation"]["ref"] = "review"
    _undecided(review)
    text = yaml.safe_dump(review, sort_keys=False)

    def topology(t: dict[str, Any]) -> None:
        shs.composes(t)
        surfaces = t["interfaces"]["public_programmatic_surfaces"]
        named = {"id": "review", "behavior_contract_ref": review["contract"]["ref"]}
        surfaces.append(surfaces[0] | named)
        digest = partial_output.digest_bytes(text.encode())
        t["contracts"]["behavior"].append(
            {"ref": review["contract"]["ref"], "digest": digest}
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

    def source(at: Path) -> None:
        (at / "behavior/review.yaml").write_text(text)

    root = shs.write_service(
        base / "service",
        store,
        edit_topology=topology,
        edit_repository=repository,
        more_source=source,
    )
    return root, base / "built/package"


# ── what can stand there ─────────────────────────────────────────────────────


def _a_file(out: Path) -> None:
    (out / "partial").write_text("mine")


def _a_listing_cut_short(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/partial-build.yaml").write_text("files: [")


def _someone_elses_listing(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/partial-build.yaml").write_text("files: [{path: ../kept}]\n")
    (out / "kept").write_text("kept")


def _a_link(out: Path) -> None:
    """To a folder that holds a partial output of this compiler, so that following it would remove that."""
    elsewhere = out.parent / "elsewhere"
    write_partial_output(elsewhere, document={}, model={}, modules={"m.partial": b"x"})
    (out / "partial").symlink_to(elsewhere / "partial", target_is_directory=True)


def _a_link_to_a_listing(out: Path) -> None:
    """The listing of another partial output, and a file here with a name it lists."""
    elsewhere = out.parent / "elsewhere"
    write_partial_output(elsewhere, document={}, model={}, modules={"m.partial": b"x"})
    (out / "partial").mkdir()
    (out / "partial/m.partial").write_text("mine")
    (out / "partial/partial-build.yaml").symlink_to(
        elsewhere / "partial/partial-build.yaml"
    )


def _a_listing_whose_paths_are_no_text(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/partial-build.yaml").write_text(
        yaml.safe_dump({"schema": PARTIAL_SCHEMA, "files": [{"path": 3}]})
    )


def _a_folder_with_the_name_of_the_model(out: Path) -> None:
    (out / "partial/product-model.partial.yaml").mkdir(parents=True)


def _someone_elses_model(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/product-model.partial.yaml").write_text("mine")


def _a_link_within(out: Path) -> None:
    (out.parent / "elsewhere").mkdir()
    (out / "partial").mkdir()
    (out / "partial/behavior").symlink_to(
        out.parent / "elsewhere", target_is_directory=True
    )


def _a_file_named_behavior(out: Path) -> None:
    (out / "partial").mkdir()
    (out / "partial/behavior").write_text("mine")


ALWAYS_NAMED = (
    _a_file,
    _a_listing_cut_short,
    _a_listing_whose_paths_are_no_text,
    _someone_elses_listing,
    _a_link,
    _a_link_to_a_listing,
)
# Only in the way of a partial output, so a sound build has nothing to say of it.
NAMED_WHEN_REFUSED = (
    _a_folder_with_the_name_of_the_model,
    _someone_elses_model,
    _a_link_within,
    _a_file_named_behavior,
)
every_obstacle = pytest.mark.parametrize(
    "obstacle",
    [*ALWAYS_NAMED, *NAMED_WHEN_REFUSED],
    ids=lambda o: o.__name__.strip("_"),
)


def _obstructed(
    tmp_path: Path, obstacle: Callable[[Path], None]
) -> tuple[Path, dict[str, Any]]:
    out = tmp_path / "w/out"
    out.mkdir(parents=True)
    obstacle(out)
    return out, _tree(tmp_path / "w")


# ── the answer of the build, and the obstacle beside it ──────────────────────


@pytest.mark.parametrize("command", ["product-build", "package-build"])
@every_obstacle
def test_a_refused_build_names_the_obstacle_and_leaves_it(
    capsys, tmp_path, refused, obstacle, command
):
    root, provider = refused
    out, held = _obstructed(tmp_path, obstacle)
    code, report = _run(capsys, command, root, out, "--consumed-package", provider)
    assert (code, report["status"]) == (2, "refused")
    assert "partial" not in report
    assert report["partial_obstacle"]["path"].startswith(str(out / "partial"))
    assert report["partial_obstacle"]["problem"]
    after = _tree(tmp_path / "w")
    assert after.items() >= held.items()
    # Nothing new where a partial output goes, or where a link leads.
    places = ("out/partial", "elsewhere")
    assert not [n for n in after.keys() - held.keys() if n.startswith(places)]


@pytest.mark.parametrize("command", ["implementation-build", "package-build"])
@every_obstacle
def test_a_sound_build_is_built_beside_the_obstacle(
    capsys, tmp_path, dependency, obstacle, command
):
    """Also ``implementation-build``, which reads its own output again from the folder the obstacle is in."""
    out, held = _obstructed(tmp_path, obstacle)
    binding = ("--target-binding", "l9.binding/python-dependency-package@2")
    extra = binding if command == "implementation-build" else ()
    code, report = _run(capsys, command, dependency, out, *extra)
    assert code == 0, report
    assert ("partial_obstacle" in report) == (obstacle in ALWAYS_NAMED)
    assert _tree(tmp_path / "w").items() >= held.items()


@pytest.mark.parametrize("obstacle", [_a_file, _a_link])
def test_a_node_is_built_beside_the_obstacle(capsys, tmp_path, obstacle):
    root = tmp_path / "p"
    sbn.write_product(root, "orders")
    out, held = _obstructed(tmp_path, obstacle)
    binding = ("--target-binding", "l9.binding/python-gate-node@2")
    code, report = _run(capsys, "node-build", root, out, *binding)
    assert (code, report["status"]) == (0, "built_unrealized")
    assert report["partial_obstacle"]["path"] == str(out / "partial")
    assert _tree(tmp_path / "w").items() >= held.items()


def test_a_partial_folder_that_leads_into_the_source_is_not_followed(
    capsys, tmp_path, dependency
):
    (tmp_path / "out").mkdir()
    (tmp_path / "out/partial").symlink_to(dependency, target_is_directory=True)
    held = _tree(dependency)
    code, report = _run(capsys, "package-build", dependency, tmp_path / "out")
    assert (code, report["status"]) == (0, "built_unrealized")
    assert report["partial_obstacle"]["path"] == str(tmp_path / "out/partial")
    assert _tree(dependency) == held


# ── what is the compiler's own is removed, and nothing half-written stays ────


def test_what_lies_beside_an_own_partial_output_stays_when_it_is_cleared(tmp_path):
    write_partial_output(
        tmp_path, document={}, model={}, modules={"behavior/a.py.partial": b"x"}
    )
    (tmp_path / "partial/notes.txt").write_text("mine")
    clear_partial_output(tmp_path)
    assert _tree(tmp_path) == {"partial": None, "partial/notes.txt": b"mine"}


def test_a_partial_output_that_cannot_be_removed_does_not_end_the_build(
    tmp_path, monkeypatch
):
    write_partial_output(tmp_path, document={}, model={}, modules={"a": b"x"})
    held = _tree(tmp_path)

    def denied(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setattr(Path, "unlink", denied)
    clear_partial_output(tmp_path)
    assert _tree(tmp_path) == held


def test_a_file_in_the_place_of_a_folder_is_seen_before_anything_is_written(
    tmp_path, monkeypatch
):
    _a_file_named_behavior(tmp_path)
    monkeypatch.setattr(partial_output, "atomic_write_if_changed_text", pytest.fail)
    modules = {"behavior/a.py.partial": b"x"}
    with pytest.raises(partial_output.PartialOutputObstructed) as caught:
        write_partial_output(tmp_path, document={}, model={}, modules=modules)
    place = tmp_path / "partial/behavior/a.py.partial"
    assert caught.value.diagnostics["path"] == str(place)


def test_a_write_that_fails_half_way_leaves_nothing_and_says_so(tmp_path, monkeypatch):
    plain, calls = partial_output.atomic_write_if_changed_text, []

    def full(path: Path, text: str) -> bool:
        calls.append(path)
        if len(calls) == 2:
            raise OSError(28, "No space left on device")
        return plain(path, text)

    monkeypatch.setattr(partial_output, "atomic_write_if_changed_text", full)
    with pytest.raises(partial_output.PartialOutputObstructed) as caught:
        write_partial_output(tmp_path, document={}, model={}, modules={"a": b"x"})
    assert "No space left" in caught.value.diagnostics["problem"]
    assert _tree(tmp_path) == {}
