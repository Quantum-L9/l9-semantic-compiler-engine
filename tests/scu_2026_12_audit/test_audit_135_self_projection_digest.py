"""Audit #135 (W2-RG03): the committed self projection cites the manifest this compiler produces.

The compiler's own product is a `dependency`. Its compiled repository documents `AGENTS.md` and
`CLAUDE.md` carry the coordinate `l9.product-manifest/l9.semantic-compiler: sha256:<digest>` of its
own ProductManifest. A change that alters that manifest, such as a new section, must regenerate the
compiled documents. Otherwise they cite a manifest the compiler no longer produces, which is drift
in compiler-owned output.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from l9_semantic_compiler.product.compiler import compile_product

ROOT = Path(__file__).resolve().parents[2]
COORDINATE = re.compile(
    r"\*\*l9\.product-manifest/l9\.semantic-compiler\*\*: (sha256:[0-9a-f]{64})"
)


def _cited(name: str) -> list[str]:
    return COORDINATE.findall((ROOT / name).read_text("utf-8"))


@pytest.mark.parametrize("document", ["AGENTS.md", "CLAUDE.md"])
def test_committed_self_projection_cites_the_current_self_manifest(
    document, monkeypatch
) -> None:
    monkeypatch.chdir(ROOT)
    build = compile_product()
    assert build.resolved, build.unresolved
    cited = _cited(document)
    assert len(cited) == 1, cited
    assert cited == [build.product_manifest["manifest_digest"]]
