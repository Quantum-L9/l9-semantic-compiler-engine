"""Audit #133 (W2-2): the run-6 counterfactual probe recorded in the census is reproducible.

The census (docs/campaigns/scu-2026-12/W2-2-realization-census.md, section 1, run 6) records every
file `repo-contracts` emits for the probe, with an 8-hex sha256 prefix: the pack-v0.4 Cog inputs with
RepositorySpec line 13 `product_ref: l9.product/l9-cognitive-runtime` replaced by
`l9.cognitive-runtime`, and nothing else changed. The lock is the W2 lock, which the census records as
byte-identical to its run-1 lock, so no authority checkout is needed.

Amended by the auditor for W2-RG06 (#145). The recorded prefixes are bytes of compiler `40a60d0`, the
census's coordinate, and were reproduced there (audit #133, comment 7469461309). W2-RG06 removes the
node-birth binding citation from non-node outputs, so those bytes are now historical by design. What
remains checkable on any revision: the census row still records exactly the six outputs with their
prefixes, and the probe still emits exactly those six files and still reports the two Unknowns the census names.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import yaml

from l9_semantic_compiler.cli import main

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "docs/campaigns/scu-2026-12/W2-2-realization-census.md"
SOURCE = ROOT / "docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source"
W2_LOCK = ROOT / "docs/evidence/cog-rebirth-01/W2/run1/out/semantics.lock.yaml"
ORIGINAL = "  product_ref: l9.product/l9-cognitive-runtime\n"
PROBE = "  product_ref: l9.cognitive-runtime\n"
RECORDED_FILES = [
    "README.md",
    "AGENTS.md",
    "ARCHITECTURE.md",
    "llm.txt",
    ".l9/ownership.yaml",
    ".l9/repo-contracts.json",
]
RECORDED_UNKNOWNS = {"product.kind", "distribution.artifact_forms"}


def _recorded_probe_digests() -> dict[str, str]:
    rows = [
        line
        for line in CENSUS.read_text("utf-8").splitlines()
        if line.startswith("| 6 (**probe**)")
    ]
    assert len(rows) == 1, rows
    pairs = re.findall(r"`([^`]+)` \(`([0-9a-f]{8})…`\)", rows[0])
    return dict(pairs)


def test_census_records_six_probe_outputs() -> None:
    assert sorted(_recorded_probe_digests()) == sorted(RECORDED_FILES)


def test_run6_probe_emits_the_recorded_files_and_unknowns(
    tmp_path, monkeypatch, capsys
) -> None:
    product = tmp_path / "product"
    product.mkdir()
    for name in ("product-topology.yaml", "workflow-spec.yaml"):
        shutil.copyfile(SOURCE / name, product / name)
    shutil.copyfile(W2_LOCK, product / "semantics.lock.yaml")
    lines = (
        (SOURCE / "repository-spec.yaml").read_text("utf-8").splitlines(keepends=True)
    )
    assert lines[12] == ORIGINAL, lines[12]
    lines[12] = PROBE
    (product / "repository-spec.yaml").write_text("".join(lines), "utf-8")
    out = tmp_path / "out"
    monkeypatch.chdir(product)
    code = main(
        [
            "repo-contracts",
            "--output-dir",
            str(out),
            "--topology",
            "product-topology.yaml",
            "--repository-spec",
            "repository-spec.yaml",
            "--workflow-spec",
            "workflow-spec.yaml",
            "--authority-lock",
            "semantics.lock.yaml",
        ]
    )
    assert code in (0, None)
    emitted = sorted(
        p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()
    )
    assert emitted == sorted(_recorded_probe_digests())
    report = yaml.safe_load(capsys.readouterr().out)
    fields = {u.get("field") for u in report.get("unknowns") or []}
    # Later lanes may name more Unknowns (W2-RG0405 adds commands.validate for CLAUDE.md);
    # the two the census records must still be reported.
    assert RECORDED_UNKNOWNS <= fields, fields
