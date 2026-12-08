"""G1 minimal witness: one driver construction under l9-conformance@af00129c's own harness layout.

Usage (rehearsal venv interpreter, from the runner work directory holding closure/ and product/):
    <venv>/bin/python -I g1_witness.py <run-dir>

Read-only: it calls the runner's public closure and harness functions exactly as the runner
does for every case (closure.load, node_artifact.load/python_path, closure.harness_request,
harness.bind, harness.lay_out), then, in a fresh interpreter whose sys.path is the runner's
PYTHONPATH (node artifact, then harness import root), imports the driver and calls the
declared factory once. Nothing is patched; nothing outside a temporary directory is written.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from l9_conformance import closure, harness, node_artifact


def main(run_dir: Path) -> int:
    loaded = closure.load(run_dir / "closure" / "closure.json")
    artifact = node_artifact.load(
        loaded.artifact_dir,
        loaded.artifact_manifest_path,
        loaded.artifact_manifest_digest,
    )
    request = closure.harness_request(loaded, run_dir / "product")
    binding = harness.bind(request)
    with tempfile.TemporaryDirectory() as tmp:
        laid = Path(tmp) / "harness"
        import_root = harness.lay_out(binding, request, laid)
        node_copy = Path(tmp) / "artifact"
        shutil.copytree(loaded.artifact_dir, node_copy)
        paths = [*node_artifact.python_path(artifact, node_copy).split(os.pathsep)]
        paths.append(str(import_root))
        module, factory = binding.driver_ref.split(":")
        probe = f"import importlib; m = importlib.import_module({module!r}); getattr(m, {factory!r})()"
        proc = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-I",
                "-c",
                f"import sys; sys.path[:0] = {paths!r}; {probe}",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        last = (proc.stderr.strip().splitlines() or [""])[-1]
        result = {
            "driver_ref": binding.driver_ref,
            "harness_root": binding.root,
            "request_data_files": list(request.data_files),
            "binding_data_files": list(binding.data_files),
            "laid_out_files": sorted(
                p.relative_to(laid).as_posix()
                for p in laid.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            ),
            "product_topology_in_layout": (laid / "product-topology.yaml").is_file(),
            "factory_exit": proc.returncode,
            "factory_error": last.replace(tmp, "<tmp>"),
        }
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
