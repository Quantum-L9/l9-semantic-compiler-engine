"""Release identity: one version, one claimed authority revision, everywhere the release states them.

Release v0.19.0, lane W4-REL. The release is identified by four values that must agree:

* ``[project].version`` in ``pyproject.toml``;
* the runtime ``l9_semantic_compiler.__version__`` (``SemanticCompiler.version``), which is the
  value the compiler embeds in every receipt, manifest and conformance IR it writes;
* the newest release heading of ``CHANGELOG.md`` (``## <version> (<date>)``);
* the authority revision the release claims in its notes and its CHANGELOG section, which must be
  the compiler's ``_CANONICAL_AUTHORITY_REVISION``.

The CHANGELOG date is written at tag time. Until then the heading carries the placeholder
``(DATE-AT-TAG)``; the placeholder is refused when the release is being tagged, which is when the
checkout is at tag ``v<version>`` (``git describe --exact-match``), when ``GITHUB_REF`` is
``refs/tags/v<version>``, or when ``L9_RELEASE_TAGGING=1``.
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
_RELEASE_HEADING = re.compile(r"^## (\d+\.\d+\.\d+) \(([^)]*)\)$", re.MULTILINE)
_AUTHORITY_CLAIM = re.compile(
    r"^Authority revision: `Quantum-L9/\.github@([0-9a-f]{40})`$", re.MULTILINE
)


def _pyproject_version() -> str:
    return tomllib.loads((_ROOT / "pyproject.toml").read_text())["project"]["version"]


def _changelog() -> str:
    return (_ROOT / "CHANGELOG.md").read_text()


def _newest_release() -> tuple[str, str]:
    match = _RELEASE_HEADING.search(_changelog())
    assert match is not None, "CHANGELOG.md has no `## <version> (<date>)` heading"
    return match.group(1), match.group(2)


def _release_section(version: str) -> str:
    text = _changelog()
    start = text.index(f"## {version} (")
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
    assert "\n## Unreleased" not in _changelog().split(f"## {version} (", 1)[0], (
        "an Unreleased section above the release heading is content the release does not ship"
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


def test_claimed_authority_revision_is_the_compiler_canonical_revision() -> None:
    version = _pyproject_version()
    canonical = product_compiler._CANONICAL_AUTHORITY_REVISION
    notes = _release_notes(version)
    assert notes.is_file(), f"{notes.relative_to(_ROOT)} is missing"
    for label, text in (
        (str(notes.relative_to(_ROOT)), notes.read_text()),
        (f"CHANGELOG.md ## {version}", _release_section(version)),
    ):
        claims = set(_AUTHORITY_CLAIM.findall(text))
        assert claims == {canonical}, (
            f"{label} claims {sorted(claims)}, compiler is {canonical}"
        )
