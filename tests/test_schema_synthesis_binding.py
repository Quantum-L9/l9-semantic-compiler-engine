"""Synthetic, non-admitted candidate binding tests; no real governance is claimed."""

import copy
import hashlib

import pytest
import yaml
from test_projection import Authority, _git

from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidRequest,
    InvalidSpec,
    RevisionMismatch,
    SemanticCompilerError,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from l9_semantic_compiler.passes import schema_synthesis_binding as binding
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
    candidate_bytes,
    synthesize_candidate,
)
from l9_semantic_compiler.passes.schema_synthesis_binding import (
    _unshare_source,
    resolve_candidate_inputs,
)

PROJECTION = "fixture.projection/one@1"
COMPOSITION = "fixture.composition/one@1"
OWNER = "fixture/governance"
SELECTOR_MODEL_REF = "l9.selector-model/global@1"
SELECTOR_FINGERPRINT = (
    "sha256:2c2e221c3e5455f3359723d0e1b4da2cdbd02542782b7cd4bb22bfb7cd5aad56"
)
OPERATORS = [
    "type",
    "fields",
    "items",
    "required",
    "const",
    "enum",
    "min_items",
    "additional_properties",
]


def blob_digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def write_yaml(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def base(ref, kind):
    return {
        "artifact_id": ref,
        "owner": OWNER,
        "approval_status": "candidate",
        "document_kind": kind,
    }


class Fixture:
    def __init__(self, tmp_path, *, shared_source=False):
        self.authority = Authority(tmp_path / "authority")
        if shared_source:
            source_path = self.authority.root / "semantics/lifecycle.yaml"
            source_doc = yaml.safe_load(source_path.read_text())
            shared = {"values": ["fixture"]}
            source_doc["shared_a"] = shared
            source_doc["shared_b"] = shared
            write_yaml(source_path, source_doc)
            assert "&id" in source_path.read_text()
        projection = {
            "id": PROJECTION,
            "class": "consumer",
            "consumer": "synthetic",
            "purpose": "fixture only",
            # Deliberately not alphabetical.
            "sources": {
                "lifecycle": {"selectors": ["$.artifact_id"]},
                "invariants": {"selectors": ["$.artifact_id"]},
            },
            "output": {"schema": "fixture.projection/v1"},
        }
        composition = {
            "id": COMPOSITION,
            "purpose": "fixture only",
            "accepts": ["projection_artifact"],
            "composes": {"projection_profile": PROJECTION},
            "merge_strategy": {
                "placement": "source_class_namespace",
                "source_coverage": "exact",
                "duplicate_source": "conflict",
                "semantic_identity_collision": "require_equivalence",
            },
            "conflict_result": "invalid",
            "output": {"schema": "fixture.composition/v1"},
        }
        projection_path = self.authority.root / "semantics/projection_profiles.yaml"
        catalog = yaml.safe_load(projection_path.read_text())
        catalog["projection_profiles"].append(projection)
        write_yaml(projection_path, catalog)
        composition_path = self.authority.root / "semantics/composition_profiles.yaml"
        catalog = yaml.safe_load(composition_path.read_text())
        catalog["profiles"].append(composition)
        write_yaml(composition_path, catalog)
        self.authority.commit("synthetic profiles")
        authority = self.authority.open()
        profile = authority.resolve_profile(PROJECTION)
        sources = []
        for cls in projection["sources"]:
            resolved = authority.resolve_source(profile.catalog, cls)
            sources.append(
                {
                    "source_class": cls,
                    "ref": resolved.ref,
                    "path": resolved.document.path,
                    "revision": authority.revision,
                    "digest": resolved.document.digest,
                }
            )

        self.gov = tmp_path / "governance"
        self.gov.mkdir()
        _git(self.gov, "init", "-q")
        self.grammar_docs = []
        for source in sources:
            cls = source["source_class"]
            source_facts = {
                "source_class": cls,
                "source_ref": source["ref"],
                "source_path": source["path"],
                "source_revision": source["revision"],
                "source_digest": source["digest"],
            }
            doc = {
                **base(f"fixture.grammar/{cls}@1", "source_field_grammar_candidate"),
                **source_facts,
                "applies_to_selectors": ["$.artifact_id", "$.canonical"],
                "grammar": {
                    "type": "object",
                    "fields": {"artifact_id": {"type": "string"}},
                    "additional_properties": True,
                },
            }
            path = f"grammars/{cls}.yaml"
            write_yaml(self.gov / path, doc)
            self.grammar_docs.append((path, doc, source_facts))
        _git(self.gov, "add", "-A")
        _git(self.gov, "commit", "-qm", "independent grammar revision")
        grammar_revision = _git(self.gov, "rev-parse", "HEAD")
        grammars = []
        bindings = []
        for path, doc, facts in self.grammar_docs:
            grammar_pin = {
                "ref": doc["artifact_id"],
                "path": path,
                "revision": grammar_revision,
                "owner": OWNER,
                "digest": blob_digest((self.gov / path).read_bytes()),
            }
            grammars.append(grammar_pin)
            bindings.append(
                {
                    **facts,
                    **{f"grammar_{k}": v for k, v in grammar_pin.items()},
                    "applies_to_selectors": ["$.artifact_id", "$.canonical"],
                    "approval_status": "candidate",
                }
            )
        operation = {
            **base(
                "fixture.operation/synthesis@1", "schema_synthesis_operation_candidate"
            ),
            "dialect_ref": "l9.schema-dialect/candidate-v2@1",
        }
        dialect = {
            **base(
                "l9.schema-dialect/candidate-v2@1", "schema_synthesis_dialect_candidate"
            ),
            "protocol": "source-dispatched-candidate/v2",
            "supported_operators": OPERATORS,
        }
        binding_doc = {
            **base(
                "fixture.bindings/sources@1", "source_field_grammar_bindings_candidate"
            ),
            "bindings": bindings,
        }
        self.docs = {
            "operation": operation,
            "dialect": dialect,
            "bindings": binding_doc,
        }
        for name, doc in self.docs.items():
            write_yaml(self.gov / f"{name}.yaml", doc)
        _git(self.gov, "add", "-A")
        _git(self.gov, "commit", "-qm", "candidate governance")
        governance_revision = _git(self.gov, "rev-parse", "HEAD")
        gov = {
            "root": str(self.gov),
            "repository": OWNER,
            "revision": governance_revision,
            "grammars": grammars,
        }
        for name, doc in self.docs.items():
            path = f"{name}.yaml"
            gov[name] = {
                "ref": doc["artifact_id"],
                "path": path,
                "owner": OWNER,
                "digest": blob_digest((self.gov / path).read_bytes()),
            }
        self.request = {
            "mode": "candidate",
            "authority": self.authority.spec(),
            "projection_profile": {"ref": PROJECTION, "digest": profile.digest},
            "composition_profile": {
                "ref": COMPOSITION,
                "digest": authority.resolve_profile(COMPOSITION).digest,
            },
            "selector_model": authority.compiler_catalog(
                SELECTOR_MODEL_REF
            ).coordinate(),
            "source_order": list(projection["sources"]),
            "sources": sources,
            "governance": gov,
            "compiler": {
                "repository": "fixture/compiler",
                "revision": "a" * 40,
                "executable_digest": "sha256:" + "b" * 64,
            },
        }

    def update_doc(self, name, mutate):
        doc = copy.deepcopy(self.docs[name])
        mutate(doc)
        write_yaml(self.gov / f"{name}.yaml", doc)
        self.commit_governance(name)

    def raw_governance(self, name, data):
        (self.gov / f"{name}.yaml").write_text(data, encoding="utf-8")
        self.commit_governance(name)

    def commit_governance(self, name):
        _git(self.gov, "add", "-A")
        _git(self.gov, "commit", "-qm", "mutate governance")
        self.request["governance"]["revision"] = _git(self.gov, "rev-parse", "HEAD")
        self.request["governance"][name]["digest"] = blob_digest(
            (self.gov / f"{name}.yaml").read_bytes()
        )


@pytest.fixture
def fixture(tmp_path):
    return Fixture(tmp_path)


def test_exact_pins_order_and_assertion_labels(fixture):
    request = fixture.request
    resolved = resolve_candidate_inputs(request)
    assert resolved["canonical"] is False
    assert resolved["admission"] == "not_granted"
    assert resolved["authority"]["repository_identity_basis"] == "caller_asserted"
    assert resolved["governance"]["repository_identity_basis"] == "caller_asserted"
    assert resolved["authority"]["parser_scope"] == (
        "candidate_strict_preflight_legacy_parser_equivalence_bounded_aliases"
    )
    assert resolved["governance"]["parser_scope"] == (
        "candidate_preflight_strict_governance_parser_no_aliases"
    )
    assert (
        resolved["compiler"]["verification_basis"]
        == "caller_asserted_not_independently_verified"
    )
    assert request["selector_model"]["digest"] == SELECTOR_FINGERPRINT
    assert resolved["selector_model"] == {
        **request["selector_model"],
        "revision": request["authority"]["revision"],
        "digest_basis": "raw_git_blob_bytes",
        "fingerprint_basis": "raw_git_blob_bytes_implementation_compatibility_only",
    }
    assert (
        resolved["source_order"]
        == request["source_order"]
        == [
            "lifecycle",
            "invariants",
        ]
    )
    assert [x["source_class"] for x in resolved["sources"]] == [
        "lifecycle",
        "invariants",
    ]
    assert all(
        x["selectors"] == x["applicability"] == ["$.artifact_id"]
        for x in resolved["sources"]
    )
    assert all(
        x["grammar_coordinate"]["revision"] != request["governance"]["revision"]
        for x in resolved["sources"]
    )
    assert all(
        x["grammar_coordinate"]["owner_identity_basis"].startswith("caller_asserted")
        for x in resolved["sources"]
    )
    assert resolved == resolve_candidate_inputs(copy.deepcopy(request))


def test_dirty_and_advanced_checkouts_cannot_change_pinned_bytes(fixture):
    before = resolve_candidate_inputs(fixture.request)
    (fixture.authority.root / "semantics/lifecycle.yaml").write_text("invalid: [\n")
    (fixture.authority.root / "semantics/selector_model.yaml").write_text(
        "invalid: [\n"
    )
    (fixture.gov / "operation.yaml").write_text("invalid: [\n")
    (fixture.gov / "grammars/lifecycle.yaml").write_text("invalid: [\n")
    assert resolve_candidate_inputs(fixture.request) == before


def test_resolved_inputs_interoperate_with_candidate_constructor(fixture):
    first = synthesize_candidate(fixture.request)
    second = synthesize_candidate(fixture.request)
    assert candidate_bytes(first) == candidate_bytes(second)
    assert first["canonical"] is False
    assert first["admission"] == "not_granted"
    assert first["composition_schema"]["required_namespaces"] == [
        "lifecycle",
        "invariants",
    ]


@pytest.mark.parametrize("profile_name", ["projection", "composition"])
def test_absent_or_mismatched_profile_schema_cannot_produce_candidate(
    fixture, profile_name
):
    from l9_semantic_compiler.engine.canonical import digest

    resolved = resolve_candidate_inputs(fixture.request)
    missing = copy.deepcopy(resolved)
    del missing[profile_name]["record"]["output"]["schema"]
    # Even when the profile digest is updated, no schema name may be inferred.
    missing[profile_name]["digest"] = digest(missing[profile_name]["record"])
    with pytest.raises(UnknownSemanticOperator):
        _synthesize_candidate_pair(missing)

    mismatch = copy.deepcopy(resolved)
    mismatch[profile_name]["record"]["output"]["schema"] = "fixture.changed/v1"
    # A changed schema name cannot be accepted under the earlier profile pin.
    with pytest.raises(RevisionMismatch):
        _synthesize_candidate_pair(mismatch)


@pytest.mark.parametrize("key", ["selector_model", "source_order"])
def test_independent_selector_model_and_order_pins_are_required(fixture, key):
    del fixture.request[key]
    with pytest.raises(InvalidRequest):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize(
    "field,value",
    [
        ("ref", "l9.selector-model/other@1"),
        ("path", "semantics/other.yaml"),
        ("digest", "sha256:" + "f" * 64),
    ],
)
def test_selector_model_coordinate_mismatch_fails(fixture, field, value):
    fixture.request["selector_model"][field] = value
    with pytest.raises(RevisionMismatch) as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["context"] == "selector_model." + field


def test_selector_model_rule_drift_is_unknown_even_with_updated_digest(fixture):
    # Keep the model identity and selector language/version, but alter a rule.
    fixture.authority.edit(
        "selector_model.yaml",
        lambda doc: doc["rules"].update(
            missing_required_selector_result_is_invalid=False
        ),
    )
    fixture.request["authority"]["revision"] = fixture.authority.revision
    model = fixture.authority.open().compiler_catalog(SELECTOR_MODEL_REF)
    assert model.document["selector_language"] == {"name": "l9.selector", "version": 1}
    assert model.digest != SELECTOR_FINGERPRINT

    # A caller retaining the original expected digest gets a pin mismatch.
    with pytest.raises(RevisionMismatch) as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["context"] == "selector_model.digest"

    # Updating the caller's pin cannot cause modified rules to be interpreted
    # as supported merely because the model name and language version match.
    fixture.request["selector_model"]["digest"] = model.digest
    with pytest.raises(UnknownSemanticOperator) as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["context"] == "selector_model.digest"
    assert caught.value.diagnostics["observed_digest"] == model.digest


def test_model_blob_must_be_registered_not_merely_present(fixture):
    fixture.authority.edit(
        "generic_compiler_manifest.yaml",
        lambda doc: doc["requires"]["compiler_catalogs"].remove("selector_model.yaml"),
    )
    fixture.request["authority"]["revision"] = fixture.authority.revision
    assert (fixture.authority.root / "semantics/selector_model.yaml").exists()
    with pytest.raises(UnresolvedReference):
        resolve_candidate_inputs(fixture.request)


def test_order_pin_rejects_reordered_profile_even_when_profile_digest_is_unchanged(
    fixture,
):
    expected_digest = fixture.request["projection_profile"]["digest"]

    def reorder(document):
        profile = next(
            p for p in document["projection_profiles"] if p["id"] == PROJECTION
        )
        profile["sources"] = dict(reversed(list(profile["sources"].items())))

    fixture.authority.edit("projection_profiles.yaml", reorder)
    fixture.request["authority"]["revision"] = fixture.authority.revision
    reordered = fixture.authority.open().resolve_profile(PROJECTION)
    assert reordered.digest == expected_digest  # canonical digest sorts mapping keys
    assert list(reordered.record["sources"]) == ["invariants", "lifecycle"]
    with pytest.raises(RevisionMismatch) as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["context"] == "source_order"
    assert caught.value.diagnostics["expected"] == ["lifecycle", "invariants"]
    assert caught.value.diagnostics["observed"] == ["invariants", "lifecycle"]


def test_source_pins_may_be_supplied_in_any_order_but_order_pin_must_match(fixture):
    fixture.request["sources"].reverse()
    assert resolve_candidate_inputs(fixture.request)["source_order"] == [
        "lifecycle",
        "invariants",
    ]
    fixture.request["source_order"].reverse()
    with pytest.raises(RevisionMismatch) as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["context"] == "source_order"


@pytest.mark.parametrize("order", [[], "lifecycle", ["lifecycle", "lifecycle"], [1]])
def test_malformed_or_duplicate_order_pin_rejected(fixture, order):
    fixture.request["source_order"] = order
    with pytest.raises((InvalidRequest, AmbiguousSemantics)):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize("field", ["source_class", "ref", "path", "revision", "digest"])
def test_source_coordinate_mismatch_fails(fixture, field):
    replacement = {
        "source_class": "unknown",
        "ref": "other/ref@1",
        "path": "semantics/other.yaml",
        "revision": "f" * 40,
        "digest": "sha256:" + "f" * 64,
    }[field]
    fixture.request["sources"][0][field] = replacement
    with pytest.raises(SemanticCompilerError):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize("name", ["projection_profile", "composition_profile"])
def test_profile_digest_mismatch_fails(fixture, name):
    fixture.request[name]["digest"] = "sha256:" + "f" * 64
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize("name", ["operation", "dialect", "bindings"])
def test_governance_digest_mismatch_fails(fixture, name):
    fixture.request["governance"][name]["digest"] = "sha256:" + "f" * 64
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


def test_grammar_digest_mismatch_fails(fixture):
    fixture.request["governance"]["grammars"][0]["digest"] = "sha256:" + "f" * 64
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


def test_grammar_revision_must_match_binding_even_when_blob_is_unchanged(fixture):
    # The grammar blob exists in both commits, but the binding explicitly names
    # the independently pinned earlier commit, not the later catalog commit.
    fixture.request["governance"]["grammars"][0]["revision"] = fixture.request[
        "governance"
    ]["revision"]
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize(
    "name,field,value",
    [
        ("operation", "owner", "fixture/impostor"),
        ("operation", "artifact_id", "fixture.operation/other@1"),
        ("operation", "document_kind", "schema_synthesis_dialect_candidate"),
        ("operation", "dialect_ref", "fixture.dialect/other@1"),
        ("dialect", "approval_status", "approved"),
        ("bindings", "approval_status", "approved"),
    ],
)
def test_candidate_document_identity_must_match_independent_pin(
    fixture, name, field, value
):
    fixture.update_doc(name, lambda doc: doc.update({field: value}))
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize("field", ["ref", "path", "owner"])
def test_grammar_coordinate_independently_matched(fixture, field):
    fixture.request["governance"]["grammars"][0][field] = {
        "ref": "fixture.grammar/other@1",
        "path": "other.yaml",
        "owner": "other",
    }[field]
    with pytest.raises(SemanticCompilerError):
        resolve_candidate_inputs(fixture.request)


def test_absent_grammar_is_unknown(fixture):
    fixture.request["governance"]["grammars"] = []
    with pytest.raises(UnknownSemanticOperator):
        resolve_candidate_inputs(fixture.request)


def test_absent_operation_is_unresolved(fixture):
    fixture.request["governance"]["operation"]["path"] = "absent.yaml"
    with pytest.raises(UnresolvedReference):
        resolve_candidate_inputs(fixture.request)


def test_ambiguous_source_bindings_fail(fixture):
    fixture.update_doc(
        "bindings",
        lambda doc: doc["bindings"].append(copy.deepcopy(doc["bindings"][0])),
    )
    with pytest.raises(AmbiguousSemantics):
        resolve_candidate_inputs(fixture.request)


def test_missing_binding_or_selector_is_unknown(fixture):
    fixture.update_doc("bindings", lambda doc: doc["bindings"].pop(0))
    with pytest.raises(UnknownSemanticOperator):
        resolve_candidate_inputs(fixture.request)


def test_selected_selector_must_be_explicitly_applicable(fixture):
    fixture.update_doc(
        "bindings",
        lambda doc: doc["bindings"][0].update(applies_to_selectors=["$.canonical"]),
    )
    with pytest.raises(UnknownSemanticOperator):
        resolve_candidate_inputs(fixture.request)


def test_extra_unselected_applicability_is_not_interpreted(fixture):
    fixture.update_doc(
        "bindings",
        lambda doc: doc["bindings"][0]["applies_to_selectors"].append("$..future"),
    )
    result = resolve_candidate_inputs(fixture.request)
    assert result["sources"][0]["applicability"] == ["$.artifact_id"]


def test_descriptor_must_really_cover_selected_source(fixture):
    path, doc, _ = fixture.grammar_docs[0]
    doc["grammar"]["fields"].clear()
    write_yaml(fixture.gov / path, doc)
    _git(fixture.gov, "add", "-A")
    _git(fixture.gov, "commit", "-qm", "grammar without selected field")
    revision = _git(fixture.gov, "rev-parse", "HEAD")
    digest = blob_digest((fixture.gov / path).read_bytes())
    pin = fixture.request["governance"]["grammars"][0]
    pin.update(revision=revision, digest=digest)

    def update(binding_doc):
        binding_doc["bindings"][0].update(
            grammar_revision=revision, grammar_digest=digest
        )

    fixture.update_doc("bindings", update)
    with pytest.raises(UnknownSemanticOperator):
        resolve_candidate_inputs(fixture.request)


def test_no_governance_self_approval(fixture):
    fixture.update_doc("operation", lambda doc: doc.update(approval_status="approved"))
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize(
    "field,value", [("protocol", "v1"), ("supported_operators", ["type", "not"])]
)
def test_unknown_dialect_fails_closed(fixture, field, value):
    fixture.update_doc("dialect", lambda doc: doc.update({field: value}))
    with pytest.raises(UnknownSemanticOperator):
        resolve_candidate_inputs(fixture.request)


def test_dialect_must_explicitly_support_additional_properties(fixture):
    fixture.update_doc(
        "dialect",
        lambda doc: doc["supported_operators"].remove("additional_properties"),
    )
    with pytest.raises(UnknownSemanticOperator):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize(
    "raw,expected",
    [
        (
            "artifact_id: fixture.operation/synthesis@1\nartifact_id: fixture.operation/synthesis@1\n",
            InvalidSpec,
        ),
        ("artifact_id: fixture.operation/synthesis@1\n1: numeric-key\n", InvalidSpec),
        ("defaults: &defaults {a: b}\nmerged: {<<: *defaults}\n", InvalidSpec),
        (
            "artifact_id: fixture.operation/synthesis@1\na: .nan\n",
            UnknownSemanticOperator,
        ),
        (
            "artifact_id: fixture.operation/synthesis@1\na: 2020-01-01\n",
            UnknownSemanticOperator,
        ),
        (
            "artifact_id: fixture.operation/synthesis@1\nnested: {a: b, a: c}\n",
            InvalidSpec,
        ),
        ("defaults: &defaults {a: b}\ncopy: *defaults\n", UnknownSemanticOperator),
    ],
)
def test_candidate_yaml_rejects_duplicate_keys_aliases_or_non_json(
    fixture, raw, expected
):
    fixture.raw_governance("operation", raw)
    with pytest.raises(expected) as caught:
        resolve_candidate_inputs(fixture.request)
    assert type(caught.value) is expected


def test_candidate_json_duplicate_keys_rejected(fixture):
    path = fixture.gov / "operation.json"
    path.write_text('{"artifact_id":"a","artifact_id":"b"}')
    _git(fixture.gov, "add", "-A")
    _git(fixture.gov, "commit", "-qm", "ambiguous json")
    fixture.request["governance"]["revision"] = _git(fixture.gov, "rev-parse", "HEAD")
    fixture.request["governance"]["operation"].update(
        path="operation.json", digest=blob_digest(path.read_bytes())
    )
    with pytest.raises(InvalidSpec, match="duplicate") as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["path"] == "operation.json"


@pytest.mark.parametrize(
    "path",
    [
        "../operation.yaml",
        "/absolute",
        "./operation.yaml",
        "a//b.yaml",
        "a\\b.yaml",
        "a:evil.yaml",
    ],
)
def test_unsafe_paths_rejected(fixture, path):
    fixture.request["governance"]["operation"]["path"] = path
    with pytest.raises(InvalidRequest):
        resolve_candidate_inputs(fixture.request)


@pytest.mark.parametrize("revision", ["HEAD", "A" * 40, "a" * 39, "a" * 41])
def test_claimed_compiler_revision_format(fixture, revision):
    fixture.request["compiler"]["revision"] = revision
    with pytest.raises(InvalidRequest):
        resolve_candidate_inputs(fixture.request)


def test_duplicate_and_extra_pins_rejected(fixture):
    fixture.request["sources"].append(copy.deepcopy(fixture.request["sources"][0]))
    with pytest.raises(AmbiguousSemantics):
        resolve_candidate_inputs(fixture.request)


def test_actual_authority_revision_staleness(fixture):
    fixture.authority.edit(
        "lifecycle.yaml", lambda doc: doc.update(extra="later revision")
    )
    fixture.request["authority"]["revision"] = fixture.authority.revision
    with pytest.raises(RevisionMismatch):
        resolve_candidate_inputs(fixture.request)


def test_git_source_aliases_are_unshared_without_changing_values_or_raw_digest(
    tmp_path,
):
    fixture = Fixture(tmp_path, shared_source=True)
    source = resolve_candidate_inputs(fixture.request)["sources"][0]
    document = source["document"]
    assert document["shared_a"] == document["shared_b"] == {"values": ["fixture"]}
    assert document["shared_a"] is not document["shared_b"]
    assert document["shared_a"]["values"] is not document["shared_b"]["values"]
    assert source["source_digest"] == fixture.request["sources"][0]["digest"]
    assert source["document_normalization_basis"] == (
        "bounded_alias_unsharing_preserving_json_values"
    )


def test_unshare_preserves_values_and_order_and_rejects_bombs():
    child = {"k": ["same"]}
    source = {"first": child, "second": child}
    result = _unshare_source(source)
    assert result == source and list(result) == ["first", "second"]
    assert result["first"] is not result["second"]
    assert result["first"]["k"] is not result["second"]["k"]
    cyclic = []
    cyclic.append(cyclic)
    with pytest.raises(UnknownSemanticOperator):
        _unshare_source(cyclic)
    amplified = [1]
    for _ in range(18):
        amplified = [amplified, amplified]
    with pytest.raises(UnknownSemanticOperator):
        _unshare_source(amplified)
    too_deep = 0
    for _ in range(130):
        too_deep = [too_deep]
    with pytest.raises(UnknownSemanticOperator):
        _unshare_source(too_deep)


def test_cyclic_committed_source_fails_typed(fixture):
    path = fixture.authority.root / "semantics/lifecycle.yaml"
    with path.open("a") as handle:
        handle.write("\nalias_loop: &a [*a]\n")
    fixture.authority.commit("cyclic YAML")
    authority = fixture.authority.open()
    # The shared loader refuses it first, so no caller of the canonical authority gets the document.
    with pytest.raises(InvalidSpec, match="aliases make it contain itself") as refused:
        authority.resolve_source(
            authority.resolve_profile(PROJECTION).catalog, "lifecycle"
        )
    assert refused.value.diagnostics["path"] == "semantics/lifecycle.yaml"
    # The candidate route reads the bytes itself, and its own preflight refuses them.
    fixture.request["authority"]["revision"] = authority.revision
    fixture.request["sources"][0].update(
        revision=authority.revision, digest=blob_digest(path.read_bytes())
    )
    with pytest.raises(InvalidSpec, match="recursive alias") as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics["path"] == "semantics/lifecycle.yaml"


def test_nonmapping_source_authority_is_translated_to_typed_unknown(fixture):
    fixture.authority.edit(
        "lifecycle.yaml", lambda document: document.update(authority=["not-a-mapping"])
    )
    fixture.request["authority"]["revision"] = fixture.authority.revision
    for source in fixture.request["sources"]:
        source["revision"] = fixture.authority.revision
    fixture.request["sources"][0]["digest"] = blob_digest(
        (fixture.authority.root / "semantics/lifecycle.yaml").read_bytes()
    )

    with pytest.raises(UnknownSemanticOperator, match="safely resolved") as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics == {"reason": "invalid_or_unsupported_input"}


def test_malformed_successor_predecessor_source_is_translated_to_typed_unknown(fixture):
    predecessor_ref = "fixture.projection/predecessor@1"

    def add_malformed_predecessor(document):
        successor = next(
            profile
            for profile in document["projection_profiles"]
            if profile["id"] == PROJECTION
        )
        predecessor = copy.deepcopy(successor)
        predecessor["id"] = predecessor_ref
        predecessor["sources"]["lifecycle"] = "not-a-mapping"
        successor["successor_of"] = predecessor_ref
        document["projection_profiles"].append(predecessor)

    fixture.authority.edit("projection_profiles.yaml", add_malformed_predecessor)
    fixture.request["authority"]["revision"] = fixture.authority.revision
    fixture.request["projection_profile"]["digest"] = (
        fixture.authority.open().resolve_profile(PROJECTION).digest
    )
    for source in fixture.request["sources"]:
        source["revision"] = fixture.authority.revision

    with pytest.raises(UnknownSemanticOperator, match="safely resolved") as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics == {"reason": "invalid_or_unsupported_input"}


@pytest.mark.parametrize(
    "error_type", [InvalidSpec, UnknownSemanticOperator, RevisionMismatch]
)
def test_existing_typed_errors_are_not_retranslated(fixture, monkeypatch, error_type):
    original = error_type("already typed", diagnostics={"fixture": "preserved"})

    def fail_with_original(_request):
        raise original

    monkeypatch.setattr(binding, "_resolve_candidate_inputs", fail_with_original)
    with pytest.raises(error_type) as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value is original
    assert caught.value.diagnostics == {"fixture": "preserved"}


@pytest.mark.parametrize("context", ["sources", "source_order", "governance.grammars"])
@pytest.mark.parametrize("count", [64, 65])
def test_candidate_source_count_bound_before_authority_io(
    fixture, monkeypatch, context, count
):
    if context == "source_order":
        fixture.request[context] = [f"class-{index}" for index in range(count)]
    elif context == "sources":
        seed = fixture.request["sources"][0]
        fixture.request[context] = [
            {
                **seed,
                "source_class": f"class-{index}",
                "ref": f"fixture.source/class-{index}@1",
                "path": f"semantics/class-{index}.yaml",
                "digest": f"sha256:{index:064x}",
            }
            for index in range(count)
        ]
    else:
        seed = fixture.request["governance"]["grammars"][0]
        fixture.request["governance"]["grammars"] = [
            {
                **seed,
                "ref": f"fixture.grammar/class-{index}@1",
                "path": f"grammars/class-{index}.yaml",
                "digest": f"sha256:{index:064x}",
            }
            for index in range(count)
        ]
    sentinel = InvalidSpec("authority initialization reached")

    def reached_authority(*args, **kwargs):
        raise sentinel

    monkeypatch.setattr(binding, "CandidateCanonicalAuthority", reached_authority)
    if count == 64:
        with pytest.raises(InvalidSpec) as caught:
            resolve_candidate_inputs(fixture.request)
        assert caught.value is sentinel
    else:
        with pytest.raises(UnknownSemanticOperator, match="source count") as caught:
            resolve_candidate_inputs(fixture.request)
        assert caught.value.diagnostics == {
            "context": context,
            "count": 65,
            "limit": 64,
        }


def test_source_count_bound_applies_to_profile_even_with_small_request(fixture):
    def extend_profile(document):
        profile = next(
            item for item in document["projection_profiles"] if item["id"] == PROJECTION
        )
        for index in range(63):
            profile["sources"][f"extra-{index}"] = {"selectors": ["$.artifact_id"]}

    fixture.authority.edit("projection_profiles.yaml", extend_profile)
    fixture.request["authority"]["revision"] = fixture.authority.revision
    fixture.request["projection_profile"]["digest"] = (
        fixture.authority.open().resolve_profile(PROJECTION).digest
    )
    with pytest.raises(UnknownSemanticOperator, match="source count") as caught:
        resolve_candidate_inputs(fixture.request)
    assert caught.value.diagnostics == {
        "context": "profile.sources",
        "count": 65,
        "limit": 64,
    }
