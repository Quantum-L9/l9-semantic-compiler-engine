from pathlib import Path
import pytest, yaml
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.selectors import select
from l9_semantic_compiler.ir.dependency import DependencyGraph
from l9_semantic_compiler.engine.errors import (
    DependencyCycle,
    InvalidProfile,
    TargetBindingMissing,
)
from l9_semantic_compiler.passes.bind import BindingRegistry, DEFAULT_BINDINGS_PATH


def test_digest_deterministic_mapping_order():
    assert digest({"b": 2, "a": 1}) == digest({"a": 1, "b": 2})


def test_selector_field_and_wildcard():
    d = {"items": [{"id": "a"}, {"id": "b"}]}
    assert select(d, "$.items[*].id") == ["a", "b"]


def test_selector_filter():
    d = {"items": [{"id": "a", "tags": ["x"]}, {"id": "b", "tags": []}]}
    assert select(d, '$.items[?(@.tags contains "x")]')[0]["id"] == "a"


def test_dependency_cycle_rejected():
    g = DependencyGraph()
    g.add("a", "b")
    g.add("b", "a")
    with pytest.raises(DependencyCycle):
        g.topological()


def test_dependency_affected_closure():
    g = DependencyGraph()
    g.add("b", "a")
    g.add("c", "b")
    assert g.affected_dependents("a") == ("b", "c")


def test_binding_registry_requires_explicit_binding():
    b = BindingRegistry(DEFAULT_BINDINGS_PATH)
    with pytest.raises(TargetBindingMissing):
        b.compose(["missing/v1"])


def test_binding_registry_rejects_duplicate_identity(tmp_path):
    path = tmp_path / "bindings.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-compiler-local-bindings/v1",
                "bindings": [
                    {
                        "id": "dup/v1",
                        "source_ir": "a",
                        "target_ir": "b",
                        "target": "yaml",
                    },
                    {
                        "id": "dup/v1",
                        "source_ir": "x",
                        "target_ir": "y",
                        "target": "json",
                    },
                ],
            },
            sort_keys=True,
        )
    )
    with pytest.raises(InvalidProfile, match="duplicate binding identity"):
        BindingRegistry(path)


def test_binding_registry_rejects_malformed_entry(tmp_path):
    path = tmp_path / "bindings.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-compiler-local-bindings/v1",
                "bindings": [{"id": "bad/v1", "source_ir": "a"}],
            },
            sort_keys=True,
        )
    )
    with pytest.raises(InvalidProfile, match="missing required fields"):
        BindingRegistry(path)


def test_binding_registry_rejects_unsupported_target(tmp_path):
    path = tmp_path / "bindings.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-compiler-local-bindings/v1",
                "bindings": [
                    {
                        "id": "bad/v1",
                        "source_ir": "a",
                        "target_ir": "b",
                        "target": "shell",
                    }
                ],
            },
            sort_keys=True,
        )
    )
    with pytest.raises(InvalidProfile, match="unsupported target"):
        BindingRegistry(path)


def test_binding_registry_rejects_wrong_schema(tmp_path):
    path = tmp_path / "bindings.yaml"
    path.write_text(
        yaml.safe_dump({"schema": "wrong/v1", "bindings": []}, sort_keys=True)
    )
    with pytest.raises(InvalidProfile, match="unsupported binding registry schema"):
        BindingRegistry(path)


def test_semantic_registry_rejects_conflicting_duplicate_ref(tmp_path):
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.yaml"
    a.write_text("schema: l9.semantic-spec/v1\nid: l9.same\nrevision: r1\nvalue: a\n")
    b.write_text("schema: l9.semantic-spec/v1\nid: l9.same\nrevision: r1\nvalue: b\n")
    registry = SemanticRegistry()
    registry.add("l9.same", a, revision="r1", semantic_owner="owner")
    from l9_semantic_compiler.engine.errors import AmbiguousSemantics

    with pytest.raises(AmbiguousSemantics, match="duplicate semantic ref"):
        registry.add("l9.same", b, revision="r1", semantic_owner="owner")


def test_semantic_registry_accepts_exact_idempotent_duplicate(tmp_path):
    a = tmp_path / "a.yaml"
    a.write_text("schema: l9.semantic-spec/v1\nid: l9.same\nrevision: r1\n")
    registry = SemanticRegistry()
    first = registry.add("l9.same", a, revision="r1", semantic_owner="owner")
    second = registry.add("l9.same", a, revision="r1", semantic_owner="owner")
    assert first == second
