"""Whether two spellings name one version of a distribution (PEP 440).

A lock holds the normal form: ``2027.1.1`` for a declared ``2027.01.01``. PEP 440 gives the grammar and says which
parts decide equality, so both sides are read by it and never compared as text. The installer's own library is not
a dependency of this compiler; ``tests/test_distribution_version.py`` compares the two.
"""

from __future__ import annotations

import re
from typing import Any

# The grammar of PEP 440, Appendix B. Only its pre-release words are spelled out here in the order it gives.
_VERSION = re.compile(
    r"""
    v?
    (?:(?P<epoch>[0-9]+)!)?
    (?P<release>[0-9]+(?:\.[0-9]+)*)
    (?P<pre>[-_.]?(?P<pre_l>alpha|a|beta|b|preview|pre|c|rc)[-_.]?(?P<pre_n>[0-9]+)?)?
    (?P<post>-(?P<post_n1>[0-9]+)|[-_.]?(?:post|rev|r)[-_.]?(?P<post_n2>[0-9]+)?)?
    (?P<dev>[-_.]?dev[-_.]?(?P<dev_n>[0-9]+)?)?
    (?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?
    """,
    re.VERBOSE | re.IGNORECASE | re.ASCII,
)
_PRE = {"alpha": "a", "beta": "b", "c": "rc", "pre": "rc", "preview": "rc"}


def _number(digits: str) -> str:
    """*digits* without leading zeros. Python refuses to convert a very long text to an int."""
    return digits.lstrip("0") or "0"


def version_key(version: str) -> tuple[Any, ...]:
    """Equal for two spellings of one version. A text that is no version is equal to itself only."""
    text = version.strip()
    found = _VERSION.fullmatch(text)
    if found is None:
        return ("not a version", text)

    def number(part: str, *names: str) -> str | None:
        """The number of a stated part, 0 when it states none; None for a part that is not there."""
        if found[part] is None:
            return None
        return _number(next((found[n] for n in names if found[n] is not None), "0"))

    release = [_number(part) for part in found["release"].split(".")]
    while len(release) > 1 and release[-1] == "0":
        release.pop()
    letter = (found["pre_l"] or "").lower()
    return (
        _number(found["epoch"] or "0"),
        tuple(release),
        (_PRE.get(letter, letter), number("pre", "pre_n")),
        number("post", "post_n1", "post_n2"),
        number("dev", "dev_n"),
        tuple(
            _number(part) if part.isdigit() else part
            for part in re.split(r"[-_.]", (found["local"] or "").lower())
        ),
    )


def same_version(one: str, other: str) -> bool:
    return version_key(one) == version_key(other)


__all__ = ["same_version", "version_key"]
