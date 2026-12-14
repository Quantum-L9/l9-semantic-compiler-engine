"""SCE-09 P1 (CONSTELLATION-ADVANCE): one product build per birth-closure attempt.

SCE-07 measured that ``compile_birth_closure`` compiled the product twice (inside ``rehearse`` and
again in the node branch) and built the target-contract index three times, all from the same
inputs. P1 compiles the product once, where the rehearsal used to compile it first, and hands that
build to ``rehearse``, the node branch and the non-node lowering; ``rehearse`` reuses the index the
build already carries.

Witnesses, on the State specimen ``tests/specimens/l9-state-711da68`` prepared exactly as
``tests/test_birth_closure.py`` does:
* call counts: ``compile_product`` once (was 2), ``_target_contract_index`` once (was 3);
* equivalence: the single-build closure is byte-identical to the closure of the recompute path
  (each consumer compiling and indexing for itself, the pre-P1 data flow);
* refusals: for every refusal scenario the refusal records, and their order, are identical on both
  paths, and a ``compile_product`` failure still propagates as before.
The comparison against unmodified ``main`` (byte-identical closure, median wall time of 5) is in
docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-09-single-product-build.md.
"""

from __future__ import annotations

import contextlib
import hashlib
from collections import Counter
from pathlib import Path

import pytest
import yaml
from test_birth_closure import REVISION, _state

from l9_semantic_compiler.engine.errors import (
    SemanticCompilerError,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.product import birth_closure as bc
from l9_semantic_compiler.product import compiler as pc
from l9_semantic_compiler.product import rehearsal as rh
from l9_semantic_compiler.product.birth_closure import (
    BirthClosureRefused,
    compile_birth_closure,
)


@contextlib.contextmanager
def _counting(monkeypatch):
    counts: Counter[str] = Counter()

    def count(module, name, key):
        original = getattr(module, name)

        def wrapper(*args, **kwargs):
            counts[key] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(module, name, wrapper)

    # compile_product is looked up by name in each consumer module; the index is looked up as a
    # module global of the compiler (compile_product and the public wrapper both resolve it there).
    count(bc, "compile_product", "compile_product")
    count(rh, "compile_product", "compile_product")
    count(pc, "_target_contract_index", "target_contract_index")
    yield counts


def _recompute_path(monkeypatch) -> None:
    """The pre-P1 data flow: the rehearsal compiles and indexes the product itself."""
    original_rehearse = rh.rehearse

    def rehearse_without_product(*args, **kwargs):
        kwargs.pop("product", None)
        return original_rehearse(*args, **kwargs)

    monkeypatch.setattr(bc, "rehearse", rehearse_without_product)
    monkeypatch.setattr(
        rh,
        "_target_contracts",
        lambda product, repository, repo_root: rh.target_contract_index(
            repository, repo_root
        ),
    )


def _closure_bytes(closure, out: Path) -> dict[str, str]:
    bc.write_birth_closure(
        closure, out, product_root=out.parent / "product-root-unused"
    )
    return {
        str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }


def _refusals(args: dict, source_revision: str | None) -> list[dict]:
    with pytest.raises(BirthClosureRefused) as exc:
        compile_birth_closure(source_revision=source_revision, **args)
    return exc.value.diagnostics["refusals"]


def test_one_product_build_and_one_index_per_attempt(tmp_path, monkeypatch):
    args = _state(tmp_path)
    with _counting(monkeypatch) as counts:
        compile_birth_closure(source_revision=REVISION, **args)
    assert counts["compile_product"] == 1
    assert counts["target_contract_index"] == 1


def test_the_recompute_path_really_does_the_pre_p1_work(tmp_path, monkeypatch):
    # Guards the comparison below: the recompute path must exercise the old data flow.
    args = _state(tmp_path)
    _recompute_path(monkeypatch)
    with _counting(monkeypatch) as counts:
        compile_birth_closure(source_revision=REVISION, **args)
    # main's counts: the product compiled twice, each compile indexing once, plus the rehearsal's
    # own index build.
    assert counts["compile_product"] == 2
    assert counts["target_contract_index"] == 3


def test_the_single_build_closure_is_byte_identical_to_the_recompute_path(
    tmp_path, monkeypatch
):
    single = _closure_bytes(
        compile_birth_closure(source_revision=REVISION, **_state(tmp_path / "a")),
        tmp_path / "a-out",
    )
    with monkeypatch.context() as patch:
        _recompute_path(patch)
        recomputed = _closure_bytes(
            compile_birth_closure(source_revision=REVISION, **_state(tmp_path / "b")),
            tmp_path / "b-out",
        )
    assert single.keys() == recomputed.keys()
    assert single == recomputed


def _unbuildable(args: dict) -> dict:
    topology = yaml.safe_load(args["topology_path"].read_text())
    topology["adapters"]["inbound"][0]["implementation_ref"] = (
        "src/l9_state/bindings/gate.py"
    )
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    args["topology_path"].write_bytes(raw)
    repository = yaml.safe_load(args["repository_path"].read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(raw).hexdigest()
    )
    args["repository_path"].write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


@pytest.mark.parametrize(
    ("scenario", "source_revision"),
    [
        ("driver_not_declared", REVISION),
        ("source_revision_missing", None),
        ("node_unbuildable", REVISION),
    ],
)
def test_refusal_records_and_their_order_are_unchanged(
    scenario, source_revision, tmp_path, monkeypatch
):
    def args_for(base: Path) -> dict:
        if scenario == "driver_not_declared":
            return _state(base, driver=None)
        args = _state(base)
        return _unbuildable(args) if scenario == "node_unbuildable" else args

    single = _refusals(args_for(tmp_path / "a"), source_revision)
    with monkeypatch.context() as patch:
        _recompute_path(patch)
        recomputed = _refusals(args_for(tmp_path / "b"), source_revision)
    assert single  # each scenario really refuses
    assert single == recomputed


def test_a_product_compile_failure_still_propagates_unchanged(tmp_path):
    args = _state(tmp_path)
    args["workflow_path"].unlink()  # a missing declaration input fails compile_product
    with pytest.raises(SemanticCompilerError) as exc:
        compile_birth_closure(source_revision=REVISION, **args)
    assert not isinstance(exc.value, BirthClosureRefused)
    assert isinstance(exc.value, UnsatisfiedPrecondition)
