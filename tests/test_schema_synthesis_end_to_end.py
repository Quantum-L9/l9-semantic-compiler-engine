"""End-to-end evidence for the *non-admitted* synthesis prototype only.

All authorities, governing documents, commits, and identities below are test-only.
The tests do not exercise producer/consumer replay, production schema qualification,
or project/compose admission. No working tree supplies data to the resolver.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zlib
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import (
    InvalidRequest,
    SemanticCompilerError,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.engine.selectors import select_records
from l9_semantic_compiler.passes import schema_candidate_synthesis as synthesis_pass
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    candidate_bytes,
    synthesize_candidate,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    validate_candidate_composition,
    validate_candidate_projection,
)
from l9_semantic_compiler.passes.schema_synthesis_binding import (
    resolve_candidate_inputs,
)


REPOSITORY = "Quantum-L9/.github"
GOVERNANCE_REPOSITORY = "example.test/synthetic-governance"
OWNER = "example.test/synthetic-owner"
PROJECTION = "l9.projection/synthetic-pair@1"
COMPOSITION = "l9.compose/synthetic-pair@1"
PROJECTION_SCHEMA = "l9.synthetic-projection/v1"
COMPOSITION_SCHEMA = "l9.synthetic-composition/v1"
DIALECT = "l9.schema-dialect/candidate-v2@1"
OPERATION = "l9.operation/synthetic-synthesis@1"
BINDINGS = "l9.binding/synthetic-grammar-catalog@1"
ALPHA_REF = "l9.source/synthetic-alpha@1"
BETA_REF = "l9.source/synthetic-beta@1"
ALPHA_GRAMMAR = "l9.grammar/synthetic-alpha@1"
BETA_GRAMMAR = "l9.grammar/synthetic-beta@1"
ALPHA_SELECTORS = ["$"]
BETA_SELECTORS = ["$.shared", '$.records[?(@.kind=="keep")]']
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _raw_digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _json_bytes(value, *, newline=False) -> bytes:
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return data + (b"\n" if newline else b"")


def _git(root: Path, *args: str) -> str:
    """As in test_projection.Authority, commits are real Git objects, not mocks."""
    return subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=synthetic test",
            "-c",
            "user.email=synthetic@example.invalid",
            *args,
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ).stdout.strip()


def _init(root: Path) -> None:
    root.mkdir(parents=True)
    _git(root, "init", "-q")


def _commit(root: Path, message: str) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", message)
    return _git(root, "rev-parse", "HEAD")


def _put(root: Path, path: str, document: dict) -> str:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return _raw_digest(target.read_bytes())


def _canonical(artifact_id: str, **extra) -> dict:
    return {"artifact_id": artifact_id, "canonical": True, **extra}


def _draft(kind: str, artifact_id: str, **extra) -> dict:
    return {
        "document_kind": kind,
        "artifact_id": artifact_id,
        "owner": OWNER,
        "approval_status": "candidate",
        **extra,
    }


def _synthetic_fixture(base: Path, *, unsupported_grammar: bool = False) -> dict:
    authority_root, governance_root = base / "authority", base / "governance"
    _init(authority_root)
    _init(governance_root)
    projection = {
        "id": PROJECTION,
        "class": "consumer",
        "consumer": "synthetic-test",
        "purpose": "Exercise independent source grammars, not production admission",
        "sources": {
            "alpha": {"selectors": deepcopy(ALPHA_SELECTORS)},
            "beta": {"selectors": deepcopy(BETA_SELECTORS)},
        },
        "output": {"schema": PROJECTION_SCHEMA},
    }
    composition = {
        "id": COMPOSITION,
        "purpose": "synthetic namespace witness",
        "accepts": ["projection_artifact"],
        "composes": {"projection_profile": PROJECTION},
        "merge_strategy": {
            "placement": "source_class_namespace",
            "source_coverage": "exact",
            "duplicate_source": "conflict",
            "semantic_identity_collision": "require_equivalence",
        },
        "conflict_result": "invalid",
        "output": {"schema": COMPOSITION_SCHEMA},
    }
    alpha = _canonical(
        ALPHA_REF,
        schema="l9.synthetic-alpha/v1",
        authority={"owner": REPOSITORY},
        shared="ready",
        tags=["one", "two"],
    )
    beta = _canonical(
        BETA_REF,
        schema="l9.synthetic-beta/v1",
        authority={"owner": REPOSITORY},
        shared=3,
        records=[
            {"id": "keep-one", "kind": "keep", "enabled": True},
            {"id": "drop-one", "kind": "drop", "enabled": False},
        ],
        hidden="not-selected",
    )
    alpha_descriptor = {
        "type": "object",
        "additional_properties": False,
        "required": [
            "artifact_id",
            "canonical",
            "schema",
            "authority",
            "shared",
            "tags",
        ],
        "fields": {
            "artifact_id": {"type": "string", "const": ALPHA_REF},
            "canonical": {"type": "boolean", "const": True},
            "schema": {"type": "string", "const": "l9.synthetic-alpha/v1"},
            "authority": {
                "type": "object",
                "additional_properties": False,
                "required": ["owner"],
                "fields": {"owner": {"type": "string", "const": REPOSITORY}},
            },
            "shared": {"type": "string", "enum": ["ready", "later"]},
            "tags": {"type": "string_list", "min_items": 1},
        },
    }
    beta_descriptor = {
        "type": "object",
        "additional_properties": True,
        "required": ["shared", "records", "hidden"],
        "fields": {
            "shared": {"type": "integer", "enum": [3, 8]},
            "records": {
                "type": "array",
                "min_items": 2,
                "items": {
                    "type": "object",
                    "additional_properties": False,
                    "required": ["id", "kind"],
                    "fields": {
                        "id": {"type": "string"},
                        "kind": {"type": "string", "enum": ["keep", "drop"]},
                        "enabled": {"type": "boolean"},
                    },
                },
            },
            "hidden": {"type": "string"},
        },
    }
    if unsupported_grammar:
        beta_descriptor["fields"]["shared"]["pattern"] = "unsupported"

    _put(
        authority_root,
        "semantics/generic_compiler_manifest.yaml",
        _canonical(
            "l9.manifest/synthetic@1",
            schema="l9.generic-compiler-manifest/v1",
            authority={"owner": REPOSITORY},
            requires={
                "contracts": ["compiler_contract.yaml"],
                "artifact_schemas": ["placeholder_schema.yaml"],
                "compiler_catalogs": ["selector_model.yaml"],
            },
        ),
    )
    _put(
        authority_root,
        "semantics/compiler_contract.yaml",
        _canonical(
            "l9.compiler/generic@1",
            inputs={
                "canonical_sources": {"registry": "canonical_sources.yaml"},
                "profiles": ["profiles.yaml"],
            },
        ),
    )
    _put(
        authority_root,
        "semantics/placeholder_schema.yaml",
        _canonical(
            "l9.schema/synthetic-placeholder@1",
            schema="l9.schema-definition/v1",
        ),
    )
    # Pin the exact selector model whose semantics the implementation supports;
    # retaining the label while changing rules must not authorize new behavior.
    selector_bytes = (
        PROJECT_ROOT
        / "tests/specimens/github-semantics-f9993ed1/semantics/selector_model.yaml"
    ).read_bytes()
    selector_path = authority_root / "semantics/selector_model.yaml"
    selector_path.write_bytes(selector_bytes)
    selector_digest = _raw_digest(selector_bytes)
    _put(
        authority_root,
        "semantics/canonical_sources.yaml",
        _canonical(
            "l9.sources/synthetic@1",
            schema="l9.canonical-sources/v1",
            authority={"owner": REPOSITORY},
            sources=[
                {
                    "id": ALPHA_REF,
                    "path": "semantics/alpha.yaml",
                    "canonical": True,
                    "projection_allowed": True,
                },
                {
                    "id": BETA_REF,
                    "path": "semantics/beta.yaml",
                    "canonical": True,
                    "projection_allowed": True,
                },
            ],
        ),
    )
    _put(
        authority_root,
        "semantics/profiles.yaml",
        _canonical(
            "l9.profiles/synthetic@1",
            source_classes={
                "alpha": {"canonical_artifact": "alpha.yaml"},
                "beta": {"canonical_artifact": "beta.yaml"},
            },
            projection_profiles=[projection],
            composition_profiles=[composition],
        ),
    )
    alpha_digest = _put(authority_root, "semantics/alpha.yaml", alpha)
    beta_digest = _put(authority_root, "semantics/beta.yaml", beta)
    s0 = _commit(authority_root, "S0: wholly synthetic authority")

    source_specs = [
        (
            "alpha",
            ALPHA_REF,
            "semantics/alpha.yaml",
            alpha_digest,
            ALPHA_GRAMMAR,
            "grammars/alpha.yaml",
            ALPHA_SELECTORS,
            alpha_descriptor,
        ),
        (
            "beta",
            BETA_REF,
            "semantics/beta.yaml",
            beta_digest,
            BETA_GRAMMAR,
            "grammars/beta.yaml",
            BETA_SELECTORS,
            beta_descriptor,
        ),
    ]
    grammar_pins, binding_items = [], []
    for (
        cls,
        ref,
        path,
        source_hash,
        grammar_ref,
        grammar_path,
        selectors,
        descriptor,
    ) in source_specs:
        grammar_document = _draft(
            "source_field_grammar_candidate",
            grammar_ref,
            source_class=cls,
            source_ref=ref,
            source_path=path,
            source_revision=s0,
            source_digest=source_hash,
            applies_to_selectors=deepcopy(selectors),
            grammar=deepcopy(descriptor),
        )
        grammar_hash = _put(governance_root, grammar_path, grammar_document)
        grammar_pins.append(
            {
                "ref": grammar_ref,
                "path": grammar_path,
                "owner": OWNER,
                "digest": grammar_hash,
            }
        )
        binding_items.append(
            {
                "source_class": cls,
                "source_ref": ref,
                "source_path": path,
                "source_revision": s0,
                "source_digest": source_hash,
                "grammar_ref": grammar_ref,
                "grammar_path": grammar_path,
                "grammar_digest": grammar_hash,
                "grammar_owner": OWNER,
                "applies_to_selectors": deepcopy(selectors),
                "approval_status": "candidate",
            }
        )
    g1 = _commit(governance_root, "G1: independent test grammar blobs")
    for pin, binding in zip(grammar_pins, binding_items, strict=True):
        pin["revision"] = g1
        binding["grammar_revision"] = g1

    operation = _draft(
        "schema_synthesis_operation_candidate", OPERATION, dialect_ref=DIALECT
    )
    dialect = _draft(
        "schema_synthesis_dialect_candidate",
        DIALECT,
        protocol="source-dispatched-candidate/v2",
        supported_operators=[
            "type",
            "fields",
            "items",
            "required",
            "const",
            "enum",
            "min_items",
            "additional_properties",
        ],
    )
    catalog = _draft(
        "source_field_grammar_bindings_candidate", BINDINGS, bindings=binding_items
    )
    operation_digest = _put(governance_root, "operation.yaml", operation)
    dialect_digest = _put(governance_root, "dialect.yaml", dialect)
    catalog_digest = _put(governance_root, "bindings.yaml", catalog)
    g2 = _commit(governance_root, "G2: test operation dialect and binding catalog")
    assert g1 != g2 and _git(governance_root, "rev-parse", f"{g2}^") == g1

    request = {
        "mode": "candidate",
        "authority": {
            "root": str(authority_root),
            "repository": REPOSITORY,
            "revision": s0,
        },
        "projection_profile": {
            "ref": PROJECTION,
            "digest": _raw_digest(_json_bytes(projection)),
        },
        "composition_profile": {
            "ref": COMPOSITION,
            "digest": _raw_digest(_json_bytes(composition)),
        },
        "selector_model": {
            "ref": "l9.selector-model/global@1",
            "path": "semantics/selector_model.yaml",
            "digest": selector_digest,
        },
        "source_order": ["alpha", "beta"],
        "sources": [
            {
                "source_class": cls,
                "ref": ref,
                "path": path,
                "revision": s0,
                "digest": source_hash,
            }
            for cls, ref, path, source_hash, *_ in source_specs
        ],
        "governance": {
            "root": str(governance_root),
            "repository": GOVERNANCE_REPOSITORY,
            "revision": g2,
            "operation": {
                "ref": OPERATION,
                "path": "operation.yaml",
                "owner": OWNER,
                "digest": operation_digest,
            },
            "dialect": {
                "ref": DIALECT,
                "path": "dialect.yaml",
                "owner": OWNER,
                "digest": dialect_digest,
            },
            "bindings": {
                "ref": BINDINGS,
                "path": "bindings.yaml",
                "owner": OWNER,
                "digest": catalog_digest,
            },
            "grammars": grammar_pins,
        },
        "compiler": {
            "repository": "example.test/compiler-identity-assertion",
            "revision": "a" * 40,
            "executable_digest": "sha256:" + "b" * 64,
        },
    }
    # Independently check that the real authority registry resolves precisely these bytes.
    opened = CanonicalAuthority(authority_root, s0, repository=REPOSITORY)
    assert opened.resolve_profile(PROJECTION).record == projection
    assert opened.resolve_profile(COMPOSITION).record == composition
    for cls, ref, path, source_hash, *_ in source_specs:
        source = opened.resolve_source(opened.resolve_profile(PROJECTION).catalog, cls)
        assert (source.ref, source.document.path, source.document.digest) == (
            ref,
            path,
            source_hash,
        )
    return {
        "request": request,
        "authority": authority_root,
        "governance": governance_root,
        "s0": s0,
        "g1": g1,
        "g2": g2,
        "alpha": alpha,
        "beta": beta,
        "catalog": catalog,
    }


@pytest.fixture
def specimen(tmp_path):
    return _synthetic_fixture(tmp_path)


def _run_cli(tmp_path: Path, request: dict, name: str = "request.yaml"):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(request, sort_keys=False), encoding="utf-8")
    return _run_path(path)


def _run_path(path: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = (
        str(PROJECT_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", "schema-synthesize", str(path)],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def _assert_no_schema(result):
    assert result.returncode in (2, 3), result.stderr.decode(errors="replace")
    body = json.loads(result.stdout)
    assert body["canonical"] is False and body["admission"] == "not_granted"
    assert body.get("schemas_emitted", []) == []
    assert "projection_schema" not in body and "composition_schema" not in body
    return body


def _assert_manifest_matches(result):
    """Independently encode and hash all three output documents on the caller side."""
    for name in ("projection_schema", "composition_schema", "provenance"):
        if (
            _raw_digest(_json_bytes(result[name], newline=True))
            != result["output_digests"][name]
        ):
            raise ValueError(f"{name} digest mismatch")


def _constraint_paths(descriptor, path):
    """List every emitted constraint independently of the producer's trace walk."""
    found = {
        (path + "/" + keyword, keyword)
        for keyword in (
            "type",
            "required",
            "additional_properties",
            "const",
            "enum",
            "min_items",
        )
        if keyword in descriptor
    }
    if descriptor["type"] == "object":
        for name, child in descriptor["fields"].items():
            escaped = name.replace("~", "~0").replace("/", "~1")
            found |= _constraint_paths(child, path + "/fields/" + escaped)
    elif descriptor["type"] == "array":
        found |= _constraint_paths(descriptor["items"], path + "/items")
    return found


def _selected(specimen):
    alpha, a_coverage = select_records(specimen["alpha"], ALPHA_SELECTORS)
    beta, b_coverage = select_records(specimen["beta"], BETA_SELECTORS)
    assert all(x["status"] == "resolved" for x in a_coverage + b_coverage)
    assert alpha["schema"] == "l9.synthetic-alpha/v1"
    assert beta == {
        "shared": 3,
        "records": [{"id": "keep-one", "kind": "keep", "enabled": True}],
    }
    return alpha, beta


def test_cli_is_byte_deterministic_noncanonical_with_full_pins_and_traces(
    specimen, tmp_path
):
    request = specimen["request"]
    first = _run_cli(tmp_path, request, "one/request.yaml")
    second = _run_cli(tmp_path, deepcopy(request), "two/request.yaml")
    assert first.returncode == second.returncode == 0, (
        first.stderr,
        first.stdout,
        second.stderr,
    )
    assert first.stdout == second.stdout
    result = json.loads(first.stdout)
    assert first.stdout == _json_bytes(result, newline=True)
    assert result["status"] == "candidate"
    assert result["canonical"] is False and result["admission"] == "not_granted"
    for key, kind, schema in (
        ("projection_schema", "projection_schema_candidate", PROJECTION_SCHEMA),
        ("composition_schema", "composition_schema_candidate", COMPOSITION_SCHEMA),
    ):
        candidate = result[key]
        assert candidate["document_kind"] == kind
        assert (
            candidate["canonical"] is False and candidate["admission"] == "not_granted"
        )
        assert candidate["schema_id"] == schema
        assert [
            (s["source_class"], s["source_ref"]) for s in candidate["source_shapes"]
        ] == [
            ("alpha", ALPHA_REF),
            ("beta", BETA_REF),
        ]
    _assert_manifest_matches(result)
    assert (
        result["output_digests"]["digest_basis"]
        == "canonical_json_utf8_sorted_keys_with_newline"
    )
    assert result["composition_schema"]["required_namespaces"] == ["alpha", "beta"]
    shapes = result["projection_schema"]["source_shapes"]
    assert shapes[0]["descriptor"]["additional_properties"] is False
    assert shapes[1]["descriptor"]["additional_properties"] is True
    assert shapes[0]["descriptor"]["fields"]["schema"] == {
        "type": "string",
        "const": "l9.synthetic-alpha/v1",
    }
    assert shapes[0]["descriptor"]["fields"]["shared"]["type"] == "string"
    assert shapes[1]["descriptor"]["fields"]["shared"]["type"] == "integer"
    assert "hidden" not in shapes[1]["descriptor"]["fields"]
    assert "hidden" not in shapes[1]["descriptor"].get("required", [])
    assert "min_items" not in shapes[1]["descriptor"]["fields"]["records"]

    provenance = result["provenance"]
    assert provenance["authority"] == {
        "repository": REPOSITORY,
        "revision": specimen["s0"],
        "repository_identity_basis": "caller_asserted",
        "parser_scope": "candidate_strict_preflight_legacy_parser_equivalence_bounded_aliases",
    }
    assert provenance["selector_model"] == {
        **request["selector_model"],
        "revision": request["authority"]["revision"],
        "digest_basis": "raw_git_blob_bytes",
        "fingerprint_basis": "raw_git_blob_bytes_implementation_compatibility_only",
    }
    assert provenance["source_order"] == request["source_order"] == ["alpha", "beta"]
    assert (
        provenance["selector_model_verification_basis"]
        == "resolver_verified_not_reread_or_reauthenticated_by_synthesis"
    )
    assert (
        provenance["source_order_verification_basis"]
        == "resolver_verified_not_reauthenticated_by_synthesis"
    )
    assert (
        provenance["compiler"]["verification_basis"]
        == "caller_asserted_not_independently_verified"
    )
    assert (
        provenance["compiler"]["executable_digest"]
        == request["compiler"]["executable_digest"]
    )
    assert (
        provenance["projection_profile"]["digest"]
        == request["projection_profile"]["digest"]
    )
    assert (
        provenance["composition_profile"]["digest"]
        == request["composition_profile"]["digest"]
    )
    for name in ("operation", "dialect", "bindings"):
        for k in ("ref", "path", "owner", "digest"):
            assert provenance[name][k] == request["governance"][name][k]
        assert provenance[name]["revision"] == specimen["g2"]
        assert provenance[name]["owner_basis"] == (
            "caller_asserted_and_document_declared_not_externally_authenticated"
        )
    alpha, beta = _selected(specimen)
    for item, pin, grammar_pin, payload, selectors in zip(
        provenance["sources"],
        request["sources"],
        request["governance"]["grammars"],
        (alpha, beta),
        (ALPHA_SELECTORS, BETA_SELECTORS),
        strict=True,
    ):
        assert item["source_digest"] == pin["digest"]
        assert item["source_revision"] == specimen["s0"]
        assert item["selectors"] == selectors
        assert item["selected_payload_digest"] == _raw_digest(_json_bytes(payload))
        assert item["grammar_coordinate"]["revision"] == specimen["g1"]
        for key in ("ref", "path", "owner", "digest"):
            assert item["grammar_coordinate"][key] == grammar_pin[key]
        assert item["grammar_coordinate"]["owner_basis"] == (
            "caller_asserted_and_document_declared_not_externally_authenticated"
        )
    traces = provenance["constraint_traces"]
    assert {t["constraint"] for t in traces} >= {
        "type",
        "required",
        "additional_properties",
        "const",
        "enum",
        "min_items",
    }
    assert {t["source_class"] for t in traces} == {"alpha", "beta"}
    assert all(t["grammar_constraint_path"].startswith("/grammar/") for t in traces)
    assert all("grammar_coordinate" not in t for t in traces)
    assert all(
        t["candidates"] == ["projection_schema", "composition_schema"] for t in traces
    )
    for candidate_name in ("projection_schema", "composition_schema"):
        for index, shape in enumerate(result[candidate_name]["source_shapes"]):
            expected = _constraint_paths(
                shape["descriptor"], f"/source_shapes/{index}/descriptor"
            )
            actual = {
                (trace["candidate_constraint_path"], trace["constraint"])
                for trace in traces
                if candidate_name in trace["candidates"]
                and trace["source_class"] == shape["source_class"]
                and trace["source_ref"] == shape["source_ref"]
            }
            assert actual == expected
    assert "independent_consumer_replay" in provenance["not_evaluated"]
    assert "admission" in provenance["not_evaluated"]
    rendered = first.stdout.decode()
    assert (
        str(specimen["authority"]) not in rendered
        and str(specimen["governance"]) not in rendered
    )
    assert '"status":"pass"' not in rendered.lower()
    assert '"admission":"granted"' not in rendered.lower()
    # Exercise the stable API separately against exactly the same independently supplied pins.
    assert candidate_bytes(synthesize_candidate(deepcopy(request))) == first.stdout


def test_public_api_reresolves_pins_and_ignores_mutated_resolver_output(specimen):
    request = deepcopy(specimen["request"])
    request_before = deepcopy(request)
    resolved = resolve_candidate_inputs(request)
    resolved["sources"][0]["document"]["shared"] = "poisoned"
    resolved["sources"][0]["grammar"]["fields"]["shared"]["enum"] = ["poisoned"]
    resolved["sources"][0]["grammar"]["additional_properties"] = True

    # A resolved mapping is not a request and cannot enter the public API.
    assert not hasattr(synthesis_pass, "synthesize_candidate_pair")
    with pytest.raises(InvalidRequest):
        synthesize_candidate(resolved)

    result = synthesize_candidate(request)
    assert request == request_before
    source_bytes = (specimen["authority"] / "semantics/alpha.yaml").read_bytes()
    grammar_bytes = (specimen["governance"] / "grammars/alpha.yaml").read_bytes()
    assert _raw_digest(source_bytes) == request["sources"][0]["digest"]
    assert _raw_digest(grammar_bytes) == request["governance"]["grammars"][0]["digest"]
    pinned_source = yaml.safe_load(source_bytes)
    pinned_grammar = yaml.safe_load(grammar_bytes)["grammar"]
    for name in ("projection_schema", "composition_schema"):
        descriptor = result[name]["source_shapes"][0]["descriptor"]
        assert descriptor == pinned_grammar
        assert descriptor["fields"]["shared"]["enum"] == ["ready", "later"]
        assert descriptor["additional_properties"] is False
    source_provenance = result["provenance"]["sources"][0]
    assert source_provenance["source_digest"] == _raw_digest(source_bytes)
    assert source_provenance["selected_payload_digest"] == _raw_digest(
        _json_bytes(pinned_source)
    )
    assert source_provenance["grammar_coordinate"]["digest"] == _raw_digest(
        grammar_bytes
    )
    traces = [
        t
        for t in result["provenance"]["constraint_traces"]
        if t["source_class"] == "alpha"
        and t["grammar_constraint_path"] == "/grammar/fields/shared/enum"
    ]
    assert len(traces) == 1
    assert all(t["derivation"] == "copied_from_grammar" for t in traces)
    assert all(
        t["candidates"] == ["projection_schema", "composition_schema"] for t in traces
    )
    assert source_provenance["grammar_coordinate"]["digest"] == _raw_digest(
        grammar_bytes
    )
    assert "poisoned" not in candidate_bytes(result).decode()
    _assert_manifest_matches(result)


@pytest.mark.parametrize("blob", ["source", "grammar"])
def test_public_api_rejects_corrupted_pinned_git_object(specimen, blob):
    request = specimen["request"]
    synthesize_candidate(request)  # Baseline: the original pinned objects are valid.
    if blob == "source":
        root, revision, path = (
            specimen["authority"],
            specimen["s0"],
            "semantics/alpha.yaml",
        )
    else:
        root, revision, path = (
            specimen["governance"],
            specimen["g1"],
            "grammars/alpha.yaml",
        )
    object_id = _git(root, "rev-parse", f"{revision}:{path}")
    loose_object = root / ".git" / "objects" / object_id[:2] / object_id[2:]
    raw = zlib.decompress(loose_object.read_bytes())
    kind, _, content = raw.partition(b"\0")
    assert kind.startswith(b"blob ")
    changed_content = content + b"\n# modified after pinning\n"
    loose_object.unlink()  # Git writes loose objects read-only, even in test fixtures.
    loose_object.write_bytes(
        zlib.compress(b"blob %d\0" % len(changed_content) + changed_content)
    )
    with pytest.raises(SemanticCompilerError) as caught:
        synthesize_candidate(request)
    assert caught.value.code == "REVISION_MISMATCH"


def test_validator_dispatches_by_envelope_and_enforces_exact_namespaces(specimen):
    result = synthesize_candidate(deepcopy(specimen["request"]))
    projection, composition = result["projection_schema"], result["composition_schema"]
    alpha, beta = _selected(specimen)
    validate_candidate_projection(
        projection, alpha, source_class="alpha", source_ref=ALPHA_REF
    )
    validate_candidate_projection(
        projection, beta, source_class="beta", source_ref=BETA_REF
    )
    validate_candidate_composition(composition, {"alpha": alpha, "beta": beta})
    with pytest.raises(StructuralValidationFailed):
        validate_candidate_projection(
            projection,
            dict(beta, shared="ready"),
            source_class="beta",
            source_ref=BETA_REF,
        )
    with pytest.raises(StructuralValidationFailed):
        validate_candidate_projection(
            projection, alpha, source_class="alpha", source_ref=BETA_REF
        )
    with pytest.raises(StructuralValidationFailed):
        validate_candidate_projection(
            projection, dict(alpha, tags=[]), source_class="alpha", source_ref=ALPHA_REF
        )
    with pytest.raises(StructuralValidationFailed):
        validate_candidate_composition(composition, {"alpha": alpha})
    with pytest.raises(StructuralValidationFailed):
        validate_candidate_composition(
            composition, {"alpha": alpha, "beta": beta, "extra": {}}
        )
    unsupported = deepcopy(projection)
    unsupported["source_shapes"][0]["descriptor"]["fields"]["shared"]["pattern"] = "x"
    with pytest.raises(UnknownSemanticOperator):
        validate_candidate_projection(
            unsupported, alpha, source_class="alpha", source_ref=ALPHA_REF
        )


@pytest.mark.parametrize("interface", ["api", "cli"])
@pytest.mark.parametrize(
    "pin",
    [
        "source",
        "projection",
        "composition",
        "selector_model",
        "grammar",
        "operation",
        "dialect",
        "bindings",
    ],
)
def test_tampered_independent_input_pins_are_rejected(
    specimen, tmp_path, pin, interface
):
    request = deepcopy(specimen["request"])
    wrong = "sha256:" + "0" * 64
    targets = {
        "source": request["sources"][0],
        "projection": request["projection_profile"],
        "composition": request["composition_profile"],
        "selector_model": request["selector_model"],
        "grammar": request["governance"]["grammars"][0],
        "operation": request["governance"]["operation"],
        "dialect": request["governance"]["dialect"],
        "bindings": request["governance"]["bindings"],
    }
    targets[pin]["digest"] = wrong
    if interface == "api":
        with pytest.raises(SemanticCompilerError) as caught:
            synthesize_candidate(request)
        assert caught.value.code == "REVISION_MISMATCH"
    else:
        body = _assert_no_schema(_run_cli(tmp_path, request))
        assert body["error"]["code"] == "REVISION_MISMATCH"


@pytest.mark.parametrize("interface", ["api", "cli"])
@pytest.mark.parametrize(
    "case,code",
    [
        ("missing_selector_model", "INVALID_REQUEST"),
        ("missing_source_order", "INVALID_REQUEST"),
        ("wrong_selector_ref", "REVISION_MISMATCH"),
        ("wrong_selector_path", "REVISION_MISMATCH"),
        ("reversed_source_order", "REVISION_MISMATCH"),
        ("fake_source_order", "REVISION_MISMATCH"),
    ],
)
def test_independent_selector_and_order_pin_negative_controls(
    specimen, tmp_path, case, code, interface
):
    request = deepcopy(specimen["request"])
    if case == "missing_selector_model":
        del request["selector_model"]
    elif case == "missing_source_order":
        del request["source_order"]
    elif case == "wrong_selector_ref":
        request["selector_model"]["ref"] = "l9.selector-model/global@2"
    elif case == "wrong_selector_path":
        request["selector_model"]["path"] = "semantics/other.yaml"
    elif case == "reversed_source_order":
        request["source_order"].reverse()
    else:
        request["source_order"] = ["alpha", "fake"]
    if interface == "api":
        with pytest.raises(SemanticCompilerError) as caught:
            synthesize_candidate(request)
        assert caught.value.code == code
    else:
        body = _assert_no_schema(_run_cli(tmp_path, request))
        assert body["error"]["code"] == code


def test_tampered_schema_or_manifest_digest_is_detected_by_independent_caller_check(
    specimen,
):
    result = synthesize_candidate(deepcopy(specimen["request"]))
    _assert_manifest_matches(result)
    tampered_schema = deepcopy(result)
    tampered_schema["projection_schema"]["source_shapes"][0]["descriptor"]["fields"][
        "shared"
    ]["type"] = "integer"
    tampered_digest = deepcopy(result)
    tampered_digest["output_digests"]["composition_schema"] = "sha256:" + "0" * 64
    tampered_provenance = deepcopy(result)
    tampered_provenance["provenance"]["selector_model"]["path"] = "fake/model.yaml"
    tampered_order = deepcopy(result)
    tampered_order["provenance"]["source_order"].reverse()
    tampered_provenance_digest = deepcopy(result)
    tampered_provenance_digest["output_digests"]["provenance"] = "sha256:" + "0" * 64
    for tampered in (
        tampered_schema,
        tampered_digest,
        tampered_provenance,
        tampered_order,
        tampered_provenance_digest,
    ):
        with pytest.raises(ValueError, match="digest mismatch"):
            _assert_manifest_matches(tampered)


@pytest.mark.parametrize("missing", ["operation", "grammar"])
def test_missing_governance_or_grammar_is_unknown_without_partial_schema(
    specimen, tmp_path, missing
):
    request = deepcopy(specimen["request"])
    if missing == "operation":
        request["governance"]["operation"]["path"] = "missing-operation.yaml"
    else:
        request["governance"]["grammars"] = []
    result = _run_cli(tmp_path, request)
    body = _assert_no_schema(result)
    assert result.returncode == 3 and body["status"] == "unknown"
    assert body["error"]["code"] in {
        "UNKNOWN_SEMANTIC_OPERATOR",
        "UNRESOLVED_REFERENCE",
    }


def test_unsupported_governed_grammar_is_unknown_without_partial_schema(tmp_path):
    specimen = _synthetic_fixture(tmp_path / "unsupported", unsupported_grammar=True)
    result = _run_cli(tmp_path, specimen["request"])
    body = _assert_no_schema(result)
    assert result.returncode == 3 and body["status"] == "unknown"
    assert body["error"]["code"] == "UNKNOWN_SEMANTIC_OPERATOR"


def test_real_child_revision_with_changed_blob_and_old_expected_pin_fails(
    specimen, tmp_path
):
    request = deepcopy(specimen["request"])
    changed = deepcopy(specimen["beta"])
    changed["shared"] = 8
    _put(specimen["authority"], "semantics/beta.yaml", changed)
    child = _commit(specimen["authority"], "S1: actually change a source")
    assert child != specimen["s0"]
    assert _git(specimen["authority"], "rev-parse", f"{child}^") == specimen["s0"]
    request["authority"]["revision"] = child
    for pin in request["sources"]:
        pin["revision"] = child
    # The expected raw hash stays the independently pinned S0 hash, not the S1 blob.
    assert request["sources"][1]["digest"] != _raw_digest(
        (specimen["authority"] / "semantics/beta.yaml").read_bytes()
    )
    with pytest.raises(SemanticCompilerError) as caught:
        synthesize_candidate(request)
    assert caught.value.code == "REVISION_MISMATCH"
    body = _assert_no_schema(_run_cli(tmp_path, request))
    assert body["error"]["code"] == "REVISION_MISMATCH"


def test_duplicate_binding_and_duplicate_grammar_ref_fail_closed(specimen, tmp_path):
    duplicate_catalog = deepcopy(specimen["catalog"])
    duplicate_catalog["bindings"].append(deepcopy(duplicate_catalog["bindings"][0]))
    digest = _put(specimen["governance"], "bindings.yaml", duplicate_catalog)
    g3 = _commit(specimen["governance"], "G3: duplicate a binding")
    request = deepcopy(specimen["request"])
    request["governance"]["revision"] = g3
    request["governance"]["bindings"]["digest"] = digest
    with pytest.raises(SemanticCompilerError) as caught:
        synthesize_candidate(request)
    assert caught.value.code == "AMBIGUOUS_SEMANTICS"
    body = _assert_no_schema(_run_cli(tmp_path, request, "duplicate-binding.yaml"))
    assert body["error"]["code"] == "AMBIGUOUS_SEMANTICS"

    request = deepcopy(specimen["request"])
    request["governance"]["grammars"].append(
        deepcopy(request["governance"]["grammars"][0])
    )
    with pytest.raises(SemanticCompilerError) as caught:
        synthesize_candidate(request)
    assert caught.value.code == "AMBIGUOUS_SEMANTICS"
    body = _assert_no_schema(_run_cli(tmp_path, request, "duplicate-ref.yaml"))
    assert body["error"]["code"] == "AMBIGUOUS_SEMANTICS"


def test_dirty_checkout_mutation_cannot_change_pinned_git_objects(specimen, tmp_path):
    request = specimen["request"]
    before = _run_cli(tmp_path, request, "before.yaml")
    assert before.returncode == 0, (before.stdout, before.stderr)
    for root, paths in (
        (specimen["authority"], ["semantics/alpha.yaml", "semantics/profiles.yaml"]),
        (
            specimen["governance"],
            ["grammars/alpha.yaml", "bindings.yaml", "dialect.yaml"],
        ),
    ):
        for path in paths:
            (root / path).write_text(
                "dirty: definitely not a committed input\n", encoding="utf-8"
            )
    after = _run_cli(tmp_path, request, "after.yaml")
    assert after.returncode == 0, (after.stdout, after.stderr)
    assert before.stdout == after.stdout
    assert _git(specimen["authority"], "rev-parse", "HEAD") == specimen["s0"]
    assert _git(specimen["governance"], "rev-parse", "HEAD") == specimen["g2"]


@pytest.mark.parametrize(
    "suffix,text",
    [
        ("yaml", "mode: candidate\nmode: candidate\n"),
        ("json", '{"mode":"candidate","mode":"candidate"}\n'),
        ("yaml", "mode: candidate\ngovernance:\n  root: a\n  root: b\n"),
        ("json", '{"mode":"candidate","governance":{"root":"a","root":"b"}}\n'),
    ],
)
def test_cli_strictly_rejects_duplicate_json_and_yaml_keys(tmp_path, suffix, text):
    path = tmp_path / f"duplicate.{suffix}"
    path.write_text(text, encoding="utf-8")
    result = _run_path(path)
    body = _assert_no_schema(result)
    assert result.returncode == 2 and body["status"] == "failed"
    assert body["error"]["code"] == "INVALID_REQUEST"
    assert "duplicate" in body["error"]["message"].lower()


def test_real_candidate_check_cli_detects_schema_and_provenance_tampering(
    specimen, tmp_path
):
    generated = _run_cli(tmp_path, specimen["request"])
    assert generated.returncode == 0, generated.stderr
    result = json.loads(generated.stdout)
    candidate_path = tmp_path / "candidate.json"
    env = os.environ.copy()
    env["PYTHONPATH"] = (
        str(PROJECT_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    def check(value):
        candidate_path.write_bytes(_json_bytes(value, newline=True))
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "l9_semantic_compiler",
                "schema-candidate-check",
                str(candidate_path),
            ],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    good = check(result)
    assert good.returncode == 0, good.stderr
    good_report = json.loads(good.stdout)
    assert good_report["status"] == "candidate_digests_consistent"
    assert good_report["authenticity"] == "not_established"
    assert good_report["admission"] == "not_granted"

    changed_schema = deepcopy(result)
    changed_schema["projection_schema"]["source_shapes"][0]["descriptor"]["fields"][
        "schema"
    ]["const"] = "tampered"
    bad_schema = check(changed_schema)
    assert bad_schema.returncode == 2
    assert json.loads(bad_schema.stdout)["error"]["code"] == "REVISION_MISMATCH"

    changed_provenance = deepcopy(result)
    changed_provenance["provenance"]["compiler"]["repository"] = "tampered/example"
    bad_provenance = check(changed_provenance)
    assert bad_provenance.returncode == 2
    assert json.loads(bad_provenance.stdout)["error"]["code"] == "REVISION_MISMATCH"
