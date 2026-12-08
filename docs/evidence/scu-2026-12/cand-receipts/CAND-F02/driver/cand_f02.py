"""CAND-F02: real State harness data_files realization and path identity (candidate-only, read-only).

Usage: python cand_f02.py <state-checkout> <state-sha> <authority-checkout> <compiler-root> <outdir> \
           <label>=<github-sha> [...]

1. Extracts Quantum-L9/l9-state at <state-sha> (git archive, object store) into <outdir>/../state-tree.
2. Engine realization: the compiler's own resolve_driver_factory + declared_harness_data_files on
   that tree (the closure's driver_factory.data_files). These functions take no .github input.
3. State's real harness reads: the paths src/l9_state_conformance_harness/driver.py binds at module
   level (TOPOLOGY_PATH, SURFACE_PATH, CONTRACTS_PATH), read by AST from the source, never imported.
4. For every entry: posixpath.normpath identity, exactly-one-file resolution in the State tree
   (git ls-tree: regular blob, not a symlink, case-exact; case-insensitive collisions reported), sha256.
5. Non-canonical spellings in State path declarations (./, //, trailing /, .. segment, case mismatch).
6. For each .github revision: that revision's own scripts/fixture_conformance_ir.py (loaded by
   path, never via the repo): resolve_product_file on the declared harness_surface_ref, and, where
   the revision defines it, data_file_problem plus harness_surface_violations on a probe v2 document
   (State's committed v1 surface + data_files = the entries above, schema bumped to v2). The probe
   is labelled derived; State declares no data_files. A fixed spelling-variant probe shows how each
   revision judges path identity (the F02 site).
No output contains a filesystem path. Observational only; promotes nothing.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import posixpath
import subprocess
import sys
import tarfile
import io
from pathlib import Path
from typing import Any

import yaml


def sh(*a: str, cwd: Path | None = None) -> bytes:
    return subprocess.run(list(a), check=True, capture_output=True, cwd=cwd).stdout


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tree_index(repo: Path, rev: str) -> dict[str, tuple[str, str]]:
    """path -> (mode, blob sha) for every entry of <rev> (ls-tree -r; symlinks are mode 120000)."""
    out: dict[str, tuple[str, str]] = {}
    for line in sh("git", "-C", str(repo), "ls-tree", "-r", "-z", rev).split(b"\0"):
        if not line:
            continue
        meta, path = line.split(b"\t", 1)
        mode, _typ, blob = meta.decode().split()
        out[path.decode()] = (mode, blob)
    return out


def resolve_entry(spelling: str, index: dict[str, tuple[str, str]], repo: Path, rev: str) -> dict[str, Any]:
    normal = posixpath.normpath(spelling)
    exact = [p for p in index if p == normal]
    folded = sorted(p for p in index if p.lower() == normal.lower() and p != normal)
    dir_hit = any(p.startswith(normal.rstrip("/") + "/") for p in index)
    rec: dict[str, Any] = {"entry": spelling, "normalized": normal, "case_insensitive_collisions": folded}
    if len(exact) == 1:
        mode, blob = index[normal]
        data = sh("git", "-C", str(repo), "show", f"{rev}:{normal}")
        rec.update({"resolves": "exactly_one_file" if mode in ("100644", "100755") else f"not_regular_file(mode {mode})",
                    "file": normal, "mode": mode, "sha256": sha(data), "bytes": len(data)})
    else:
        rec["resolves"] = "directory" if dir_hit else "no_file"
    return rec


def path_strings(node: Any) -> list[str]:
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("path", "source_path") and isinstance(v, str):
                out.append(v)
            else:
                out.extend(path_strings(v))
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, str) and ("/" in v) and " " not in v and not v.startswith(("urn:", "http", "l9.")):
                out.append(v)
            else:
                out.extend(path_strings(v))
    return out


def spelling_issues(p: str, index: dict[str, tuple[str, str]]) -> list[str]:
    issues = []
    if p.startswith("./"):
        issues.append("leading ./")
    if "//" in p:
        issues.append("//")
    if p.endswith("/"):
        issues.append("trailing /")
    if ".." in p.split("/"):
        issues.append(".. segment")
    if "/./" in p:
        issues.append("/./ segment")
    n = posixpath.normpath(p).rstrip("/")
    if n not in index and not any(q.startswith(n + "/") for q in index):
        if any(q.lower() == n.lower() or q.lower().startswith(n.lower() + "/") for q in index):
            issues.append("case mismatch")
    return issues


def lines_of(text: str, value: str) -> list[int]:
    return [i + 1 for i, l in enumerate(text.split("\n"))
            if l.strip() in (f"- {value}", f"path: {value}", f"- path: {value}", f"source_path: {value}")
            or l.strip().endswith(f": {value}") and value in l]


VARIANTS = ["contracts/STATE_HARNESS_CONTRACTS.yaml", "./contracts/STATE_HARNESS_CONTRACTS.yaml",
            "contracts//STATE_HARNESS_CONTRACTS.yaml", "contracts/x/../STATE_HARNESS_CONTRACTS.yaml",
            "contracts/STATE_HARNESS_CONTRACTS.yaml/", "contracts/.", "contracts/..",
            "Contracts/STATE_HARNESS_CONTRACTS.yaml"]


def main(argv: list[str]) -> int:
    state, state_sha, auth, compiler, out = Path(argv[0]).resolve(), argv[1], Path(argv[2]).resolve(), \
        Path(argv[3]).resolve(), Path(argv[4]).resolve()
    sys.path.insert(0, str(compiler / "src"))
    from l9_semantic_compiler.passes.driver_factory import declared_harness_data_files, resolve_driver_factory

    work = out.parent / (out.name + "-work")
    tree = work / "state-tree"
    tree.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(sh("git", "-C", str(state), "archive", state_sha))) as t:
        t.extractall(tree, filter="data")
    index = tree_index(state, state_sha)
    topo_text = (tree / "product-topology.yaml").read_text("utf-8")
    repo_text = (tree / "repository-spec.yaml").read_text("utf-8")
    topology, repository = yaml.safe_load(topo_text), yaml.safe_load(repo_text)
    driver = (repository.get("repository_structure") or {}).get("conformance_driver")
    factory, refusals = resolve_driver_factory(driver, repository, tree)
    harness_root = str((factory or {}).get("harness_root") or "")
    engine_entries, unknowns = declared_harness_data_files(topology, repository, tree, harness_root)
    result: dict[str, Any] = {
        "state": {"repository": "Quantum-L9/l9-state", "sha": state_sha},
        "compiler": {"revision": sh("git", "-C", str(compiler), "rev-parse", "HEAD").decode().strip(),
                     "executable_digest": "sha256:" + sha(sh("git", "-C", str(compiler), "archive", "HEAD", "src"))},
        "engine": {"function": "passes/driver_factory.py declared_harness_data_files (+ resolve_driver_factory)",
                   "driver": driver, "harness_root": harness_root, "driver_refusals": refusals,
                   "data_files": engine_entries, "unknowns": unknowns},
    }
    # State's real reads, by AST over the committed driver source (never imported).
    dsrc_path = "src/l9_state_conformance_harness/driver.py"
    dsrc = (tree / dsrc_path).read_text("utf-8")
    reads: list[dict[str, Any]] = []
    for node in ast.parse(dsrc).body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.BinOp) and isinstance(node.value.right, ast.Constant) \
                and isinstance(node.value.left, ast.Name) and node.value.left.id == "ROOT":
            reads.append({"name": node.targets[0].id, "spelling": node.value.right.value, "line": node.lineno})
    root_line = next(n.lineno for n in ast.parse(dsrc).body if isinstance(n, ast.Assign)
                     and getattr(n.targets[0], "id", "") == "ROOT")
    result["state_driver_reads"] = {"file": dsrc_path, "root_anchor": f"{dsrc_path}:{root_line} ROOT = Path(__file__).parents[2]",
                                    "reads": reads}
    entries = sorted({e["path"] for e in engine_entries} | {r["spelling"] for r in reads})
    result["entries"] = [resolve_entry(e, index, state, state_sha) for e in entries]
    # Non-canonical spellings in State path declarations.
    issues = []
    for fname, text, doc in (("product-topology.yaml", topo_text, topology), ("repository-spec.yaml", repo_text, repository)):
        for p in sorted(set(path_strings(doc))):
            iss = spelling_issues(p, index)
            if iss:
                issues.append({"file": fname, "value": p, "issues": iss, "lines": lines_of(text, p)})
    for r in reads:
        iss = spelling_issues(r["spelling"], index)
        if iss:
            issues.append({"file": dsrc_path, "value": r["spelling"], "issues": iss, "lines": [r["line"]]})
    result["noncanonical_spellings"] = issues
    # .github revisions: that revision's own harness checks.
    surface = yaml.safe_load((tree / "contracts/STATE_HARNESS_SURFACE.yaml").read_text("utf-8"))
    probe = {**surface, "schema": "l9.harness-surface/v2", "data_files": entries}
    files = {p: (tree / p).read_bytes() for p, (m, _) in index.items() if m in ("100644", "100755")}
    revs: dict[str, Any] = {}
    for spec in argv[5:]:
        label, rev = spec.split("=")
        src = sh("git", "-C", str(auth), "show", f"{rev}:scripts/fixture_conformance_ir.py")
        mod_dir = work / f"gh-{label}"
        mod_dir.mkdir()
        (mod_dir / "fixture_conformance_ir.py").write_bytes(src)
        spec_ = importlib.util.spec_from_file_location(f"fci_{label}", mod_dir / "fixture_conformance_ir.py")
        m = importlib.util.module_from_spec(spec_)
        spec_.loader.exec_module(m)
        r: dict[str, Any] = {"rev": rev, "script_sha256": sha(src)}
        ref = topology["conformance"]["harness_surface_ref"]
        r["resolve_product_file(harness_surface_ref)"] = list(m.resolve_product_file(ref["ref"], ref["digest"], repository, files))
        has_dfp = hasattr(m, "data_file_problem")
        r["defines_data_file_problem"] = has_dfp
        try:
            v2 = yaml.safe_load(sh("git", "-C", str(auth), "show", f"{rev}:semantics/harness_surface_v2.schema.yaml"))
        except subprocess.CalledProcessError:
            v2 = None
        r["harness_surface_v2_schema_present"] = v2 is not None
        if v2 is not None:
            r["probe_harness_surface_violations"] = [list(x) for x in m.harness_surface_violations(probe, v2)]
            r["variant_probe"] = {
                "data_file_problem": {v: m.data_file_problem(v) for v in VARIANTS},
                "harness_surface_violations_on_variants": [list(x) for x in m.harness_surface_violations(
                    {**probe, "data_files": VARIANTS[:5]}, v2)],
            }
        revs[label] = r
    result["github"] = revs
    text = json.dumps(result, indent=1, sort_keys=True, default=str) + "\n"
    if str(work) in text or str(out) in text:
        raise SystemExit("refusing: output would contain a scratch path")
    out.mkdir(parents=True)
    (out / "result.json").write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
