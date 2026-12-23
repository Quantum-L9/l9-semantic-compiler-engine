"""Stage 13 refuses a declaration it cannot read with a typed error that names the field.

``compile_product`` read sections, lists and keys of the ProductTopology and the RepositorySpec before anything
judged their shape, so a section that is no mapping ended in a raw ``AttributeError``, ``TypeError`` or
``KeyError``. What a readable declaration leaves open is still an unresolved gate and never a refusal here.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes.node_birth import (
    agent_instructions,
    architecture_spec,
)
from l9_semantic_compiler.product import compiler
from l9_semantic_compiler.product.compiler import (
    compile_product,
    require_readable_declarations,
)

FILES = {
    "topology": "product-topology.yaml",
    "repository": "repository-spec.yaml",
    "workflow": "workflow-spec.yaml",
}


@pytest.fixture(scope="module")
def product(tmp_path_factory) -> dict[str, Path]:
    return sbn.write_product(tmp_path_factory.mktemp("product") / "p", "slots")


@pytest.fixture(scope="module")
def documents(product) -> dict[str, Any]:
    return {name: yaml.safe_load(product[f"{name}_path"].read_text()) for name in FILES}


def _with(documents, name: str, path: str, value: Any) -> list[Any]:
    changed = copy.deepcopy(documents)
    *parents, last = path.split(".")
    node = changed[name]
    for key in parents:
        node = node.setdefault(key, {})
    if value is KeyError:
        del node[last]
    else:
        node[last] = value
    return [changed[name] for name in FILES]


def _sections() -> list[Any]:
    found = []
    for name, (needed, optional) in (
        ("topology", compiler._TOPOLOGY_SECTIONS),
        ("repository", compiler._REPOSITORY_SECTIONS),
    ):
        for path in (*needed, *optional):
            values = ["x", [[]], 7] + ([None, []] if path in needed else [])
            found += [pytest.param(name, path, v, id=f"{path}={v!r}") for v in values]
    return found


@pytest.mark.parametrize(("name", "path", "value"), _sections())
def test_a_section_that_is_no_mapping_is_named(documents, name, path, value):
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(*_with(documents, name, path, value))
    label = FILES[name].removesuffix(".yaml")
    assert f"{label}: {path} is not a mapping" in refused.value.diagnostics["problems"]


@pytest.mark.parametrize("value", [None, [], {}])
@pytest.mark.parametrize("path", compiler._TOPOLOGY_SECTIONS[1])
def test_an_optional_section_may_be_empty_in_any_form(documents, path, value):
    require_readable_declarations(*_with(documents, "topology", path, value))


@pytest.mark.parametrize("value", ["x", 7, {"a": 1}, [None], [[]], ["x"]])
@pytest.mark.parametrize("path", compiler._TOPOLOGY_ENTRY_LISTS)
def test_a_list_of_entries_holds_mappings(documents, path, value):
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(*_with(documents, "topology", path, value))
    assert f"{path} is not a list of mappings" in str(refused.value.diagnostics)


@pytest.mark.parametrize("value", [[[]], [{}], 7])
@pytest.mark.parametrize("path", compiler._TOPOLOGY_REFERENCE_LISTS)
def test_a_list_of_references_holds_no_container(documents, path, value):
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(*_with(documents, "topology", path, value))
    assert path in str(refused.value.diagnostics)


@pytest.mark.parametrize(
    ("name", "path"),
    [
        (name, path)
        for name, file in FILES.items()
        for path in compiler._LISTS[file.removesuffix(".yaml")]
    ],
)
def test_a_number_is_no_list(documents, name, path):
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(*_with(documents, name, path, 7))
    assert f"{path} is not a list" in str(refused.value.diagnostics)


@pytest.mark.parametrize("path", ["capabilities.provides", "ports.inbound"])
def test_a_number_is_no_list_of_contracts(documents, path):
    entry = {"port_ref": "example.port/p", "contract_refs": 7}
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(*_with(documents, "topology", path, [entry]))
    assert f"{path}[0].contract_refs is not a list" in str(refused.value.diagnostics)


@pytest.mark.parametrize("path", compiler._TOPOLOGY_KEYS)
def test_a_needed_key_is_named(documents, path):
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(*_with(documents, "topology", path, KeyError))
    assert refused.value.diagnostics["problems"] == [
        f"product-topology: {path} is not declared"
    ]


def test_every_problem_is_named_at_once(documents):
    topology, repository, workflow = _with(documents, "topology", "ports", "x")
    topology["state"] = None
    repository["unknowns"] = []
    with pytest.raises(InvalidSpec) as refused:
        require_readable_declarations(topology, repository, workflow)
    assert refused.value.diagnostics["problems"] == [
        "product-topology: ports is not a mapping",
        "product-topology: state is not a mapping",
        "repository-spec: unknowns is not a mapping",
    ]


def test_the_stage_and_the_command_refuse_it(capsys, documents, tmp_path):
    args = sbn.write_product(tmp_path / "p", "slots")
    topology, *_ = _with(documents, "topology", "interfaces", [])
    args["topology_path"].write_text(yaml.safe_dump(topology, sort_keys=False))
    with pytest.raises(InvalidSpec):
        compile_product(**args)
    capsys.readouterr()
    code = main(
        [
            "implementation-build",
            "--source-root",
            str(args["topology_path"].parent),
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert (code, report["typed_failure"]) == (
        2,
        "l9.semantic-compiler.error/INVALID_SPEC",
    )


@pytest.mark.parametrize("value", ["x", [[]], 7])
@pytest.mark.parametrize("section", ["commands", "mission"])
def test_a_repository_section_that_is_no_mapping_declares_nothing(section, value):
    """The birth files read it as an absent one: the file is withheld and the Unknown named."""
    manifest = {
        "product": {"id": "example.product", "kind": "node"},
        "manifest_digest": "sha256:" + "a" * 64,
    }
    found = []
    bound = {"product_binding": {"product_ref": "example.product"}}
    for repository in (bound, bound | {section: value}):
        found.append(
            (
                agent_instructions(repository, manifest),
                architecture_spec(
                    repository,
                    manifest,
                    coordinate="example/product",
                    sources={},
                    upstream=None,
                ),
            )
        )
    assert found[0] == found[1]


@pytest.mark.parametrize("value", ["x", [[]], 7])
def test_the_lock_command_refuses_a_conformance_section_that_is_no_mapping(
    documents, monkeypatch, tmp_path, value
):
    """Everything before it is the store; the section is judged before anything is written."""
    args = sbn.write_product(tmp_path / "p", "slots")
    topology, *_ = _with(documents, "topology", "conformance", value)
    args["topology_path"].write_text(yaml.safe_dump(topology, sort_keys=False))
    lock = args["topology_path"].parent / "new" / "semantics.lock.yaml"
    monkeypatch.setattr(compiler, "_canonical_tree", lambda *_: (None, None))
    monkeypatch.setattr(compiler, "_canonical_blob", lambda *_: b"{}")
    monkeypatch.setattr(compiler, "_verify_canonical_catalog", lambda *_: {})
    monkeypatch.setattr(compiler, "_applicable_catalogs", lambda *_: ())
    with pytest.raises(InvalidSpec, match="conformance is not a mapping"):
        compiler.generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=tmp_path,
            authority_revision=compiler._CANONICAL_AUTHORITY_REVISION,
            lock_path=lock,
        )
    assert not lock.exists()
