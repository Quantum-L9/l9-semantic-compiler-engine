"""Field-level diff of two l9-conformance receipts, with named field classes excluded (T2 evidence).

Usage::

    python3 receipt_diff.py A.json B.json [--exclude-clock] [--exclude-g7]

Prints every differing leaf path (list indices kept) with both values, then a summary line
``differing=<n>``. Exit 0 always; the output is the evidence.

Field classes, read from l9-conformance@af00129c:

* clock: ``emitted_at`` (``runner.py:722``, ``:804``); each case record's ``junit_digest`` and each
  obligation case's ``record_digest`` (the same JUnit digest, ``runner.py:613``, ``:691-698``); and
  ``receipt_digest`` / ``receipt_identity``, which hash every other field (``receipt.py:93-104``);
* g7: the authority revision label and the digests that bind the closure built under it --
  ``governing_coordinates`` canonical authority revision, conformance closure digest and its
  product-manifest closure digest, conformance and fixture IR digests, rendered suite digests, and
  ``exact_subject_ref.node_artifact`` (manifest, compilation receipt, file digests).
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any

CLOCK = (
    r"^/emitted_at$",
    r"^/receipt_digest$",
    r"^/receipt_identity$",
    r"^/verification_basis/case_records\[\d+\]/junit_digest$",
    r"^/observation_or_outcome/obligations\[\d+\]/cases\[\d+\]/record_digest$",
)
G7 = (
    r"^/governing_coordinates/canonical_authority/revision$",
    r"^/governing_coordinates/conformance_closure/(digest|product_manifest_closure_digest)$",
    r"^/governing_coordinates/(conformance_ir|fixture_ir)/(digest|semantic_digest)$",
    r"^/governing_coordinates/rendered_suite/(digest|files\[\d+\]/sha256)$",
    r"^/exact_subject_ref/node_artifact/(manifest_digest|files\[\d+\]/sha256)$",
    r"^/exact_subject_ref/node_artifact/compilation_receipt/(receipt_digest|receipt_identity)$",
)


def leaves(x: Any, y: Any, path: str = "") -> list[tuple[str, Any, Any]]:
    if isinstance(x, dict) and isinstance(y, dict):
        return [
            d
            for k in sorted(set(x) | set(y))
            for d in leaves(x.get(k), y.get(k), f"{path}/{k}")
        ]
    if isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
        return [
            d
            for i, (u, v) in enumerate(zip(x, y))
            for d in leaves(u, v, f"{path}[{i}]")
        ]
    return [] if x == y else [(path, x, y)]


def main(argv: list[str]) -> int:
    a, b, *flags = argv
    excluded = [
        *(CLOCK if "--exclude-clock" in flags else ()),
        *(G7 if "--exclude-g7" in flags else ()),
    ]
    with open(a, encoding="utf-8") as fa, open(b, encoding="utf-8") as fb:
        diffs = leaves(json.load(fa), json.load(fb))
    kept = [d for d in diffs if not any(re.match(p, d[0]) for p in excluded)]
    for path, x, y in kept:
        print(f"{path}\t{x}\t{y}")
    print(f"differing={len(kept)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
