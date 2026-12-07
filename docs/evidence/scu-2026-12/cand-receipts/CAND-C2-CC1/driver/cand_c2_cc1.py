"""CAND-C2 CC-1 addendum: the auditor's rule, under an instrumented _GitObjectStore.blob_at.

Usage: python cand_c2_cc1.py <authority-checkout> <admitted-baseline> <compiler-src-dir> \
           <compiler-sha> <outdir> <label>=<ref>=<expected-full-sha> [...]

<compiler-src-dir> is `git archive <compiler-sha> src` extracted (it holds src/l9_semantic_compiler);
it is put first on sys.path, so the code that runs is exactly that revision's.

For each tree (fresh scratch repo whose HEAD is exactly the given SHA; refused otherwise):
  - wraps engine.registry._GitObjectStore.blob_at to record every (path, found?) the compiler asks
    for, then runs the real producer for identity-assurance@1/@2 and compose@1/@2 (the same calls
    as cand_c2.py, under the pending-admission switch);
  - (a) distinct paths blob_at returned bytes for; (a_miss) distinct paths it was asked for but
    returned None;
  - (b) of (a), those whose git blob at the head differs from the blob at <admitted-baseline>
    (absent at the baseline counts as differing);
  - (c) of the projection_coordinates sources of identity-assurance@1 and @2 (union), those whose
    blob differs from the baseline.
No output contains a filesystem path. Observational only; promotes nothing.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJ = ["l9.projection/identity-assurance@1", "l9.projection/identity-assurance@2"]
COMP = ["l9.compose/identity-assurance@1", "l9.compose/identity-assurance@2"]
OWNER = "Quantum-L9/.github"
GIT_ENV = {"GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x@invalid", "GIT_COMMITTER_NAME": "x",
           "GIT_COMMITTER_EMAIL": "x@invalid"}


def git(root: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV}).stdout.strip()


def blob(root: Path, rev: str, path: str) -> str | None:
    r = subprocess.run(["git", "-C", str(root), "rev-parse", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def main(argv: list[str]) -> int:
    auth, baseline, src, csha, out = Path(argv[0]).resolve(), argv[1], Path(argv[2]).resolve(), argv[3], \
        Path(argv[4]).resolve()
    sys.path.insert(0, str(src / "src"))
    from l9_semantic_compiler.engine import registry as reg
    from l9_semantic_compiler.engine.compiler import CompositionRequest, ProjectionRequest, SemanticCompiler
    from l9_semantic_compiler.engine.registry import CanonicalAuthority
    from l9_semantic_compiler.passes import projection as projection_pass
    from l9_semantic_compiler.passes.projection import pending_admission_membership_closure

    calls: list[tuple[str, bool]] = []
    original = reg._GitObjectStore.blob_at

    def traced(self, tree, path):  # noqa: ANN001, ANN202
        res = original(self, tree, path)
        calls.append((path, res is not None))
        return res

    reg._GitObjectStore.blob_at = traced
    work = out.parent / (out.name + "-work")
    result: dict[str, Any] = {"compiler": {"revision": csha, "code_loaded_from": "git archive <revision> src"},
                              "admitted_baseline": baseline, "rule": __doc__.split("\n\n")[2], "trees": {}}
    for spec in argv[5:]:
        label, ref, sha = spec.split("=")
        root = work / label / "authority"
        root.mkdir(parents=True)
        git(root, "init", "-q")
        git(root, "fetch", "-q", str(auth), ref)
        git(root, "checkout", "-q", "--detach", sha)
        if git(root, "rev-parse", "HEAD") != sha:
            raise SystemExit(f"refusing: {label} head != {sha}")
        calls.clear()
        authority_spec = {"repository": OWNER, "root": str(root), "revision": sha}
        produced: dict[str, Any] = {}
        projected: dict[str, list] = {}
        coord_paths: set[str] = set()
        with pending_admission_membership_closure():
            for ref_ in PROJ:
                try:
                    pins = projection_pass.projection_coordinates(CanonicalAuthority(root, sha, repository=OWNER), ref_)
                    import yaml  # noqa: PLC0415

                    catalog = yaml.safe_load(git(root, "show", f"{sha}:semantics/canonical_sources.yaml"))
                    by_ref = {s["id"]: s["path"] for s in catalog.get("sources") or [] if "id" in s and "path" in s}
                    for s in pins["sources"]:
                        coord_paths.add(by_ref.get(s.get("ref"), f"UNRESOLVED:{s.get('ref')}"))
                    res = SemanticCompiler().project(ProjectionRequest.from_dict({
                        "schema": "l9.semantic-projection-request/v1", "authority": authority_spec,
                        "projection_profile": pins["projection_profile"], "sources": pins["sources"],
                        "output_root": str(work / label / "p" / ref_.replace("/", "_"))}))
                    produced[ref_] = res.result
                    projected[ref_] = [e.path for e in res.artifacts]
                except Exception as exc:  # noqa: BLE001
                    produced[ref_] = f"{getattr(exc, 'code', None) or type(exc).__name__}"
            for ref_ in COMP:
                try:
                    resolved = CanonicalAuthority(root, sha, repository=OWNER).resolve_profile(ref_)
                    comp = (resolved.record.get("composes") or {}).get("projection_profile")
                    if not projected.get(comp):
                        produced[ref_] = "no_component_projection"
                        continue
                    res = SemanticCompiler().compose(CompositionRequest.from_dict({
                        "schema": "l9.semantic-composition-request/v1", "authority": authority_spec,
                        "composition_profile": {"ref": resolved.ref, "digest": resolved.digest},
                        "components": [str(c) for c in projected[comp]],
                        "output_root": str(work / label / "c" / ref_.replace("/", "_"))}))
                    produced[ref_] = res.result
                except Exception as exc:  # noqa: BLE001
                    produced[ref_] = f"{getattr(exc, 'code', None) or type(exc).__name__}"
        hits = sorted({p for p, ok in calls if ok})
        misses = sorted({p for p, ok in calls if not ok} - set(hits))
        differ = sorted(p for p in hits if blob(root, sha, p) != blob(auth, baseline, p))
        coord = sorted(coord_paths)
        coord_differ = sorted(p for p in coord if blob(root, sha, p) != blob(auth, baseline, p))
        result["trees"][label] = {
            "head": sha, "producer": produced,
            "a_read_paths": len(hits), "a_miss_paths": len(misses), "b_differing": len(differ),
            "c_coordinate_sources": len(coord), "c_differing": len(coord_differ),
            "read_paths": hits, "miss_paths": misses, "differing_paths": differ,
            "coordinate_sources": coord, "coordinate_sources_differing": coord_differ,
        }
    text = json.dumps(result, indent=1, sort_keys=True) + "\n"
    if str(work) in text or str(out) in text or str(src) in text:
        raise SystemExit("refusing: output would contain a scratch path")
    out.mkdir(parents=True)
    (out / "result.json").write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
