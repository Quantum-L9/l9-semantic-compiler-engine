"""Whether two spellings name one version of a distribution, and whether a range holds it (PEP 440).

A lock holds the normal form: ``2027.1.1`` for a declared ``2027.01.01``. PEP 440 gives the grammar and says which
parts decide equality and order, so both sides are read by it and never compared as text. The installer's own
library is not a dependency of this compiler; ``tests/test_distribution_version.py`` and
``tests/test_version_ranges.py`` compare the two.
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
_CLAUSE = re.compile(r"\s*(~=|===|==|!=|<=|>=|<|>)\s*(\S+)\s*")
_NO_LOCAL = ("",)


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


# ─────────────────────────────────────────────────────────────────────────────
# Ranges
# ─────────────────────────────────────────────────────────────────────────────


def _ordered(number: str) -> tuple[int, str]:
    """A number without leading zeros, as something that sorts by its size."""
    return len(number), number


def _order(key: tuple[Any, ...]) -> tuple[Any, ...]:
    """The key of :func:`version_key` as something that sorts as PEP 440 orders versions."""
    epoch, release, (letter, pre), post, dev, local = key
    if pre is not None:
        stage: tuple[Any, ...] = (1, letter, _ordered(pre))
    else:
        # A release in development comes before its pre-releases, and a final one after them.
        stage = (0,) if post is None and dev is not None else (2,)
    return (
        _ordered(epoch),
        tuple(_ordered(part) for part in release),
        stage,
        (0,) if post is None else (1, _ordered(post)),
        (1,) if dev is None else (0, _ordered(dev)),
        ()
        if local == _NO_LOCAL
        else tuple(
            (1, _ordered(part)) if part.isdigit() else (0, part) for part in local
        ),
    )


def _begins(key: tuple[Any, ...], epoch: str, parts: list[str]) -> bool:
    """Whether a version is one of ``<epoch>!<parts>.*``."""
    release = [*key[1], *["0"] * len(parts)]
    return key[0] == epoch and release[: len(parts)] == parts


def _holds(operator: str, stated: str, version: str) -> bool | None:
    """One clause of a range. None when it is no clause of PEP 440."""
    if operator == "===":
        return version.strip().lower() == stated.lower()
    wild = stated.endswith(".*") and operator in ("==", "!=")
    found = _VERSION.fullmatch(stated.removesuffix(".*") if wild else stated)
    if found is None:
        return None
    key, mine = version_key(found[0]), version_key(version)
    parts = [_number(part) for part in found["release"].split(".")]
    if wild:
        if key[2:] != version_key("0")[2:]:
            return None
        return _begins(mine, key[0], parts) == (operator == "==")
    public = (*mine[:5], _NO_LOCAL)
    if operator in ("==", "!="):
        # A local version is a build of the public one, and is only told apart when the range names one.
        seen = mine if key[5] != _NO_LOCAL else public
        return (seen == key) == (operator == "==")
    if key[5] != _NO_LOCAL:
        return None
    if operator == "~=":
        if len(parts) < 2:
            return None
        return _order(public) >= _order(key) and _begins(mine, key[0], parts[:-1])
    if operator == ">=":
        return _order(public) >= _order(key)
    if operator == "<=":
        return _order(public) <= _order(key)
    if operator == "<":
        # Before 2.0 is before 2.0.dev0, unless the range names a pre-release itself.
        early = key[2][1] is not None or key[4] is not None
        return _order(mine) < _order(key if early else (*key[:4], "0", _NO_LOCAL))
    if key[3] is None and key[4] is None:
        # After 2.0 is neither 2.0.post1 nor a local version of 2.0.
        return _order(mine) > _order(key) and mine[:3] != key[:3]
    return _order(public) > _order(key)


def in_range(version: str, specifier: str) -> bool | None:
    """Whether the range *specifier* holds *version*. None when one of them is not PEP 440.

    A pre-release is judged by its place in the order alone. Whether one may be chosen is asked when a lock is
    made, and the answer stands in the lock.
    """
    if version_key(version)[0] == "not a version":
        return None
    held = True
    for clause in specifier.split(","):
        if not clause.strip():
            continue
        found = _CLAUSE.fullmatch(clause)
        answer = None if found is None else _holds(found[1], found[2], version)
        if answer is None:
            return None
        held = held and answer
    return held


__all__ = ["in_range", "same_version", "version_key"]
