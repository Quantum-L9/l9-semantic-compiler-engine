"""Whether a dependency lock holds what the product declares, versions included (LOCK-RANGE).

An image and a probe install exactly what the lock records. So a lock that was made for other ranges has to be
told apart from the right one: its names can be equal. Each requirement is compared with the version that the
lock gives the product itself, by PEP 440. Nothing is resolved, and what cannot be decided is a problem too.

The image is built for more than one machine, and a marker can give each another version. So the lock is asked once
for every kind of machine that the markers tell apart, and it has to hold on each of them what is declared there.
"""

from __future__ import annotations

import itertools
import re
import tomllib
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..product.distribution_version import in_range

# The interpreter and the system of the image (``node_deploy.BASE_IMAGE``).
_PLATFORM = {
    "os_name": "posix",
    "sys_platform": "linux",
    "platform_system": "Linux",
    "platform_python_implementation": "CPython",
    "implementation_name": "cpython",
}
# What the image does not decide, and the value of a machine that no marker names.
_OF_THE_MACHINE = ("platform_machine", "platform_release", "platform_version")
_ANOTHER = "<another>"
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
# Markers
# ─────────────────────────────────────────────────────────────────────────────


class _Unreadable(ValueError):
    pass


@dataclass(frozen=True)
class _Term:
    """One comparison. ``contains`` is a text that is looked for inside the variable."""

    variable: str
    operator: str
    value: str


@dataclass(frozen=True)
class _Not:
    term: _Term


@dataclass(frozen=True)
class _Joined:
    every: bool
    parts: tuple[_Marker, ...]


_Marker = _Term | _Not | _Joined


def _tokens(marker: str) -> list[str]:
    found, at = [], 0
    while marker[at:].strip():
        token = _TOKEN.match(marker, at)
        if token is None:
            raise _Unreadable(marker)
        found.append(token[0].strip())
        at = token.end()
    return found


def _read(marker: str | None) -> _Marker | None:
    """*marker* as it is joined. None when it is not readable. Without a marker everything applies."""
    if marker is None:
        return _Joined(True, ())
    try:
        tokens = _tokens(marker)
        read = _either(tokens)
    except (_Unreadable, IndexError):
        return None
    return None if tokens else read


def _either(tokens: list[str]) -> _Marker:
    parts = [_both(tokens)]
    while tokens and tokens[0] == "or":
        del tokens[0]
        parts.append(_both(tokens))
    return _Joined(False, tuple(parts))


def _both(tokens: list[str]) -> _Marker:
    parts = [_term(tokens)]
    while tokens and tokens[0] == "and":
        del tokens[0]
        parts.append(_term(tokens))
    return _Joined(True, tuple(parts))


def _term(tokens: list[str]) -> _Marker:
    left = tokens.pop(0)
    if left == "(":
        inner = _either(tokens)
        if tokens.pop(0) != ")":
            raise _Unreadable(")")
        return inner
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
        turned = "contains" if operator == "in" else _TURNED.get(operator, operator)
        left, right, operator = right, left, turned
    term = _Term(left, operator, right[1:-1])
    return _Not(term) if negated else term


def _terms(marker: _Marker) -> Iterator[_Term]:
    if isinstance(marker, _Joined):
        for part in marker.parts:
            yield from _terms(part)
    else:
        yield marker.term if isinstance(marker, _Not) else marker


# ─────────────────────────────────────────────────────────────────────────────
# The machines
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Machine:
    """A machine the image can run on, as far as the markers tell it from another one.

    *extras* are the installed ones of the product, None when they are not known. *assumed* answers each term that
    nothing here can answer. Every such term is assumed to hold on one machine and not to hold on another.
    """

    values: Mapping[str, str]
    extras: frozenset[str] | None
    assumed: Mapping[_Term, bool]

    def answer(self, term: _Term) -> bool | None:
        if term.variable == "extra":
            if self.extras is None or term.operator not in ("==", "!="):
                return None
            return (normalized(term.value) in self.extras) == (term.operator == "==")
        mine = self.values.get(term.variable)
        if mine is None:
            return None
        if term.variable in ("python_version", "python_full_version"):
            if term.operator == "in":
                return mine in _words(term.value)
            return in_range(mine, f"{term.operator}{term.value}")
        if term.operator == "in":
            return mine in term.value
        if term.operator in ("==", "!="):
            return (mine == term.value) == (term.operator == "==")
        return None

    def meets(self, marker: _Marker) -> bool:
        if isinstance(marker, _Joined):
            met = (self.meets(part) for part in marker.parts)
            return all(met) if marker.every else any(met)
        if isinstance(marker, _Not):
            return not self.meets(marker.term)
        answer = self.answer(marker)
        return self.assumed[marker] if answer is None else answer


def _words(text: str) -> list[str]:
    return [word for word in re.split(r"[\s,|]+", text) if word]


def _machines(
    markers: Iterable[_Marker | None],
    python: tuple[int, int],
    extras: frozenset[str] | None,
) -> list[_Machine]:
    """One machine for every combination of answers that *markers* can get."""
    terms = {t: None for m in markers if m is not None for t in _terms(m)}
    minor = f"{python[0]}.{python[1]}"
    # The patch release is not known. Between two that are named lies the one after the first.
    patches = {0, 1}
    named: dict[str, dict[str, None]] = {v: {_ANOTHER: None} for v in _OF_THE_MACHINE}
    for term in terms:
        if term.variable == "python_full_version":
            for patch in re.findall(
                rf"(?<![\d.]){re.escape(minor)}\.(\d+)", term.value
            ):
                patches |= {int(patch), int(patch) + 1}
        elif term.variable in named:
            several = term.operator == "in"
            named[term.variable] |= dict.fromkeys(
                _words(term.value) if several else (term.value,)
            )
    named["python_full_version"] = dict.fromkeys(
        f"{minor}.{n}" for n in sorted(patches)
    )
    fixed = {**_PLATFORM, "python_version": minor}
    values = [
        {**fixed, **dict(zip(named, combination, strict=True))}
        for combination in itertools.product(*named.values())
    ]
    # Whether a term can be answered does not depend on the value of the machine.
    sample = _Machine(values[0], extras, {})
    open_terms = [term for term in terms if sample.answer(term) is None]
    return [
        _Machine(of_one, extras, dict(zip(open_terms, answers, strict=True)))
        for of_one in values
        for answers in itertools.product((True, False), repeat=len(open_terms))
    ]


def applies(marker: str | None, python: tuple[int, int]) -> bool | None:
    """Whether *marker* holds in the image. None when that depends on the machine, or the marker is not readable."""
    read = _read(marker)
    if read is None:
        return None
    answers = {machine.meets(read) for machine in _machines([read], python, None)}
    return answers.pop() if len(answers) == 1 else None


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
    document = tomllib.loads(lock.decode("utf-8"))
    packages = _entries(document.get("package"))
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
    supported = document.get("supported-markers")
    product = normalized(distribution_name)
    own = [normalized(extra) for extra in extras]
    locked = _Locked(
        packages,
        edges,
        recorded,
        [str(m) for m in supported] if isinstance(supported, list) else [],
        # uv names an extra of a product with conflicting ones together with the product.
        frozenset(
            [*own, *(f"extra-{len(product)}-{product}-{extra}" for extra in own)]
        ),
    )
    found: list[RangeProblem] = []
    for requirement in requirements:
        problem = _judged(str(requirement), locked, python)
        if problem is not None:
            found.append(problem)
    return found


@dataclass(frozen=True)
class _Locked:
    """What the lock holds for the product: its installed edges, and the requirements it was made for."""

    packages: Sequence[Mapping[str, Any]]
    edges: Sequence[Mapping[str, Any]]
    recorded: Sequence[Mapping[str, Any]]
    supported: Sequence[str]
    extras: frozenset[str]


def _marked(
    entries: Sequence[Mapping[str, Any]], key: str
) -> list[tuple[Mapping[str, Any], _Marker | None]]:
    """The entries of the distribution *key*, each with its marker."""
    return [
        (e, _read(None if e.get("marker") is None else str(e["marker"])))
        for e in entries
        if normalized(str(e.get("name"))) == key
    ]


def _judged(
    requirement: str, lock: _Locked, python: tuple[int, int]
) -> RangeProblem | None:
    parsed = _REQUIREMENT.fullmatch(requirement)
    if parsed is None:
        return RangeProblem(requirement, (), "it is not readable as a requirement")
    applied = applies(parsed["marker"], python)
    if applied is False:
        return None
    key = normalized(parsed["name"])
    marker = _read(parsed["marker"])
    held = [p for p, _ in _marked(lock.packages, key)]
    edges, recorded = _marked(lock.edges, key), _marked(lock.recorded, key)
    if any(m is None for _, m in edges):
        return RangeProblem(
            requirement, (), "the marker of its entry in the lock is not readable"
        )
    supported = [_read(m) for m in lock.supported]
    asked = _extras(parsed["extras"])
    specifier = (parsed["inner"] or parsed["range"] or "").strip()

    given: set[str] = set()
    reasons: list[str] = []
    nowhere = True
    for machine in _machines(
        [marker, *(m for _, m in (*edges, *recorded)), *supported], python, lock.extras
    ):
        # The lock was made for some machines only, and uv installs it on no other.
        if supported and not any(m is None or machine.meets(m) for m in supported):
            continue
        nowhere = False
        # A marker that is not readable may apply.
        if marker is not None and not machine.meets(marker):
            continue
        here = [e for e, m in edges if m is not None and machine.meets(m)]
        if not here:
            reasons.append("not every machine would install it")
            continue
        # An edge names its version only where the lock holds several.
        versions = dict.fromkeys(
            str(v.get("version", ""))
            for e in here
            for v in ([e] if "version" in e else held)
        )
        given.update(versions)
        if missing := sorted(
            asked - _extras_on(machine, here, recorded, held, versions)
        ):
            reasons.append(f"it was made without the extra {', '.join(missing)}")
        answers = [in_range(version, specifier) for version in versions]
        if None in answers:
            reasons.append("the range or the version is not one of PEP 440")
        elif not all(answers):
            reasons.append(
                "it cannot be decided whether its marker applies"
                if applied is None
                else "the locked version is outside the declared range"
            )
    if nowhere or (reasons and not given):
        return RangeProblem(requirement, (), "the image would not install it")
    if not reasons:
        return None
    locked = [str(p.get("version", "")) for p in held]
    shown = dict.fromkeys(v for v in (*locked, *sorted(given)) if v in given)
    return RangeProblem(requirement, tuple(shown), reasons[0])


def _extras_on(
    machine: _Machine,
    here: Sequence[Mapping[str, Any]],
    recorded: Sequence[tuple[Mapping[str, Any], _Marker | None]],
    held: Sequence[Mapping[str, Any]],
    versions: Iterable[str],
) -> set[str]:
    """The extras that *machine* gets with the edges *here*."""
    given = {
        normalized(str(extra)) for edge in here for extra in edge.get("extra") or []
    }
    # An extra that the distribution does not have is left out of the edge. It stands where the lock records what it
    # was made for, and the locked distribution names it nowhere.
    known = {
        normalized(str(extra))
        for package in held
        if str(package.get("version", "")) in versions
        for extra in package.get("optional-dependencies") or {}
    }
    absent = {
        normalized(str(extra))
        for entry, marker in recorded
        if marker is not None and machine.meets(marker)
        for extra in entry.get("extras") or []
    }
    return given | (absent - known)


__all__ = ["RangeProblem", "applies", "normalized", "range_problems"]
