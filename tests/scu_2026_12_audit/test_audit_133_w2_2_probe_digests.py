"""Audit #133 (W2-2): the run-6 counterfactual probe digests recorded in the census reproduce.

The census (docs/campaigns/scu-2026-12/W2-2-realization-census.md, section 1, run 6) records the
sha256 prefix of every file `repo-contracts` emits for the probe: the pack-v0.4 Cog inputs with
RepositorySpec line 13 `product_ref: l9.product/l9-cognitive-runtime` replaced by
`l9.cognitive-runtime`, and nothing else changed. Acceptance criterion 5 requires each compiler run
to be recorded exactly. The authority lock is the W2 lock, which the census records as
byte-identical to its run-1 lock, so no authority checkout is needed.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

from l9_semantic_compiler.cli import main

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "docs/campaigns/scu-2026-12/W2-2-realization-census.md"
SOURCE = ROOT / "docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source"
W2_LOCK = ROOT / "docs/evidence/cog-rebirth-01/W2/run1/out/semantics.lock.yaml"
ORIGINAL = "  product_ref: l9.product/l9-cognitive-runtime\n"
PROBE = "  product_ref: l9.cognitive-runtime\n"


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
    assert sorted(_recorded_probe_digests()) == sorted(
        [
            "README.md",
            "AGENTS.md",
            "ARCHITECTURE.md",
            "llm.txt",
            ".l9/ownership.yaml",
            ".l9/repo-contracts.json",
        ]
    )


def test_run6_probe_digests_reproduce(tmp_path, monkeypatch) -> None:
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
    actual = {
        name: hashlib.sha256((out / name).read_bytes()).hexdigest()[:8]
        for name in _recorded_probe_digests()
    }
    assert actual == _recorded_probe_digests()
