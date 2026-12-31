"""repo-test-fast admits a new module by pure line insertion (scu-2026-12/R2).

Lanes register their fast test module in the ``repo-test-fast`` recipe of
``Repo.mk``. When modules were appended at the end, every addition edited the
previous last line (to add its ``\\`` continuation), so any two lanes that
appended concurrently conflicted textually. The recipe now lists one module per
line, sorted, above one fixed final line that never changes. Adding a module is
therefore a single inserted line that edits no existing line, and two lanes
whose modules fall in different gaps of the sorted list merge without conflict.

These tests pin that layout and prove the merge property with ``git merge-tree``
on two simulated concurrent additions.
"""

from __future__ import annotations

import bisect
import difflib
import importlib.util
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_MK = ROOT / "Repo.mk"
FAST_TARGET = "repo-test-fast:"
COMMAND_LINE = (
    "\t@$(PYTHON) -m pytest -q -p no:cacheprovider"
    " -n $(TEST_WORKERS) --dist=loadfile \\"
)
FIXED_FINAL = "tests/test_ci_selection_guard.py"
MODULE_PREFIX = "\t\t"
CONTINUATION = " \\"


def _guard():
    spec = importlib.util.spec_from_file_location(
        "_r2_ci_selection_guard", ROOT / "tests" / "test_ci_selection_guard.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _recipe_span(lines: list[str]) -> tuple[int, int]:
    """Return [first module line, fixed final line] indices of the recipe."""
    starts = [i for i, line in enumerate(lines) if line.startswith(FAST_TARGET)]
    assert len(starts) == 1, f"expected one {FAST_TARGET} rule, found {len(starts)}"
    command = starts[0] + 1
    assert lines[command] == COMMAND_LINE, lines[command]
    end = command + 1
    while lines[end].endswith(CONTINUATION):
        end += 1
    return command + 1, end


def _modules(lines: list[str], first: int, final: int) -> list[str]:
    body = [
        line.removeprefix(MODULE_PREFIX).removesuffix(CONTINUATION)
        for line in lines[first:final]
    ]
    return body + [lines[final].removeprefix(MODULE_PREFIX)]


def insert_module(text: str, module: str) -> str:
    """Apply the recipe's own rule: insert ``module`` in sorted position above the final line."""
    lines = text.split("\n")
    first, final = _recipe_span(lines)
    body = _modules(lines, first, final)[:-1]
    assert module not in body and module != FIXED_FINAL
    position = first + bisect.bisect_left(body, module)
    lines.insert(position, f"{MODULE_PREFIX}{module}{CONTINUATION}")
    return "\n".join(lines)


def _gap(text: str, module: str) -> int:
    lines = text.split("\n")
    first, final = _recipe_span(lines)
    return bisect.bisect_left(_modules(lines, first, final)[:-1], module)


def test_recipe_is_sorted_above_a_fixed_final_line() -> None:
    lines = REPO_MK.read_text(encoding="utf-8").split("\n")
    first, final = _recipe_span(lines)
    modules = _modules(lines, first, final)
    body = modules[:-1]
    assert modules[-1] == FIXED_FINAL
    assert not lines[final].endswith("\\")
    assert all(line.startswith(MODULE_PREFIX) for line in lines[first : final + 1])
    assert body == sorted(body)
    assert len(set(modules)) == len(modules)
    # The comment directly above the rule states the insertion rule.
    assert "insert new modules in sorted position" in lines[first - 3]
    # The guard reads exactly this list.
    assert _guard().fast_selection("\n".join(lines)) == modules


def test_adding_a_module_edits_no_existing_line() -> None:
    before = REPO_MK.read_text(encoding="utf-8")
    for module in ("tests/audit/test_0000_r2_probe.py", "tests/test_zzzz_r2_probe.py"):
        after = insert_module(before, module)
        opcodes = difflib.SequenceMatcher(
            a=before.split("\n"), b=after.split("\n"), autojunk=False
        ).get_opcodes()
        changed = [op for op in opcodes if op[0] != "equal"]
        assert len(changed) == 1 and changed[0][0] == "insert", changed
        assert changed[0][4] - changed[0][3] == 1


def _git(
    repo: Path, *args: str, stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "r2",
        "GIT_AUTHOR_EMAIL": "r2@example.invalid",
        "GIT_COMMITTER_NAME": "r2",
        "GIT_COMMITTER_EMAIL": "r2@example.invalid",
    }
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        input=stdin,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _commit(repo: Path, text: str, parent: str | None = None) -> str:
    blob = _git(repo, "hash-object", "-w", "--stdin", stdin=text).stdout.strip()
    tree = _git(repo, "mktree", stdin=f"100644 blob {blob}\tRepo.mk\n").stdout.strip()
    args = ["commit-tree", tree, "-m", "r2"] + (["-p", parent] if parent else [])
    result = _git(repo, *args)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_concurrent_additions_merge_without_conflict(tmp_path: Path) -> None:
    base = REPO_MK.read_text(encoding="utf-8")
    lane_a = "tests/audit/test_0000_r2_lane_a.py"
    lane_b = "tests/test_zzzz_r2_lane_b.py"
    # The two simulated lanes land in different gaps of the sorted list.
    assert _gap(base, lane_a) != _gap(base, lane_b)

    assert _git(tmp_path, "init", "-q").returncode == 0
    root = _commit(tmp_path, base)
    ours = _commit(tmp_path, insert_module(base, lane_a), root)
    theirs = _commit(tmp_path, insert_module(base, lane_b), root)

    merged = _git(tmp_path, "merge-tree", "--write-tree", ours, theirs)
    assert merged.returncode == 0, merged.stdout + merged.stderr
    tree = merged.stdout.splitlines()[0]
    text = _git(tmp_path, "cat-file", "blob", f"{tree}:Repo.mk").stdout

    # The merge equals applying both additions in sequence, and the guard accepts it.
    assert text == insert_module(insert_module(base, lane_a), lane_b)
    selection = _guard().fast_selection(text)
    assert {lane_a, lane_b} <= set(selection)
    assert selection[-1] == FIXED_FINAL
