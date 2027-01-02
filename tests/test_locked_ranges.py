"""A lock holds what the product declares, versions included (LOCK-RANGE).

The locks are short, in the form ``uv lock`` writes: an edge names its version only where the lock holds several, an
extra a distribution does not have stands in ``requires-dist`` alone, and a requirement whose marker the supported
interpreters exclude has no edge.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import yaml
from packaging.markers import Marker
from test_consumed_package_commands import _locked
from test_product import _canonical_authority_store
from test_service_closure import _closure, _provider
from test_service_deploy import LOCK
from test_stage_handover import Case

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes import node_deploy
from l9_semantic_compiler.passes.locked_ranges import applies, range_problems
from l9_semantic_compiler.product import service_lock

HASH = "sha256:" + "a" * 64
PYTHON = (3, 12)
WINDOWS, NOT_WINDOWS = "sys_platform == 'win32'", "sys_platform != 'win32'"
ARM, NOT_ARM = "platform_machine == 'arm64'", "platform_machine != 'arm64'"
OUTSIDE = "outside the declared range"


def _lock(
    edges: list[str], held: list[str], recorded: str = "", more: str = ""
) -> bytes:
    """*edges* are the inner text of each edge of the product, *held* the versions of ``click``."""
    packages = "".join(
        f'\n[[package]]\nname = "click"\nversion = "{v}"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        for v in held
    )
    return (
        'version = 1\nrequires-python = ">=3.12"\n\n[[package]]\nname = "node"\nversion = "0.1.0"\n'
        'source = { virtual = "." }\n'
        f"dependencies = [{', '.join('{ ' + e + ' }' for e in edges)}]\n{more}\n"
        f"[package.metadata]\nrequires-dist = [{recorded}]\n{packages}"
    ).encode()


def _told(lock: bytes, *declared: str, extras: tuple[str, ...] = ()) -> list[str]:
    found = range_problems(
        lock,
        distribution_name="node",
        extras=extras,
        requirements=declared,
        python=PYTHON,
    )
    return [p.text() for p in found]


CLICK = 'name = "click"'
ONE = _lock([CLICK], ["8.5.1"])


def _edge(version: str, marker: str) -> str:
    return f'{CLICK}, version = "{version}", marker = "{marker}"'


FORK = _lock([_edge("8.0.4", WINDOWS), _edge("8.5.1", NOT_WINDOWS)], ["8.0.4", "8.5.1"])
MACHINES = _lock([_edge("8.0.4", ARM), _edge("8.5.1", NOT_ARM)], ["8.0.4", "8.5.1"])
PARTLY = _lock([_edge("8.0.4", ARM), _edge("8.5.1", NOT_WINDOWS)], ["8.0.4", "8.5.1"])


# ── a correct lock ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("lock", "declared"),
    [
        (ONE, ["click"]),
        (ONE, ["Click>=8"]),
        (ONE, ["click (>=8,)"]),
        (ONE, ["click>=8", "click<9"]),
        (ONE, ["click==8.05.1.0"]),
        (ONE, ["click===8.5.1"]),
        (ONE, ["click @ git+https://example.invalid/click.git@v8"]),
        (_lock([CLICK], ["9.0rc1"]), ["click>=8"]),
        (
            ONE,
            ["click<8 ; python_version < '3.9'", "click>=8 ; python_version >= '3.9'"],
        ),
        (_lock([f'{CLICK}, marker = "{WINDOWS}"'], ["8.5.1"]), [f"click ; {WINDOWS}"]),
        (FORK, [f"click<8.1 ; {WINDOWS}", f"click>=8.1 ; {NOT_WINDOWS}"]),
        (MACHINES, [f"click<8.1 ; {ARM}", f"click>=8.1 ; {NOT_ARM}"]),
        (_lock([f'{CLICK}, extra = ["a-b"]'], ["8.5.1"]), ["click[A_b]>=8"]),
        (
            _lock([CLICK], ["8.5.1"], '{ name = "click", extras = ["nope"] }'),
            ["click[nope]>=8"],
        ),
    ],
    ids=[
        *("no range", "a range", "a range in brackets", "two ranges"),
        *("another spelling", "the same text", "an address", "a pre-release"),
        *("markers on python", "not installed here", "two platforms", "two machines"),
        *("an extra", "an extra it does not have"),
    ],
)
def test_a_lock_that_was_made_for_the_declaration_is_taken(lock, declared):
    assert _told(lock, *declared) == []


# ── every other one ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("lock", "declared", "named", "held", "reason"),
    [
        (ONE, ["click>=9"], "click>=9", "8.5.1", OUTSIDE),
        (ONE, ["click (>=9)"], "click (>=9)", "8.5.1", OUTSIDE),
        # One machine would fit. The other version is installed on each.
        (PARTLY, ["click<8.1"], "click<8.1", "8.0.4, 8.5.1", OUTSIDE),
        (ONE, ["click>=8", "click<8.5"], "click<8.5", "8.5.1", OUTSIDE),
        (ONE, ["click==8.5.1rc1"], "click==8.5.1rc1", "8.5.1", OUTSIDE),
        (_lock([CLICK], ["9.0rc1"]), ["click<9"], "click<9", "9.0rc1", OUTSIDE),
        (ONE, [f"click<8 ; {NOT_WINDOWS}"], "click<8", "8.5.1", OUTSIDE),
        (FORK, ["click<8.1"], "click<8.1", "8.5.1", OUTSIDE),
        (MACHINES, ["click>=9"], "click>=9", "8.0.4, 8.5.1", OUTSIDE),
        (ONE, [f"click<8 ; {ARM}"], "click<8", "8.5.1", "cannot be decided"),
        (ONE, ["click>=8 ; nonsense"], None, None, None),
        (ONE, ["click>=9 ; nonsense"], "click>=9", "8.5.1", "cannot be decided"),
        (ONE, ["h11"], "h11", "no version", "would not install it"),
        (
            _lock([f'{CLICK}, marker = "{WINDOWS}"'], ["8.5.1"]),
            ["click>=8"],
            *("click>=8", "no version", "would not install it"),
        ),
        (ONE, ["click[colour]>=8"], "click[colour]", "8.5.1", "extra colour"),
        (ONE, ["click=>8"], "click=>8", "8.5.1", "not one of PEP 440"),
        (_lock([CLICK], ["latest"]), ["click>=8"], "click>=8", "latest", "PEP 440"),
        (ONE, ["-r more.txt"], "-r more.txt", "no version", "not readable"),
    ],
)
def test_what_the_lock_does_not_hold_is_named(lock, declared, named, held, reason):
    told = _told(lock, *declared)
    if named is None:
        assert (
            told == []
        )  # every version the lock can give is inside, so the marker decides nothing
        return
    (text,) = told
    for words in (named, f"the lock holds {held}:", reason):
        assert words in text


def test_the_ranges_of_an_installed_extra_are_judged_and_no_others():
    more = f"\n[package.optional-dependencies]\nserver = [{{ {CLICK} }}]\n"
    lock = _lock([], ["8.5.1"], more=more)
    assert _told(lock, "click>=8", extras=("server",)) == []
    assert OUTSIDE in _told(lock, "click>=9", extras=("server",))[0]
    assert "would not install it" in _told(lock, "click>=8")[0]


def test_a_lock_of_another_product_holds_nothing():
    other = ONE.replace(b'"node"', b'"other"')
    # A distribution of the same name from an index is not the product.
    index = ONE.replace(b'virtual = "."', b'registry = "https://pypi.org/simple"')
    for lock in (other, index):
        (text,) = _told(lock, "click")
        assert "as its own project" in text


# ── markers ──────────────────────────────────────────────────────────────────

ENVIRONMENT = {
    "python_version": "3.12",
    "sys_platform": "linux",
    "os_name": "posix",
    "platform_system": "Linux",
    "platform_python_implementation": "CPython",
    "implementation_name": "cpython",
}


@pytest.mark.parametrize(
    "marker",
    [
        "python_version >= '3.9'",
        "python_version < '3.9'",
        "'3.13' > python_version",
        "python_version ~= '3.10'",
        "python_full_version < '3.13'",
        "python_full_version >= '3.12'",
        "python_full_version == '3.11.*'",
        "python_full_version != '3.12.*'",
        "sys_platform == 'linux'",
        'sys_platform != "linux"',
        "'linux' == sys_platform",
        "sys_platform in 'linux darwin'",
        "sys_platform not in 'win32 cygwin'",
        "os_name == 'nt' or platform_system == 'Linux'",
        "os_name == 'nt' and platform_system == 'Linux'",
        "os_name == 'nt' and os_name == 'posix' or python_version > '3'",
        "os_name == 'nt' and (os_name == 'posix' or python_version > '3')",
        "implementation_name == 'pypy'",
        "platform_python_implementation != 'PyPy'",
    ],
)
def test_a_decided_marker_is_what_the_library_says(marker):
    said = {
        Marker(marker).evaluate({**ENVIRONMENT, "python_full_version": f"3.12.{n}"})
        for n in (0, 4, 16)
    }
    assert said == {applies(marker, PYTHON)}


@pytest.mark.parametrize(
    ("marker", "answer"),
    [
        (ARM, None),
        (f"{ARM} or os_name == 'posix'", True),
        (f"{ARM} or os_name == 'nt'", None),
        (f"{ARM} and os_name == 'nt'", False),
        (f"{ARM} and os_name == 'posix'", None),
        (f"os_name == 'nt' or {ARM}", None),
        ("platform_machine not in 'arm64'", None),
        ("python_full_version == '3.12.4'", None),
        ("python_full_version >= '3.12.4'", None),
        ("extra == 'dev'", None),
        ("sys_platform < 'linux'", None),
        ("'lin' in sys_platform", None),
        ("os_name == ", None),
        ("os_name == 'posix' os_name", None),
        ("(os_name == 'posix'", None),
        ("'posix' == 'posix'", None),
        ("os_name not 'posix'", None),
        ("?", None),
        (None, True),
    ],
)
def test_what_depends_on_the_machine_is_not_decided(marker, answer):
    assert applies(marker, PYTHON) is answer


# ── the products ─────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


def _silent(r: dict[str, Any]) -> None:
    """A service without a construction graph has no image."""
    del r["node_runtime"]


@pytest.mark.parametrize("edit", [None, _silent], ids=["with an image", "without one"])
def test_a_service_with_a_lock_for_another_range_gets_no_closure(store, tmp_path, edit):
    package = _provider(store, tmp_path)
    root = shs.write_conforming_service(tmp_path / "s", store, edit_spec=edit)
    (root / "uv.lock").write_text(LOCK)
    assert _closure(store, root, tmp_path / "right", package)[0] == 0
    (root / "uv.lock").write_text(LOCK.replace("0.58.0", "0.29.0"))
    code, report, _ = _closure(store, root, tmp_path / "wrong", package)
    assert code == 2
    (told,) = report["diagnostics"]["refusals"]
    assert told["code"] == "dependency_lock_outside_the_declared_range"
    assert "'uvicorn>=0.30' is declared and the lock holds 0.29.0" in told["detail"]
    assert not (tmp_path / "wrong/conformance").exists()


def _node(root: Path, store: Path) -> Path:
    with contextlib.redirect_stdout(io.StringIO()):
        return _locked(sbn.write_product(root, "orders"), root, store)


def _node_lock(root: Path, **versions: str) -> str:
    """A lock of the node with the lowest version of each declared range, or the one that is given."""
    packaging = yaml.safe_load((root / "repository-spec.yaml").read_text())["packaging"]
    names = {}
    for requirement in packaging["runtime_dependencies"]:
        name, version = requirement.replace("==", ">=").split(">=")
        names[name] = versions.get(name, version)
    edges = ", ".join(f'{{ name = "{n}" }}' for n in names)
    text = (
        f'version = 1\n[[package]]\nname = "{packaging["distribution_name"]}"\n'
        f'source = {{ editable = "." }}\ndependencies = [{edges}]\n'
    )
    for name, version in names.items():
        text += (
            f'[[package]]\nname = "{name}"\nversion = "{version}"\n'
            'source = { registry = "https://pypi.org/simple" }\n'
            f'wheels = [{{ url = "https://files.example/w.whl", hash = "{HASH}" }}]\n'
        )
    return text


def _build(root: Path, out: Path) -> tuple[int, dict[str, Any]]:
    printed = io.StringIO()
    argv = ["node-build", "--source-root", str(root), "--output-dir", str(out)]
    with contextlib.redirect_stdout(printed):
        code = main([*argv, "--target-binding", sbn.BINDING])
    return code, yaml.safe_load(printed.getvalue())


def test_a_node_with_a_lock_for_another_range_is_refused(store, tmp_path):
    root = _node(tmp_path / "n", store)
    (root / "uv.lock").write_text(_node_lock(root))
    code, report = _build(root, tmp_path / "right")
    assert code == 0, report
    assert (tmp_path / "right/node/Dockerfile").is_file()
    (root / "uv.lock").write_text(_node_lock(root, fastapi="0.100.0"))
    code, report = _build(root, tmp_path / "wrong")
    assert code == 2
    assert (
        "'fastapi>=0.115.0' is declared and the lock holds 0.100.0"
        in (report["message"])
    )
    assert len(report["diagnostics"]["problems"]) == 1


def _files(out: Path) -> dict[str, bytes]:
    found = [p for p in sorted(out.rglob("*")) if p.is_file()]
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in found}


def test_a_product_with_a_right_lock_keeps_its_bytes(store, tmp_path, monkeypatch):
    """Built as it is, and with the comparison taken out."""
    package = _provider(store, tmp_path)
    service = shs.write_conforming_service(tmp_path / "s", store)
    (service / "uv.lock").write_text(LOCK)
    product = sdp.Product(service, sdp.commit(service), "example/order-service", None)
    case = Case(product, store, (package,))
    node = _node(tmp_path / "n", store)
    (node / "uv.lock").write_text(_node_lock(node))

    def built(at: Path) -> tuple[dict[str, bytes], dict[str, bytes]]:
        assert case.run("birth-closure", at / "s")[0] == 0
        assert _build(node, at / "n")[0] == 0
        return _files(at / "s"), _files(at / "n")

    here = built(tmp_path / "here")
    assert json.loads(here[0]["birth-requirements.json"])
    for module in (node_deploy, service_lock):
        monkeypatch.setattr(module, "range_problems", lambda *_, **__: [])
    assert built(tmp_path / "there") == here
