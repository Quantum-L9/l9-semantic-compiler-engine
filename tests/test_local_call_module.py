"""The module a conformance case calls, written by ``local-call-module`` (docs/adr/0041).

Documents only: nothing is built. ``tests/test_local_call_module_closure.py`` closes a product whose cases call
the written module.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_dependency_product as sdp
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.local_call_module import FIELD, SCHEMA

PACKAGE = sdp.PACKAGE
MODULE = f"src/{PACKAGE}/plain_calls.py"
DECLARED = {"schema": SCHEMA, "path": MODULE}
READS_ONLY = ("coverage_judge", "recheck", "audit_unit")


def behavior(surface: str) -> dict[str, Any]:
    """The carried judgment as the behavior of *surface*. Its identity says which surface answered."""
    document = sbd.document("coverage_judge")
    document["contract"]["ref"] = f"example.behavior/{surface.replace('_', '-')}@1"
    document["operation"]["ref"] = surface
    identity = document["steps"][0]["derive"]["value"]["of"]["record"]
    identity["semantics"] = {"const": surface}
    return document


def _reads_a_context(document: dict[str, Any]) -> None:
    document["inputs"][0].update({"from": "context", "path": ["requirement_id"]})


# ── what is declared, and what is written ────────────────────────────────────


class Product:
    """The documents the command reads, without a lock or a build."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.behaviors = {s: behavior(s) for s in READS_ONLY}
        self.bare: list[str] = []
        self.repository: dict[str, Any] = {
            FIELD: dict(DECLARED),
            "packaging": copy.deepcopy(sdp.PACKAGING),
        }

    def save(self) -> None:
        raw = {
            s: yaml.safe_dump(d, sort_keys=False).encode()
            for s, d in self.behaviors.items()
        }
        refs = {
            s: d["contract"]["ref"]
            if isinstance(d["contract"], dict)
            else f"example.behavior/{s}@1"
            for s, d in self.behaviors.items()
        }
        for surface, content in raw.items():
            path = self.root / sbd.contract_path(surface)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.repository["source_surfaces"] = {
            "authoritative": {
                "compiler_domain": [
                    {
                        "path": sbd.contract_path(s),
                        "semantic_role": "behavior_contract",
                        "coordinate": refs[s],
                    }
                    for s in raw
                ]
            }
        }
        topology = {
            "contracts": {
                "behavior": [
                    {
                        "ref": refs[s],
                        "digest": "sha256:" + hashlib.sha256(c).hexdigest(),
                    }
                    for s, c in raw.items()
                ]
            },
            "interfaces": {
                "public_programmatic_surfaces": [
                    *({"id": s} for s in self.bare),
                    *({"id": s, "behavior_contract_ref": r} for s, r in refs.items()),
                ]
            },
        }
        for name, document in (
            ("product-topology", topology),
            ("repository-spec", self.repository),
        ):
            (self.root / f"{name}.yaml").write_text(yaml.safe_dump(document))

    @property
    def file(self) -> Path:
        return self.root / MODULE


@pytest.fixture
def product(tmp_path: Path) -> Product:
    return Product(tmp_path)


def _run(product: Product, capsys, *extra: str) -> tuple[int, dict[str, Any]]:
    product.save()
    return _command(product, capsys, *extra)


def _command(product: Product, capsys, *extra: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(["local-call-module", "--source-root", str(product.root), *extra])
    return code, yaml.safe_load(capsys.readouterr().out)


def _functions(product: Product) -> list[str]:
    tree = ast.parse(product.file.read_text())
    return [
        n.name
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def test_one_function_for_each_surface_and_the_same_bytes_again(product, capsys):
    code, said = _run(product, capsys)
    assert (code, said["status"], said["written"]) == (0, "current", True)
    assert said["callables"] == {s: f"{PACKAGE}.plain_calls:{s}" for s in READS_ONLY}
    assert said["not_written"] == {} and _functions(product) == list(READS_ONLY)
    first = product.file.read_bytes()
    code, said = _run(product, capsys)
    assert (code, said["written"]) == (0, False)
    assert product.file.read_bytes() == first
    assert _run(product, capsys, "--check")[0] == 0


def test_what_is_written_is_plain_and_passes_the_checks_of_a_born_repository(
    product, capsys
):
    _run(product, capsys)
    functions = [
        n
        for n in ast.parse(product.file.read_text()).body
        if isinstance(n, ast.FunctionDef)
    ]
    # A behavior without a port is a plain function, so its call is one too.
    assert len(functions) == len(READS_ONLY)
    (product.root / "ruff.toml").write_text(
        'line-length = 100\ntarget-version = "py312"\n'
        '[lint]\nselect = ["E", "F", "B", "I", "UP"]\nignore = ["E501"]\n'
    )
    for command in (["check"], ["format", "--check"]):
        ran = subprocess.run(
            [sys.executable, "-m", "ruff", *command, "--no-cache", MODULE],
            cwd=product.root,
            capture_output=True,
            text=True,
            check=False,
        )
        assert ran.returncode == 0, ran.stdout + ran.stderr


def test_a_surface_that_is_not_determined_is_named_and_the_others_are_written(
    product, capsys
):
    product.behaviors["bump_counter"] = sbd.document("bump_counter")
    _reads_a_context(product.behaviors["recheck"])
    product.behaviors["audit_unit"]["contract"]["status"] = "candidate"
    product.bare = ["tally"]
    code, said = _run(product, capsys)
    assert code == 0 and _functions(product) == ["coverage_judge"]
    reasons = said["not_written"]
    assert set(reasons) == {"bump_counter", "recheck", "audit_unit", "tally"}
    assert "calls a port" in reasons["bump_counter"]
    assert sbd.STORE_PORT in reasons["bump_counter"]
    assert "reads a context" in reasons["recheck"]
    assert "not authoritative" in reasons["audit_unit"]
    assert "names no behavior contract" in reasons["tally"]


@pytest.mark.parametrize(
    "name", ["class", "a-b", "_package", "Any", "__x__", "\ufb01nd"]
)
def test_an_id_that_is_no_name_here_is_named_and_the_others_are_written(
    product, capsys, name
):
    product.behaviors[name] = behavior(name)
    product.behaviors[name]["contract"]["ref"] = "example.behavior/odd@1"
    code, said = _run(product, capsys)
    assert code == 0 and _functions(product) == list(READS_ONLY)
    assert "cannot be the name of a function" in said["not_written"][name]


def test_an_edited_module_is_not_current_and_is_written_again(product, capsys):
    _run(product, capsys)
    good = product.file.read_bytes()
    product.file.write_bytes(good.replace(b"answer.value}", b"None}", 1))
    code, said = _run(product, capsys, "--check")
    assert (code, said["status"], said["path"]) == (1, "stale", MODULE)
    assert (said["missing"], said["no_longer"]) == ([], [])
    assert product.file.read_bytes() != good, "a check writes nothing"
    assert _run(product, capsys)[0] == 0 and product.file.read_bytes() == good


def test_an_outdated_module_names_what_it_lacks_and_what_is_gone(product, capsys):
    _run(product, capsys)
    del product.behaviors["recheck"]
    product.behaviors["judge_lot"] = behavior("judge_lot")
    code, said = _run(product, capsys, "--check")
    assert (code, said["status"]) == (1, "stale")
    assert (said["missing"], said["no_longer"]) == (["judge_lot"], ["recheck"])


def test_a_surface_that_begins_to_call_a_port_leaves_the_module(product, capsys):
    _run(product, capsys)
    product.behaviors["recheck"] = {
        **sbd.document("bump_counter"),
        "contract": product.behaviors["recheck"]["contract"],
    }
    code, said = _run(product, capsys, "--check")
    assert (code, said["no_longer"]) == (1, ["recheck"])
    assert "calls a port" in said["not_written"]["recheck"]


def test_a_module_that_is_not_there_is_not_current(product, capsys):
    code, said = _run(product, capsys, "--check")
    assert (code, said["missing"]) == (1, list(READS_ONLY))
    assert not product.file.exists()


@pytest.mark.parametrize("extra", [(), ("--check",)])
def test_a_file_somebody_wrote_is_refused_and_never_replaced(product, capsys, extra):
    product.file.parent.mkdir(parents=True)
    product.file.write_text("def coverage_judge(request): ...\n")
    code, said = _run(product, capsys, *extra)
    assert (code, said["diagnostics"]["path"]) == (2, MODULE)
    assert product.file.read_text() == "def coverage_judge(request): ...\n"


def test_a_product_that_declares_none_has_none(product, capsys):
    del product.repository[FIELD]
    assert _run(product, capsys) == (0, {"status": "none_declared"})
    assert not product.file.exists()


REFUSED: dict[str, tuple[Callable[[Product], Any], str]] = {
    "another schema": (
        lambda p: p.repository[FIELD].update(schema="l9.local-call-module/v2"),
        "declares schema",
    ),
    "a key nobody knows": (
        lambda p: p.repository[FIELD].update(surfaces=["recheck"]),
        "declares schema",
    ),
    "a path outside": (
        lambda p: p.repository[FIELD].update(path="src/../../calls.py"),
        "outside the product",
    ),
    "a path no package ships": (
        lambda p: p.repository[FIELD].update(path="tools/calls.py"),
        "no module of a package the product ships",
    ),
    "the package itself": (
        lambda p: p.repository[FIELD].update(path=f"src/{PACKAGE}/__init__.py"),
        "no module of a package the product ships",
    ),
    "no package": (
        lambda p: p.repository.pop("packaging"),
        "needs packaging.import_package",
    ),
    "no surface that reads the request only": (
        lambda p: [_reads_a_context(d) for d in p.behaviors.values()],
        "there is no module to write",
    ),
}


@pytest.mark.parametrize("name", REFUSED)
def test_a_declaration_that_gives_no_module_is_refused(product, capsys, name):
    change, reason = REFUSED[name]
    change(product)
    code, said = _run(product, capsys)
    assert code == 2 and reason in said["message"]
    assert not product.file.exists()


def test_a_contract_that_changed_after_the_topology_is_refused_not_left_out(
    product, capsys
):
    product.save()
    path = product.root / sbd.contract_path("recheck")
    path.write_text(path.read_text() + "\n")
    capsys.readouterr()
    code = main(["local-call-module", "--source-root", str(product.root)])
    said = yaml.safe_load(capsys.readouterr().out)
    assert code == 2 and said["typed_failure"].endswith("/REVISION_MISMATCH")
    assert not product.file.exists()


@pytest.mark.parametrize("extra", [(), ("--check",)])
@pytest.mark.parametrize("member", ["unresolved", "inputs", "ports"])
def test_a_contract_that_lacks_a_member_is_refused_and_named(
    product, capsys, member, extra
):
    """Audit F284-1. Exit 1 would say that the module is not current, and a traceback says neither."""
    del product.behaviors["recheck"][member]
    code, said = _run(product, capsys, *extra)
    assert (code, said["status"]) == (2, "refused")
    assert "recheck" in str(said)
    assert not product.file.exists()


def test_a_folder_that_leads_out_of_the_product_is_refused(product, capsys, tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    product.file.parent.parent.mkdir(parents=True)
    product.file.parent.symlink_to(outside, target_is_directory=True)
    code, said = _run(product, capsys)
    assert code == 2 and "outside the product" in said["message"]
    assert list(outside.iterdir()) == []


SHAPES: dict[str, tuple[Callable[[dict[str, Any]], Any], str]] = {
    "contract is a text": (lambda d: d.update(contract="x"), "contract.status"),
    "no status": (lambda d: d["contract"].pop("status"), "contract.status"),
    "unresolved is null": (lambda d: d.update(unresolved=None), "unresolved"),
    "an input without from": (lambda d: d["inputs"][0].pop("from"), "inputs"),
    "an input is a text": (lambda d: d.update(inputs=["subject"]), "inputs"),
    "ports is a mapping": (lambda d: d.update(ports={}), "ports"),
    "a port without its ref": (lambda d: d.update(ports=[{}]), "ports"),
}


@pytest.mark.parametrize("extra", [(), ("--check",)])
@pytest.mark.parametrize("name", SHAPES)
def test_a_member_of_another_shape_is_refused_and_named(product, capsys, name, extra):
    change, member = SHAPES[name]
    change(product.behaviors["recheck"])
    code, said = _run(product, capsys, *extra)
    assert (code, said["status"]) == (2, "refused")
    assert said["diagnostics"]["surface"] == "recheck"
    assert said["diagnostics"]["members"] == [member]
    assert not product.file.exists()


ENTRIES: dict[str, tuple[Any, str]] = {
    "no mapping": ("recheck", "[3] is not a mapping with an id"),
    "null": (None, "[3] is not a mapping with an id"),
    "no id": ({"contract_ref": "x"}, "[3] is not a mapping with an id"),
    "an id that is no text": ({"id": 7}, "[3] is not a mapping with an id"),
    "an id twice": ({"id": "recheck"}, "[3] repeats the id recheck"),
}


@pytest.mark.parametrize("extra", [(), ("--check",)])
@pytest.mark.parametrize("name", ENTRIES)
def test_a_surface_entry_that_is_none_is_refused(product, capsys, name, extra):
    entry, reason = ENTRIES[name]
    product.save()
    path = product.root / "product-topology.yaml"
    topology = yaml.safe_load(path.read_text())
    topology["interfaces"]["public_programmatic_surfaces"].append(entry)
    path.write_text(yaml.safe_dump(topology))
    code, said = _command(product, capsys, *extra)
    assert (code, said["status"]) == (2, "refused")
    assert said["message"].endswith(reason)
    assert not product.file.exists()


@pytest.mark.parametrize(
    ("file", "at", "value"),
    [
        ("product-topology", (), ["x"]),
        ("repository-spec", (), ["x"]),
        ("product-topology", ("interfaces",), ["x"]),
        ("product-topology", ("interfaces", "public_programmatic_surfaces"), {"a": 1}),
        ("repository-spec", ("packaging",), "x"),
        ("repository-spec", ("packaging", "build_system"), "x"),
        ("repository-spec", ("packaging", "build_system", "package_dir"), "x"),
        ("repository-spec", ("packaging", "build_system", "package_dir"), {"": 1}),
        ("repository-spec", ("packaging", "build_system", "package_dir"), {"": None}),
        ("repository-spec", ("packaging", "build_system", "package_dir"), {1: "src"}),
        ("repository-spec", ("packaging", "build_system", "packages"), [1]),
        ("repository-spec", ("packaging", "import_package"), "no-name"),
    ],
)
def test_a_section_of_another_shape_is_refused(product, capsys, file, at, value):
    product.save()
    path = product.root / f"{file}.yaml"
    document = yaml.safe_load(path.read_text())
    held = document
    for name in at[:-1]:
        held = held[name]
    if at:
        held[at[-1]] = value
    path.write_text(yaml.safe_dump(document if at else value))
    code, said = _command(product, capsys, "--check")
    assert (code, said["status"]) == (2, "refused")


@pytest.mark.parametrize("extra", [(), ("--check",)])
@pytest.mark.parametrize("name", ["product-topology", "repository-spec"])
def test_a_specification_that_is_not_there_is_refused(product, capsys, name, extra):
    product.save()
    (product.root / f"{name}.yaml").unlink()
    code, said = _command(product, capsys, *extra)
    assert (code, said["status"]) == (2, "refused")
    assert said["diagnostics"]["missing"] == [f"{name}.yaml"]
