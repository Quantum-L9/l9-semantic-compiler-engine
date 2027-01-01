"""Two spellings of one version are one version, as the installers' own library says (PEP 440)."""

from __future__ import annotations

import itertools

import pytest
from packaging.version import InvalidVersion, Version
from test_consumed_packages import _case, _resolve, built

from l9_semantic_compiler.product.distribution_version import same_version

__all__ = ["built"]

EPOCHS = ("", "0!", "1!")
RELEASES = ("1", "1.0", "01.00.0", "1.1", "2027.01.01", "2027.1.1", "0", "0.0")
SUFFIXES = (
    *("", "a", "a0", "-alpha.00", "b1", "_beta_1", "c1", "RC.1", "pre1", "-preview-1"),
    *("-0", "-1", ".post", "post0", "post-", ".post1", ".rev1", "r01", "-r_1"),
    *(".dev", "dev0", "_DEV-00", ".dev1", "a1.post2.dev3", "-alpha1-2_dev_3"),
    *("+1", "+01", "+Local.1", "+local-1", "+a_b", "+a.b", "+a.0b", "-1+x"),
)
NO_VERSIONS = (
    *("", "1.", "1..0", "x", "1.0-", "1.0+", "1.0+a..b", "1.0 a", "1-2-3", "1.0post--"),
    *("1.0.*", "!1", "1.0--1", "1.0dev1a1", "1.0\u0661", "==1.0", "V1.0.final"),
)


def test_every_spelling_is_judged_as_the_library_judges_it():
    texts = ["".join(parts) for parts in itertools.product(EPOCHS, RELEASES, SUFFIXES)]
    versions = [Version(text) for text in texts]
    wrong = [
        (one, other)
        for (one, a), (other, b) in itertools.combinations(
            zip(texts, versions, strict=True), 2
        )
        if same_version(one, other) != (a == b)
    ]
    assert wrong == []
    # A lock writes the normal form, which is what the declared one is compared with.
    assert [
        t for t, v in zip(texts, versions, strict=True) if not same_version(t, str(v))
    ] == []


@pytest.mark.parametrize("prefix", ["v", "V", " ", "v1!"])
def test_a_prefix_and_white_space_are_read_as_the_library_reads_them(prefix):
    text = f"{prefix}1.0 "
    assert same_version(text, str(Version(text)))


@pytest.mark.parametrize("text", NO_VERSIONS)
def test_a_text_that_is_no_version_is_equal_to_nothing_else(text):
    with pytest.raises(InvalidVersion):
        Version(text)
    assert same_version(text, text)
    assert not same_version(text, "1.0")
    assert not same_version(text, "1")
    assert not same_version(text, f"{text}?")


def test_a_number_python_does_not_convert_is_compared():
    assert same_version("0" * 3 + "9" * 5000, "9" * 5000 + ".0")


@pytest.mark.parametrize("pinned", ["0.1", "0.1.0.0", "v0.01.0"])
def test_a_consumed_package_may_be_pinned_by_another_spelling(built, pinned):
    """The package declares 0.1.0. Another version stays refused in ``tests/test_consumed_packages.py``."""
    case = _case(built)
    case["repository"]["packaging"]["runtime_dependencies"] = [
        f"synthetic-tally=={pinned}"
    ]
    (record,) = _resolve(case)
    assert record["distribution"]["version"] == "0.1.0"
