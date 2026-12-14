"""Narrowed exception boundaries (nightly finding L9-PYTHON-BROAD-EXCEPT, issue #190).

Eight ``except Exception`` clauses were narrowed to the errors their operation can actually raise.
For each, these tests pin both halves of the contract:

* every expected read or parse failure still maps to the same typed result as before;
* an unexpected fault (a programming error) now propagates instead of being turned into a
  quiet ``None``, an empty set or a "malformed document" refusal.

The eleven clauses that stay broad are deliberate boundaries (atomic-write cleanup and rollback,
the CLI and pass boundaries, the git object-store wrappers); each carries an inline
``# nosemgrep: l9.baseline.python.broad-except -- <reason>`` above its ``try:``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine import loader
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    InvalidSpec,
    StructuralValidationFailed,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.loader import (
    MalformedYAML,
    load_document,
    load_document_bytes,
    safe_load_yaml,
)
from l9_semantic_compiler.engine.models import ArtifactPlan, ArtifactSpec
from l9_semantic_compiler.passes import bind
from l9_semantic_compiler.passes import pattern_port_obligations as ppo
from l9_semantic_compiler.passes.bind import BindingRegistry
from l9_semantic_compiler.passes.structural import structurally_validate
from l9_semantic_compiler.product import compiler as product_compiler

ROOT = Path(__file__).resolve().parents[1]


class _Bug(RuntimeError):
    """Stands in for a programming error the old broad clauses swallowed."""


def _raise_bug(*_args, **_kwargs):
    raise _Bug("unexpected fault")


# YAML the safe parser refuses with an exception other than YAMLError (Codex review on #195).
_MALFORMED_TAGS = [
    "x: !!timestamp not-a-date\n",  # AttributeError
    "x: !!bool maybe\n",  # KeyError
    "x: !!int ''\n",  # IndexError
    "x: !!int 0xZZ\n",  # ValueError
    "? [a]\n: b\n",  # ConstructorError (a YAMLError)
]


# --- engine/loader.py: safe_load_yaml -----------------------------------------------------------


@pytest.mark.parametrize("text", _MALFORMED_TAGS)
def test_every_parser_refusal_is_malformed_yaml(text):
    with pytest.raises(MalformedYAML):
        safe_load_yaml(text)
    assert issubclass(MalformedYAML, ValueError)


# --- engine/loader.py: load_document_bytes -----------------------------------------------------


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("doc.yaml", b"a: [unclosed\n"),
        ("doc.json", b"{not json"),
        ("doc.yaml", b"\xff\xfe\x00broken"),
        ("doc.json", b"[" * 100_000),
    ],
    ids=["invalid-yaml", "invalid-json", "undecodable-utf8", "pathological-nesting"],
)
def test_malformed_bytes_are_still_invalid_spec(name, raw):
    with pytest.raises(InvalidSpec, match="malformed document"):
        load_document_bytes(name, raw)


@pytest.mark.parametrize("text", _MALFORMED_TAGS)
def test_malformed_yaml_tags_are_invalid_spec(text):
    with pytest.raises(InvalidSpec, match="malformed document"):
        load_document_bytes("doc.yaml", text.encode())


def test_an_unexpected_loader_fault_now_propagates(monkeypatch):
    monkeypatch.setattr(loader, "safe_load_yaml", _raise_bug)
    with pytest.raises(_Bug):
        load_document_bytes("doc.yaml", b"a: 1\n")


# --- passes/bind.py: BindingRegistry ------------------------------------------------------------


def test_an_unreadable_or_malformed_registry_is_still_invalid_profile(tmp_path):
    with pytest.raises(InvalidProfile, match="could not be parsed"):
        BindingRegistry(tmp_path / "absent.yaml")
    bad = tmp_path / "bindings.yaml"
    bad.write_text("a: [unclosed\n")
    with pytest.raises(InvalidProfile, match="could not be parsed"):
        BindingRegistry(bad)


@pytest.mark.parametrize("text", _MALFORMED_TAGS)
def test_a_registry_with_malformed_yaml_tags_is_invalid_profile(tmp_path, text):
    path = tmp_path / "bindings.yaml"
    path.write_text(text)
    with pytest.raises(InvalidProfile, match="could not be parsed"):
        BindingRegistry(path)


def test_an_unexpected_registry_fault_now_propagates(tmp_path, monkeypatch):
    path = tmp_path / "bindings.yaml"
    path.write_text("bindings: {}\n")
    monkeypatch.setattr(bind, "safe_load_yaml", _raise_bug)
    with pytest.raises(_Bug):
        BindingRegistry(path)


# --- passes/structural.py: structurally_validate ------------------------------------------------


def _plan(target: str, content: bytes) -> ArtifactPlan:
    spec = ArtifactSpec(
        artifact_ref="a",
        relative_path="out/a",
        target=target,
        target_ir_digest="d",
        content=content,
    )
    return ArtifactPlan(schema="s", artifacts=(spec,))


@pytest.mark.parametrize(
    ("target", "content"),
    [
        ("json", b"{bad"),
        ("yaml", b"a: [unclosed\n"),
        ("json-schema", b"{}"),
        # A JSON document that is not an object used to fail on `.get` (AttributeError) inside the
        # broad clause; the shape is now checked explicitly, with the same outcome.
        ("json-schema", b"[1, 2]"),
        ("markdown", b"   \n"),
        ("markdown-regions", b"regions: []\n"),
        ("json", b"\xff"),
        ("yaml", b"x: !!timestamp not-a-date\n"),
        ("markdown-regions", b"x: !!bool maybe\n"),
    ],
)
def test_invalid_artifacts_still_fail_structural_validation(target, content):
    with pytest.raises(StructuralValidationFailed):
        structurally_validate(_plan(target, content))


def test_a_valid_json_schema_artifact_still_passes():
    body = {"$schema": "https://json-schema.org/draft/2020-12/schema"}
    structurally_validate(_plan("json-schema", json.dumps(body).encode()))


def test_an_unexpected_structural_fault_now_propagates(monkeypatch):
    monkeypatch.setattr(json, "loads", _raise_bug)
    with pytest.raises(_Bug):
        structurally_validate(_plan("json", b"{}"))


# --- passes/pattern_port_obligations.py: load_pinned_inputs -------------------------------------


def _pinned_lock(tmp_path: Path, revision: str = "r" * 40) -> dict:
    sources = {}
    for name, (
        _,
        blob_sha,
        semantic_digest,
        sha256,
    ) in ppo.PATTERN_DERIVATION_CATALOG_PINS.items():
        path = tmp_path / name
        path.write_text("x: 1\n")
        sources[name] = {
            "source_revision": revision,
            "blob_sha": blob_sha,
            "semantic_digest": semantic_digest,
            "sha256": sha256,
            "path": str(path),
        }
    return {"authority": {"current_global_sources": sources}}


def test_an_unreadable_pinned_catalog_is_still_catalog_bytes_unreadable(tmp_path):
    lock = _pinned_lock(tmp_path)
    (tmp_path / ppo.PATTERN_CATALOG).unlink()
    with pytest.raises(UnresolvedReference) as raised:
        ppo.load_pinned_inputs(lock, tmp_path, "r" * 40)
    assert raised.value.diagnostics["reason"] == "catalog_bytes_unreadable"


def test_a_malformed_pinned_catalog_is_still_catalog_bytes_unreadable(tmp_path):
    lock = _pinned_lock(tmp_path)
    (tmp_path / ppo.PATTERN_CATALOG).write_text("a: [unclosed\n")
    with pytest.raises(UnresolvedReference) as raised:
        ppo.load_pinned_inputs(lock, tmp_path, "r" * 40)
    assert raised.value.diagnostics["reason"] == "catalog_bytes_unreadable"


def test_an_unexpected_pinned_catalog_fault_now_propagates(tmp_path, monkeypatch):
    lock = _pinned_lock(tmp_path)
    monkeypatch.setattr(ppo, "load_document", _raise_bug)
    with pytest.raises(_Bug):
        ppo.load_pinned_inputs(lock, tmp_path, "r" * 40)


# --- product/compiler.py: _pinned_catalog -------------------------------------------------------


def _root_lock() -> dict:
    return yaml.safe_load((ROOT / "semantics.lock.yaml").read_text("utf-8"))


_CATALOG = product_compiler._PRODUCT_TOPOLOGY_SCHEMA_CATALOG


def test_the_pinned_catalog_resolves_from_the_root_lock():
    assert isinstance(
        product_compiler._pinned_catalog(_root_lock(), ROOT, _CATALOG), dict
    )


def test_an_unreadable_or_malformed_pinned_catalog_is_still_none(tmp_path, monkeypatch):
    # The lock's path is relative, so an empty root has no file there (OSError).
    assert product_compiler._pinned_catalog(_root_lock(), tmp_path, _CATALOG) is None

    def _malformed(path):
        raise InvalidSpec(f"malformed document {path}")

    monkeypatch.setattr(product_compiler, "load_document", _malformed)
    assert product_compiler._pinned_catalog(_root_lock(), ROOT, _CATALOG) is None


def test_an_unexpected_pinned_catalog_fault_in_the_product_now_propagates(monkeypatch):
    monkeypatch.setattr(product_compiler, "load_document", _raise_bug)
    with pytest.raises(_Bug):
        product_compiler._pinned_catalog(_root_lock(), ROOT, _CATALOG)


# --- product/compiler.py: _target_contract_index ------------------------------------------------


def _repository(path: str) -> dict:
    return {"source_surfaces": {"authoritative": {"contracts": [{"path": path}]}}}


def _catalog(tmp_path: Path, body: str) -> dict:
    (tmp_path / "contracts.yaml").write_text(body)
    return _repository("contracts.yaml")


_GOOD_CATALOG = (
    "schema: l9.semantic-compiler-core-contracts/v2\n"
    "contracts:\n"
    "- id: l9.example.contract/one@1\n"
)


def test_a_well_formed_contract_source_still_indexes(tmp_path):
    index = product_compiler._target_contract_index(
        _catalog(tmp_path, _GOOD_CATALOG), tmp_path
    )
    assert set(index or {}) == {"l9.example.contract/one@1"}


@pytest.mark.parametrize(
    "body",
    [
        "a: [unclosed\n",
        # A YAML date has no canonical JSON form: digest() raises TypeError.
        _GOOD_CATALOG + "  since: 2026-01-01\n",
        # A self-referential alias parses, then digest() recurses (Codex review on #195).
        "schema: l9.semantic-compiler-core-contracts/v2\n"
        "contracts: [&c {id: l9.example.contract/one@1, nested: *c}]\n",
        "x: !!timestamp not-a-date\n",
    ],
    ids=["malformed", "non-canonical-value", "self-referential-alias", "malformed-tag"],
)
def test_an_unusable_contract_source_still_yields_none(tmp_path, body):
    assert (
        product_compiler._target_contract_index(_catalog(tmp_path, body), tmp_path)
        is None
    )


def test_an_unexpected_contract_source_fault_now_propagates(tmp_path, monkeypatch):
    repository = _catalog(tmp_path, _GOOD_CATALOG)
    monkeypatch.setattr(product_compiler, "_document_contract_identities", _raise_bug)
    with pytest.raises(_Bug):
        product_compiler._target_contract_index(repository, tmp_path)


# --- product/compiler.py: verify_product_lock (lock read) ---------------------------------------


def _verify(tmp_path: Path, lock_text: str | None) -> list[str]:
    lock = tmp_path / "semantics.lock.yaml"
    if lock_text is not None:
        lock.write_text(lock_text)
    return product_compiler.verify_product_lock(
        lock_path=lock,
        topology_path=tmp_path / "product-topology.yaml",
        repository_path=tmp_path / "repository-spec.yaml",
        authority_root=tmp_path,
    )


@pytest.mark.parametrize(
    "lock_text",
    [None, "a: [unclosed\n", "x: !!int ''\n"],
    ids=["absent", "malformed", "malformed-tag"],
)
def test_an_unreadable_lock_is_still_lock_unreadable(tmp_path, lock_text):
    assert _verify(tmp_path, lock_text) == ["lock_unreadable"]


def test_an_unexpected_lock_read_fault_now_propagates(tmp_path, monkeypatch):
    monkeypatch.setattr(product_compiler, "safe_load_yaml", _raise_bug)
    with pytest.raises(_Bug):
        _verify(tmp_path, "a: 1\n")


# --- product/compiler.py: compile_product (local contract catalog) ------------------------------


def test_an_unreadable_contract_catalog_still_reads_as_incomplete(monkeypatch):
    monkeypatch.chdir(ROOT)
    complete = compile_product_contract_complete()

    def _malformed(path):
        raise InvalidSpec(f"malformed document {path}")

    monkeypatch.setattr(product_compiler, "_local_contract_ids", _malformed)
    assert complete is True
    assert compile_product_contract_complete() is False


def test_an_unexpected_contract_catalog_fault_now_propagates(monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(product_compiler, "_local_contract_ids", _raise_bug)
    with pytest.raises(_Bug):
        product_compiler.compile_product()


def test_a_non_mapping_semantic_algebra_reads_as_incomplete(tmp_path):
    # Codex review on #195: the algebra fields were read with .get() even when the declared
    # semantic_algebra was not a mapping (AttributeError). It is now a shape check.
    path = tmp_path / "contracts.yaml"
    path.write_text(
        "schema: l9.semantic-compiler-core-contracts/v2\n"
        "contracts: []\n"
        "semantic_algebra: [x]\n"
    )
    _, _, complete, _ = product_compiler._local_contract_ids(path)
    assert complete is False


def compile_product_contract_complete() -> bool:
    gate = product_compiler.compile_product().product_manifest["resolved_manifest_gate"]
    return gate["local_contract_catalog_valid"]


def test_load_document_reads_real_files(tmp_path):
    path = tmp_path / "doc.yaml"
    path.write_text("a: 1\n")
    assert load_document(path).document == {"a": 1}
