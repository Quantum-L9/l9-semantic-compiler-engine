from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for

from ..engine.canonical import atomic_write_if_changed_text, digest
from ..engine.compiler import SemanticCompiler
from ..engine.loader import load_document
from ..passes.validate import validate_seed

_PRODUCT_TOPOLOGY_SCHEMA_REF = "l9.schema/product-topology@1"
_PRODUCT_TOPOLOGY_SCHEMA_BLOB = "4fd2856bdf84c10a55a4be7e8519848c22c2bdbf"
_PRODUCT_TOPOLOGY_SCHEMA_SEMANTIC_DIGEST = (
    "sha256:9ff0dd1d47cddfe850286fbd69fddbfc0e0377d51a01cb16e5efdd378fddb14e"
)

# Exact admitted Quantum-L9/.github catalog coordinates: lock key -> (artifact_id, git blob sha,
# semantic digest). Semantics are read from the pinned files only. The kind/archetype catalogs are
# byte-identical at the lock baseline 31b4f4f699becb1437b4804c308650bbad60c00e and at the current
# canonical authority b0424175374a99f53a41716f7e079d6426967886, from which the AuthorityModel is admitted.
_PRODUCT_KIND_CATALOG = "product_kinds.yaml"
_AUTHORITY_MODEL_CATALOG = "authority_model.yaml"
_CANONICAL_CATALOG_PINS = {
    _PRODUCT_KIND_CATALOG: (
        "l9.product-kinds/global@1",
        "8e5aa829df8e00f89286d99ec8d9529e5da63805",
        "sha256:036cf17260fd7afe89d3a5ea77dbc97c2cf8b9e9307f0a638052031122bdf0ef",
    ),
    "node_archetypes.yaml": (
        "l9.node-archetypes/global@1",
        "c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571",
        "sha256:6aa95b453f67006ea9f6ad7b28e5df2967cb870f9a1ab5e2f599cfe868a433a5",
    ),
    "dependency_archetypes.yaml": (
        "l9.dependency-archetypes/global@1",
        "b0e4125d80c30dae38e0d6b8a36b2d394f6aa79a",
        "sha256:613da0e3c7ac65659a6e07483853519e7b63061fb990829663af974df15b6e31",
    ),
    _AUTHORITY_MODEL_CATALOG: (
        "l9.authority-model/global@1",
        "34b6767e5145203b67eefb92c869ad6a06021471",
        "sha256:1c5b075e91c910407ed88d2f4dd83a66b1cd8018e42a08b29ec4a95017c5bb1a",
    ),
}


def _git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


def _pinned_catalog(lock: dict, lock_root: Path, name: Any) -> dict | None:
    pin = _CANONICAL_CATALOG_PINS.get(name) if isinstance(name, str) else None
    if pin is None:
        return None
    artifact_id, blob_sha, semantic_digest = pin
    source = (lock.get("authority", {}).get("current_global_sources", {}) or {}).get(
        name, {}
    ) or {}
    path = source.get("path")
    if (
        source.get("blob_sha") != blob_sha
        or source.get("semantic_digest") != semantic_digest
    ):
        return None
    if not isinstance(path, str) or not path.strip():
        return None
    resolved_path = Path(path)
    if not resolved_path.is_absolute():
        resolved_path = lock_root / resolved_path
    try:
        raw = resolved_path.read_bytes()
        loaded = load_document(resolved_path)
    except Exception:
        return None
    document = loaded.document
    if _git_blob_sha(raw) != blob_sha or digest(document) != semantic_digest:
        return None
    if (
        not isinstance(document, dict)
        or document.get("artifact_id") != artifact_id
        or document.get("canonical") is not True
    ):
        return None
    return document


def _str_list(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and bool(item.strip()) for item in value
    )


def _resolve_product_kind(kind: Any, kinds_catalog: dict | None) -> dict | None:
    """Return the admitted ProductKind entry for an exact declared kind, never an inferred one."""
    if not isinstance(kind, str) or kinds_catalog is None:
        return None
    status = kinds_catalog.get("catalog_status") or {}
    if kind not in (status.get("admitted_kinds") or []) or kind in (
        status.get("unresolved_kinds") or []
    ):
        return None
    entry = (kinds_catalog.get("kinds") or {}).get(kind)
    if not isinstance(entry, dict):
        return None
    for field in (
        "consumption_model",
        "deployment_model",
        "archetype_catalog",
        "identity_contract_ref",
    ):
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            return None
    for field in ("requires", "required_patterns", "identity_dimensions"):
        if not _str_list(entry.get(field)):
            return None
    return entry


def _resolve_archetype(
    kind: str, kind_entry: dict | None, archetype_ref: Any, lock: dict, lock_root: Path
) -> tuple[dict, ...] | None:
    """Return the declared archetype plus its `extends` closure from the kind's own pinned catalog."""
    if kind_entry is None or not isinstance(archetype_ref, str):
        return None
    catalog_name = kind_entry.get("archetype_catalog")
    if catalog_name == _PRODUCT_KIND_CATALOG:
        return None
    catalog = _pinned_catalog(lock, lock_root, catalog_name)
    if (
        catalog is None
        or (catalog.get("global_rules") or {}).get(
            f"catalog_applies_only_to_product_kind_{kind}"
        )
        is not True
    ):
        return None
    entries: dict[str, dict] = {}
    for item in catalog.get("archetypes") or []:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or item["id"] in entries
        ):
            return None
        entries[item["id"]] = item
    closure: list[dict] = []
    done: set[str] = set()

    def visit(ref: str, path: tuple[str, ...]) -> bool:
        if ref in path:
            return False  # an `extends` cycle has no admitted fixed-point semantics
        if ref in done:
            return True
        entry = entries.get(ref)
        extends = entry.get("extends", []) if entry is not None else None
        if entry is None or not (extends == [] or _str_list(extends)):
            return False
        requires = entry.get("requires", {})
        if not isinstance(requires, dict):
            return False
        for field in ("architecture_patterns", "conformance_classes"):
            if field in requires and not _str_list(requires[field]):
                return False
        if not all(visit(parent, (*path, ref)) for parent in extends):
            return False
        done.add(ref)
        closure.append(entry)
        return True

    return tuple(closure) if visit(archetype_ref, ()) else None


def _archetype_requirements(closure: tuple[dict, ...] | None, field: str) -> set[str]:
    return {
        str(item)
        for entry in closure or ()
        for item in (entry.get("requires", {}) or {}).get(field, []) or []
    }


def _kind_identity_dimensions_resolved(kind_entry: dict | None, identity: dict) -> bool:
    """Topology dimension `<d>` binds the identity-model dimension `<d>_identity` named by the ProductKind."""
    if kind_entry is None:
        return False
    suffix, conditional_marker = "_identity", "_identity_when_"
    if not all(item.endswith(suffix) for item in kind_entry["identity_dimensions"]):
        return False
    required = {item[: -len(suffix)] for item in kind_entry["identity_dimensions"]}
    conditional = {
        item.split(conditional_marker, 1)[0]
        for item in kind_entry["requires"]
        if conditional_marker in item
    }
    declared = set((identity.get("dimensions") or {}).keys())
    return required <= declared <= required | conditional and kind_entry[
        "identity_contract_ref"
    ] in (identity.get("identity_contract_refs") or [])


def _authoritative_source_entries(repository: dict) -> list[Any] | None:
    """Every entry the RepositorySpec declares under source_surfaces.authoritative, in declaration order.

    An omitted surface declares nothing. A present surface that is not a mapping of named groups
    (an explicit null included), or a declared group that is not a list, is malformed and yields
    None: a source the target declared can never be silently skipped, an ambiguous declaration never
    becomes an empty one, and a malformed container never raises past the manifest gate.
    """
    if "source_surfaces" not in repository:
        return []
    surfaces = repository["source_surfaces"]
    if not isinstance(surfaces, dict):
        return None
    if "authoritative" not in surfaces:
        return []
    authoritative = surfaces["authoritative"]
    if not isinstance(authoritative, dict):
        return None
    entries: list[Any] = []
    for group in authoritative.values():
        if not isinstance(group, list):
            return None
        entries.extend(group)
    return entries


def _declared_contract_catalog_paths(repository: dict) -> list[Any] | None:
    """Paths declared with the compiler-core catalog role; None when the source surfaces are malformed."""
    entries = _authoritative_source_entries(repository)
    if entries is None:
        return None
    return [
        entry.get("path")
        for entry in entries
        if isinstance(entry, dict)
        and entry.get("semantic_role") == "compiler_core_contract_catalog"
    ]


def _explicit_ref(value: Any) -> bool:
    """A semantic coordinate is explicit only when it is a non-empty string other than the Unknown sentinel."""
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value.strip().casefold() != "unknown"
    )


def _authoritative_source_paths(repository: dict) -> list[Any] | None:
    """Every path the RepositorySpec declares as an authoritative source surface, in declaration order.

    None when the declaring structure is malformed; a non-mapping entry contributes None, which the
    path confinement rejects.
    """
    entries = _authoritative_source_entries(repository)
    if entries is None:
        return None
    return [entry.get("path") if isinstance(entry, dict) else None for entry in entries]


_DOCUMENT_SUFFIXES = frozenset({".json", ".yaml", ".yml"})


def _confined_source_files(declared: Any, repo_root: Path) -> list[Path] | None:
    """Resolve one declared source to exact files inside the repository root; None fails closed.

    A declared file is itself; a declared directory contributes only its direct regular files in a
    format the document loader handles. Nothing outside declared coordinates is ever read.
    """
    if (
        not isinstance(declared, str)
        or not declared.strip()
        or Path(declared).is_absolute()
    ):
        return None
    root = repo_root.resolve()
    resolved = (root / declared).resolve()
    if resolved != root and root not in resolved.parents:
        return None
    if resolved.is_file():
        return [resolved]
    if not resolved.is_dir():
        return None
    files = sorted(
        child
        for child in resolved.iterdir()
        if child.is_file() and child.suffix.lower() in _DOCUMENT_SUFFIXES
    )
    for child in files:
        if root not in child.resolve().parents:
            return None
    return files


def _document_contract_identities(document: Any) -> dict[str, str] | None:
    """Exact contract identities a document declares, mapped to a digest of the declaring content.

    Only two identity-declaring formats are recognized: the compiler-core contract catalog and a
    JSON Schema's own top-level ``$id``. Identities are never synthesized from names or paths.
    None means the document claims an identity but is malformed.
    """
    if not isinstance(document, dict):
        return {}
    if document.get("schema") == "l9.semantic-compiler-core-contracts/v2":
        items = document.get("contracts")
        if not isinstance(items, list) or not all(
            isinstance(item, dict) and _explicit_ref(item.get("id")) for item in items
        ):
            return None
        ids = [item["id"] for item in items]
        if len(ids) != len(set(ids)):
            return None
        return {item["id"]: digest(item) for item in items}
    if "$id" not in document:
        return {}
    identity = document.get("$id")
    if not _explicit_ref(identity) or (
        "$schema" in document and not isinstance(document["$schema"], str)
    ):
        return None
    # A declared dialect must be one the validator actually knows; an unknown $schema never falls back.
    validator = (
        validator_for(document, default=None)
        if "$schema" in document
        else validator_for(document)
    )
    if validator is None:
        return None
    try:
        validator.check_schema(document)
    except SchemaError:
        return None
    return {identity: digest(document)}


def _target_contract_index(repository: dict, repo_root: Path) -> dict[str, str] | None:
    """Exact contract identities owned by the target, each mapped to the digest of its declaring content.

    Identities come from the target's declared authoritative sources only. Fails closed (None) when
    the declaring structure is malformed, when a declared source is missing or escapes the repository
    root, when a source cannot be parsed, when a schema claiming an identity is malformed, or when
    two sources claim one identity with different content. Path order never decides precedence.
    The content digests make the resolved closure digest-bound: a material change to a target-owned
    contract under an unchanged identity changes the closure, so the ProductManifest cannot stay current.
    """
    declared_paths = _authoritative_source_paths(repository)
    if declared_paths is None:
        return None
    index: dict[str, str] = {}
    for declared in declared_paths:
        files = _confined_source_files(declared, repo_root)
        if files is None:
            return None
        for path in files:
            try:
                identities = _document_contract_identities(load_document(path).document)
            except Exception:
                return None
            if identities is None:
                return None
            for identity, content in identities.items():
                if index.setdefault(identity, content) != content:
                    return None
    return index


def _entry_groups(container: dict, groups: tuple[str, ...]) -> list[Any] | None:
    """Entries of the named groups in declaration order; None when a declared group is not a list."""
    entries: list[Any] = []
    for group in groups:
        value = container.get(group)
        if value is None:
            continue
        if not isinstance(value, list):
            return None
        entries.extend(value)
    return entries


def _declared_capability_refs(capabilities: dict) -> set[str]:
    """Capability identities the topology declares as provided, optional, or required."""
    refs: set[str] = set()
    for group in ("provides", "optional", "requires"):
        entries = _entry_groups(capabilities, (group,))
        for cap in entries or []:
            ref = cap.get("capability_ref") if isinstance(cap, dict) else cap
            if _explicit_ref(ref):
                refs.add(ref)
    return refs


def _ref_set(value: Any) -> set[str] | None:
    """A declared reference list as a set; None when it is not a list of explicit references."""
    if value is None:
        return set()
    if not isinstance(value, list) or not all(_explicit_ref(item) for item in value):
        return None
    return set(value)


def _contract_refs_resolved(refs: Any, target_contracts: set[str] | None) -> bool:
    return (
        target_contracts is not None
        and _str_list(refs)
        and bool(refs)
        and set(refs) <= target_contracts
    )


def _resolved_ports(
    ports: dict, capability_refs: set[str], target_contracts: set[str] | None
) -> tuple[bool, set[str]]:
    """Resolve every declared port binding; return (all resolved, identities of resolved ports).

    Port law: identity is explicit and semantic, contract refs are required and must resolve
    through the target's own authority, and a forbidden port never resolves as active.
    """
    forbidden = _ref_set(ports.get("forbidden"))
    if forbidden is None:
        return False, set()
    entries = _entry_groups(ports, ("inbound", "outbound", "extension"))
    if entries is None:
        return False, set()
    identities = [
        entry.get("port_ref") if isinstance(entry, dict) else None for entry in entries
    ]
    all_resolved = len(identities) == len(set(map(str, identities)))
    resolved: set[str] = set()
    for entry, identity in zip(entries, identities):
        ok = (
            isinstance(entry, dict)
            and _explicit_ref(identity)
            and identity not in forbidden
            and _contract_refs_resolved(entry.get("contract_refs"), target_contracts)
            and (
                "capability_ref" not in entry
                or (
                    _explicit_ref(entry["capability_ref"])
                    and entry["capability_ref"] in capability_refs
                )
            )
        )
        if ok:
            resolved.add(identity)
        all_resolved = all_resolved and ok
    return all_resolved, resolved


_ADAPTER_PORT_LINK_KEYS = ("port_ref", "realizes_port")
_ADAPTER_PROVIDER_KEYS = ("provider_ref", "provider")


def _allowed_provider_refs(providers: dict) -> set[str]:
    refs: set[str] = set()
    for entry in _entry_groups(providers, ("allowed",)) or []:
        ref = entry.get("provider") if isinstance(entry, dict) else entry
        if _explicit_ref(ref):
            refs.add(ref)
    return refs


def _adapters_resolved(
    adapters: dict,
    resolved_ports: set[str],
    capability_refs: set[str],
    target_contracts: set[str] | None,
    allowed_providers: set[str],
) -> bool:
    """Resolve every declared adapter through the semantic coordinates it actually declares.

    An adapter needs an explicit identity and must realize at least one resolved port, named by
    the port identity (never a port's display name). Every port, capability, contract, provider and
    transport coordinate it declares must resolve through its owner; a coordinate that cannot be
    resolved keeps the adapter unresolved. A provider never substitutes for a missing port,
    capability, or contract: ownership flows from semantics down. Other keys are descriptive and
    can never make an adapter resolve.
    """
    forbidden = _ref_set(adapters.get("forbidden"))
    if forbidden is None:
        return False
    entries = _entry_groups(
        adapters, ("inbound", "outbound", "provider", "integration")
    )
    if entries is None:
        return False
    identities = [
        entry.get("adapter_ref") if isinstance(entry, dict) else None
        for entry in entries
    ]
    if len(identities) != len(set(map(str, identities))):
        return False
    for entry, identity in zip(entries, identities):
        if (
            not isinstance(entry, dict)
            or not _explicit_ref(identity)
            or identity in forbidden
        ):
            return False
        port_links = [entry[key] for key in _ADAPTER_PORT_LINK_KEYS if key in entry]
        if not port_links or not all(
            _explicit_ref(link) and link in resolved_ports for link in port_links
        ):
            return False
        if "capability_ref" in entry and not (
            _explicit_ref(entry["capability_ref"])
            and entry["capability_ref"] in capability_refs
        ):
            return False
        if "contract_refs" in entry and not _contract_refs_resolved(
            entry["contract_refs"], target_contracts
        ):
            return False
        if any(
            not _explicit_ref(entry[key]) or entry[key] not in allowed_providers
            for key in _ADAPTER_PROVIDER_KEYS
            if key in entry
        ):
            return False
        # No transport/protocol binding authority is resolvable here: a declared transport stays unresolved.
        if "transport" in entry:
            return False
    return True


def _resolve_admission_authority(authority_ref: Any, model: dict | None) -> dict | None:
    """The one authority the admitted AuthorityModel declares under exactly this id.

    Authorities are never inferred from names or prose: the entry must carry the exact ``id``, declare
    the ``product_admission`` operation, and list its admissible ``subjects`` explicitly. Anything else,
    including an Unknown ref or an unpinned model, leaves the admission authority unresolved.
    """
    if not _explicit_ref(authority_ref) or model is None:
        return None
    matches = [
        entry
        for entry in model.values()
        if isinstance(entry, dict) and entry.get("id") == authority_ref
    ]
    if len(matches) != 1:
        return None
    entry = matches[0]
    subjects = entry.get("subjects")
    if entry.get("operation") != "product_admission" or not _str_list(subjects):
        return None
    return entry if subjects else None


def _portable_path(path: Any, root: Path) -> str:
    """Record a supplied path relative to its owning root so manifests do not depend on checkout location."""
    try:
        return Path(path).resolve().relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _symbolic_type_valid(value: Any, type_name: str) -> bool:
    scalar_strings = {
        "string",
        "semantic_ref",
        "semantic_ref_or_explicit_unknown",
        "semantic_ref_or_string",
        "semantic_ref_or_unknown",
        "product_kind_or_explicit_unknown",
        "identity_unknown_policy",
        "consumption_model",
        "deployment_model",
    }
    string_lists = {
        "semantic_ref_list",
        "string_list",
        "semantic_or_string_list",
        "semantic_ref_or_string_list",
    }
    mapping_lists = {
        "identity_binding_list",
        "capability_binding_list",
        "capability_requirement_list",
        "interface_entry_list",
        "port_binding_list",
        "adapter_requirement_list",
        "product_relationship_list",
        "binding_requirement_list",
        "provider_requirement_list",
        "receipt_requirement_list",
    }
    mixed_lists = {
        "semantic_ref_or_inline_constraint_list",
        "semantic_ref_or_inline_objective_list",
    }
    if type_name in scalar_strings:
        return isinstance(value, str) and bool(value.strip())
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "object" or type_name == "identity_dimension_declaration":
        return isinstance(value, dict)
    if type_name in {"semantic_ref_or_null", "authority_class_or_none"}:
        return value is None or (isinstance(value, str) and bool(value.strip()))
    if type_name in string_lists:
        return isinstance(value, list) and all(
            isinstance(item, str) and bool(item.strip()) for item in value
        )
    if type_name in mapping_lists:
        return isinstance(value, list) and all(isinstance(item, dict) for item in value)
    if type_name in mixed_lists:
        return isinstance(value, list) and all(
            (isinstance(item, str) and bool(item.strip())) or isinstance(item, dict)
            for item in value
        )
    if type_name == "unknown_list":
        return isinstance(value, list) and all(
            (isinstance(item, str) and bool(item.strip())) or isinstance(item, dict)
            for item in value
        )
    return False


def _validate_schema_node(value: Any, descriptor: Any) -> bool:
    if isinstance(descriptor, str):
        return _symbolic_type_valid(value, descriptor)
    if not isinstance(descriptor, dict):
        return False
    if "const" in descriptor and value != descriptor["const"]:
        return False
    declared_type = descriptor.get("type")
    if declared_type and not _symbolic_type_valid(value, str(declared_type)):
        return False
    if declared_type == "object":
        if not isinstance(value, dict):
            return False
        for required in descriptor.get("required", []) or []:
            if required not in value:
                return False
        fields = descriptor.get("fields")
        if fields is None:
            fields = descriptor.get("properties", {})
        fields = fields or {}
        if not isinstance(fields, dict):
            return False
        required_fields = set(descriptor.get("required", []) or [])
        for key, child in fields.items():
            if key in value:
                if value[key] is None and key not in required_fields:
                    continue
                if not _validate_schema_node(value[key], child):
                    return False
    return True


def _product_topology_schema_valid(topology: dict, lock: dict, lock_root: Path) -> bool:
    source = (lock.get("authority", {}).get("current_global_sources", {}) or {}).get(
        "product_topology.schema.yaml", {}
    )
    if source.get("blob_sha") != _PRODUCT_TOPOLOGY_SCHEMA_BLOB:
        return False
    schema_path = source.get("path")
    expected_semantic_digest = source.get("semantic_digest")
    if (
        not schema_path
        or expected_semantic_digest != _PRODUCT_TOPOLOGY_SCHEMA_SEMANTIC_DIGEST
    ):
        return False
    resolved_schema_path = Path(schema_path)
    if not resolved_schema_path.is_absolute():
        resolved_schema_path = lock_root / resolved_schema_path
    try:
        loaded = load_document(resolved_schema_path)
    except Exception:
        return False
    if digest(loaded.document) != _PRODUCT_TOPOLOGY_SCHEMA_SEMANTIC_DIGEST:
        return False
    schema = loaded.document
    if (
        not isinstance(schema, dict)
        or schema.get("artifact_id") != _PRODUCT_TOPOLOGY_SCHEMA_REF
    ):
        return False
    return _validate_schema_node(topology, schema)


def _exact_product_binding_valid(
    topology: dict,
    repository: dict,
    topology_digest: str,
    topology_path: Path,
    repo_root: Path,
) -> bool:
    binding = repository.get("product_binding", {}).get("topology", {}) or {}
    revision = topology.get("provenance", {}).get("current_revision")
    source_path = binding.get("source_path")
    return (
        isinstance(revision, str)
        and bool(revision.strip())
        and repository.get("product_binding", {}).get("exact_binding_required") is True
        and repository.get("product_binding", {}).get("stale_topology_binding_policy")
        == "fail_closed"
        and binding.get("schema_ref") == topology.get("schema")
        and isinstance(source_path, str)
        and bool(source_path.strip())
        and (repo_root / source_path).resolve() == topology_path.resolve()
        and binding.get("revision_ref") == revision
        and binding.get("digest") == topology_digest
    )


def _current_root_revisions_valid(
    topology: dict, repository: dict, workflow: dict
) -> bool:
    for document in (topology, repository, workflow):
        revision = document.get("provenance", {}).get("current_revision")
        if not isinstance(revision, str) or not revision.strip():
            return False
    return True


@dataclass(frozen=True)
class ProductBuild:
    product_topology_ir: dict
    repository_ir: dict
    workflow_ir: dict
    product_manifest: dict
    resolved: bool
    unresolved: tuple[Any, ...]


def _normalized(path):
    loaded = load_document(path)
    validate_seed(loaded.document)
    return loaded, loaded.document


def _material_unknowns(source: str, document: dict) -> list[str]:
    return [
        f"{source}: {item}"
        for item in (document.get("unknowns", {}).get("material", []) or [])
    ]


def _load_yaml_mapping(path: str | Path, label: str) -> dict:
    document = yaml.safe_load(Path(path).read_text())
    if not isinstance(document, dict):
        raise ValueError(f"invalid {label}: {path}")
    return document


def _local_contract_ids(path: str | Path) -> tuple[set[str], str, bool, dict]:
    loaded = load_document(path)
    doc = loaded.document
    if (
        not isinstance(doc, dict)
        or doc.get("schema") != "l9.semantic-compiler-core-contracts/v2"
    ):
        return set(), loaded.digest, False, {}
    boundary = doc.get("boundary") if isinstance(doc.get("boundary"), dict) else {}
    items = doc.get("contracts")
    if not isinstance(items, list):
        return set(), loaded.digest, False, boundary
    ids: list[str] = []
    complete = True
    for item in items:
        if not isinstance(item, dict) or not item.get("id"):
            return set(), loaded.digest, False, boundary
        ids.append(str(item["id"]))
        complete = (
            complete
            and isinstance(item.get("purpose"), str)
            and bool(item.get("purpose", "").strip())
        )
        for field in ("inputs", "requires", "guarantees"):
            values = item.get(field)
            complete = (
                complete
                and isinstance(values, list)
                and bool(values)
                and all(
                    isinstance(value, str) and bool(value.strip()) for value in values
                )
            )
        if item.get("id") == "l9.semantic-compiler.contract/compile@1":
            for field in ("outputs", "errors"):
                values = item.get(field)
                complete = (
                    complete
                    and isinstance(values, list)
                    and bool(values)
                    and all(
                        isinstance(value, str) and bool(value.strip())
                        for value in values
                    )
                )
    if len(ids) != len(set(ids)):
        return set(), loaded.digest, False, boundary
    algebra = doc.get("semantic_algebra") or {}
    calculi = doc.get("domain_calculi") or []
    primitives = (
        algebra.get("primitive_operators") if isinstance(algebra, dict) else None
    )
    complete = complete and all(
        isinstance(algebra.get(key), str) and bool(algebra.get(key, "").strip())
        for key in ("id", "revision", "semantic_owner")
    )
    complete = complete and isinstance(primitives, list) and bool(primitives)
    if isinstance(primitives, list):
        for primitive in primitives:
            complete = complete and isinstance(primitive, dict)
            if not isinstance(primitive, dict):
                continue
            complete = complete and all(
                isinstance(primitive.get(key), str)
                and bool(primitive.get(key, "").strip())
                for key in ("id", "implementation_ref", "effect_class")
            )
            complete = complete and isinstance(primitive.get("deterministic"), bool)
            for field in ("requires", "guarantees"):
                values = primitive.get(field)
                complete = (
                    complete
                    and isinstance(values, list)
                    and bool(values)
                    and all(
                        isinstance(value, str) and bool(value.strip())
                        for value in values
                    )
                )
    complete = complete and isinstance(calculi, list) and bool(calculi)
    if isinstance(calculi, list):
        for calculus in calculi:
            complete = complete and isinstance(calculus, dict)
            if not isinstance(calculus, dict):
                continue
            complete = complete and all(
                isinstance(calculus.get(key), str)
                and bool(calculus.get(key, "").strip())
                for key in ("id", "revision", "semantic_owner")
            )
            for field in ("admitted_operators", "rules"):
                values = calculus.get(field)
                complete = (
                    complete
                    and isinstance(values, list)
                    and bool(values)
                    and all(
                        isinstance(value, str) and bool(value.strip())
                        for value in values
                    )
                )
    return set(ids), loaded.digest, complete, boundary


def _contract_namespace(ref: Any) -> str:
    return str(ref).rsplit("/", 1)[0] + "/"


def _declared_local_contract_refs(
    topology: dict, local_contracts: set[str]
) -> set[str]:
    namespaces = {_contract_namespace(ref) for ref in local_contracts}

    def local(value: Any) -> bool:
        return bool(value) and _contract_namespace(value) in namespaces

    refs: set[str] = set()
    contracts = topology.get("contracts", {}) or {}
    for key in ("public", "produced"):
        refs.update(str(v) for v in contracts.get(key, []) or [] if local(v))
    for cap in topology.get("capabilities", {}).get("provides", []) or []:
        refs.update(str(v) for v in cap.get("contract_refs", []) or [] if local(v))
    for action in topology.get("interfaces", {}).get("actions", []) or []:
        ref = action.get("contract_ref")
        if local(ref):
            refs.add(str(ref))
    for port in topology.get("ports", {}).get("inbound", []) or []:
        refs.update(str(v) for v in port.get("contract_refs", []) or [] if local(v))
    return refs


def _declared_roots_exist(repository: dict, repo_root: Path) -> bool:
    structure = repository.get("repository_structure", {}) or {}
    groups = ("semantic_roots", "implementation_roots", "validation_roots")
    for group in groups:
        for rel in structure.get(group, []) or []:
            if not (repo_root / str(rel)).exists():
                return False
    return True


def compile_product(
    *,
    topology_path="product-topology.yaml",
    repository_path="repository-spec.yaml",
    workflow_path="workflow-spec.yaml",
    authority_lock_path="semantics.lock.yaml",
    contract_catalog_path="contracts/compiler-core.yaml",
    authority_revision=None,
) -> ProductBuild:
    tload, t = _normalized(topology_path)
    rload, r = _normalized(repository_path)
    wload, w = _normalized(workflow_path)
    lock = _load_yaml_mapping(authority_lock_path, "semantics lock")
    lock_root = Path(authority_lock_path).resolve().parent
    repo_root = Path(repository_path).resolve().parent

    # The authority revision is the lock's own effective revision unless explicitly supplied; never another product's.
    authority_revision_missing = False
    if authority_revision is None:
        authority_revision = (lock.get("authority", {}) or {}).get("effective_revision")
        authority_revision_missing = (
            not isinstance(authority_revision, str) or not authority_revision.strip()
        )

    # Repository-declared self-host closure: only consumed when the RepositorySpec declares the catalog,
    # and only from the exact path it declares.
    declared_catalog_paths = _declared_contract_catalog_paths(r)
    source_surfaces_resolved = declared_catalog_paths is not None
    contract_catalog_applicable = bool(declared_catalog_paths)
    contract_catalog_bound = (
        declared_catalog_paths is not None
        and len(declared_catalog_paths) == 1
        and isinstance(declared_catalog_paths[0], str)
        and (repo_root / declared_catalog_paths[0]).resolve()
        == Path(contract_catalog_path).resolve()
    )
    local_contracts: set[str] = set()
    contract_catalog_digest = None
    contract_catalog_complete = False
    contract_boundary: dict = {}
    if contract_catalog_applicable:
        try:
            (
                local_contracts,
                contract_catalog_digest,
                contract_catalog_complete,
                contract_boundary,
            ) = _local_contract_ids(contract_catalog_path)
        except Exception:
            local_contracts, contract_catalog_complete = set(), False

    product_id = t["product"]["id"]
    kind = t["product"]["kind"]
    archetype = t["product"]["archetype_ref"]
    unresolved = tuple(
        _material_unknowns("product-topology", t)
        + _material_unknowns("repository-spec", r)
        + _material_unknowns("workflow-spec", w)
        + (
            ["authority-lock: authority.effective_revision"]
            if authority_revision_missing
            else []
        )
    )

    topology_profiles = t.get("conformance", {}).get("profile_refs", []) or []
    topology_classes = t.get("conformance", {}).get("required_classes", []) or []
    state_refs = t.get("state", {}).get("state_semantic_refs", []) or []
    repo_ledgers = (
        r.get("repository_structure", {}).get("compiler_domain_ledgers", {}) or {}
    )

    # A resolved-closure binding applies only where the target itself declares the need it resolves:
    # a topology-declared conformance profile, a lock-declared state boundary, or RepositorySpec-declared
    # compiler ledgers. Conformance is a semantic concept, not a mandatory repository dependency, so an
    # undeclared profile, boundary, or ledger set is not applicable rather than unresolved, and the
    # compiler's own self-host closure never becomes applicable to another product.
    closure = lock.get("resolved_product_closure")
    closure = closure if isinstance(closure, dict) else {}

    def _closure_binding(name: str, applicable: bool) -> dict:
        binding = closure.get(name) if applicable else None
        return binding if isinstance(binding, dict) else {}

    conformance_applicable = bool(topology_profiles)
    state_boundary_applicable = "state_boundary" in closure
    ledgers_applicable = bool(repo_ledgers)
    conformance_binding = _closure_binding(
        "conformance_profile", conformance_applicable
    )
    state_binding = _closure_binding("state_boundary", state_boundary_applicable)
    ledger_binding = _closure_binding("repository_ledgers", ledgers_applicable)

    conformance_profile_path = Path(conformance_binding.get("path", ""))
    resolved_conformance_profile_path = conformance_profile_path
    if not resolved_conformance_profile_path.is_absolute():
        resolved_conformance_profile_path = (
            lock_root / resolved_conformance_profile_path
        )
    conformance_profile_digest = None
    conformance_profile_exists = (
        bool(conformance_binding.get("path"))
        and resolved_conformance_profile_path.is_file()
    )
    if conformance_profile_exists:
        conformance_profile_digest = load_document(
            resolved_conformance_profile_path
        ).digest

    declared_local_contracts = _declared_local_contract_refs(t, local_contracts)

    identity = t.get("identity", {}) or {}
    identity_dimensions = set((identity.get("dimensions") or {}).keys())
    required_patterns = set(
        t.get("architecture", {}).get("required_pattern_refs", []) or []
    )
    # Target-owned contract identities resolve only from the target's declared authoritative sources.
    target_contract_index = _target_contract_index(r, repo_root)
    target_contracts = (
        set(target_contract_index) if target_contract_index is not None else None
    )
    declared_capability_refs = _declared_capability_refs(
        t.get("capabilities", {}) or {}
    )
    ports_resolved, resolved_port_refs = _resolved_ports(
        t.get("ports", {}) or {}, declared_capability_refs, target_contracts
    )
    adapters_resolved = _adapters_resolved(
        t.get("adapters", {}) or {},
        resolved_port_refs,
        declared_capability_refs,
        target_contracts,
        _allowed_provider_refs(t.get("providers", {}) or {}),
    )
    communication = t.get("communication", {}) or {}
    consumption = t.get("consumption", {}) or {}
    deployment = t.get("deployment", {}) or {}
    admission = t.get("admission", {}) or {}
    capabilities = t.get("capabilities", {}) or {}
    # The admission authority resolves only against the exact pinned AuthorityModel; the declared
    # subject must be one that authority admits.
    admission_authority = _resolve_admission_authority(
        admission.get("authority_ref"),
        _pinned_catalog(lock, lock_root, _AUTHORITY_MODEL_CATALOG),
    )

    # ProductKind and archetype resolve only from the exact pinned canonical catalogs; never inferred.
    kind_entry = _resolve_product_kind(
        kind, _pinned_catalog(lock, lock_root, _PRODUCT_KIND_CATALOG)
    )
    archetype_closure = _resolve_archetype(kind, kind_entry, archetype, lock, lock_root)
    kind_requires = set(kind_entry["requires"]) if kind_entry else set()
    pattern_obligations = (
        set(kind_entry["required_patterns"])
        | _archetype_requirements(archetype_closure, "architecture_patterns")
        if kind_entry and archetype_closure
        else None
    )
    conformance_class_obligations = _archetype_requirements(
        archetype_closure, "conformance_classes"
    )

    provides = capabilities.get("provides")
    provided_refs = (
        [cap.get("capability_ref") for cap in provides]
        if isinstance(provides, list) and all(isinstance(cap, dict) for cap in provides)
        else []
    )
    expected_capability_refs = (r.get("capabilities", {}) or {}).get(
        "expected_product_capability_refs"
    )
    capability_closure_valid = (
        bool(provided_refs)
        and all(_explicit_ref(ref) for ref in provided_refs)
        and len(provided_refs) == len(set(provided_refs))
        # Every provided contract must resolve through the target's own authoritative sources.
        and all(
            _contract_refs_resolved(cap.get("contract_refs"), target_contracts)
            for cap in provides
        )
        and set(t.get("purpose", {}).get("capability_refs", []) or [])
        <= set(provided_refs)
        and not set(provided_refs) & set(capabilities.get("forbidden", []) or [])
        and (
            expected_capability_refs is None
            or (
                _str_list(expected_capability_refs)
                and set(expected_capability_refs) == set(provided_refs)
            )
        )
    )

    topology_schema_valid = _product_topology_schema_valid(t, lock, lock_root)
    topology_binding_valid = _exact_product_binding_valid(
        t, r, tload.digest, Path(topology_path), repo_root
    )
    required_checks = {
        "source_product_topology_valid": topology_schema_valid
        and topology_binding_valid,
        "product_topology_schema_valid": topology_schema_valid,
        "product_topology_exact_binding_current": topology_binding_valid,
        "self_host_current_root_revisions_resolved": _current_root_revisions_valid(
            t, r, w
        ),
        "product_kind_resolved": kind_entry is not None
        and consumption.get("model") == kind_entry["consumption_model"]
        and deployment.get("model") == kind_entry["deployment_model"]
        # The topology must not forbid its own kind's canonical consumption model.
        and f"{kind_entry['consumption_model']}_as_canonical_consumption"
        not in (consumption.get("forbidden_consumption_modes") or []),
        "product_archetype_resolved": archetype_closure is not None,
        "dependency_identity_dimensions_resolved": _kind_identity_dimensions_resolved(
            kind_entry, identity
        ),
        "governance_profile_separate_from_identity": "governance"
        not in identity_dimensions,
        "identity_resolution_contract_resolved": bool(
            identity.get("resolution", {}).get("contract_ref")
        ),
        "identity_topology_resolved": bool(identity_dimensions),
        "hard_requirements_resolved": bool(
            t.get("requirements", {}).get("hard_constraints")
        ),
        "capability_closure_resolved": capability_closure_valid,
        "architecture_obligations_resolved": pattern_obligations is not None
        and pattern_obligations <= required_patterns,
        "required_ports_resolved": ports_resolved,
        "required_adapters_resolved": adapters_resolved,
        "product_relationships_resolved": isinstance(
            t.get("relationships", {}).get("products"), list
        ),
        "provider_bindings_admissible": t.get("providers", {}).get(
            "provider_independence_required"
        )
        is True,
        "admission_requirements_resolved": kind_entry is not None
        and isinstance(kind_entry.get("admission_model"), dict)
        and _str_list(kind_entry["admission_model"].get("product_release_admission"))
        and all(
            isinstance(admission.get(key), str) and bool(admission[key].strip())
            for key in ("subject", "authority_ref")
        )
        and _str_list(admission.get("requirements"))
        and bool(admission.get("requirements")),
        "admission_authority_resolved": admission_authority is not None
        and admission.get("subject") in admission_authority["subjects"],
        # Archetype-required conformance classes are the obligation; a profile is required only when declared.
        "conformance_requirements_resolved": archetype_closure is not None
        and _ref_set(topology_profiles) is not None
        and _str_list(topology_classes)
        and conformance_class_obligations <= set(topology_classes),
        "authority_boundaries_valid": bool(t.get("boundary", {}).get("does_not_own"))
        and kind_entry is not None
        and communication.get("constellation_boundary_required")
        is ("canonical_constellation_communication" in kind_requires),
        "repository_structure_realized": _declared_roots_exist(r, repo_root),
        "repository_source_surfaces_resolved": source_surfaces_resolved,
        "unresolved_hard_semantic_gaps_empty": len(unresolved) == 0,
    }
    # Self-host / repository closure proofs apply only where the supplied repository or lock declares them.
    if contract_catalog_applicable:
        required_checks["local_contract_catalog_valid"] = (
            contract_catalog_bound
            and bool(local_contracts)
            and contract_catalog_complete
            and declared_local_contracts.issubset(local_contracts)
        )
        # runtime_boundary has no catalog source: it is this contract catalog's declared consumer-runtime coupling.
        required_checks["local_composition_boundary_resolved"] = (
            kind_entry is not None
            and consumption.get("model")
            == contract_boundary.get("consumption_model")
            == kind_entry["consumption_model"]
            and deployment.get("model") == kind_entry["deployment_model"]
            and contract_boundary.get("runtime_owner") == "consumer"
            and deployment.get("runtime_boundary") == "consumer_process"
        )
    # A conformance profile the topology declares must be bound by the lock: absent binding fails closed.
    if conformance_applicable:
        required_checks["conformance_profile_coordinate_bound"] = (
            _explicit_ref(conformance_binding.get("semantic_ref"))
            and conformance_binding.get("semantic_ref") in topology_profiles
            and set(topology_profiles) <= {conformance_binding.get("semantic_ref")}
        )
        required_checks["conformance_profile_artifact_current"] = (
            conformance_profile_exists
            and conformance_profile_digest == conformance_binding.get("digest")
        )
    # A lock-declared state boundary must bind a state semantic ref the topology itself declares.
    if state_boundary_applicable:
        required_checks["state_boundary_resolved"] = (
            _explicit_ref(state_binding.get("ref"))
            and state_binding.get("ref") in state_refs
            and state_binding.get("external_state_required") is False
        )
    # RepositorySpec-declared compiler ledgers must be bound exactly by the lock.
    if ledgers_applicable:
        required_checks["repository_ledger_paths_resolved"] = (
            bool(ledger_binding) and ledger_binding == repo_ledgers
        )
    failed_checks = tuple(
        sorted(k for k, passed in required_checks.items() if not passed)
    )
    resolved = not failed_checks
    manifest_unresolved = list(unresolved) + [
        f"resolved_manifest_gate:{name}" for name in failed_checks
    ]

    manifest = {
        "schema": "l9.product-manifest/v1",
        "product": {"id": product_id, "kind": kind, "archetype_ref": archetype},
        "source_topology": {
            "ref": (r.get("product_binding", {}).get("topology", {}) or {}).get(
                "source_path"
            )
            or str(topology_path),
            "digest": tload.digest,
        },
        "authority": {
            "semantic_owner": t["identity"]["semantic_owner"],
            "authority_revision": authority_revision,
            "authority_lock_schema": lock.get("schema"),
            "global_baseline_revision": lock.get("authority", {}).get(
                "baseline_revision"
            ),
        },
        "identity": t.get("identity", {}),
        "requirements": t.get("requirements", {}),
        "capabilities": t.get("capabilities", {}),
        "architecture": t.get("architecture", {}),
        "ports": t.get("ports", {}),
        "adapters": t.get("adapters", {}),
        "relationships": t.get("relationships", {}),
        "technology": t.get("technology", {}),
        "bindings": t.get("bindings", {}),
        "providers": t.get("providers", {}),
        "state": t.get("state", {}),
        "admission": t.get("admission", {}),
        "lifecycle": t.get("lifecycle", {}),
        "conformance": {
            **t.get("conformance", {}),
            # Only a target-declared profile carries a resolved binding; an undeclared one is not applicable.
            "resolved_profile_binding": (
                {
                    "semantic_ref": conformance_binding.get("semantic_ref"),
                    "owner_repository": conformance_binding.get("owner_repository"),
                    "owner_revision": conformance_binding.get("owner_revision"),
                    "profile_id": conformance_binding.get("profile_id"),
                    "profile_version": conformance_binding.get("profile_version"),
                    "profile_digest": conformance_profile_digest,
                }
                if conformance_applicable
                else None
            ),
        },
        "repository_runtime": {"compiler_domain_ledgers": repo_ledgers},
        "compiler_contracts": {
            "catalog_ref": _portable_path(contract_catalog_path, repo_root),
            "catalog_digest": contract_catalog_digest,
            "declared_refs": sorted(declared_local_contracts),
            "resolved_refs": sorted(declared_local_contracts & local_contracts),
        },
        "compiler": {
            "profile_ref": t.get("build", {}).get(
                "compilation_profile_ref", "l9.compilation/product-build@1"
            ),
            "profile_digest": digest(
                {
                    "ref": t.get("build", {}).get(
                        "compilation_profile_ref", "l9.compilation/product-build@1"
                    ),
                    "authority_revision": authority_revision,
                }
            ),
            "compiler_version": SemanticCompiler.version,
        },
        "provenance": {
            "product_topology_digest": tload.digest,
            "repository_spec_digest": rload.digest,
            "workflow_spec_digest": wload.digest,
            "authority_revision": authority_revision,
            "authority_lock_path": _portable_path(authority_lock_path, repo_root),
            "conformance_profile_path": conformance_binding.get("path"),
            "contract_catalog_path": _portable_path(contract_catalog_path, repo_root),
            "contract_catalog_digest": contract_catalog_digest,
            # Digest of the resolved target-owned contract closure (identity -> declaring-content digest),
            # so a material change to target contract bytes under an unchanged identity changes this manifest.
            "target_contract_closure_digest": (
                digest(target_contract_index)
                if target_contract_index is not None
                else None
            ),
        },
        "resolved_manifest_gate": required_checks,
        "unresolved": manifest_unresolved,
    }
    manifest["manifest_digest"] = digest(manifest)
    return ProductBuild(
        {
            "schema": "l9.product-topology-ir/v1",
            "source_digest": tload.digest,
            "payload": t,
        },
        {"schema": "l9.repository-ir/v1", "source_digest": rload.digest, "payload": r},
        {"schema": "l9.workflow-ir/v1", "source_digest": wload.digest, "payload": w},
        manifest,
        resolved,
        tuple(manifest_unresolved),
    )


def write_product_build(build: ProductBuild, output_dir="build/product"):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "product-topology.ir.yaml": build.product_topology_ir,
        "repository-spec.ir.yaml": build.repository_ir,
        "workflow-spec.ir.yaml": build.workflow_ir,
        "product-manifest.yaml": build.product_manifest,
    }
    paths = []
    for name, doc in files.items():
        p = out / name
        atomic_write_if_changed_text(
            p, yaml.safe_dump(doc, sort_keys=True, allow_unicode=True)
        )
        paths.append(p)
    return tuple(paths)
