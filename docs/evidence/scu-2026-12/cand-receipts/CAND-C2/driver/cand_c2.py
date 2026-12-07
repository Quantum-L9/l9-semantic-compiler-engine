"""CAND-C2: identity-assurance receipt, candidate-only, bare heads (no render, no registration).

Usage: python cand_c2.py <authority-checkout> <admitted-baseline> <compiler-root> <workdir> <outdir> \
           <label>=<ref>=<expected-full-sha> [...]

For each tree (a fresh scratch repo whose HEAD is exactly the given full SHA; refused otherwise):
authority dependency closure vs the admitted baseline (cand_a2.dependency_closure), the sha256 of
the identity-assurance schemas and surface registry, and the real producer
(SemanticCompiler.project/.compose) for identity-assurance@1/@2 and their compositions.
No output contains a filesystem path. Observational only; promotes nothing.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


A = _load("cand_a")
A2 = _load("cand_a2")
PROJ = ["l9.projection/identity-assurance@1", "l9.projection/identity-assurance@2"]
COMP = ["l9.compose/identity-assurance@1", "l9.compose/identity-assurance@2"]
FILES = [
    "semantics/identity_assurance_projection.schema.yaml",
    "semantics/identity_assurance_composition.schema.yaml",
    "semantics/identity_assurance_projection_v2.schema.yaml",
    "semantics/identity_assurance_composition_v2.schema.yaml",
    "semantics/surface_registry.yaml",
    "semantics/actor_registry.yaml",
]


def tree_run(label: str, auth: Path, ref: str, sha: str, baseline: str, work: Path, out: Path, ca: Any) -> dict:
    git = ca.git
    root = work / label / "authority"
    root.mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "fetch", "-q", str(auth), ref)
    # The expected commit is the fetched tip or one of its ancestors (e.g. an admitted release).
    git(root, "checkout", "-q", "--detach", sha)
    head = git(root, "rev-parse", "HEAD")
    if head != sha:
        raise SystemExit(f"refusing: {label} head {head} != expected {sha}")
    closure = A2.dependency_closure(auth, head, baseline)
    res: dict[str, Any] = {"head": head, "ref": ref, "closure_counts": closure["counts"],
                           "closure_files": closure["files"], "inputs": {}}
    for f in FILES:
        p = root / f
        res["inputs"][f] = ({"sha256": A.sha(p.read_bytes()), "bytes": p.stat().st_size,
                             "status": closure["files"].get(f, "outside_closure")} if p.exists() else None)
    from l9_semantic_compiler.passes.projection import pending_admission_membership_closure

    with pending_admission_membership_closure():
        produced = A.compile_selected(root, head, work / label / "produce", PROJ, COMP)
    files: dict[str, str] = {}
    for kind in ("projection", "composition"):
        for pref, entry in produced[kind].items():
            for art_ref, a in (entry.get("artifacts") or {}).items():
                for key in ("path", "receipt_path"):
                    p = Path(a.pop(key))
                    rel = f"{label}/payloads/{pref.replace('/', '_')}/{p.name}"
                    (out / rel).parent.mkdir(parents=True, exist_ok=True)
                    data = p.read_bytes()
                    (out / rel).write_bytes(data)
                    files[rel] = A.sha(data)
    res["producer"] = produced
    res["files"] = files
    return res


def main(argv: list[str]) -> int:
    auth, baseline, compiler, work, out = (Path(argv[0]).resolve(), argv[1], Path(argv[2]).resolve(),
                                            Path(argv[3]).resolve(), Path(argv[4]).resolve())
    sys.path.insert(0, str(compiler / "src"))
    ca = A.load(compiler / "tests/fixtures/scu_2026_12/p2/compile_all.py", "compile_all")
    result: dict[str, Any] = {"compiler": A.engine_identity(compiler), "admitted_baseline": baseline, "trees": {}}
    out.mkdir(parents=True)
    for spec in argv[5:]:
        label, ref, sha = spec.split("=")
        result["trees"][label] = tree_run(label, auth, ref, sha, baseline, work, out, ca)
    text = json.dumps(result, indent=1, sort_keys=True, default=str) + "\n"
    if str(work) in text or str(out) in text:
        raise SystemExit("refusing: result.json would contain a scratch path")
    (out / "result.json").write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
