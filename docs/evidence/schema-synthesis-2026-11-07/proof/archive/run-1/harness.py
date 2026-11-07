#!/usr/bin/env python3
"""Collect non-admitted candidate evidence; never commit the compiler or publish.

Run only AFTER the compiler revision is committed and its worktree is clean.
The synthetic authorities and governance below are self-authored test inputs.
This is not authenticated governance, canonical output, producer/consumer replay,
or admission. See README.md beside this file for usage and replay limitations.

Repaired copy of the archived, never-executed ``run-candidate-proof-32.py``
(halted-campaign-evidence.zip, campaign-root/). Repairs D1, D3, D4, D5, D6, D7,
D8 and D10 are listed in README.md; the original stays in the archive unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from copy import deepcopy
from pathlib import Path

REAL_REVISION = "290bcd90378577392640cea9c6053c178423f0da"
REPOSITORY = "Quantum-L9/.github"
PROJECTION = "l9.projection/authority-resolution@1"
COMPOSITION = "l9.compose/authority-resolution@1"
DISCLAIMER = (
    "Non-admitted candidate experiment, not canonical, not producer/consumer replay, "
    "not qualification or admission. Synthetic authority and governance are wholly "
    "self-authored; repository, owner, source and compiler identity assertions are not "
    "externally authenticated. SHA-256 manifests are self-consistency checks, not signatures."
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def json_bytes(obj: object, *, newline: bool = True) -> bytes:
    b = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return b + (b"\n" if newline else b"")


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def save_json(path: Path, value: object) -> None:
    save(
        path,
        (
            json.dumps(
                value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False
            )
            + "\n"
        ).encode("utf-8"),
    )


def is_inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


class Recorder:
    def __init__(self, out: Path, env: dict[str, str], cwd: Path):
        self.out, self.env, self.cwd = out, env, cwd
        self.count = 0

    def run(
        self,
        label: str,
        args: list[str],
        *,
        cwd: Path | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        self.count += 1
        tag = f"{self.count:04d}-{label}"
        directory = self.out / "commands"
        directory.mkdir(parents=True, exist_ok=True)
        cwd = cwd or self.cwd
        result = subprocess.run(
            args, cwd=str(cwd), env=self.env, capture_output=True, check=False
        )
        base = directory / tag
        save(Path(str(base) + ".stdout"), result.stdout)
        save(Path(str(base) + ".stderr"), result.stderr)
        save(Path(str(base) + ".exit"), (str(result.returncode) + "\n").encode())
        entry = {
            "label": label,
            "argv": args,
            "cwd": str(cwd),
            "environment": self.env,
            "returncode": result.returncode,
            "stdout": str(base.relative_to(self.out)) + ".stdout",
            "stderr": str(base.relative_to(self.out)) + ".stderr",
            "exit_code_file": str(base.relative_to(self.out)) + ".exit",
        }
        with (self.out / "commands.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        if check and result.returncode:
            raise RuntimeError(
                f"{tag} exited {result.returncode}; see saved command report"
            )
        return result

    def git(self, label: str, root: Path, *args: str, check: bool = True) -> bytes:
        return self.run(label, ["git", "-C", str(root), *args], check=check).stdout


def checked_compiler(rec: Recorder, root: Path, expected: str, phase: str) -> None:
    head = (
        rec.git(
            f"compiler-head-{phase}", root, "rev-parse", "--verify", "HEAD^{commit}"
        )
        .decode()
        .strip()
    )
    require(
        head == expected,
        f"compiler HEAD {head} differs from exact requested commit {expected}",
    )
    status = rec.git(
        f"compiler-status-{phase}",
        root,
        "status",
        "--porcelain=v1",
        "--untracked-files=all",
    )
    require(
        not status,
        "compiler worktree has tracked, staged, or untracked changes; do not auto-commit",
    )
    # Ignored Python/native files may shadow tracked imports despite an otherwise clean status.
    ignored = rec.git(
        f"compiler-ignored-code-{phase}",
        root,
        "ls-files",
        "--others",
        "--ignored",
        "--exclude-standard",
        "-z",
        "--",
        "src",
        "tests",
    )
    unsafe = [
        p
        for p in ignored.decode("utf-8", "surrogateescape").split("\0")
        if p and Path(p).suffix in {".py", ".so", ".pyd", ".pth"}
    ]
    require(
        not unsafe,
        f"ignored importable compiler/test files could shadow committed code: {unsafe}",
    )


def no_schema(
    result: subprocess.CompletedProcess[bytes],
    *,
    code: int,
    error_codes: set[str],
    status: str,
) -> dict:
    require(result.returncode == code, f"expected exit {code}; got {result.returncode}")
    try:
        body = json.loads(result.stdout)
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError("failure response is not a JSON object") from exc
    require(isinstance(body, dict), "failure response is not a JSON object")
    require(
        body.get("status") == status
        and body.get("canonical") is False
        and body.get("admission") == "not_granted",
        "incorrect failure boundary",
    )
    require(
        body.get("schemas_emitted") == []
        and "projection_schema" not in body
        and "composition_schema" not in body,
        "failure emitted a partial schema",
    )
    require(
        body.get("error", {}).get("code") in error_codes,
        f"unexpected error code: {body.get('error')}",
    )
    return body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compiler-root",
        required=True,
        help="clean checked-out compiler Git repository",
    )
    parser.add_argument(
        "--authority-root",
        required=True,
        help="real .github Git checkout at the authority revision",
    )
    parser.add_argument(
        "--authority-revision",
        required=True,
        help="full real authority commit (must be 290bcd...)",
    )
    parser.add_argument(
        "--compiler-commit", required=True, help="full exact committed compiler HEAD"
    )
    parser.add_argument(
        "--output-dir", required=True, help="new, nonexistent evidence directory"
    )
    parser.add_argument(
        "--venv-python",
        default=sys.executable,
        help="exact venv Python path used both to invoke this script and all CLI "
        "subprocesses (default: the interpreter running this harness)",
    )
    args = parser.parse_args()
    for name in ("compiler_commit", "authority_revision"):
        require(
            re.fullmatch(r"[0-9a-f]{40}", getattr(args, name)) is not None,
            f"--{name.replace('_', '-')} must be a full lowercase 40-hex commit",
        )
    require(
        args.authority_revision == REAL_REVISION,
        "this campaign requires the specified real authority revision",
    )
    compiler = Path(args.compiler_root).resolve(strict=True)
    authority = Path(args.authority_root).resolve(strict=True)
    out = Path(args.output_dir).resolve()
    python = Path(
        args.venv_python
    ).absolute()  # Do not resolve the venv symlink to the system interpreter.
    require(
        python.is_file() and os.access(python, os.X_OK),
        "venv Python must exist and be executable",
    )
    require(
        Path(sys.executable).absolute() == python and sys.prefix != sys.base_prefix,
        "invoke this harness with exactly --venv-python, which must be a virtual environment",
    )
    require(
        not out.exists(),
        "output directory already exists; refusing to overwrite evidence",
    )
    require(
        not any(is_inside(out, p) or is_inside(p, out) for p in (compiler, authority)),
        "output and Git checkouts must not overlap",
    )
    require((compiler / "src/l9_semantic_compiler").is_dir(), "compiler src not found")
    fixture_path = compiler / "tests/test_schema_synthesis_end_to_end.py"
    require(fixture_path.is_file(), "committed end-to-end fixture not found")
    out.mkdir(parents=True)
    work = out / "_temporary_work"
    home = work / "home"
    home.mkdir(parents=True)
    # Deliberately do not copy any caller environment, Git config, credentials, or tokens.
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONPATH": str(compiler / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_COUNT": "3",
        "GIT_CONFIG_KEY_0": "commit.gpgsign",
        "GIT_CONFIG_VALUE_0": "false",
        "GIT_CONFIG_KEY_1": "core.hooksPath",
        "GIT_CONFIG_VALUE_1": "/dev/null",
        "GIT_CONFIG_KEY_2": "init.defaultBranch",
        "GIT_CONFIG_VALUE_2": "synthetic",
        "GIT_AUTHOR_DATE": "2001-01-01T00:00:00+0000",
        "GIT_COMMITTER_DATE": "2001-01-01T00:00:00+0000",
    }
    os.environ.clear()
    os.environ.update(env)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(compiler / "src"))
    rec = Recorder(out, env, compiler)
    summary: dict = {
        "result": "incomplete",
        "scope": DISCLAIMER,
        "compiler_commit_requested": args.compiler_commit,
        "authority_revision_requested": args.authority_revision,
    }
    try:
        checked_compiler(rec, compiler, args.compiler_commit, "before")
        real_head = (
            rec.git(
                "authority-head", authority, "rev-parse", "--verify", "HEAD^{commit}"
            )
            .decode()
            .strip()
        )
        require(
            real_head == args.authority_revision,
            "real authority checkout HEAD differs from requested revision",
        )
        git_version = (
            rec.run("git-version", ["git", "--version"]).stdout.decode().strip()
        )
        metadata = {
            "python_argv_executable": str(python),
            "python_resolved_executable": str(python.resolve()),
            "python_binary_sha256": sha(python.read_bytes()),
            "python_version": sys.version,
            "venv_prefix": sys.prefix,
            "base_prefix": sys.base_prefix,
            "harness_original_argv": sys.orig_argv,
            "harness_cwd": str(Path.cwd()),
            "git_version": git_version,
            "packages": {
                name: importlib.metadata.version(name)
                for name in ("PyYAML", "pytest", "jsonschema")
            },
            "environment": env,
            "compiler_root": str(compiler),
            "authority_root": str(authority),
            "compiler_commit": args.compiler_commit,
            "authority_revision": args.authority_revision,
            "identity_limit": "Python executable digest is an assertion about the interpreter bytes, not a hash of all compiler code/dependencies.",
        }
        save_json(out / "environment.json", metadata)
        save(
            out / "inputs/test_schema_synthesis_end_to_end.py",
            fixture_path.read_bytes(),
        )
        save(out / "harness.py", Path(__file__).read_bytes())
        # Import the exact checked-out fixture, not a separately copied or rewritten fixture.
        spec = importlib.util.spec_from_file_location(
            "candidate_fixture_32", fixture_path
        )
        require(
            spec is not None and spec.loader is not None,
            "cannot load checked-out fixture",
        )
        fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture)
        import l9_semantic_compiler

        module_path = Path(l9_semantic_compiler.__file__).resolve()
        require(
            is_inside(module_path, compiler / "src"),
            "compiler import escaped the checked-out src",
        )
        summary["compiler_module_path"] = str(module_path)
        probe = rec.run(
            "cli-subprocess-module-path",
            [
                str(python),
                "-B",
                "-c",
                "import l9_semantic_compiler, sys; sys.stdout.write(l9_semantic_compiler.__file__)",
            ],
        )
        subprocess_module = Path(probe.stdout.decode()).resolve()
        require(
            is_inside(subprocess_module, compiler / "src"),
            "CLI subprocesses import compiler code outside the checked-out src",
        )
        summary["cli_subprocess_module_path"] = str(subprocess_module)

        # Record all Git invocations performed by the actual fixture, retaining its test identity.
        def fixture_git(root: Path, *argv: str) -> str:
            command = [
                "git",
                "-C",
                str(root),
                "-c",
                "user.name=synthetic test",
                "-c",
                "user.email=synthetic@example.invalid",
                *argv,
            ]
            return rec.run("fixture-git", command).stdout.decode().strip()

        fixture._git = fixture_git
        specimen = fixture._synthetic_fixture(work / "synthetic")
        bundles = {}

        def bundle(name: str, root: Path) -> None:
            target = out / "bundles" / (name + ".bundle")
            target.parent.mkdir(parents=True, exist_ok=True)
            require(
                not target.exists(), f"refusing to overwrite immutable bundle: {target}"
            )
            rec.git(
                "bundle-create-" + name, root, "bundle", "create", str(target), "--all"
            )
            rec.git("bundle-verify-" + name, root, "bundle", "verify", str(target))
            rec.git("bundle-list-" + name, root, "bundle", "list-heads", str(target))
            bundles[name] = {
                "path": str(target.relative_to(out)),
                "sha256": sha(target.read_bytes()),
            }

        bundle("synthetic-authority", specimen["authority"])
        bundle("synthetic-governance", specimen["governance"])
        request = deepcopy(specimen["request"])
        request["compiler"] = {
            "repository": "example.test/compiler-identity-assertion",
            "revision": args.compiler_commit,
            "executable_digest": metadata["python_binary_sha256"],
        }
        request_path = out / "inputs/synthetic-request.json"
        save(request_path, json_bytes(request))
        cli = [str(python), "-B", "-m", "l9_semantic_compiler"]

        def synth(label: str, path: Path) -> subprocess.CompletedProcess[bytes]:
            return rec.run(label, cli + ["schema-synthesize", str(path)], check=False)

        first = synth("synthetic-run-1", request_path)
        second = synth("synthetic-run-2", request_path)
        require(
            first.returncode == second.returncode == 0,
            "synthetic synthesis did not succeed in both subprocesses",
        )
        require(
            first.stdout == second.stdout,
            "complete independent synthesis output bytes differ",
        )
        require(
            first.stderr == second.stderr, "independent synthesis stderr bytes differ"
        )
        first_body, second_body = json.loads(first.stdout), json.loads(second.stdout)
        require(
            first.stdout == json_bytes(first_body),
            "output is not canonical JSON with newline",
        )
        require(
            first_body.get("status") == "candidate"
            and first_body.get("canonical") is False
            and first_body.get("admission") == "not_granted",
            "candidate status boundary is wrong",
        )
        require(
            first_body["provenance"] == second_body["provenance"], "provenance differs"
        )
        require(
            json_bytes(first_body["provenance"])
            == json_bytes(second_body["provenance"]),
            "provenance bytes differ",
        )
        manifest = first_body["output_digests"]
        require(
            manifest.get("digest_basis")
            == "canonical_json_utf8_sorted_keys_with_newline",
            "unknown manifest basis",
        )
        documents = {}
        for name in ("projection_schema", "composition_schema", "provenance"):
            raw1, raw2 = json_bytes(first_body[name]), json_bytes(second_body[name])
            require(raw1 == raw2, f"{name} complete bytes differ")
            independently_computed = sha(raw1)
            require(
                independently_computed
                == sha(raw2)
                == manifest[name]
                == second_body["output_digests"][name],
                f"{name} manifest digest mismatch",
            )
            save(out / "outputs" / f"synthetic-{name}.json", raw1)
            documents[name] = {
                "sha256": independently_computed,
                "manifest_matches": True,
                "run_1_and_2_bytes_equal": True,
            }
        provenance = first_body["provenance"]
        require(
            provenance["authority"]["repository_identity_basis"] == "caller_asserted"
            and provenance["compiler"]["verification_basis"]
            == "caller_asserted_not_independently_verified",
            "identity-assertion boundary not preserved",
        )
        require(
            provenance["compiler"]["revision"] == args.compiler_commit
            and provenance["source_order"] == request["source_order"],
            "provenance pin mismatch",
        )
        for kind in ("operation", "dialect", "bindings"):
            require(
                provenance[kind]["owner_basis"]
                == "caller_asserted_and_document_declared_not_externally_authenticated",
                f"{kind} owner authentication boundary missing",
            )
        for actual, pin, grammar in zip(
            provenance["sources"],
            request["sources"],
            request["governance"]["grammars"],
            strict=True,
        ):
            require(
                actual["source_class"] == pin["source_class"]
                and actual["source_ref"] == pin["ref"]
                and actual["source_revision"] == pin["revision"]
                and actual["source_digest"] == pin["digest"],
                "source provenance coordinate mismatch",
            )
            coordinate = actual["grammar_coordinate"]
            require(
                all(
                    coordinate[k] == grammar[k]
                    for k in ("ref", "path", "revision", "digest", "owner")
                )
                and coordinate["owner_basis"]
                == "caller_asserted_and_document_declared_not_externally_authenticated",
                "grammar provenance coordinate mismatch",
            )
        save(out / "outputs/synthetic-candidate.json", first.stdout)
        candidate_path = out / "outputs/synthetic-candidate.json"

        def candidate_check(
            label: str, path: Path
        ) -> subprocess.CompletedProcess[bytes]:
            return rec.run(
                label, cli + ["schema-candidate-check", str(path)], check=False
            )

        good = candidate_check("check-original", candidate_path)
        good_body = json.loads(good.stdout)
        require(
            good.returncode == 0
            and good_body.get("status") == "candidate_digests_consistent"
            and good_body.get("authenticity") == "not_established"
            and good_body.get("canonical") is False
            and good_body.get("admission") == "not_granted",
            "original candidate-check did not report non-authenticated digest consistency",
        )
        tampered_schema = deepcopy(first_body)
        tamper_shape = next(
            shape
            for shape in tampered_schema["projection_schema"]["source_shapes"]
            if shape["source_class"] == "alpha"
        )
        tamper_shape["descriptor"]["fields"]["schema"]["const"] = "tampered"
        tampered_provenance = deepcopy(first_body)
        tampered_provenance["provenance"]["compiler"]["repository"] = "tampered/example"
        tampered_exits = {}
        for name, value in (
            ("schema", tampered_schema),
            ("provenance", tampered_provenance),
        ):
            require(
                value["output_digests"] == first_body["output_digests"],
                "tamper must preserve old digests",
            )
            path = out / "inputs" / f"tampered-{name}-old-digest.json"
            save(path, json_bytes(value))
            report = candidate_check("check-tampered-" + name, path)
            no_schema(
                report, code=2, error_codes={"REVISION_MISMATCH"}, status="failed"
            )
            tampered_exits[name] = report.returncode
        # D8: a tampered pair whose manifest is recomputed is self-consistent again.
        # candidate-check must then pass while still disclaiming authenticity, so its
        # success is never read as authenticity, admission or qualification.
        redigested = deepcopy(tampered_provenance)
        for name in ("projection_schema", "composition_schema", "provenance"):
            redigested["output_digests"][name] = sha(json_bytes(redigested[name]))
        redigested_path = out / "inputs/tampered-provenance-redigested.json"
        save(redigested_path, json_bytes(redigested))
        redigested_report = candidate_check(
            "check-tampered-redigested", redigested_path
        )
        redigested_body = json.loads(redigested_report.stdout)
        require(
            redigested_report.returncode == 0
            and redigested_body.get("status") == "candidate_digests_consistent"
            and redigested_body.get("authenticity") == "not_established"
            and redigested_body.get("admission") == "not_granted"
            and redigested_body.get("producer_consumer_qualification")
            == "not_evaluated",
            "redigested tamper did not demonstrate that digest consistency is not authenticity",
        )

        # Real child commit: S1 changes actual beta bytes, while its S0 expected digest remains pinned.
        changed = deepcopy(specimen["beta"])
        changed["shared"] = 8
        changed_hash = fixture._put(
            specimen["authority"], "semantics/beta.yaml", changed
        )
        child = fixture._commit(
            specimen["authority"], "S1: synthetic stale-source negative control"
        )
        require(
            fixture._git(specimen["authority"], "rev-parse", f"{child}^")
            == specimen["s0"],
            "synthetic stale control is not a real child commit",
        )
        bundle("synthetic-authority-with-stale-child", specimen["authority"])
        stale = deepcopy(request)
        stale["authority"]["revision"] = child
        for pin in stale["sources"]:
            pin["revision"] = child
        require(
            stale["sources"][1]["digest"] != changed_hash,
            "stale expected source digest did not change",
        )
        negatives = {"stale-source": (stale, 2, {"REVISION_MISMATCH"}, "failed")}
        wrong_digest = deepcopy(request)
        wrong_digest["selector_model"]["digest"] = "sha256:" + "0" * 64
        negatives["wrong-selector-digest"] = (
            wrong_digest,
            2,
            {"REVISION_MISMATCH"},
            "failed",
        )
        wrong_ref = deepcopy(request)
        wrong_ref["selector_model"]["ref"] = "l9.selector-model/global@2"
        negatives["wrong-selector-ref"] = (
            wrong_ref,
            2,
            {"REVISION_MISMATCH"},
            "failed",
        )
        wrong_path = deepcopy(request)
        wrong_path["selector_model"]["path"] = "semantics/other.yaml"
        negatives["wrong-selector-path"] = (
            wrong_path,
            2,
            {"REVISION_MISMATCH"},
            "failed",
        )
        wrong_order = deepcopy(request)
        wrong_order["source_order"].reverse()
        negatives["wrong-source-order"] = (
            wrong_order,
            2,
            {"REVISION_MISMATCH"},
            "failed",
        )
        missing_grammar = deepcopy(request)
        missing_grammar["governance"]["grammars"] = []
        negatives["absent-grammar"] = (
            missing_grammar,
            3,
            {"UNKNOWN_SEMANTIC_OPERATOR"},
            "unknown",
        )
        wrong_grammar = deepcopy(request)
        wrong_grammar["governance"]["grammars"][0]["ref"] = (
            "l9.placeholder/unbound-grammar@1"
        )
        negatives["unbound-grammar-ref"] = (
            wrong_grammar,
            3,
            {"UNKNOWN_SEMANTIC_OPERATOR"},
            "unknown",
        )
        # D3/D4: every control must fail for its own reason, not for any mismatch.
        expected_reason = {
            "stale-source": ("context", "source.source_digest"),
            "wrong-selector-digest": ("context", "selector_model.digest"),
            "wrong-selector-ref": ("context", "selector_model.ref"),
            "wrong-selector-path": ("context", "selector_model.path"),
            "wrong-source-order": ("context", "source_order"),
            "absent-grammar": ("message", "candidate source grammars are not supplied"),
            "unbound-grammar-ref": (
                "message",
                "grammar has no independently supplied expected pin",
            ),
        }
        negative_results = {}
        for name, (value, exit_code, codes, expected_status) in negatives.items():
            path = out / "inputs/negative" / (name + ".json")
            save(path, json_bytes(value))
            result = synth("negative-" + name, path)
            body = no_schema(
                result, code=exit_code, error_codes=codes, status=expected_status
            )
            field, expected = expected_reason[name]
            observed = (
                body["error"].get("diagnostics", {}).get("context")
                if field == "context"
                else body["error"].get("message")
            )
            require(
                observed == expected,
                f"{name} control failed for {observed!r}, not its intended reason {expected!r}",
            )
            negative_results[name] = {
                "exit": result.returncode,
                "status": body["status"],
                "error_code": body["error"]["code"],
                "schemas_emitted": 0,
                "reason_" + field: observed,
            }
        negative_results["absent-grammar"]["scope"] = (
            "early gate: fails before any authority or governance read; proves no binding"
        )

        # Resolve actual real profile/source/model coordinates separately from the early-UNKNOWN CLI.
        from l9_semantic_compiler.engine.candidate_authority import (
            CandidateCanonicalAuthority,
        )

        real = CandidateCanonicalAuthority(
            authority, args.authority_revision, repository=REPOSITORY
        )
        proj, comp = real.resolve_profile(PROJECTION), real.resolve_profile(COMPOSITION)
        import yaml  # independent of the candidate resolver's strict loader

        independent_profiles = {}
        for item in (proj, comp):
            require(
                item.digest == sha(json_bytes(item.record, newline=False)),
                "profile record hash mismatch",
            )
            raw_catalog = rec.git(
                "real-profile-catalog",
                authority,
                "show",
                f"{args.authority_revision}:{item.catalog.path}",
            )
            catalog = yaml.safe_load(raw_catalog)
            matches = [
                record
                for value in catalog.values()
                if isinstance(value, list)
                for record in value
                if isinstance(record, dict) and record.get("id") == item.ref
            ]
            require(
                len(matches) == 1,
                f"independent parser found {len(matches)} records for {item.ref}",
            )
            independent = sha(json_bytes(matches[0], newline=False))
            require(
                independent == item.digest,
                f"independent profile digest differs for {item.ref}",
            )
            independent_profiles[item.ref] = {
                "catalog_path": item.catalog.path,
                "catalog_blob_sha256": sha(raw_catalog),
                "independent_record_digest": independent,
            }
        order = list(proj.record["sources"])
        require(
            order == ["invariants", "contracts", "authority_model", "artifact_model"],
            f"unexpected real authority-resolution source order: {order}",
        )
        require(
            comp.record.get("composes") == {"projection_profile": PROJECTION},
            "real profile pair mismatch",
        )
        model = real.compiler_catalog("l9.selector-model/global@1")
        model_coordinate = model.coordinate()
        raw_model = rec.git(
            "real-selector-model",
            authority,
            "show",
            f"{args.authority_revision}:{model_coordinate['path']}",
        )
        require(
            sha(raw_model) == model_coordinate["digest"],
            "independent selector-model blob digest differs",
        )
        real_sources = []
        for cls in order:
            source = real.resolve_source(proj.catalog, cls)
            real_sources.append(
                {
                    "source_class": cls,
                    "ref": source.ref,
                    "path": source.document.path,
                    "revision": args.authority_revision,
                    "digest": source.document.digest,
                }
            )
        # Save every exact Git blob that this separate resolver loaded; check Git CLI hashes independently.
        cache_coordinates = []
        for path, document in sorted(real._cache.items()):
            raw = rec.git(
                "real-git-blob", authority, "show", f"{args.authority_revision}:{path}"
            )
            require(
                sha(raw) == document.digest,
                f"real raw Git blob digest mismatch: {path}",
            )
            save(out / "inputs/real-authority/blobs" / path, raw)
            cache_coordinates.append({"path": path, "digest": sha(raw)})
        save_json(
            out / "inputs/real-authority/resolved-records.json",
            {
                "scope": "resolved from local Git objects; repository identity caller-asserted",
                "projection": proj.record,
                "composition": comp.record,
                "sources": real_sources,
                "selector_model": model.coordinate(),
                "loaded_blob_coordinates": cache_coordinates,
            },
        )

        empty_gov = work / "empty-test-governance"
        empty_gov.mkdir(parents=True)
        fixture._git(empty_gov, "init", "-q")
        fixture._git(
            empty_gov,
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "empty test-only governance",
        )
        empty_revision = fixture._git(empty_gov, "rev-parse", "HEAD")
        require(
            not rec.git(
                "empty-governance-tree",
                empty_gov,
                "ls-tree",
                "-r",
                "--name-only",
                "HEAD",
            ),
            "test governance repository is not empty",
        )

        def placeholder(kind: str, digit: str) -> dict:
            return {
                "ref": f"l9.placeholder/{kind}@1",
                "path": f"absent-{kind}.yaml",
                "owner": "example.test/no-governance-owner",
                "digest": "sha256:" + digit * 64,
            }

        real_request = {
            "mode": "candidate",
            "authority": {
                "root": str(authority),
                "repository": REPOSITORY,
                "revision": args.authority_revision,
            },
            "projection_profile": {"ref": proj.ref, "digest": proj.digest},
            "composition_profile": {"ref": comp.ref, "digest": comp.digest},
            "selector_model": model.coordinate(),
            "source_order": order,
            "sources": real_sources,
            "governance": {
                "root": str(empty_gov),
                "repository": "example.test/empty-governance",
                "revision": empty_revision,
                "operation": placeholder("operation", "0"),
                "dialect": placeholder("dialect", "1"),
                "bindings": placeholder("bindings", "2"),
                "grammars": [],
            },
            "compiler": deepcopy(request["compiler"]),
        }
        real_request_path = (
            out / "inputs/real-authority/request-missing-governance-and-grammars.json"
        )
        save(real_request_path, json_bytes(real_request))
        real_result = synth("real-missing-governance-and-grammars", real_request_path)
        real_body = no_schema(
            real_result,
            code=3,
            error_codes={"UNKNOWN_SEMANTIC_OPERATOR"},
            status="unknown",
        )
        require(
            "grammars are not supplied" in real_body["error"].get("message", ""),
            "real UNKNOWN was not the missing-grammar early gate",
        )
        # A syntactically valid placeholder pin gets past the empty-list gate,
        # so the real candidate resolver must read and verify the pinned real
        # authority, profiles, model and sources before the absent operation.
        # The placeholder is test-only and is not a declared or approved grammar.
        operation_request = deepcopy(real_request)
        grammar_placeholder = placeholder("grammar", "3")
        grammar_placeholder["revision"] = empty_revision
        operation_request["governance"]["grammars"] = [grammar_placeholder]
        operation_request_path = (
            out / "inputs/real-authority/request-missing-operation.json"
        )
        save(operation_request_path, json_bytes(operation_request))
        operation_result = synth("real-missing-operation", operation_request_path)
        operation_body = no_schema(
            operation_result,
            code=3,
            error_codes={"UNRESOLVED_REFERENCE"},
            status="unknown",
        )
        require(
            operation_body["error"].get("diagnostics", {}).get("path")
            == "absent-operation.yaml",
            "real missing-operation control failed before the expected governance lookup",
        )
        bundle("empty-test-governance", empty_gov)
        checked_compiler(rec, compiler, args.compiler_commit, "after")
        require(
            sha(python.read_bytes()) == metadata["python_binary_sha256"],
            "venv Python executable bytes changed during the proof",
        )
        summary.update(
            {
                "result": "completed",
                "compiler_head_checked_before_and_after": args.compiler_commit,
                "compiler_worktree_clean_before_and_after": True,
                "venv_python_binary_sha256_checked_before_and_after": metadata[
                    "python_binary_sha256"
                ],
                "synthetic": {
                    "authority_s0": specimen["s0"],
                    "authority_s1": child,
                    "governance_g1": specimen["g1"],
                    "governance_g2": specimen["g2"],
                    "request": str(request_path.relative_to(out)),
                    "bundle_files": bundles,
                    "run_exit_codes": [first.returncode, second.returncode],
                    "complete_stdout_bytes_equal": first.stdout == second.stdout,
                    "stdout_sha256_run_1": sha(first.stdout),
                    "stdout_sha256_run_2": sha(second.stdout),
                    "stderr_bytes_equal": first.stderr == second.stderr,
                    "stderr_sha256_run_1": sha(first.stderr),
                    "stderr_sha256_run_2": sha(second.stderr),
                    "provenance_bytes_equal": True,
                    "documents": documents,
                    "candidate_check_original_exit": good.returncode,
                    "candidate_check_tampered_schema_exit": tampered_exits["schema"],
                    "candidate_check_tampered_provenance_exit": tampered_exits[
                        "provenance"
                    ],
                    "candidate_check_redigested_tamper_exit": redigested_report.returncode,
                    "candidate_check_redigested_tamper_meaning": "self-consistent after recomputing the manifest; digest "
                    "consistency is not authenticity or admission",
                    "negative_controls": negative_results,
                },
                "real_authority": {
                    "revision": args.authority_revision,
                    "source_order": order,
                    "profile_and_source_pins": "resolved by the same candidate resolver the CLI uses; raw Git blob hashes confirmed with git show and profile record digests recomputed by an independent PyYAML parse of git show bytes",
                    "independent_profile_checks": independent_profiles,
                    "cli_exit": real_result.returncode,
                    "cli_status": real_body["status"],
                    "cli_error_code": real_body["error"]["code"],
                    "schemas_emitted": 0,
                    "post_authority_missing_operation_exit": operation_result.returncode,
                    "post_authority_missing_operation_error": operation_body["error"][
                        "code"
                    ],
                    "early_gate_limit": "CLI stops on empty grammars before resolving or validating real authority or missing governance; its UNKNOWN does not prove those later checks. The missing-operation control does reach the governance lookup after authority, profile, selector-model, source-order and source pins resolve.",
                    "governance": "empty local test-only Git repository; operation/dialect/binding coordinates are non-authoritative absent placeholders",
                    "remaining_18_missing_schemas": "not generated, enumerated, or qualified by this proof",
                },
            }
        )
        print("Candidate proof complete; see summary.json. " + DISCLAIMER, flush=True)
        return 0
    except Exception as exc:
        summary["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        print(
            f"Candidate proof failed: {type(exc).__name__}: {exc}; see summary.json",
            file=sys.stderr,
        )
        return 1
    finally:
        # The portable evidence contains bundles, not working Git directories or Git configuration.
        shutil.rmtree(work, ignore_errors=True)
        leftovers = [str(p.relative_to(out)) for p in out.rglob(".git")]
        if leftovers or work.exists():
            summary["result"] = "incomplete"
            summary["archive_hygiene_error"] = {
                "git_paths": leftovers,
                "work_remains": work.exists(),
            }
        summary["temporary_work_removed"] = not work.exists()
        save_json(out / "summary.json", summary)
        save(
            out / "SCOPE.txt",
            (
                DISCLAIMER
                + "\n"
                + "Requests contain original absolute local paths; reconstruct bundles at those paths, or edit copies of the requests. "
                "Each command and its sanitized environment, output, stderr, and exit code are in commands.jsonl and commands/. "
                "Replaying creates temporary .git directories; remove them before archiving.\n"
            ).encode(),
        )
        if leftovers or work.exists():
            print(
                "Temporary work or Git directories remain; do not archive the evidence.",
                file=sys.stderr,
            )
            raise SystemExit(1)


if __name__ == "__main__":
    raise SystemExit(main())
