"""W2-RG0405, RG-05: ``CLAUDE.md`` through ``l9.binding/repository-agent-claude@1`` for every product.

The binding used to read ``canonical_product`` from the literal source ``l9.semantic-compiler``,
which only the compiler's own topology carries. It now selects the product-neutral source alias
``$product``: the resolved ProductManifest of the product being compiled (``engine/compiler.py``
``product_source``). The committed self-host ``CLAUDE.md`` stays byte-identical.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from l9_semantic_compiler.engine.compiler import (
    PRODUCT_MANIFEST_SCHEMA,
    PRODUCT_SOURCE_ALIAS,
    product_source,
)
from l9_semantic_compiler.selfhost.reconcile import reconcile

ROOT = Path(__file__).resolve().parents[1]
BINDINGS = ROOT / "src/l9_semantic_compiler/resources/bindings.yaml"
CLAUDE_BINDING = "l9.binding/repository-agent-claude@1"


def _binding(binding_id: str) -> dict:
    document = yaml.safe_load(BINDINGS.read_text("utf-8"))
    (binding,) = [b for b in document["bindings"] if b["id"] == binding_id]
    return binding


def _selected_sources(value) -> set[str]:
    if isinstance(value, dict):
        if set(value) == {"$select"}:
            return {str(value["$select"]["source"])}
        return set().union(*(_selected_sources(v) for v in value.values()), set())
    if isinstance(value, list):
        return set().union(*(_selected_sources(v) for v in value), set())
    return set()


def test_the_claude_binding_names_no_product_source():
    shape = _binding(CLAUDE_BINDING)["projection"]["shape"]
    assert _selected_sources(shape) == {"$root", PRODUCT_SOURCE_ALIAS}
    assert shape["canonical_product"] == {
        "$select": {"source": PRODUCT_SOURCE_ALIAS, "selector": "$.product.id"}
    }


def _manifest(product_id: str) -> dict:
    return {"schema": PRODUCT_MANIFEST_SCHEMA, "product": {"id": product_id}}


def test_the_alias_is_the_single_product_manifest_whatever_its_ref():
    manifest = _manifest("l9.any-product")
    sources = {
        "$root": {"schema": "l9.repository-semantics/v1"},
        "l9.any-product": {"schema": "l9.product-topology/v1"},
        "l9.product-manifest/l9.any-product": manifest,
    }
    assert product_source(sources) is manifest


def test_the_alias_is_absent_unless_exactly_one_manifest_is_a_source():
    assert product_source({"$root": {}, "l9.x": {"schema": "other"}}) is None
    assert (
        product_source(
            {
                "l9.product-manifest/a": _manifest("a"),
                "l9.product-manifest/b": _manifest("b"),
            }
        )
        is None
    )
    # An alias-shaped key is never itself a candidate.
    assert product_source({"$product": _manifest("a")}) is None


def test_the_committed_self_host_claude_md_is_byte_identical(tmp_path):
    # The committed documents cite the ProductManifest of the committed tree. Since CNV-17
    # (product_authored_source, admitted at Foundation v3.57.0 f2e8d0a5) the realization gate reads
    # the repository's own committed bytes, so the inputs are a pristine git clone of HEAD: a copied
    # tree has no commit to bind (always unrealized), and the working checkout may carry untracked
    # residue such as an editable install's *.egg-info (also unrealized).
    pristine = tmp_path / "committed"
    subprocess.run(
        ["git", "clone", "--quiet", "--no-hardlinks", str(ROOT), str(pristine)],
        check=True,
    )
    # As before: CLAUDE.md is absent and must be produced; AGENTS.md is the committed one.
    (pristine / "CLAUDE.md").unlink()
    result = reconcile(pristine)
    assert set(result.compiler_statuses.values()) == {"succeeded"}
    assert (pristine / "CLAUDE.md").read_bytes() == (ROOT / "CLAUDE.md").read_bytes()
    assert (pristine / "AGENTS.md").read_bytes() == (ROOT / "AGENTS.md").read_bytes()


# The emitter every product repository uses (``passes/node_birth.py`` ``agent_instructions``).


def _committed_generated_digest() -> str:
    for line in (ROOT / "CLAUDE.md").read_text("utf-8").splitlines():
        if line.startswith("- **generated_digest**: "):
            return line.split(": ", 1)[1]
    raise AssertionError("committed CLAUDE.md carries no generated_digest")


def test_the_compiler_product_projects_the_committed_claude_content():
    from l9_semantic_compiler.passes.node_birth import agent_instructions
    from l9_semantic_compiler.product.compiler import compile_product

    product = compile_product()
    payload, unknowns = agent_instructions(
        product.repository_ir["payload"], product.product_manifest
    )
    assert unknowns == []
    assert payload["canonical_product"] == "l9.semantic-compiler"
    assert payload["validation"] == "python -m pytest"
    metadata = payload["_l9_projection_metadata"]
    assert metadata["projection_profile_ref"] == CLAUDE_BINDING
    # The projected content is exactly the committed self-host CLAUDE.md's content.
    assert metadata["generated_digest"] == _committed_generated_digest()


def test_another_product_gets_its_own_product_and_is_deterministic(tmp_path):
    from test_acceptance_l9_state import _specimen_args

    from l9_semantic_compiler.passes.node_birth import agent_instructions
    from l9_semantic_compiler.product.compiler import compile_product

    product = compile_product(**_specimen_args(tmp_path))
    manifest = product.product_manifest
    first = agent_instructions(product.repository_ir["payload"], manifest)
    second = agent_instructions(product.repository_ir["payload"], manifest)
    assert first == second
    payload, unknowns = first
    assert unknowns == []
    assert payload["canonical_product"] == manifest["product"]["id"] == "l9.state"
    assert payload["_l9_projection_metadata"]["semantic_input_digests"] == {
        "l9.product-manifest/l9.state": manifest["manifest_digest"]
    }


def test_an_undeclared_validation_command_withholds_claude_md():
    from l9_semantic_compiler.passes.node_birth import agent_instructions
    from l9_semantic_compiler.product.compiler import compile_product

    product = compile_product()
    repository = dict(product.repository_ir["payload"])
    repository["commands"] = {
        k: v for k, v in repository["commands"].items() if k != "validate"
    }
    assert agent_instructions(repository, product.product_manifest) == (
        None,
        [
            {
                "field": "commands.validate",
                "reason": "the RepositorySpec declares no validation command",
                "blocks": "CLAUDE.md",
            }
        ],
    )


# Through the standalone repo-contracts command (CTO RG05-2 = option 2): non-node products get
# CLAUDE.md; a Node repository's output is unchanged in this lane (an open follow-up).


def test_repo_contracts_gives_a_dependency_product_its_claude_md(tmp_path, capsys):
    from test_nonnode_architecture_spec import _dependency_root, _repo_contracts

    root = _dependency_root(tmp_path)
    out = tmp_path / "out"
    report = _repo_contracts(root, out, capsys)
    assert "CLAUDE.md" in report["files"]
    text = (out / "CLAUDE.md").read_text("utf-8")
    assert "- **canonical_product**: l9.semantic-compiler\n" in text
    assert f"- **projection_profile_ref**: {CLAUDE_BINDING}\n" in text
    ownership = yaml.safe_load((out / ".l9/ownership.yaml").read_text("utf-8"))
    assert "CLAUDE.md" in ownership["compiler_derived"]


def test_repo_contracts_emits_no_claude_md_for_a_node_product(tmp_path, capsys):
    from test_tooling_profile import _repo_contracts as node_repo_contracts
    from test_tooling_profile import _state

    out = tmp_path / "out"
    assert node_repo_contracts(_state(tmp_path), out) == 0
    capsys.readouterr()
    assert not (out / "CLAUDE.md").exists()
