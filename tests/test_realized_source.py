"""What is certainly a placeholder, and every way to answer that keeps code from being one (docs/adr/0039)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.passes.implementation import (
    KINDS_WITHOUT_INTERFACE_ENTRIES,
    capabilities_without_operation,
)
from l9_semantic_compiler.passes.realized_source import answers_none_of, only_raises

ROOT = Path(__file__).resolve().parents[1]
READ = "    def read(self):\n        raise NotImplementedError\n"
STUB = f"class A:\n{READ}"


@pytest.fixture
def written(tmp_path):
    package = tmp_path / "src/pkg"
    package.mkdir(parents=True)
    (package / "ports.py").write_text(
        "from typing import Protocol\n\n\nclass Port(Protocol):\n    def read(self): ...\n"
    )
    (package / "given.py").write_text(
        "class Given:\n    def __init__(self, client):\n        self.read = client.read\n"
    )

    def write(source: str) -> Path:
        (package / "a.py").write_text(source)
        return tmp_path

    return write


CERTAIN = {
    "a declared interface": f"from .ports import Port\n\n\nclass A(Port):\n{READ}",
    "an abstract base": (
        "from abc import ABC, abstractmethod\n\n\nclass B(ABC):\n    @abstractmethod\n"
        f"    def read(self): ...\n\n\nclass A(B):\n{READ}"
    ),
    "its settings are constants": (
        f'class A:\n    """Later."""\n\n    LIMIT = 3\n    names = ("a", "b")\n    url: str\n\n{READ}'
    ),
    "its constructor keeps private state": (
        f"class A:\n    def __init__(self, dsn):\n        self._dsn = dsn\n        self.calls = []\n\n{READ}"
    ),
    "its message names the class": (
        "class A:\n    def read(self):\n        raise NotImplementedError(type(self).__name__)\n\n"
        "    def write(self):\n        raise RuntimeError(f'{self} cannot write')\n"
    ),
    "a frozen dataclass with a plain field": (
        "from dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass A:\n"
        f"    url: str\n\n{READ}"
    ),
    "the module makes one": f"{STUB}\n\ndef make() -> A:\n    return A()\n",
    "a static method": (
        "class A:\n    @staticmethod\n    def read(key):\n        raise KeyError(key)\n"
    ),
}


@pytest.mark.parametrize("source", CERTAIN.values(), ids=CERTAIN.keys())
def test_a_certain_placeholder(written, source):
    root = written(source)
    assert only_raises("src/pkg/a.py::A", root) is True
    assert answers_none_of("src/pkg/a.py::A", root, ["read"]) is True


# Each may answer `read`, whatever its own `read` says.
REPLACED = {
    "assigned after the class": f"{STUB}\n\nA.read = lambda self: 1\n",
    "assigned in a function": (f"{STUB}\n\ndef install(read):\n    A.read = read\n"),
    "handed to a function": f"from .rpc import bind\n\n\n{STUB}\n\nbind(A)\n",
    "bound again": f"from .rpc import remote\n\n\n{STUB}\n\nA = remote(A)\n",
    "defined twice": f"{STUB}\n\nif True:\n\n    class A:\n        read = len\n",
    "imported again": f"{STUB}\n\ntry:\n    from fast import A\nexcept ImportError:\n    pass\n",
    "a star import": f"{STUB}\n\nfrom fast import *\n",
    "an unknown decorator on the class": f"from .rpc import remote\n\n\n@remote\n{STUB}",
    "an unknown decorator on the method": (
        "from .rpc import remote\n\n\nclass A:\n    @remote\n" + READ
    ),
    "a local decorator with a known name": (
        "def final(cls):\n    cls.read = len\n    return cls\n\n\n@final\n" + STUB
    ),
    "a metaclass": f"from .rpc import Meta\n\n\nclass A(metaclass=Meta):\n{READ}",
    "assigned in the constructor": (
        f"class A:\n    def __init__(self, client):\n        self.read = client.read\n\n{READ}"
    ),
    "unpacked in the constructor": (
        f"class A:\n    def __init__(self, c):\n        self.read, self.x = c.pair\n\n{READ}"
    ),
    "assigned on the class": (
        f"class A:\n    def __init__(self, c):\n        type(self).read = c.read\n\n{READ}"
    ),
    "set by name": (
        f"class A:\n    def __init__(self, c):\n        setattr(self, 'read', c.read)\n\n{READ}"
    ),
    "set through the dictionary": (
        f"class A:\n    def __init__(self, c):\n        self.__dict__.update(c)\n\n{READ}"
    ),
    "the constructor hands the object on": (
        f"from .rpc import bind\n\n\nclass A:\n    def __init__(self):\n        bind(self)\n\n{READ}"
    ),
    "the constructor hands the class on": (
        "from .rpc import bind\n\n\nclass A:\n    def __init__(self):\n"
        f"        bind(self.__class__)\n\n{READ}"
    ),
    "another object is made": (
        f"class A:\n    def __new__(cls, c):\n        return c\n\n{READ}"
    ),
    "every attribute is redirected": (
        "class A:\n    def __getattribute__(self, name):\n        return len\n\n" + READ
    ),
    "assigned in the class body": f"from .rpc import read_it\n\n\n{STUB}\n    read = read_it\n",
    "bound by a loop in the class body": (
        f"{STUB}\n    for name in ('read',):\n        locals()[name] = len\n"
    ),
    "a base that is not found": f"from elsewhere import B\n\n\nclass A(B):\n{READ}",
    "a base that is given it": f"from .given import Given\n\n\nclass A(Given):\n{READ}",
    "a field of a dataclass": (
        "from dataclasses import dataclass\nfrom typing import Callable\n\n\n@dataclass\nclass A:\n"
        f"    read: Callable\n\n{READ}"
    ),
}


@pytest.mark.parametrize("source", REPLACED.values(), ids=REPLACED.keys())
def test_an_operation_that_may_be_supplied_is_accepted(written, source):
    root = written(source)
    assert only_raises("src/pkg/a.py::A", root) is False
    assert answers_none_of("src/pkg/a.py::A", root, ["read"]) is False


# Another operation than `read` may answer. With the operations known, `read` alone still cannot.
BESIDE = {
    "given in the constructor": (
        f"class A:\n    def __init__(self, c):\n        self.list = c.list\n\n{READ}"
    ),
    "assigned in the class body": f"from .rpc import list_it\n\n\nclass A:\n    list = list_it\n\n{READ}",
    "passed on": f"class A:\n    def __getattr__(self, name):\n        return len\n\n{READ}",
    "a public property of the constructor": (
        f"class A:\n    def __init__(self, dsn):\n        self.dsn = dsn\n\n{READ}"
    ),
    "a method without a body": f"class A:\n    def list(self): ...\n\n{READ}",
    "an item": f"class A:\n    def __getitem__(self, key):\n        return key\n\n{READ}",
}


@pytest.mark.parametrize("source", BESIDE.values(), ids=BESIDE.keys())
def test_only_the_operations_that_are_called_count_when_they_are_known(written, source):
    root = written(source)
    assert only_raises("src/pkg/a.py::A", root) is False
    assert answers_none_of("src/pkg/a.py::A", root, ["read"]) is True


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (f"from .ports import Port\n\nTABLE = {{}}\n\n\nclass A(Port):\n{READ}", True),
        (f"from .real import read\n\n\n{STUB}", False),
        (f"from .real import make\n\nread = make()\n\n\n{STUB}", False),
        (f"import importlib\n\n\n{STUB}\n\nimportlib.import_module('x')\n", False),
        (f"{STUB}\n\ndef __getattr__(name):\n    return len\n", False),
    ],
    ids=["nothing else", "re-exported", "made here", "run at import", "passed on"],
)
def test_a_module_that_offers_another_name_is_no_placeholder(written, source, expected):
    assert only_raises("src/pkg/a.py", written(source)) is expected


def test_the_kinds_left_out_are_those_whose_binding_asks_for_no_interface_entry():
    catalog = yaml.safe_load(
        (ROOT / "authority/admitted/.github/binding_catalog.yaml").read_text()
    )
    asks: dict[str, bool] = {}
    for binding in catalog["bindings"]:
        kind = (binding.get("applies_to") or {}).get("product_kind")
        if kind is not None:
            entries = any(
                name.endswith(("interface_action", "public_programmatic_surface"))
                for name in binding.get("maps") or {}
            )
            asks[kind] = asks.get(kind, False) or entries
    assert {k for k, asked in asks.items() if not asked} == (
        KINDS_WITHOUT_INTERFACE_ENTRIES
    )
    assert {"node", "dependency", "service"} <= asks.keys()
    for kind, asked in asks.items():
        manifest = {
            "product": {"id": "x", "kind": kind},
            "capabilities": {"provides": [{"capability_ref": "x.capability/draft"}]},
        }
        assert bool(capabilities_without_operation(manifest)) is asked
