"""Evidence run: source-class dispatch over the seven narrowed v3.28.0 sources.

Usage (from the compiler repository root, with its virtualenv)::

    .venv/bin/python docs/evidence/payload-validation-successor-2026-11-08/run_evidence.py \
        --authority <clone of Quantum-L9/.github> --authority-revision <sha> \
        --baseline-revision <compiler sha before the protocol> --out <evidence.json>

The authority clone is copied into a scratch repository and extended with three
successor profile pairs (``@2``) that restore whole-source ``$`` selection for
exactly the sources ``identity-assurance@1``, ``strategic-planning-context@1``
and ``strategic-metacognition@1`` narrowed from ``$`` (ADR-025, PATCH-03).
Their registered output schemas are observed from the exact selected bytes for
this evidence only; they are not proposals for admission. Nothing in the input
clone is modified, no admitted schema is regenerated and no @1 profile changes.

Recorded:

* full field preservation of each restored source, its top-level ``schema``
  field included, with selection equivalence and payload_schema criteria;
* composition of the full payloads under exact source-class namespaces;
* two isolated runs producing byte-identical artifacts and receipts;
* the baseline compiler (``git archive`` of ``--baseline-revision``) rejecting
  every successor profile as producer and every successor artifact as consumer;
* byte-identical v1 artifacts and receipts from the baseline and current
  compilers for the three admitted @1 profile pairs (v1 replay unchanged).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from test_payload_validation_protocol import _admitting  # noqa: E402

from l9_semantic_compiler.engine.canonical import normalize  # noqa: E402
from l9_semantic_compiler.engine.registry import CanonicalAuthority  # noqa: E402
from l9_semantic_compiler.engine.selectors import select_records  # noqa: E402
from l9_semantic_compiler.passes.payload_validation import (  # noqa: E402
    REGISTERED_SCHEMA_DOCUMENT,
    SOURCE_CLASS_DISPATCH,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (  # noqa: E402
    CANDIDATE_DIALECT_REF,
)

REPOSITORY = "Quantum-L9/.github"
NARROWING_COMMIT = "2349a90b86b2d90ad5b1aa5a026fee58dbec75f3"
PAIRS = ("identity-assurance", "strategic-planning-context", "strategic-metacognition")
PROTOCOL = {"protocol": SOURCE_CLASS_DISPATCH}


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=evidence",
            "-c",
            "user.email=evidence@invalid",
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def sha(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob("*.json"))}


def descriptor(payload):
    shape = _admitting([normalize(payload)])
    if isinstance(payload, dict) and isinstance(payload.get("schema"), str):
        shape["fields"]["schema"] = {"type": "string", "const": payload["schema"]}
    return shape


def restored_classes(origin: Path) -> dict[str, list[str]]:
    """The source classes each @1 profile selected with ``$`` before PATCH-03."""
    before = yaml.safe_load(
        git(origin, "show", f"{NARROWING_COMMIT}^:semantics/projection_profiles.yaml")
    )
    records = {
        r["id"]: r
        for value in before.values()
        if isinstance(value, list)
        for r in value
        if isinstance(r, dict) and "id" in r
    }
    return {
        name: [
            cls
            for cls, spec in records[f"l9.projection/{name}@1"]["sources"].items()
            if spec["selectors"] == ["$"]
        ]
        for name in PAIRS
    }


def extend(root: Path, restored: dict[str, list[str]], revision: str) -> str:
    semantics = root / "semantics"
    authority = CanonicalAuthority(root, revision, repository=REPOSITORY)
    profiles = yaml.safe_load((semantics / "projection_profiles.yaml").read_text())
    compositions = yaml.safe_load((semantics / "composition_profiles.yaml").read_text())
    manifest = yaml.safe_load(
        (semantics / "generic_compiler_manifest.yaml").read_text()
    )
    projection_list = next(
        v
        for v in profiles.values()
        if isinstance(v, list)
        and any(
            r.get("id") == "l9.projection/identity-assurance@1"
            for r in v
            if isinstance(r, dict)
        )
    )
    composition_list = next(
        v
        for v in compositions.values()
        if isinstance(v, list)
        and any(
            r.get("id") == "l9.compose/identity-assurance@1"
            for r in v
            if isinstance(r, dict)
        )
    )
    for name in PAIRS:
        v1 = authority.resolve_profile(f"l9.projection/{name}@1").record
        compose_v1 = authority.resolve_profile(f"l9.compose/{name}@1").record
        record = json.loads(json.dumps(v1))
        record["id"] = f"l9.projection/{name}@2"
        for cls in restored[name]:
            record["sources"][cls] = {"selectors": ["$"]}
        record["output"] = {"schema": f"l9.projection.{name}/v2"}
        record["payload_validation"] = dict(PROTOCOL)
        record.pop("successor_of", None)
        record.pop("breaking_changes", None)
        projection_list.append(record)
        compose = json.loads(json.dumps(compose_v1))
        compose["id"] = f"l9.compose/{name}@2"
        compose["composes"] = {"projection_profile": record["id"]}
        compose["output"] = {"schema": f"l9.composed-projection.{name}/v2"}
        compose["payload_validation"] = dict(PROTOCOL)
        composition_list.append(compose)
        catalog = authority.resolve_profile(f"l9.projection/{name}@1").catalog
        shapes = []
        for cls, spec in record["sources"].items():
            source = authority.resolve_source(catalog, cls)
            payload, _ = select_records(source.document.document, spec["selectors"])
            shapes.append(
                {
                    "source_class": cls,
                    "source_ref": source.ref,
                    "descriptor": descriptor(payload),
                }
            )
        for kind, schema_id, profile_ref in (
            ("projection", record["output"]["schema"], record["id"]),
            ("composition", compose["output"]["schema"], compose["id"]),
        ):
            filename = f"evidence_{name.replace('-', '_')}_{kind}_v2.schema.yaml"
            (semantics / filename).write_text(
                yaml.safe_dump(
                    {
                        "schema": REGISTERED_SCHEMA_DOCUMENT,
                        "canonical": True,
                        "artifact_id": f"l9.schema/evidence-{name}-{kind}@2",
                        "authority": {"owner": REPOSITORY},
                        "schema_id": schema_id,
                        "document_kind": f"{kind}_payload_schema",
                        "payload_validation": dict(PROTOCOL),
                        "descriptor_dialect": CANDIDATE_DIALECT_REF,
                        "governed_by": {f"{kind}_profile_ref": profile_ref},
                        "source_shapes": shapes,
                        "admission": "not_granted",
                    },
                    sort_keys=False,
                )
            )
            manifest["requires"]["artifact_schemas"].append(filename)
    for name, document in (
        ("projection_profiles.yaml", profiles),
        ("composition_profiles.yaml", compositions),
        ("generic_compiler_manifest.yaml", manifest),
    ):
        (semantics / name).write_text(yaml.safe_dump(document, sort_keys=False))
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "evidence: successor @2 profile pairs")
    return git(root, "rev-parse", "HEAD")


DRIVER = r"""
import json, sys
from pathlib import Path
from l9_semantic_compiler.engine.compiler import (
    CompositionRequest, ProjectionRequest, SemanticCompiler, load_artifact_file)
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.passes import projection as P

root, revision, op, ref, out = sys.argv[1:6]
extra = sys.argv[6:]
spec = {"repository": "Quantum-L9/.github", "root": root, "revision": revision}
try:
    authority = CanonicalAuthority(root, revision, repository=spec["repository"])
    if op == "project":
        pins = P.projection_coordinates(authority, ref)
        result = SemanticCompiler().project(ProjectionRequest.from_dict({
            "schema": "l9.semantic-projection-request/v1", "authority": spec,
            "projection_profile": pins["projection_profile"],
            "sources": pins["sources"], "output_root": out}))
        print(json.dumps({"ok": True, "result": result.result,
            "artifacts": [str(e.path) for e in result.artifacts]}))
    elif op == "compose":
        profile = authority.resolve_profile(ref)
        result = SemanticCompiler().compose(CompositionRequest.from_dict({
            "schema": "l9.semantic-composition-request/v1", "authority": spec,
            "composition_profile": {"ref": profile.ref, "digest": profile.digest},
            "components": extra, "output_root": out}))
        print(json.dumps({"ok": True, "result": result.result,
            "artifacts": [str(e.path) for e in result.artifacts]}))
    elif op == "verify":
        P.verify_projection_artifact(authority, load_artifact_file(ref))
        print(json.dumps({"ok": True}))
except SemanticCompilerError as exc:
    print(json.dumps({"ok": False, "code": exc.code, "message": str(exc),
        "diagnostics": exc.diagnostics}, default=str))
"""


def run(src: Path, *args: str) -> dict:
    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            f"import sys; sys.path.insert(0, {str(src)!r})\n" + DRIVER,
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout.strip().splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--authority", type=Path, required=True)
    parser.add_argument("--authority-revision", required=True)
    parser.add_argument("--baseline-revision", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    current_src = REPO / "src"
    evidence: dict = {
        "authority": {"repository": REPOSITORY, "revision": args.authority_revision},
        "compiler": {
            "current_revision": git(REPO, "rev-parse", "HEAD"),
            "baseline_revision": args.baseline_revision,
        },
    }
    with tempfile.TemporaryDirectory() as scratch_dir:
        scratch = Path(scratch_dir)
        root = scratch / "authority"
        git(scratch, "clone", "-q", "--no-hardlinks", str(args.authority), str(root))
        git(root, "checkout", "-q", "--detach", args.authority_revision)
        restored = restored_classes(root)
        evidence["restored_sources"] = restored
        evidence["restored_source_count"] = sum(len(v) for v in restored.values())
        revision = extend(root, restored, args.authority_revision)
        evidence["extended_authority_revision"] = revision
        baseline = scratch / "baseline"
        baseline.mkdir()
        archive = subprocess.run(
            ["git", "-C", str(REPO), "archive", args.baseline_revision, "src"],
            capture_output=True,
            check=True,
        ).stdout
        subprocess.run(["tar", "-x", "-C", str(baseline)], input=archive, check=True)
        baseline_src = baseline / "src"

        authority = CanonicalAuthority(root, revision, repository=REPOSITORY)
        pairs = {}
        for name in PAIRS:
            entry: dict = {}
            runs = []
            for label in ("left", "right"):
                out = scratch / label / name
                projected = run(
                    current_src,
                    str(root),
                    revision,
                    "project",
                    f"l9.projection/{name}@2",
                    str(out),
                )
                assert projected["ok"], projected
                composed = run(
                    current_src,
                    str(root),
                    revision,
                    "compose",
                    f"l9.compose/{name}@2",
                    str(scratch / label / f"{name}-composed"),
                    *projected["artifacts"],
                )
                assert composed["ok"], composed
                runs.append(
                    tree(scratch / label / name)
                    | {
                        f"composed/{k}": v
                        for k, v in tree(scratch / label / f"{name}-composed").items()
                    }
                )
                if label == "left":
                    entry["projection_result"] = projected["result"]
                    entry["composition_result"] = composed["result"]
                    artifacts = [
                        json.loads(Path(p).read_text()) for p in projected["artifacts"]
                    ]
                    receipts = sorted((out / "receipts").glob("*.json"))
                    criteria = {}
                    for receipt_path in receipts:
                        receipt = json.loads(receipt_path.read_text())
                        criteria[receipt["exact_subject_ref"]] = {
                            k: receipt["verification_basis"]["criteria"][k]["status"]
                            for k in ("selection_equivalence", "payload_schema")
                        } | {"coverage": receipt["verification_basis"]["coverage"]}
                    entry["criteria"] = criteria
                    preserved = {}
                    profile = authority.resolve_profile(f"l9.projection/{name}@2")
                    for cls in restored[name]:
                        source = authority.resolve_source(profile.catalog, cls)
                        artifact = next(
                            a for a in artifacts if a["source_ref"] == source.ref
                        )
                        preserved[cls] = {
                            "source_ref": source.ref,
                            "payload_equals_whole_source": artifact["payload"]
                            == normalize(source.document.document),
                            "source_schema_field": artifact["payload"].get("schema"),
                            "top_level_fields": len(artifact["payload"]),
                        }
                    entry["restored"] = preserved
                    composed_doc = json.loads(
                        Path(composed["artifacts"][0]).read_text()
                    )
                    entry["composition_namespaces"] = sorted(composed_doc["payload"])
                    probe_artifact = projected["artifacts"][0]
            entry["byte_identical_runs"] = runs[0] == runs[1]
            entry["files_compared"] = len(runs[0])
            old_producer = run(
                baseline_src,
                str(root),
                revision,
                "project",
                f"l9.projection/{name}@2",
                str(scratch / "old" / name),
            )
            old_consumer = run(
                baseline_src,
                str(root),
                revision,
                "verify",
                probe_artifact,
                str(scratch / "unused"),
            )
            entry["baseline_producer"] = {
                k: old_producer.get(k) for k in ("ok", "code", "message")
            }
            entry["baseline_consumer"] = {
                k: old_consumer.get(k) for k in ("ok", "code", "message")
            }
            # v1 replay: the admitted @1 pair, baseline vs current, byte for byte.
            v1 = {}
            for label, src in (("baseline", baseline_src), ("current", current_src)):
                out = scratch / f"v1-{label}" / name
                projected = run(
                    src,
                    str(root),
                    args.authority_revision,
                    "project",
                    f"l9.projection/{name}@1",
                    str(out),
                )
                assert projected["ok"], projected
                composed = run(
                    src,
                    str(root),
                    args.authority_revision,
                    "compose",
                    f"l9.compose/{name}@1",
                    str(scratch / f"v1-{label}" / f"{name}-composed"),
                    *projected["artifacts"],
                )
                assert composed["ok"], composed
                v1[label] = tree(out) | {
                    f"composed/{k}": v
                    for k, v in tree(
                        scratch / f"v1-{label}" / f"{name}-composed"
                    ).items()
                }
            entry["v1_replay_byte_identical"] = v1["baseline"] == v1["current"]
            entry["v1_files_compared"] = len(v1["current"])
            pairs[name] = entry
        evidence["pairs"] = pairs
    # Tab-indented; the committed file is then normalized by the repository JSON
    # formatter (Biome), which also collapses short arrays. Content is unchanged.
    args.out.write_text(json.dumps(evidence, indent="\t", sort_keys=True) + "\n")
    print(json.dumps(evidence, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
