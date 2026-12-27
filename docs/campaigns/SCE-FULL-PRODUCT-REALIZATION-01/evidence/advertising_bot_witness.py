"""How much of Advertising-Bot does the compiler realize? A reproducible witness on scratch copies.

    python advertising_bot_witness.py --spec <git dir with l9-wip@7065a57a> \
        --authority <Quantum-L9/.github git dir> --work <empty directory> \
        --conformance-run <l9-conformance-run of l9-conformance@f8410be7> > advertising_bot_witness.json

It writes only below ``--work``. It reads the specification from Git objects at one commit, opens no
account and calls no network. Exit 0 when every expectation below held.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import venv
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from advertising_bot_contracts import CONTRACTS, request_structure

from l9_semantic_compiler import __version__
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes import behavior_contract as bc
from l9_semantic_compiler.passes.enforcing_json_schema import (
    lower_structural_requirements,
    require_enforcing_binding,
)
from l9_semantic_compiler.passes.structural_requirements import (
    document_violations,
    require_implemented_grammar,
    structural_requirements_digest,
)

SPEC_COMMIT = "7065a57ab6fdff1af98dc63997b120b5cc462ab1"
PINNED = "218057b03a76f7af51cf51f5cc647831b1de772e"
SIGNED = "de87d88b757b2f991f5be3a13952cdd7cea77b8c"
GATE = "l9.semantic-compiler.gate/behavior-contract-pending-foundation-admission@1"
BINDING = "l9.binding/python-dependency-package@2"
JUDGE = "f8410be74a"
SURFACE = "advance_effect"
STAND_IN = "def {0}(request):\n    raise NotImplementedError\n"
# The product's own seam to a caller that passes and reads one mapping (local-call/v2). No decision is here.
SEAM = """

def advance_effect(request):
    from advertising_bot import advance_effect as generated

    return generated(request=request).value
"""


def show(store: Path, commit: str, path: str) -> bytes:
    command = ["git", "-C", str(store), "show", f"{commit}:{path}"]
    return subprocess.run(command, check=True, capture_output=True).stdout


def sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class Witness:
    def __init__(self, spec: Path, authority: Path, work: Path) -> None:
        self.spec, self.authority, self.work = spec, authority, work
        tree = work / "spec"
        command = ["git", "-C", str(spec), "archive", SPEC_COMMIT, "Advertising-Bot"]
        packed = subprocess.run(command, check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
            archive.extractall(tree, filter="data")
        self.root = tree / "Advertising-Bot"
        self.product = self.root / "spec/product"
        contracts = sorted((self.product / "contracts").glob("*.yaml"))
        self.files: dict[str, Any] = {
            p.stem: yaml.safe_load(p.read_text()) for p in contracts
        }
        self.digests = {p.stem: digest(self.files[p.stem]) for p in contracts}
        self.files["_revision"] = SPEC_COMMIT
        cases = yaml.safe_load(
            (self.product / "conformance/fixture-cases.yaml").read_text()
        )
        self.cases = cases["fixture_cases"]
        self.schema = yaml.safe_load(self.foundation("behavior_contract.schema.yaml"))
        self.failed: list[str] = []

    def foundation(self, name: str) -> bytes:
        return show(self.authority, SIGNED, f"semantics/{name}")

    def expect(self, name: str, held: Any) -> Any:
        if not held:
            self.failed.append(name)
        return held

    # ── building ─────────────────────────────────────────────────────────────

    def source(self, name: str) -> Path:
        """A scratch product: the specification and the empty stand-ins its README names."""
        root = self.work / name
        shutil.copytree(self.product, root)
        package = root / "src/advertising_bot"
        package.mkdir(parents=True)
        api = "\n\n".join(STAND_IN.format(s) for s in CONTRACTS)
        (package / "api.py").write_text(api)
        (package / "decisions.py").write_text("class Decisions:\n    pass\n")
        return root

    def cli(self, root: Path, *argv: str) -> tuple[int, dict[str, Any]]:
        command = [sys.executable, "-m", "l9_semantic_compiler", *argv]
        done = subprocess.run(command, cwd=root, capture_output=True, text=True)
        return done.returncode, yaml.safe_load(done.stdout) if done.stdout else {
            "stderr": done.stderr[-2000:]
        }

    def prepare(self, root: Path) -> None:
        """Lock the scratch product to the admitted authority and commit it."""
        store = str(self.authority)
        documents = [
            "--topology=product-topology.yaml",
            "--repository-spec=repository-spec.yaml",
            "--workflow-spec=workflow-spec.yaml",
        ]
        revision = f"--authority-revision={PINNED}"
        lock = ["--authority-root", store, revision, "--output=semantics.lock.yaml"]
        code, report = self.cli(root, "product-lock", *documents, *lock)
        assert code == 0, report
        git = ["git", "-c", "user.name=w", "-c", "user.email=w@invalid"]
        for step in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "source"]):
            subprocess.run([*git, *step], cwd=root, check=True, capture_output=True)

    def build(self, root: Path, out: str, *extra: str) -> tuple[int, dict[str, Any]]:
        self.prepare(root)
        where = ["--source-root=.", "--authority-root", str(self.authority)]
        target = f"--output-dir={self.work / out}"
        return self.cli(root, "package-build", *where, target, *extra)

    def baseline(self) -> dict[str, Any]:
        """The recorded structural compilation, built again from its exact coordinates."""
        code, _ = self.build(self.source("baseline"), "baseline-out")
        recorded = self.root / "compiled"
        same, differing = [], []
        for part in ("product", "implementation", "package"):
            for path in sorted((recorded / part).rglob("*")):
                if path.is_file() and path.name != "README.md":
                    name = str(path.relative_to(recorded))
                    built = self.work / "baseline-out" / name
                    equal = built.is_file() and built.read_bytes() == path.read_bytes()
                    (same if equal else differing).append(name)
        lock = (recorded / "semantics.lock.yaml").read_bytes()
        equal = (self.work / "baseline/semantics.lock.yaml").read_bytes() == lock
        (same if equal else differing).append("semantics.lock.yaml")
        self.expect("baseline_is_reproduced", code == 0 and not differing)
        return {"exit": code, "byte_identical": len(same), "differing": differing}

    # ── advance_effect ───────────────────────────────────────────────────────

    def declare(self, root: Path, document: dict[str, Any]) -> None:
        """Name *document* from the topology, as a product that owns it would."""
        ref = document["contract"]["ref"]
        path = root / "contracts/behavior/advance-effect.yaml"
        path.parent.mkdir()
        raw = yaml.safe_dump(document, sort_keys=False, width=120).encode()
        path.write_bytes(raw)
        topology_path = root / "product-topology.yaml"
        topology = yaml.safe_load(topology_path.read_text())
        topology["contracts"]["behavior"] = [{"ref": ref, "digest": sha256(raw)}]
        for surface in topology["interfaces"]["public_programmatic_surfaces"]:
            if surface["id"] == SURFACE:
                surface["behavior_contract_ref"] = ref
        topology["build"]["target_binding_refs"] = [BINDING]
        text = yaml.safe_dump(topology, sort_keys=False).encode()
        topology_path.write_bytes(text)
        repository_path = root / "repository-spec.yaml"
        repository = yaml.safe_load(repository_path.read_text())
        repository["product_binding"]["topology"]["digest"] = sha256(text)
        repository["source_surfaces"]["authoritative"]["domain"].append(
            {
                "path": "contracts/behavior/advance-effect.yaml",
                "semantic_role": "behavior_contract",
                "coordinate": ref,
            }
        )
        repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))
        api = root / "src/advertising_bot/api.py"
        api.write_text(api.read_text().replace(STAND_IN.format(SURFACE), "") + SEAM)

    def gate(self) -> list[str]:
        return [
            f"--pending-admission-gate={GATE}",
            f"--candidate-authority-root={self.authority}",
            f"--candidate-authority-revision={SIGNED}",
        ]

    def generated(self, name: str, document: dict[str, Any]) -> tuple[int, dict, Path]:
        root = self.source(name)
        self.declare(root, document)
        code, report = self.build(root, f"{name}-out", *self.gate())
        return code, report, self.work / f"{name}-out/package"

    def install(self, name: str, package: Path) -> Path:
        """The emitted tree completed with the product's own files, as a wheel in a fresh environment."""
        tree = self.work / f"{name}-tree"
        shutil.copytree(self.work / name / "src", tree / "src")
        shutil.copytree(package, tree, dirs_exist_ok=True)
        home = self.work / f"{name}-venv"
        venv.create(home, with_pip=True)
        python = home / "bin/python"
        command = [python, "-m", "pip", "install", "-q", str(tree)]
        subprocess.run(command, check=True, capture_output=True)
        return python

    def run_cases(self, python: Path) -> dict[str, Any]:
        """Every recorded call of the surface, made by the installed package from another directory."""
        script = (
            "import json, sys\n"
            "from advertising_bot import advance_effect as run\n"
            "print(json.dumps([run(request=r).value for r in json.load(sys.stdin)]))\n"
        )
        steps = [
            (case, step)
            for case in self.cases
            for step in case["when"]["steps"]
            if step["operation"] == SURFACE
        ]
        sound = next(
            step["request"]
            for case, step in steps
            for claim in case["expect"]["assertions"]
            if claim["target"]["ref"] == step["id"]
            and claim.get("operand") == "advanced"
        )
        probes = [
            {**sound, **change}
            for change in (
                {"operation_id": "a b"},
                {"operation_id": ""},
                {"unknown": 1},
                {"reserved_minor": True},
                {"reserved_minor": -1},
            )
        ]
        done = subprocess.run(
            [python, "-I", "-c", script],
            input=json.dumps([s["request"] for _, s in steps] + probes),
            cwd=self.work,
            capture_output=True,
            text=True,
            check=True,
        )
        values = json.loads(done.stdout)
        passed, wrong = 0, []
        for (case, step), value in zip(steps, values):
            for claim in case["expect"]["assertions"]:
                target = claim["target"]
                if target["ref"] != step["id"]:
                    continue
                found = value.get(target["path"])
                absent = claim["predicate"] == "is_absent"
                if found is None if absent else found == claim["operand"]:
                    passed += 1
                else:
                    wrong.append(f"{case['id']}/{step['id']}.{target['path']}")
        names = ("a_space_in_a_reference", "an_empty_reference", "an_unknown_field")
        names += ("a_flag_for_a_number", "an_amount_below_its_minimum")
        outcomes = [v.get("reason", v["outcome"]) for v in values[len(steps) :]]
        return {
            "calls": len(steps),
            "assertions_passed": passed,
            "assertions_failed": wrong,
            "malformed_requests": dict(zip(names, outcomes)),
        }

    def advance_effect(self) -> dict[str, Any]:
        document = CONTRACTS[SURFACE](self.files, SPEC_COMMIT)
        violations = bc.behavior_contract_violations(document, self.schema)
        self.expect("advance_effect_is_well_formed", not violations)
        code, report, package = self.generated("generated", document)
        self.expect("advance_effect_is_generated", code == 0)
        if code:
            return {"exit": code, "report": report}
        again, _, second = self.generated("again", document)
        files = sorted(p.relative_to(package) for p in package.rglob("*.py"))
        same = again == 0 and all(
            (package / f).read_bytes() == (second / f).read_bytes() for f in files
        )
        self.expect("two_builds_are_identical", same)
        python = self.install("generated", package)
        result = self.run_cases(python)
        self.expect("every_recorded_call_holds", not result["assertions_failed"])
        manifest = yaml.safe_load(
            (package / "evidence/artifact-manifest.yaml").read_text()
        )
        module = next(f for f in files if "behavior" in str(f) and SURFACE in f.stem)
        return {
            "contract": {
                "steps": len(document["steps"]),
                "semantic_digest": bc.behavior_contract_digest(document),
            },
            "generated_surfaces": report["generated_behavior"],
            "generated_module": {
                "path": str(module),
                "lines": len((package / module).read_text().splitlines()),
                "sha256": sha256((package / module).read_bytes()),
            },
            "status": report["status"],
            "pending_admission": manifest["pending_admission"]["admitted"] is False,
            "two_builds_identical": same,
            "installed_package": result,
            "residual_obligations": report["residual_obligations"]["by_kind"],
        }

    def falsified(self) -> dict[str, Any]:
        """A valid contract that decides one row wrongly must fail a recorded case, for every row."""
        sys.path.insert(0, str(self.work))
        from l9_semantic_compiler.passes import python_behavior as lowering

        def judge(files: dict[str, Any]) -> bool:
            document = CONTRACTS[SURFACE](files, SPEC_COMMIT)
            assert not bc.behavior_contract_violations(document, self.schema)
            payload = lowering.lower_python_behavior(
                document,
                function=SURFACE,
                product_ref="scratch",
                contract_ref=document["contract"]["ref"],
                contract_digest=bc.behavior_contract_digest(document),
            )
            name = f"wrong_{len(sys.modules)}"
            path = self.work / f"{name}.py"
            path.write_bytes(lowering.render_python_behavior(payload))
            run = getattr(__import__(name), SURFACE)
            for case in self.cases:
                for step in case["when"]["steps"]:
                    if step["operation"] != SURFACE:
                        continue
                    value = run(request=step["request"]).value
                    for claim in case["expect"]["assertions"]:
                        if claim["target"]["ref"] == step["id"]:
                            found = value.get(claim["target"]["path"])
                            if found != claim.get("operand"):
                                return False
            return True

        rows = self.files["EffectTransitions"]["transitions"]
        states = self.files["AdvanceEffectRequest"]["fields"]["state"]["values"]
        unnoticed = []
        for index, row in enumerate(rows):
            other = states[(states.index(row["to"]) + 1) % len(states)]
            for change in (None, {**row, "to": other}):
                changed = [*rows[:index], *([change] if change else [])]
                table = {
                    **self.files["EffectTransitions"],
                    "transitions": [*changed, *rows[index + 1 :]],
                }
                if judge({**self.files, "EffectTransitions": table}):
                    unnoticed.append(f"{row['state']}.{row['event']}")
        self.expect("every_wrong_row_is_noticed", not unnoticed)
        return {"wrong_contracts": 2 * len(rows), "unnoticed": unnoticed}

    # ── the conformance owner's verdict ──────────────────────────────────────

    def judged(self, runner: Path) -> dict[str, Any]:
        """The product's own cases, run by l9-conformance on the compiled closure; no verdict is ours."""
        rows = self.files["EffectTransitions"]["transitions"]
        states = self.files["AdvanceEffectRequest"]["fields"]["state"]["values"]
        other = states[(states.index(rows[0]["to"]) + 1) % len(states)]
        wrong = {
            **self.files["EffectTransitions"],
            "transitions": [{**rows[0], "to": other}, *rows[1:]],
        }
        generated = {
            case["id"]
            for case in self.cases
            if {s["operation"] for s in case["when"]["steps"]} == {SURFACE}
        }
        found: dict[str, Any] = {"runner": f"Quantum-L9/l9-conformance@{JUDGE}"}
        for name, files in (
            ("generated", self.files),
            ("wrong_row", {**self.files, "EffectTransitions": wrong}),
        ):
            root = self.source(f"judge-{name}")
            self.declare(root, CONTRACTS[SURFACE](files, SPEC_COMMIT))
            receipt = self.receipt(root, runner)
            cases = {
                c["case_id"]: c["verdict"]
                for o in receipt["obligations"]
                for c in o["cases"]
            }
            passed = {case for case, verdict in cases.items() if verdict == "pass"}
            found[name] = {
                "overall_verdict": receipt["overall_verdict"],
                "cases": dict(sorted(Counter(cases.values()).items())),
                "failed_cases": sorted(c for c, v in cases.items() if v == "fail"),
                "laws": len(receipt["obligations"]),
                "laws_passed": sorted(
                    law["law_ref"]
                    for o in receipt["obligations"]
                    if o["verdict"] == "pass"
                    for law in o["governing_laws"]
                ),
            }
            # A case that calls a surface without behavior is never a pass.
            self.expect(f"{name}_passes_nothing_ungenerated", passed <= generated)
            if name == "generated":
                self.expect("the_judge_passes_what_is_generated", passed == generated)
        self.expect("the_judge_fails_a_wrong_row", found["wrong_row"]["failed_cases"])
        return found

    def receipt(self, root: Path, runner: Path) -> dict[str, Any]:
        self.prepare(root)
        head = ["git", "-C", str(root), "rev-parse", "HEAD"]
        commit = subprocess.run(head, check=True, capture_output=True, text=True)
        out, work = (self.work / f"{root.name}-{part}" for part in ("out", "run"))
        code, report = self.cli(
            root,
            "birth-closure",
            "--source-root=.",
            f"--authority-root={self.authority}",
            f"--source-revision={commit.stdout.strip()}",
            f"--target-binding={BINDING}",
            f"--output-dir={out}",
            *self.gate(),
        )
        assert code == 0, report
        tool = Path(__file__).resolve().parents[4] / "tools/runner_workdir.py"
        assemble = [sys.executable, str(tool), str(out), str(root), str(work)]
        subprocess.run(assemble, check=True, capture_output=True)
        subprocess.run([str(runner)], cwd=work, capture_output=True, check=False)
        return json.loads((work / "receipt.json").read_text())["observation_or_outcome"]

    # ── the other surfaces ───────────────────────────────────────────────────

    def others(self) -> dict[str, Any]:
        """What each other decision needs that the grammar leaves out, and that nothing is generated for it."""
        calls = Counter(
            s["operation"] for case in self.cases for s in case["when"]["steps"]
        )
        found = {}
        for surface, derive in CONTRACTS.items():
            if surface == SURFACE:
                continue
            document = derive(self.files, SPEC_COMMIT)
            violations = bc.behavior_contract_violations(document, self.schema)
            self.expect(f"{surface}_states_what_it_can", not violations)
            refused = not bc.content_supports_generable(document)
            self.expect(f"{surface}_generates_nothing", refused)
            missing = document["unresolved"]
            limits = Counter(
                limit
                for entry in missing
                for limit in re.search(r"\[(.*?)\]", entry["reason"])[1].split(", ")
            )
            found[surface] = {
                "recorded_calls": calls[surface],
                "violations": [v.record() for v in violations][:5],
                "stated_guards": sum("guard" in step for step in document["steps"]),
                "unresolved": [entry["obligation"] for entry in missing],
                "needs": dict(sorted(limits.items())),
                "generable": not refused,
            }
        return found

    def refusal_through_the_compiler(self) -> dict[str, Any]:
        """The same through the command: an incomplete contract leaves its surface unresolved."""
        document = CONTRACTS[SURFACE](self.files, SPEC_COMMIT)
        entry = {"obligation": "x", "reason": "y", "owner": "Quantum-L9/.github"}
        document["unresolved"] = [entry]
        code, report, _ = self.generated("incomplete", document)
        named = [u["obligation_ref"] for u in report.get("unresolved") or []]
        self.expect("an_incomplete_contract_is_refused", code != 0 and SURFACE in named)
        return {"exit": code, "status": report.get("status"), "unresolved": named}

    # ── request structure ────────────────────────────────────────────────────

    def structures(self) -> dict[str, Any]:
        from jsonschema import Draft202012Validator

        grammar = yaml.safe_load(
            self.foundation("structural_requirements_ir.schema.yaml")
        )
        require_implemented_grammar(grammar)
        catalog = yaml.safe_load(self.foundation("binding_catalog.yaml"))["bindings"]
        (binding,) = [
            b for b in catalog if b["id"] == "l9.binding/json-schema-2020-12@2"
        ]
        require_enforcing_binding(binding)
        malformed: Counter[str] = Counter()
        found: dict[str, Any] = {}
        for surface in CONTRACTS:
            name = "".join(p.title() for p in surface.split("_")) + "Request"
            record: dict[str, Any] = {}
            for label, proposed in (("as_written", False), ("reference_class", True)):
                document = request_structure(
                    name, self.files, self.digests, proposed=proposed
                )
                document["structural_requirements_digest"] = (
                    structural_requirements_digest(document)
                )
                violations = document_violations(document, grammar)
                self.expect(f"{name}_{label}_is_well_formed", not violations)
                try:
                    schema = lower_structural_requirements(document, binding)
                except SemanticCompilerError as exc:
                    record[label] = {
                        "schema": "refused",
                        "typed_failure": exc.typed_ref,
                        "unresolved": {
                            e["id"]: e["reason"] for e in document["unresolved"]
                        },
                    }
                    continue
                judge = Draft202012Validator(schema)
                requests = [
                    (case, step)
                    for case in self.cases
                    for step in case["when"]["steps"]
                    if step["operation"] == surface
                ]
                agreed = 0
                for case, step in requests:
                    refused = any(
                        c["target"]["ref"] == step["id"]
                        and c.get("operand") == "request_malformed"
                        for c in case["expect"]["assertions"]
                    )
                    malformed[surface] += refused
                    agreed += judge.is_valid(step["request"]) is not refused
                sample = next(
                    s["request"] for _, s in requests if judge.is_valid(s["request"])
                )
                probes = {
                    "a_space_in_a_reference": {**sample, "operation_id": "a b"},
                    "an_empty_reference": {**sample, "operation_id": ""},
                    "an_unknown_field": {**sample, "unknown": 1},
                }
                record[label] = {
                    "schema": "compiled",
                    "digest": digest(schema),
                    "recorded_requests": len(requests),
                    "agrees_with_the_cases": agreed,
                    "malformed_among_them": malformed[surface],
                    "refuses": {k: not judge.is_valid(v) for k, v in probes.items()},
                }
                self.expect(f"{name}_schema_agrees", agreed == len(requests))
            found[name] = record
        return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("--spec", "--authority", "--work"):
        parser.add_argument(name, type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--conformance-run", type=Path, required=True)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    witness = Witness(args.spec, args.authority, args.work)
    report = {
        "schema": "l9.semantic-compiler.campaign/advertising-bot-witness@1",
        "status": "scratch_rehearsal_not_product_authority",
        "compiler_version": __version__,
        "coordinates": {
            "specification": f"Quantum-L9/l9-wip@{SPEC_COMMIT}",
            "pinned_authority": f"Quantum-L9/.github@{PINNED}",
            "behavior_authority": f"Quantum-L9/.github@{SIGNED}",
        },
        "baseline": witness.baseline(),
        "advance_effect": witness.advance_effect(),
        "judged_by_l9_conformance": witness.judged(args.conformance_run),
        "falsified": witness.falsified(),
        "other_surfaces": witness.others(),
        "incomplete_contract": witness.refusal_through_the_compiler(),
        "request_structure": witness.structures(),
    }
    report["failed_expectations"] = witness.failed
    print(json.dumps(report, indent=2))
    return 1 if witness.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
