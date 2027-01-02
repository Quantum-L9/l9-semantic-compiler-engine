"""A range holds a version when the installers' own library says so (PEP 440)."""

from __future__ import annotations

import itertools

import pytest
from packaging.specifiers import InvalidSpecifier, Specifier, SpecifierSet
from packaging.version import Version

from l9_semantic_compiler.product.distribution_version import in_range

RELEASES = ("0", "1", "1.0", "1.0.0", "1.1", "1.9", "1.10", "2.0", "1!1.0", "2027.1.1")
SUFFIXES = (
    *("", ".dev0", ".dev1", "a0", "a1", "b1", "rc1", "rc1.dev1", "rc1.post1"),
    *(".post0", ".post1", ".post1.dev2", "+1", "+2.a", "+a", "rc1+1", ".post1+1"),
)
VERSIONS = ["".join(parts) for parts in itertools.product(RELEASES, SUFFIXES)]
OPERATORS = ("==", "!=", "<=", ">=", "<", ">", "~=")
NO_RANGES = ("1.0", "=1.0", "=>1.0", ">=", ">=x", "~=1", ">=1.0+1", ">=1.*", "==*")


def _library(specifier: str) -> Specifier | None:
    try:
        return Specifier(specifier)
    except InvalidSpecifier:
        return None


def test_every_range_is_judged_as_the_library_judges_it():
    stated = [f"{o}{v}" for o in OPERATORS for v in VERSIONS]
    stated += [f"{o}{r}.*" for o in ("==", "!=") for r in RELEASES]
    wrong = []
    for specifier in stated:
        known = _library(specifier)
        for version in VERSIONS:
            expected = (
                None if known is None else known.contains(version, prereleases=True)
            )
            if in_range(version, specifier) != expected:
                wrong.append((version, specifier, expected))
    assert wrong == []


@pytest.mark.parametrize(
    "specifier",
    ["", ">=1.0,<2", " >= 1.0 , < 2 ", ">=1.0,", "!=1.1,>=1", "~=1.0,!=1.10", "===1.1"],
)
def test_several_clauses_all_have_to_hold(specifier):
    known = SpecifierSet(specifier.rstrip(","))
    for version in VERSIONS:
        assert in_range(version, specifier) == known.contains(version, prereleases=True)


def test_another_spelling_is_the_same_version():
    assert in_range("2027.1.1", "==2027.01.01")
    assert in_range("1.0rc1", "==v1.0-RC.1")
    assert in_range("1.2", "~=1.02.0")


@pytest.mark.parametrize("specifier", NO_RANGES)
def test_what_is_no_range_is_not_judged(specifier):
    assert _library(specifier) is None
    assert in_range("1.0", specifier) is None


def test_what_is_no_version_is_not_judged():
    assert in_range("", ">=1") is None
    assert in_range("latest", "") is None


def test_a_number_python_does_not_convert_is_ordered():
    assert in_range("9" * 5000, ">1")
    assert not in_range("9" * 5000, f">{'9' * 5001}")
    assert Version("10") > Version("9") and in_range("10", ">9")
