"""CI test-selection guard: every test module is either fast-selected or excluded with a reason.

Core's required check runs ``make test-fast`` (the ``repo-test-fast`` recipe in
``Repo.mk``), a literal file list. A new ``tests/test_*.py`` that nobody adds to
that list is never collected on a pull request, so its failures stay invisible
while CI reports green. This guard closes that gap: each module on disk must be
named either in the ``repo-test-fast`` recipe or in ``REPO_TEST_SLOW`` (the
explicit exclusion list, one entry per line under a comment stating why it is
excluded). The guard itself is in the fast selection, so an unclassified module
fails the required check.

The governing criterion is the Repo.mk text, not this module's own opinion of
which tests are slow: the guard only observes and reports.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO_MK = ROOT / "Repo.mk"
TESTS = ROOT / "tests"

FAST_TARGET = "repo-test-fast"
EXCLUSION_VARIABLE = "REPO_TEST_SLOW"
# pytest's default ``python_files`` is ``test_*.py *_test.py`` (pyproject.toml does not narrow
# it), and ``pytest tests`` recurses into subdirectories.
_MODULE_GLOBS = ("test_*.py", "*_test.py")
_TEST_PATH = re.compile(
    r"^tests/(?:[A-Za-z0-9_]+/)*(?:test_[A-Za-z0-9_]+|[A-Za-z0-9_]+_test)\.py$"
)
# The only pytest options the fast recipe may pass. Every other option is refused, because
# each listed module must run whole: an option can deselect tests (``--ignore``,
# ``--deselect``, ``-k``, ``-m``) or run none and still exit 0 (``--collect-only``,
# ``--setup-only``, ``--setup-plan``), and a denylist cannot keep up with pytest's options or
# its plugins'. Output verbosity changes nothing that runs; ``-p`` is allowed only to disable
# the cache provider, never to load a plugin. ``-n`` and ``--dist`` say how many processes run
# the listed modules and that a module stays whole; the value of ``-n`` is the one variable
# Repo.mk declares, and that declaration is checked too.
_COMMAND = ("@$(PYTHON)", "-m", "pytest")
_ALLOWED_FLAGS = frozenset({"-q", "-v", "--dist=loadfile"})
_ALLOWED_PLUGIN_ARGS = frozenset({"no:cacheprovider"})
_WORKERS = "$(TEST_WORKERS)"
_WORKERS_DECLARATION = "TEST_WORKERS ?= auto"


class SelectionError(ValueError):
    """Repo.mk does not state a well-formed fast selection or exclusion list."""


def _logical_lines(text: str) -> list[str]:
    """Join backslash-continued physical lines into logical lines."""
    out: list[str] = []
    pending = ""
    for raw in text.splitlines():
        if raw.endswith("\\"):
            pending += raw[:-1] + " "
            continue
        out.append(pending + raw)
        pending = ""
    if pending:
        out.append(pending)
    return out


def fast_selection(text: str) -> list[str]:
    """Return the literal test paths of the ``repo-test-fast`` recipe."""
    lines = _logical_lines(text)
    starts = [
        i for i, line in enumerate(lines) if re.match(rf"^{FAST_TARGET}\s*:", line)
    ]
    if len(starts) != 1:
        raise SelectionError(
            f"expected exactly one {FAST_TARGET} rule, found {len(starts)}"
        )
    if "PYTEST_ADDOPTS" in text:
        # Options injected through the environment never reach the allowlist below.
        raise SelectionError("Repo.mk sets PYTEST_ADDOPTS")
    recipe: list[str] = []
    for line in lines[starts[0] + 1 :]:
        if not line.startswith("\t"):
            break
        recipe.append(line)
    if len(recipe) != 1:
        raise SelectionError(
            f"{FAST_TARGET} recipe must be one pytest command, found {len(recipe)} lines"
        )
    tokens = recipe[0].split()
    # The command itself is fixed: make's ``-`` prefix would ignore pytest's exit status, and
    # an environment assignment or wrapper in front of it would change what runs.
    if tokens[: len(_COMMAND)] != list(_COMMAND):
        raise SelectionError(
            f"{FAST_TARGET} recipe must start with {' '.join(_COMMAND)!r}: {recipe[0].strip()!r}"
        )
    paths: list[str] = []
    args = iter(tokens[len(_COMMAND) :])
    for tok in args:
        if tok in _ALLOWED_FLAGS:
            continue
        if tok == "-p":
            plugin = next(args, None)
            if plugin not in _ALLOWED_PLUGIN_ARGS:
                raise SelectionError(
                    f"{FAST_TARGET} passes an option outside the allowlist: -p {plugin!r}"
                )
            continue
        if tok == "-n":
            # Make expands the variable into the command, so any other declaration of it could
            # carry an option past this allowlist.
            declared = [
                line
                for line in lines
                if re.search(r"\bTEST_WORKERS\b\s*[:+?!]*=", line)
                and not line.startswith("#")
            ]
            value = next(args, None)
            if value != _WORKERS or declared != [_WORKERS_DECLARATION]:
                raise SelectionError(
                    f"{FAST_TARGET} takes its workers from {_WORKERS_DECLARATION!r}:"
                    f" -n {value!r}, {declared}"
                )
            continue
        if tok.startswith("-"):
            raise SelectionError(
                f"{FAST_TARGET} passes an option outside the allowlist: {tok!r}"
            )
        if not tok.startswith("tests/"):
            raise SelectionError(
                f"{FAST_TARGET} passes a pytest argument that is not a test path: {tok!r}"
            )
        paths.append(tok)
    if not paths:
        raise SelectionError(f"{FAST_TARGET} recipe names no test path")
    for path in paths:
        if not _TEST_PATH.match(path):
            raise SelectionError(
                f"{FAST_TARGET} names a non-literal test path: {path!r}"
            )
    return paths


def exclusions(text: str) -> dict[str, str]:
    """Return ``REPO_TEST_SLOW`` entries mapped to the comment that justifies each.

    The list is declared as ``REPO_TEST_SLOW :=`` followed by one
    ``REPO_TEST_SLOW += tests/test_x.py`` per module, each directly preceded by
    a ``#`` comment giving the reason. An entry without a reason is an error.
    """
    reasons: dict[str, str] = {}
    declared = False
    comment: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            comment.append(stripped.lstrip("#").strip())
            continue
        match = re.match(rf"^{EXCLUSION_VARIABLE}\s*(:=|\+=|=)\s*(.*)$", stripped)
        if match is None:
            comment = []
            continue
        operator, value = match.groups()
        if operator != "+=":
            if declared:
                raise SelectionError(f"{EXCLUSION_VARIABLE} is assigned more than once")
            declared = True
            if value.strip():
                raise SelectionError(
                    f"{EXCLUSION_VARIABLE} must start empty; add entries with +="
                )
            comment = []
            continue
        entries = value.split()
        if len(entries) != 1 or not _TEST_PATH.match(entries[0]):
            raise SelectionError(
                f"each {EXCLUSION_VARIABLE} += line names exactly one test path: {line!r}"
            )
        reason = " ".join(part for part in comment if part)
        if not reason:
            raise SelectionError(f"{entries[0]} is excluded without a reason comment")
        if entries[0] in reasons:
            raise SelectionError(f"{entries[0]} is excluded twice")
        reasons[entries[0]] = reason
        comment = []
    return reasons


def unclassified(text: str, modules: list[str]) -> dict[str, list[str]]:
    """Classify *modules* against *text*; return every violation by kind."""
    fast = fast_selection(text)
    slow = exclusions(text)
    fast_set = set(fast)
    on_disk = set(modules)
    return {
        "unselected": sorted(m for m in on_disk if m not in fast_set and m not in slow),
        "both": sorted(fast_set & set(slow)),
        "duplicate_fast": sorted({p for p in fast if fast.count(p) > 1}),
        "missing_on_disk": sorted((fast_set | set(slow)) - on_disk),
    }


def _modules() -> list[str]:
    found = {
        f"tests/{p.relative_to(TESTS).as_posix()}"
        for pattern in _MODULE_GLOBS
        for p in TESTS.rglob(pattern)
        if "__pycache__" not in p.parts
    }
    return sorted(found)


def test_every_test_module_is_selected_or_excluded_with_reason() -> None:
    violations = unclassified(REPO_MK.read_text(encoding="utf-8"), _modules())
    assert violations == {
        "unselected": [],
        "both": [],
        "duplicate_fast": [],
        "missing_on_disk": [],
    }


def test_guard_is_itself_fast_selected() -> None:
    assert "tests/test_ci_selection_guard.py" in fast_selection(
        REPO_MK.read_text(encoding="utf-8")
    )


def test_parent_lane_modules_are_collected() -> None:
    fast = set(fast_selection(REPO_MK.read_text(encoding="utf-8")))
    assert {"tests/test_authority_pin_move.py", "tests/test_suite_baseline.py"} <= fast


_FIXTURE = """\
REPO_TEST_SLOW :=
# End-to-end product build; runs only in repo-test.
REPO_TEST_SLOW += tests/test_c.py

repo-test-fast: ## fast
\t@$(PYTHON) -m pytest -q tests/test_a.py \\
\t\ttests/test_b.py

repo-test:
\t@$(PYTHON) -m pytest -q tests
"""


def test_fixture_fully_classified_passes() -> None:
    modules = ["tests/test_a.py", "tests/test_b.py", "tests/test_c.py"]
    assert unclassified(_FIXTURE, modules) == {
        "unselected": [],
        "both": [],
        "duplicate_fast": [],
        "missing_on_disk": [],
    }
    assert exclusions(_FIXTURE) == {
        "tests/test_c.py": "End-to-end product build; runs only in repo-test."
    }


def test_module_omitted_from_both_lists_fails() -> None:
    modules = [
        "tests/test_a.py",
        "tests/test_b.py",
        "tests/test_c.py",
        "tests/test_new.py",
    ]
    assert unclassified(_FIXTURE, modules)["unselected"] == ["tests/test_new.py"]


def test_module_in_both_lists_fails() -> None:
    text = _FIXTURE.replace("tests/test_b.py\n", "tests/test_b.py tests/test_c.py\n")
    assert unclassified(
        text, ["tests/test_a.py", "tests/test_b.py", "tests/test_c.py"]
    )["both"] == ["tests/test_c.py"]


def test_stale_entry_fails() -> None:
    assert unclassified(_FIXTURE, ["tests/test_a.py", "tests/test_b.py"])[
        "missing_on_disk"
    ] == ["tests/test_c.py"]


def test_exclusion_without_reason_is_refused() -> None:
    text = _FIXTURE.replace("# End-to-end product build; runs only in repo-test.\n", "")
    with pytest.raises(SelectionError, match="without a reason"):
        exclusions(text)


def test_non_literal_fast_path_is_refused() -> None:
    text = _FIXTURE.replace("tests/test_b.py", "tests/")
    with pytest.raises(SelectionError, match="non-literal"):
        fast_selection(text)


def test_missing_fast_rule_is_refused() -> None:
    with pytest.raises(SelectionError, match="exactly one"):
        fast_selection(_FIXTURE.replace("repo-test-fast:", "repo-test-quick:"))


def test_workers_come_from_the_one_declared_variable() -> None:
    parallel = _FIXTURE.replace(
        "pytest -q tests/test_a.py",
        "pytest -q -n $(TEST_WORKERS) --dist=loadfile tests/test_a.py",
    )
    declared = "TEST_WORKERS ?= auto\n" + parallel
    assert fast_selection(declared) == ["tests/test_a.py", "tests/test_b.py"]
    for refused in (
        parallel,
        "TEST_WORKERS ?= auto --co\n" + parallel,
        declared + "\nTEST_WORKERS := 1 --co\n",
        declared + "\nrepo-test-fast: TEST_WORKERS = 1 --co\n",
        declared.replace("-n $(TEST_WORKERS)", "-n $(OTHER)"),
        declared.replace("--dist=loadfile", "--dist=each"),
    ):
        with pytest.raises(SelectionError):
            fast_selection(refused)


# -- auditor findings (PR #81 audit at d83e4ac) -----------------------------
# Builder: do not edit, move or delete these tests.


def test_audit_option_naming_a_test_path_in_the_fast_recipe_is_refused() -> None:
    # pytest --ignore drops a listed module from collection; the guard must not count it as
    # fast-selected ("each file runs whole; nothing is skipped or deselected").
    text = _FIXTURE.replace(
        "pytest -q tests/test_a.py",
        "pytest -q --ignore=tests/test_b.py tests/test_a.py",
    )
    with pytest.raises(SelectionError):
        fast_selection(text)


def test_audit_every_module_pytest_collects_is_classified(
    tmp_path, monkeypatch
) -> None:
    # pytest's default python_files is "test_*.py *_test.py" and pyproject.toml does not narrow
    # it, so `pytest tests` collects tests/x_test.py; the guard must see such a module too.
    import sys

    (tmp_path / "test_a.py").write_text("")
    (tmp_path / "b_test.py").write_text("")
    monkeypatch.setattr(sys.modules[__name__], "TESTS", tmp_path)
    assert "tests/b_test.py" in _modules()


# -- auditor findings (PR #81 audit at 029dd19) -----------------------------
# Options that make pytest run no listed test (and exit 0 even when a test would fail) are not in
# the deselecting denylist; each file must still run whole. Builder: do not edit, move or delete.


@pytest.mark.parametrize(
    "option", ["--co", "--collect-only", "--setup-only", "--setup-plan"]
)
def test_audit_option_that_runs_no_test_is_refused(option) -> None:
    text = _FIXTURE.replace(
        "pytest -q tests/test_a.py", f"pytest -q {option} tests/test_a.py"
    )
    with pytest.raises(SelectionError):
        fast_selection(text)


# -- auditor findings (PR #81 audit at 99db0d1) -----------------------------
# The allowlist judges only tokens after `pytest`. Before it, make's `-` prefix ignores pytest's
# exit status (a failing selection passes CI), and a PYTEST_ADDOPTS assignment injects options the
# allowlist never sees (e.g. --co). Builder: do not edit, move or delete these tests.


@pytest.mark.parametrize(
    "prefix",
    ["\t-@$(PYTHON) -m pytest", "\t@PYTEST_ADDOPTS=--co $(PYTHON) -m pytest"],
    ids=["make_ignore_errors", "pytest_addopts"],
)
def test_audit_recipe_prefix_that_hides_or_skips_tests_is_refused(prefix) -> None:
    text = _FIXTURE.replace("\t@$(PYTHON) -m pytest", prefix)
    with pytest.raises(SelectionError):
        fast_selection(text)
