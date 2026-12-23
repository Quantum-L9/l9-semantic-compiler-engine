"""Runtime evidence for the four capabilities ``l9.binding/validation/local-sat-law-ir@1`` requires.

This is evidence for the binding's owner (``Quantum-L9/.github``), not a qualification, an admission
or a receipt. The admitted entry stays ``incompatible_until_resolved`` until the owner records a
vendor citation for each capability and accepts an executed runtime qualification.

Run from the repository root:

    .venv/bin/python docs/campaigns/SCE-BEHAVIORAL-REALIZATION-01/evidence/\
local_sat_runtime_qualification.py [--wheel <z3_solver wheel> ...] > <output.json>

It exits 1 when any probe finds a disagreement. ``--wheel`` recomputes, from the wheels themselves,
the digests of ``local_sat.Z3_PINNED_ARTIFACTS`` that identify the installed solver.
"""

from __future__ import annotations

import argparse
import datetime
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tests"))

import law_ir_authority as authority  # noqa: E402
from law_ir_oracle import Oracle, door_law, generated  # noqa: E402

from l9_semantic_compiler.engine import local_sat  # noqa: E402
from l9_semantic_compiler.engine.canonical import digest, digest_bytes  # noqa: E402
from l9_semantic_compiler.engine.law_encoding import LawEncoder  # noqa: E402

SPECIMENS = ("l9_revision_001", "state_fence_001")
LAWS_PER_FAMILY = 60
TRANSCRIPT_LAWS_PER_FAMILY = 10
RLIMITS = (1, 100, 1_000, 3_000, 10_000, 30_000, 100_000, 300_000, 1_000_000)
HASH_SEEDS = ("0", "1", "random")


def _laws(per_family: int) -> list[dict]:
    schema = authority.law_ir_schema()
    return [
        door_law(),
        *generated(schema, per_family, closed=True),
        *generated(schema, per_family, closed=False, seed=1000),
        *(authority.foundation(f"positive/{n}.law_ir.yaml") for n in SPECIMENS),
    ]


def _solve(z3, document: dict, query: dict, rlimit: int = local_sat.DEFAULT_RLIMIT):
    encoded = LawEncoder(z3, document).encode(query)
    outcome = local_sat.check_satisfiable(
        z3, encoded.assertions, rlimit=rlimit, context=encoded.context
    )
    model = encoded.witness(outcome.model) if outcome.status == local_sat.SAT else None
    return outcome, model


def _operators(node, found: Counter) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("op"), str):
            found[node["op"]] += 1
        for child in node.values():
            _operators(child, found)
    elif isinstance(node, list):
        for child in node:
            _operators(child, found)


def _decisions_and_models(z3) -> tuple[dict, dict, dict]:
    """Every answer and every model against enumeration, plus the answers for the limit sweep."""
    answers: Counter = Counter()
    operators: Counter = Counter()
    wrong, unconfirmed, expected = [], [], {}
    for document in _laws(LAWS_PER_FAMILY):
        oracle = Oracle(document)
        _operators(document, operators)
        for query in document["queries"]:
            truth = "sat" if oracle.satisfiable(query) else "unsat"
            outcome, model = _solve(z3, document, query)
            answers[f"{query['kind']}:{truth}"] += 1
            subject = [document["law_ir_digest"], query["id"]]
            expected[document["law_ir_digest"], query["id"]] = truth
            if outcome.status != truth:
                wrong.append([*subject, outcome.status])
            elif model is not None and not oracle.witnesses(query, model):
                unconfirmed.append(subject)
    decided = {
        "method": "each query of each law compared with exhaustive enumeration",
        "laws": 2 * LAWS_PER_FAMILY + 1 + len(SPECIMENS),
        "queries_by_enumerated_answer": dict(sorted(answers.items())),
        "operator_occurrences": dict(sorted(operators.items())),
        "disagreements": wrong,
    }
    models = {
        "method": "each model replayed by the enumerator: bounds, assumptions, step, violation",
        "sat_answers": sum(n for k, n in answers.items() if k.endswith(":sat")),
        "models_not_confirmed": unconfirmed,
    }
    return decided, models, expected


def _limits(z3, expected: dict) -> dict:
    """Under every limit the answer is the enumerated one or unknown, never the other one."""
    documents = [door_law()] + [
        authority.foundation(f"positive/{n}.law_ir.yaml") for n in SPECIMENS
    ]
    sweep, wrong, reasons = {}, [], Counter()
    for rlimit in RLIMITS:
        seen: Counter = Counter()
        for document in documents:
            for query in document["queries"]:
                outcome, _ = _solve(z3, document, query, rlimit)
                truth = expected[document["law_ir_digest"], query["id"]]
                if outcome.status == local_sat.SOLVER_UNKNOWN:
                    seen["unknown"] += 1
                    reasons[outcome.reason_unknown] += 1
                elif outcome.status == truth:
                    seen["enumerated_answer"] += 1
                else:
                    wrong.append([document["law_ir_digest"], query["id"], rlimit])
        sweep[str(rlimit)] = dict(sorted(seen.items()))
    return {
        "method": "the hand-written law and both specimens under increasing rlimit",
        "answers_by_rlimit": sweep,
        "reason_unknown": dict(sorted(reasons.items())),
        "wrong_answers": wrong,
        "no_unknown_observed": not reasons,
    }


def _transcript(z3, *, reverse: bool) -> str:
    """Digest of every answer and model; *reverse* solves in the opposite order."""
    work = [(d, q) for d in _laws(TRANSCRIPT_LAWS_PER_FAMILY) for q in d["queries"]]
    entries = {}
    for document, query in reversed(work) if reverse else work:
        outcome, model = _solve(z3, document, query)
        entries[f"{document['law_ir_digest']}#{query['id']}"] = [outcome.status, model]
    return digest(entries)


def _determinism() -> dict:
    digests = {}
    for seed in HASH_SEEDS:
        for order in ("forward", "reverse"):
            child = subprocess.run(
                [sys.executable, __file__, "--transcript", order],
                env={**os.environ, "PYTHONHASHSEED": seed},
                capture_output=True,
                text=True,
                check=True,
            )
            digests[f"PYTHONHASHSEED={seed} {order}"] = child.stdout.strip()
    return {
        "method": "digest of all answers and models in fresh processes, two solving orders",
        "laws": 2 * TRANSCRIPT_LAWS_PER_FAMILY + 1 + len(SPECIMENS),
        "transcript_digests": digests,
        "distinct": len(set(digests.values())),
    }


def _wheel(wheel: Path) -> dict:
    """One locked wheel, and the digest of its package files the compiler records for it."""
    artifact = digest_bytes(wheel.read_bytes())
    with zipfile.ZipFile(wheel) as archive:
        files = {
            name: archive.read(name)
            for name in archive.namelist()
            if name.startswith("z3/") and not name.endswith("/")
        }
    contents = local_sat._contents(files)
    return {
        "file": wheel.name,
        "artifact_digest": artifact,
        "pinned_by_requirements_txt": artifact in local_sat.Z3_PINNED_ARTIFACTS,
        "package_files": len(files),
        "package_contents_digest": contents,
        "is_the_compiler_record": contents
        == local_sat.Z3_PINNED_ARTIFACTS.get(artifact),
    }


def _provider(wheels: list[Path]) -> dict:
    distribution = importlib.metadata.distribution(local_sat.Z3_DISTRIBUTION)
    return {
        "distribution": local_sat.Z3_DISTRIBUTION,
        "version": distribution.version,
        "compiler_pin": local_sat.Z3_PINNED_VERSION,
        "installed_artifact": local_sat.installed_artifact(),
        "wheels": [_wheel(w) for w in sorted(wheels)],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, nargs="+", default=[])
    parser.add_argument("--transcript", choices=("forward", "reverse"))
    args = parser.parse_args()
    z3 = local_sat.z3_module()
    if z3 is None:
        print("the pinned z3 distribution is not installed", file=sys.stderr)
        return 1
    if args.transcript:
        print(_transcript(z3, reverse=args.transcript == "reverse"))
        return 0
    decided, models, expected = _decisions_and_models(z3)
    limits = _limits(z3, expected)
    determinism = _determinism()
    provider = _provider(args.wheel)
    failed = bool(
        decided["disagreements"]
        or models["models_not_confirmed"]
        or limits["wrong_answers"]
        or limits["no_unknown_observed"]
        or determinism["distinct"] != 1
        or provider["installed_artifact"] is None
        or not all(w["is_the_compiler_record"] for w in provider["wheels"])
    )
    entry = authority.entry_of(authority.admitted_catalog())
    report = {
        "status": "runtime evidence for the owner; not an admission, a qualification or a receipt",
        "subject": {
            "binding_ref": entry["id"],
            "binding_entry_digest": digest(entry),
            "owner": "Quantum-L9/.github",
            "admitted_capability_status": {
                name: fact["status"]
                for name, fact in sorted(entry["required_capabilities"].items())
            },
        },
        "executed_at": datetime.datetime.now(datetime.UTC).isoformat(
            timespec="seconds"
        ),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "rlimit": local_sat.DEFAULT_RLIMIT,
            "random_seed": local_sat.RANDOM_SEED,
        },
        "provider": provider,
        "probes": {
            "decides_qf_lia_bounded": decided,
            "returns_model_on_sat": models,
            "reports_unknown_on_resource_limit": limits,
            "deterministic_for_identical_input_and_version": determinism,
        },
        "any_probe_failed": failed,
        "still_needed_from_the_owner": [
            "a vendor citation for each capability, recorded as l9.binding/provider/mongodb@1 "
            "records its facts",
            "a decision on whether this execution, or another, is the runtime qualification",
            "provider.version and the artifact digest in the binding entry",
        ],
        "not_shown_here": [
            "completeness of the solver on bounded laws larger than enumeration can cover",
            "any platform, interpreter or wheel other than the one recorded above",
        ],
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
