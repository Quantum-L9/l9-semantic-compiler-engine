"""Audit of Quantum-L9/l9-semantic-compiler-engine#104 (T2) at head 5c7333a.

Finding F104-1 (a bad input is a typed refusal, never a traceback; same class as #97).
``tools/runner_workdir.py`` documents that "every check runs before anything is written; a
refusal exits 2 and writes nothing". A ``closure.json`` that is not valid JSON is not refused:
``check`` calls ``json.loads`` outside any handler, so the CLI dies with an uncaught
``json.decoder.JSONDecodeError`` traceback and exit 1. Nothing is written, but the documented
refusal contract (exit 2, ``REFUSED: ...`` on stderr, no traceback) does not hold.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "runner_workdir.py"


def test_f104_1_malformed_closure_json_is_a_refusal_not_a_traceback(
    tmp_path: Path,
) -> None:
    closure = tmp_path / "bc-out" / "conformance"
    closure.mkdir(parents=True)
    (closure / "closure.json").write_text("{not json\n", encoding="utf-8")
    product = tmp_path / "product"
    product.mkdir()
    work = tmp_path / "work"
    result = subprocess.run(
        [sys.executable, str(TOOL), str(tmp_path / "bc-out"), str(product), str(work)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "Traceback" not in result.stderr, result.stderr
    assert result.returncode == 2, result.stderr
    assert result.stderr.startswith("REFUSED:"), result.stderr
    assert not work.exists()
