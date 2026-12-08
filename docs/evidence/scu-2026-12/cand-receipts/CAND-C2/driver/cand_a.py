"""CAND-A: candidate-only compiler qualification of Quantum-L9/.github#315 (F1 /v2 schemas).

Usage: python cand_a.py <authority-checkout> <authority-ref> <expected-sha> <compiler-root> <workdir> <outdir>

Runs the ADR-043 D7 route (G1 grammars, G2 catalog, S synthesis,
payload_validation.registered_schema_documents) with the compiler importable from
<compiler-root>, in-process under the pending-admission switch for reference_closure, over a
fresh scratch repository whose G0 is exactly the authority commit <expected-sha>. It then
registers the rendered pair in a scratch commit R and runs the real producer. Nothing is
written to the authority checkout or to the compiler checkout. No schema content is authored
here: every descriptor comes from synthesis. The checks are observational.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

OWNER = "Quantum-L9/.github"
PACK_ROOT = "docs/candidates/cand-a-gh315"
SPV2 = "l9.projection/strategic-planner-value@2"
SPV1 = "l9.projection/strategic-planner-value@1"
SPVC2 = "l9.compose/strategic-planner-value@2"
AUD2 = "l9.projection/auditor-execution@2"
AUD1 = "l9.projection/auditor-execution@1"
V1_SCHEMAS = {
    SPV2: (
        "semantics/strategic_planner_value_projection.schema.yaml",
        "semantics/strategic_planner_value_composition.schema.yaml",
    ),
    AUD2: ("semantics/auditor_execution_projection.schema.yaml", None),
}
CARRIED = ("const", "enum", "required", "min_items")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def engine_identity(compiler: Path) -> dict[str, str]:
    rev = subprocess.run(
        ["git", "-C", str(compiler), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    archive = subprocess.run(
        ["git", "-C", str(compiler), "archive", rev, "src"], check=True, capture_output=True
    ).stdout
    return {"revision": rev, "executable_digest": "sha256:" + sha(archive)}


# ---------------------------------------------------------------- generic v1 constraint walk
def v1_constraints(doc: dict, composition: bool) -> list[dict[str, Any]]:
    """Every (route, path, keyword, value) a v1 schema declares; route is '*' or a namespace."""
    out: list[dict[str, Any]] = []

    def walk(node: Any, path: tuple, route: str) -> None:
        if not isinstance(node, dict):
            return
        for kw in CARRIED:
            if kw in node:
                out.append({"route": route, "path": list(path), "keyword": kw, "value": node[kw]})
        container = "fields" if node.get("fields") is not None else "properties"
        for key, child in (node.get(container) or {}).items():
            walk(child, path + (key,), route)
        if isinstance(node.get("items"), dict):
            walk(node["items"], path + ("[*]",), route)

    if not composition:
        for kw in CARRIED:
            if kw in doc:
                out.append({"route": "*", "path": [], "keyword": kw, "value": doc[kw]})
        for key, child in (doc.get("properties") or {}).items():
            walk(child, (key,), "*")
    else:
        for kw in CARRIED:
            if kw in doc:
                out.append({"route": "@composition", "path": [], "keyword": kw, "value": doc[kw]})
        for ns, node in (doc.get("properties") or {}).items():
            if not isinstance(node, dict) or "properties" not in node:
                walk(node, (ns,), "@envelope")
                continue
            if "required" in node:
                out.append({"route": ns, "path": [], "keyword": "required", "value": node["required"]})
            for key, child in node["properties"].items():
                walk(child, (key,), ns)
    return out


def classify(c: dict[str, Any], invariant_ids: set[str]) -> str | None:
    """Generic membership classification, computed from the ledger, not from the compiler list.

    membership: an enum whose every value is an invariant id of the admitted ledger, or a
    min_items on an array that holds selected invariant records. identity_marker: the legacy
    payload `schema` field (replaced by registered schema_id under source-class dispatch).
    composition_coverage: the composition root's namespace-set `required` and its envelope
    fields (enforced by validate_composition_payload, not by a source descriptor).
    """
    path, kw, value = c["path"], c["keyword"], c["value"]
    if path[:1] == ["schema"]:
        return "identity_marker"
    if c["route"] in ("@composition", "@envelope"):
        return "composition_coverage"
    if kw == "enum" and isinstance(value, list) and value and set(value) <= invariant_ids:
        return "membership"
    if kw == "min_items" and path == ["invariants"]:
        # only the selected invariant-record array's count; nested id lists are verified
        return "membership"
    return None


def descriptor_node(descriptor: dict, path: list[str]) -> Any:
    node: Any = descriptor
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get("items") if key == "[*]" else (node.get("fields") or {}).get(key)
    return node


def holds(node: Any, kw: str, value: Any) -> bool:
    if not isinstance(node, dict) or kw not in node:
        return False
    got = node[kw]
    if kw == "const":
        return got == value
    if kw == "required":
        return set(value) <= set(got)
    if kw == "enum":
        return set(got) <= set(value)
    if kw == "min_items":
        return got >= value
    return False


def preservation(root: Path, profile: str, rendered: dict[str, dict] | None) -> dict[str, Any]:
    proj_path, comp_path = V1_SCHEMAS[profile]
    inv = yaml.safe_load((root / "semantics/invariants.yaml").read_text("utf-8"))
    ids = {i["id"] for i in inv.get("invariants", []) if isinstance(i, dict) and "id" in i}
    constraints = v1_constraints(yaml.safe_load((root / proj_path).read_text("utf-8")), False)
    if comp_path:
        constraints += v1_constraints(yaml.safe_load((root / comp_path).read_text("utf-8")), True)
    report: dict[str, Any] = {
        "v1_constraints": len(constraints), "preserved": 0, "excluded": {}, "excluded_sites": [],
        "violations": [],
    }
    if rendered is None:
        report["violations"].append({"reason": "no /v2 schema rendered; nothing can preserve v1"})
        return report
    proj = rendered["projection"]
    comp = rendered.get("composition")
    for c in constraints:
        cls = classify(c, ids)
        if cls:
            report["excluded"][cls] = report["excluded"].get(cls, 0) + 1
            report["excluded_sites"].append({"class": cls, "route": c["route"], "path": c["path"], "keyword": c["keyword"]})
            continue
        targets: list[tuple[str, dict]] = []
        for doc_kind, doc in (("projection", proj), ("composition", comp)):
            if doc is None:
                continue
            for shape in doc["source_shapes"]:
                if c["route"] == "*":
                    if c["path"] and c["path"][0] in (shape["descriptor"].get("fields") or {}):
                        targets.append((f"{doc_kind}:{shape['source_class']}", shape["descriptor"]))
                elif c["route"] == shape["source_class"]:
                    targets.append((f"{doc_kind}:{shape['source_class']}", shape["descriptor"]))
        if not targets:
            report["violations"].append({**c, "reason": "no /v2 source shape carries this site"})
            continue
        bad = [t for t, d in targets if not holds(descriptor_node(d, c["path"]), c["keyword"], c["value"])]
        if bad:
            report["violations"].append({**c, "reason": "not preserved", "at": bad})
        else:
            report["preserved"] += 1
    return report


# ---------------------------------------------------------------- producer
def compile_selected(root: Path, revision: str, out: Path,
                     projections: list[str], compositions: list[str]) -> dict[str, Any]:
    """The compile_all.compile_all producer calls, restricted to the named profiles."""
    from l9_semantic_compiler.engine.compiler import (
        CompositionRequest, ProjectionRequest, SemanticCompiler,
    )
    from l9_semantic_compiler.engine.registry import CanonicalAuthority
    from l9_semantic_compiler.passes import projection as projection_pass

    spec = {"repository": OWNER, "root": str(root), "revision": revision}
    report: dict[str, Any] = {"projection": {}, "composition": {}}
    projected: dict[str, list[Path]] = {}

    def failure(exc: BaseException) -> dict[str, Any]:
        return {"failure": f"{getattr(exc, 'code', None) or type(exc).__name__}: {exc}",
                "diagnostics": getattr(exc, "diagnostics", None)}

    def record(res: Any) -> dict[str, Any]:
        entry: dict[str, Any] = {"result": res.result, "artifacts": {}}
        for e in res.artifacts:
            entry["artifacts"][e.ref] = {"digest": e.digest, "path": str(e.path),
                                         "receipt_path": str(e.receipt_path)}
        return entry

    for ref in projections:
        target = out / "projection" / ref.replace("/", "_")
        try:
            pins = projection_pass.projection_coordinates(
                CanonicalAuthority(root, revision, repository=OWNER), ref)
            res = SemanticCompiler().project(ProjectionRequest.from_dict({
                "schema": "l9.semantic-projection-request/v1", "authority": spec,
                "projection_profile": pins["projection_profile"], "sources": pins["sources"],
                "output_root": str(target)}))
        except Exception as exc:  # noqa: BLE001 - the typed failure is the recorded outcome
            report["projection"][ref] = failure(exc)
            continue
        report["projection"][ref] = record(res)
        projected[ref] = [e.path for e in res.artifacts]
    for ref in compositions:
        target = out / "composition" / ref.replace("/", "_")
        try:
            resolved = CanonicalAuthority(root, revision, repository=OWNER).resolve_profile(ref)
            comp = (resolved.record.get("composes") or {}).get("projection_profile")
            if not projected.get(comp):
                report["composition"][ref] = {"failure": "no_component_projection", "component": comp}
                continue
            res = SemanticCompiler().compose(CompositionRequest.from_dict({
                "schema": "l9.semantic-composition-request/v1", "authority": spec,
                "composition_profile": {"ref": resolved.ref, "digest": resolved.digest},
                "components": [str(c) for c in projected[comp]], "output_root": str(target)}))
        except Exception as exc:  # noqa: BLE001
            report["composition"][ref] = failure(exc)
            continue
        report["composition"][ref] = record(res)
    return report


def ids_in(obj: Any) -> list[str] | None:
    """Invariant ids of a projection payload (top-level) or composition payload (namespaced)."""
    if not isinstance(obj, dict):
        return None
    payload = obj.get("payload", obj)
    invs = payload.get("invariants") if isinstance(payload, dict) else None
    if isinstance(invs, dict):
        invs = invs.get("invariants")
    if isinstance(invs, list):
        return [i.get("id") for i in invs if isinstance(i, dict)]
    return None


# ---------------------------------------------------------------- run
def run(args: argparse.Namespace) -> dict[str, Any]:
    compiler = Path(args.compiler_root).resolve()
    sys.path.insert(0, str(compiler / "src"))
    p2 = compiler / "tests/fixtures/scu_2026_12/p2"
    sys.path.insert(0, str(p2))
    compile_all = load(p2 / "compile_all.py", "compile_all")
    render_v2 = load(p2 / "render_v2.py", "render_v2")
    git = compile_all.git

    engine = engine_identity(compiler)
    render_v2.RENDER_ENGINE = engine
    render_v2.PACK_ROOT = PACK_ROOT

    work = Path(args.workdir).resolve()
    out = Path(args.outdir).resolve()
    root = work / "authority"
    root.mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "fetch", "-q", str(Path(args.authority_checkout).resolve()), args.authority_ref)
    git(root, "checkout", "-q", "--detach", "FETCH_HEAD")
    g0 = git(root, "rev-parse", "HEAD")
    if g0 != args.expected_sha:
        raise SystemExit(f"refusing: G0 {g0} != expected {args.expected_sha}")

    from l9_semantic_compiler.engine.registry import CanonicalAuthority
    from l9_semantic_compiler.passes import payload_validation as pv
    from l9_semantic_compiler.passes.projection import pending_admission_membership_closure

    result: dict[str, Any] = {
        "authority": {"repository": OWNER, "ref": args.authority_ref, "head": g0},
        "compiler": engine,
        "commits": {"G0": g0},
        "files": {},
    }

    # --- D7 render: strategic-planner-value@2 pair (render_v2's own stage code, unmodified)
    rendered_bytes = render_v2.render(root, git, work)
    head = git(root, "rev-parse", "HEAD")
    result["commits"]["G2_strategic_planner_value"] = head
    (out / "schemas").mkdir(parents=True, exist_ok=True)
    for name, data in sorted(rendered_bytes.items()):
        (out / "schemas" / name).write_bytes(data)
        result["files"][f"schemas/{name}"] = sha(data)
    request = work / "request-strategic-planner-value.yaml"
    if request.exists():
        (out / "schemas" / request.name).write_bytes(request.read_bytes())
        result["files"][f"schemas/{request.name}"] = sha(request.read_bytes())

    # --- D7 render attempt: auditor-execution@2 (it declares no composition profile)
    tool = render_v2._tool()
    aud_attempt: dict[str, Any] = {}
    try:
        with pending_admission_membership_closure():
            code = tool.phase_grammars(argparse.Namespace(
                github_root=str(root), authority_revision=head, projection=AUD2,
                composition=None, pack_dir=f"{PACK_ROOT}/auditor-execution",
            ))
        aud_attempt = {"grammars_exit": code}
    except BaseException as exc:  # noqa: BLE001 - the refusal is the recorded outcome
        aud_attempt = {"refused": f"{type(exc).__name__}: {exc}"}
    git(root, "checkout", "-q", "--", ".")
    git(root, "clean", "-qfd")
    aud_attempt["registration_route"] = (
        "payload_validation.registered_schema_documents(pair, *, owner, projection_artifact_id, "
        "composition_artifact_id) renders projection+composition pairs only; "
        f"{AUD2} declares no composition profile"
    )

    # --- R: register the rendered pair in a scratch commit
    manifest = root / "semantics/generic_compiler_manifest.yaml"
    text = manifest.read_text("utf-8")
    anchor = "  - strategic_planning_context_projection_v2.schema.yaml\n"
    if text.count(anchor) != 1:
        raise SystemExit("refusing: artifact_schemas anchor not unique")
    added = "".join(f"  - {n}\n" for n in sorted(rendered_bytes))
    manifest.write_text(text.replace(anchor, anchor + added), "utf-8")
    for name, data in rendered_bytes.items():
        (root / "semantics" / name).write_bytes(data)
    git(root, "add", "--", "semantics")
    git(root, "commit", "-q", "-m", "R: register rendered /v2 strategic-planner-value pair (scratch)")
    r = git(root, "rev-parse", "HEAD")
    result["commits"]["R"] = r

    # --- D7 conformance of each rendered document, resolved at R as the producer resolves it
    authority = CanonicalAuthority(root, r, repository=OWNER)
    rendered_docs: dict[str, dict] = {}
    d7: dict[str, Any] = {}
    for kind, profile_ref, file in (
        ("projection", SPV2, "strategic_planner_value_projection_v2.schema.yaml"),
        ("composition", SPVC2, "strategic_planner_value_composition_v2.schema.yaml"),
    ):
        doc = yaml.safe_load(rendered_bytes[file])
        rendered_docs[kind] = doc
        checks: dict[str, Any] = {
            "document_schema": doc.get("schema") == pv.REGISTERED_SCHEMA_DOCUMENT,
            "source_class_dispatch": doc.get("payload_validation") == {"protocol": pv.SOURCE_CLASS_DISPATCH},
            "derivation_is_synthesis": (doc.get("derivation") or {}).get("method") == "l9.schema-candidate-synthesis",
            "admission_not_granted": doc.get("admission") == "not_granted",
            "owner": (doc.get("authority") or {}).get("owner") == OWNER,
            "governs_profile": (doc.get("governed_by") or {}) == {
                ("projection_profile_ref" if kind == "projection" else "composition_profile_ref"): profile_ref
            },
        }
        try:
            reg = pv.resolve_registered_schema(authority, doc["schema_id"], kind=kind, profile_ref=profile_ref)
            declared = list((authority.resolve_profile(SPV2).record.get("sources") or {}).keys())
            pv.verify_profile_source_membership(reg, declared)
            checks["resolves_parses_and_covers_profile_sources_at_R"] = True
        except Exception as exc:  # noqa: BLE001
            checks["resolves_parses_and_covers_profile_sources_at_R"] = f"{type(exc).__name__}: {exc}"
        d7[file] = checks

    # --- P: the real producer at R under the pending-admission switch
    with pending_admission_membership_closure():
        produced = compile_selected(root, r, work / "produce", [SPV1, SPV2, AUD1, AUD2], [SPVC2])
    invariants: dict[str, list[str]] = {}
    for section in ("projection", "composition"):
        for ref, entry in produced[section].items():
            for art_ref, a in (entry.get("artifacts") or {}).items():
                for key in ("path", "receipt_path"):
                    path = Path(a.pop(key))
                    rel = f"payloads/{ref.replace('/', '_')}/{path.name}"
                    (out / rel).parent.mkdir(parents=True, exist_ok=True)
                    data = path.read_bytes()
                    (out / rel).write_bytes(data)
                    result["files"][rel] = sha(data)
                    if key == "path":
                        found = ids_in(json.loads(data))
                        if found is not None:
                            invariants.setdefault(ref, []).extend(found)
    result["producer"] = produced

    # --- L9-DERIVED-001 explicit delta: @2 minus @1, from the produced payloads
    def delta(v1: str, v2: str) -> dict[str, Any]:
        a, b = set(invariants.get(v1, [])), set(invariants.get(v2, []))
        return {"v1_count": len(a), "v2_count": len(b), "added": sorted(b - a), "removed": sorted(a - b)}

    result["delta"] = {
        "strategic_planner_value": delta(SPV1, SPV2),
        "auditor_execution": delta(AUD1, AUD2),
        "composition_invariants": sorted(set(invariants.get(SPVC2, []))),
    }

    # --- generic v1 non-membership preservation
    pres: dict[str, Any] = {
        SPV2: preservation(root, SPV2, rendered_docs),
        AUD2: preservation(root, AUD2, None),
    }
    by_class, excluded = tool.carried_constraints(root, SPV2)
    pres["cross_check_compiler_carry_forward"] = {
        "carried_sites": sum(len(v) for v in by_class.values()),
        "compiler_exclusions": sorted(f"{list(p)}:{k}" for p, k in excluded),
    }
    result.update({"d7": d7, "auditor_render_attempt": aud_attempt, "preservation": pres})
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    for name in ("authority_checkout", "authority_ref", "expected_sha", "compiler_root", "workdir", "outdir"):
        ap.add_argument(name)
    args = ap.parse_args(argv)
    result = run(args)
    out = Path(args.outdir)
    (out / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True, default=str) + "\n", "utf-8")
    print(json.dumps({k: result[k] for k in ("authority", "compiler", "commits")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
