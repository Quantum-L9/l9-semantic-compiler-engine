"""A born node repository runs its own phases (docs/adr/0004, docs/adr/0014).

The node build is laid over the product source, Core stamps its own files, and ``make setup``,
``validate``, ``check`` and ``test`` run through the emitted ``Repo.mk`` in a fresh virtual environment.
Prerequisites and provisioning are those of ``tests/test_born_dependency_phases.py``; ``setup`` also
installs the product's declared Gate SDK, so it needs that repository to be readable.
"""

from __future__ import annotations

import shutil

from test_born_dependency_phases import assert_phases_pass, core
from test_witness_state_unmodified import _node_build, _prepared
from workflow_calculus_overlay import overlay_calculus_ref

__all__ = ["core"]

# The specimen carries no tests of its own.
_TEST = '''"""Product-owned test of the born node."""

from l9_state_node import ACTIONS


def test_the_node_declares_actions() -> None:
    assert ACTIONS
'''


def test_every_phase_of_a_born_node_passes_from_its_emitted_repo_mk(
    tmp_path,
    core,  # noqa: F811
    capsys,
):
    root = _prepared(tmp_path / "product")
    overlay_calculus_ref(root / "workflow-spec.yaml")
    (root / "tests/test_node.py").write_text(_TEST)
    out = tmp_path / "out"
    code, report = _node_build(root, out, capsys)
    assert code == 0, report

    born = tmp_path / "born"
    # What a payload ships: the product's own source, without the compiler's inputs.
    for name in ("src", "tests"):
        shutil.copytree(root / name, born / name)
    shutil.copytree(
        out / "node",
        born,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("evidence"),
    )
    assert_phases_pass(born, core, tmp_path / "venv")
