"""CAND-A2: phase-3 candidate observation of Quantum-L9/.github#321 (F1-closure-1).

Usage: python cand_a2.py <authority-checkout> <head-ref> <head-prefix> <stack-base> <admitted-baseline>
                         <pr307-from> <pr307-to> <compiler-root> <workdir> <outdir>

Two scratch trees, each committed with a fixed identity and fixed dates:
  HEAD     G0 = the fetched #321 head (refused unless it starts with <head-prefix>)
  NO307    G0 = HEAD with `git diff <pr307-from> <pr307-to>` (#320 / #307's commits) reversed
For each tree: D7 render of the strategic-planner-value@2 pair (regression), scratch
registration R of that pair, then the real producer at R for auditor-execution@1/@2,
strategic-planner-value@1/@2 and l9.compose/strategic-planner-value@2, under the
pending-admission switch for reference_closure. Observational only; promotes nothing.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("cand_a", HERE / "cand_a.py")
assert _spec and _spec.loader
A = importlib.util.module_from_spec(_spec)
sys.modules["cand_a"] = A
_spec.loader.exec_module(A)

OWNER = A.OWNER
AUD1, AUD2, SPV1, SPV2, SPVC2 = A.AUD1, A.AUD2, A.SPV1, A.SPV2, A.SPVC2
PRODUCED = [AUD1, AUD2, SPV1, SPV2]


def sh(*args: str, cwd: Path | None = None, input: bytes | None = None) -> bytes:
    return subprocess.run(list(args), check=True, capture_output=True, cwd=cwd, input=input).stdout


# ------------------------------------------------- authority dependency closure vs admitted baseline
def dependency_closure(auth: Path, head: str, baseline: str) -> dict[str, Any]:
    """Classify every file the compiler's authority registry loads at <head>.

    Closure = semantics/generic_compiler_manifest.yaml, every file its `requires` names (all
    groups), and every path semantics/canonical_sources.yaml declares; transitively, each
    canonical source path and each manifest entry is a file under semantics/. A file whose
    blob equals the admitted baseline's is `admitted`; otherwise it is `candidate`
    (changed or new).
    """
    def show(rev: str, path: str) -> bytes | None:
        r = subprocess.run(["git", "-C", str(auth), "show", f"{rev}:{path}"], capture_output=True)
        return r.stdout if r.returncode == 0 else None

    def blob(rev: str, path: str) -> str | None:
        r = subprocess.run(["git", "-C", str(auth), "rev-parse", f"{rev}:{path}"], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    manifest_path = "semantics/generic_compiler_manifest.yaml"
    manifest = yaml.safe_load(show(head, manifest_path) or b"{}")
    files = {manifest_path, "semantics/canonical_sources.yaml"}

    def collect(node: Any) -> None:
        if isinstance(node, str) and node.endswith((".yaml", ".yml", ".json")):
            files.add(node if "/" in node else f"semantics/{node}")
        elif isinstance(node, dict):
            for v in node.values():
                collect(v)
        elif isinstance(node, list):
            for v in node:
                collect(v)

    collect(manifest.get("requires"))
    sources = yaml.safe_load(show(head, "semantics/canonical_sources.yaml") or b"{}")
    for s in sources.get("sources") or []:
        if isinstance(s, dict) and s.get("path"):
            files.add(s["path"])
    out: dict[str, Any] = {"baseline": baseline, "head": head, "files": {}}
    for f in sorted(files):
        h, b = blob(head, f), blob(baseline, f)
        if h is None:
            status = "missing_at_head"
        elif b is None:
            status = "candidate_new"
        elif h == b:
            status = "admitted"
        else:
            status = "candidate_changed"
        out["files"][f] = status
    counts: dict[str, int] = {}
    for s in out["files"].values():
        counts[s] = counts.get(s, 0) + 1
    out["counts"] = counts
    return out


def producer_inputs(root: Path, closure: dict[str, Any]) -> dict[str, Any]:
    """The files each produced profile reads directly, with their closure status."""
    sources = yaml.safe_load((root / "semantics/canonical_sources.yaml").read_text("utf-8"))
    by_class: dict[str, str] = {}
    for s in sources.get("sources") or []:
        sid = s.get("id", "")
        # l9.source/<name>@N ; profile source class keys are snake_case of <name>
        name = sid.split("/", 1)[-1].split("@", 1)[0].replace("-", "_")
        by_class.setdefault(name, s.get("path"))
    profiles = yaml.safe_load((root / "semantics/projection_profiles.yaml").read_text("utf-8"))
    rec = {p["id"]: p for p in profiles["projection_profiles"] if isinstance(p, dict)}
    out: dict[str, Any] = {}
    for ref in PRODUCED:
        files = {"semantics/projection_profiles.yaml"}
        for cls in (rec[ref].get("sources") or {}):
            if by_class.get(cls):
                files.add(by_class[cls])
        files.add("semantics/selector_model.yaml")
        if "@2" in ref:
            files.add("semantics/selector_model_v2.yaml")
        out[ref] = {f: closure["files"].get(f, "outside_closure") for f in sorted(files)}
    return out


# ------------------------------------------------- legacy-schema v1 -> v2 preservation (auditor)
def legacy_preservation(root: Path) -> dict[str, Any]:
    v1 = yaml.safe_load((root / "semantics/auditor_execution_projection.schema.yaml").read_text("utf-8"))
    p2 = root / "semantics/auditor_execution_projection_v2.schema.yaml"
    if not p2.exists():
        return {"violations": [{"reason": "v2 schema absent"}]}
    v2 = yaml.safe_load(p2.read_text("utf-8"))
    if v2.get("schema") == "l9.source-class-payload-schema/v1":
        # source-class document: route each v1 constraint to the shapes carrying its field
        rep = A.preservation(root, AUD2, {"projection": v2})
        rep["v2_document"] = "l9.source-class-payload-schema/v1 (routed by source_shapes)"
        return rep
    inv = yaml.safe_load((root / "semantics/invariants.yaml").read_text("utf-8"))
    ids = {i["id"] for i in inv.get("invariants", []) if isinstance(i, dict) and "id" in i}
    cons = A.v1_constraints(v1, False)

    def node_at(doc: dict, path: list[str]) -> Any:
        n: Any = doc
        for k in path:
            if not isinstance(n, dict):
                return None
            n = n.get("items") if k == "[*]" else ((n.get("fields") or n.get("properties") or {}).get(k))
        return n

    rep: dict[str, Any] = {"v1_constraints": len(cons), "preserved": 0, "excluded": {}, "violations": [],
                           "v2_top_level_properties_added": sorted(set(v2.get("properties", {})) - set(v1.get("properties", {}))),
                           "v2_top_level_properties_removed": sorted(set(v1.get("properties", {})) - set(v2.get("properties", {})))}
    for c in cons:
        cls = A.classify(c, ids)
        if cls:
            rep["excluded"][cls] = rep["excluded"].get(cls, 0) + 1
            if cls == "identity_marker":
                rep["identity_marker"] = {"v1": c["value"], "v2": (node_at(v2, c["path"]) or {}).get(c["keyword"])}
            continue
        if A.holds(node_at(v2, c["path"]), c["keyword"], c["value"]):
            rep["preserved"] += 1
        else:
            rep["violations"].append(c)
    return rep


# ------------------------------------------------- one tree
def one_tree(label: str, root: Path, work: Path, out: Path, compile_all: Any, render_v2: Any) -> dict[str, Any]:
    git = compile_all.git
    from l9_semantic_compiler.engine.registry import CanonicalAuthority
    from l9_semantic_compiler.passes import payload_validation as pv
    from l9_semantic_compiler.passes.projection import pending_admission_membership_closure

    res: dict[str, Any] = {"G0": git(root, "rev-parse", "HEAD"), "files": {}}
    rendered = render_v2.render(root, git, work)
    res["G2"] = git(root, "rev-parse", "HEAD")
    (out / "schemas").mkdir(parents=True, exist_ok=True)
    for n, d in sorted(rendered.items()):
        (out / "schemas" / n).write_bytes(d)
        res["files"][f"schemas/{n}"] = A.sha(d)
    manifest = root / "semantics/generic_compiler_manifest.yaml"
    text = manifest.read_text("utf-8")
    anchor = "  - strategic_planning_context_projection_v2.schema.yaml\n"
    if text.count(anchor) != 1:
        raise SystemExit("refusing: artifact_schemas anchor not unique")
    manifest.write_text(text.replace(anchor, anchor + "".join(f"  - {n}\n" for n in sorted(rendered))), "utf-8")
    for n, d in rendered.items():
        (root / "semantics" / n).write_bytes(d)
    git(root, "add", "--", "semantics")
    git(root, "commit", "-q", "-m", "R: register rendered /v2 strategic-planner-value pair (scratch)")
    r = git(root, "rev-parse", "HEAD")
    res["R"] = r

    # how the compiler sees the auditor @2 output schema at R
    authority = CanonicalAuthority(root, r, repository=OWNER)
    try:
        pv.resolve_registered_schema(authority, "l9.projection.auditor-execution/v2", kind="projection",
                                     profile_ref=AUD2)
        res["auditor_v2_schema_resolution"] = "resolved"
    except Exception as exc:  # noqa: BLE001
        res["auditor_v2_schema_resolution"] = {"error": f"{getattr(exc, 'code', None) or type(exc).__name__}: {exc}",
                                               "diagnostics": getattr(exc, "diagnostics", None)}

    with pending_admission_membership_closure():
        produced = A.compile_selected(root, r, work / "produce", PRODUCED, [SPVC2])
    sections: dict[str, dict[str, Any]] = {}
    for kind in ("projection", "composition"):
        for ref, entry in produced[kind].items():
            for art_ref, a in (entry.get("artifacts") or {}).items():
                for key in ("path", "receipt_path"):
                    p = Path(a.pop(key))
                    rel = f"payloads/{ref.replace('/', '_')}/{p.name}"
                    (out / rel).parent.mkdir(parents=True, exist_ok=True)
                    data = p.read_bytes()
                    (out / rel).write_bytes(data)
                    res["files"][rel] = A.sha(data)
                    if key == "path":
                        doc = json.loads(data)
                        sections.setdefault(ref, {})[art_ref.split("#", 1)[-1]] = doc.get("payload")
    res["producer"] = produced
    res["payload_sections"] = {
        ref: {src: A.sha(json.dumps(p, sort_keys=True).encode()) for src, p in v.items()} for ref, v in sections.items()
    }
    # auditor @1 vs @2 equality, section by section (payload content only)
    a1, a2 = sections.get(AUD1, {}), sections.get(AUD2, {})
    inv1 = [i["id"] for i in (a1.get("l9.source/invariants@1") or {}).get("invariants", [])]
    inv2 = [i["id"] for i in (a2.get("l9.source/invariants@1") or {}).get("invariants", [])]
    res["auditor_equality"] = {
        "invariants_v1": len(inv1), "invariants_v2": len(inv2),
        "set_equal": set(inv1) == set(inv2) and len(inv2) > 0,
        "order_equal": inv1 == inv2 and len(inv2) > 0,
        "only_in_v1": sorted(set(inv1) - set(inv2)), "only_in_v2": sorted(set(inv2) - set(inv1)),
        "sections_equal": {src: (a1.get(src) == a2.get(src)) for src in sorted(set(a1) | set(a2))} if a2 else {},
    }
    s1 = {i["id"] for i in (sections.get(SPV1, {}).get("l9.source/invariants@1") or {}).get("invariants", [])}
    s2 = {i["id"] for i in (sections.get(SPV2, {}).get("l9.source/invariants@1") or {}).get("invariants", [])}
    res["spv_delta"] = {"v1": len(s1), "v2": len(s2), "added": sorted(s2 - s1), "removed": sorted(s1 - s2)}
    res["auditor_v1_preservation"] = legacy_preservation(root)
    res["spv_v1_preservation"] = A.preservation(
        root, SPV2, {"projection": yaml.safe_load(rendered["strategic_planner_value_projection_v2.schema.yaml"]),
                     "composition": yaml.safe_load(rendered["strategic_planner_value_composition_v2.schema.yaml"])})
    res["_sections"] = sections
    return res


def run(args: argparse.Namespace) -> dict[str, Any]:
    compiler = Path(args.compiler_root).resolve()
    sys.path.insert(0, str(compiler / "src"))
    p2 = compiler / "tests/fixtures/scu_2026_12/p2"
    sys.path.insert(0, str(p2))
    compile_all = A.load(p2 / "compile_all.py", "compile_all")
    render_v2 = A.load(p2 / "render_v2.py", "render_v2")
    engine = A.engine_identity(compiler)
    render_v2.RENDER_ENGINE = engine
    render_v2.PACK_ROOT = A.PACK_ROOT
    git = compile_all.git
    auth = Path(args.authority_checkout).resolve()
    work = Path(args.workdir).resolve()
    out = Path(args.outdir).resolve()

    def tree(label: str) -> Path:
        root = work / label / "authority"
        root.mkdir(parents=True)
        git(root, "init", "-q")
        git(root, "fetch", "-q", str(auth), args.head_ref)
        git(root, "checkout", "-q", "--detach", "FETCH_HEAD")
        return root

    head_root = tree("head")
    head = git(head_root, "rev-parse", "HEAD")
    if not head.startswith(args.head_prefix):
        raise SystemExit(f"refusing: head {head} does not start with {args.head_prefix}")
    result: dict[str, Any] = {
        "authority": {"repository": OWNER, "ref": args.head_ref, "head": head, "stack_base": args.stack_base,
                      "admitted_baseline": args.admitted_baseline},
        "compiler": engine,
    }
    result["dependency_closure"] = dependency_closure(auth, head, args.admitted_baseline)
    result["producer_inputs"] = producer_inputs(head_root, result["dependency_closure"])

    no307_root = tree("no307")
    patch = sh("git", "-C", str(auth), "diff", "--binary", args.pr307_from, args.pr307_to)
    sh("git", "-C", str(no307_root), "apply", "-R", "--3way", "--index",
       "--exclude=scripts/validate-semantics.py", "-", input=patch)
    result["no307_reversal_excluded"] = {
        "scripts/validate-semantics.py": "validator script, not read by the compiler; #321 edits the same hunk region"}
    conflicted = sh("git", "-C", str(no307_root), "diff", "--name-only", "--diff-filter=U").decode().split()
    if conflicted:
        raise SystemExit(f"refusing: #307 reversal conflicts in {conflicted}")
    git(no307_root, "commit", "-q", "-m", f"scratch: HEAD with {args.pr307_from}..{args.pr307_to} reversed (#307-free)")
    result["no307_patch_sha256"] = A.sha(patch)
    result["no307_changed_paths"] = sh("git", "-C", str(auth), "diff", "--name-only", args.pr307_from, args.pr307_to).decode().split()

    trees = {}
    for label, root in (("head", head_root), ("no307", no307_root)):
        trees[label] = one_tree(label, root, work / label, out / label, compile_all, render_v2)
    # #307 effect: compare payload contents and rendered descriptors between the two trees
    eff: dict[str, Any] = {}
    for ref in [*PRODUCED, SPVC2]:
        h, n = trees["head"]["_sections"].get(ref), trees["no307"]["_sections"].get(ref)
        eff[ref] = "identical_payload_content" if h == n else {"differs": True,
                    "head": trees["head"]["payload_sections"].get(ref), "no307": trees["no307"]["payload_sections"].get(ref)}
    for name in ("strategic_planner_value_projection_v2.schema.yaml", "strategic_planner_value_composition_v2.schema.yaml"):
        hd = yaml.safe_load((out / "head/schemas" / name).read_bytes())
        nd = yaml.safe_load((out / "no307/schemas" / name).read_bytes())
        eff[name] = {"source_shapes_identical": hd["source_shapes"] == nd["source_shapes"],
                     "bytes_identical": (out / "head/schemas" / name).read_bytes() == (out / "no307/schemas" / name).read_bytes()}
    result["pr307_effect"] = eff
    for t in trees.values():
        t.pop("_sections")
    result["trees"] = trees
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    for n in ("authority_checkout", "head_ref", "head_prefix", "stack_base", "admitted_baseline",
              "pr307_from", "pr307_to", "compiler_root", "workdir", "outdir"):
        ap.add_argument(n)
    args = ap.parse_args(argv)
    result = run(args)
    out = Path(args.outdir)
    (out / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True, default=str) + "\n", "utf-8")
    print(json.dumps(result["authority"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
