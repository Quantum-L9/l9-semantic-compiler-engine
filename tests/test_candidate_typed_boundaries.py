"""Typed-failure boundaries and coverage gaps found in the PR #26 closeout audit.

Every rejected candidate input must surface as a typed compiler error with a
JSON-serializable report, never an untyped exception, a traceback, or a
partial schema pair. Fixtures here are synthetic parser inputs, not governance.
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler import candidate_synthesis_cli as candidate_cli
from l9_semantic_compiler.engine import candidate_authority
from l9_semantic_compiler.engine.candidate_authority import (
    CandidateCanonicalAuthority,
    strict_candidate_preflight,
)
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    InvalidRequest,
    InvalidSpec,
    SemanticCompilerError,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
    synthesize_candidate,
)
from l9_semantic_compiler.passes.schema_synthesis_binding import (
    resolve_candidate_inputs,
)
from test_projection import REPOSITORY, Authority
from test_schema_candidate_synthesis import _repin_profile, _resolved
from test_schema_synthesis_binding import fixture  # noqa: F401 - pytest fixture

SOURCE_DIR = Path(__file__).resolve().parents[1] / "src"

# PyYAML's own scalar constructors raise KeyError / AttributeError / IndexError
# for these explicitly tagged scalars instead of a yaml.YAMLError.
TAGGED_SCALARS = [
    pytest.param("!!bool maybe", id="bool-keyerror"),
    pytest.param("!!timestamp x", id="timestamp-attributeerror"),
    pytest.param('!!int ""', id="int-indexerror"),
    pytest.param('!!float ""', id="float-indexerror"),
]


def _environment() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SOURCE_DIR), env.get("PYTHONPATH", "")) if part
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


# --- Defect 1: PyYAML constructor errors escaped every strict parser ---------


@pytest.mark.parametrize("scalar", TAGGED_SCALARS)
def test_request_parser_types_yaml_constructor_errors(
    tmp_path: Path, scalar: str
) -> None:
    path = tmp_path / "request.yaml"
    path.write_text(f"mode: {scalar}\n", encoding="utf-8")
    with pytest.raises(InvalidRequest, match="malformed"):
        candidate_cli._load_request(str(path))


@pytest.mark.parametrize("scalar", TAGGED_SCALARS)
def test_cli_reports_tagged_scalar_request_as_invalid_request(
    tmp_path: Path, capsysbinary, scalar: str
) -> None:
    path = tmp_path / "request.yaml"
    path.write_text(f"mode: {scalar}\n", encoding="utf-8")
    assert candidate_cli.schema_synthesize_command(str(path)) == 2
    captured = capsysbinary.readouterr()
    assert captured.err == b""
    report = json.loads(captured.out)
    assert report["error"]["code"] == "INVALID_REQUEST"
    assert report["schemas_emitted"] == []


@pytest.mark.parametrize("scalar", TAGGED_SCALARS)
def test_authority_preflight_types_yaml_constructor_errors(scalar: str) -> None:
    raw = f"artifact_id: x\nvalue: {scalar}\n".encode()
    with pytest.raises(InvalidSpec) as caught:
        strict_candidate_preflight("semantics/example.yaml", raw)
    assert caught.value.diagnostics["path"] == "semantics/example.yaml"


@pytest.mark.parametrize("scalar", TAGGED_SCALARS)
def test_governance_parser_types_yaml_constructor_errors(fixture, scalar):  # noqa: F811
    fixture.raw_governance(
        "operation", f"artifact_id: fixture.operation/synthesis@1\nwhen: {scalar}\n"
    )
    with pytest.raises(SemanticCompilerError) as caught:
        resolve_candidate_inputs(fixture.request)
    # The governance document is named, not masked as a generic resolver failure.
    assert caught.value.diagnostics.get("path") == "operation.yaml"
    assert caught.value.diagnostics.get("reason") != "invalid_or_unsupported_input"


@pytest.mark.parametrize("scalar", TAGGED_SCALARS)
def test_candidate_authority_load_types_yaml_constructor_errors(
    tmp_path: Path, scalar: str
) -> None:
    authority = Authority(tmp_path / "authority")
    path = authority.root / "semantics/authority_model.yaml"
    path.write_text(path.read_text() + f"\nprobe_value: {scalar}\n")
    authority.commit("tagged scalar")
    with pytest.raises(InvalidSpec):
        CandidateCanonicalAuthority(
            authority.root, authority.revision, repository=REPOSITORY
        ).load("semantics/authority_model.yaml")


# --- Defect 2: non-JSON diagnostics crashed the CLI error emitter ------------


def test_invalid_path_diagnostics_are_json_serializable() -> None:
    with pytest.raises(UnresolvedReference) as caught:
        candidate_authority._path(datetime.date(2020, 1, 1), context="requires.x")
    json.dumps(caught.value.diagnostics, allow_nan=False)
    assert caught.value.diagnostics["path_type"] == "date"


@pytest.mark.parametrize(
    "diagnostics",
    [
        {"path": datetime.date(2020, 1, 1)},
        {"value": float("nan")},
        {"nested": {"set": {1, 2}}},
    ],
    ids=["date", "nan", "set"],
)
def test_error_report_survives_non_json_diagnostics(
    capsysbinary, diagnostics: dict
) -> None:
    error = UnresolvedReference("typed failure", diagnostics=diagnostics)
    assert candidate_cli._emit_error(error) == 3
    report = json.loads(capsysbinary.readouterr().out)
    assert report["status"] == "unknown"
    assert report["error"]["code"] == "UNRESOLVED_REFERENCE"
    assert report["error"]["diagnostics"] == {
        "diagnostics_unserializable": True,
        "keys": sorted(diagnostics),
    }
    assert report["schemas_emitted"] == []


def test_real_cli_reports_date_typed_manifest_path_without_traceback(
    tmp_path: Path,
) -> None:
    authority = Authority(tmp_path / "authority")
    manifest = authority.root / "semantics/generic_compiler_manifest.yaml"
    document = yaml.safe_load(manifest.read_text())
    key = next(iter(document["requires"]))
    document["requires"][key].append("__DATE__")
    manifest.write_text(
        yaml.safe_dump(document, sort_keys=False).replace("__DATE__", "2020-01-01")
    )
    authority.commit("date in requires")
    pin = "sha256:" + "a" * 64
    request = {
        "mode": "candidate",
        "authority": {
            "root": str(authority.root),
            "repository": REPOSITORY,
            "revision": authority.revision,
        },
        "projection_profile": {"ref": "p/x@1", "digest": pin},
        "composition_profile": {"ref": "c/x@1", "digest": "sha256:" + "b" * 64},
        "selector_model": {
            "ref": "l9.selector-model/global@1",
            "path": "semantics/m.yaml",
            "digest": pin,
        },
        "source_order": ["a"],
        "sources": [
            {
                "source_class": "a",
                "ref": "s/a@1",
                "path": "s/a.yaml",
                "revision": authority.revision,
                "digest": pin,
            }
        ],
        "governance": {
            "root": str(tmp_path),
            "repository": "g/r",
            "revision": "c" * 40,
            **{
                name: {
                    "ref": f"g/{name}@1",
                    "path": f"{name}.yaml",
                    "owner": "o",
                    "digest": "sha256:" + digit * 64,
                }
                for name, digit in (
                    ("operation", "1"),
                    ("dialect", "2"),
                    ("bindings", "3"),
                )
            },
            "grammars": [
                {
                    "ref": "g/gr@1",
                    "path": "gr.yaml",
                    "owner": "o",
                    "digest": "sha256:" + "4" * 64,
                    "revision": "d" * 40,
                }
            ],
        },
        "compiler": {
            "repository": "c/r",
            "revision": "e" * 40,
            "executable_digest": pin,
        },
    }
    path = tmp_path / "request.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", "schema-synthesize", str(path)],
        cwd=tmp_path,
        env=_environment(),
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert completed.stderr == b"", completed.stderr
    report = json.loads(completed.stdout)
    assert completed.returncode in (2, 3)
    assert report["error"]["code"] != "INTERNAL_FAILURE"
    assert report["schemas_emitted"] == []
    assert "projection_schema" not in report


# --- Coverage gaps -----------------------------------------------------------


def test_dropped_source_pin_is_a_typed_invalid_request(fixture):  # noqa: F811
    request = deepcopy(fixture.request)
    request["sources"] = request["sources"][1:]
    with pytest.raises(InvalidRequest):
        synthesize_candidate(request)


def test_unrelated_extra_source_pin_is_a_typed_invalid_request(fixture):  # noqa: F811
    request = deepcopy(fixture.request)
    extra = deepcopy(request["sources"][0])
    extra.update(
        source_class="unrelated",
        ref="other/unrelated@1",
        path="semantics/unrelated.yaml",
        digest="sha256:" + "9" * 64,
    )
    request["sources"].append(extra)
    with pytest.raises(InvalidRequest):
        synthesize_candidate(request)


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("artifact_id: [\n", id="unterminated-flow"),
        pytest.param("artifact_id: x\n---\nsecond: 2\n", id="multi-document"),
    ],
)
def test_malformed_governance_yaml_is_typed_and_named(fixture, raw):  # noqa: F811
    fixture.raw_governance("operation", raw)
    with pytest.raises(SemanticCompilerError) as caught:
        resolve_candidate_inputs(fixture.request)
    assert type(caught.value) in (InvalidSpec, UnknownSemanticOperator)
    assert caught.value.diagnostics.get("path") == "operation.yaml"


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(b"artifact_id: [\n", id="unterminated-flow"),
        pytest.param(b"artifact_id: x\n---\nsecond: 2\n", id="multi-document"),
    ],
)
def test_malformed_authority_yaml_is_invalid_spec(raw: bytes) -> None:
    with pytest.raises(InvalidSpec):
        strict_candidate_preflight("semantics/example.yaml", raw)


def test_wrong_composition_merge_strategy_is_unknown() -> None:
    resolved = _resolved()
    resolved["composition"]["record"]["merge_strategy"] = {"placement": "flat"}
    _repin_profile(resolved, "composition")
    with pytest.raises(UnknownSemanticOperator) as caught:
        _synthesize_candidate_pair(resolved)
    assert caught.value.diagnostics["reason"] == "unsupported_composition_strategy"


def test_composition_naming_another_projection_is_invalid_profile() -> None:
    resolved = _resolved()
    resolved["composition"]["record"]["composes"] = {"projection_profile": "other@1"}
    _repin_profile(resolved, "composition")
    with pytest.raises(InvalidProfile):
        _synthesize_candidate_pair(resolved)


def test_candidate_tree_size_limit_is_enforced(tmp_path: Path, monkeypatch) -> None:
    authority = Authority(tmp_path / "authority")
    monkeypatch.setattr(candidate_authority, "MAX_TREE_BYTES", 16)
    with pytest.raises(UnresolvedReference, match="tree exceeds"):
        CandidateCanonicalAuthority(
            authority.root, authority.revision, repository=REPOSITORY
        )


def test_candidate_yaml_node_limit_is_enforced(monkeypatch) -> None:
    monkeypatch.setattr(candidate_authority, "MAX_NODES", 8)
    raw = ("items:\n" + "".join(f"  - v{i}\n" for i in range(20))).encode()
    with pytest.raises(InvalidSpec, match="node limit"):
        strict_candidate_preflight("semantics/example.yaml", raw)
