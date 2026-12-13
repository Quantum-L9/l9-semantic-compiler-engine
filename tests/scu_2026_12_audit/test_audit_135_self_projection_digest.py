"""Audit #135 (W2-RG03): the committed self projection cites the manifest this compiler produces.

The compiler's own product is a `dependency`. Its compiled repository documents `AGENTS.md` and
`CLAUDE.md` carry the coordinate `l9.product-manifest/l9.semantic-compiler: sha256:<digest>` of its
own ProductManifest. A change that alters that manifest, such as a new section, must regenerate the
compiled documents. Otherwise they cite a manifest the compiler no longer produces, which is drift
in compiler-owned output.

Amended by the auditor for W2-3 (#144): the self-host manifest may be unresolved on the
post-build realization gate alone; the digest it carries must still be the one cited.

Amended for CNV-17 (product_authored_source, admitted at Foundation v3.57.0 f2e8d0a5): the
realization gate now reads the checkout's own bytes, so a checkout carrying untracked residue (an
editable install's ``*.egg-info``, a test's scratch file) builds a different manifest than the
committed tree does. The committed projection cites the manifest of the committed tree, so the
manifest is built from a pristine clone of HEAD, never from the working checkout.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from l9_semantic_compiler.product.compiler import compile_product

ROOT = Path(__file__).resolve().parents[2]
REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"
COORDINATE = re.compile(
    r"\*\*l9\.product-manifest/l9\.semantic-compiler\*\*: (sha256:[0-9a-f]{64})"
)


def _cited(name: str) -> list[str]:
    return COORDINATE.findall((ROOT / name).read_text("utf-8"))


@pytest.mark.parametrize("document", ["AGENTS.md", "CLAUDE.md"])
def test_committed_self_projection_cites_the_current_self_manifest(
    document, monkeypatch, tmp_path
) -> None:
    pristine = tmp_path / "committed"
    subprocess.run(
        ["git", "clone", "--quiet", "--no-hardlinks", str(ROOT), str(pristine)],
        check=True,
    )
    monkeypatch.chdir(pristine)
    build = compile_product()
    # W2-3 (CTO ruling c2): the self-host's hand-written roots are unprovenanced, so the only gap it
    # may carry is the post-build realization gate. Any other unresolved entry still fails here.
    assert set(build.unresolved) <= {REALIZATION_GAP}, build.unresolved
    cited = COORDINATE.findall((pristine / document).read_text("utf-8"))
    assert cited == _cited(document)
    assert len(cited) == 1, cited
    assert cited == [build.product_manifest["manifest_digest"]]
