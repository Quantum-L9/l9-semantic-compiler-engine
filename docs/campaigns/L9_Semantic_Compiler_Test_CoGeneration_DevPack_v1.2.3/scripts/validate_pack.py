#!/usr/bin/env python3
"""Validate pack integrity and internal contracts. Does NOT validate compiler implementation."""

from __future__ import annotations
import hashlib
import json
from pathlib import Path

try:
    import yaml
except ImportError as exc:
    raise SystemExit(
        "PyYAML is required for YAML integrity checks; install from a trusted environment"
    ) from exc

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "MANIFEST.json"
UNKNOWN_KEYS = (
    "id",
    "statement",
    "owner",
    "status",
    "resolution_method",
    "resolution_evidence_ids",
)
CEILINGS = (
    "inspect",
    "local_write",
    "commit",
    "push",
    "pull_request",
    "merge",
    "publish_or_release",
    "deploy_or_migrate",
    "destructive_change",
    "external_message",
)


def reject(message: str) -> None:
    raise SystemExit(f"INVALID DEV PACK: {message}")


def load(rel: str):
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def check_manifest() -> tuple[int, set[str]]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("schema") != "devpack.content-manifest/v1":
        reject("wrong manifest schema")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        reject("files missing")
    declared: set[str] = set()
    for rec in files:
        path = rec.get("path")
        if (
            not isinstance(path, str)
            or path.startswith("/")
            or ".." in Path(path).parts
        ):
            reject(f"invalid path {path!r}")
        if path in declared:
            reject(f"duplicate path {path}")
        declared.add(path)
        p = ROOT / path
        if not p.is_file() or p.is_symlink():
            reject(f"missing or nonregular {path}")
        raw = p.read_bytes()
        if len(raw) != rec.get("bytes"):
            reject(f"size mismatch: {path}")
        if hashlib.sha256(raw).hexdigest() != rec.get("sha256"):
            reject(f"hash mismatch: {path}")
    actual = {
        p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()
    } - {"MANIFEST.json"}
    if actual != declared:
        reject(
            f"file set differs: extra={sorted(actual - declared)}, missing={sorted(declared - actual)}"
        )
    return len(files), declared


def check_source_input() -> str:
    src = ROOT / "source-inputs/l9-content-to-record.semantic-spec.yaml"
    expected = "6f77548f2a983899dbecbfdd9ae6e9f1187fe875dfb2fb9715a773b3103abbf4"
    if hashlib.sha256(src.read_bytes()).hexdigest() != expected:
        reject("original source input is not byte-exact")
    spec = yaml.safe_load(src.read_text(encoding="utf-8"))
    if (
        spec.get("schema") != "l9.node-semantic-spec/v1"
        or "pending_source_correction" not in spec
    ):
        reject("source-proposal provenance missing")
    return expected


def check_requirement_candidate() -> None:
    inv = load("contracts/SC-TEST-BUNDLE-001.invariant-candidate.yaml")
    if (
        inv.get("admission_status") != "not_admitted"
        or inv.get("namespace") != "compiler_local"
    ):
        reject("requirement candidate claims admission or a foreign namespace")
    ids = [c.get("id") for c in inv.get("clauses", [])]
    if ids != ["HC-BIRTH-CLOSURE-COMPLETE", "HC-BIRTH-EVIDENCE-STATE"]:
        reject("requirement candidate must carry the two split clauses")
    if "SC-" in "".join(ids):
        reject("clause ids must not borrow the global SC namespace")
    if "No independent runtime receipt" not in inv["clauses"][0]["statement"]:
        reject("structural birth requirement has a circular runtime dependency")
    if "post-run receipt" not in inv["clauses"][1]["statement"]:
        reject("independent evidence state missing")


def check_acceptance() -> tuple[int, list]:
    cases = load("acceptance/ACCEPTANCE_CASES.yaml")
    rows = cases.get("cases", [])
    ids = [x.get("id") for x in rows]
    if (
        len(rows) < 65
        or len(ids) != len(set(ids))
        or any(x.get("status") != "not_run" for x in rows)
    ):
        reject("acceptance matrix truncated, duplicated or misrepresented as executed")
    for x in rows:
        if any(
            not x.get(key)
            for key in ("expected_good", "bad_mutation", "expected_falsification")
        ):
            reject(f"incomplete acceptance pair {x.get('id')}")
    if not all(f"D-00{i}" in ids for i in range(1, 9)):
        reject("displacement acceptance cases D-001..D-008 missing")
    probes = load("acceptance/MUTATION_PROBES.yaml").get("probes", [])
    if len(probes) < 15 or len({p["id"] for p in probes}) != len(probes):
        reject("mutation probes truncated or duplicated")
    if not any(p["id"] == "MX-21" for p in probes):
        reject("birth-gate defaulting probe missing")
    for p in probes:
        if any(
            not p.get(k)
            for k in ("id", "class", "mutation", "expected", "guardrail", "state")
        ):
            reject(f"mutation probe {p.get('id')} missing canonical shape")
    if {p["id"] for p in probes}.intersection({"MX-23", "MX-24"}) != {"MX-23", "MX-24"}:
        reject("phase dependency / source authority negative probes missing")
    return len(rows), probes


def check_lanes() -> int:
    lanes = load("program/WORKSTREAMS.yaml")
    lane_map = {lane["id"]: lane for lane in lanes["lanes"]}
    if len(lane_map) != len(lanes["lanes"]) or any(
        d not in lane_map for lane in lane_map.values() for d in lane["depends_on"]
    ):
        reject("unresolved lane dependency")

    def visit(x, visiting, visited):
        if x in visiting:
            reject("cycle in implementation lanes")
        if x not in visited:
            visiting.add(x)
            for d in lane_map[x]["depends_on"]:
                visit(d, visiting, visited)
            visiting.remove(x)
            visited.add(x)

    visited: set[str] = set()
    for x in lane_map:
        visit(x, set(), visited)
    if lanes.get("writable_repos") != [
        "https://github.com/Quantum-L9/l9-semantic-compiler-engine"
    ]:
        reject("unexpected writable repository")
    if lanes.get("measurement_subject", {}).get("mutability") != "read_only":
        reject("measurement subject must be read-only")
    return len(lanes["lanes"])


def check_operators() -> int:
    operators = load("contracts/DERIVATION_MATRIX.yaml")["operators"]
    if len(operators) < 10 or len({v["id"] for v in operators}) != len(operators):
        reject("operator matrix missing or duplicate")
    return len(operators)


def check_metric() -> None:
    metric = load("contracts/DISPLACEMENT_METRIC.yaml")
    ids = [m.get("id") for m in metric.get("metrics", [])]
    if ids != ["D1", "D2", "D3"]:
        reject("displacement metric must define D1, D2 and D3 in order")
    d3 = metric["metrics"][2]
    if d3.get("hard_gate") is None or "greater than zero" not in str(
        d3.get("hard_gate")
    ):
        reject("D3 must carry a greater-than-zero hard gate")
    if metric.get("subject", {}).get("read_only") is not True:
        reject("metric subject must be read-only")
    if metric.get("baseline_at_pin", {}).get("laws_with_assertion") != 22:
        reject("baseline assertion count must be the measured 22")


def check_unknowns() -> tuple[int, list]:
    register = load("UNKNOWNS.yaml")
    entries = register.get("unknowns", [])
    if not entries:
        reject("unknown register empty")
    ids = [u.get("id") for u in entries]
    if len(ids) != len(set(ids)):
        reject("duplicate unknown id")
    for u in entries:
        missing = [k for k in UNKNOWN_KEYS if k not in u]
        if missing:
            reject(f"unknown {u.get('id')} missing {missing}")
        if u["status"] not in {"open", "resolved", "deferred"}:
            reject(f"unknown {u.get('id')} has an invalid status")
        if not isinstance(u["resolution_evidence_ids"], list):
            reject(f"unknown {u.get('id')} resolution_evidence_ids must be a list")
        if not u.get("why_open"):
            reject(f"unknown {u.get('id')} must state why it remains open")
    expected_states = {"resolved": 4, "open": 4, "deferred": 4}
    observed_states = {
        state: sum(u["status"] == state for u in entries) for state in expected_states
    }
    if observed_states != expected_states:
        reject(f"unexpected unknown resolution partition {observed_states}")
    if any(u.get("blocking_task_ids") for u in entries):
        reject("v1.2 contains an unresolved pre-execution operator gate")
    campaign = load("campaign/CAMPAIGN_SOURCE.yaml")
    native_status = {"open", "resolved", "accepted_risk", "superseded"}
    if any(u.get("status") not in native_status for u in campaign.get("unknowns", [])):
        reject("native Program Execution unknown status enum violated")
    campaign_ids = {u.get("id") for u in campaign.get("unknowns", [])}
    if not campaign_ids:
        reject("campaign source declares no unknowns")
    if not campaign_ids <= set(ids):
        reject(
            f"campaign unknowns absent from register: {sorted(campaign_ids - set(ids))}"
        )
    if len(campaign_ids) != len(campaign.get("unknowns", [])):
        reject("duplicate unknown id in campaign source")
    return len(entries), sorted(campaign_ids)


def check_campaign() -> dict:
    src = load("campaign/CAMPAIGN_SOURCE.yaml")
    if (
        src.get("schema") != "l9.program-execution.campaign-source.v2"
        or str(src.get("schema_version")) != "2.0.0"
    ):
        reject("campaign source is not campaign-source.v2 at 2.0.0")
    targets = src.get("targets", [])
    if (
        len(targets) != 1
        or targets[0].get("repository_id") != "Quantum-L9/l9-semantic-compiler-engine"
    ):
        reject("campaign must declare exactly one target: the compiler")
    if (
        targets[0].get("expected_revision")
        != "bfdb6bb66300a75942c949f18096d7b426cc063a"
    ):
        reject("target revision is not the reviewed pin")
    tasks = src.get("tasks", [])
    if len(tasks) < 12:
        reject("campaign declares fewer tasks than the plan")
    seen: set[str] = set()
    for t in tasks:
        tid = t.get("id")
        if tid in seen:
            reject(f"duplicate task {tid}")
        seen.add(tid)
        if not t.get("paths"):
            reject(f"task {tid} declares no writable path")
        if not t.get("objective"):
            reject(f"task {tid} has no objective")
        validations = t.get("validation") or []
        if not validations:
            reject(f"task {tid} has no validation")
        for v in validations:
            if (
                v.get("method") != "command"
                or not v.get("command_or_inspection")
                or not v.get("expected_result")
            ):
                reject(
                    f"task {tid} validation is not a single admissible command with an expected result"
                )
            cmd = v["command_or_inspection"]
            if any(tok in cmd for tok in ("&&", "||", ";", "|")):
                reject(f"task {tid} validation command is composed, not single: {cmd}")
        ceiling = t.get("authorization_ceiling", {})
        missing = [k for k in CEILINGS if k not in ceiling]
        if missing:
            reject(f"task {tid} ceiling missing {missing}")
        if (
            ceiling.get("merge")
            or ceiling.get("publish_or_release")
            or ceiling.get("deploy_or_migrate")
        ):
            reject(f"task {tid} requests a denied ceiling")
        if ceiling.get("pull_request") or ceiling.get("push"):
            reject(f"native PE worker cannot push or open a PR: {tid}")
    w0 = next((w for w in src.get("waves", []) if w.get("id") == "W0"), {})
    if w0.get("task_ids") != ["TASK-001", "TASK-003", "TASK-002"]:
        reject("runtime wrapper must precede mutant declaration in W0")
    taskmap = {t["id"]: t for t in tasks}
    if "src/l9_semantic_compiler/passes/birth_ready.py" in taskmap["TASK-010"].get(
        "paths", []
    ):
        reject("independent runtime receipt is not a pre-build birth_ready input")
    if "tests/test_*.py" not in src["program"]["scope"]["include"]:
        reject("feature regressions lack writable non-specimen tests")
    if (
        "resolve fixture ref by fallback"
        in taskmap["TASK-012"].get("objective", "").lower()
    ):
        reject("forbidden path fallback in coordinate resolution")
    if taskmap["TASK-014"]["validation"][0].get("environment") != "repo_local":
        reject("PR handoff is a local PE task; external publish is coordinator-owned")
    if taskmap["TASK-014"]["authorization_ceiling"].get("pull_request"):
        reject("PE task must not claim PR authority")
    if (
        taskmap["TASK-010"]["validation"][0]["command_or_inspection"]
        != "python -m pytest -q tests/test_conformance_receipt.py"
    ):
        reject("missing post-run receipt contract verification")
    graph = {t["id"]: set() for t in tasks}
    for edge in src.get("dependency_edges", []):
        if edge.get("from") not in graph or edge.get("to") not in graph:
            reject("task DAG edge references an undefined task")
        graph[edge["to"]].add(edge["from"])

    def visit(node, visiting, done):
        if node in visiting:
            reject("cycle in campaign task dependency edges")
        if node not in done:
            visiting.add(node)
            for p in graph[node]:
                visit(p, visiting, done)
            visiting.remove(node)
            done.add(node)

    done = set()
    for node in graph:
        visit(node, set(), done)
    if graph["TASK-003"] != {"TASK-001"} or "TASK-003" not in graph["TASK-002"]:
        reject("new source extraction is not sequenced before mutant selection")
    if "TASK-008" not in graph["TASK-010"]:
        reject("post-run receipt verification must follow runtime evidence")
    gates = {g.get("id") for g in src.get("gates", [])}
    for t in tasks:
        unknown = [g for g in t.get("completion_gate_ids", []) if g not in gates]
        if unknown:
            reject(f"task {t['id']} references undefined gates {unknown}")
    waves = src.get("waves", [])
    if len(waves) != 6:
        reject("campaign must declare six waves W0..W5")
    wave_ids = {w.get("id") for w in waves}
    for t in tasks:
        if t.get("wave_id") not in wave_ids:
            reject(f"task {t['id']} references an undefined wave")
    for w in waves:
        for p in w.get("predecessor_wave_ids", []):
            if p not in wave_ids:
                reject(f"wave {w['id']} references an undefined predecessor")
    if not any(
        "candidate_authority_rehearsal" in json.dumps(v)
        for v in src.get("evidence_requirements", [])
    ):
        if "candidate_authority_rehearsal" not in json.dumps(src.get("unknowns", [])):
            reject("campaign source never states the authority ceiling")
    return src


def check_execution_envelope(tasks: list) -> None:
    text = (ROOT / "16_EXECUTION_ENVELOPE.md").read_text(encoding="utf-8")
    missing = [
        t["id"]
        for t in tasks
        if t["id"] not in text and t["id"].replace("TASK-", "TASK-0") not in text
    ]
    if missing:
        reject(f"execution envelope does not mention tasks {missing}")
    for token in (
        "AP-1",
        "make setup",
        "make test",
        "make pr",
        "candidate_authority_rehearsal",
    ):
        if token not in text:
            reject(f"execution envelope missing {token}")
    if "merge | **denied**" not in text:
        reject("execution envelope must deny merge explicitly")


def check_docs() -> None:
    for rel in (
        "00_INTENT_AND_ACCEPTANCE.md",
        "12_WORKSTREAMS.md",
        "14_DEFINITION_OF_DONE.md",
        "UNKNOWNS.yaml",
    ):
        if not (ROOT / rel).is_file():
            reject(f"missing {rel}")
    intent = (ROOT / "00_INTENT_AND_ACCEPTANCE.md").read_text(encoding="utf-8")
    for token in (
        "D1",
        "D2",
        "D3",
        "handwritten_tests_required",
        "compiler cannot be its own subject",
    ):
        if token not in intent:
            reject(f"intent document missing {token}")


def main() -> None:
    count, _ = check_manifest()
    expected = check_source_input()
    check_requirement_candidate()
    rows, probes = check_acceptance()
    lanes = check_lanes()
    operators = check_operators()
    check_metric()
    unknown_count, campaign_unknowns = check_unknowns()
    src = check_campaign()
    check_execution_envelope(src["tasks"])
    check_docs()
    for f in ROOT.rglob("*.json"):
        json.loads(f.read_text(encoding="utf-8"))
    blocking = sum(
        1 for u in load("UNKNOWNS.yaml")["unknowns"] if u.get("blocking_task_ids")
    )
    print(
        f"PASS | {count} files, {rows} acceptance cases, {len(probes)} mutation probes, "
        f"{operators} derivation operators, {lanes} lanes, {len(src['tasks'])} tasks, "
        f"{unknown_count} unknowns ({blocking} blocking)"
    )
    print(
        f"Campaign: {src['metadata']['campaign_id']} v{src['metadata']['version']} | target {src['targets'][0]['repository_id']}@{src['targets'][0]['expected_revision'][:7]}"
    )
    print(f"Unknowns referenced by campaign: {', '.join(campaign_unknowns)}")
    print(f"Input SHA-256: {expected}")
    print(
        "Scope: development-pack integrity ONLY; no compiler change, PR or conformance run is claimed"
    )


if __name__ == "__main__":
    main()
