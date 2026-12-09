"""tools/mutation_witness.py: catalog checks, exact application, kill classification (offline).

The live witness needs a rehearsal venv and runs State code, so it is evidence, not a CI test
(``docs/evidence/sce-sprint/S4-mutation-witness``). These tests pin the parts that decide its
verdict: a malformed catalog or an ambiguous mutation is refused before anything runs; a mutation
edits only a disposable copy; a mutant is killed only when a baseline-*passing* case stops passing;
a run that did not complete kills nothing; and every mutation in the committed State catalog applies
exactly once to the frozen specimen source without modifying it.
"""

from __future__ import annotations

import hashlib
import sys
import tarfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import mutation_witness as mw  # noqa: E402

CATALOG = ROOT / "tests/fixtures/mutation/l9-state-354a177.yaml"


def _catalog(tmp_path: Path, mutants: list[dict], **top) -> Path:
    doc = {
        "schema": mw.CATALOG_SCHEMA,
        "specimen": "tests/specimens/x",
        "driver": "m:f",
        "mutants": mutants,
        **top,
    }
    path = tmp_path / "catalog.yaml"
    path.write_text(yaml.safe_dump(doc))
    return path


def _mutant(**over) -> dict:
    base = {
        "id": "m1",
        "path": "src/a.py",
        "old": "x = 1",
        "new": "x = 2",
        "expect": "killed",
        "rationale": "r",
    }
    base.update(over)
    return base


def test_the_committed_catalog_is_well_formed():
    catalog = mw.load_catalog(CATALOG)
    expects = [m["expect"] for m in catalog["mutants"]]
    assert "survives" in expects, (
        "the catalog must carry at least one no-behavior control"
    )
    assert expects.count("killed") >= 1


@pytest.mark.parametrize(
    ("mutants", "top", "fragment"),
    [
        ([_mutant(expect="maybe")], {}, "expect must be one of"),
        ([_mutant(), _mutant()], {}, "is repeated"),
        ([_mutant(new="x = 1")], {}, "identical"),
        ([_mutant(path="../escape.py")], {}, "contained"),
        ([_mutant(path="/abs.py")], {}, "contained"),
        ([_mutant(rationale="")], {}, "rationale"),
        ([], {}, "mutants is required"),
        ([_mutant()], {"schema": "other"}, "schema must be"),
    ],
)
def test_a_malformed_catalog_is_refused(tmp_path, mutants, top, fragment):
    with pytest.raises(mw.CatalogRefused, match=fragment):
        mw.load_catalog(_catalog(tmp_path, mutants, **top))


def test_a_mutation_applies_exactly_once_and_reports_digests(tmp_path):
    target = tmp_path / "src/a.py"
    target.parent.mkdir()
    target.write_text("x = 1\ny = 3\n")
    digests = mw.apply_mutation(tmp_path, _mutant())
    assert target.read_text() == "x = 2\ny = 3\n"
    assert digests["before"] != digests["after"]
    assert (
        digests["after"] == "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest()
    )


@pytest.mark.parametrize("text", ["y = 3\n", "x = 1\nx = 1\n"])
def test_an_absent_or_repeated_site_is_refused_and_nothing_is_written(tmp_path, text):
    target = tmp_path / "src/a.py"
    target.parent.mkdir()
    target.write_text(text)
    with pytest.raises(mw.CatalogRefused, match="not once"):
        mw.apply_mutation(tmp_path, _mutant())
    assert target.read_text() == text


def test_a_symlinked_target_is_refused(tmp_path):
    real = tmp_path / "real.py"
    real.write_text("x = 1\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.py").symlink_to(real)
    with pytest.raises(mw.CatalogRefused, match="not a regular file"):
        mw.apply_mutation(tmp_path, _mutant())
    assert real.read_text() == "x = 1\n"


def test_classify_counts_only_baseline_passing_cases_as_kills():
    baseline = {"a": "pass", "b": "pass", "c": "unresolved", "d": "fail"}
    mutated = {"a": "fail", "b": "pass", "c": "error", "d": "error"}
    verdict = mw.classify(baseline, mutated)
    assert verdict["killed"] is True
    assert verdict["killing_cases"] == ["a"]
    assert verdict["kill_kinds"] == {"fail": 1}
    # c and d changed, but they were not passing: their change kills nothing.
    assert set(verdict["changed"]) == {"a", "c", "d"}


def test_classify_separates_assertion_kills_from_errors_and_missing_cases():
    baseline = {"a": "pass", "b": "pass", "c": "pass"}
    verdict = mw.classify(baseline, {"a": "fail", "b": "error"})
    assert verdict["killing_cases"] == ["a", "b", "c"]
    assert verdict["kill_kinds"] == {"error": 1, "fail": 1, "missing": 1}


def test_identical_outcomes_survive_and_an_incomplete_run_kills_nothing():
    baseline = {"a": "pass", "b": "unresolved"}
    survived = mw.classify(baseline, dict(baseline))
    assert survived["killed"] is False and survived["changed"] == {}
    incomplete = mw.classify(baseline, None)
    assert incomplete["completed"] is False and incomplete["killed"] is False


def test_every_state_mutation_applies_once_to_the_frozen_specimen_source(tmp_path):
    catalog = mw.load_catalog(CATALOG)
    archive = ROOT / catalog["specimen"] / "source.tar.gz"
    frozen = hashlib.sha256(archive.read_bytes()).hexdigest()
    with tarfile.open(archive) as tar:
        members = {m.name: m for m in tar.getmembers() if m.isfile()}
        for mutant in catalog["mutants"]:
            member = members[mutant["path"]]
            data = tar.extractfile(member).read()  # type: ignore[union-attr]
            root = tmp_path / mutant["id"]
            target = root / mutant["path"]
            target.parent.mkdir(parents=True)
            target.write_bytes(data)
            digests = mw.apply_mutation(root, mutant)
            assert digests["before"] == "sha256:" + hashlib.sha256(data).hexdigest()
            mutated = target.read_text()
            assert mutant["new"] in mutated
            assert mutated.count(mutant["old"]) == (
                1 if mutant["old"] in mutant["new"] else 0
            )
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == frozen
