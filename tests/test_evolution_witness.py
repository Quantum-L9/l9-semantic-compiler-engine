"""Offline checks of tools/evolution_witness.py and its committed State catalog.

The stages themselves are not run here (the witness record under docs/evidence/sce-sprint is the
run); these tests pin the catalog contract, the delta and judgement semantics, and that every
committed successor edit applies exactly once and redeclares digests that match its own bytes.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import evolution_witness as ew  # noqa: E402
from mutation_witness import CatalogRefused  # noqa: E402

CATALOG = ROOT / "tests/fixtures/evolution/l9-state-354a177.yaml"


def _catalog() -> dict:
    return yaml.safe_load(CATALOG.read_text())


def _write(tmp_path: Path, catalog: dict) -> Path:
    path = tmp_path / "catalog.yaml"
    path.write_text(yaml.safe_dump(catalog, sort_keys=False))
    return path


def test_committed_catalog_is_well_formed() -> None:
    catalog = ew.load_catalog(CATALOG)
    ids = [s["id"] for s in catalog["successors"]]
    assert ids == [
        "repository-mission-summary",
        "fixture-case-undeclared",
        "fixture-case-governed",
    ]
    refused = [s for s in catalog["successors"] if s["expect"].get("codes")]
    assert [s["id"] for s in refused] == ["fixture-case-undeclared"]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda c: c.update(schema="other"), "catalog schema"),
        (lambda c: c.pop("driver"), "'driver' is required"),
        (lambda c: c["successors"].append(dict(c["successors"][0])), "repeated"),
        (lambda c: c["successors"][0].pop("rationale"), "rationale"),
        (lambda c: c["successors"][0].update(edits=[]), "at least one edit"),
        (
            lambda c: c["successors"][0]["edits"][0].update(
                new=c["successors"][0]["edits"][0]["old"]
            ),
            "must change",
        ),
        (lambda c: c["successors"][0]["edits"][0].update(path="../x.yaml"), "escapes"),
        (
            lambda c: c["successors"][0]["edits"][0].update(path="/etc/passwd"),
            "escapes",
        ),
        (lambda c: c["successors"][0]["expect"].update(changed=[]), "expect.changed"),
        (
            lambda c: c["successors"][0]["expect"].update(
                unchanged=c["successors"][0]["expect"]["changed"]
            ),
            "both changed and unchanged",
        ),
        (
            lambda c: c["successors"][0]["expect"].update(codes={"deploy": 0}),
            "expect.codes",
        ),
    ],
)
def test_malformed_catalog_is_refused(tmp_path: Path, mutate, message: str) -> None:
    catalog = _catalog()
    mutate(catalog)
    with pytest.raises(CatalogRefused, match=message):
        ew.load_catalog(_write(tmp_path, catalog))


def test_delta_classifies_every_key() -> None:
    before = {"a": "1", "b": "2", "c": "3"}
    after = {"a": "1", "b": "9", "d": "4"}
    assert ew.delta(before, after) == {
        "added": ["d"],
        "removed": ["c"],
        "changed": ["b"],
        "unchanged": ["a"],
    }


def test_judge_reports_both_directions() -> None:
    observed = {"added": [], "removed": ["r"], "changed": ["c"], "unchanged": ["u"]}
    assert ew.judge({"changed": ["c", "r"], "unchanged": ["u"]}, observed) == []
    assert ew.judge({"changed": ["u"], "unchanged": ["c"]}, observed) == [
        "expected_changed_but_unchanged:u",
        "expected_unchanged_but_changed:c",
    ]


def test_every_committed_edit_applies_once_to_the_frozen_specimen() -> None:
    specimen = ROOT / _catalog()["specimen"]
    for successor in _catalog()["successors"]:
        for edit in successor["edits"]:
            text = (specimen / edit["path"]).read_text()
            assert text.count(edit["old"]) == 1, (successor["id"], edit["path"])
            assert edit["new"] not in text, (successor["id"], edit["path"])


def test_governed_successor_redeclares_the_digests_of_its_own_bytes() -> None:
    """Each redeclared digest is the sha256 of the file the successor produces, closing the chain."""
    specimen = ROOT / _catalog()["specimen"]
    (governed,) = [
        s for s in _catalog()["successors"] if s["id"] == "fixture-case-governed"
    ]
    files = {
        edit["path"]: (specimen / edit["path"]).read_bytes()
        for edit in governed["edits"]
    }
    for edit in governed["edits"]:
        files[edit["path"]] = files[edit["path"]].replace(
            edit["old"].encode(), edit["new"].encode()
        )
    digest_of = {path: hashlib.sha256(data).hexdigest() for path, data in files.items()}
    redeclared = {
        edit["path"]: re.fullmatch(r"digest: sha256:([0-9a-f]{64})", edit["new"]).group(
            1
        )
        for edit in governed["edits"]
        if edit["new"].startswith("digest: sha256:")
    }
    assert redeclared == {
        "product-topology.yaml": digest_of[
            "fixtures/conformance/STATE_FIXTURE_CASES.yaml"
        ],
        "repository-spec.yaml": digest_of["product-topology.yaml"],
    }
    # The undeclared successor makes the same fixture change without redeclaring anything.
    (undeclared,) = [
        s for s in _catalog()["successors"] if s["id"] == "fixture-case-undeclared"
    ]
    assert undeclared["edits"] == [governed["edits"][0]]


def test_committed_record_matches_the_catalog() -> None:
    record = yaml.safe_load(
        (
            ROOT / "docs/evidence/sce-sprint/evolution_witness.l9-state-354a177.json"
        ).read_text()
    )
    assert record["status"] == "witness_passed"
    assert (
        record["catalog"]["digest"]
        == "sha256:" + hashlib.sha256(CATALOG.read_bytes()).hexdigest()
    )
    assert record["claims"] == {
        "conformance_verdict": "not_claimed",
        "evidence_class": "compiler_local_evolution_witness",
        "independent": False,
        "stage_reuse": "not_claimed",
    }
    assert record["predecessor"]["deterministic"] is True
    governed = {s["id"]: s for s in record["successors"]}["fixture-case-governed"]
    assert governed["suite_cases"] == {
        "added": 0,
        "changed": 1,
        "removed": 0,
        "unchanged": 73,
    }
