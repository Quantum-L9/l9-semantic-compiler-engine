"""SCE-GDR-01 GDR-E3: generic templated-text target and pinned opaque-asset passthrough.

Spec: ``docs/campaigns/sce-gdr-01/GDR-E3-templated-text-target.spec.md``. The witness domain is
deliberately not a website (W7): an on-call runbook (``tests/fixtures/sce_gdr_01/e3/``) rendered
through the same two generic targets that the website realization will use. No compiler code
branches on the domain.
"""

from __future__ import annotations

import ast
import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidRequest
from l9_semantic_compiler.passes import templated_text

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/sce_gdr_01/e3"
SPEC = "runbook.spec.yaml"
TEMPLATE = "runbook.txt.template"
ASSET = "runbook-diagram.bin"
# Pins of the fixture bytes: the request carries these exactly as a domain owner would.
PINS = {
    SPEC: "sha256:6385989d017ffecd891a1f3c47340cf6c362d8c70892e1589d148ff6b4631a9b",
    TEMPLATE: "sha256:13042f67dd7f8da4f7a4853b932346c068ed418c3469fa8fa77a5cc6e3ec3e0e",
    ASSET: "sha256:fe7ff0347e46592b5a61b79060d4304d3b34b7698f6186dbd5466f7ffbe7a4e2",
}
EXPECTED_REPORT = (
    "On-call runbook: ledger-reconciler\n"
    "Owner: settlement-operations\n"
    "\n"
    'Escalation: [{"contact":"primary-on-call","response_minutes":15,"tier":1},'
    '{"contact":"settlement-lead","response_minutes":60,"tier":2}]\n'
    'Alert ids: ["RECON-LAG","RECON-MISMATCH"]\n'
)


def _select(selector: str) -> dict[str, Any]:
    return {"$select": {"source": "$root", "selector": selector}}


def _request(work: Path, out: str, **overrides: Any) -> Path:
    """Write a compile request over a private copy of the fixture; return its path."""
    inputs = work / "inputs"
    if not inputs.exists():
        shutil.copytree(FIXTURE, inputs)
    template = {"path": str(inputs / TEMPLATE), "digest": PINS[TEMPLATE]}
    asset = {"path": str(inputs / ASSET), "digest": PINS[ASSET]}
    template.update(overrides.get("template", {}))
    asset.update(overrides.get("asset", {}))
    values = overrides.get(
        "values",
        {
            "service": _select("$.body.service"),
            "owner_team": _select("$.body.owner_team"),
            "escalation": _select("$.body.escalation"),
            "alert_ids": _select("$.body.alerts[*].id"),
        },
    )
    request = {
        "schema": "l9.semantic-compile-request/v1",
        "authorized": True,
        "semantic_inputs": [],
        "compilation_profile": {
            "ref": "l9.compilation/example@1",
            "digest": "sha256:" + "a" * 64,
            "revision": "version:1",
        },
        "outputs": [
            {
                "id": "runbook.txt",
                "path": "runbook.txt",
                "binding_chain": ["l9.binding/templated-text@1"],
                "target_ir_contract": "l9.target-ir/templated-text@1",
                "template": template,
                "values": values,
            },
            {
                "id": "diagram",
                "path": "assets/runbook-diagram.bin",
                "binding_chain": ["l9.binding/opaque-asset@1"],
                "target_ir_contract": "l9.target-ir/opaque-asset@1",
                "asset": asset,
            },
        ],
        "equivalence_mode": "STRUCTURAL",
        "output_root": str(work / out),
        "semantic_spec": {
            "path": str(inputs / SPEC),
            "ref": "l9.example/on-call-runbook",
            "revision": "l9.revision/on-call-runbook-1",
            "digest": PINS[SPEC],
        },
    }
    path = work / f"{out}.request.yaml"
    path.write_text(yaml.safe_dump(request, sort_keys=False))
    return path


def _compile(request: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, dict]:
    code = main(["compile", str(request)])
    document = yaml.safe_load(capsys.readouterr().out)
    return code, document


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_fixture_bytes_are_the_pinned_bytes() -> None:
    for name, pin in PINS.items():
        data = (FIXTURE / name).read_bytes()
        assert "sha256:" + hashlib.sha256(data).hexdigest() == pin, name
    # The asset is genuinely binary, so the passthrough is exercised on non-UTF-8 bytes.
    with pytest.raises(UnicodeDecodeError):
        (FIXTURE / ASSET).read_bytes().decode("utf-8")


def test_template_renders_with_select_and_is_byte_stable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = _compile(_request(tmp_path, "first"), capsys)
    assert code == 0
    code, _ = _compile(_request(tmp_path, "second"), capsys)
    assert code == 0
    first, second = _files(tmp_path / "first"), _files(tmp_path / "second")
    assert first["runbook.txt"].decode("utf-8") == EXPECTED_REPORT
    assert first == second


def test_asset_passes_through_byte_for_byte(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = _compile(_request(tmp_path, "out"), capsys)
    assert code == 0
    observed = (tmp_path / "out/assets/runbook-diagram.bin").read_bytes()
    assert observed == (FIXTURE / ASSET).read_bytes()


@pytest.mark.parametrize("role", ["template", "asset"])
def test_digest_mismatch_is_a_typed_refusal_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], role: str
) -> None:
    wrong = "sha256:" + "0" * 64
    code, refusal = _compile(
        _request(tmp_path, "out", **{role: {"digest": wrong}}), capsys
    )
    assert code == 2
    assert refusal["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert refusal["failing_pass_ref"] == "P9.target_lowering"
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("role", ["template", "asset"])
def test_missing_pinned_input_is_a_typed_refusal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], role: str
) -> None:
    code, refusal = _compile(
        _request(tmp_path, "out", **{role: {"path": str(tmp_path / "absent")}}), capsys
    )
    assert code == 2
    assert refusal["typed_failure"] == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert not (tmp_path / "out").exists()


def test_changed_bytes_under_an_unchanged_pin_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    request = _request(tmp_path, "out")
    template = tmp_path / "inputs" / TEMPLATE
    template.write_bytes(template.read_bytes() + b"tampered\n")
    code, refusal = _compile(request, capsys)
    assert code == 2
    assert refusal["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"


def test_receipt_and_provenance_list_every_pinned_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, result = _compile(_request(tmp_path, "out"), capsys)
    assert code == 0
    expected = {
        "l9.pinned-input/runbook.txt/template": PINS[TEMPLATE],
        "l9.pinned-input/diagram/asset": PINS[ASSET],
    }
    receipt_inputs = {i["ref"]: i["digest"] for i in result["receipt"]["inputs"]}
    assert {k: receipt_inputs.get(k) for k in expected} == expected
    provenance = {i["ref"]: i["digest"] for i in result["provenance"]["pinned_inputs"]}
    assert provenance == expected


@pytest.mark.parametrize(
    ("text", "values", "reason"),
    [
        ("<<l9:a>>", {}, "unknown"),
        ("plain", {"a": "x"}, "unused"),
        ("<<l9:a>", {"a": "x"}, "malformed"),
        ("<<l9:a>>", {"a": ["not", "a", "string"]}, "verbatim"),
        ("<<l9:a>>", {"a": 3}, "verbatim"),
    ],
)
def test_placeholder_contract_refuses_closed(
    text: str, values: dict[str, Any], reason: str
) -> None:
    with pytest.raises(InvalidRequest):
        templated_text.fill(text, values)


def test_text_outside_placeholders_is_copied_exactly() -> None:
    text = "a {{ b }} <c> «d»\n<<l9:x>>|<<l9:json:y>>\r\n"
    out = templated_text.fill(text, {"x": "é", "y": {"b": [1], "a": None}})
    assert out == 'a {{ b }} <c> «d»\né|{"a":null,"b":[1]}\r\n'


def test_text_artifact_set_digest_is_unchanged_for_text_outputs() -> None:
    # The artifact-set digest entry of UTF-8 content stays the decoded text, as before GDR-E3.
    from l9_semantic_compiler.engine import compiler as engine

    text = "existing output\n".encode()
    assert engine._artifact_content(text) == text.decode("utf-8")
    assert digest([{"path": "p", "content": engine._artifact_content(text)}]) == digest(
        [{"path": "p", "content": text.decode("utf-8")}]
    )


# Website-specific vocabulary this lane must not introduce into compiler source.
_DOMAIN_WORDS = re.compile(
    r"\b(html|astro|website|webpage|css|jsx|tsx|seo|landing|homepage|navbar)\b",
    re.IGNORECASE,
)


def test_compiler_source_of_this_lane_carries_no_website_identifiers() -> None:
    module = ROOT / "src/l9_semantic_compiler/passes/templated_text.py"
    tree = ast.parse(module.read_text("utf-8"))
    names = [
        node.id if isinstance(node, ast.Name) else node.attr
        for node in ast.walk(tree)
        if isinstance(node, (ast.Name, ast.Attribute))
    ]
    strings = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert not [w for w in names + strings if _DOMAIN_WORDS.search(w)]
    bindings = yaml.safe_load(
        (ROOT / "src/l9_semantic_compiler/resources/bindings.yaml").read_text("utf-8")
    )["bindings"]
    generic = [
        b
        for b in bindings
        if b["id"] in {"l9.binding/templated-text@1", "l9.binding/opaque-asset@1"}
    ]
    assert len(generic) == 2
    assert all("projection" not in b for b in generic)
    assert not _DOMAIN_WORDS.search(yaml.safe_dump(generic))


# Recorded with the pre-E3 engine (origin/main 9cd1739) on the repository's own example request,
# and on the same request asking for every text target. A text-only compile must stay
# byte-identical after E3: output bytes, receipt digest and artifact-set digest.
# PHASE-F2 (PHASE-AUDIT F2-2) regenerated the two receipt digests through the compiler: the receipt
# gains verification_basis.semantic_equivalence.{reference_source, independence}, and nothing else
# changes (field-by-field diff against origin/main 09d1c37: only those two keys plus the derived
# receipt_identity and receipt_digest). Output bytes and output_digest stay the pre-E3 values.
# SCE-REL MR14 (A): version 0.19.0 -> 0.20.0 moved the two receipt digests (from
# bfb95001...64c2 and 962f72ef...8bd2); only receipt.producer_identity.version and the derived
# receipt_identity and receipt_digest differ (docs/evidence/sce-rel/AUTHORITY-REPIN.md).
# R1 v0.21.0 (B17, CNV-16): version 0.20.0 -> 0.21.0 moved the two receipt digests (from
# 24a9bec3...2645 and 63e38cff...a3ee), version-only (docs/release/v0.21.0/VERSION-RESTAMP.md).
# v0.22.0 (B17): version 0.21.0 -> 0.22.0 moved the two receipt digests (from faf94382...bd6e and 2fe2d325...cece), version-only (docs/release/v0.22.0/VERSION-RESTAMP.md).
# v0.22.1: version 0.22.0 -> 0.22.1 moved the two receipt digests (from 45b2cb0c...91d7 and 8c5cec97...3cbe), version-only (docs/release/v0.22.1/VERSION-RESTAMP.md).
# v0.24.0: version 0.23.0 -> 0.24.0 moved the two receipt digests (from 354cdbe7...4530 and 22ce7be2...2b02), version-only (docs/release/v0.24.0/VERSION-RESTAMP.md).
# v0.25.0: version 0.24.0 -> 0.25.0 moved the two receipt digests (from 0a269669...5333 and 9f5a134c...5a4a), version-only (docs/release/v0.25.0/VERSION-RESTAMP.md).
# v0.26.0: version 0.25.0 -> 0.26.0 moved the two receipt digests (from 065b233b...10db and 50123459...6551),
# version-only (docs/release/v0.26.0/VERSION-RESTAMP.md).
# v0.27.0: version 0.26.0 -> 0.27.0 moved the two receipt digests (from f2004c0e...4899 and 6022d07a...08e2),
# version-only (docs/release/v0.27.0/VERSION-RESTAMP.md).
_PRE_E3 = {
    "example": {
        "files": {
            "example.json": "1658e50a8ed4e58e7312334d4837d7c9895c644a8e15c356460a4fb21e25f85d",
            "example.yaml": "61468b50430aa00062e67134f0e434e107260561534ebe594221bd9add0b0854",
        },
        "output_digest": "sha256:3ab88fd735ca2498dd85828a82d4a62f3c49e41e4b9ad6581be38d37725a0e45",
        "receipt_digest": "sha256:92847d68c7169beb3e8c61173e981bde9c8830134c398f8e4b5622cabd8e9f2e",
    },
    "all_text_targets": {
        "files": {
            "a.json": "1658e50a8ed4e58e7312334d4837d7c9895c644a8e15c356460a4fb21e25f85d",
            "a.md": "732b9dedb56749bec6b61bbfa699c19eae4e1062d97e6674407f8f2723114ad5",
            "a.yaml": "61468b50430aa00062e67134f0e434e107260561534ebe594221bd9add0b0854",
            "agent.md": "732b9dedb56749bec6b61bbfa699c19eae4e1062d97e6674407f8f2723114ad5",
        },
        "output_digest": "sha256:38f61a7052bb96148a2e63112fb008d3fb4d33c83649f7b83436a83d64edec00",
        "receipt_digest": "sha256:984237af6f4302ba95c6b472dfbb87df9c84962f94083e9c8ede3670a2040555",
    },
}


@pytest.mark.parametrize("name", sorted(_PRE_E3))
def test_text_only_compiles_are_byte_identical_to_the_pre_e3_engine(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    shutil.copytree(ROOT / "examples", tmp_path / "examples")
    monkeypatch.chdir(tmp_path)
    request = yaml.safe_load((tmp_path / "examples/compile-request.yaml").read_text())
    if name == "all_text_targets":
        request["output_root"] = "build/all"
        request["outputs"] = [
            {
                "id": out_id,
                "path": out_id,
                "binding_chain": [chain],
                "target_ir_contract": contract,
            }
            for out_id, chain, contract in (
                ("a.yaml", "yaml/v1", "l9.target-ir/yaml@1"),
                ("a.json", "json/v1", "l9.target-ir/json@1"),
                ("a.md", "markdown/v1", "l9.target-ir/markdown@1"),
                (
                    "agent.md",
                    "agent-instructions/v1",
                    "l9.target-ir/agent-instructions@1",
                ),
            )
        ]
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump(request, sort_keys=False))
    code, result = _compile(path, capsys)
    assert code == 0
    root = tmp_path / request["output_root"]
    files = {
        rel: hashlib.sha256(data).hexdigest() for rel, data in _files(root).items()
    }
    expected = _PRE_E3[name]
    assert files == expected["files"]
    assert result["provenance"]["output_digest"] == expected["output_digest"]
    assert result["receipt"]["receipt_digest"] == expected["receipt_digest"]
    assert "pinned_inputs" not in result["provenance"]


@pytest.mark.parametrize(
    ("text", "value", "path"),
    [
        ("<<l9:json:v>>", {"when": __import__("datetime").date(2026, 12, 6)}, "$.when"),
        ("<<l9:json:v>>", {1: "integer key"}, "$"),
        ("<<l9:json:v>>", ["ok", "\ud800"], "$[1]"),
        ("<<l9:v>>", "lone \udfff surrogate", "$"),
        ("<<l9:json:v>>", {"a": [{"b": float("nan")}]}, "$.a[0].b"),
    ],
)
def test_every_unrepresentable_placeholder_value_is_refused_with_its_path(
    text: str, value: Any, path: str
) -> None:
    # F123-1 and its siblings: no placeholder kind emits non-JSON, lossy or non-UTF-8 text.
    with pytest.raises(InvalidRequest) as caught:
        templated_text.fill(text, {"v": value})
    assert caught.value.diagnostics["name"] == "v"
    assert caught.value.diagnostics["path"] == path


def test_a_non_finite_spec_value_refuses_the_compile_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    request = _request(tmp_path, "out")
    spec = tmp_path / "inputs" / SPEC
    spec.write_text(
        spec.read_text("utf-8").replace(
            "response_minutes: 15", "response_minutes: .nan"
        )
    )
    document = yaml.safe_load(request.read_text())
    document["semantic_spec"]["digest"] = (
        "sha256:" + hashlib.sha256(spec.read_bytes()).hexdigest()
    )
    request.write_text(yaml.safe_dump(document, sort_keys=False))
    code, refusal = _compile(request, capsys)
    assert code == 2
    assert refusal["typed_failure"] == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert refusal["failing_pass_ref"] == "P9.target_lowering"
    assert not (tmp_path / "out").exists()
