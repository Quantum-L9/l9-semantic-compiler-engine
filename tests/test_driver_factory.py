"""Conformance driver factory as an explicit rehearsal input (ruling D2/D3), on a synthetic product.

Static checks only: the factory module is located and parsed, never imported here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.passes.driver_factory import resolve_driver_factory

FACTORY_SOURCE = (
    "def counter():\n    raise RuntimeError('never imported by the checker')\n"
)


def _product(tmp_path: Path, **structure) -> dict:
    harness = tmp_path / "src" / "counter_harness"
    harness.mkdir(parents=True)
    (harness / "__init__.py").write_text("")
    (harness / "driver.py").write_text(FACTORY_SOURCE)
    (tmp_path / "src" / "counter").mkdir()
    (tmp_path / "src" / "counter" / "driver.py").write_text(FACTORY_SOURCE)
    return {
        "packaging": {"build_system": {"package_dir": {"": "src"}}},
        "repository_structure": {
            "implementation_roots": ["src/"],
            "conformance_harness_roots": ["src/counter_harness/"],
            **structure,
        },
    }


def test_a_factory_under_a_harness_root_is_recorded_with_its_raw_digest(tmp_path):
    sys.modules.pop("counter_harness", None)
    record, refusals = resolve_driver_factory(
        "counter_harness.driver:counter", _product(tmp_path), tmp_path
    )
    assert refusals == []
    assert record == {
        "driver": "counter_harness.driver:counter",
        "module_path": "src/counter_harness/driver.py",
        "harness_root": "src/counter_harness",
        "import_root": "src",
        "digest": digest_bytes(FACTORY_SOURCE.encode()),
    }
    assert "counter_harness" not in sys.modules  # located and parsed, never imported


@pytest.mark.parametrize(
    "driver, mutate, code",
    [
        ("counter_harness.driver", None, "driver_factory_malformed"),
        ("counter_harness/driver:counter", None, "driver_factory_malformed"),
        ("counter.driver:counter", None, "driver_module_outside_harness_roots"),
        ("counter_harness.absent:counter", None, "driver_module_unresolved"),
        ("counter_harness.driver:other", None, "driver_factory_not_defined"),
        (
            "counter_harness.driver:counter",
            lambda spec: spec.pop("packaging"),
            "driver_import_root_not_declared",
        ),
        (
            "counter_harness.driver:counter",
            lambda spec: spec["packaging"]["build_system"]["package_dir"].update(
                {"": "../src"}
            ),
            "driver_import_root_not_declared",
        ),
        (
            "counter_harness.driver:counter",
            lambda spec: spec["repository_structure"].pop("conformance_harness_roots"),
            "driver_harness_roots_not_declared",
        ),
    ],
)
def test_an_unchecked_factory_is_a_typed_refusal(tmp_path, driver, mutate, code):
    spec = _product(tmp_path)
    if mutate is not None:
        mutate(spec)
    record, refusals = resolve_driver_factory(driver, spec, tmp_path)
    assert record is None
    assert [r["code"] for r in refusals] == [code]


def test_a_symlinked_or_ambiguous_module_is_unresolved(tmp_path):
    spec = _product(tmp_path)
    harness = tmp_path / "src" / "counter_harness"
    (harness / "linked.py").symlink_to(harness / "driver.py")
    (harness / "both").mkdir()
    (harness / "both" / "__init__.py").write_text(FACTORY_SOURCE)
    (harness / "both.py").write_text(FACTORY_SOURCE)
    for driver in ("counter_harness.linked:counter", "counter_harness.both:counter"):
        record, refusals = resolve_driver_factory(driver, spec, tmp_path)
        assert record is None
        assert [r["code"] for r in refusals] == ["driver_module_unresolved"]
