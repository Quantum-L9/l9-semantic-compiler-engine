"""A document's aliases cannot stand for more than the compiler can hold.

An alias counts at each use, so a few hundred bytes of YAML can name more values than fit in memory.
The parser shares them and stays small; the first digest writes every one of them out. The loader
therefore bounds what the aliases add. A document without aliases is never refused by it.
"""

from __future__ import annotations

import json
import resource
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine import loader
from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.engine.loader import (
    MalformedYAML,
    load_document_bytes,
    safe_load_yaml,
)
from l9_semantic_compiler.engine.registry import SemanticRegistry

_SPEC = Path("examples/semantic-spec.yaml")
_FAST = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _fan_out(levels: int, leaf: str = "[1]", uses: int = 8) -> str:
    """``uses ** levels`` leaves in about 5 * uses bytes for each level."""
    lines = [f"a0: &a0 {leaf}"]
    for level in range(1, levels + 1):
        lines.append(f"a{level}: &a{level} [{', '.join([f'*a{level - 1}'] * uses)}]")
    return "\n".join(lines) + "\n"


_REFUSED = {
    "values": _fan_out(9),
    "values past any machine": _fan_out(400),
    "text": f"a: &a {'x' * 20_000}\nb: [{', '.join(['*a'] * 2_000)}]\n",
    "keys": f"a: &a {{{'k' * 1_000}: 1}}\nb: [{', '.join(['*a'] * 20_000)}]\n",
    "a long number": f"a: &a {'9' * 4_000}\nb: [{', '.join(['*a'] * 20_000)}]\n",
    "a list in itself": "a: &a [*a]\n",
    "a mapping in itself": "&r\na: 1\nb: {c: *r}\n",
}


@pytest.fixture
def two_gigabytes():
    """These documents used to take all memory; a regression must fail and not end the machine."""
    before = resource.getrlimit(resource.RLIMIT_AS)
    used = int(Path("/proc/self/statm").read_text().split()[0]) * resource.getpagesize()
    resource.setrlimit(resource.RLIMIT_AS, (used + 2 * 2**30, before[1]))
    yield
    resource.setrlimit(resource.RLIMIT_AS, before)


def _compile(source: Path, output_root: Path):
    request = CompilationRequest(
        str(source),
        "l9.example/hello",
        "l9.revision/example-1",
        digest_bytes(source.read_bytes()),
        {"ref": "p@1", "revision": "1", "digest": "sha256:" + "a" * 64},
        [
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        True,
        [],
        "STRUCTURAL",
        str(output_root),
    )
    return SemanticCompiler().compile_outcome(request, registry=SemanticRegistry())


@pytest.mark.parametrize("name", list(_REFUSED))
def test_an_expansion_past_the_bound_is_a_typed_refusal(two_gigabytes, name):
    with pytest.raises(MalformedYAML, match="aliases"):
        safe_load_yaml(_REFUSED[name])
    with pytest.raises(InvalidSpec, match="aliases") as refusal:
        load_document_bytes("document.yaml", _REFUSED[name].encode())
    assert refusal.value.diagnostics == {"path": "document.yaml"}


def test_an_ordinary_malformed_document_keeps_its_diagnostics():
    """They are part of the failure record, which names the document in its message."""
    with pytest.raises(
        InvalidSpec, match="malformed document document.yaml"
    ) as refusal:
        load_document_bytes("document.yaml", b"a: [1")
    assert refusal.value.diagnostics == {}


@pytest.mark.parametrize("name", ["values", "text", "a list in itself"])
def test_the_default_compile_refuses_it_before_the_first_digest(
    two_gigabytes, tmp_path, name
):
    source = tmp_path / "spec.yaml"
    source.write_text(_SPEC.read_text() + _REFUSED[name])
    outcome = _compile(source, tmp_path / "out")
    assert outcome.typed_failure == "l9.semantic-compiler.error/INVALID_SPEC"
    assert (outcome.failing_pass_ref, outcome.passes) == ("P0.parsing", ())
    assert "aliases" in outcome.diagnostic_coordinates["message"]
    assert not (tmp_path / "out").exists()


def test_ordinary_aliases_are_read_as_before(tmp_path):
    text = "a: &a {k: [1, x]}\nb: *a\nc: [*a, *a]\nd: &d 2024-01-01\ne: *d\n"
    assert safe_load_yaml(text) == yaml.safe_load(text)
    # Far more than any known document needs: 8 ** 5 lists from 250 bytes.
    assert len(safe_load_yaml(_fan_out(5))["a5"]) == 8


def test_a_document_without_aliases_is_never_refused_by_the_bound(monkeypatch):
    """No value and no character of it is without a character of its text."""
    monkeypatch.setattr(loader, "MAX_ALIASED_VALUES", 0)
    monkeypatch.setattr(loader, "MAX_ALIASED_TEXT", 0)
    documents = [
        path
        for root in ("examples", "profiles", "contracts", "authority")
        for path in Path(root).rglob("*.yaml")
        if "*" not in path.read_text()
    ]
    assert len(documents) > 20
    for path in documents:
        load_document_bytes(path, path.read_bytes())
    for text in ("a:\nb:\n", "-\n-\n-\n", "[[],[],[]]", "''", "x", "{a, b}"):
        safe_load_yaml(text)
    # The same values, written out in full.
    safe_load_yaml(json.dumps({"a": ["x"] * 5_000, "b": [None] * 5_000}))


def test_every_document_of_the_repository_is_far_below_the_bound():
    """The bound comes from evidence: a whole document is not a fourth of what aliases may add."""
    read = 0
    for root in ("examples", "profiles", "contracts", "authority", "tests/specimens"):
        for path in Path(root).rglob("*.yaml"):
            document = yaml.load(path.read_text(), Loader=_FAST)  # noqa: S506
            values, text = loader.expanded_size(document)
            assert values < loader.MAX_ALIASED_VALUES // 4, path
            assert text < loader.MAX_ALIASED_TEXT // 4, path
            read += 1
    assert read > 100


def test_the_command_line_reports_it(two_gigabytes, tmp_path, capsys):
    source = tmp_path / "spec.yaml"
    source.write_text(_SPEC.read_text() + _REFUSED["values"])
    request = yaml.safe_load(Path("examples/compile-request.yaml").read_text())
    request["semantic_spec"]["path"] = str(source)
    request["semantic_spec"]["digest"] = digest_bytes(source.read_bytes())
    request["output_root"] = str(tmp_path / "out")
    path = tmp_path / "request.yaml"
    path.write_text(yaml.safe_dump(request))
    assert main(["compile", str(path)]) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["typed_failure"] == "l9.semantic-compiler.error/INVALID_SPEC"
    # The request is a document too.
    path.write_text(path.read_text() + _REFUSED["a list in itself"])
    assert main(["compile", str(path)]) == 2
