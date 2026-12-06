"""Render the /v2 payload schemas of the F1 candidate successors with this compiler.

Candidate only (Quantum-L9/.github#312 @31e848d, NOT admitted). The same D7 route ADR-043 used
for contracts-conformance@2, run in-process so the pending-admission switch for
``reference_closure`` applies:

  G0  the admitted fixture tree plus the candidate's appended successor entries (a commit)
  G1  ``tools/build_schema_grammar_candidate.py grammars`` for the pair (a commit)
  G2  ``... catalog`` pinned to G1 (a commit)
  S   ``... request`` pinned to G2, then ``synthesize_candidate`` (the schema-synthesize core)
  R   ``payload_validation.registered_schema_documents`` renders the registration pair

Nothing here is hand-written schema content: every descriptor comes out of synthesis. The
compiler identity in the request is caller-asserted (the synthesis contract says so), and is
the engine commit that added the closure-aware synthesis path.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
OWNER = "Quantum-L9/.github"
#: The engine commit that rendered the committed files, and sha256 of ``git archive <it> src``.
RENDER_ENGINE = {
    "revision": "53babce5aa070d54bd5fd0bcbfceaa4c09d220db",
    "executable_digest": (
        "sha256:415fed1c7506d7d38a16537f4c44edf0511dca36e4babc1e92e6641a78de8938"
    ),
}
#: Registration pairs to render: (projection, composition, artifact stem, file stem).
PAIRS = (
    (
        "l9.projection/strategic-planner-value@2",
        "l9.compose/strategic-planner-value@2",
        "strategic-planner-value",
        "strategic_planner_value",
    ),
)
PACK_ROOT = "docs/candidates/scu-2026-12-p2-render"


def _tool() -> Any:
    spec = importlib.util.spec_from_file_location(
        "scu_p2_grammar_tool", REPO / "tools/build_schema_grammar_candidate.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply_candidate(root: Path, git: Any, candidate: dict[str, Any]) -> str:
    """G0: append the candidate's successor entries exactly as listed; commit."""
    append = candidate["append"]
    for name, key, entries in (
        ("projection_profiles.yaml", "projection_profiles", "projection_profiles"),
        ("composition_profiles.yaml", "profiles", "composition_profiles"),
    ):
        path = root / "semantics" / name
        document = yaml.safe_load(path.read_text("utf-8"))
        document[key].extend(copy.deepcopy(append[entries]))
        path.write_text(yaml.safe_dump(document, sort_keys=False), "utf-8")
    git(root, "add", "--", "semantics")
    git(root, "commit", "-q", "-m", "G0: F1 candidate successor entries")
    return git(root, "rev-parse", "HEAD")


def render(root: Path, git: Any, work: Path) -> dict[str, bytes]:
    """G1, G2, S and R over a G0 checkout; returns rendered file name -> bytes."""
    from l9_semantic_compiler.passes.payload_validation import (
        registered_schema_documents,
    )
    from l9_semantic_compiler.passes.projection import (
        pending_admission_membership_closure,
    )
    from l9_semantic_compiler.passes.schema_candidate_synthesis import (
        candidate_bytes,
        synthesize_candidate,
    )

    tool = _tool()
    base = git(root, "rev-parse", "HEAD")
    rendered: dict[str, bytes] = {}
    with pending_admission_membership_closure():
        for projection, composition, stem, file_stem in PAIRS:
            pack = f"{PACK_ROOT}/{stem}"
            code = tool.phase_grammars(
                argparse.Namespace(
                    github_root=str(root),
                    authority_revision=base,
                    projection=projection,
                    composition=composition,
                    pack_dir=pack,
                )
            )
            if code != 0:
                raise RuntimeError(f"grammars phase for {projection} exited {code}")
            git(root, "add", "--", pack)
            git(root, "commit", "-q", "-m", f"G1: grammars for {projection}")
            grammars = git(root, "rev-parse", "HEAD")
            code = tool.phase_catalog(
                argparse.Namespace(
                    github_root=str(root), pack_dir=pack, grammar_revision=grammars
                )
            )
            if code != 0:
                raise RuntimeError(f"catalog phase for {projection} exited {code}")
            git(root, "add", "--", pack)
            git(root, "commit", "-q", "-m", f"G2: catalog for {projection}")
            governance = git(root, "rev-parse", "HEAD")
            request_path = work / f"request-{stem}.yaml"
            code = tool.phase_request(
                argparse.Namespace(
                    github_root=str(root),
                    pack_dir=pack,
                    governance_revision=governance,
                    compiler_revision=RENDER_ENGINE["revision"],
                    compiler_executable_digest=RENDER_ENGINE["executable_digest"],
                    output=str(request_path),
                )
            )
            if code != 0:
                raise RuntimeError(f"request phase for {projection} exited {code}")
            request = yaml.safe_load(request_path.read_text("utf-8"))
            pair = json.loads(candidate_bytes(synthesize_candidate(request)))
            documents = registered_schema_documents(
                pair,
                owner=OWNER,
                projection_artifact_id=f"l9.schema/{stem}-projection@2",
                composition_artifact_id=f"l9.schema/{stem}-composition@2",
            )
            for kind, document in zip(("projection", "composition"), documents):
                document = {"canonical": True, **document}
                rendered[f"{file_stem}_{kind}_v2.schema.yaml"] = yaml.safe_dump(
                    document, sort_keys=False, width=100, allow_unicode=True
                ).encode("utf-8")
    return rendered


def main(argv: list[str]) -> int:
    """``render_v2.py <workdir> <outdir>``: render into <outdir> (development aid)."""
    sys.path.insert(0, str(HERE))
    import compile_all  # noqa: PLC0415 - sibling helper, loaded only here

    work, out = Path(argv[0]), Path(argv[1])
    root = work / "authority"
    root.mkdir(parents=True)
    manifest = yaml.safe_load((HERE / "FIXTURE.yaml").read_text("utf-8"))
    compile_all.materialize(HERE / manifest["archive"]["path"], root)
    candidate = yaml.safe_load(
        (HERE / "candidate/F1-successor-profiles.candidate.yaml").read_text("utf-8")
    )
    apply_candidate(root, compile_all.git, candidate)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in render(root, compile_all.git, work).items():
        (out / name).write_bytes(data)
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
