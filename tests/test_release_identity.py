"""Release identity: one version, one claimed authority revision, everywhere the release states them.

Release v0.19.0, lane W4-REL. The release is identified by four values that must agree:

* ``[project].version`` in ``pyproject.toml``;
* the runtime ``l9_semantic_compiler.__version__`` (``SemanticCompiler.version``), which is the
  value the compiler embeds in every receipt, manifest and conformance IR it writes;
* the newest release heading of ``CHANGELOG.md`` (``## <version> - <date>``);
* the authority revision the release claims in its notes and its CHANGELOG section: one revision,
  stated identically in both. While the release is a draft (``- DATE-AT-TAG``) or being tagged it
  must be the compiler's ``_CANONICAL_AUTHORITY_REVISION``; once dated, the record is historical
  and a later development pin move neither falsifies it nor forces a new release.

The CHANGELOG date is written at tag time. Until then the heading carries the placeholder
``- DATE-AT-TAG``; the placeholder is refused when the release is being tagged, which is when the
checkout is at tag ``v<version>`` (``git describe --exact-match``), when ``GITHUB_REF`` is
``refs/tags/v<version>``, or when ``L9_RELEASE_TAGGING=1``.

SCE-RELEASE-ENROLL: the heading format is Core's release engine's (``l9-ci-core``
``tools/l9_release/identity.py`` ``CHANGELOG_HEADING``, ``## X.Y.Z - YYYY-MM-DD``). The engine
publishes a version only from its dated section, so a placeholder heading is never released.
"""

from __future__ import annotations

import datetime
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

import l9_semantic_compiler
from l9_semantic_compiler.engine.compiler import SemanticCompiler
from l9_semantic_compiler.product import compiler as product_compiler

_ROOT = Path(__file__).resolve().parents[1]
DATE_PLACEHOLDER = "DATE-AT-TAG"
_RELEASE_HEADING = re.compile(r"^## (\d+\.\d+\.\d+) - (\S+)$", re.MULTILINE)
# Any heading that names a release version, in whatever shape, so a heading in another format is
# caught instead of being skipped by _RELEASE_HEADING.
_ANY_VERSION_HEADING = re.compile(r"^## \[?\d+\.\d+\.\d+\b.*$", re.MULTILINE)
_AUTHORITY_CLAIM = re.compile(
    r"^Authority revision: `Quantum-L9/\.github@([0-9a-f]{40})`$", re.MULTILINE
)


def _pyproject_version() -> str:
    return tomllib.loads((_ROOT / "pyproject.toml").read_text())["project"]["version"]


def _changelog() -> str:
    return (_ROOT / "CHANGELOG.md").read_text()


def _newest_release() -> tuple[str, str]:
    match = _RELEASE_HEADING.search(_changelog())
    assert match is not None, "CHANGELOG.md has no `## <version> - <date>` heading"
    return match.group(1), match.group(2)


def _release_section(version: str) -> str:
    text = _changelog()
    start = text.index(f"## {version} - ")
    following = text.find("\n## ", start + 1)
    return text[start : following if following != -1 else len(text)]


def _release_notes(version: str) -> Path:
    return _ROOT / "docs" / "release" / f"v{version}" / "RELEASE-NOTES.md"


def _tagging(version: str) -> bool:
    tag = f"v{version}"
    if os.environ.get("L9_RELEASE_TAGGING") == "1":
        return True
    if os.environ.get("GITHUB_REF") == f"refs/tags/{tag}":
        return True
    described = subprocess.run(
        ["git", "-C", str(_ROOT), "describe", "--exact-match", "--tags", "HEAD"],
        capture_output=True,
        text=True,
    )
    return described.returncode == 0 and described.stdout.strip() == tag


def test_pyproject_and_runtime_version_agree() -> None:
    version = _pyproject_version()
    assert l9_semantic_compiler.__version__ == SemanticCompiler.version == version


def test_newest_changelog_release_heading_is_the_package_version() -> None:
    version, _ = _newest_release()
    assert version == _pyproject_version()
    assert "\n## Unreleased" not in _changelog().split(f"## {version} - ", 1)[0], (
        "an Unreleased section above the release heading is content the release does not ship"
    )


def test_every_release_heading_is_in_the_release_engine_format() -> None:
    """Core's release engine reads ``## X.Y.Z - YYYY-MM-DD`` only (SCE-RELEASE-ENROLL)."""
    headings = _ANY_VERSION_HEADING.findall(_changelog())
    assert headings, "CHANGELOG.md names no release"
    malformed = [h for h in headings if not _RELEASE_HEADING.fullmatch(h)]
    assert malformed == [], (
        f"release headings not in `## X.Y.Z - <date>` form: {malformed}"
    )


def test_changelog_release_date_is_a_date_or_the_tag_time_placeholder() -> None:
    _, date = _newest_release()
    if date == DATE_PLACEHOLDER:
        return
    datetime.date.fromisoformat(date)


def test_changelog_release_date_is_filled_before_the_tag() -> None:
    version, date = _newest_release()
    if not _tagging(version):
        pytest.skip(
            f"not tagging v{version}: the date is written at tag time "
            "(L9_RELEASE_TAGGING=1, GITHUB_REF=refs/tags/v<version> or an exact tag at HEAD)"
        )
    assert date != DATE_PLACEHOLDER, f"CHANGELOG `## {version}` is still undated"
    datetime.date.fromisoformat(date)


def authority_claim_problems(
    documents: list[tuple[str, str]], canonical: str, *, binds_current: bool
) -> list[str]:
    """What is wrong with the authority revision a release claims (empty when nothing is).

    Every document must state exactly one ``Authority revision`` and all of them must state the
    same one: a release has one identity. Whether that revision must also be the compiler's
    current ``_CANONICAL_AUTHORITY_REVISION`` depends on the release's phase (*binds_current*):

    * a draft (``(DATE-AT-TAG)``) or a release being tagged describes the tree it ships, so its
      claim must be the current canonical revision;
    * a dated release is historical and immutable. Development that moves the authority pin
      after it was published does not make its record false, and must not require a new
      release, so its claim is not compared with the moving development pin.
    """
    problems: list[str] = []
    claimed: set[str] = set()
    for label, text in documents:
        claims = set(_AUTHORITY_CLAIM.findall(text))
        if len(claims) != 1:
            problems.append(f"{label} claims {sorted(claims)}; exactly one is required")
        claimed |= claims
    if len(claimed) > 1:
        problems.append(f"the release documents disagree: {sorted(claimed)}")
    elif binds_current and claimed and claimed != {canonical}:
        problems.append(
            f"{', '.join(label for label, _ in documents)} claim {sorted(claimed)}, "
            f"compiler is {canonical}"
        )
    return problems


def test_claimed_authority_revision_is_the_compiler_canonical_revision() -> None:
    version = _pyproject_version()
    _, date = _newest_release()
    canonical = product_compiler._CANONICAL_AUTHORITY_REVISION
    notes = _release_notes(version)
    assert notes.is_file(), f"{notes.relative_to(_ROOT)} is missing"
    documents = [
        (str(notes.relative_to(_ROOT)), notes.read_text()),
        (f"CHANGELOG.md ## {version}", _release_section(version)),
    ]
    binds_current = date == DATE_PLACEHOLDER or _tagging(version)
    assert (
        authority_claim_problems(documents, canonical, binds_current=binds_current)
        == []
    )


_OLD = "a" * 40
_NEW = "b" * 40


def _claim(revision: str) -> str:
    return f"Authority revision: `Quantum-L9/.github@{revision}`\n"


@pytest.mark.parametrize(
    ("notes", "section", "binds_current", "expected"),
    [
        # A draft or a tagging run ships the current tree: the claim is the current pin.
        (_claim(_NEW), _claim(_NEW), True, []),
        (_claim(_OLD), _claim(_OLD), True, ["compiler is " + _NEW]),
        # A dated release is history: a later pin move leaves its truthful claim valid.
        (_claim(_OLD), _claim(_OLD), False, []),
        # One identity per release, in every phase.
        (_claim(_OLD), _claim(_NEW), False, ["disagree"]),
        ("", _claim(_OLD), False, ["exactly one is required"]),
        (
            _claim(_OLD) + _claim(_NEW),
            _claim(_OLD),
            False,
            ["exactly one is required", "disagree"],
        ),
    ],
)
def test_authority_claim_problems_by_release_phase(
    notes: str, section: str, binds_current: bool, expected: list[str]
) -> None:
    problems = authority_claim_problems(
        [("notes", notes), ("section", section)], _NEW, binds_current=binds_current
    )
    assert len(problems) == len(expected), problems
    for fragment in expected:
        assert any(fragment in problem for problem in problems), (fragment, problems)
