"""Candidate request parsing and fail-closed CLI tests, without governance claims.

The fixtures here are deliberately minimal parser inputs, not candidate
contracts, authoritative grammars, or admitted schemas.
"""

from __future__ import annotations

import io
import json
import math
import os
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from l9_semantic_compiler import candidate_synthesis_cli as candidate_cli
from l9_semantic_compiler.candidate_synthesis_cli import _load_request
from l9_semantic_compiler.engine.errors import InvalidRequest
from l9_semantic_compiler.passes import (
    schema_candidate_synthesis,
    schema_synthesis_binding,
)
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
    candidate_bytes,
)
from test_schema_candidate_synthesis import _resolved


SOURCE_DIR = Path(__file__).resolve().parents[1] / "src"
REQUEST_SIZE_LIMIT = 2_000_000


@pytest.mark.parametrize(
    ("filename", "content", "expected"),
    [
        pytest.param(
            "request.json",
            '{"mode":"candidate","label":"café ☃",'
            '"sources":[{"ref":"first"},{"ref":"second"}]}',
            {
                "mode": "candidate",
                "label": "café ☃",
                "sources": [{"ref": "first"}, {"ref": "second"}],
            },
            id="json-utf8-nested",
        ),
        pytest.param(
            "request.yaml",
            "mode: candidate\nlabel: café ☃\nsources:\n"
            "  - ref: first\n  - ref: second\n",
            {
                "mode": "candidate",
                "label": "café ☃",
                "sources": [{"ref": "first"}, {"ref": "second"}],
            },
            id="yaml-utf8-nested",
        ),
        pytest.param(
            "separate-scopes.yaml",
            'first: {ref: one, "<<": ordinary-string-key}\nsecond: {ref: two}\n',
            {
                "first": {"ref": "one", "<<": "ordinary-string-key"},
                "second": {"ref": "two"},
            },
            id="same-key-in-different-mappings-is-allowed",
        ),
    ],
)
def test_load_request_accepts_utf8_json_and_yaml_mappings(
    tmp_path: Path, filename: str, content: str, expected: dict
) -> None:
    path = tmp_path / filename
    path.write_bytes(content.encode("utf-8"))
    assert _load_request(str(path)) == expected


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        pytest.param(
            "duplicate.yaml", b"mode: candidate\nmode: candidate\n", id="yaml-root"
        ),
        pytest.param(
            "duplicate.yaml",
            b"outer:\n  inner: {ref: one, ref: two}\n",
            id="yaml-nested",
        ),
        pytest.param(
            "duplicate.yaml",
            b"sources:\n  - child:\n      ref: one\n      ref: two\n",
            id="yaml-in-list",
        ),
        pytest.param(
            "duplicate.yaml",
            b"outer: {ref: one, 'ref': two}\n",
            id="yaml-equivalent-key-spelling",
        ),
        pytest.param(
            "duplicate.json", b'{"mode":"candidate","mode":"candidate"}', id="json-root"
        ),
        pytest.param(
            "duplicate.json",
            b'{"sources":[{"ref":"one","ref":"two"}]}',
            id="json-in-list",
        ),
        pytest.param(
            "duplicate.json",
            b'{"mode":"candidate","\\u006dode":"candidate"}',
            id="json-escaped-key",
        ),
    ],
)
def test_load_request_rejects_duplicate_keys_at_every_depth(
    tmp_path: Path, filename: str, content: bytes
) -> None:
    path = tmp_path / filename
    path.write_bytes(content)
    with pytest.raises(InvalidRequest) as caught:
        _load_request(str(path))
    assert caught.value.code == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"1: integer-key\n", id="root-integer-key"),
        pytest.param(b"true: boolean-key\n", id="root-boolean-key"),
        pytest.param(b"null: null-key\n", id="root-null-key"),
        pytest.param(b"outer: {2: nested-integer-key}\n", id="nested-integer-key"),
        pytest.param(b"sources:\n  - {false: nested-boolean-key}\n", id="key-in-list"),
    ],
)
def test_load_request_rejects_non_string_mapping_keys(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "request.yaml"
    path.write_bytes(content)
    with pytest.raises(InvalidRequest) as caught:
        _load_request(str(path))
    assert caught.value.code == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"first: &value hello\nsecond: *value\n", id="scalar-alias"),
        pytest.param(b"first: &value {ref: one}\nsecond: *value\n", id="mapping-alias"),
        pytest.param(b"nested:\n  <<: {ref: one}\n", id="merge-without-alias"),
        pytest.param(
            b"first: &value {ref: one}\nsecond: {<<: *value}\n", id="merge-with-alias"
        ),
    ],
)
def test_load_request_rejects_yaml_aliases_and_merges(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "request.yaml"
    path.write_bytes(content)
    with pytest.raises(InvalidRequest) as caught:
        _load_request(str(path))
    assert caught.value.code == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"outer: [unterminated\n", id="malformed-yaml"),
        pytest.param(b"mode: [candidate}\n", id="mismatched-delimiter"),
        pytest.param(b"- item\n- item2\n", id="sequence-root"),
        pytest.param(b"candidate\n", id="scalar-root"),
        pytest.param(b"null\n", id="null-root"),
        pytest.param(b"", id="empty-document"),
        pytest.param(b"mode: \xff\n", id="invalid-utf8"),
    ],
)
def test_load_request_rejects_malformed_or_non_mapping_input(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "request.yaml"
    path.write_bytes(content)
    with pytest.raises(InvalidRequest) as caught:
        _load_request(str(path))
    assert caught.value.code == "INVALID_REQUEST"


def test_load_request_rejects_input_over_limit_in_bytes(tmp_path: Path) -> None:
    path = tmp_path / "request.yaml"
    # The character count is below the limit but its UTF-8 byte count is above it.
    content = "value: " + "é" * (REQUEST_SIZE_LIMIT // 2)
    assert len(content) < REQUEST_SIZE_LIMIT < len(content.encode("utf-8"))
    path.write_bytes(content.encode("utf-8"))
    with pytest.raises(InvalidRequest) as caught:
        _load_request(str(path))
    assert caught.value.code == "INVALID_REQUEST"


def test_load_request_accepts_input_at_byte_limit(tmp_path: Path) -> None:
    path = tmp_path / "request.yaml"
    prefix = b"mode: candidate\n#"
    path.write_bytes(prefix + b"x" * (REQUEST_SIZE_LIMIT - len(prefix)))
    assert path.stat().st_size == REQUEST_SIZE_LIMIT
    assert _load_request(str(path)) == {"mode": "candidate"}


def test_load_request_bounds_the_read_before_allocating(monkeypatch) -> None:
    read_sizes = []

    class OversizedStream:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size=-1):
            read_sizes.append(size)
            assert size == REQUEST_SIZE_LIMIT + 1
            return b"x" * size

    monkeypatch.setattr(Path, "open", lambda *args, **kwargs: OversizedStream())
    with pytest.raises(InvalidRequest, match="size limit"):
        _load_request("unused-input")
    assert read_sizes == [REQUEST_SIZE_LIMIT + 1]


@pytest.mark.parametrize("filename", ["pair.json", "pair.yaml", "pair"])
@pytest.mark.parametrize(
    "value",
    [
        pytest.param(1e20, id="positive-exponent"),
        pytest.param(-1e-20, id="negative-exponent"),
        pytest.param(5e-324, id="smallest-subnormal"),
        pytest.param(1.7976931348623157e308, id="max-finite-float"),
        pytest.param(-0.0, id="negative-zero"),
        pytest.param(1.0, id="whole-valued-float"),
        pytest.param(1 << 100, id="large-integer"),
    ],
)
def test_checker_round_trips_generated_numeric_candidate_bytes(
    tmp_path: Path, filename: str, value: int | float
) -> None:
    resolved = _resolved()
    source = resolved["sources"][1]
    source["document"]["shared"] = value
    source["grammar"]["fields"]["shared"] = {"type": "number", "const": value}
    generated = candidate_bytes(_synthesize_candidate_pair(resolved))
    if value == 1e20:
        assert b"1e+20" in generated
    path = tmp_path / filename
    path.write_bytes(generated)
    assert candidate_bytes(_load_request(str(path))) == generated

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "l9_semantic_compiler",
            "schema-candidate-check",
            str(path),
        ],
        cwd=tmp_path,
        env=_environment(),
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == 0, (completed.stdout, completed.stderr)
    report = json.loads(completed.stdout)
    assert report["status"] == "candidate_digests_consistent"
    assert report["authenticity"] == "not_established"


@pytest.mark.parametrize("filename", ["values.json", "values.yaml", "values"])
def test_generated_json_numeric_encodings_round_trip_exactly(
    tmp_path: Path, filename: str
) -> None:
    rng = random.Random(20261107)
    values = [0.0, -0.0, 5e-324, -5e-324, 1e20, -1e-20, 1 << 11999]
    for _ in range(1024):
        value = struct.unpack(">d", rng.getrandbits(64).to_bytes(8, "big"))[0]
        if math.isfinite(value):
            values.append(value)
    encoded = candidate_bytes({"numbers": values})
    path = tmp_path / filename
    path.write_bytes(encoded)
    assert candidate_bytes(_load_request(str(path))) == encoded


@pytest.mark.parametrize("filename", ["candidate.json", "candidate.yaml", "candidate"])
@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b'{"secret":"canary-secret","x":1,"x":2}', id="duplicate"),
        pytest.param(b'{"secret":"canary-secret","x":NaN}', id="nan"),
        pytest.param(b'{"secret":"canary-secret","x":Infinity}', id="infinity"),
        pytest.param(
            b'{"secret":"canary-secret","x":-Infinity}', id="negative-infinity"
        ),
        pytest.param(b'{"secret":"canary-secret","x":1e9999}', id="float-overflow"),
        pytest.param(b'{"secret":"canary-secret","x":"\xff"}', id="invalid-utf8"),
    ],
)
def test_candidate_checker_rejects_invalid_json_without_leaking_input(
    tmp_path: Path, filename: str, content: bytes, capsysbinary
) -> None:
    path = tmp_path / filename
    path.write_bytes(content)
    assert candidate_cli.schema_candidate_check_command(str(path)) == 2
    captured = capsysbinary.readouterr()
    report = json.loads(captured.out)
    assert report["status"] == "failed"
    assert report["error"]["code"] == "INVALID_REQUEST"
    assert report["schemas_emitted"] == []
    assert b"canary-secret" not in captured.out + captured.err


@pytest.mark.parametrize("number", [".nan", ".inf", "-.inf", "!!float 1.0e+9999"])
def test_load_request_rejects_nonfinite_yaml_numbers(
    tmp_path: Path, number: str
) -> None:
    path = tmp_path / "request.yaml"
    path.write_text(f"nested:\n  - {number}\n", encoding="utf-8")
    with pytest.raises(InvalidRequest, match="non-finite"):
        _load_request(str(path))


@pytest.mark.parametrize("content", [b"mode: candidate\n", b'{"mode":"candidate",}'])
def test_json_suffix_never_falls_back_to_yaml(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "request.JSON"
    path.write_bytes(content)
    with pytest.raises(InvalidRequest, match="malformed"):
        _load_request(str(path))


@pytest.mark.parametrize("extra_bytes", [0, 1], ids=["at-limit", "over-limit"])
def test_generated_pair_output_limit_is_checked_before_any_pair_is_written(
    tmp_path: Path, monkeypatch, capsysbinary, extra_bytes: int
) -> None:
    assert candidate_cli._CANDIDATE_FILE_SIZE_LIMIT == REQUEST_SIZE_LIMIT
    resolved = _resolved()
    base_size = len(candidate_bytes(_synthesize_candidate_pair(resolved)))
    padding = REQUEST_SIZE_LIMIT + extra_bytes - base_size
    assert padding > 0
    resolved["compiler"]["repository"] += "x" * padding
    # Exercise the CLI's own output boundary independently of the public
    # operation's separate limit by replacing only that operation.
    monkeypatch.setattr(
        schema_candidate_synthesis,
        "synthesize_candidate",
        lambda request: _synthesize_candidate_pair(resolved),
    )
    request_path = tmp_path / "request.json"
    request_path.write_bytes(b"{}")

    status = candidate_cli.schema_synthesize_command(str(request_path))
    captured = capsysbinary.readouterr()
    assert captured.err == b""
    if extra_bytes:
        assert status == 3
        report = json.loads(captured.out)
        assert report["status"] == "unknown"
        assert report["canonical"] is False
        assert report["admission"] == "not_granted"
        assert report["schemas_emitted"] == []
        assert report["error"]["code"] == "UNKNOWN_SEMANTIC_OPERATOR"
        assert report["error"]["diagnostics"]["reason"] == (
            "candidate_file_size_limit_exceeded"
        )
        assert (
            not {"projection_schema", "composition_schema", "provenance"}
            & report.keys()
        )
        assert len(captured.out) < 1024
    else:
        assert status == 0
        assert len(captured.out) == REQUEST_SIZE_LIMIT
        # Exercise the actual bounded checker read without creating a 2 MB file.
        monkeypatch.setattr(
            Path, "open", lambda *args, **kwargs: io.BytesIO(captured.out)
        )
        assert candidate_cli.schema_candidate_check_command("candidate.json") == 0
        check_report = json.loads(capsysbinary.readouterr().out)
        assert check_report["status"] == "candidate_digests_consistent"


def _environment() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SOURCE_DIR), env.get("PYTHONPATH", "")) if part
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _snapshot(root: Path) -> dict[str, tuple[str, bytes]]:
    """Record files and directories, including Git internals and output canaries."""
    result: dict[str, tuple[str, bytes]] = {}
    for path in root.rglob("*"):
        relative = str(path.relative_to(root))
        if path.is_symlink():
            result[relative] = ("symlink", os.fsencode(os.readlink(path)))
        elif path.is_dir():
            result[relative] = ("directory", b"")
        elif path.is_file():
            result[relative] = ("file", path.read_bytes())
    return result


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        pytest.param("request.yaml", b"mode: [candidate\n", id="malformed-yaml"),
        pytest.param(
            "request.yaml", b"mode: candidate\nmode: candidate\n", id="duplicate-yaml"
        ),
        pytest.param(
            "request.yaml",
            b"sources:\n  - {ref: one, ref: two}\n",
            id="nested-duplicate-yaml",
        ),
        pytest.param(
            "request.json",
            b'{"sources":[{"ref":"one","ref":"two"}]}',
            id="nested-duplicate-json",
        ),
        pytest.param(
            "request.yaml", b"settings: {<<: {mode: candidate}}\n", id="yaml-merge"
        ),
        pytest.param("request.yaml", b"mode: \xff\n", id="invalid-utf8"),
        pytest.param("request.yaml", b"- not-a-mapping\n", id="non-mapping-root"),
    ],
)
def test_real_cli_invalid_request_fails_without_schema_or_side_effects(
    tmp_path: Path, filename: str, content: bytes
) -> None:
    # Use a separate actual Git worktree; never operate on the developer's checkout.
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    subprocess.run(
        ["git", "init", "-q", str(worktree)], check=True, capture_output=True
    )
    tracked = worktree / "tracked.txt"
    tracked.write_text("tracked canary\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(worktree), "add", "--", "tracked.txt"],
        check=True,
        capture_output=True,
    )
    tracked.write_text("dirty tracked canary\n", encoding="utf-8")
    output_dir = worktree / "output"
    output_dir.mkdir()
    (output_dir / "existing.json").write_bytes(b"existing worktree output\n")
    (tmp_path / "external-output.json").write_bytes(b"existing external output\n")
    request = tmp_path / filename
    request.write_bytes(content)
    before = _snapshot(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "l9_semantic_compiler",
            "schema-synthesize",
            str(request),
        ],
        cwd=worktree,
        env=_environment(),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    assert completed.returncode == 2, (completed.stdout, completed.stderr)
    result = json.loads(completed.stdout)
    assert isinstance(result, dict)
    assert result["status"] == "failed"
    assert result["canonical"] is False
    assert result["admission"] == "not_granted"
    assert result["schemas_emitted"] == []
    assert result["error"]["code"] == "INVALID_REQUEST"
    assert (
        not {"schema", "schemas", "projection_schema", "composition_schema"}
        & result.keys()
    )
    assert _snapshot(tmp_path) == before


def test_schema_synthesize_help_is_candidate_only_and_not_admission(
    tmp_path: Path,
) -> None:
    before = _snapshot(tmp_path)
    completed = subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", "schema-synthesize", "--help"],
        cwd=tmp_path,
        env=_environment(),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    help_text = " ".join(completed.stdout.lower().split())
    assert "candidate" in help_text
    assert re.search(
        r"\b(?:not|no)\s+(?:an?\s+)?admission\b|"
        r"\badmission\s+(?:is\s+)?not\s+(?:granted|conferred)\b",
        help_text,
    )
    assert _snapshot(tmp_path) == before


# --- Public entry-point integration (PR #26 closeout) ------------------------
#
# These regressions pin the CLI to the single public operation
# ``synthesize_candidate(request)``. Against the halted snapshot they fail: the
# adapter imported the removed name ``synthesize_candidate_pair`` outside its
# error handler and resolved inputs itself before handing them over.


def test_cli_adapter_never_references_the_removed_pre_resolved_entry_point() -> None:
    text = (
        SOURCE_DIR / "l9_semantic_compiler" / "candidate_synthesis_cli.py"
    ).read_text(encoding="utf-8")
    assert "synthesize_candidate_pair" not in text
    assert "resolve_candidate_inputs" not in text
    assert not hasattr(schema_candidate_synthesis, "synthesize_candidate_pair")


def test_cli_delegates_exactly_once_to_the_public_operation_with_the_parsed_request(
    tmp_path: Path, monkeypatch, capsysbinary
) -> None:
    resolved = _resolved()
    calls: list[object] = []

    def public_operation(request: dict) -> dict:
        calls.append(request)
        return _synthesize_candidate_pair(resolved)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("the CLI must not resolve inputs itself")

    monkeypatch.setattr(
        schema_candidate_synthesis, "synthesize_candidate", public_operation
    )
    monkeypatch.setattr(schema_synthesis_binding, "resolve_candidate_inputs", forbidden)
    monkeypatch.setattr(
        schema_candidate_synthesis, "_resolve_candidate_inputs", forbidden
    )
    request_path = tmp_path / "request.json"
    request_path.write_bytes(b'{"mode":"candidate","marker":"parsed"}')

    status = candidate_cli.schema_synthesize_command(str(request_path))
    captured = capsysbinary.readouterr()
    assert status == 0, captured.out
    assert captured.err == b""
    assert calls == [{"mode": "candidate", "marker": "parsed"}]
    assert captured.out == candidate_bytes(_synthesize_candidate_pair(resolved))


@pytest.mark.parametrize(
    "exception",
    [
        RuntimeError("canary-secret"),
        KeyError("canary-secret"),
        TypeError("canary-secret"),
        RecursionError("canary-secret"),
    ],
    ids=["runtime", "key", "type", "recursion"],
)
@pytest.mark.parametrize("command", ["synthesize", "check"])
def test_cli_types_unexpected_failures_without_traceback_or_input_echo(
    tmp_path: Path, monkeypatch, capsysbinary, exception: Exception, command: str
) -> None:
    def explode(_value: dict) -> dict:
        raise exception

    path = tmp_path / "input.json"
    path.write_bytes(b'{"mode":"candidate"}')
    if command == "synthesize":
        monkeypatch.setattr(schema_candidate_synthesis, "synthesize_candidate", explode)
        status = candidate_cli.schema_synthesize_command(str(path))
    else:
        monkeypatch.setattr(
            schema_candidate_synthesis, "verify_candidate_pair", explode
        )
        status = candidate_cli.schema_candidate_check_command(str(path))
    captured = capsysbinary.readouterr()
    assert status == 2
    assert captured.err == b""
    report = json.loads(captured.out)
    assert report["status"] == "failed"
    assert report["canonical"] is False
    assert report["admission"] == "not_granted"
    assert report["schemas_emitted"] == []
    assert report["error"]["code"] == "INTERNAL_FAILURE"
    assert report["error"]["diagnostics"]["exception_type"] == type(exception).__name__
    assert not {"projection_schema", "composition_schema", "provenance"} & report.keys()
    assert b"canary-secret" not in captured.out
