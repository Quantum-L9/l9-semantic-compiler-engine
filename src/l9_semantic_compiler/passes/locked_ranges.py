"""Whether a dependency lock holds what the product declares, versions included (LOCK-RANGE).

An image and a probe install exactly what the lock records. So a lock that was made for other ranges has to be
told apart from the right one: its names can be equal. Each requirement is compared with the version that the
lock gives the product itself, by PEP 440. Nothing is resolved, and what cannot be decided is a problem too.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..product.distribution_version import in_range

# The interpreter and the system of the image (``node_deploy.BASE_IMAGE``). A variable that is not here depends on
# the machine, and a condition over it is not decided.
_PLATFORM = {
    "os_name": "posix",
    "sys_platform": "linux",
    "platform_system": "Linux",
    "platform_python_implementation": "CPython",
    "implementation_name": "cpython",
}
_REQUIREMENT = re.compile(
    r"\s*(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)"
    r"\s*(?:\[(?P<extras>[^\]]*)\])?"
    r"\s*(?:@\s*(?P<url>[^\s;]+)|\((?P<inner>[^()]*)\)|(?P<range>[^;@()]*))"
    r"\s*(?:;(?P<marker>.*))?",
    re.DOTALL,
)
_TOKEN = re.compile(
    r"\s*(?:(?P<text>'[^']*'|\"[^\"]*\")|(?P<word>[A-Za-z_.]+)|(?P<sign>\(|\)|===|~=|==|!=|<=|>=|<|>))"
)
_TURNED = {"<": ">", ">": "<", "<=": ">=", ">=": "<="}


def normalized(name: str) -> str:
    """The one spelling of a distribution name (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


# ─────────────────────────────────────────────────────────────────────────────
# Markers: true, false, or not decided
# ─────────────────────────────────────────────────────────────────────────────


class _Unreadable(ValueError):
    pass


def _tokens(marker: str) -> list[str]:
    found, at = [], 0
    while marker[at:].strip():
        token = _TOKEN.match(marker, at)
        if token is None:
            raise _Unreadable(marker)
        found.append(token[0].strip())
        at = token.end()
    return found


def _compared(
    variable: str, operator: str, value: str, python: tuple[int, int]
) -> bool | None:
    minor = f"{python[0]}.{python[1]}"
    if variable == "python_version" and operator != "in":
        return in_range(minor, f"{operator}{value}")
    if variable == "python_full_version" and operator != "in":
        # The patch release is not known. What all of them answer alike is decided.
        of_minor = [value] if in_range(value, f"=={minor}.*") else []
        answers = {
            in_range(patch, f"{operator}{value}")
            for patch in (f"{minor}.0", f"{minor}.99999", *of_minor)
        }
        return answers.pop() if len(answers) == 1 else None
    mine = _PLATFORM.get(variable)
    if mine is None or operator not in ("==", "!=", "in"):
        return None
    if operator == "in":
        return mine in value
    return (mine == value) == (operator == "==")


def applies(marker: str | None, python: tuple[int, int]) -> bool | None:
    """Whether *marker* holds in the image. None when that depends on the machine, or the marker is not readable."""
    if marker is None:
        return True
    try:
        tokens = _tokens(marker)
        answer = _either(tokens, python)
    except (_Unreadable, IndexError):
        return None
    return None if tokens else answer


def _either(tokens: list[str], python: tuple[int, int]) -> bool | None:
    answer = _both(tokens, python)
    while tokens and tokens[0] == "or":
        del tokens[0]
        other = _both(tokens, python)
        answer = (
            True
            if answer is True or other is True
            else (None if None in (answer, other) else False)
        )
    return answer


def _both(tokens: list[str], python: tuple[int, int]) -> bool | None:
    answer = _term(tokens, python)
    while tokens and tokens[0] == "and":
        del tokens[0]
        other = _term(tokens, python)
        answer = (
            False
            if answer is False or other is False
            else (None if None in (answer, other) else True)
        )
    return answer


def _term(tokens: list[str], python: tuple[int, int]) -> bool | None:
    left = tokens.pop(0)
    if left == "(":
        answer = _either(tokens, python)
        if tokens.pop(0) != ")":
            raise _Unreadable(")")
        return answer
    operator = tokens.pop(0)
    negated = operator == "not"
    if negated:
        operator = tokens.pop(0)
        if operator != "in":
            raise _Unreadable(operator)
    right = tokens.pop(0)
    texts = [side[0] in "'\"" for side in (left, right)]
    if sum(texts) != 1:
        raise _Unreadable(f"{left} {operator} {right}")
    if texts[0]:
        if operator == "in":
            return None  # a text inside a variable, which no lock writes for what is decided here
        left, right, operator = right, left, _TURNED.get(operator, operator)
    decided = _compared(left, operator, right[1:-1], python)
    return not decided if negated and decided is not None else decided


# ─────────────────────────────────────────────────────────────────────────────
# The lock against the requirements
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RangeProblem:
    """A requirement the lock does not hold, or may not hold."""

    requirement: str
    locked: tuple[str, ...]
    reason: str

    def text(self) -> str:
        held = ", ".join(self.locked) or "no version"
        return (
            f"{self.requirement!r} is declared and the lock holds {held}: {self.reason}"
        )


def _entries(value: Any) -> list[Mapping[str, Any]]:
    return (
        [e for e in value if isinstance(e, Mapping)] if isinstance(value, list) else []
    )


def _extras(text: str | None) -> set[str]:
    return {normalized(e.strip()) for e in (text or "").split(",") if e.strip()}


def _root(
    packages: Sequence[Mapping[str, Any]], distribution_name: str
) -> Mapping[str, Any] | None:
    for package in packages:
        source = package.get("source")
        if (
            normalized(str(package.get("name"))) == normalized(distribution_name)
            and isinstance(source, Mapping)
            and ("editable" in source or "virtual" in source)
        ):
            return package
    return None


def range_problems(
    lock: bytes,
    *,
    distribution_name: str,
    extras: Sequence[str],
    requirements: Iterable[Any],
    python: tuple[int, int],
) -> list[RangeProblem]:
    """Every one of *requirements* that *lock* does not hold for the product *distribution_name*.

    *requirements* are the declared ones, with those of each of the product's own *extras* that is installed.
    Raises ValueError when the lock cannot be read.
    """
    packages = _entries(tomllib.loads(lock.decode("utf-8")).get("package"))
    root = _root(packages, distribution_name)
    if root is None:
        return [
            RangeProblem(
                distribution_name, (), "it does not hold the product as its own project"
            )
        ]
    optional = root.get("optional-dependencies")
    groups = optional if isinstance(optional, Mapping) else {}
    edges = _entries(root.get("dependencies"))
    for extra in extras:
        edges += _entries(groups.get(extra))
    metadata = root.get("metadata")
    recorded = _entries(
        metadata.get("requires-dist") if isinstance(metadata, Mapping) else None
    )
    found: list[RangeProblem] = []
    for requirement in requirements:
        problem = _judged(str(requirement), packages, edges, recorded, python)
        if problem is not None:
            found.append(problem)
    return found


def _judged(
    requirement: str,
    packages: Sequence[Mapping[str, Any]],
    edges: Sequence[Mapping[str, Any]],
    recorded: Sequence[Mapping[str, Any]],
    python: tuple[int, int],
) -> RangeProblem | None:
    parsed = _REQUIREMENT.fullmatch(requirement)
    if parsed is None:
        return RangeProblem(requirement, (), "it is not readable as a requirement")
    applied = applies(parsed["marker"], python)
    if applied is False:
        return None
    key = normalized(parsed["name"])

    def of(entries: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        return [e for e in entries if normalized(str(e.get("name"))) == key]

    # Version -> whether the image takes it. An edge names its version only where the lock holds several.
    taken: dict[str, bool | None] = {}
    here = []
    for edge in of(edges):
        marker = edge.get("marker")
        answer = applies(None if marker is None else str(marker), python)
        if answer is False:
            continue
        here.append(edge)
        versions = [edge] if "version" in edge else of(packages)
        for held in versions:
            version = str(held.get("version", ""))
            sure = answer if len(versions) == 1 else None
            taken[version] = True if taken.get(version) is True else sure
    locked = tuple(taken)
    if not here:
        return RangeProblem(requirement, (), "the image would not install it")
    asked = _extras(parsed["extras"])
    # An extra that the distribution does not have is left out of the edge, and stands where the lock records
    # what it was made for.
    given = {
        normalized(str(extra))
        for entry, name in (
            *((e, "extra") for e in here),
            *((r, "extras") for r in of(recorded)),
        )
        for extra in entry.get(name) or []
    }
    if missing := sorted(asked - given):
        return RangeProblem(
            requirement, locked, f"it was made without the extra {', '.join(missing)}"
        )
    specifier = (parsed["inner"] or parsed["range"] or "").strip()
    if not specifier:
        return None
    answers = {version: in_range(version, specifier) for version in locked}
    if None in answers.values():
        return RangeProblem(
            requirement, locked, "the range or the version is not one of PEP 440"
        )
    # Of several versions the machine can decide which is installed. One that surely is has to fit.
    if all(held or taken[v] is None for v, held in answers.items()) and any(
        answers.values()
    ):
        return None
    if applied is None:
        return RangeProblem(
            requirement, locked, "it cannot be decided whether its marker applies"
        )
    return RangeProblem(
        requirement, locked, "the locked version is outside the declared range"
    )


__all__ = ["RangeProblem", "applies", "normalized", "range_problems"]
