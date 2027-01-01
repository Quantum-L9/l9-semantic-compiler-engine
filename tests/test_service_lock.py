"""The dependency lock of a service is bound by its closure (docs/adr/0046).

``_joined`` reads a closure the way a program outside this compiler has to: by the fields the decision names, and
by nothing else. The server the lock holds is a stand-in of a few lines that is packed here, so the installation
needs no network. The last test hands the changed closures to l9-conformance itself (``L9_CONFORMANCE_PYTHON``).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import zipfile
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_layers as sl
import yaml
from test_dependency_closure_runner import _judge, _verdicts, runner
from test_product import _canonical_authority_store
from test_service_closure import _closure, _provider
from test_service_deploy import HASH, LOCK
from test_stage_handover import Case

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec, RevisionMismatch
from l9_semantic_compiler.passes.node_deploy import locked_install_closure
from l9_semantic_compiler.product.compiler import verify_package_build
from l9_semantic_compiler.product.service_lock import lock_refusals, with_product_lock

__all__ = ["runner"]

SERVER = '''"""A stand-in for the ASGI server: one request at a time, the command line of the real one."""
import argparse, asyncio, importlib, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, "")
given = argparse.ArgumentParser()
given.add_argument("--factory", action="store_true")
given.add_argument("target")
given.add_argument("--port", type=int)
args = given.parse_args()
module, name = args.target.split(":")
app = getattr(importlib.import_module(module), name)()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        path, _, query = self.path.partition("?")
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET"}
        scope |= {"path": path, "raw_path": path.encode(), "query_string": query.encode(), "headers": []}
        scope |= {"scheme": "http", "root_path": "", "client": None, "server": None}
        asyncio.run(app(scope, receive, send))
        self.send_response(sent[0]["status"])
        self.end_headers()
        self.wfile.write(b"".join(m.get("body", b"") for m in sent[1:]))

    def log_message(self, *_):
        pass


HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
'''


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _server_wheel(at: Path) -> Path:
    at.mkdir()
    wheel, info = at / "uvicorn-0.58.0-py3-none-any.whl", "uvicorn-0.58.0.dist-info"
    members = {
        "uvicorn/__init__.py": "",
        "uvicorn/__main__.py": SERVER,
        f"{info}/METADATA": "Metadata-Version: 2.1\nName: uvicorn\nVersion: 0.58.0\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    with zipfile.ZipFile(wheel, "w") as packed:
        for name, text in members.items():
            packed.writestr(name, text)
        rows = "".join(f"{name},,\n" for name in [*members, f"{info}/RECORD"])
        packed.writestr(f"{info}/RECORD", rows)
    return wheel


class Locked(NamedTuple):
    store: Path
    package: Path
    wheels: Path
    lock: bytes
    service: sdp.Product
    out: Path
    report: dict[str, Any]


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Locked:
    base = tmp_path_factory.mktemp("lock")
    store = _canonical_authority_store(base / "authority")
    package = _provider(store, base)
    wheel = _server_wheel(base / "wheels")
    head, tail = LOCK.rsplit(HASH, 1)
    lock = f"{head}{_sha(wheel.read_bytes())}{tail}".encode()
    root = shs.write_conforming_service(base / "service", store)
    (root / "uv.lock").write_bytes(lock)
    code, report, product = _closure(store, root, base / "out", package)
    assert code == 0, report
    return Locked(store, package, wheel.parent, lock, product, base / "out", report)


@pytest.fixture
def service(built, tmp_path) -> Path:
    """The same service without its history, for a test that changes it."""
    root = tmp_path / "service"
    shutil.copytree(built.service.root, root, ignore=shutil.ignore_patterns(".git"))
    return root


class Joined(NamedTuple):
    tree: dict[str, bytes]
    lock: bytes | None
    consumed: list[Path]
    emission: dict[str, Any]


class NotBound(Exception):
    pass


def _bound(at: Path, expected: str) -> bytes:
    raw = at.read_bytes() if at.is_file() else b""
    if _sha(raw) != expected:
        raise NotBound(str(at))
    return raw


def _package(at: Path, expected: str) -> tuple[dict[str, Any], dict[str, bytes]]:
    manifest = yaml.safe_load((at / "evidence/artifact-manifest.yaml").read_text())
    if digest(manifest) != expected:
        raise NotBound(str(at))
    artifacts = manifest["emission"]["artifacts"]
    return manifest["emission"], {
        a["path"]: _bound(at / a["path"], a["digest"]) for a in artifacts
    }


def _joined(closure_dir: Path) -> Joined:
    """The tree a service runs from, by the rule of docs/adr/0046 and from the closure alone."""
    closure = json.loads((closure_dir / "closure.json").read_text())
    emission, tree = _package(
        closure_dir / closure["package"]["dir"], closure["package"]["manifest_digest"]
    )
    named = closure["subject"]
    subject = yaml.safe_load(
        _bound(closure_dir / named["manifest"], named["manifest_digest"])
    )
    over = emission["package_layout"]["package_dir"][""]
    for entry in subject["files"]:
        raw = _bound(closure_dir / named["dir"] / entry["path"], entry["sha256"])
        if tree.setdefault(f"{over}/{entry['path']}", raw) != raw:
            raise NotBound(entry["path"])
    supplied = [
        a["path"]
        for a in emission["artifacts"]
        if a["classification"] == "product_supplied"
    ]
    consumed = []
    for record in closure["consumed_packages"]:
        _package(closure_dir / record["dir"], record["manifest_digest"])
        consumed.append(closure_dir / record["dir"])
    return Joined(
        tree, tree["uv.lock"] if supplied == ["uv.lock"] else None, consumed, emission
    )


# ── what the closure holds ───────────────────────────────────────────────────


def test_a_program_finds_the_tree_the_lock_and_every_consumed_package(built):
    found = _joined(built.out / "conformance")
    assert found.lock == built.lock
    assert {"pyproject.toml", "src/example_order/asgi.py"} <= set(found.tree)
    # A file only the product has, and not the two records, which are no part of what runs.
    assert "src/example_order/adapters.py" in found.tree
    assert not {
        p for p in found.tree if p.endswith(("-manifest.yaml", "-receipt.yaml"))
    }
    assert [p.name for p in found.consumed] == ["0"]


@pytest.mark.parametrize(
    "changed",
    [
        "subject/example_order/adapters.py",
        "package/src/example_order/asgi.py",
        "package/pyproject.toml",
        "package/uv.lock",
        "consumed/0/pyproject.toml",
    ],
)
def test_one_changed_byte_is_refused(built, tmp_path, changed):
    at = tmp_path / "conformance"
    shutil.copytree(built.out / "conformance", at)
    path = at / changed
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(NotBound):
        _joined(at)


def test_a_changed_lock_is_refused_as_the_product_s_own_file(built, tmp_path):
    shutil.copytree(built.out / "conformance/package", tmp_path / "package")
    lock = tmp_path / "package/uv.lock"
    lock.write_bytes(lock.read_bytes() + b"\n")
    with pytest.raises(RevisionMismatch, match="the product's own file"):
        verify_package_build(tmp_path / "package")


# ── it installs and starts ───────────────────────────────────────────────────


def _run(at: Path, *command: Any) -> str:
    done = subprocess.run(
        [str(c) for c in command], capture_output=True, text=True, check=False, cwd=at
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def _answer(port: int, process: subprocess.Popen[str]) -> dict[str, Any]:
    for _ in range(100):
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=5
            ) as response:
                return json.loads(response.read())
        except OSError:
            assert process.poll() is None, process.communicate()
            time.sleep(0.1)
    raise AssertionError("the service does not answer")


def test_the_joined_tree_installs_from_its_lock_and_starts(built, tmp_path):
    """A test of this repository, and no proof of conformance."""
    found = _joined(built.out / "conformance")
    for path, raw in found.tree.items():
        (tmp_path / "tree" / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "tree" / path).write_bytes(raw)
    # Building writes beside the source, and the closure stays as it is.
    for package in found.consumed:
        shutil.copytree(package, tmp_path / "consumed" / package.name)
    fields = found.emission["installable_artifact"]["fields"]
    locked = locked_install_closure(
        found.lock, distribution_name=fields["package_identity"]["value"], extras=[]
    )
    assert locked["vcs"] == []
    # The consumed package is installed from the closure. The lock holds the same version of it.
    hashed = [r for r in locked["hashed"] if not r.startswith("example-pricing==")]
    assert len(hashed) == len(locked["hashed"]) - 1
    (tmp_path / "locked.txt").write_text("\n".join(hashed) + "\n")
    venv.create(tmp_path / "env", with_pip=False)
    python = tmp_path / "env/bin/python"
    pip = [sys.executable, "-m", "pip"]
    into = [*pip, "--python", python, "install", "--no-index", "--no-deps", "-q"]
    _run(
        tmp_path,
        *[*into, "--find-links", built.wheels, "--require-hashes", "-r", "locked.txt"],
    )
    trees = [*sorted((tmp_path / "consumed").iterdir()), tmp_path / "tree"]
    for tree in trees:
        wheels = tmp_path / f"wheel-{tree.name}"
        _run(
            tmp_path,
            *[*pip, "wheel", "--no-build-isolation", "--no-deps", "--no-index", "-q"],
            *["--wheel-dir", wheels, tree],
        )
        _run(tmp_path, *into, *wheels.iterdir())
    _run(tmp_path, *pip, "--python", python, "check")
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    (tmp_path / "empty").mkdir()
    served = f"{found.emission['import_package']}.asgi:build_app"
    process = subprocess.Popen(
        [str(python), "-m", "uvicorn", "--factory", served, "--port", str(port)],
        cwd=tmp_path / "empty",
        env={"PATH": "/usr/bin:/bin", "EXAMPLE_SESSION": "open sesame"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        answer = _answer(port, process)
        assert (answer["product_ref"], answer["version"]) == (shs.PRODUCT, "0.3.0")
    finally:
        process.kill()
        process.communicate()


# ── a service without a lock ─────────────────────────────────────────────────


def _open_lock(out: Path) -> dict[str, Any] | None:
    told = json.loads((out / "birth-requirements.json").read_text())
    unknowns = told["conformance"]["birth_package"]["unknowns"]
    found = [u for u in unknowns if u["field"] == "packaging.dependency_lock"]
    return found[0] if found else None


def test_a_service_without_a_lock_is_told_who_supplies_it(built, service, tmp_path):
    (service / "uv.lock").unlink()
    code, report, _ = _closure(built.store, service, tmp_path / "out", built.package)
    assert code == 0, report
    told = _open_lock(tmp_path / "out")
    assert told is not None
    for words in ("uv.lock", "The product supplies it", "The compiler writes none"):
        assert words in told["reason"]
    assert _joined(tmp_path / "out/conformance").lock is None
    assert not [*(tmp_path / "out").rglob("uv.lock"), *service.rglob("uv.lock")]
    assert _open_lock(built.out) is None


# ── what is refused ──────────────────────────────────────────────────────────


def _refused(report: dict[str, Any]) -> list[dict[str, str]]:
    return [r for r in report["diagnostics"]["refusals"] if r["stage"] == "lock"]


def _close(built: Locked, root: Path, commit: str, out: Path) -> dict[str, Any]:
    product = sdp.Product(root, commit, "example/order-service", None)
    code, report, _ = Case(product, built.store, (built.package,)).run(
        "birth-closure", out
    )
    assert code == 2, report
    return report


@pytest.mark.parametrize("at_commit", [True, False], ids=["other bytes", "not in it"])
def test_a_lock_the_commit_does_not_hold_is_refused(
    built, service, tmp_path, at_commit
):
    if not at_commit:
        (service / "uv.lock").unlink()
    commit = sdp.commit(service)
    (service / "uv.lock").write_bytes(built.lock + b"# edited\n")
    (told,) = _refused(_close(built, service, commit, tmp_path / "out"))
    assert told["code"] == "source_differs_from_revision"
    assert told["field"] == "uv.lock"


def test_a_lock_only_the_commit_holds_is_refused(built, service, tmp_path):
    commit = sdp.commit(service)
    (service / "uv.lock").unlink()
    (told,) = _refused(_close(built, service, commit, tmp_path / "out"))
    assert told["code"] == "source_differs_from_revision"
    assert commit in told["detail"]


@pytest.mark.parametrize(
    ("edit", "code", "words"),
    [
        (
            lambda t: t.replace('version = "1.2.0"', 'version = "1.3.0"'),
            "dependency_lock_holds_another_version",
            "compiled against example-pricing 1.2.0 and the lock holds 1.3.0",
        ),
        (
            lambda t: t.replace('name = "example-pricing"', 'name = "other"'),
            "dependency_lock_holds_another_version",
            "the lock holds none",
        ),
        (lambda t: t + "[[", "dependency_lock_not_readable", "not readable"),
        (
            lambda t: "version = 1\npackage = 3\n",
            "dependency_lock_not_readable",
            "not a list of tables",
        ),
    ],
    ids=["another version", "not held", "no TOML", "no packages"],
)
def test_a_lock_that_does_not_hold_what_was_compiled_against_is_refused(
    built, service, tmp_path, edit: Callable[[str], str], code, words
):
    (service / "uv.lock").write_text(edit(built.lock.decode()))
    status, report, _ = _closure(built.store, service, tmp_path / "out", built.package)
    assert status == 2
    (told,) = _refused(report)
    assert told["code"] == code
    assert words in told["detail"]
    assert not (tmp_path / "out/conformance").exists()


def test_a_version_is_compared_as_a_build_writes_it():
    def refused(declared: str, locked: str) -> bool:
        raw = f'[[package]]\nname = "Example_Pricing"\nversion = "{locked}"\n'.encode()
        committed: Any = SimpleNamespace(blob=lambda _: raw, paths=lambda *_: ())
        record = {"distribution": {"name": "example-pricing", "version": declared}}
        found = lock_refusals(raw, committed=committed, commit="c", consumed=[record])
        return bool(found)

    assert not refused("1.0-rc.1", "1.0rc1")
    assert not refused("v1.0.post-2", "1.0.post2")
    assert refused("1.0rc1", "1.0")


def test_a_lock_that_is_no_text_is_refused_when_the_package_is_built(
    built, service, tmp_path
):
    (service / "uv.lock").write_bytes(b"\xff\xfe")
    with pytest.raises(InvalidSpec, match="uv.lock is not a text file"):
        with_product_lock({"artifacts": []}, "b", service)
    product = sdp.Product(service, "", "example/order-service", None)
    code, report, _ = Case(product, built.store, (built.package,)).run(
        "package-build", tmp_path / "out"
    )
    assert code == 2 and "uv.lock is not a text file" in report["message"]


# ── nothing takes the lock for compiler output ───────────────────────────────


def test_no_report_lists_the_lock_as_generated(built, service, tmp_path):
    product = sdp.Product(service, "", "example/order-service", None)
    case = Case(product, built.store, (built.package,))
    code, report, _ = case.run("package-build", tmp_path / "with")
    assert code == 0 and report["product_supplied"] == ["uv.lock"]
    (service / "uv.lock").unlink()
    _, bare, _ = case.run("package-build", tmp_path / "without")
    assert report["generated"] == bare["generated"]
    assert "product_supplied" not in bare
    evidence = (built.out / "conformance/subject-evidence.json").read_text()
    assert "uv.lock" not in evidence
    receipt = (
        built.out / "conformance/package/evidence/compilation-receipt.yaml"
    ).read_text()
    assert "uv.lock" not in str(yaml.safe_load(receipt).get("uncompiled_files"))


def test_a_lock_the_build_does_not_judge_is_still_copied(built, service, tmp_path):
    """A product builds once against a new package before it can lock again."""
    stale = built.lock.replace(b'version = "1.2.0"', b'version = "1.1.0"')
    (service / "uv.lock").write_bytes(stale)
    product = sdp.Product(service, "", "example/order-service", None)
    code, _, _ = Case(product, built.store, (built.package,)).run(
        "package-build", tmp_path / "out"
    )
    assert code == 0
    assert (tmp_path / "out/package/uv.lock").read_bytes() == stale


def test_the_package_of_a_dependency_does_not_hold_its_lock(built, tmp_path):
    def files(out: Path) -> dict[str, bytes]:
        found = [p for p in out.rglob("*") if p.is_file()]
        return {p.relative_to(out).as_posix(): p.read_bytes() for p in found}

    product = sl.write(sl.Layer("alpha", own=1, limit=30), tmp_path / "a", built.store)
    case = Case(product, built.store)
    assert case.run("package-build", tmp_path / "bare")[0] == 0
    (product.root / "uv.lock").write_bytes(built.lock)
    assert case.run("package-build", tmp_path / "locked")[0] == 0
    assert files(tmp_path / "locked") == files(tmp_path / "bare")


# ── a package an earlier command recorded ────────────────────────────────────


@pytest.mark.parametrize("change", ["edited", "gone", "new"])
def test_a_recorded_package_of_another_lock_is_not_used(
    built, service, tmp_path, change
):
    lock = service / "uv.lock"
    if change == "new":
        lock.unlink()
    product = sdp.Product(service, sdp.commit(service), "example/order-service", None)
    held = Case(product, built.store, (built.package,)).recorded(tmp_path)
    if change == "gone":
        lock.unlink()
    else:
        lock.write_bytes(built.lock + b"# again\n")
    code, report = held.close(tmp_path / "out")
    assert code == 2
    assert "predecessor_stale" in str(report["diagnostics"])
    assert "product/uv.lock" in str(report["diagnostics"])


# ── executed by l9-conformance ───────────────────────────────────────────────


def test_the_runner_takes_the_lock_as_part_of_the_package(runner, built, tmp_path):
    receipt = _judge(runner, tmp_path / "work", built.out, built.service)
    assert "refused" not in receipt, receipt
    assert set(_verdicts(receipt)[1].values()) == {"pass"}
    shutil.copytree(built.out, tmp_path / "out")
    lock = tmp_path / "out/conformance/package/uv.lock"
    lock.write_bytes(lock.read_bytes() + b"\n")
    receipt = _judge(runner, tmp_path / "again", tmp_path / "out", built.service)
    assert "uv.lock" in str(receipt["refused"])


# ── audit of CORE-SERVICE-TREE: a version is not a text ──────────────────────


def _judged(declared: str, locked: str) -> list[str]:
    raw = f'[[package]]\nname = "example-pricing"\nversion = "{locked}"\n'.encode()
    committed: Any = SimpleNamespace(blob=lambda _: raw, paths=lambda *_: ())
    record = {"distribution": {"name": "example-pricing", "version": declared}}
    found = lock_refusals(raw, committed=committed, commit="c", consumed=[record])
    return [refusal.code for refusal in found]


@pytest.mark.parametrize(
    ("declared", "locked"),
    [
        ("2027.01.01", "2027.1.1"),
        ("1.0-1", "1.0.post1"),
        ("1.0.rev2", "1.0.post2"),
        ("1.0.dev", "1.0.dev0"),
        ("1.0a", "1.0a0"),
    ],
    ids=["date", "post without a word", "rev", "dev without a number", "alpha too"],
)
def test_the_version_a_lock_writes_for_a_declared_one_is_that_version(declared, locked):
    """F301-1. uv writes the second form for the first, so locking again never ends the refusal."""
    assert _judged(declared, locked) == []


@pytest.mark.parametrize(
    ("declared", "locked"),
    [
        ("2027.01.01", "2027.1.11"),
        ("2027.01.10", "2027.1.1"),
        ("1.0-1", "1.0"),
        ("1.0.dev", "1.0"),
        ("1.0a", "1.0b0"),
    ],
)
def test_another_version_stays_another_version(declared, locked):
    """The other side of F301-1."""
    assert _judged(declared, locked) == ["dependency_lock_holds_another_version"]
