"""Node byte-identity proof for release v0.19.0: one frozen input set, two compilers, one diff.

Usage (from the repository root; every path it writes is under ``--work``)::

    python docs/release/v0.19.0/node_identity.py prove --base 6fa635d --head HEAD \
        --work <empty temporary directory> --record <json path>

1. ``git archive`` exports the base and head commits (the source repository is only read).
2. The head's own test helpers materialize the inputs once, under ``<work>/inputs``: the State
   node specimen with the declarations its birth tests use, the State ec92985 repo-contracts
   specimen, and the content-to-record node candidate with its canonical authority store.
3. Each compiler runs every case with ``python -m l9_semantic_compiler`` from its own ``src``
   over those same inputs, writing into the same path ``<work>/out``, which is then moved aside.
   The output path therefore never differs between the two runs.
4. The two result trees (output files, exit status, stdout, stderr) are compared byte for byte.

A third run, ``base@<head version>``, is the base export with only its
``SemanticCompiler.version`` literal replaced by the head's. The version is a declared compiler
input that every receipt, manifest and conformance IR embeds, so comparing that run with the head
isolates the version stamp: any remaining difference is a behaviour change.

Stdlib only for the comparison; the prepare step imports the head's tests (PyYAML, jsonschema,
pytest are the repository's declared dev dependencies).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

_VERSION_LITERAL = re.compile(r'^(    version = ")([^"]+)(")$', re.MULTILINE)
_ENGINE = Path("src/l9_semantic_compiler/engine/compiler.py")


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True
    ).stdout


def export(repo: Path, revision: str, dest: Path) -> tuple[str, Path]:
    commit = (
        _git(repo, "rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()
    )
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(_git(repo, "archive", commit))) as tar:
        tar.extractall(dest, filter="data")
    return commit, dest


def compiler_version(tree: Path) -> str:
    match = _VERSION_LITERAL.search((tree / _ENGINE).read_text())
    assert match is not None, f"no SemanticCompiler.version literal in {tree / _ENGINE}"
    return match.group(2)


def restamp(tree: Path, version: str) -> None:
    path = tree / _ENGINE
    text, count = _VERSION_LITERAL.subn(rf"\g<1>{version}\g<3>", path.read_text())
    assert count == 1
    path.write_text(text)


def prepare(head_tree: Path, inputs: Path) -> list[dict[str, Any]]:
    """Materialize every case's inputs with the head's own test helpers; return the cases."""
    sys.path[:0] = [str(head_tree / "tests"), str(head_tree / "src")]
    os.chdir(head_tree)
    # The head's own test helpers, imported from the exported tree at run time.
    birth_ready = importlib.import_module("test_birth_ready")
    ctr = importlib.import_module("test_content_to_record_specimen")
    node_birth = importlib.import_module("test_node_birth")
    python_node = importlib.import_module("test_python_node")

    state = node_birth._birth_args(inputs / "state")
    declared = birth_ready._declared(
        inputs / "state-declared", runtime=birth_ready.STATE_RUNTIME
    )
    ec9 = inputs / "state-ec92985"
    ctr_root = inputs / "content-to-record"
    shutil.copytree(ctr._SPECIMEN, ctr_root)
    # G10: the raw WorkflowSpec omits workflow.calculus_ref; the head's tests compile the
    # overlaid copy, so both compilers get that same overlaid input.
    overlay = getattr(ctr, "overlay_calculus_ref", None)
    if overlay is not None:
        overlay(ctr_root / "workflow-spec.yaml")
    shutil.copytree(head_tree / "tests/specimens/l9-state-ec92985", ec9)
    if overlay is not None:
        overlay(ec9 / "workflow-spec.yaml")
    authority = ctr._canonical_authority_store(inputs / "ctr-authority")

    def declared_inputs(args: dict[str, Any]) -> list[str]:
        return [
            "--topology", str(args["topology_path"]),
            "--repository-spec", str(args["repository_path"]),
            "--workflow-spec", str(args["workflow_path"]),
            "--authority-lock", str(args["authority_lock_path"]),
        ]  # fmt: skip

    ctr_inputs = [
        "--topology", str(ctr_root / "product-topology.yaml"),
        "--repository-spec", str(ctr_root / "repository-spec.yaml"),
        "--workflow-spec", str(ctr_root / "workflow-spec.yaml"),
    ]  # fmt: skip
    return [
        {
            "id": "state-node-build",
            "steps": [
                [
                    "node-build", *declared_inputs(state),
                    "--contract-catalog", str(state["contract_catalog_path"]),
                    "--target-binding", python_node._BINDING,
                    "--output-dir", "{OUT}/build",
                ]
            ],
        },
        {
            "id": "state-node-build-birth-ready",
            "steps": [
                [
                    "node-build", *declared_inputs(declared),
                    "--contract-catalog", str(birth_ready._catalog(declared)),
                    "--output-dir", "{OUT}/build",
                    "--birth-ready", "--source-revision", "a" * 40,
                ]
            ],
        },
        {
            "id": "state-ec92985-repo-contracts",
            "steps": [
                [
                    "repo-contracts",
                    "--topology", str(ec9 / "product-topology.yaml"),
                    "--repository-spec", str(ec9 / "repository-spec.yaml"),
                    "--workflow-spec", str(ec9 / "workflow-spec.yaml"),
                    "--authority-lock", str(ec9 / "semantics.lock.yaml"),
                    "--output-dir", "{OUT}/build",
                ]
            ],
        },
        {
            "id": "content-to-record-product-build",
            "steps": [
                [
                    "product-lock", *ctr_inputs,
                    "--authority-root", str(authority),
                    "--authority-revision", ctr._AUTHORITY_REVISION,
                    "--output", "{OUT}/semantics.lock.yaml",
                ],
                [
                    "product-build", *ctr_inputs,
                    "--authority-lock", "{OUT}/semantics.lock.yaml",
                    "--contract-catalog", str(ctr_root / "contracts/compiler-core.yaml"),
                    "--authority-root", str(authority),
                    "--output-dir", "{OUT}/build",
                ],
            ],
        },
    ]  # fmt: skip


def run(compiler: Path, cases: list[dict[str, Any]], out: Path) -> None:
    """Run every case with ``compiler``'s ``src`` into ``out`` (which must not exist)."""
    env = {**os.environ, "PYTHONPATH": str(compiler / "src"), "PYTHONHASHSEED": "0"}
    for case in cases:
        case_out = out / case["id"]
        case_out.mkdir(parents=True)
        for index, step in enumerate(case["steps"]):
            argv = [arg.replace("{OUT}", str(case_out)) for arg in step]
            result = subprocess.run(
                [sys.executable, "-m", "l9_semantic_compiler", *argv],
                cwd=case_out,
                env=env,
                capture_output=True,
            )
            (case_out / f"_step{index}.exit").write_text(f"{result.returncode}\n")
            (case_out / f"_step{index}.stdout").write_bytes(result.stdout)
            (case_out / f"_step{index}.stderr").write_bytes(result.stderr)


def tree_digests(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def compare(left: Path, right: Path) -> dict[str, Any]:
    a, b = tree_digests(left), tree_digests(right)
    return {
        "files": len(b),
        "only_left": sorted(set(a) - set(b)),
        "only_right": sorted(set(b) - set(a)),
        "differ": sorted(k for k in set(a) & set(b) if a[k] != b[k]),
        "identical": a == b,
    }


_FIELD = re.compile(r'^\s*(?:-\s*)?"?([A-Za-z_][A-Za-z0-9_]*)"?\s*[:=]')
_DIGEST = re.compile(r"(?:sha256:)?[0-9a-f]{64}")
_HEADER = re.compile(r"^Generated by l9-semantic-compiler ")


def field_changes(
    left: Path, right: Path, files: list[str], base_version: str, head_version: str
) -> dict[str, dict[str, list[str]]]:
    """Name, per differing file, each changed field and why it changed.

    ``version``: the line becomes the head line when the base version string is replaced by the
    head version string. ``derived``: the two lines are equal once every sha256 digest is masked,
    so only a digest (or a digest-keyed identity) moved; the entry is the field name, or
    ``generated-header ImplementationIR digest`` for the provenance line of an emitted Python
    module. Anything else, and any file whose line count differs, is ``unclassified``: a behaviour
    change, never coerced into either class.
    """
    out: dict[str, dict[str, list[str]]] = {}
    for name in files:
        a = (left / name).read_text().splitlines()
        b = (right / name).read_text().splitlines()
        entry: dict[str, set[str]] = {
            "version": set(),
            "derived": set(),
            "unclassified": set(),
        }
        if len(a) != len(b):
            entry["unclassified"].add(f"<line count {len(a)} != {len(b)}>")
        for x, y in zip(a, b, strict=False):
            if x == y:
                continue
            match = _FIELD.match(y)
            if x.replace(base_version, head_version) == y and match is not None:
                entry["version"].add(match.group(1))
            elif _DIGEST.sub("<digest>", x) == _DIGEST.sub("<digest>", y):
                if match is not None:
                    entry["derived"].add(match.group(1))
                elif _HEADER.match(y.strip()):
                    entry["derived"].add("generated-header ImplementationIR digest")
                else:
                    entry["unclassified"].add(y.strip()[:80])
            else:
                entry["unclassified"].add(y.strip()[:80])
        out[name] = {k: sorted(v) for k, v in entry.items()}
    return out


def prove(repo: Path, base: str, head: str, work: Path) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=False)
    base_commit, base_tree = export(repo, base, work / "base")
    head_commit, head_tree = export(repo, head, work / "head")
    _, restamped_tree = export(repo, base, work / "base-restamped")
    head_version = compiler_version(head_tree)
    restamp(restamped_tree, head_version)
    cwd = Path.cwd()
    try:
        cases = prepare(head_tree, work / "inputs")
    finally:
        os.chdir(cwd)
    (work / "cases.json").write_text(json.dumps(cases, indent=2) + "\n")
    labels = {"base": base_tree, "head": head_tree, "base-restamped": restamped_tree}
    for label, tree in labels.items():
        run(tree, cases, work / "out")
        (work / "out").rename(work / f"result-{label}")
    exits = {
        case["id"]: (
            work / "result-head" / case["id"] / f"_step{len(case['steps']) - 1}.exit"
        )
        .read_text()
        .strip()
        for case in cases
    }
    raw = compare(work / "result-base", work / "result-head")
    base_version = compiler_version(base_tree)
    raw["fields"] = field_changes(
        work / "result-base",
        work / "result-head",
        raw["differ"],
        base_version,
        head_version,
    )
    return {
        "schema": "l9.semantic-compiler.node-identity/v1",
        "base": {"commit": base_commit, "version": base_version},
        "head": {"commit": head_commit, "version": head_version},
        "cases": [case["id"] for case in cases],
        "head_exit_status": exits,
        "raw": raw,
        "version_restamped": compare(
            work / "result-base-restamped", work / "result-head"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prove")
    p.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    p.add_argument("--base", default="6fa635d")
    p.add_argument("--head", default="HEAD")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--record", type=Path, required=True)
    args = parser.parse_args(argv)
    record = prove(args.repo.resolve(), args.base, args.head, args.work.resolve())
    args.record.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0 if record["version_restamped"]["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
