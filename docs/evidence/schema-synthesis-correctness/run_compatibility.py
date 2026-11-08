#!/usr/bin/env python3
"""Legacy producer/consumer compatibility probes for candidate schema dispatch.

Executes the real binaries, unmodified:

* OLD producer: l9-semantic-compiler installed from compiler commit 943db9a4
  (the compiler the consumer's baseline bundle pins);
* NEW compiler: this branch, installed in its own venv;
* OLD consumer: Cursor-Governance at 8e4b352a, tools/authority/
  produce_projection_bundle.py (bundle driver) and
  skills/l9-global-architect/scripts/verify_architecture_intelligence.py.

All authority mutations are local child commits in a scratch clone. Nothing is
registered, published or admitted. Writes only under --out.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

REPOSITORY = "Quantum-L9/.github"
AI = "l9.projection/architecture-intelligence@1"
PROFILES = ("architecture-intelligence", "pr-audit", "authority-resolution")


class Harness:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.out = Path(args.out)
        self.out.mkdir(parents=True)
        (self.out / "logs").mkdir()
        self.results: dict[str, dict] = {}
        self.assertions: list[dict] = []

    def run(self, name: str, argv: list, *, cwd: Path | None = None):
        argv = [str(a) for a in argv]
        done = subprocess.run(argv, capture_output=True, text=True, cwd=cwd)
        (self.out / "logs" / f"{name}.stdout").write_text(done.stdout)
        (self.out / "logs" / f"{name}.stderr").write_text(done.stderr)
        self.results[name] = {"argv": argv, "exit": done.returncode}
        return done

    def check(self, name: str, condition: bool, detail: object = "") -> None:
        self.assertions.append(
            {"assertion": name, "pass": bool(condition), "detail": str(detail)[:400]}
        )
        print(f"{'PASS' if condition else 'FAIL'} {name}", flush=True)
        if not condition:
            raise SystemExit(f"assertion failed: {name}: {detail}")

    def git(self, root: Path, *argv: str) -> str:
        return subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "-c",
                "user.name=compat",
                "-c",
                "user.email=compat@invalid",
                *argv,
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def clone(self, label: str) -> Path:
        target = self.out / "authorities" / label
        subprocess.run(
            ["git", "clone", "-q", str(self.args.authority_root), str(target)],
            check=True,
        )
        self.git(target, "checkout", "-q", "--detach", self.args.authority_revision)
        return target

    def commit(self, root: Path, message: str) -> str:
        self.git(root, "add", "-A")
        self.git(root, "commit", "-q", "-m", message)
        return self.git(root, "rev-parse", "HEAD")

    # -- operations -----------------------------------------------------------

    def project(self, name: str, binary: Path, root: Path, rev: str, profile: str):
        coords = self.run(
            f"{name}-coordinates",
            [
                binary,
                "projection-coordinates",
                "--authority-root",
                root,
                "--revision",
                rev,
                "--repository",
                REPOSITORY,
                "--profile",
                profile,
            ],
        )
        if coords.returncode != 0:
            return coords, None
        pins = yaml.safe_load(coords.stdout)
        request = {
            "schema": "l9.semantic-projection-request/v1",
            "authority": {"repository": REPOSITORY, "root": str(root), "revision": rev},
            "projection_profile": pins["projection_profile"],
            "sources": pins["sources"],
            "output_root": str(self.out / "outputs" / name),
        }
        path = self.out / "requests" / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(request))
        done = self.run(name, [binary, "project", path])
        return done, (yaml.safe_load(done.stdout) if done.stdout.strip() else None)

    def driver(
        self, name: str, binary: Path, root: Path, rev: str, output: Path, *extra: str
    ):
        return self.run(
            name,
            [
                self.args.old_python,
                self.args.consumer_root
                / "tools/authority/produce_projection_bundle.py",
                "--profile",
                AI,
                "--authority-root",
                root,
                "--authority-revision",
                rev,
                "--compiler-revision",
                self.args.old_compiler_revision,
                "--compiler",
                binary,
                "--output",
                output,
                *extra,
            ],
        )

    def verifier(
        self, name: str, bundle: Path, root: Path | None = None, rev: str | None = None
    ):
        argv = [
            self.args.old_python,
            self.args.consumer_root
            / "skills/l9-global-architect/scripts/verify_architecture_intelligence.py",
            "--mode",
            "candidate",
            "--bundle",
            bundle,
        ]
        if root:
            argv += ["--authority-root", root, "--expect-revision", rev]
        done = self.run(name, argv)
        return done, (json.loads(done.stdout) if done.stdout.strip() else {})


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _tamper_component(bundle: Path, document: dict) -> None:
    lockpath = bundle / "bundle.lock.json"
    lock = json.loads(lockpath.read_text())
    entry = next(e for e in lock["components"] if e["source_class"] == "invariants")
    path = bundle / entry["path"]
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    entry["sha256"] = _sha(path.read_bytes())
    if "projection_digest" in document:
        entry["projection_digest"] = document["projection_digest"]
    lockpath.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--authority-root", type=Path, required=True)
    ap.add_argument("--authority-revision", required=True)
    ap.add_argument("--old-compiler", type=Path, required=True)
    ap.add_argument("--old-compiler-revision", required=True)
    ap.add_argument("--old-python", type=Path, required=True)
    ap.add_argument("--new-compiler", type=Path, required=True)
    ap.add_argument("--new-python", type=Path, required=True)
    ap.add_argument("--consumer-root", type=Path, required=True)
    ap.add_argument(
        "--candidate-pair",
        type=Path,
        required=True,
        help="a genuine candidate pair produced by the NEW schema-synthesize",
    )
    ap.add_argument("--out", required=True)
    h = Harness(ap.parse_args())
    a = h.args
    rev = a.authority_revision
    base = h.clone("base")
    pair = json.loads(a.candidate_pair.read_text())

    # 1. New compiler preserves historical v1 behavior byte for byte.
    for profile in PROFILES:
        outputs = {}
        for label, binary in (("old", a.old_compiler), ("new", a.new_compiler)):
            done, result = h.project(
                f"v1-{profile}-{label}", binary, base, rev, f"l9.projection/{profile}@1"
            )
            h.check(
                f"{label} compiler projects {profile} to PASS at the pinned revision",
                done.returncode == 0 and result and result["result"] == "pass",
                (done.returncode, done.stdout[-300:]),
            )
            outputs[label] = {
                Path(x["path"]).name: Path(x["path"]).read_bytes()
                for x in result["artifacts"]
            }
        h.check(
            f"{profile}: old and new emit byte-identical v1 artifacts",
            outputs["old"] == outputs["new"],
            sorted(outputs["old"]),
        )

    # 2. Old driver + old consumer accept the new compiler as a v1 producer.
    bundles = {}
    for label, binary in (("old", a.old_compiler), ("new", a.new_compiler)):
        bundle = h.out / "bundles" / label
        done = h.driver(f"driver-{label}", binary, base, rev, bundle)
        h.check(
            f"old driver produces a bundle with the {label} compiler",
            done.returncode == 0,
            done.stdout[-300:],
        )
        verdict_run, verdict = h.verifier(f"consumer-{label}", bundle, base, rev)
        h.check(
            f"old consumer verifies the {label}-compiler bundle in candidate mode",
            verdict_run.returncode == 5 and verdict.get("status") == "BUNDLE_VERIFIED",
            verdict,
        )
        bundles[label] = bundle
    old_files = {
        p.relative_to(bundles["old"]): p.read_bytes()
        for p in bundles["old"].rglob("*")
        if p.is_file()
    }
    new_files = {
        p.relative_to(bundles["new"]): p.read_bytes()
        for p in bundles["new"].rglob("*")
        if p.is_file()
    }
    h.check(
        "old and new compiler bundles are byte-identical",
        old_files == new_files,
        sorted(str(k) for k in set(old_files) ^ set(new_files)),
    )

    # 3. A genuine candidate document cannot be registered or resolved as v1.
    for label, binary in (("old", a.old_compiler), ("new", a.new_compiler)):
        root = h.clone(f"candidate-registered-{label}")
        target = root / "semantics/architecture_intelligence_projection.schema.yaml"
        target.write_text(yaml.safe_dump(pair["projection_schema"], sort_keys=False))
        crev = h.commit(
            root, "probe: genuine candidate document in place of the v1 schema"
        )
        done, _ = h.project(f"candidate-registered-{label}", binary, root, crev, AI)
        h.check(
            f"{label} producer refuses a genuine candidate document as a v1 artifact schema",
            done.returncode == 2 and "not declared canonical" in done.stdout,
            done.stdout[-400:],
        )

    # 4. The old consumer rejects genuine candidate documents and pairs.
    for label, document in (
        ("projection-schema", pair["projection_schema"]),
        ("candidate-pair", pair),
    ):
        bundle = h.out / "bundle-copies" / label
        shutil.copytree(bundles["old"], bundle)
        _tamper_component(bundle, document)
        done, verdict = h.verifier(f"consumer-candidate-{label}", bundle)
        h.check(
            f"old consumer rejects a genuine {label} as a projection artifact",
            done.returncode == 1 and verdict.get("status") == "REJECTED",
            verdict,
        )

    # 5. The new candidate check does not accept v1 artifacts or forged markers.
    v1_artifact = next((bundles["new"] / "projections").glob("*.json"))
    done = h.run(
        "candidate-check-v1-artifact",
        [a.new_compiler, "schema-candidate-check", v1_artifact],
    )
    h.check(
        "new schema-candidate-check refuses a v1 projection artifact",
        done.returncode in (2, 3) and "candidate_digests_consistent" not in done.stdout,
        done.stdout[-300:],
    )
    forged = json.loads(json.dumps(pair))
    forged["projection_schema"]["properties"] = {
        "schema": {"const": forged["projection_schema"]["schema_id"]}
    }
    forged_path = h.out / "forged-marker-pair.json"
    forged_path.write_text(json.dumps(forged))
    done = h.run(
        "candidate-check-forged-marker",
        [a.new_compiler, "schema-candidate-check", forged_path],
    )
    h.check(
        "new schema-candidate-check refuses a pair carrying the v1 lookup marker",
        done.returncode in (2, 3) and "candidate_digests_consistent" not in done.stdout,
        done.stdout[-300:],
    )

    (h.out / "summary.json").write_text(
        json.dumps(
            {
                "authority_revision": rev,
                "old_compiler_revision": a.old_compiler_revision,
                "assertions": h.assertions,
                "commands": h.results,
            },
            indent=1,
            sort_keys=True,
        )
        + "\n"
    )
    print("COMPATIBILITY_PROBES_COMPLETE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
