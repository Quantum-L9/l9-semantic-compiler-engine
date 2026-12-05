"""The one ``workflow.calculus_ref`` test overlay for specimens that omit it (W4-STATE G10).

Stage 1 validates every WorkflowSpec against the admitted ``l9.schema/workflow-spec@1``
(``src/l9_semantic_compiler/resources/workflow_spec.schema.yaml``), which requires
``workflow.calculus_ref``. Several committed specimens predate that enforcement and omit it, so
a test that needs a later stage to run applies this overlay to its *temporary copy* only. The
committed specimen bytes are never touched, and ``tests/test_workflow_spec_seed_schema.py``
proves that each raw specimen still refuses at Stage 1 (the real product result, gap G10-P).

The value is not chosen here. It is the compiler's own admitted self-host declaration,
``workflow-spec.yaml:10`` (``workflow.calculus_ref``), read at import and checked against the
admitted foundation's ``semantic_compiler.yaml:137`` (``workflow_semantics.workflow_calculus_ref``).
"""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_SELF_HOST = _ROOT / "workflow-spec.yaml"
_ADMITTED = (
    _ROOT
    / "authority/admitted/semantic-compiler-foundation/semantics/semantic_compiler.yaml"
)


def _admitted_calculus_ref() -> str:
    declared = yaml.safe_load(_SELF_HOST.read_text())["workflow"]["calculus_ref"]
    admitted = yaml.safe_load(_ADMITTED.read_text())
    named = admitted["workflow_semantics"]["workflow_calculus_ref"]
    if declared != named:
        raise AssertionError(
            f"self-host calculus_ref {declared!r} differs from the admitted {named!r}"
        )
    return declared


CALCULUS_REF = _admitted_calculus_ref()

_SEMANTIC_OWNER = re.compile(r"^(  semantic_owner:[^\n]*\n)", re.MULTILINE)


def overlay_calculus_ref(workflow_path: Path) -> Path:
    """Add ``workflow.calculus_ref`` to a temporary WorkflowSpec copy that omits it.

    A text insertion after ``workflow.semantic_owner``, so every other byte is unchanged. A
    path under ``tests/specimens`` is refused: committed specimens are immutable evidence.
    """
    resolved = workflow_path.resolve()
    if (_ROOT / "tests" / "specimens") in resolved.parents:
        raise AssertionError(
            f"refusing to overlay a committed specimen: {workflow_path}"
        )
    text = resolved.read_text()
    if yaml.safe_load(text)["workflow"].get("calculus_ref") is not None:
        return workflow_path
    updated, count = _SEMANTIC_OWNER.subn(
        rf"\1  calculus_ref: {CALCULUS_REF}\n", text, count=1
    )
    if count != 1:
        raise AssertionError(f"no workflow.semantic_owner line in {workflow_path}")
    resolved.write_text(updated)
    return workflow_path


def overlaid_root(root: Path) -> Path:
    """The source root a test should compile: an overlaid temporary copy, or the input.

    For a committed specimen whose WorkflowSpec omits ``workflow.calculus_ref``, returns a
    temporary copy of the whole tree (outside ``tests/specimens``, so every declared input keeps
    its root-relative path) with the overlay applied; the committed bytes are not touched. A
    root that is already a temporary copy is overlaid in place and returned as is.
    """
    workflow = root / "workflow-spec.yaml"
    if yaml.safe_load(workflow.read_text())["workflow"].get("calculus_ref"):
        return root
    if (_ROOT / "tests" / "specimens") not in root.resolve().parents:
        overlay_calculus_ref(workflow)  # already a temporary copy: overlay in place
        return root
    copy = Path(tempfile.mkdtemp(prefix="g10-overlay-")) / root.name
    shutil.copytree(root, copy)
    overlay_calculus_ref(copy / "workflow-spec.yaml")
    return copy
