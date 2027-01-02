from __future__ import annotations

import ast
import copy
import functools
import hashlib
import os
import re
import tempfile
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from dataclasses import field as dataclass_field
from datetime import date
from importlib import resources
from pathlib import Path, PurePosixPath
from typing import Any, TypeGuard

import yaml
from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for

from ..engine.candidate_authority import strict_candidate_preflight
from ..engine.canonical import (
    atomic_write_if_changed_bytes,
    atomic_write_if_changed_text,
    date_places,
    digest,
    digest_bytes,
    normalize,
)
from ..engine.compiler import SemanticCompiler, _render_transactionally
from ..engine.errors import (
    InvalidRequest,
    InvalidSpec,
    OutputPathForbidden,
    RevisionMismatch,
    SemanticCompilerError,
    StructuralValidationFailed,
    UnquotedDate,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.loader import (
    load_document,
    load_document_bytes,
    require_unrepeated_keys,
    safe_load_yaml,
)
from ..engine.models import ArtifactPlan, ArtifactSpec, TargetIR
from ..engine.own_stack import own_stack
from ..engine.partial_output import refuse_partial_output
from ..engine.receipts import emit_receipt, validate_receipt_document
from ..engine.registry import _GitObjectStore
from ..engine.solver_profile import (
    COMPILATION_PROFILES,
    COMPILATION_PROFILES_AT_1A98AA83,
    COMPILATION_PROFILES_AT_BD9CF664,
    SOLVER_PROFILE_CATALOG_PINS,
    StageVerdict,
)
from ..engine.source_reads import SourceReads, digests_only
from ..engine.stage_handover import StageHandover
from ..passes.adapter_composition import Composed, ProvidedPackage, compose
from ..passes.behavior_contract import (
    BEHAVIOR_CONTRACT_SCHEMA,
    BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT,
    IMPLEMENTED_RULES,
    resolve_behavior_contracts,
)
from ..passes.closure import record_compilation
from ..passes.conformance import (
    COMPILED,
    compile_conformance_stages,
    stage_12_status,
)
from ..passes.decided_guard import (
    attested_behaviors,
    behavior_index,
    decide_guards,
)
from ..passes.declared_selection import (
    ECOSYSTEM_CLAUSE,
    selection_blocks_realization,
)
from ..passes.declared_shapes import require_declared_shapes, says_nothing
from ..passes.declared_sources import coordinate_contract_index
from ..passes.distribution_plan import applies as distribution_plan_applies
from ..passes.distribution_plan import distribution_plan
from ..passes.driver_factory import resolve_driver_factory
from ..passes.enforcing_json_schema import JSON_SCHEMA_2_BINDING
from ..passes.harness_roots import (
    check_disjoint,
    check_packaged_paths,
    declared_harness_roots,
    require_declared_for_surface,
)
from ..passes.implementation import (
    BUILD_STAGES,
    COMPILATION_PROFILE,
    IMPLEMENTATION_IR_SCHEMA,
    IMPLEMENTATION_IR_V1_SCHEMA_ARTIFACT,
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION,
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
    IMPLEMENTATION_IR_V2_SCHEMA,
    IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT,
    IMPLEMENTATION_IR_V3_SCHEMA,
    IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT,
    IMPLEMENTATION_IR_V4_SCHEMA,
    IMPLEMENTATION_IR_V4_SCHEMA_ARTIFACT,
    STAGE,
    V3_RULE_CHECKS,
    V4_RULE_CHECKS,
    ImplementationAuthority,
    bind_behavior_contracts,
    binding_consumes_ir_v2,
    binding_consumes_ir_v3,
    binding_consumes_ir_v4,
    binding_generates_behavior,
    blocker_diagnostics,
    capabilities_without_operation,
    implementation_ir_violations,
    lower_implementation_ir,
    manifest_public_surfaces,
    realization_blockers,
    require_consumed_ir,
    select_declared_binding,
)
from ..passes.node_birth import (
    AGENT_INSTRUCTIONS_FILE,
    ARCHITECTURE_FILE,
    ASGI_FACTORY,
    AUTHORITY_LOCK,
    CANDIDATE,
    CI_FILE,
    GATE_REGISTRATION_FILE,
    NODE_BIRTH_BINDING,
    OWNERSHIP_FILE,
    REPO_MK_FILE,
    REPO_TARGET,
    RUNTIME_CONTRACT_FILE,
    SDK_HEALTH_PATH,
    SDK_PORT_DEFAULT,
    SDK_PORT_ENV,
    SDK_READY_PATH,
    DocumentsFor,
    agent_instructions,
    authority_sources,
    ci_consumer,
    gate_registration,
    repo_mk,
    repository_contract_documents,
    repository_coordinate,
    resolve_node_runtime,
    runtime_contract,
    runtime_seeds,
    upstream_authority,
)
from ..passes.node_deploy import (
    DEPENDENCY_LOCK,
    DEPLOYMENT_FILE,
    DOCKERFILE,
    DOCKERFILE_TARGET,
    deploy_record,
    deployment_profile,
    image_build,
)
from ..passes.node_distribution import (
    DECLARED,
    NOT_DECLARED,
    PYPROJECT_FILE,
    node_distribution,
    package_layout,
)
from ..passes.node_docs import (
    COMPILED_DOCUMENT_FILES,
    cited_binding,
    declared_operating_rules,
    declared_prose,
    document_facts,
    document_payload,
)
from ..passes.packaging import (
    bound_import_closure,
    bound_source_artifacts,
    collect_bound_sources,
    included_manifest_entries,
    require_packaging_mode,
    verify_included_sources,
)
from ..passes.pattern_port_obligations import PATTERN_DERIVATION_CATALOG_PINS
from ..passes.payload_validation import request_schemas
from ..passes.plan import construct_artifact_plan
from ..passes.port_realization import Realization, current_port_realizations
from ..passes.product_authored_source import (
    product_authored_active,
    product_authored_records,
)
from ..passes.python_behavior import (
    PYTHON_BEHAVIOR_BINDING,
    PYTHON_BEHAVIOR_TARGET,
    lower_node_behaviors,
    require_behavior_binding,
)
from ..passes.python_dependency import (
    DependencyPackage,
    emit_python_dependency_package,
    package_directory,
)
from ..passes.python_dependency import applies as python_dependency_applies
from ..passes.python_http_service import applies as http_service_applies
from ..passes.python_http_service import http_service_host
from ..passes.python_node import PYTHON_TARGET, lower_python_node, node_modules
from ..passes.realization_closure import compile_realization_closure
from ..passes.repository_operations import PYPROJECT_BINDING, lower_pyproject
from ..passes.repository_projection import (
    PLAN_SCHEMA as PROJECTION_PLAN_SCHEMA,
)
from ..passes.repository_projection import (
    projection_plan,
    repository_projection_gate,
)
from ..passes.static_site import SiteSource, emit_static_site
from ..passes.static_site import applies as static_site_applies
from ..passes.topology_inputs import (
    TopologyInputsCandidate,
    adapter_compositions,
    declares_candidate_inputs,
    declares_provider_inputs,
    names_a_provider,
    unimplemented_parts,
)
from ..passes.validate import validate_schema_node as _validate_schema_node
from ..passes.validate import validate_seed
from ..passes.workflow_lowering import (
    FOUNDATION_OBLIGATION as _WORKFLOW_FOUNDATION_OBLIGATION,
)
from ..passes.workflow_lowering import (
    UNLICENSED_PROJECTION,
    lower_workflow,
    residual_seams,
    verify_lowered_workflow,
)
from ..repo_contracts import REPO_CONTRACTS_FILE
from .consumed_packages import resolve_consumed_packages
from .service_lock import PRODUCT_SUPPLIED, with_product_lock
from .stage_validation import (
    PROVIDER_STAGE,
    PROVIDER_STATEMENTS,
    judge_product_build,
    profile_from_lock,
    registry_from_lock,
    resolve_stage_outcomes,
    stage_profile_failures,
)
from .topology_semantics import (
    consumed_label,
    require_readable_inputs,
    searched_stages,
    topology_semantics,
)

# The one canonical Quantum-L9/.github revision whose bytes this compiler has verified and whose
# meaning it implements. Every consumed catalog of a *current* lock must be bound at exactly this
# revision: a lock that mixes revisions, or names any other revision as current, resolves nothing.
# A lock pinned to a prior canonical revision still resolves, but only through the historical-replay
# pin table below (authority mode ``historical_replay``), never as current authority.
#
# This revision is Quantum-L9/.github main at d0078430 (#498), the merge that carries the owner's
# AdmissionDecisionPacket for Semantic Foundation v3.67.1 (docs/semantic-foundation/v3.67.1/
# admission-decision.json: decision ``admit``, candidate a537a58b, owner record issue comment
# 8200024933); its semantics/ tree is 157fdbe7. It replaces the prior pin 4926bd02 (v3.67.0), which
# replaced 6f4ab2cf (v3.66.0), bd9cf664 (v3.64.0), 1a98aa83 (v3.63.0), 218057b0 (v3.62.0), 88f6f96c
# (v3.55.0), 575ed15e (v3.48.0), 95015fcb (v3.47.0), acbd296b (v3.46.0) and dcd9d009 (v3.36.0), in that
# order. No consumed catalog changes bytes: the release adds one profile to the ledger that l9-conformance
# grades a closure by. docs/adr/0033-authority-pin-v3.67.1.md.
_CANONICAL_AUTHORITY_REVISION = "d00784301547a2e3fd97ff2fbb36b22093d7deff"

# Exact admitted Quantum-L9/.github catalog coordinates at _CANONICAL_AUTHORITY_REVISION: lock key ->
# (artifact_id, git blob sha, semantic digest). Semantics are read from the pinned files only, and
# every file is verified by its own bytes and its semantic digest. The ProductKind catalog at this
# revision carries the admitted product-kind exception model; this compiler enforces it (see
# _bind_kind_exception). The repository registry is consumed only to bind an exception claim.
_PRODUCT_KIND_CATALOG = "product_kinds.yaml"
_AUTHORITY_MODEL_CATALOG = "authority_model.yaml"
_SERVICE_ARCHETYPE_CATALOG = "service_archetypes.yaml"
_WEBSITE_ARCHETYPE_CATALOG = "website_archetypes.yaml"
_PRODUCT_TOPOLOGY_SCHEMA_CATALOG = "product_topology.schema.yaml"
_REPOSITORY_REGISTRY_CATALOG = "repository_registry.yaml"
_BINDING_CATALOG = "binding_catalog.yaml"
_IMPLEMENTATION_IR_SCHEMA_CATALOG = "implementation_ir.schema.yaml"
_IMPLEMENTATION_IR_V2_SCHEMA_CATALOG = "implementation_ir_v2.schema.yaml"
_TECHNOLOGY_CAPABILITIES_CATALOG = "technology_capabilities.yaml"
_BEHAVIOR_CONTRACT_SCHEMA_CATALOG = "behavior_contract.schema.yaml"
_IMPLEMENTATION_IR_V3_SCHEMA_CATALOG = "implementation_ir_v3.schema.yaml"
_IMPLEMENTATION_IR_V4_SCHEMA_CATALOG = "implementation_ir_v4.schema.yaml"
_STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG = "structural_requirements_ir.schema.yaml"
_LAW_IR_SCHEMA_CATALOG = "law_ir.schema.yaml"
_PORT_OBLIGATION_IR_SCHEMA_CATALOG = "port_obligation_ir.schema.yaml"
_CANONICAL_CATALOG_PINS = {
    _PRODUCT_KIND_CATALOG: (
        "l9.product-kinds/global@1",
        "03c138596ba71be290aa2498873e507e599e9b15",
        "sha256:4da2bb18efaa95dd885082aff8c4ab805a8bede532466348f4f6a980aa806e93",
    ),
    "node_archetypes.yaml": (
        "l9.node-archetypes/global@1",
        "c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571",
        "sha256:6aa95b453f67006ea9f6ad7b28e5df2967cb870f9a1ab5e2f599cfe868a433a5",
    ),
    "dependency_archetypes.yaml": (
        "l9.dependency-archetypes/global@1",
        "88fb55a52086a69d11ae0193a7ac17576baec6c1",
        "sha256:934ccbcd322ae4244061cacf81e965234405542a773e4d7ee2fa5c964bceeb0b",
    ),
    _AUTHORITY_MODEL_CATALOG: (
        "l9.authority-model/global@1",
        "f7648fa6696731d652c9941d4ce5ee94859fab57",
        "sha256:481e1718f41f466017b4a9f241c9a690fff59ed2592b2ef2b54a1acd1e28b6d7",
    ),
    _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: (
        "l9.schema/product-topology@1",
        "57f31b185599e07d936891a15896de22f6246084",
        "sha256:efc96d4051c026f2ff79891ff1085582e51d2ad51fae67435f92fc6a33992d67",
    ),
    _REPOSITORY_REGISTRY_CATALOG: (
        "l9.repository-registry/global@1",
        "6be7f907348676736866b741a656e60fee95567b",
        "sha256:6cc5835aa6e2faaa073e00af2bed28f423149b76acf2f160d1d0d037e74bc0e8",
    ),
    # Stage 14 (implementation) authority: the target-binding catalog, the ImplementationIR
    # structural contract, and the technology registry the binding's technologies must resolve in.
    _BINDING_CATALOG: (
        "l9.binding-catalog/global@1",
        "aaf3167ace1351e204aefafa20e81d6bfdd35e0e",
        "sha256:94689d15d75e78f9d92008997ffc378ac54d1f41e1c701bbda2f2d8eedb58e80",
    ),
    _IMPLEMENTATION_IR_SCHEMA_CATALOG: (
        "l9.schema/implementation-ir@1",
        "79f41ae3b9acbc479cc8125a9ea830061091cf79",
        "sha256:3acfaf8a068a91d37513e6c2de30fb63b491c759c5e975ac0908ec5e3b953da2",
    ),
    # l9.schema/implementation-ir@2 (admitted; v3.58.0 adds the composition-root disposition
    # consumer_owned). Consumed only for a target binding whose own rules declare that it consumes
    # l9.implementation-ir/v2 (see implementation_authority). Pinned from this revision on: every
    # historical replay revision lists it in _REPLAY_UNPINNED_CATALOGS and resolves it never.
    _IMPLEMENTATION_IR_V2_SCHEMA_CATALOG: (
        "l9.schema/implementation-ir@2",
        "61588fa8d7122ffcd7a188a8bbdbdc07e4dc9862",
        "sha256:58091d5f8674168c7a6659f01af9d9d398d124ee02360d9aadff8beaab83737b",
    ),
    _TECHNOLOGY_CAPABILITIES_CATALOG: (
        "l9.technology-capabilities/global@1",
        "0fd727b5997343f03dcaca9ddab2c30dea0395d9",
        "sha256:3d2a24fb8bf9b9b5d415ae5ee42b611945472a530d5a3bddff5b451a19518061",
    ),
    # Stage-profile authority (docs/adr/0015): compilation_profiles.yaml and solver_catalog.yaml.
    # Their one pin table is engine/solver_profile.py; the coordinates are read from it, never
    # restated.
    **{name: pin[:3] for name, pin in SOLVER_PROFILE_CATALOG_PINS.items()},
    # Pattern-derivation authority (docs/adr/0017): architecture_patterns.yaml and
    # derivation_profiles.yaml, read from their one pin table in passes/pattern_port_obligations.py.
    **{name: pin[:3] for name, pin in PATTERN_DERIVATION_CATALOG_PINS.items()},
    # l9.schema/law-ir@1 (first admitted by v3.62.0) and l9.schema/port-obligation-ir@1. Pinned so
    # the passes that consume them read verified bytes; no product lock carries the first yet.
    _LAW_IR_SCHEMA_CATALOG: (
        "l9.schema/law-ir@1",
        "69e718c7ba0fcb599801078c4c9512a190fafb90",
        "sha256:cdff2b0a9e2c66f6614b8876dd1dbb0cfd64cb0130108d6a01af78c86b386ac1",
    ),
    _PORT_OBLIGATION_IR_SCHEMA_CATALOG: (
        "l9.schema/port-obligation-ir@1",
        "e9813adfe011a7dcaa5d6d7263bd95009fb28322",
        "sha256:78448b205e5283ded1521420710ee4261609f7f9ecf680d361492dfeca47dc02",
    ),
    # First pinned at v3.63.0: generated behavior, the ImplementationIR that
    # carries it for a public surface, and enforcing schemas.
    _BEHAVIOR_CONTRACT_SCHEMA_CATALOG: (
        "l9.schema/behavior-contract@1",
        "414c35e20c596983809fe78e2d9af3e933534c4b",
        "sha256:41e8b09afaa36cb1aa6127069d2d645d8455d82ab4092935a746432324391923",
    ),
    _IMPLEMENTATION_IR_V3_SCHEMA_CATALOG: (
        "l9.schema/implementation-ir@3",
        "fcb06c5d27779fd1b257cdf1458b54f2bf6290ae",
        "sha256:1800b8eb35c5f30edc4dc0e589aff7eaccdbd8f7bd9f411396f75f84521a573b",
    ),
    _STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG: (
        "l9.schema/structural-requirements-ir@1",
        "64c11895883a590fbf67d74581bb9b4f0e287820",
        "sha256:e6192b891229aad836fcec887f9d0af4a7fe4d00f777eb30b6669703159c6690",
    ),
    # First pinned at v3.64.0: the archetypes of the two kinds it admits.
    _SERVICE_ARCHETYPE_CATALOG: (
        "l9.service-archetypes/global@1",
        "791879e019222cdb1e29fc5b678c5ad967e9e3fd",
        "sha256:98a4919b3e383ad75aa27bc250b89184df318704cfa5ce8ccc58e0721c950566",
    ),
    _WEBSITE_ARCHETYPE_CATALOG: (
        "l9.website-archetypes/global@1",
        "a054b8652b90cf873d6dedcf108d4d3c4f4f1e26",
        "sha256:145bf2f779dc7d1ecede1c0fc0952ad5346c454d3a1fcad1bfc648fa145544af",
    ),
    # First pinned at v3.66.0: the ImplementationIR of a service. Nothing emits it yet.
    _IMPLEMENTATION_IR_V4_SCHEMA_CATALOG: (
        "l9.schema/implementation-ir@4",
        "6c6c8c7a4140518222024ef174ae69b9290b05bf",
        "sha256:352559e370f8b49985f045bfa3f3cdbd54eac68921bfec1f9061911bc6241e5c",
    ),
}

# Lock sources a derived product lock may carry beyond the applicable catalogs, in groups that are
# whole or absent. generate_product_lock writes every group; verify_product_lock verifies a carried
# group exactly as an applicable catalog and refuses a partial one, and a lock without it stays
# valid: a lock derived before the group existed keeps verifying, and compiles with what the group
# carries unresolved and reported as such. The stage profile (docs/adr/0015): every stage verdict is
# profile_unresolved. The pattern derivation (docs/adr/0017): the obligation record names the
# catalog the lock does not pin, and no obligation is derived.
_OPTIONAL_LOCK_CATALOG_GROUPS: tuple[frozenset[str], ...] = (
    frozenset(SOLVER_PROFILE_CATALOG_PINS),
    frozenset({*PATTERN_DERIVATION_CATALOG_PINS, _PORT_OBLIGATION_IR_SCHEMA_CATALOG}),
)

# Historical replay pins: for each prior canonical revision whose derived locks this compiler still
# resolves, the catalog coordinates whose bytes changed when the pin moved. A lock whose
# ``source_revision`` is a historical revision resolves only against these overrides (authority mode
# ``historical_replay``, see engine/registry.py), never as current authority and never mixed with the
# current revision. The catalogs absent from a revision's overrides are byte-identical to the current
# pin, so the current coordinates apply.
_BINDING_CATALOG_AT_575ED15E = (
    "l9.binding-catalog/global@1",
    "55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1",
    "sha256:443642128db793f544d1340ac9adff64a8f51e31af1e97a506640b9ffa9eb75c",
)
_BINDING_CATALOG_AT_88F6F96C = (
    "l9.binding-catalog/global@1",
    "454e3187b6ce46bd5669452b3f3bf844e97bf8fc",
    "sha256:b33c06d191ab41f752886dba5f48b8e8191be33fb4aaa90f252ff275c2ceb9da",
)
_TECHNOLOGY_CAPABILITIES_AT_88F6F96C = (
    "l9.technology-capabilities/global@1",
    "153ae7e7af5a89965990e061e5d94180b6d3a9b6",
    "sha256:849867e49f8b219aa47d9421bec18fc92e25162f2099d06756ec8e30352dbb20",
)
_BINDING_CATALOG_AT_218057B0 = (
    "l9.binding-catalog/global@1",
    "3db89eda94e5a693c1fb44e3de7fa3744cafdcb7",
    "sha256:fd6c9ce76c15d60a050d00fa9338f921d1ae810472cb3419befe43d7f4a863ef",
)
_PRODUCT_TOPOLOGY_SCHEMA_CATALOG_AT_218057B0 = (
    "l9.schema/product-topology@1",
    "2902124623f9c5eb60bfcd2390f052ac466dd848",
    "sha256:0dd59467ce6a22d6eb18b9be5386bc34b2ade305a24a94d5da088016b0175a82",
)
_REPOSITORY_REGISTRY_CATALOG_AT_218057B0 = (
    "l9.repository-registry/global@1",
    "5f00e5211dc8b10ef2e497733ad44fdc9d8003a9",
    "sha256:5b6d6ba951420d887e5f5eb422f84c0719808480e74e5ca044e6b1536428e4aa",
)
# binding_catalog.yaml as 6f4ab2cf (v3.66.0) had it, preserved under authority/replay/6f4ab2cf/. Every
# earlier revision overrides it with its own.
_BINDING_CATALOG_AT_6F4AB2CF = (
    "l9.binding-catalog/global@1",
    "f102de4f3675ab952d45cc857a1e0fae7b6c17a4",
    "sha256:5bf37ef261db96009c025698d8f48f5056bf0af5a629c2d31031fe97963a67be",
)
# The catalogs 6f4ab2cf (v3.66.0) changes, at the bytes they had at bd9cf664 (v3.64.0), preserved under
# authority/replay/bd9cf664/. Every earlier revision overrides each of them with its own.
_CATALOGS_AT_BD9CF664 = {
    _BINDING_CATALOG: (
        "l9.binding-catalog/global@1",
        "55429e0389fa133fffad213b4896ab1d3d3dd8bd",
        "sha256:9f1e847ea1ed885c143b91e9868dacce05c58e41d6f4c7ec0fe79e61f7b7d993",
    ),
    _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: (
        "l9.schema/product-topology@1",
        "55a542444c728e8f8637bc6640be26907b821f0d",
        "sha256:1a0fcb4a9f41d640bbc179561d9c391558c057979e048f56244748df5f9704bf",
    ),
    _TECHNOLOGY_CAPABILITIES_CATALOG: (
        "l9.technology-capabilities/global@1",
        "1b75f966912fdfcb4987fd5792ad140c0dff8399",
        "sha256:20a5bd970e67083dde3ab10c97d13cf7ecb786072624b3852a0ec246bb57108e",
    ),
}
# The catalogs bd9cf664 (v3.64.0) changes, at the bytes they had at 1a98aa83 (v3.63.0), preserved under
# authority/replay/1a98aa83/ (the first two under authority/replay/dcd9d009/, whose bytes they still
# are). An earlier revision starts from these and overrides what it had itself.
_CATALOGS_AT_1A98AA83 = {
    _PRODUCT_KIND_CATALOG: (
        "l9.product-kinds/global@1",
        "7f68d961e5f4744cc1ceadd2390fd0fa417e8c48",
        "sha256:cd0adc27357214ed8b7967fdf64683ca5b4df1dbcd6730df6c1d19a976d7d797",
    ),
    _AUTHORITY_MODEL_CATALOG: (
        "l9.authority-model/global@1",
        "b0337e8912470d76ae64a7cbd0bd95752384f7b2",
        "sha256:23a87cfd57ce7676c054b9d0e4861d2edf4382a821130a16ca24fc8be775e63e",
    ),
    _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: (
        "l9.schema/product-topology@1",
        "bdc7f8055e55299b3fc8ef3ad5c22e6d4450a0a4",
        "sha256:d36071e38a83e9a913aee4c6f2173a1770f7348e544ef31e3c1189efb6ca3791",
    ),
    _BINDING_CATALOG: (
        "l9.binding-catalog/global@1",
        "c9de125b226b4aba92982dfc1494d044b364de61",
        "sha256:31d90c60dc7fb77242faf3e7a56e49c47ec94ec66f0a79e0a091aa309cb89a85",
    ),
    _TECHNOLOGY_CAPABILITIES_CATALOG: (
        "l9.technology-capabilities/global@1",
        "00b60a1c9978f4d907f5b20d225f2a767d8cded0",
        "sha256:aed7e8a3fd8ebef33edf488571b6b132454c3636248c6f1cb3bb8cc5e8b428c0",
    ),
}
_HISTORICAL_REPLAY_CATALOG_PINS = {
    "dcd9d0092740756c19ac681d399bd438409bdc52": {
        **_CATALOGS_AT_1A98AA83,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: (
            "l9.schema/product-topology@1",
            "a0aecfddae89425f54ed55340f3a71dd18e73c17",
            "sha256:3bf12a6549b45c804d24c87c5f4599becbbe1115c254de31adebb89032e70598",
        ),
        _REPOSITORY_REGISTRY_CATALOG: (
            "l9.repository-registry/global@1",
            "25e281d388d9acb92f563426756e1b0e15571ba6",
            "sha256:cb8a9b0f27d3b7dce453cb92bb2dfd833d63de91252c64c9a42142ae0aab04df",
        ),
        _BINDING_CATALOG: (
            "l9.binding-catalog/global@1",
            "b759261ad9484ec94a86e206cc3875008a29e546",
            "sha256:c0d8c06da3409bf056e3219e78c073ab0d933407eec1c28901d31b6c2835b839",
        ),
        _TECHNOLOGY_CAPABILITIES_CATALOG: (
            "l9.technology-capabilities/global@1",
            "6925c6963b60b1fd1d631da37229e82a7d28bb28",
            "sha256:93dbcfcb6416416e93cfedb6d14a1c0fb70e57a1403e2ae2e4af4db73e8521f7",
        ),
    },
    # acbd296b (v3.46.0), 95015fcb (v3.47.0) and 575ed15e (v3.48.0): every consumed catalog is
    # byte-identical at all three. Two of them differ from the current pin. binding_catalog.yaml
    # keeps its 575ed15e bytes (authority/replay/575ed15e/), which 88f6f96c already changed.
    # technology_capabilities.yaml is byte-identical from acbd296b through 88f6f96c and changes
    # only at 218057b0, so all three share the 88f6f96c bytes (authority/replay/88f6f96c/). A lock
    # coherent at one of them resolves through its own entry as a historical replay, never as
    # current authority.
    "acbd296b0714d83000e4262c737e4aa34ace32d3": {
        **_CATALOGS_AT_1A98AA83,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: _PRODUCT_TOPOLOGY_SCHEMA_CATALOG_AT_218057B0,
        _REPOSITORY_REGISTRY_CATALOG: _REPOSITORY_REGISTRY_CATALOG_AT_218057B0,
        _BINDING_CATALOG: _BINDING_CATALOG_AT_575ED15E,
        _TECHNOLOGY_CAPABILITIES_CATALOG: _TECHNOLOGY_CAPABILITIES_AT_88F6F96C,
    },
    "95015fcb19fa5125073d38b1f706088676853598": {
        **_CATALOGS_AT_1A98AA83,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: _PRODUCT_TOPOLOGY_SCHEMA_CATALOG_AT_218057B0,
        _REPOSITORY_REGISTRY_CATALOG: _REPOSITORY_REGISTRY_CATALOG_AT_218057B0,
        _BINDING_CATALOG: _BINDING_CATALOG_AT_575ED15E,
        _TECHNOLOGY_CAPABILITIES_CATALOG: _TECHNOLOGY_CAPABILITIES_AT_88F6F96C,
    },
    "575ed15e534530ae9f94af3b50fbdd37a12535dc": {
        **_CATALOGS_AT_1A98AA83,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: _PRODUCT_TOPOLOGY_SCHEMA_CATALOG_AT_218057B0,
        _REPOSITORY_REGISTRY_CATALOG: _REPOSITORY_REGISTRY_CATALOG_AT_218057B0,
        _BINDING_CATALOG: _BINDING_CATALOG_AT_575ED15E,
        _TECHNOLOGY_CAPABILITIES_CATALOG: _TECHNOLOGY_CAPABILITIES_AT_88F6F96C,
    },
    # 88f6f96c (v3.55.0), the pin before 218057b0: the two catalogs 218057b0 changes keep their
    # 88f6f96c bytes, preserved under authority/replay/88f6f96c/.
    "88f6f96c2c1d7b61d7be3ede05df603f2174110b": {
        **_CATALOGS_AT_1A98AA83,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: _PRODUCT_TOPOLOGY_SCHEMA_CATALOG_AT_218057B0,
        _REPOSITORY_REGISTRY_CATALOG: _REPOSITORY_REGISTRY_CATALOG_AT_218057B0,
        _BINDING_CATALOG: _BINDING_CATALOG_AT_88F6F96C,
        _TECHNOLOGY_CAPABILITIES_CATALOG: _TECHNOLOGY_CAPABILITIES_AT_88F6F96C,
    },
    # 218057b0 (v3.62.0): the three catalogs 1a98aa83 changed keep their bytes.
    "218057b03a76f7af51cf51f5cc647831b1de772e": {
        **_CATALOGS_AT_1A98AA83,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG: _PRODUCT_TOPOLOGY_SCHEMA_CATALOG_AT_218057B0,
        _REPOSITORY_REGISTRY_CATALOG: _REPOSITORY_REGISTRY_CATALOG_AT_218057B0,
        _BINDING_CATALOG: _BINDING_CATALOG_AT_218057B0,
        COMPILATION_PROFILES: COMPILATION_PROFILES_AT_1A98AA83[:3],
    },
    # 1a98aa83 (v3.63.0).
    "1a98aa83a5c71492ea8a5746ebea63de0495783b": {
        **_CATALOGS_AT_1A98AA83,
        COMPILATION_PROFILES: COMPILATION_PROFILES_AT_1A98AA83[:3],
    },
    # bd9cf664 (v3.64.0).
    "bd9cf6641f8cd11837c5abce220381539e862227": {
        **_CATALOGS_AT_BD9CF664,
        COMPILATION_PROFILES: COMPILATION_PROFILES_AT_BD9CF664[:3],
    },
    # 6f4ab2cf (v3.66.0).
    "6f4ab2cfd6956353335612ba3ede6789233ff58d": {
        _BINDING_CATALOG: _BINDING_CATALOG_AT_6F4AB2CF,
    },
    # 4926bd02 (v3.67.0), the pin before this one: every catalog has the bytes it has now.
    "4926bd02f15716e07e472630a59b0eded081c198": {},
}

# Catalogs a historical replay revision never resolves, because this compiler first pinned them at
# a later revision. A replay lock carries no such source; one that names it anyway (for example the
# current bytes relabelled with a historical revision) resolves nothing, so a replay keeps exactly
# the outputs it had when its revision was current. The pattern-derivation loader replays its own two
# catalogs where they are byte-identical (passes/pattern_port_obligations.py REPLAY_REVISIONS); what
# it derives is evidence beside the build, never one of those outputs.
# The stage catalogs have a second reader, the stage
# loader, which does load them from a lock coherent at 88f6f96c, where their bytes are identical
# (engine/solver_profile.py SOLVER_PROFILE_REPLAY_REVISIONS). That gives stage verdicts, not outputs.
_FIRST_PINNED_AT_V3_66_0 = frozenset({_IMPLEMENTATION_IR_V4_SCHEMA_CATALOG})
_FIRST_PINNED_AT_V3_64_0 = frozenset(
    {_SERVICE_ARCHETYPE_CATALOG, _WEBSITE_ARCHETYPE_CATALOG}
)
_FIRST_PINNED_AT_V3_63_0 = frozenset(
    {
        _BEHAVIOR_CONTRACT_SCHEMA_CATALOG,
        _IMPLEMENTATION_IR_V3_SCHEMA_CATALOG,
        _STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG,
    }
)
_FIRST_PINNED_AT_V3_62_0 = frozenset(
    {
        _IMPLEMENTATION_IR_V2_SCHEMA_CATALOG,
        _LAW_IR_SCHEMA_CATALOG,
        _PORT_OBLIGATION_IR_SCHEMA_CATALOG,
        *SOLVER_PROFILE_CATALOG_PINS,
        *PATTERN_DERIVATION_CATALOG_PINS,
    }
)
_UNPINNED_AT: dict[str, frozenset[str]] = {
    "4926bd02f15716e07e472630a59b0eded081c198": frozenset(),
    "6f4ab2cfd6956353335612ba3ede6789233ff58d": frozenset(),
    "bd9cf6641f8cd11837c5abce220381539e862227": _FIRST_PINNED_AT_V3_66_0,
    "1a98aa83a5c71492ea8a5746ebea63de0495783b": _FIRST_PINNED_AT_V3_66_0
    | _FIRST_PINNED_AT_V3_64_0,
    "218057b03a76f7af51cf51f5cc647831b1de772e": _FIRST_PINNED_AT_V3_66_0
    | _FIRST_PINNED_AT_V3_64_0
    | _FIRST_PINNED_AT_V3_63_0,
}
_REPLAY_UNPINNED_CATALOGS = {
    revision: _UNPINNED_AT.get(
        revision,
        _FIRST_PINNED_AT_V3_66_0
        | _FIRST_PINNED_AT_V3_64_0
        | _FIRST_PINNED_AT_V3_63_0
        | _FIRST_PINNED_AT_V3_62_0,
    )
    for revision in _HISTORICAL_REPLAY_CATALOG_PINS
}


def _catalog_pins_for_revision(revision: str) -> dict | None:
    """Catalog coordinates for a lock's ``source_revision``, or None when the revision is unknown."""
    if revision == _CANONICAL_AUTHORITY_REVISION:
        return _CANONICAL_CATALOG_PINS
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS.get(revision)
    if overrides is None:
        return None
    unpinned = _REPLAY_UNPINNED_CATALOGS.get(revision, frozenset())
    return {
        name: pin
        for name, pin in {**_CANONICAL_CATALOG_PINS, **overrides}.items()
        if name not in unpinned
    }


# ``provenance`` key of a ProductManifest that was resolved against compiled packages.
_CONSUMED_PACKAGES = "consumed_packages"

# ProductManifest sections carried exactly when the source topology declares them
# (product_manifest.schema.yaml, v3.29.0).
_MANIFEST_DECLARED_SECTIONS = ("interfaces", "effects")
# The sections a product of a kind that requires an authentication contract carries as well: Stage 14 and
# the service binding read ``security.authentication_contract_refs`` and the declared health and readiness
# contracts from the manifest (docs/adr/0030). The manifest of every other kind is unchanged, and so is a
# replay at a revision without the ImplementationIR v4 that carries them.
_SIGN_IN_KIND_REQUIREMENT = "declared_authentication_contract"
_MANIFEST_SERVICE_SECTIONS = ("security", "runtime")
_IMPLEMENTATION_AUTHORITY_CATALOGS = (
    _BINDING_CATALOG,
    _IMPLEMENTATION_IR_SCHEMA_CATALOG,
    _TECHNOLOGY_CAPABILITIES_CATALOG,
)


def _git_blob_sha(raw: bytes) -> str:
    # Git blob identity is SHA-1 by the git object format ("blob <len>\0" +
    # content); this reproduces git's own name for the bytes and is not a
    # cryptographic signature (usedforsecurity=False).
    return hashlib.sha1(  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


def _lock_source_revision(lock: dict) -> str | None:
    """The one ``source_revision`` every consumed catalog of *lock* is bound at, else None.

    Revision coherence: a lock resolves only when every one of its ``current_global_sources`` that
    is bound to a canonical revision (carries ``source_revision``) names the same non-empty
    revision. Sources that carry no ``source_revision`` are not revision-bound and do not count;
    a pinned catalog among them resolves nothing anyway (see :func:`_pinned_catalog`). A lock with
    no revision-bound source, a malformed revision, or catalogs at different revisions (for example
    one catalog at a historical revision and the rest at the current one) has no single revision
    and resolves no catalog on any path.
    """
    authority = lock.get("authority")
    sources = (
        authority.get("current_global_sources") if isinstance(authority, dict) else None
    )
    if not isinstance(sources, dict):
        return None
    revisions = set()
    for source in sources.values():
        if not isinstance(source, dict) or source.get("source_revision") is None:
            continue
        revision = source["source_revision"]
        if not isinstance(revision, str) or not revision:
            return None
        revisions.add(revision)
    return revisions.pop() if len(revisions) == 1 else None


def _pinned_catalog(lock: dict, lock_root: Path, name: Any) -> dict | None:
    """The catalog *lock* pins under *name*, or None when it does not resolve."""
    return _load_pinned_catalog(lock, lock_root, name)[0]


def _load_pinned_catalog(
    lock: dict, lock_root: Path, name: Any
) -> tuple[dict | None, str | None]:
    """The catalog *lock* pins under *name*, or None with the problem that keeps it from resolving."""
    if not isinstance(name, str):
        return None, "catalog_not_pinned_in_lock"
    source = (lock.get("authority", {}).get("current_global_sources", {}) or {}).get(
        name, {}
    ) or {}
    if not isinstance(source, dict) or not source:
        return None, "catalog_not_pinned_in_lock"
    source_revision = source.get("source_revision")
    if not isinstance(source_revision, str) or not source_revision:
        return None, "catalog_not_bound_at_the_admitted_authority_revision"
    # Never mixed: a catalog at the current revision is current authority on its own (a stale or
    # foreign sibling is refused individually); a catalog at any other revision is a historical
    # replay and resolves only when the whole lock is coherent at that one revision.
    if (
        source_revision != _CANONICAL_AUTHORITY_REVISION
        and source_revision != _lock_source_revision(lock)
    ):
        return None, "lock_sources_are_bound_at_mixed_revisions"
    pin = (_catalog_pins_for_revision(source_revision) or {}).get(name)
    if pin is None:
        return None, "catalog_not_bound_at_the_admitted_authority_revision"
    artifact_id, blob_sha, semantic_digest = pin
    path = source.get("path")
    if (
        source.get("blob_sha") != blob_sha
        or source.get("semantic_digest") != semantic_digest
    ):
        return None, "catalog_coordinates_differ_from_the_compiler_pin"
    if not isinstance(path, str) or not path.strip():
        return None, "catalog_path_missing"
    resolved_path = Path(path)
    if not resolved_path.is_absolute():
        resolved_path = lock_root / resolved_path
    try:
        raw = resolved_path.read_bytes()
        loaded = load_document(resolved_path)
    except (OSError, SemanticCompilerError):
        return None, "catalog_bytes_unreadable"
    document = loaded.document
    if _git_blob_sha(raw) != blob_sha or digest(document) != semantic_digest:
        return None, "catalog_bytes_differ_from_the_pin"
    if (
        not isinstance(document, dict)
        or document.get("artifact_id") != artifact_id
        or document.get("canonical") is not True
    ):
        return None, "catalog_identity_differs_from_the_pin"
    return document, None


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
        if entry is None:
            return False
        extends = entry.get("extends", [])
        if not (extends == [] or _str_list(extends)):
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


def _kind_coherent(
    kind_entry: dict | None, consumption: dict, deployment: dict
) -> bool:
    """Declared consumption and deployment equal the governing kind law, which the topology does not forbid."""
    return (
        kind_entry is not None
        and consumption.get("model") == kind_entry["consumption_model"]
        and deployment.get("model") == kind_entry["deployment_model"]
        and f"{kind_entry['consumption_model']}_as_canonical_consumption"
        not in (consumption.get("forbidden_consumption_modes") or [])
    )


def _missing_kind_declarations(kind_requires: set[str], topology: dict) -> list[str]:
    """What a kind that operates its own endpoint must declare and *topology* does not (v3.64.0).

    Read from the kind's own ``requires``, never from its name: a declared operated endpoint needs an
    entry mode, and a declared authentication contract must be one the topology lists under
    ``contracts``. The schema's other rules of kind ``service`` need a text the topology does not hold.
    """

    def declared(section: str, field: str) -> Any:
        return (topology.get(section) or {}).get(field)

    missing = []
    modes = declared("consumption", "public_entry_modes")
    if "declared_operated_endpoint" in kind_requires and not (
        _str_list(modes) and modes
    ):
        missing.append("consumption.public_entry_modes")
    if _SIGN_IN_KIND_REQUIREMENT in kind_requires:
        refs = _ref_set(declared("security", "authentication_contract_refs"))
        named = {
            ref
            for group in (topology.get("contracts") or {}).values()
            for ref in (group if isinstance(group, list) else ())
            if isinstance(ref, str)
        }
        if not refs or not refs <= named:
            missing.append("security.authentication_contract_refs")
    return missing


# product_kinds.yaml#kind_exception_model.binding_requires, each implemented exactly once in
# _bind_kind_exception. The release floor is recognized but not evaluated here: it is a product-kind
# release obligation enforced at product release admission through l9.contract/product-release@1
# (product_topology.schema.yaml#kind_resolution.exception_rule), never by ProductManifest
# compilation. A binding requirement the catalog declares that is not in either set is an obligation
# this compiler does not implement, so the claim fails closed under that requirement's own name.
_EXCEPTION_ID_REQUIREMENT = (
    "topology_declares_kind_exception_ref_equal_to_the_exception_id"
)
_EXCEPTION_CATALOG_REQUIREMENT = "exception_catalog_is_exactly_the_admitted_set"
_EXCEPTION_STATUS_REQUIREMENT = "exception_status_is_admitted"
_EXCEPTION_OWNER_REQUIREMENT = "exception_authority_owner_is_the_product_kind_owner"
_EXCEPTION_KIND_REQUIREMENT = "exception_kind_equals_declared_product_kind"
_EXCEPTION_PRODUCT_REQUIREMENT = "subject_product_ref_equals_declared_product_id"
_EXCEPTION_CANONICAL_REPOSITORY_REQUIREMENT = (
    "subject_canonical_repository_equals_declared_identity_canonical_repository"
)
_EXCEPTION_ARCHETYPE_REQUIREMENT = (
    "subject_archetype_ref_equals_declared_product_archetype_ref"
)
_EXCEPTION_REGISTRY_REQUIREMENT = "subject_repository_ref_resolves_to_a_current_repository_registry_entry_with_the_same_coordinate"
_EXCEPTION_RELEASE_FLOOR_REQUIREMENT = (
    "release_admitted_under_the_claim_is_at_or_after_subject_applies_from_release"
)
_EXCEPTION_BINDING_REQUIREMENTS = frozenset(
    {
        _EXCEPTION_ID_REQUIREMENT,
        _EXCEPTION_CATALOG_REQUIREMENT,
        _EXCEPTION_STATUS_REQUIREMENT,
        _EXCEPTION_OWNER_REQUIREMENT,
        _EXCEPTION_KIND_REQUIREMENT,
        _EXCEPTION_PRODUCT_REQUIREMENT,
        _EXCEPTION_CANONICAL_REPOSITORY_REQUIREMENT,
        _EXCEPTION_ARCHETYPE_REQUIREMENT,
        _EXCEPTION_REGISTRY_REQUIREMENT,
    }
)
# kind_exception_model.rules this compiler enforces, named exactly as the catalog states them.
_EXCEPTION_MALFORMED = (
    "malformed_unadmitted_or_unbound_exception_claim_is_invalid_not_ignored"
)
_EXCEPTION_ENUMERATED_ONLY = "exception_displaces_only_its_enumerated_obligations"
_EXCEPTION_UNDISPLACED_RETAINED = (
    "undisplaced_kind_archetype_and_global_obligations_remain_in_force"
)
_EXCEPTION_PROTECTED = "exception_never_relaxes_security_attribution_isolation_authorization_provenance_or_admission"
# product_kinds.yaml#kinds.dependency.requires: the kind obligation a local contract catalog's declared
# consumer-runtime coupling realizes.
_CONSUMER_PROCESS_LIFECYCLE = "consumer_owned_process_lifecycle"


def _registry_binds_subject(
    registry: dict | None, repository_ref: Any, canonical_repository: Any
) -> bool:
    """The subject's repository_ref names exactly one current registry entry whose coordinate is the subject's repository."""
    if (
        registry is None
        or not _explicit_ref(repository_ref)
        or not _explicit_ref(canonical_repository)
    ):
        return False
    entries = registry.get("repositories")
    if not isinstance(entries, list):
        return False
    matches = [
        entry
        for entry in entries
        if isinstance(entry, dict) and entry.get("id") == repository_ref
    ]
    if len(matches) != 1:
        return False
    coordinate = matches[0].get("coordinate")
    return (
        matches[0].get("lifecycle") == "current"
        and isinstance(coordinate, dict)
        and _explicit_ref(coordinate.get("organization"))
        and _explicit_ref(coordinate.get("repository"))
        and f"{coordinate['organization']}/{coordinate['repository']}"
        == canonical_repository
    )


def _exception_shape_valid(entry: dict, model: dict) -> bool:
    """The claimed exception and its model carry every coordinate enforcement reads, each well formed."""
    models = entry.get("effective_models")
    departures = entry.get("departures")
    identity = entry.get("identity", {})
    subject = entry.get("subject")
    return (
        isinstance(models, dict)
        and _explicit_ref(models.get("consumption_model"))
        and _explicit_ref(models.get("deployment_model"))
        and isinstance(departures, list)
        and bool(departures)
        and all(
            isinstance(item, dict)
            and _explicit_ref(item.get("displaces"))
            and _explicit_ref(item.get("replacement"))
            for item in departures
        )
        and _str_list(entry.get("retained_requirements"))
        and _str_list(entry.get("retained_prohibitions"))
        and isinstance(identity, dict)
        and (
            "identity_dimensions" not in identity
            or _str_list(identity["identity_dimensions"])
        )
        and isinstance(subject, dict)
        # The release floor is carried for release admission; it must be explicit even though
        # ProductManifest compilation does not evaluate it.
        and _explicit_ref(subject.get("applies_from_release"))
        and _str_list(model.get("protected_requirements"))
        and _str_list(model.get("protected_prohibitions"))
    )


def _bind_kind_exception(
    claim: Any,
    product: dict,
    identity: dict,
    kind_entry: dict | None,
    kinds_catalog: dict | None,
    registry: dict | None,
) -> tuple[dict | None, list[str]]:
    """Bind a declared product-kind exception claim exactly, or name every requirement it fails.

    Returns the identified, well-formed exception entry (None when the claim identifies none or the
    entry is malformed) and the failed binding requirements and kind_exception_model rules, named as
    the canonical catalog names them. The claim binds only when the failure list is empty. Nothing
    is inferred: an exception never changes the kind, archetype or archetype catalog, and every kind
    obligation it does not enumerate must be retained.
    """
    if not _explicit_ref(claim):
        return None, [_EXCEPTION_MALFORMED, _EXCEPTION_ID_REQUIREMENT]
    model = (kinds_catalog or {}).get("kind_exception_model")
    entries = (kinds_catalog or {}).get("kind_exceptions")
    requirements = model.get("binding_requires") if isinstance(model, dict) else None
    if (
        not isinstance(model, dict)
        or not isinstance(entries, list)
        or not isinstance(requirements, list)
        or not _str_list(requirements)
    ):
        return None, [_EXCEPTION_MALFORMED]
    failures = [
        item
        for item in requirements
        if item not in _EXCEPTION_BINDING_REQUIREMENTS
        and item != _EXCEPTION_RELEASE_FLOOR_REQUIREMENT
    ]
    ids = [item.get("id") if isinstance(item, dict) else None for item in entries]
    if not (
        all(_explicit_ref(item) for item in ids)
        and len(ids) == len(set(map(str, ids)))
        and all(
            isinstance(item, dict) and item.get("status") == "admitted"
            for item in entries
        )
    ):
        failures.append(_EXCEPTION_CATALOG_REQUIREMENT)
    matches = [
        item for item in entries if isinstance(item, dict) and item.get("id") == claim
    ]
    if len(matches) != 1:
        return None, [*failures, _EXCEPTION_ID_REQUIREMENT]
    entry = matches[0]
    if not _exception_shape_valid(entry, model):
        return None, [*failures, _EXCEPTION_MALFORMED]
    if entry.get("status") != "admitted":
        failures.append(_EXCEPTION_STATUS_REQUIREMENT)
    owner = (entry.get("authority") or {}).get("owner")
    if not (
        _explicit_ref(owner)
        and owner == ((kinds_catalog or {}).get("authority") or {}).get("owner")
        and owner == model.get("admission_authority")
    ):
        failures.append(_EXCEPTION_OWNER_REQUIREMENT)
    if kind_entry is None or entry.get("kind") != product.get("kind"):
        failures.append(_EXCEPTION_KIND_REQUIREMENT)
    subject = entry["subject"]
    if not (
        _explicit_ref(subject.get("product_ref"))
        and subject["product_ref"] == product.get("id")
    ):
        failures.append(_EXCEPTION_PRODUCT_REQUIREMENT)
    if not (
        _explicit_ref(subject.get("canonical_repository"))
        and subject["canonical_repository"] == identity.get("canonical_repository")
    ):
        failures.append(_EXCEPTION_CANONICAL_REPOSITORY_REQUIREMENT)
    if not (
        _explicit_ref(subject.get("archetype_ref"))
        and subject["archetype_ref"] == product.get("archetype_ref")
    ):
        failures.append(_EXCEPTION_ARCHETYPE_REQUIREMENT)
    if not _registry_binds_subject(
        registry, subject.get("repository_ref"), subject.get("canonical_repository")
    ):
        failures.append(_EXCEPTION_REGISTRY_REQUIREMENT)
    if kind_entry is not None:
        failures.extend(_exception_displacement_failures(entry, model, kind_entry))
    return entry, failures


def _exception_displacements(entry: dict, kind: str) -> tuple[set[str], str]:
    prefix = f"{_PRODUCT_KIND_CATALOG}#kinds.{kind}."
    return {item["displaces"] for item in entry["departures"]}, prefix


def _exception_displacement_failures(
    entry: dict, model: dict, kind_entry: dict
) -> list[str]:
    """Every departure from kind law is enumerated, every other kind obligation is retained, and no protected obligation is relaxed."""
    failures: list[str] = []
    displaced, prefix = _exception_displacements(entry, str(entry.get("kind")))
    effective = entry["effective_models"]
    replaced = [
        ("consumption_model", effective["consumption_model"]),
        ("deployment_model", effective["deployment_model"]),
    ]
    dimensions = entry["identity"].get("identity_dimensions")
    if dimensions is not None:
        replaced.append(("identity_dimensions", dimensions))
    forbidden_mode = f"{effective['consumption_model']}_as_canonical_consumption"
    if any(
        value != kind_entry.get(field) and prefix + field not in displaced
        for field, value in replaced
    ) or (
        forbidden_mode in (kind_entry.get("forbidden") or [])
        and prefix + "forbidden." + forbidden_mode not in displaced
    ):
        failures.append(_EXCEPTION_ENUMERATED_ONLY)
    retained_requirements = set(entry["retained_requirements"])
    retained_prohibitions = set(entry["retained_prohibitions"])
    if not (
        all(
            item in retained_requirements or prefix + "requires." + item in displaced
            for item in kind_entry["requires"]
        )
        and all(
            item in retained_prohibitions or prefix + "forbidden." + item in displaced
            for item in kind_entry.get("forbidden") or []
        )
        and set(kind_entry["required_patterns"]) <= retained_requirements
    ):
        failures.append(_EXCEPTION_UNDISPLACED_RETAINED)
    protected = set(model["protected_requirements"]) | set(
        model["protected_prohibitions"]
    )
    if not (
        set(model["protected_requirements"]) <= retained_requirements
        and set(model["protected_prohibitions"]) <= retained_prohibitions
        and not any(path.rsplit(".", 1)[-1] in protected for path in displaced)
    ):
        failures.append(_EXCEPTION_PROTECTED)
    return failures


def _apply_kind_exception(kind_entry: dict, entry: dict) -> dict:
    """The governing kind law under an exception: its enumerated replacements, every other obligation unchanged."""
    displaced, prefix = _exception_displacements(entry, str(entry.get("kind")))
    effective = dict(kind_entry)
    effective["consumption_model"] = entry["effective_models"]["consumption_model"]
    effective["deployment_model"] = entry["effective_models"]["deployment_model"]
    dimensions = entry["identity"].get("identity_dimensions")
    if dimensions is not None:
        effective["identity_dimensions"] = list(dimensions)
    effective["requires"] = [
        item
        for item in kind_entry["requires"]
        if prefix + "requires." + item not in displaced
    ]
    effective["forbidden"] = [
        item
        for item in kind_entry.get("forbidden") or []
        if prefix + "forbidden." + item not in displaced
    ]
    return effective


def _exception_topology_declarations_met(entry: dict, topology: dict) -> bool:
    """A topology declaration the exception requires (hosted service admission) is present in the topology."""
    hosted = entry.get("hosted_service_admission")
    if hosted is None:
        return True
    declaration = (
        hosted.get("topology_declaration") if isinstance(hosted, dict) else None
    )
    if declaration is None:
        return isinstance(hosted, dict)
    field = declaration.get("field") if isinstance(declaration, dict) else None
    required = declaration.get("requires") if isinstance(declaration, dict) else None
    if not (_explicit_ref(field) and _explicit_ref(required)):
        return False
    value: Any = topology
    for part in field.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return _str_list(value) and required in value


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


def _explicit_ref(value: Any) -> TypeGuard[str]:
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
    # jsonschema returns `default` verbatim when the $schema dialect is not a known
    # meta-schema (validators.validator_for); None is that sentinel here, which the
    # stub's `type[Validator] | Unset` annotation does not admit.
    validator = (
        validator_for(document, default=None)  # type: ignore[arg-type]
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

    Identities come from the target's declared authoritative sources only: catalog ids, JSON Schema
    ``$id``s, and every declared ``coordinate`` (raw-bytes digest). Fails closed (None) when
    the declaring structure is malformed, when a declared source is missing or escapes the repository
    root, when a source cannot be parsed, when a schema claiming an identity is malformed, or when
    two sources claim one identity with different content. Path order never decides precedence.
    The content digests make the resolved closure digest-bound: a material change to a target-owned
    contract under an unchanged identity changes the closure, so the ProductManifest cannot stay current.
    """
    entries = _authoritative_source_entries(repository)
    if entries is None:
        return None
    index: dict[str, str] = {}
    claimed_by: dict[str, int] = {}  # identity -> index of the first declaring entry
    for position, entry in enumerate(entries):
        declared = entry.get("path") if isinstance(entry, dict) else None
        files = _confined_source_files(declared, repo_root)
        if files is None:
            return None
        for path in files:
            try:
                identities = _document_contract_identities(load_document(path).document)
            # Unreadable or malformed (SemanticCompilerError), or values with no canonical JSON form
            # (a YAML date or a non-finite float makes digest() raise TypeError or ValueError, a
            # self-referential alias RecursionError): the source declares no usable identity.
            except (
                OSError,
                SemanticCompilerError,
                TypeError,
                ValueError,
                RecursionError,
            ):
                return None
            if identities is None:
                return None
            for identity, content in identities.items():
                if index.setdefault(identity, content) != content:
                    return None
                claimed_by.setdefault(identity, position)
    # Coordinator ruling (gap 1): every single-file source surface declaring a `coordinate` is a
    # target-owned identity bound by its raw bytes; one unresolvable coordinate fails the index.
    coordinates, refusals = coordinate_contract_index(repository, repo_root)
    if refusals:
        return None
    for identity, content in coordinates.items():
        position = next(
            i
            for i, e in enumerate(entries)
            if isinstance(e, dict) and e.get("coordinate") == identity
        )
        if identity in claimed_by:
            # T5-B(1): the entry's own $id keeps its semantic digest; another entry claiming the
            # same identity is a conflict and fails closed.
            if claimed_by[identity] != position:
                return None
            continue
        index[identity] = content
    return index


def target_contract_index(repository: dict, repo_root: Path) -> dict[str, str] | None:
    """Public view of the target-contract index (None when it fails closed)."""
    return _target_contract_index(repository, repo_root)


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


def _declared_entries(section: Any, groups: tuple[str, ...]) -> int:
    declared = section if isinstance(section, dict) else {}
    return sum(len(v) for g in groups if isinstance(v := declared.get(g), list))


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
        # `ok` already implies an explicit (str) identity; the isinstance only
        # narrows the type for the checker and never changes the outcome.
        if ok and isinstance(identity, str):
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


def _product_topology_schema_valid(topology: dict, lock: dict, lock_root: Path) -> bool:
    # The schema is verified exactly like every other consumed catalog: its own bytes, its
    # semantic digest, its artifact identity and its canonical revision.
    schema = _pinned_catalog(lock, lock_root, _PRODUCT_TOPOLOGY_SCHEMA_CATALOG)
    if schema is None:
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


def _declared_target_binding_refs(topology: Mapping[str, Any]) -> dict[str, Any]:
    """``{"build": {"target_binding_refs": ...}}`` when the topology declares it, else nothing."""
    build = topology.get("build")
    if not isinstance(build, Mapping) or "target_binding_refs" not in build:
        return {}
    return {
        "build": {"target_binding_refs": copy.deepcopy(build["target_binding_refs"])}
    }


@dataclass(frozen=True)
class ProductBuild:
    product_topology_ir: dict
    repository_ir: dict
    workflow_ir: dict
    product_manifest: dict
    resolved: bool
    unresolved: tuple[Any, ...]
    # SCE-09 P1: the target-contract index this build already computed (_target_contract_index
    # over the same repository document and root), so a caller holding the build does not
    # rebuild it. None is a real value (the index failed closed); ``target_contract_index_known``
    # says whether the field was filled at all. Excluded from equality: derived, not identity.
    target_contract_index: dict[str, str] | None = dataclass_field(
        default=None, compare=False
    )
    target_contract_index_known: bool = dataclass_field(default=False, compare=False)
    # MI-ACTIVATION A1/A2: one verdict per canonical product-build stage, each naming the solver
    # the admitted profile projects for it. Evidence beside the build, never part of the
    # ProductManifest or its gate; excluded from equality.
    stage_verdicts: tuple[StageVerdict, ...] = dataclass_field(
        default=(), compare=False
    )
    # MI-ACTIVATION-CLOSURE MIC-D-ENF: how the mandatory stage verdicts bear on qualification
    # (``StageResolution.record``): ``qualified`` only when every mandatory stage passed; every
    # non-pass mandatory stage with its result and unknown_reason. Evidence beside the build, never
    # ProductManifest content; excluded from equality. ``resolved`` already reflects the blocking
    # stages.
    stage_qualification: Mapping[str, Any] = dataclass_field(
        default_factory=dict, compare=False
    )
    # Stages 8 and 12: the status of each and every reason of a refusal. Evidence beside the manifest, which
    # names a compilation only when there is one; excluded from equality.
    conformance_stages: Mapping[str, Any] = dataclass_field(
        default_factory=dict, compare=False
    )
    # adapter_ref -> how the composition it declares was judged against the compiled packages given to this
    # build (docs/adr/0031). Stage 14 and every revalidation read it from here.
    adapter_compositions: Mapping[str, Composed] = dataclass_field(
        default_factory=dict, compare=False
    )
    # ADR-0017: the obligations of the selected patterns (the admitted l9.port-obligation-ir/v1, what
    # is placed on a port or adapter and what is residual), and the per-entry provider judgements
    # Stage 11 reports. ``topology_inputs_label`` is the pending-admission label, present only when
    # the gated candidate fields were read. Evidence beside the build, excluded from equality.
    pattern_obligations: Mapping[str, Any] = dataclass_field(
        default_factory=dict, compare=False
    )
    provider_compatibility: Mapping[str, Any] = dataclass_field(
        default_factory=dict, compare=False
    )
    topology_inputs_label: Mapping[str, Any] | None = dataclass_field(
        default=None, compare=False
    )
    # ADR-0013: the WorkflowSpec lowered to the compiler-internal pass-pipeline / state IR
    # (``passes/workflow_lowering.py``). No admitted schema licenses that form, so it is held
    # beside the build like the stage verdicts and is never written by ``write_product_build`` nor
    # copied into the ProductManifest or any IR. Stage 14 reports its residual obligations in its
    # own compiler-owned document. Excluded from equality.
    workflow_lowering: Mapping[str, Any] | None = dataclass_field(
        default=None, compare=False
    )


def _missing_declaration_input(path: Any, input_name: str) -> UnsatisfiedPrecondition:
    """The typed refusal for one missing or unreadable declaration input (SCE-GDR-01 F2).

    The same failure and diagnostics shape the CLI already uses for missing node inputs
    (``cli._require_node_inputs``): ``UNSATISFIED_PRECONDITION`` with ``missing`` and ``inputs``.
    """
    label = str(path)
    return UnsatisfiedPrecondition(
        "required declaration inputs are missing: " + label,
        diagnostics={"missing": [label], "inputs": {input_name: label}},
    )


def _require_declaration_input(path: Any, input_name: str) -> None:
    """Refuse a missing or unreadable declaration input as a typed failure, never a traceback.

    A missing file, a directory in its place, or a file that cannot be read all refuse the same way.
    """
    candidate = Path(path)
    if not candidate.is_file() or not os.access(candidate, os.R_OK):
        raise _missing_declaration_input(path, input_name)


def _normalized(path, input_name: str = "declaration_input"):
    _require_declaration_input(path, input_name)
    try:
        loaded = load_document(path)
    except OSError as exc:
        # The file vanished or became unreadable between the check and the read.
        raise _missing_declaration_input(path, input_name) from exc
    require_unrepeated_keys(path, input_name.replace("_", " "))
    validate_seed(loaded.document)
    return loaded, loaded.document


def _material_unknowns(source: str, document: dict) -> list[str]:
    return [
        f"{source}: {item}"
        for item in (document.get("unknowns", {}).get("material", []) or [])
    ]


def _material_unknown_records(source: str, document: dict) -> list[dict[str, Any]]:
    """Every material unknown as the record a later stage needs in order to judge it.

    ``entry`` is the exact ``unresolved`` string :func:`_material_unknowns` emits for the same
    item, so a build gate can prove each record explains one gap and no gap is left unexplained.
    ``blocks`` is carried verbatim and never interpreted or defaulted here: a string-form unknown,
    or a mapping without ``blocks``, gets no ``blocks`` key at all, because the source supplied no
    stage evidence and an empty list would read as "blocks nothing". Admission is unchanged --
    ``unresolved_hard_semantic_gaps_empty`` still requires that none remain.
    """
    records: list[dict[str, Any]] = []
    for item in document.get("unknowns", {}).get("material", []) or []:
        record: dict[str, Any] = {"source": source, "entry": f"{source}: {item}"}
        if isinstance(item, Mapping):
            record["id"] = item.get("id")
            for key in ("subject", "status", "blocks"):
                if key in item:
                    record[key] = copy.deepcopy(item[key])
        else:
            record["id"] = None
        records.append(record)
    return records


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
    declared_boundary = doc.get("boundary")
    boundary = declared_boundary if isinstance(declared_boundary, dict) else {}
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
    complete = (
        complete
        and isinstance(algebra, dict)
        and all(
            isinstance(algebra.get(key), str) and bool(algebra.get(key, "").strip())
            for key in ("id", "revision", "semantic_owner")
        )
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


# ── W2-3: repository_structure_realized, structural evidence ────────────────────────────────────
# The predicate is compiler-local: the admitted resolved_manifest_gate (.github
# semantics/product_manifest.schema.yaml, resolved_manifest_gate.all_of) does not list it. A
# directory that exists proves nothing about realization, so each declared root must hold at
# least one regular file that is not a placeholder. The reasons are named, one per root.
_STRUCTURE_ROOT_GROUPS = ("semantic_roots", "implementation_roots", "validation_roots")
_KEEP_MARKERS = frozenset({".gitkeep", ".keep"})
_BYTECODE_DIR = "__pycache__"


def _is_placeholder(path: Path, data: bytes) -> bool:
    """A file that carries no realization: empty, a keep-marker, comment-only, or a Python
    module whose body is only a docstring, ``pass``, ``...`` or ``raise NotImplementedError``."""
    if path.name in _KEEP_MARKERS or not data.strip():
        return True
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False  # binary content is content
    if path.suffix == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return False  # unparsable source is not a placeholder; other gates judge it

        def trivial(node: ast.stmt) -> bool:
            if isinstance(node, ast.Pass):
                return True
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                return isinstance(node.value.value, str) or node.value.value is Ellipsis
            if isinstance(node, ast.Raise) and node.exc is not None:
                exc = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
                return isinstance(exc, ast.Name) and exc.id == "NotImplementedError"
            return False

        return all(trivial(node) for node in tree.body)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return all(line.startswith("#") for line in lines)


def _root_files(root: Path) -> list[Path]:
    """Regular files under *root* in path order; bytecode caches and non-regular entries skipped."""
    found: list[Path] = []
    for path in sorted(root.rglob("*")):
        if _BYTECODE_DIR in path.relative_to(root).parts:
            continue
        if path.is_file() and not path.is_symlink():
            found.append(path)
    return found


def declared_root_failures(
    repository: dict, repo_root: Path, *, product_authored_gate: Any = None
) -> list[str]:
    """Named structural failures of the declared roots, in declaration order; empty when realized.

    Per root, the first failing reason only: ``missing_root``, ``root_escapes_repository``,
    ``not_a_directory``, ``empty_root`` (no regular file), ``placeholder_only_root`` (every
    regular file is a placeholder) or ``unprovenanced_root``. Each is ``<reason>:<declared root>``.

    Provenance (CTO ruling c2): a content file is provenanced only when an existing compiler
    receipt in the repository attests it by path -- the node artifact manifest
    (``evidence/artifact-manifest.yaml``, read through :func:`_manifest_paths`: generated files,
    included bound sources, the pyproject). A product-owned residual file has no admitted
    classification record, so it stays unprovenanced (UNRESOLVED; owner ``Quantum-L9/.github``).
    No digest is compared (master ruling U-07): attestation is by path only.

    CNV-17 (``passes/product_authored_source.py``): once ``product_authored_source`` is admitted, or
    under its explicit *product_authored_gate* before then, a product-owned file is also provenanced
    by its own committed raw bytes at the commit bound to the topology digest. Unattested,
    untracked, modified or digest-mismatched files still fail ``unprovenanced_root``; every other
    reason is unchanged. Without admission or the gate, behaviour is exactly as above.
    """
    structure = repository.get("repository_structure", {}) or {}
    base = repo_root.resolve()
    attested = _attested_paths(repo_root)
    if product_authored_active(product_authored_gate):
        attested = attested | set(
            product_authored_records(
                repository,
                repo_root,
                _declared_root_files(structure, repo_root),
                attested,
            )
        )
    failures: list[str] = []
    for group in _STRUCTURE_ROOT_GROUPS:
        for rel in structure.get(group, []) or []:
            declared = str(rel)
            path = repo_root / declared
            if not path.exists():
                failures.append(f"missing_root:{declared}")
            elif not path.resolve().is_relative_to(base):
                failures.append(f"root_escapes_repository:{declared}")
            elif not path.is_dir():
                failures.append(f"not_a_directory:{declared}")
            else:
                files = _root_files(path)
                if not files:
                    failures.append(f"empty_root:{declared}")
                elif all(_is_placeholder(f, f.read_bytes()) for f in files):
                    failures.append(f"placeholder_only_root:{declared}")
                elif any(
                    f.relative_to(repo_root).as_posix() not in attested
                    for f in files
                    if f.name not in _KEEP_MARKERS
                ):
                    failures.append(f"unprovenanced_root:{declared}")
    return failures


def _declared_root_files(
    structure: dict, repo_root: Path
) -> list[tuple[str, str, list[Path]]]:
    """``(group, declared root, regular files)`` for every declared root that is a directory inside
    the repository, in judging order; the roots :func:`declared_root_failures` would read."""
    base = repo_root.resolve()
    found: list[tuple[str, str, list[Path]]] = []
    for group in _STRUCTURE_ROOT_GROUPS:
        roots = structure.get(group, []) or []
        for rel in roots if isinstance(roots, list) else []:
            path = repo_root / str(rel)
            if path.is_dir() and path.resolve().is_relative_to(base):
                found.append((group, str(rel), _root_files(path)))
    return found


def _attested_paths(repo_root: Path) -> set[str]:
    """Repository paths an existing compiler receipt in the repository attests; empty if none."""
    path = repo_root / _NODE_MANIFEST_FILE
    if not path.is_file() or path.is_symlink():
        return set()
    try:
        manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return set()
    return _manifest_paths(manifest) if isinstance(manifest, dict) else set()


# ─────────────────────────────────────────────────────────────────────────────
# Derived target-product authority locks
# ─────────────────────────────────────────────────────────────────────────────
#
# A target product's lock is derived, never authored: it records the exact canonical catalog
# coordinates the target's own declarations make applicable, observed at one immutable
# Quantum-L9/.github commit and verified against this compiler's pins. It binds observed authority;
# it never creates, admits or widens it. It uses the existing l9.semantic-compiler-authority-lock/v3
# structure and nothing the compiler's self-host lock assumes (an assumed-admitted bundle, the
# compiler's conformance profile, state boundary or repository ledgers, or historical authority).

_AUTHORITY_LOCK_SCHEMA = "l9.semantic-compiler-authority-lock/v3"
_CANONICAL_AUTHORITY_REPOSITORY = "Quantum-L9/.github"
_CANONICAL_CATALOG_ROOT = "semantics"
# Where a derived lock's verified catalog bytes are materialized, relative to the lock itself.
_DERIVED_LOCK_CATALOG_DIR = "authority"
_DERIVED_LOCK_KEYS = frozenset({"schema", "authority"})
# The one optional derived-lock key: per-class conformance profile bindings (ADR-0008).
_RESOLVED_CLOSURE_KEY = "resolved_product_closure"
_DERIVED_LOCK_AUTHORITY_KEYS = frozenset(
    {"repository", "baseline_revision", "effective_revision", "current_global_sources"}
)
_DERIVED_LOCK_SOURCE_KEYS = frozenset(
    {"blob_sha", "path", "semantic_digest", "source_revision"}
)


def _effective_authority_revision(revision: str) -> str:
    return f"{_CANONICAL_AUTHORITY_REPOSITORY}@{revision}"


def _revision_label_problem(lock: dict, label: Any) -> str | None:
    """Why *lock*'s revision labels may not stand over its catalogs' bytes, else None.

    The bytes decide; a label never grants authority. The labels are *label* (normally the lock's
    ``effective_revision``, judged by its part after the last ``@``) and the lock's
    ``baseline_revision``. With the lock's one source revision R (:func:`_lock_source_revision`):

    * a label that names a pinned revision (:func:`_names_pinned_revision`: canonical, or a
      stripped and lower-cased prefix of at least 7 characters) must name R itself;
    * a lock coherent at a historical pinned R resolves only when its ``effective_revision`` names
      R exactly (:func:`_names_revision_exactly`): canonical 40-hex or a lowercase prefix of at
      least 7 characters;
    * any other label (an unpinned revision, a non-revision label, an abbreviation shorter than 7
      characters) names no pinned revision and is accepted only over bytes coherent at the current
      pin, where the manifest's revision comes from the bytes (:func:`_byte_authority_revision`).

    Coherence of the bytes themselves (mixed or unpinned) is :func:`_lock_coherence_problem`.
    """
    source_revision = _lock_source_revision(lock)
    authority = lock.get("authority")
    claims = {
        "effective_revision": label.rpartition("@")[2]
        if isinstance(label, str) and "@" in label
        else None,
        "baseline_revision": authority.get("baseline_revision")
        if isinstance(authority, dict)
        else None,
    }
    for field, claimed in claims.items():
        named = _names_pinned_revision(claimed)
        if named is not None and named != source_revision:
            return (
                f"{field} names {named!r}; the catalogs are bound at "
                f"{source_revision!r}"
            )
    if (
        source_revision is not None
        and source_revision != _CANONICAL_AUTHORITY_REVISION
        and source_revision in _HISTORICAL_REPLAY_CATALOG_PINS
    ):
        for field, claimed in claims.items():
            if field == "baseline_revision" and claimed is None:
                continue
            if not _names_revision_exactly(claimed, source_revision):
                return (
                    f"a lock at historical revision {source_revision!r} resolves only under "
                    f"labels naming it exactly; {field} is {claimed!r}"
                )
    return None


def _byte_authority_revision(lock: dict, label: Any) -> Any:
    """The manifest's authority revision for a consumed, coherent lock whose labels passed.

    Always derived from the bytes: ``Quantum-L9/.github@<the lock's one pinned source revision>``,
    whatever the label says (an unpinned revision, a non-revision label, an abbreviation, another
    case). The label itself is never authority; compile_product keeps a differing one only in the
    non-authoritative ``declared_labels`` provenance field. A lock with no single pinned revision
    has no derivable revision and keeps *label* (it is refused elsewhere).
    """
    source_revision = _lock_source_revision(lock)
    if source_revision is None or _catalog_pins_for_revision(source_revision) is None:
        return label
    return _effective_authority_revision(source_revision)


# The shortest abbreviation that names a pinned revision. Shorter spellings name none and are
# accepted only over bytes coherent at the current pin (never over historical or mixed bytes).
_MIN_REVISION_ABBREVIATION = 7


def _names_pinned_revision(claimed: Any) -> str | None:
    """The pinned revision *claimed* names (exactly, or stripped/lower-cased 7+ prefix), else None."""
    if not isinstance(claimed, str):
        return None
    normalized = claimed.strip().lower()
    if len(normalized) < _MIN_REVISION_ABBREVIATION:
        return None
    for revision in (_CANONICAL_AUTHORITY_REVISION, *_HISTORICAL_REPLAY_CATALOG_PINS):
        if revision.startswith(normalized):
            return revision
    return None


def _names_revision_exactly(claimed: Any, revision: str) -> bool:
    """True when *claimed* is *revision* in canonical form or a lowercase prefix of 7+ of it."""
    return (
        isinstance(claimed, str)
        and len(claimed) >= _MIN_REVISION_ABBREVIATION
        and claimed == claimed.strip().lower()
        and revision.startswith(claimed)
    )


def _lock_coherence_problem(lock: dict) -> str | None:
    """Why *lock*'s bytes are not bound at one pinned revision, whatever its labels say, else None.

    A lock with revision-bound catalogs must carry one ``source_revision`` across all of them
    (:func:`_lock_source_revision`), and that revision must have a pin table. A mixed lock, or one
    at an unpinned revision, is refused on every path; labels cannot make it coherent.
    """
    authority = lock.get("authority")
    sources = (
        authority.get("current_global_sources") if isinstance(authority, dict) else None
    )
    if not isinstance(sources, dict) or not any(
        isinstance(source, dict) and source.get("source_revision") is not None
        for source in sources.values()
    ):
        return None
    source_revision = _lock_source_revision(lock)
    if source_revision is None or _catalog_pins_for_revision(source_revision) is None:
        return (
            "the lock's catalogs are not bound at one pinned revision: "
            f"{source_revision!r}"
        )
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Per-class conformance profile bindings (ADR-0008)
# ─────────────────────────────────────────────────────────────────────────────
#
# A product with several conformance classes declares one fixture profile per class (operator
# decision 2026-11-12: "one fixture profile per node class; CONFORMANCE owns their content"). The
# lock binds each declared profile ref to exactly one coordinate under
# ``resolved_product_closure.conformance_profiles``: the owning repository and revision, the class
# the profile document itself declares, the materialized path (inside the lock directory) and the
# raw-byte digest. The single ``conformance_profile`` binding stays the form for existing
# single-profile locks, unchanged. A lock never admits a profile. It says ``admitted`` only for one the
# ledger of the pinned release holds under exactly that digest (docs/adr/0035), and ``candidate_not_admitted``
# otherwise. The check does not believe it: a claim the release does not hold, or one in a lock of another
# revision, fails the coordinate. A lock that says less than the ledger is still a lock.

_CONFORMANCE_PROFILES_KEY = "conformance_profiles"
_CONFORMANCE_OWNER_REPOSITORY = "Quantum-L9/l9-conformance"
_CONFORMANCE_PROFILE_CATALOG = "catalog/INDEX.yaml"
# The owner's catalog root within its repository, and so the prefix of every catalog-relative
# ``path``: the repository root (catalog/ at the top, through e273995) or the installable package
# (l9_conformance/catalog/, from af00129). Exactly one must hold the catalog at the revision.
_CONFORMANCE_CATALOG_ROOTS = ("", "l9_conformance/")
_DERIVED_LOCK_PROFILE_DIR = "conformance"
_PROFILE_CANDIDATE = "candidate_not_admitted"
_PROFILE_ADMITTED = "admitted"
_PROFILE_LEDGER = "projection_profiles.yaml"
_PROFILE_BINDING_KEYS = frozenset(
    {
        "semantic_ref",
        "conformance_class",
        "owner_repository",
        "owner_revision",
        "path",
        "digest",
        "authority_status",
    }
)


@functools.cache
def _admitted_profiles() -> tuple[str, Mapping[str, str]]:
    """The git blob of the pinned release's profile ledger, and the digest it admits each profile at."""
    record = yaml.safe_load(
        (
            resources.files("l9_semantic_compiler")
            / "resources/conformance/ADMITTED_RELEASE.yaml"
        ).read_bytes()
    )
    if record["source"]["revision"] != _CANONICAL_AUTHORITY_REVISION:
        raise UnsatisfiedPrecondition(
            "the recorded release is not the one this compiler is pinned to",
            diagnostics={"recorded": record["source"]["revision"]},
        )
    ledger = record["conformance_profiles"]
    return ledger["git_blob_sha1"], ledger["admitted"]


def _profile_ledger(store: _GitObjectStore, tree: str) -> Mapping[str, str]:
    """The profiles the ledger at *tree* admits, which are exactly those this compiler records."""
    blob, admitted = _admitted_profiles()
    raw = _canonical_blob(store, tree, _PROFILE_LEDGER)
    if raw is None:
        raise UnresolvedReference(
            "conformance profile ledger absent at the authority revision",
            diagnostics={"catalog": _PROFILE_LEDGER},
        )
    document = load_document_bytes(_PROFILE_LEDGER, raw).document
    rows = document["source_classes"]["conformance_profiles"]["admitted_profiles"]
    held = {row["id"]: row["digest"] for row in rows}
    if _git_blob_sha(raw) != blob or held != admitted:
        raise RevisionMismatch(
            "the conformance profile ledger is not the one this compiler records",
            diagnostics={"catalog": _PROFILE_LEDGER, "expected_blob_sha": blob},
        )
    return held


def _profile_status(ref: str, digest_: str, admitted: Mapping[str, str]) -> str:
    return _PROFILE_ADMITTED if admitted.get(ref) == digest_ else _PROFILE_CANDIDATE


@dataclass(frozen=True)
class _ProfileBindings:
    """The verified per-class profile bindings of one lock against one topology."""

    resolved: list[dict[str, Any]]
    paths: list[Any]
    coordinate_bound: bool
    artifact_current: bool


def _profile_bindings(
    bindings: Any,
    *,
    lock_root: Path,
    topology_profiles: Sequence[Any],
    topology_classes: Sequence[Any],
    source_revision: str | None,
) -> _ProfileBindings:
    """Verify ``conformance_profiles`` coordinates and their materialized bytes.

    Coordinates are bound only when every entry has exactly the binding keys, the refs are unique
    and equal the topology's ``profile_refs``, the classes are unique and (when the topology
    declares ``required_classes``) equal them, every path stays inside the lock directory, and no
    entry claims an admission the pinned release does not hold (*source_revision* is the lock's). Artifacts are current only when every file
    exists, its raw-byte digest equals the bound digest, and the document's own ``id`` and
    ``conformance_class`` equal the binding's.
    """
    entries = bindings if isinstance(bindings, list) else []
    shaped = [
        e
        for e in entries
        if isinstance(e, dict)
        and set(e) == _PROFILE_BINDING_KEYS
        and all(isinstance(e[k], str) and e[k].strip() for k in _PROFILE_BINDING_KEYS)
    ]
    admitted = (
        _admitted_profiles()[1]
        if source_revision == _CANONICAL_AUTHORITY_REVISION
        else {}
    )
    refs = [e["semantic_ref"] for e in shaped]
    classes = [e["conformance_class"] for e in shaped]
    declared_classes = [c for c in topology_classes if isinstance(c, str)]
    paths_inside = all(
        not Path(e["path"]).is_absolute() and _inside(lock_root / e["path"], lock_root)
        for e in shaped
    )
    coordinate_bound = (
        bool(entries)
        and len(shaped) == len(entries)
        and all(_explicit_ref(r) for r in refs)
        and len(set(refs)) == len(refs)
        and set(refs) == {r for r in topology_profiles if isinstance(r, str)}
        and len(set(classes)) == len(classes)
        and (not declared_classes or set(classes) == set(declared_classes))
        and all(
            e["authority_status"]
            in (
                _PROFILE_CANDIDATE,
                _profile_status(e["semantic_ref"], e["digest"], admitted),
            )
            for e in shaped
        )
        and paths_inside
    )
    order = {c: i for i, c in enumerate(declared_classes)}
    resolved: list[dict[str, Any]] = []
    artifact_current = coordinate_bound
    for entry in sorted(
        shaped,
        key=lambda e: (
            order.get(e["conformance_class"], len(order)),
            e["semantic_ref"],
        ),
    ):
        observed = None
        path = lock_root / entry["path"]
        if paths_inside and path.is_file():
            try:
                loaded = load_document(path)
            except (OSError, SemanticCompilerError, yaml.YAMLError):
                loaded = None
            document = loaded.document if loaded is not None else None
            if (
                loaded is not None
                and isinstance(document, dict)
                and document.get("id") == entry["semantic_ref"]
                and document.get("conformance_class") == entry["conformance_class"]
            ):
                observed = loaded.digest
        artifact_current = artifact_current and observed == entry["digest"]
        resolved.append(
            {
                "semantic_ref": entry["semantic_ref"],
                "conformance_class": entry["conformance_class"],
                "owner_repository": entry["owner_repository"],
                "owner_revision": entry["owner_revision"],
                "profile_digest": observed,
                # Only what the check above accepted; anything else is no admission.
                "authority_status": entry["authority_status"]
                if coordinate_bound
                else _PROFILE_CANDIDATE,
            }
        )
    return _ProfileBindings(
        resolved=resolved,
        paths=[e.get("path") for e in entries if isinstance(e, dict)],
        coordinate_bound=coordinate_bound,
        artifact_current=artifact_current,
    )


def _resolve_conformance_profiles(
    topology: Mapping[str, Any],
    *,
    conformance_root,
    conformance_revision: str,
    lock_dir: Path,
    repo_root: Path,
    admitted: Mapping[str, str],
) -> tuple[list[dict[str, Any]], dict[Path, bytes]]:
    """Each topology-declared profile, resolved from the owner's catalog at one commit.

    The catalog (``catalog/INDEX.yaml`` under exactly one of the owner's catalog roots, the
    repository or its ``l9_conformance/`` package) and every profile are read from the conformance owner's git
    object store at *conformance_revision* (every object verified against its own id). A profile
    resolves only when the catalog names it exactly once with a path and digest, the bytes at that
    path hash to that digest, and the document's ``id`` and ``conformance_class`` equal the
    catalog's. Anything else is a typed failure and nothing is written. *admitted* is what the
    authority's ledger admits, by profile.
    """
    conformance = topology.get("conformance") if isinstance(topology, Mapping) else None
    conformance = conformance if isinstance(conformance, Mapping) else {}
    refs = conformance.get("profile_refs") or []
    if not isinstance(refs, list) or not all(_explicit_ref(r) for r in refs):
        raise InvalidRequest(
            "topology conformance.profile_refs must be explicit refs",
            diagnostics={"profile_refs": refs},
        )
    if len(set(refs)) != len(refs):
        raise InvalidRequest(
            "topology conformance.profile_refs repeats a profile",
            diagnostics={"profile_refs": refs},
        )
    # nosemgrep: l9.baseline.python.broad-except -- git object-store boundary: an unreadable store is a typed UnresolvedReference
    try:
        store = _GitObjectStore(Path(conformance_root))
        tree = store.commit_tree(conformance_revision)
        located = [
            (root, raw)
            for root in _CONFORMANCE_CATALOG_ROOTS
            if (raw := store.blob_at(tree, root + _CONFORMANCE_PROFILE_CATALOG))
            is not None
        ]
    except SemanticCompilerError:
        raise
    except Exception as exc:
        raise UnresolvedReference(
            "conformance owner object store is unreadable at the revision",
            diagnostics={"revision": conformance_revision, "error": type(exc).__name__},
        ) from exc
    if len(located) != 1:
        raise UnresolvedReference(
            "conformance profile catalog absent at the revision"
            if not located
            else "conformance profile catalog is ambiguous at the revision",
            diagnostics={
                "catalog": [
                    r + _CONFORMANCE_PROFILE_CATALOG for r in _CONFORMANCE_CATALOG_ROOTS
                ],
                "found": [r + _CONFORMANCE_PROFILE_CATALOG for r, _ in located],
                "revision": conformance_revision,
            },
        )
    ((catalog_root, raw_catalog),) = located
    catalog = yaml.safe_load(raw_catalog)
    profiles = catalog.get("profiles") if isinstance(catalog, dict) else None
    profiles = profiles if isinstance(profiles, list) else []
    bindings: list[dict[str, Any]] = []
    outputs: dict[Path, bytes] = {}
    for ref in refs:
        matches = [p for p in profiles if isinstance(p, dict) and p.get("id") == ref]
        if len(matches) != 1:
            raise UnresolvedReference(
                "declared conformance profile is not named exactly once by the owner catalog",
                diagnostics={"profile_ref": ref, "matches": len(matches)},
            )
        entry = matches[0]
        source_path, expected = entry.get("path"), entry.get("digest")
        conformance_class = entry.get("conformance_class")
        if not (
            isinstance(source_path, str)
            and isinstance(expected, str)
            and isinstance(conformance_class, str)
            and conformance_class.strip()
        ):
            raise UnresolvedReference(
                "owner catalog entry lacks a path, digest or conformance class",
                diagnostics={"profile_ref": ref},
            )
        # nosemgrep: l9.baseline.python.broad-except -- git object-store boundary: an unreadable object is a typed UnresolvedReference
        try:
            raw = store.blob_at(tree, catalog_root + source_path)
        except SemanticCompilerError:
            raise
        except Exception as exc:
            raise UnresolvedReference(
                "conformance profile object is unreadable",
                diagnostics={"profile_ref": ref, "error": type(exc).__name__},
            ) from exc
        if raw is None:
            raise UnresolvedReference(
                "conformance profile absent at the revision",
                diagnostics={"profile_ref": ref, "path": source_path},
            )
        loaded = load_document_bytes(source_path, raw)
        document = loaded.document
        if (
            loaded.digest != expected
            or not isinstance(document, dict)
            or document.get("id") != ref
            or document.get("conformance_class") != conformance_class
        ):
            raise RevisionMismatch(
                "conformance profile bytes are not the owner catalog's coordinates",
                diagnostics={
                    "profile_ref": ref,
                    "observed_digest": loaded.digest,
                    "expected_digest": expected,
                },
            )
        relative = f"{_DERIVED_LOCK_PROFILE_DIR}/{PurePosixPath(source_path).name}"
        output = lock_dir / relative
        if (
            not (_inside(output, lock_dir) and _inside(output, repo_root))
            or output in outputs
        ):
            raise InvalidRequest(
                "derived lock profile output escapes the lock directory or collides",
                diagnostics={"profile_ref": ref, "path": str(output)},
            )
        outputs[output] = raw
        bindings.append(
            {
                "semantic_ref": ref,
                "conformance_class": conformance_class,
                "owner_repository": _CONFORMANCE_OWNER_REPOSITORY,
                "owner_revision": conformance_revision,
                "path": relative,
                "digest": loaded.digest,
                "authority_status": _profile_status(ref, loaded.digest, admitted),
            }
        )
    classes = [b["conformance_class"] for b in bindings]
    if len(set(classes)) != len(classes):
        raise InvalidRequest(
            "two declared conformance profiles bind the same conformance class",
            diagnostics={"classes": classes},
        )
    return bindings, outputs


def _verify_canonical_catalog(name: str, raw: bytes) -> dict:
    """The exact admitted canonical catalog this compiler pins under *name*, or a typed failure."""
    pin = _CANONICAL_CATALOG_PINS.get(name)
    if pin is None:
        raise UnresolvedReference(
            "catalog is not an authority input this compiler admits",
            diagnostics={"catalog": name},
        )
    artifact_id, blob_sha, semantic_digest = pin
    document = load_document_bytes(name, raw).document
    observed = {
        "blob_sha": _git_blob_sha(raw),
        "semantic_digest": digest(document),
        "artifact_id": document.get("artifact_id")
        if isinstance(document, dict)
        else None,
    }
    expected = {
        "blob_sha": blob_sha,
        "semantic_digest": semantic_digest,
        "artifact_id": artifact_id,
    }
    if (
        observed != expected
        or not isinstance(document, dict)
        or document.get("canonical") is not True
        or (document.get("authority") or {}).get("owner")
        != _CANONICAL_AUTHORITY_REPOSITORY
    ):
        raise RevisionMismatch(
            "canonical catalog bytes are not the admitted pinned coordinates",
            diagnostics={"catalog": name, "observed": observed, "expected": expected},
        )
    return document


def _kind_consumes_implementation_ir_v2(binding_catalog: Any, kind: Any) -> bool:
    """True when a target binding applying to *kind* declares that it consumes implementation-ir/v2."""
    bindings = (
        binding_catalog.get("bindings") if isinstance(binding_catalog, dict) else None
    )
    return any(
        isinstance(entry, dict)
        and entry.get("class") == "target"
        and (entry.get("applies_to") or {}).get("product_kind") == kind
        and binding_consumes_ir_v2(entry)
        for entry in bindings or []
    )


def _behavior_catalogs(topology: dict, binding_catalog: Any) -> set[str]:
    """The contracts of generated behavior, for a product that declares it or names a binding for it.

    The product names such a binding, or declares a behavior contract and its caller names the binding.
    No other product's lock changes.
    """

    def declared(section: str, key: str) -> Any:
        value = topology.get(section)
        return value.get(key) if isinstance(value, dict) else None

    # A value of another shape names nothing here; the stage that reads the field refuses it.
    refs = declared("build", "target_binding_refs")
    named = refs if isinstance(refs, list) else []
    declares = bool(declared("contracts", "behavior"))
    kind = declared("product", "kind")
    entries = [
        entry
        for entry in (binding_catalog or {}).get("bindings") or []
        if isinstance(entry, dict)
        and entry.get("class") == "target"
        and binding_generates_behavior(entry)
        and (
            entry.get("id") in named
            or (
                declares and (entry.get("applies_to") or {}).get("product_kind") == kind
            )
        )
    ]
    names = {_BEHAVIOR_CONTRACT_SCHEMA_CATALOG} if entries else set()
    if any(
        (entry.get("maps") or {}).get("action_request_contract") for entry in entries
    ):
        # Its generated handlers enforce the structure of the request contract (docs/adr/0039).
        names.add(_STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG)
    if any(map(binding_consumes_ir_v3, entries)):
        names.add(_IMPLEMENTATION_IR_V3_SCHEMA_CATALOG)
    if any(map(binding_consumes_ir_v4, entries)):
        names.add(_IMPLEMENTATION_IR_V4_SCHEMA_CATALOG)
    return names


def _applicable_catalogs(
    topology: dict, kinds_catalog: dict, binding_catalog: dict | None = None
) -> tuple[str, ...]:
    """The canonical catalogs the target's own declarations make applicable, in a stable order.

    ProductKind, AuthorityModel and the ProductTopology schema always apply; the archetype catalog is
    the one the declared kind names; the repository registry applies only to a declared exception
    claim. The Stage 14 implementation authority (binding catalog, ImplementationIR contract and
    technology registry) always applies, because every product build carries Stage 14. The
    ImplementationIR v2 contract applies exactly when *binding_catalog* (the verified pinned binding
    catalog) holds a target binding for the declared kind whose own rules declare that it consumes
    l9.implementation-ir/v2; a kind with no such binding keeps the lock it had. A kind the canonical
    catalog does not admit has no applicable archetype catalog, so no lock can be derived for it.
    """
    product = topology.get("product") if isinstance(topology, dict) else None
    product = product if isinstance(product, dict) else {}
    kind_entry = _resolve_product_kind(product.get("kind"), kinds_catalog)
    archetype_catalog = kind_entry.get("archetype_catalog") if kind_entry else None
    if (
        archetype_catalog not in _CANONICAL_CATALOG_PINS
        or archetype_catalog == _PRODUCT_KIND_CATALOG
    ):
        raise UnresolvedReference(
            "target ProductKind has no admitted archetype catalog",
            diagnostics={"kind": product.get("kind"), "catalog": archetype_catalog},
        )
    names = {
        _PRODUCT_KIND_CATALOG,
        _AUTHORITY_MODEL_CATALOG,
        _PRODUCT_TOPOLOGY_SCHEMA_CATALOG,
        str(archetype_catalog),
        *_IMPLEMENTATION_AUTHORITY_CATALOGS,
    }
    if product.get("kind_exception_ref") is not None:
        names.add(_REPOSITORY_REGISTRY_CATALOG)
    if _kind_consumes_implementation_ir_v2(binding_catalog, product.get("kind")):
        names.add(_IMPLEMENTATION_IR_V2_SCHEMA_CATALOG)
    return tuple(sorted(names | _behavior_catalogs(topology, binding_catalog)))


def _canonical_tree(authority_root, revision: str) -> tuple[_GitObjectStore, str]:
    """Open the canonical object store at one commit; any unreadable or undecodable object is typed.

    _GitObjectStore types the failures it recognizes; raw decoder and I/O errors from a corrupt
    loose or packed object are normalized here so that no verification boundary can abort on them.
    """
    # nosemgrep: l9.baseline.python.broad-except -- git object-store boundary: an unreadable store is a typed UnresolvedReference
    try:
        store = _GitObjectStore(Path(authority_root))
        return store, store.commit_tree(revision)
    except SemanticCompilerError:
        raise
    except Exception as exc:
        raise UnresolvedReference(
            "canonical authority object store is unreadable at the revision",
            diagnostics={"revision": revision, "error": type(exc).__name__},
        ) from exc


def _canonical_blob(store: _GitObjectStore, tree: str, name: str) -> bytes | None:
    """The canonical catalog bytes at *tree*, None when absent; a corrupt object is a typed error."""
    # nosemgrep: l9.baseline.python.broad-except -- git object-store boundary: an unreadable object is a typed UnresolvedReference
    try:
        return store.blob_at(tree, f"{_CANONICAL_CATALOG_ROOT}/{name}")
    except SemanticCompilerError:
        raise
    except Exception as exc:
        raise UnresolvedReference(
            "canonical catalog object is unreadable",
            diagnostics={"catalog": name, "error": type(exc).__name__},
        ) from exc


def _inside(path: Path, root: Path) -> bool:
    resolved, base = path.resolve(), root.resolve()
    return resolved == base or base in resolved.parents


def generate_product_lock(
    *,
    topology_path,
    repository_path,
    workflow_path,
    authority_root,
    authority_revision: str,
    lock_path,
    conformance_root=None,
    conformance_revision: str | None = None,
) -> dict:
    """Derive one target product's authority lock from one immutable canonical commit.

    Reads the target's own declarations, resolves the applicable canonical catalogs from the git
    object store at *authority_revision* (every object verified against its own id), verifies each
    against this compiler's pins, materializes the exact bytes beside *lock_path* and writes the
    lock. The lock and its catalogs must live inside the target root, so no location enters the
    manifest. Anything unknown, missing, stale, substituted or escaping fails with a typed error and
    writes nothing.

    With *conformance_root* and *conformance_revision* (the conformance owner's object store and one
    commit), every topology-declared ``conformance.profile_refs`` entry is resolved through the
    owner's catalog, verified, materialized beside the lock and bound under
    ``resolved_product_closure.conformance_profiles`` (one coordinate per profile, ADR-0008).
    Supplying only one of the two is refused.
    """
    if (conformance_root is None) != (conformance_revision is None):
        raise InvalidRequest(
            "conformance profiles resolve only from an owner root at an explicit revision",
            diagnostics={
                "conformance_root": conformance_root is not None,
                "conformance_revision": conformance_revision is not None,
            },
        )
    _, topology = _normalized(topology_path, "topology")
    _, repository = _normalized(repository_path, "repository_spec")
    _normalized(workflow_path, "workflow_spec")
    repo_root = Path(repository_path).resolve().parent
    lock_file = Path(lock_path)
    for label, path in (
        ("topology", Path(topology_path)),
        ("workflow", Path(workflow_path)),
        ("lock", lock_file),
    ):
        if not _inside(path, repo_root):
            raise InvalidRequest(
                "derived lock inputs and outputs must stay inside the target root",
                diagnostics={"input": label, "path": str(path)},
            )
    declared = _authoritative_source_paths(repository)
    missing = (
        ["source_surfaces.authoritative"]
        if declared is None
        else [
            str(path)
            for path in declared
            if _confined_source_files(path, repo_root) is None
        ]
    )
    if missing:
        raise UnresolvedReference(
            "target-declared authoritative input is missing or escapes the target root",
            diagnostics={"missing": missing},
        )
    if authority_revision != _CANONICAL_AUTHORITY_REVISION:
        raise RevisionMismatch(
            "this compiler implements canonical meaning only at its verified authority revision",
            diagnostics={
                "requested_revision": authority_revision,
                "verified_revision": _CANONICAL_AUTHORITY_REVISION,
            },
        )
    store, tree = _canonical_tree(authority_root, authority_revision)

    def canonical_bytes(name: str) -> bytes:
        raw = _canonical_blob(store, tree, name)
        if raw is None:
            raise UnresolvedReference(
                "canonical catalog absent at the authority revision",
                diagnostics={"catalog": name, "revision": authority_revision},
            )
        return raw

    kinds_raw = canonical_bytes(_PRODUCT_KIND_CATALOG)
    kinds_catalog = _verify_canonical_catalog(_PRODUCT_KIND_CATALOG, kinds_raw)
    binding_catalog = _verify_canonical_catalog(
        _BINDING_CATALOG, canonical_bytes(_BINDING_CATALOG)
    )
    resolved = {}
    for name in (
        *_applicable_catalogs(topology, kinds_catalog, binding_catalog),
        *sorted(frozenset().union(*_OPTIONAL_LOCK_CATALOG_GROUPS)),
    ):
        raw = kinds_raw if name == _PRODUCT_KIND_CATALOG else canonical_bytes(name)
        _verify_canonical_catalog(name, raw)
        resolved[name] = raw
    # Every output is confined before anything is written: a symlinked directory beneath the lock
    # must never redirect a catalog write outside the lock directory or the target root.
    lock_dir = lock_file.parent
    for name in resolved:
        output = lock_dir / _DERIVED_LOCK_CATALOG_DIR / name
        if not (_inside(output, lock_dir) and _inside(output, repo_root)):
            raise InvalidRequest(
                "derived lock catalog output escapes the lock directory or target root",
                diagnostics={"catalog": name, "path": str(output)},
            )
    profile_bindings: list[dict[str, Any]] = []
    profile_outputs: dict[Path, bytes] = {}
    conformance = topology.get("conformance") or {}
    if not isinstance(conformance, Mapping):
        raise InvalidSpec(
            "product-topology: conformance is not a mapping",
            diagnostics={"field": "conformance"},
        )
    declared_profiles = conformance.get("profile_refs")
    if conformance_root is not None and declared_profiles:
        profile_bindings, profile_outputs = _resolve_conformance_profiles(
            topology,
            conformance_root=conformance_root,
            conformance_revision=str(conformance_revision),
            lock_dir=lock_dir,
            repo_root=repo_root,
            admitted=_profile_ledger(store, tree),
        )
    sources = {}
    for output, raw in profile_outputs.items():
        atomic_write_if_changed_bytes(output, raw)
    for name, raw in resolved.items():
        relative = f"{_DERIVED_LOCK_CATALOG_DIR}/{name}"
        atomic_write_if_changed_bytes(lock_dir / relative, raw)
        _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[name]
        sources[name] = {
            "blob_sha": blob_sha,
            "path": relative,
            "semantic_digest": semantic_digest,
            "source_revision": authority_revision,
        }
    lock = {
        "schema": _AUTHORITY_LOCK_SCHEMA,
        "authority": {
            "repository": _CANONICAL_AUTHORITY_REPOSITORY,
            "baseline_revision": authority_revision,
            "effective_revision": _effective_authority_revision(authority_revision),
            "current_global_sources": sources,
        },
    }
    if profile_bindings:
        lock[_RESOLVED_CLOSURE_KEY] = {_CONFORMANCE_PROFILES_KEY: profile_bindings}
    atomic_write_if_changed_text(
        lock_file, yaml.safe_dump(lock, sort_keys=True, allow_unicode=True)
    )
    return lock


def verify_product_lock(
    *, lock_path, topology_path, repository_path, authority_root
) -> list[str]:
    """Independently verify a derived target lock; return every failure, empty only when it holds.

    Nothing in the lock is trusted because a compiler wrote it. The shape must be exactly the derived
    v3 shape; the authority must be the one canonical repository at the one verified revision; the
    sources must be exactly the catalogs the target's declarations make applicable, plus whole
    groups of :data:`_OPTIONAL_LOCK_CATALOG_GROUPS`, each verified the same way; every path must
    stay inside the lock's directory; and every materialized byte must equal both the compiler's pin
    and the canonical object at that revision.
    """
    failures: list[str] = []
    lock_file = Path(lock_path)
    lock_dir = lock_file.resolve().parent
    if not _inside(lock_file, Path(repository_path).resolve().parent):
        failures.append("lock_outside_target_root")
    try:
        lock = safe_load_yaml(lock_file.read_text())
    except (OSError, ValueError):
        return [*failures, "lock_unreadable"]
    if not isinstance(lock, dict) or set(lock) - {_RESOLVED_CLOSURE_KEY} != set(
        _DERIVED_LOCK_KEYS
    ):
        return [*failures, "lock_shape_not_derived_v3"]
    if _RESOLVED_CLOSURE_KEY in lock:
        failures.extend(_derived_profile_failures(lock, lock_dir, topology_path))
    authority = lock.get("authority")
    if lock.get("schema") != _AUTHORITY_LOCK_SCHEMA:
        failures.append("lock_schema")
    if (
        not isinstance(authority, dict)
        or set(authority) != _DERIVED_LOCK_AUTHORITY_KEYS
    ):
        return [*failures, "lock_authority_shape_not_derived_v3"]
    revision = authority.get("baseline_revision")
    if authority.get("repository") != _CANONICAL_AUTHORITY_REPOSITORY:
        failures.append("authority_repository")
    if revision != _CANONICAL_AUTHORITY_REVISION:
        failures.append("authority_revision_not_verified")
    if authority.get("effective_revision") != _effective_authority_revision(
        str(revision)
    ):
        failures.append("effective_revision")
    sources = authority.get("current_global_sources")
    if not isinstance(sources, dict):
        return [*failures, "current_global_sources"]
    # The same revision-coherence helper every other resolution path uses: a verified lock is
    # bound at exactly one revision, and that revision is the current one.
    if _lock_source_revision(lock) != _CANONICAL_AUTHORITY_REVISION:
        failures.append("source_revision_incoherent_or_not_current")
    store: _GitObjectStore | None
    tree: str | None
    try:
        store, tree = _canonical_tree(authority_root, _CANONICAL_AUTHORITY_REVISION)
    except SemanticCompilerError:
        store, tree = None, None
        failures.append("authority_revision_unavailable")
    # Source names are catalog file names; anything else is not an admitted coordinate (and could
    # not even be ordered against them).
    if not all(isinstance(name, str) for name in sources):
        failures.append("source_name_not_string")
        sources = {k: v for k, v in sources.items() if isinstance(k, str)}
    observed: dict[str, dict] = {}
    for name, source in sorted(sources.items()):
        if not isinstance(source, dict) or set(source) != _DERIVED_LOCK_SOURCE_KEYS:
            failures.append(f"source_shape:{name}")
            continue
        if source.get("source_revision") != _CANONICAL_AUTHORITY_REVISION:
            failures.append(f"source_revision:{name}")
        relative = source.get("path")
        if (
            not isinstance(relative, str)
            or not relative
            or Path(relative).is_absolute()
            or not _inside(lock_dir / relative, lock_dir)
        ):
            failures.append(f"source_path_escapes:{name}")
            continue
        try:
            raw = (lock_dir / relative).read_bytes()
            document = _verify_canonical_catalog(name, raw)
        except (OSError, SemanticCompilerError):
            failures.append(f"source_not_admitted_canonical:{name}")
            continue
        pin = _CANONICAL_CATALOG_PINS[name]
        if (source.get("blob_sha"), source.get("semantic_digest")) != (pin[1], pin[2]):
            failures.append(f"source_coordinates:{name}")
        if store is not None and tree is not None:
            try:
                canonical = _canonical_blob(store, tree, name)
            except SemanticCompilerError:
                # An absent or corrupt canonical object is a verification failure, never an abort.
                canonical = None
            if raw != canonical:
                failures.append(f"source_not_canonical_at_revision:{name}")
        observed[name] = document
    kinds_catalog = observed.get(_PRODUCT_KIND_CATALOG)
    try:
        topology = load_document(topology_path).document
        applicable = (
            set(
                _applicable_catalogs(
                    topology, kinds_catalog, observed.get(_BINDING_CATALOG)
                )
            )
            if kinds_catalog is not None
            else None
        )
    except SemanticCompilerError:
        applicable = None
    if applicable is None:
        failures.append("applicable_catalogs_unresolved")
    else:
        failures.extend(
            f"applicable_source_missing:{name}"
            for name in sorted(applicable - set(sources))
        )
        optional = frozenset().union(*_OPTIONAL_LOCK_CATALOG_GROUPS)
        failures.extend(
            f"source_not_applicable:{name}"
            for name in sorted(set(sources) - applicable - optional)
        )
    for group in _OPTIONAL_LOCK_CATALOG_GROUPS:
        carried = group & set(sources)
        failures.extend(
            f"optional_source_group_incomplete:{name}"
            for name in sorted(group - carried if carried else ())
        )
    return failures


def _derived_profile_failures(lock: dict, lock_dir: Path, topology_path) -> list[str]:
    """A derived lock's only optional closure: per-class profile bindings, each verified on bytes."""
    closure = lock.get(_RESOLVED_CLOSURE_KEY)
    if not isinstance(closure, dict) or set(closure) != {_CONFORMANCE_PROFILES_KEY}:
        return ["resolved_product_closure_shape_not_derived"]
    try:
        topology = load_document(topology_path).document
    except SemanticCompilerError:
        return ["conformance_profiles_topology_unreadable"]
    conformance = topology.get("conformance") if isinstance(topology, dict) else None
    conformance = conformance if isinstance(conformance, dict) else {}
    checked = _profile_bindings(
        closure[_CONFORMANCE_PROFILES_KEY],
        lock_root=lock_dir,
        topology_profiles=conformance.get("profile_refs") or [],
        topology_classes=conformance.get("required_classes") or [],
        source_revision=_lock_source_revision(lock),
    )
    failures = []
    if not checked.coordinate_bound:
        failures.append("conformance_profiles_coordinates")
    if not checked.artifact_current:
        failures.append("conformance_profiles_artifacts")
    return failures


# What Stage 13 reads before anything judges it: the sections it needs as mappings, the lists whose
# entries it reads as mappings, the lists of references it iterates, and the keys it needs. A section in
# the second tuple may be empty in any form, which reads as absent.
_TOPOLOGY_SECTIONS = (
    (
        "product",
        "identity",
        "interfaces",
        "ports",
        "provenance",
        "unknowns",
        "conformance",
        "state",
        "architecture",
        "purpose",
        "requirements",
        "providers",
        "boundary",
        "build",
        "identity.resolution",
    ),
    (
        "adapters",
        "contracts",
        "capabilities",
        "consumption",
        "deployment",
        "admission",
        "communication",
        "identity.dimensions",
        "security",
    ),
)
_REPOSITORY_SECTIONS = (
    ("provenance", "product_binding", "unknowns", "repository_structure"),
    ("capabilities", "repository", "product_binding.topology"),
)
_TOPOLOGY_ENTRY_LISTS = ("capabilities.provides", "interfaces.actions", "ports.inbound")
_TOPOLOGY_REFERENCE_LISTS = (
    "architecture.required_pattern_refs",
    "purpose.capability_refs",
    "capabilities.forbidden",
)
# Iterated as they are, so a number there is refused. A list this stage judges and leaves unresolved, such
# as a port or adapter group, is not among them. An entry's contract_refs are iterated too.
_LISTS = {
    "product-topology": (
        *_TOPOLOGY_REFERENCE_LISTS,
        "contracts.public",
        "contracts.produced",
        "capabilities.requires",
        "consumption.forbidden_consumption_modes",
        "identity.identity_contract_refs",
        "unknowns.material",
        "conformance.required_classes",
        "conformance.profile_refs",
    ),
    "repository-spec": (
        "unknowns.material",
        "repository_structure.semantic_roots",
        "repository_structure.implementation_roots",
        "repository_structure.validation_roots",
    ),
    "workflow-spec": ("unknowns.material",),
}
# A value of one of these types is no list, and iterating it ends in a traceback. A text is judged elsewhere.
_NO_LIST = (int, float, date)
_TOPOLOGY_KEYS = (
    "product.id",
    "product.kind",
    "product.archetype_ref",
    "identity.semantic_owner",
)


# Optional in the pinned l9.schema/product-topology@1, which admits null for them: null is a section left out.
_NULLABLE_SECTIONS = ("interfaces", "ports", "providers", "state", "build")


def _without_null_sections(topology: Mapping[str, Any]) -> dict[str, Any]:
    """*topology* without the optional sections it states as null."""
    return {
        key: value
        for key, value in topology.items()
        if value is not None or key not in _NULLABLE_SECTIONS
    }


def _declared(document: Mapping[str, Any], path: str) -> Any:
    """The value at a dotted *path*, or an empty mapping where a parent does not hold it."""
    value: Any = document
    for key in path.split("."):
        value = value.get(key, {}) if isinstance(value, Mapping) else {}
    return value


def _digest_of_declared(value: Any, **declarations: Mapping[str, Any]) -> str:
    """The digest of *value*; a date in it is refused with the place in the declaration it came from.

    That is the same place where the declaration holds the date there, and else every place with that date.
    """
    try:
        return digest(value)
    except UnquotedDate as exc:
        declared = {name: date_places(d) for name, d in declarations.items()}
        found = {
            f"{name.replace('_', '-')}: {place}": held
            for at, day in exc.dates.items()
            for name, dates in declared.items()
            for place, held in dates.items()
            if held == day
            and (place == at or not any(at in other for other in declared.values()))
        }
        raise UnquotedDate(found or exc.dates) from None


def require_readable_declarations(
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    workflow: Mapping[str, Any],
) -> None:
    """Refuse a declaration whose shape Stage 13 cannot read, naming every such field.

    Only the shape: what a readable declaration leaves open stays an unresolved gate of the manifest.
    """
    topology = _without_null_sections(topology)
    problems = [
        f"{name}: {path} is not a mapping"
        for name, document, (needed, optional) in (
            ("product-topology", topology, _TOPOLOGY_SECTIONS),
            ("repository-spec", repository, _REPOSITORY_SECTIONS),
        )
        for path in (*needed, *optional)
        if not isinstance(value := _declared(document, path), Mapping)
        and (path in needed or not says_nothing(value))
    ]
    for path in _TOPOLOGY_ENTRY_LISTS:
        entries = _declared(topology, path)
        if entries and not (
            isinstance(entries, list) and all(isinstance(e, Mapping) for e in entries)
        ):
            problems.append(f"product-topology: {path} is not a list of mappings")
            continue
        problems += [
            f"product-topology: {path}[{index}].contract_refs is not a list"
            for index, entry in enumerate(entries or [])
            if isinstance(entry.get("contract_refs"), _NO_LIST)
        ]
    for path in _TOPOLOGY_REFERENCE_LISTS:
        entries = _declared(topology, path)
        if isinstance(entries, list) and any(
            isinstance(e, (list, dict)) for e in entries
        ):
            problems.append(
                f"product-topology: {path} holds an entry that is no reference"
            )
    for name, document in (
        ("product-topology", topology),
        ("repository-spec", repository),
        ("workflow-spec", workflow),
    ):
        problems += [
            f"{name}: {path} is not a list"
            for path in _LISTS[name]
            if isinstance(_declared(document, path), _NO_LIST)
        ]
    problems += [
        f"product-topology: {path} is not declared"
        for path in _TOPOLOGY_KEYS
        if _declared(topology, path) == {}
    ]
    if problems:
        raise InvalidSpec(
            "a declaration does not have the shape Stage 13 reads",
            diagnostics={"problems": sorted(set(problems))},
        )


# The revisions whose workflow calculus has ``decided_guard`` and that this compiler lowers it for: the pin and
# 4926bd02 (v3.67.0), which was the pin when it began to. An older one either lacks it or was pinned before the
# compiler read it, and its replay keeps the residual guard.
_DECIDED_GUARD_REVISIONS = frozenset(
    {_CANONICAL_AUTHORITY_REVISION, "4926bd02f15716e07e472630a59b0eded081c198"}
)


# Why a composition of a partial product is not judged (docs/adr/0040).
_REFUSED_BEHAVIOR = "behavior_contract_refused"


def _adapter_compositions(
    topology: dict,
    repository: dict,
    *,
    repo_root: Path,
    pinned: Callable[[str], dict | None],
    given: Sequence[tuple[dict, Path]],
    consumed: Sequence[Mapping[str, Any]],
    over_refused_behavior: bool = False,
) -> dict[str, Composed]:
    """Every adapter composition of *topology*, judged; one with a refusal makes the topology invalid.

    The product's own behavior contracts state the operations of the port, so a composition is judged only
    when each of them is sound. *consumed* holds the version each package is pinned at, already checked.
    With *over_refused_behavior* no composition is judged over a refused contract, and each stays open.
    """
    declared = adapter_compositions(topology)
    if not declared:
        return {}
    schema = pinned(_BEHAVIOR_CONTRACT_SCHEMA_CATALOG)
    if schema is None:
        raise UnresolvedReference(
            "an adapter composition is judged against behavior contracts, and the lock does not bind "
            "their admitted schema",
            diagnostics={"catalog": _BEHAVIOR_CONTRACT_SCHEMA_CATALOG},
        )
    own = resolve_behavior_contracts(
        topology=topology, repository=repository, repo_root=repo_root, schema=schema
    )
    if own.refused and over_refused_behavior:
        open_for = tuple((_REFUSED_BEHAVIOR, ref) for ref in own.refused)
        return {
            str(adapter.get("adapter_ref")): Composed(unresolved=open_for)
            for _, adapter in declared
        }
    if own.refused:
        raise UnsatisfiedPrecondition(
            "an adapter composition cannot be judged while a behavior contract of the product is refused",
            diagnostics={
                "refused": {k: v.reason for k, v in own.refused.items()},
                "behavior_contracts": {k: v.record() for k, v in own.refused.items()},
            },
        )
    pins = {e["product_ref"]: e["distribution"]["version"] for e in consumed}
    packages = [
        ProvidedPackage(
            product_ref=package["product_ref"],
            version=pins[package["product_ref"]],
            manifest=package,
            manifest_digest=digest(package),
            documents=attested_behaviors(package, directory),
        )
        for package, directory in given
    ]
    ports = (topology.get("ports") or {}).get("outbound") or []
    judged = {
        str(adapter.get("adapter_ref")): compose(
            adapter,
            group=group,
            outbound_ports=[p.get("port_ref") for p in ports],
            products=(topology.get("relationships") or {}).get("products") or [],
            pins=pins,
            consumers=list(own.contracts.values()),
            packages=packages,
        )
        for group, adapter in declared
    }
    refused = {ref: c.refusals for ref, c in judged.items() if c.refusals}
    if refused:
        raise InvalidSpec(
            "an adapter composition is refused, so the topology is invalid for compilation",
            diagnostics={
                "adapters": {
                    ref: [{"code": code, "at": where} for code, where in codes]
                    for ref, codes in refused.items()
                }
            },
        )
    return judged


def _reads_the_pinned_topology_schema(lock: dict) -> bool:
    """True when the revision *lock* is bound at has the topology schema this compiler implements.

    The current pin does, and so does a replayed revision whose schema has the same bytes: a build locked
    there is judged on its provider inputs exactly as it was.
    """
    name = _PRODUCT_TOPOLOGY_SCHEMA_CATALOG
    revision = _lock_source_revision(lock)
    pins = _catalog_pins_for_revision(revision) if revision is not None else None
    return (pins or {}).get(name) == _CANONICAL_CATALOG_PINS[name]


def _admitted_topology_inputs(
    topology: Mapping[str, Any], lock: dict, lock_root: Path
) -> TopologyInputsCandidate | None:
    """The pinned topology schema's provider inputs and roles, when *topology* declares one.

    None for every other product, whose build is unchanged, and for a revision with another schema. A pinned schema with a part this compiler does not implement is refused.
    """
    if not declares_candidate_inputs(topology) or not _reads_the_pinned_topology_schema(
        lock
    ):
        return None
    schema = _pinned_catalog(lock, lock_root, _PRODUCT_TOPOLOGY_SCHEMA_CATALOG)
    if schema is None:
        return None
    problems = unimplemented_parts(schema)
    if problems:
        raise InvalidSpec(
            "the pinned topology schema is not the provider-input revision this compiler implements",
            diagnostics={"differs_at": problems},
        )
    require_readable_inputs(topology)
    return TopologyInputsCandidate(schema=schema)


def compile_product(
    *,
    topology_path="product-topology.yaml",
    repository_path="repository-spec.yaml",
    workflow_path="workflow-spec.yaml",
    authority_lock_path="semantics.lock.yaml",
    contract_catalog_path="contracts/compiler-core.yaml",
    authority_revision=None,
    authority_root=None,
    topology_inputs: TopologyInputsCandidate | None = None,
    consumed_packages: Iterable[Any] = (),
    over_refused_behavior: bool = False,
) -> ProductBuild:
    """Compile one ProductManifest.

    With *authority_root* (a Quantum-L9/.github object store), the supplied lock is a derived target
    lock and is independently verified first (verify_product_lock); a lock that fails verification,
    including one that cannot be read as a mapping, leaves the manifest unresolved. Without it, the
    lock is consumed as before.

    The topology's provider inputs and pattern role refs are read from the pinned schema, for a lock at
    the current revision whose product declares one. With *topology_inputs* (only from
    ``candidate_topology_inputs``, the named gate) they are read under that unadmitted candidate. At a
    replayed revision they stay descriptive, as they were.

    *consumed_packages* are package-build outputs of the products this one composes with. Each is verified
    and resolved against this product's own declarations, or refused (docs/adr/0023), and the manifest
    records it. Without any, a declared relationship stays a declaration, as before.

    *over_refused_behavior* is for the partial output of a refused build alone (docs/adr/0040). Refused
    behavior contracts then leave the compositions open instead of ending the build, and the manifest
    names each of them and is never resolved, so no later stage takes it.
    """
    tload, t = _normalized(topology_path, "topology")
    if topology_inputs is not None:
        require_readable_inputs(t)
    rload, r = _normalized(repository_path, "repository_spec")
    wload, w = _normalized(workflow_path, "workflow_spec")
    require_declared_shapes(t, r, w)
    require_readable_declarations(t, r, w)
    t = _without_null_sections(t)
    # ADR-0013: an internal stage. A WorkflowSpec that Stage 1 accepts but that cannot be lowered
    # without inventing meaning is refused here with the lowering's own typed diagnostics.
    workflow_lowering = lower_workflow(w, source_digest=wload.digest)
    # Without an authority root the lock is consumed directly, so an absent or malformed one is a
    # refusal. With one, verify_product_lock judges the lock and either leaves it unresolved.
    lock_failures: list[str] = []
    if authority_root is not None:
        lock_failures = verify_product_lock(
            lock_path=authority_lock_path,
            topology_path=topology_path,
            repository_path=repository_path,
            authority_root=authority_root,
        )
    # A derived lock that failed verification is never consumed, whatever its shape.
    lock = {} if lock_failures else _load_authority_lock(authority_lock_path)
    lock_root = Path(authority_lock_path).resolve().parent
    repo_root = Path(repository_path).resolve().parent

    # The authority revision is the lock's own effective revision unless explicitly supplied; never another product's.
    authority_revision_missing = False
    if authority_revision is None:
        authority_revision = (lock.get("authority", {}) or {}).get("effective_revision")
        authority_revision_missing = (
            not isinstance(authority_revision, str) or not authority_revision.strip()
        )
    # Coherence comes from the bytes: a consumed lock with revision-bound catalogs is bound at one
    # pinned revision, whatever its labels say; a mixed or unpinned lock is refused (its stray
    # catalogs are still refused one by one by _pinned_catalog, so their own diagnostics remain).
    lock_incoherent = bool(lock) and _lock_coherence_problem(lock) is not None
    # A label naming a known revision (in any spelling) must name exactly that one revision. A lock
    # that mislabels its bytes is not consumed and nothing is labelled from it.
    label_incoherent = (
        bool(lock) and _revision_label_problem(lock, authority_revision) is not None
    )
    if label_incoherent:
        lock = {}
        authority_revision = None
    # Every authority field of the manifest carries the revision derived from the bytes. A label
    # the lock declared differently survives only in the non-authoritative `declared_labels`
    # provenance field, which no resolution path reads.
    declared_labels: dict[str, Any] = {}
    byte_baseline: Any = (lock.get("authority", {}) or {}).get("baseline_revision")
    if lock and not lock_incoherent and not authority_revision_missing:
        # A lock that states no revision label at all stays unresolved
        # (authority.effective_revision is required).
        derived = _byte_authority_revision(lock, authority_revision)
        source_revision = _lock_source_revision(lock)
        if derived != authority_revision:
            declared_labels["effective_revision"] = authority_revision
        if source_revision is not None and byte_baseline != source_revision:
            declared_labels["baseline_revision"] = byte_baseline
            byte_baseline = source_revision
        authority_revision = derived
    if topology_inputs is None:
        topology_inputs = _admitted_topology_inputs(t, lock, lock_root)
    given = [(verify_package_build(p), Path(p)) for p in consumed_packages]
    consumed = resolve_consumed_packages(
        [package for package, _ in given],
        topology=t,
        repository=r,
        authority_revision=authority_revision,
    )
    # At a revision with another schema the field does not exist, so a replay keeps it descriptive.
    compositions = (
        _adapter_compositions(
            t,
            r,
            repo_root=repo_root,
            pinned=lambda name: _pinned_catalog(lock, lock_root, name),
            given=given,
            consumed=consumed,
            over_refused_behavior=over_refused_behavior,
        )
        if topology_inputs is not None or _reads_the_pinned_topology_schema(lock)
        else {}
    )
    if _lock_source_revision(lock) in _DECIDED_GUARD_REVISIONS:
        workflow_lowering = decide_guards(
            workflow_lowering,
            w,
            behavior_index(
                topology=t,
                repository=r,
                repo_root=repo_root,
                packages=[
                    (package["product_ref"], attested_behaviors(package, directory))
                    for package, directory in given
                ],
            ),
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
        except (OSError, SemanticCompilerError):
            local_contracts, contract_catalog_complete = set(), False

    product_id = t["product"]["id"]
    kind = t["product"]["kind"]
    archetype = t["product"]["archetype_ref"]
    unresolved_records = (
        _material_unknown_records("product-topology", t)
        + _material_unknown_records("repository-spec", r)
        + _material_unknown_records("workflow-spec", w)
    )
    unresolved = tuple(
        _material_unknowns("product-topology", t)
        + _material_unknowns("repository-spec", r)
        + _material_unknowns("workflow-spec", w)
        + (
            ["authority-lock: authority.effective_revision"]
            if authority_revision_missing
            else []
        )
        + (
            [
                "authority-lock: revision label disagrees with the source revision"
                " of its catalogs"
            ]
            if label_incoherent
            else []
        )
        + (
            [
                "authority-lock: catalogs are not bound at one pinned source revision"
                " (mixed or unpinned lock)"
            ]
            if lock_incoherent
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

    # Per-class profile bindings (ADR-0008): a lock binds either the single ``conformance_profile``
    # (unchanged) or one ``conformance_profiles`` coordinate per declared profile, never both.
    profiles_declared = conformance_applicable and _CONFORMANCE_PROFILES_KEY in closure
    profile_bindings = (
        _profile_bindings(
            closure.get(_CONFORMANCE_PROFILES_KEY),
            lock_root=lock_root,
            topology_profiles=topology_profiles,
            topology_classes=topology_classes,
            source_revision=_lock_source_revision(lock),
        )
        if profiles_declared
        else None
    )

    declared_local_contracts = _declared_local_contract_refs(t, local_contracts)

    identity = t.get("identity", {}) or {}
    identity_dimensions = set((identity.get("dimensions") or {}).keys())
    required_patterns = set(
        t.get("architecture", {}).get("required_pattern_refs", []) or []
    )
    # Target-owned contract identities resolve only from the target's declared authoritative sources.
    with digests_only():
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
    kinds_catalog = _pinned_catalog(lock, lock_root, _PRODUCT_KIND_CATALOG)
    kind_entry = _resolve_product_kind(kind, kinds_catalog)
    archetype_closure = _resolve_archetype(kind, kind_entry, archetype, lock, lock_root)

    # A product-kind exception applies only through an exactly bound, admitted claim. Absent a claim
    # (an omitted or null product.kind_exception_ref) kind law applies unmodified. A declared claim
    # that does not bind is invalid and never ignored: it fails the canonical exception gate, and kind
    # law is then judged directly. A bound claim replaces only its enumerated obligations; the
    # archetype, archetype catalog, required patterns and every undisplaced obligation are unchanged.
    product_block = t["product"]
    exception_declared = "kind_exception_ref" in product_block
    exception_claim = product_block.get("kind_exception_ref")
    exception_entry: dict | None = None
    exception_failures: list[str] = []
    if exception_claim is not None:
        exception_entry, exception_failures = _bind_kind_exception(
            exception_claim,
            product_block,
            identity,
            kind_entry,
            kinds_catalog,
            _pinned_catalog(lock, lock_root, _REPOSITORY_REGISTRY_CATALOG),
        )
    effective_kind_entry = (
        _apply_kind_exception(kind_entry, exception_entry)
        if kind_entry is not None and exception_entry is not None
        else None
    )
    exception_bound = (
        effective_kind_entry is not None
        and exception_entry is not None
        and not exception_failures
    )
    governing_kind_entry = effective_kind_entry if exception_bound else kind_entry
    exception_declarations_met = (
        exception_entry is not None
        and _exception_topology_declarations_met(exception_entry, t)
    )
    kind_requires = (
        set(governing_kind_entry["requires"]) if governing_kind_entry else set()
    )
    missing_kind_declarations = _missing_kind_declarations(kind_requires, t)
    pattern_obligations = (
        set(kind_entry["required_patterns"])
        | _archetype_requirements(archetype_closure, "architecture_patterns")
        if kind_entry and archetype_closure
        else None
    )
    conformance_class_obligations = _archetype_requirements(
        archetype_closure, "conformance_classes"
    )

    declared_provides = capabilities.get("provides")
    provides: list[dict] = (
        declared_provides
        if isinstance(declared_provides, list)
        and all(isinstance(cap, dict) for cap in declared_provides)
        else []
    )
    provided_refs = [cap.get("capability_ref") for cap in provides]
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

    with digests_only():
        root_failures = declared_root_failures(r, repo_root)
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
        # Coherent directly, or through an exactly bound admitted exception; the topology must not
        # forbid the governing kind's canonical consumption model.
        "product_kind_resolved": _kind_coherent(
            governing_kind_entry, consumption, deployment
        )
        and not missing_kind_declarations,
        "product_archetype_resolved": archetype_closure is not None,
        "dependency_identity_dimensions_resolved": _kind_identity_dimensions_resolved(
            governing_kind_entry, identity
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
        and bool(admission.get("requirements"))
        # A bound exception's own topology declaration (hosted service admission) is mandatory.
        and (not exception_bound or exception_declarations_met),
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
        "repository_structure_realized": not root_failures,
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
        # The declared boundary is judged against the governing kind law: the kind's own law, or the
        # effective law of an exactly bound exception. runtime_boundary has no catalog source: it is this
        # contract catalog's declared consumer-runtime coupling, which realizes the kind requirement
        # consumer_owned_process_lifecycle. It stays required unless an exactly bound exception has
        # displaced that requirement by enumeration; nothing else removes it.
        consumer_lifecycle_displaced = (
            exception_bound
            and kind_entry is not None
            and governing_kind_entry is not None
            and _CONSUMER_PROCESS_LIFECYCLE in kind_entry["requires"]
            and _CONSUMER_PROCESS_LIFECYCLE not in governing_kind_entry["requires"]
        )
        required_checks["local_composition_boundary_resolved"] = (
            governing_kind_entry is not None
            and consumption.get("model")
            == contract_boundary.get("consumption_model")
            == governing_kind_entry["consumption_model"]
            and deployment.get("model") == governing_kind_entry["deployment_model"]
            and (
                consumer_lifecycle_displaced
                or (
                    contract_boundary.get("runtime_owner") == "consumer"
                    and deployment.get("runtime_boundary") == "consumer_process"
                )
            )
        )
    # A conformance profile the topology declares must be bound by the lock: absent binding fails closed.
    if profile_bindings is not None:
        required_checks["conformance_profile_coordinate_bound"] = (
            profile_bindings.coordinate_bound and not conformance_binding
        )
        required_checks["conformance_profile_artifact_current"] = (
            profile_bindings.artifact_current
        )
    elif conformance_applicable:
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
    # The canonical ProductManifest gate for a declared exception claim (product_manifest.schema.yaml).
    # It is evaluated where the topology declares product.kind_exception_ref, so a manifest of a product
    # that declares none is unchanged.
    if exception_declared:
        required_checks[
            "product_kind_exception_absent_or_exactly_bound_and_admitted"
        ] = exception_claim is None or exception_bound
    # A derived target lock is consumed only once it is independently verified; evaluated only where
    # the caller supplies the canonical authority to verify it against.
    if authority_root is not None:
        required_checks["derived_authority_lock_verified"] = not lock_failures
    # Stages 8 (fixtures) and 12 (conformance), canonical position before the manifest is sealed.
    # Only a `refused` outcome adds gate checks; an unbound schema or no declared fixtures is recorded
    # and never counted as satisfied conformance.
    conformance_compilation = compile_conformance_stages(
        lock=lock, lock_root=lock_root, repository=r, repo_root=repo_root
    )
    required_checks.update(conformance_compilation.gate_checks)
    topology_facts = topology_semantics(
        t,
        topology_digest=tload.digest,
        lock=lock,
        lock_root=lock_root,
        catalog=lambda name: _pinned_catalog(lock, lock_root, name),
        problem=lambda name: _load_pinned_catalog(lock, lock_root, name)[1],
        resolved_contracts=target_contracts,
        candidate=topology_inputs,
    )
    refused_behavior = sorted(
        {
            f"behavior_contract:{ref}:refused"
            for composed in compositions.values()
            for code, ref in composed.unresolved
            if code == _REFUSED_BEHAVIOR
        }
    )
    stage_registry = registry_from_lock(lock, lock_root)
    stage_profile_unloaded = stage_profile_failures(lock, stage_registry)
    stage_verdicts = judge_product_build(
        stage_registry,
        gate=required_checks,
        conformance_record=conformance_compilation.record,
        provider_record=topology_facts.provider_compatibility,
        counts={
            "ports": _declared_entries(
                t.get("ports"), ("inbound", "outbound", "extension")
            ),
            "adapters": _declared_entries(
                t.get("adapters"), ("inbound", "outbound", "provider", "integration")
            ),
            "selected_patterns": len(required_patterns),
            "residual_obligations": len(
                topology_facts.pattern_obligations["residual_obligations"]
            ),
            "relationships": _declared_entries(t.get("relationships"), ("products",)),
            PROVIDER_STATEMENTS: names_a_provider(t) + declares_provider_inputs(t),
        },
        search_complete=searched_stages(t),
    )
    failed_checks = tuple(
        sorted(k for k, passed in required_checks.items() if not passed)
    )
    # MIC-D-ENF (Q-MIC1): a mandatory stage the admitted profile marks ``validation.required`` and
    # whose verdict is ``fail`` or ``invalid`` (a violated mandatory Stage 7 law included) blocks
    # ``resolved``; one no failed gate check already names is named among the failures. A mandatory
    # ``unknown`` is recorded as not qualified, with its unknown_reason, and leaves ``resolved``
    # unchanged: never a pass, and never a failure of every build while its binding is unadmitted.
    stage_resolution = resolve_stage_outcomes(
        profile_from_lock(lock, lock_root), stage_verdicts, failed_checks=failed_checks
    )
    resolved = (
        not failed_checks
        and not stage_resolution.blocking
        and not topology_facts.unresolved
        and not stage_profile_unloaded
        and not refused_behavior
    )
    # Every failed exception requirement is named, and so is every obligation the claimed exception's
    # effective law would leave unmet, so an unbound claim never hides a second defect.
    exception_obligation_failures = (
        [
            name
            for name, met in (
                (
                    "product_kind_resolved",
                    _kind_coherent(effective_kind_entry, consumption, deployment),
                ),
                (
                    "dependency_identity_dimensions_resolved",
                    _kind_identity_dimensions_resolved(effective_kind_entry, identity),
                ),
                ("admission_requirements_resolved", exception_declarations_met),
            )
            if not met
        ]
        if effective_kind_entry is not None
        else []
    )
    manifest_unresolved = (
        list(unresolved)
        + [f"resolved_manifest_gate:{name}" for name in failed_checks]
        + list(stage_resolution.failure_names)
        + list(topology_facts.unresolved)
        + list(stage_profile_unloaded)
        + [f"product_kind:{field}:not_declared" for field in missing_kind_declarations]
        + [f"product_kind_exception:{name}" for name in exception_failures]
        + [
            f"product_kind_exception:effective_obligation:{name}"
            for name in exception_obligation_failures
        ]
        + [f"authority_lock:{failure}" for failure in lock_failures]
        + refused_behavior
    )

    # Under the topology-inputs gate only: a manifest whose unresolved set names a decision made from
    # the candidate fields is candidate output and says so. Stage 11 blocks on its own only through
    # the candidate record (its admitted failure is a named gate check). Otherwise nothing candidate
    # enters the manifest, and it is the document it is without the gate.
    names_candidate_decision = (
        topology_inputs is not None
        and topology_inputs.label is not None
        and bool(
            topology_facts.candidate_decisions
            or PROVIDER_STAGE in stage_resolution.newly_named
        )
    )
    topology_inputs_label = consumed_label(t, topology_inputs)

    manifest_product = {"id": product_id, "kind": kind, "archetype_ref": archetype}
    if exception_declared:
        # The exact declared exception coordinate is preserved whenever the topology declares one.
        manifest_product["kind_exception_ref"] = exception_claim

    manifest = {
        "schema": "l9.product-manifest/v1",
        "product": manifest_product,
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
            "global_baseline_revision": byte_baseline,
            # Non-authoritative provenance: what the lock declared where it differs from the
            # bytes. Absent when the lock's labels already name its bytes' revision.
            **({"declared_labels": declared_labels} if declared_labels else {}),
        },
        "identity": t.get("identity", {}),
        "requirements": t.get("requirements", {}),
        "capabilities": t.get("capabilities", {}),
        "architecture": t.get("architecture", {}),
        "ports": t.get("ports", {}),
        "adapters": t.get("adapters", {}),
        # v3.29.0 (ADR-026): interfaces and effects are preserved exactly, and are required, when
        # the source topology declares them; implementation lowering takes action routing and
        # consequential-operation idempotency only from here.
        **{
            section: t[section]
            for section in (
                *_MANIFEST_DECLARED_SECTIONS,
                *(
                    _MANIFEST_SERVICE_SECTIONS
                    if _SIGN_IN_KIND_REQUIREMENT in kind_requires
                    and _IMPLEMENTATION_IR_V4_SCHEMA_CATALOG
                    in (
                        _catalog_pins_for_revision(_lock_source_revision(lock) or "")
                        or ()
                    )
                    else ()
                ),
            )
            if section in t
        },
        "relationships": t.get("relationships", {}),
        "technology": t.get("technology", {}),
        # ADR-0013: a target binding's declared selection reads ``build.target_binding_refs`` of
        # the resolved manifest (binding_catalog.yaml, python-dependency-package@1 ``selection``),
        # both to resolve and to refuse. Carried verbatim, and only when the ProductTopology
        # declares it, so a manifest whose topology does not keeps its shape and digest.
        **_declared_target_binding_refs(t),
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
                if conformance_applicable and profile_bindings is None
                else None
            ),
            **(
                {"resolved_profile_bindings": profile_bindings.resolved}
                if profile_bindings is not None
                else {}
            ),
        },
        "repository_runtime": {"compiler_domain_ledgers": repo_ledgers},
        # W2-RG03: a kind whose law requires an installable artifact gets its Python distribution
        # plan through the admitted pyproject binding. Every other manifest keeps its prior shape.
        **(
            {
                "distribution_plan": distribution_plan(
                    repository=r,
                    binding_catalog=_pinned_catalog(lock, lock_root, _BINDING_CATALOG),
                    # E-135: no admitted binding resolves the Python ecosystem for this kind.
                    ecosystem_resolution=None,
                )
            }
            if distribution_plan_applies(governing_kind_entry)
            else {}
        ),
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
            **(
                {"conformance_profile_paths": profile_bindings.paths}
                if profile_bindings is not None
                else {}
            ),
            "contract_catalog_path": _portable_path(contract_catalog_path, repo_root),
            "contract_catalog_digest": contract_catalog_digest,
            # Digest of the resolved target-owned contract closure (identity -> declaring-content digest),
            # so a material change to target contract bytes under an unchanged identity changes this manifest.
            "target_contract_closure_digest": (
                digest(target_contract_index)
                if target_contract_index is not None
                else None
            ),
            # The compiled packages this product was resolved against (docs/adr/0023).
            **({_CONSUMED_PACKAGES: consumed} if consumed else {}),
        },
        **(
            {"pending_admission": topology_inputs_label}
            if names_candidate_decision
            else {}
        ),
        "resolved_manifest_gate": required_checks,
        "unresolved": manifest_unresolved,
        # Stage-classified records exist only when there is a material unknown to classify. A
        # manifest without one keeps its prior shape and digest, and the build gate judges it by
        # the original fail-closed rule.
        **({"unresolved_unknowns": unresolved_records} if unresolved_records else {}),
    }
    record_compilation(manifest, conformance_compilation.record)
    manifest["manifest_digest"] = _digest_of_declared(
        manifest,
        product_topology=t,
        repository_spec=r,
        workflow_spec=w,
        semantics_lock=lock,
    )
    workflow_ir: dict[str, Any] = {
        "schema": "l9.workflow-ir/v1",
        "source_digest": wload.digest,
        "payload": w,
    }
    # SCE-REL C-W1: workflow.calculus_ref is optional. An absent declaration is reported as
    # not declared, never filled in; a declared one has already resolved at Stage 1 and the IR
    # keeps its prior shape.
    workflow_decl = w.get("workflow")
    if not isinstance(workflow_decl, dict) or "calculus_ref" not in workflow_decl:
        workflow_ir["calculus_ref"] = {"status": "not_declared", "value": None}
    return ProductBuild(
        {
            "schema": "l9.product-topology-ir/v1",
            "source_digest": tload.digest,
            "payload": t,
        },
        {"schema": "l9.repository-ir/v1", "source_digest": rload.digest, "payload": r},
        workflow_ir,
        manifest,
        resolved,
        tuple(manifest_unresolved),
        target_contract_index=target_contract_index,
        target_contract_index_known=True,
        stage_verdicts=stage_verdicts,
        stage_qualification=stage_resolution.record(),
        conformance_stages=conformance_compilation.record,
        pattern_obligations=topology_facts.pattern_obligations,
        provider_compatibility=topology_facts.provider_compatibility,
        topology_inputs_label=topology_inputs_label,
        workflow_lowering=workflow_lowering,
        adapter_compositions=compositions,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Compilation Stage 14 (implementation): resolved ProductManifest -> ImplementationIR
# ─────────────────────────────────────────────────────────────────────────────

_IMPLEMENTATION_IR_FILE = "implementation-ir.yaml"
_IMPLEMENTATION_RECEIPT_FILE = "implementation-ir.receipt.yaml"
_IMPLEMENTATION_OPERATION = "implementation"
# ADR-0013: the stage's residual obligations. Compiler-owned evidence beside the IR and its
# receipt, never a canonical schema: l9.schema/implementation-ir@1 and @2 have no slot for an
# obligation that is not an action, a port, an adapter or the composition root.
_IMPLEMENTATION_RESIDUALS_FILE = "implementation-residuals.yaml"
_IMPLEMENTATION_RESIDUALS_SCHEMA = "l9.semantic-compiler.implementation-residuals/v1"
_COMPILER_OWNED = "compiler_owned_not_admitted"
_RESIDUAL_RESULT = "unresolved"
# The Stage 14 receipt's verification_basis entry that names the document and its digest.
_RESIDUALS_BASIS = "residual_obligations"


@dataclass(frozen=True)
class ImplementationBuild:
    implementation_ir: dict
    receipt: dict
    blockers: tuple[dict, ...]
    # ADR-0013: what the WorkflowSpec leaves to the product (pass bodies, guard predicates, signal
    # routing, input bindings, prose transition rules, the outcome classifier). None only when the
    # product build carried no lowered workflow. Evidence beside the IR: it is not part of the IR
    # or of ``realizable``, and it is never counted as realized; the receipt names its digest only.
    residuals: dict | None = dataclass_field(default=None, compare=False)
    # Why each blocker is one, causes first, for a report. Not part of the IR, the receipt or any file.
    diagnostics: tuple[dict, ...] = dataclass_field(default=(), compare=False)

    @property
    def realizable(self) -> bool:
        """True only when no required obligation is unresolved; optional ports never block."""
        return not self.blockers


def _count_by_kind(obligations: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for obligation in obligations:
        kind = str(obligation.get("kind"))
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


def implementation_residuals(build: ProductBuild, ir: Mapping[str, Any]) -> dict | None:
    """The residual obligations of one Stage 14 output, as a compiler-owned document (ADR-0013).

    Read only from the lowered workflow the product build carries
    (``passes/workflow_lowering.py``); nothing is interpreted, completed or defaulted. The lowered
    pass-pipeline / state form itself is not copied here: no admitted schema licenses its
    publication (``publish_lowered_workflow``). Only its identity, its counts and the obligations
    it could not lower are reported. Every obligation is ``unresolved`` and none is realized.
    """
    lowered = build.workflow_lowering
    if lowered is None:
        return None
    verify_lowered_workflow(lowered)
    obligations = [
        {**copy.deepcopy(dict(entry)), "result": _RESIDUAL_RESULT}
        for entry in lowered["residual_obligations"]
    ]
    document: dict[str, Any] = {
        "schema": _IMPLEMENTATION_RESIDUALS_SCHEMA,
        "status": _COMPILER_OWNED,
        "product_ref": (ir.get("subject") or {}).get("product_ref"),
        "implementation_ir": {"schema": ir.get("schema"), "digest": digest(ir)},
        "workflow_lowering": {
            "schema": lowered["schema"],
            "status": lowered["status"],
            "digest": lowered["digest"],
            "source": copy.deepcopy(dict(lowered["source"])),
            "passes": len(lowered["passes"]),
            "pass_body_seams": [seam["id"] for seam in residual_seams(lowered)],
            "unreachable_states": list(lowered["unreachable_states"]),
            # The limit of this account: what the lowering does not read is named, not judged.
            "sections_not_covered": list(lowered["sections_not_covered"]),
            "publication": {
                "status": "refused",
                "refusal": UNLICENSED_PROJECTION,
                "foundation_obligation": _WORKFLOW_FOUNDATION_OBLIGATION,
            },
        },
        "residual_obligations": obligations,
        "summary": {
            "total": len(obligations),
            "by_kind": _count_by_kind(obligations),
        },
        "realization": {
            "status": "not_claimed",
            "reason": (
                "a residual obligation is product-owned work the semantics do not determine; "
                "none is generated, defaulted or counted as realized"
            ),
        },
    }
    uncovered = capabilities_without_operation(build.product_manifest)
    if uncovered:
        document["capabilities_without_operation"] = uncovered
    document["document_digest"] = digest(document)
    return normalize(document)


def residuals_summary(residuals: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The report form of a residuals document: its identity and counts, or None without one."""
    if residuals is None:
        return None
    return {
        "schema": residuals["schema"],
        "document_digest": residuals["document_digest"],
        "total": residuals["summary"]["total"],
        "by_kind": dict(residuals["summary"]["by_kind"]),
        "unreachable_states": list(
            residuals["workflow_lowering"]["unreachable_states"]
        ),
        # ``total`` counts what the lowering reads; the document names what it does not.
        "sections_not_covered": len(
            residuals["workflow_lowering"]["sections_not_covered"]
        ),
        **{
            key: [entry["capability_ref"] for entry in residuals[key]]
            for key in ("capabilities_without_operation",)
            if key in residuals
        },
    }


def _load_authority_lock(authority_lock_path) -> dict:
    """The semantics lock as a mapping, or a typed refusal (never a traceback).

    Every stage reads the lock through here; :func:`verify_product_lock` alone judges raw bytes.

    A missing or unreadable lock file refuses exactly as any other missing declaration input does
    (:func:`_missing_declaration_input`); bytes that are not one YAML mapping, or an
    ``authority``, ``current_global_sources`` or source entry that is not one, are an invalid spec.
    """
    _require_declaration_input(authority_lock_path, "authority_lock")
    try:
        document = safe_load_yaml(Path(authority_lock_path).read_text())
    except OSError:
        raise _missing_declaration_input(
            authority_lock_path, "authority_lock"
        ) from None
    except ValueError as exc:
        raise InvalidSpec(
            "semantics lock is not parseable YAML",
            diagnostics={"authority_lock": str(authority_lock_path), "error": str(exc)},
        ) from None
    if not isinstance(document, dict):
        raise InvalidSpec(
            "semantics lock is not a mapping",
            diagnostics={"authority_lock": str(authority_lock_path)},
        )
    authority = document.get("authority", {})
    sources = (
        authority.get("current_global_sources", {})
        if isinstance(authority, dict)
        else {}
    )
    entries = sources.items() if isinstance(sources, dict) else ()
    malformed = [
        field
        for field, value in (
            ("authority", authority),
            ("authority.current_global_sources", sources),
            *((f"authority.current_global_sources.{k}", v) for k, v in entries),
        )
        if not isinstance(value, dict)
    ]
    if malformed:
        raise InvalidSpec(
            "semantics lock fields are not mappings",
            diagnostics={
                "authority_lock": str(authority_lock_path),
                "fields": malformed,
            },
        )
    return document


def behavior_contract_schema(authority_lock_path) -> dict | None:
    """The admitted behavior-contract schema the lock binds, or None."""
    return _pinned_catalog(
        _load_authority_lock(authority_lock_path),
        Path(authority_lock_path).resolve().parent,
        _BEHAVIOR_CONTRACT_SCHEMA_CATALOG,
    )


def _authority_pins(authority: ImplementationAuthority) -> dict:
    """The catalog pins of *authority*'s own revision: what a receipt over it names.

    A historical replay names its replay coordinates, never the current pin's. A candidate
    revision has no pin table; its receipt names the candidate catalogs itself.
    """
    return _catalog_pins_for_revision(authority.revision) or _CANONICAL_CATALOG_PINS


def _require_schema(
    schema: Mapping[str, Any], artifact: str, const: str, rules: Collection[str]
) -> None:
    kind = ((schema.get("properties") or {}).get("schema") or {}).get("const")
    unknown = sorted(set(schema.get("semantic_rules") or ()) ^ set(rules))
    if schema.get("artifact_id") != artifact or kind != const or unknown:
        raise InvalidSpec(
            f"the schema is not the {artifact} this compiler implements",
            diagnostics={
                "artifact_id": schema.get("artifact_id"),
                "schema_const": kind,
                "rules_not_implemented_or_missing": unknown,
            },
        )


# The ImplementationIR contracts a binding with generated behavior may name: which binding names it, its
# catalog, its artifact id, its schema const and the rules this compiler checks.
_IMPLEMENTATION_CONTRACTS: tuple[tuple[Any, ...], ...] = (
    (
        binding_consumes_ir_v3,
        _IMPLEMENTATION_IR_V3_SCHEMA_CATALOG,
        IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT,
        IMPLEMENTATION_IR_V3_SCHEMA,
        V3_RULE_CHECKS,
    ),
    (
        binding_consumes_ir_v4,
        _IMPLEMENTATION_IR_V4_SCHEMA_CATALOG,
        IMPLEMENTATION_IR_V4_SCHEMA_ARTIFACT,
        IMPLEMENTATION_IR_V4_SCHEMA,
        V4_RULE_CHECKS,
    ),
)


def _behavior_authority(
    authority: ImplementationAuthority,
    pinned: Callable[[str], dict | None],
    target_binding: str,
) -> ImplementationAuthority:
    """*authority* with the admitted contracts of a binding that generates behavior.

    The lock binds them, at its own revision, or the build is refused: a binding is never lowered from
    another ImplementationIR contract than its rules name, and never without its behavior schema.
    """
    wanted = {_BEHAVIOR_CONTRACT_SCHEMA_CATALOG}
    binding = authority.binding(target_binding)
    contract_of = next(
        (
            contract
            for consumes, *contract in _IMPLEMENTATION_CONTRACTS
            if consumes(binding)
        ),
        None,
    )
    if contract_of is not None:
        wanted.add(contract_of[0])
    documents = {name: pinned(name) for name in sorted(wanted)}
    missing = [name for name, document in documents.items() if document is None]
    if missing:
        raise UnresolvedReference(
            "the target binding generates behavior, but the lock does not bind the admitted "
            "contracts of it at the pinned revision",
            diagnostics={
                "catalogs": missing,
                "binding_ref": target_binding,
                "lock_revision": authority.revision,
                "revision": _CANONICAL_AUTHORITY_REVISION,
            },
        )
    schema = documents[_BEHAVIOR_CONTRACT_SCHEMA_CATALOG] or {}
    _require_schema(
        schema,
        BEHAVIOR_CONTRACT_SCHEMA_ARTIFACT,
        BEHAVIOR_CONTRACT_SCHEMA,
        IMPLEMENTED_RULES,
    )
    require_behavior_binding(authority.binding(PYTHON_BEHAVIOR_BINDING))
    if contract_of is not None:
        catalog, artifact, const, checks = contract_of
        contract = documents[catalog] or {}
        _require_schema(contract, artifact, const, checks)
        authority = replace(authority, schema=contract)
    return replace(authority, behavior_schema=schema)


def implementation_authority(
    authority_lock_path, *, target_binding: str | None = None
) -> ImplementationAuthority:
    """The Stage 14 authority: each catalog pinned, byte-verified and bound at one revision.

    Without *target_binding* the ImplementationIR contract is ``l9.schema/implementation-ir@1``, as
    before. With it, the contract is the one the named binding's own rules declare: a binding that
    declares CONSUMES_IMPLEMENTATION_IR_V2_RULE is lowered from the pinned, admitted
    ``l9.schema/implementation-ir@2``, and every other binding from ``@1``. At the current revision
    a lock that does not bind the v2 contract for such a binding is refused, never downgraded. A
    historical replay revision never pinned the v2 contract (``_REPLAY_UNPINNED_CATALOGS``), so its
    lock keeps the ``@1`` output it produced when that revision was current. A binding that maps
    generated behavior also brings the admitted contracts of it (:func:`_behavior_authority`).
    """
    lock = _load_authority_lock(authority_lock_path)
    lock_root = Path(authority_lock_path).resolve().parent
    documents = {
        name: _pinned_catalog(lock, lock_root, name)
        for name in _IMPLEMENTATION_AUTHORITY_CATALOGS
    }
    missing = sorted(name for name, document in documents.items() if document is None)
    lock_revision = _lock_source_revision(lock)
    if missing or lock_revision is None:
        raise UnresolvedReference(
            "implementation authority catalogs are not bound at one pinned revision",
            diagnostics={
                "catalogs": missing,
                "lock_revision": lock_revision,
                "revision": _CANONICAL_AUTHORITY_REVISION,
            },
        )
    # The authority is labelled with the lock's one source revision: a historical replay (a lock
    # coherent at a prior revision) is never labelled as the current revision.
    authority = ImplementationAuthority(
        revision=lock_revision,
        schema=documents[_IMPLEMENTATION_IR_SCHEMA_CATALOG] or {},
        binding_catalog=documents[_BINDING_CATALOG] or {},
        technology_catalog=documents[_TECHNOLOGY_CAPABILITIES_CATALOG] or {},
    )
    if binding_generates_behavior(authority.binding(target_binding)):
        return _behavior_authority(
            authority,
            lambda name: _pinned_catalog(lock, lock_root, name),
            str(target_binding),
        )
    if target_binding is None or not binding_consumes_ir_v2(
        authority.binding(target_binding)
    ):
        return authority
    if lock_revision in _REPLAY_UNPINNED_CATALOGS and (
        _IMPLEMENTATION_IR_V2_SCHEMA_CATALOG in _REPLAY_UNPINNED_CATALOGS[lock_revision]
    ):
        return authority
    schema = _pinned_catalog(lock, lock_root, _IMPLEMENTATION_IR_V2_SCHEMA_CATALOG)
    if schema is None:
        raise UnresolvedReference(
            "the target binding consumes l9.implementation-ir/v2, but the lock does not bind "
            "its admitted contract at the pinned revision",
            diagnostics={
                "catalogs": [_IMPLEMENTATION_IR_V2_SCHEMA_CATALOG],
                "binding_ref": target_binding,
                "lock_revision": lock_revision,
                "revision": _CANONICAL_AUTHORITY_REVISION,
            },
        )
    return replace(authority, schema=schema)


def _with_product_behavior(
    authority: ImplementationAuthority,
    build: ProductBuild,
    *,
    target_binding: Any,
    repo_root: Path,
) -> ImplementationAuthority:
    """*authority* with *build*'s behavior contracts resolved; unchanged for an admitted authority.

    Stage 14 and every Stage 15 revalidation call it, so the documents are read again there.
    """
    return bind_behavior_contracts(
        authority,
        binding_ref=target_binding,
        topology=build.product_topology_ir.get("payload") or {},
        repository=build.repository_ir.get("payload") or {},
        repo_root=repo_root,
        compositions=build.adapter_compositions,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Candidate l9.implementation-ir/v2 authority (an unadmitted revision; named gate only)
#
# l9.schema/implementation-ir@2 itself is admitted and pinned (implementation_authority above). The
# gate is re-scoped, not removed: it is the only way to read the v2 contract and the binding catalog
# of a *candidate* revision this compiler does not pin, and what it produces stays labelled pending
# admission.
# ─────────────────────────────────────────────────────────────────────────────

_SHA1_REVISION = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class ImplementationV2Candidate:
    """The candidate Stage 14 authority and its pending-admission label.

    The admitted pin (``_CANONICAL_AUTHORITY_REVISION``) is never moved: the ProductManifest is
    still built and locked at it, and every catalog read here at *candidate_revision* is labelled
    a candidate in ``label``. Nothing produced under it is admitted or operationally realized.
    """

    authority: ImplementationAuthority
    label: dict


def implementation_v2_gate(gate: Any) -> None:
    """The exact named gate, or a typed refusal (an unknown gate never silently compiles)."""
    if gate != IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for l9.implementation-ir/v2",
            diagnostics={
                "gate": gate,
                "expected": IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
            },
        )


def _candidate_catalog(store, tree: str, name: str, revision: str) -> tuple[dict, dict]:
    raw = _canonical_blob(store, tree, name)
    if raw is None:
        raise UnresolvedReference(
            "candidate catalog absent at the candidate revision",
            diagnostics={"catalog": name, "candidate_revision": revision},
        )
    strict_candidate_preflight(name, raw)
    document = load_document_bytes(name, raw).document
    if not isinstance(document, dict):
        raise InvalidSpec(
            "candidate catalog is not a mapping", diagnostics={"catalog": name}
        )
    record = {
        "catalog": f"{_CANONICAL_CATALOG_ROOT}/{name}",
        "artifact_id": document.get("artifact_id"),
        "blob_sha": _git_blob_sha(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "semantic_digest": digest(document),
        "authority_status": "candidate",
    }
    return document, record


def candidate_implementation_authority(
    authority_lock_path,
    *,
    gate: Any,
    authority_root,
    candidate_revision: Any,
) -> ImplementationV2Candidate:
    """The ``l9.schema/implementation-ir@2`` candidate authority, under the named gate only.

    Reads exactly the v2 schema and the binding catalog at *candidate_revision* from the object
    store at *authority_root*. The technology catalog stays the admitted pinned one and must be
    byte-identical at the candidate revision; any other difference is refused, not merged.
    """
    implementation_v2_gate(gate)
    if (
        authority_root is None
        or not isinstance(candidate_revision, str)
        or not (_SHA1_REVISION.match(candidate_revision))
    ):
        raise InvalidRequest(
            "the v2 candidate is read only from an authority root at an exact candidate revision",
            diagnostics={
                "authority_root": authority_root is not None,
                "candidate_revision": candidate_revision,
            },
        )
    admitted = implementation_authority(authority_lock_path)
    store, tree = _canonical_tree(authority_root, candidate_revision)
    schema, schema_record = _candidate_catalog(
        store, tree, _IMPLEMENTATION_IR_V2_SCHEMA_CATALOG, candidate_revision
    )
    shape = (schema.get("properties") or {}).get("schema") or {}
    if (
        schema.get("artifact_id") != IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT
        or schema.get("successor_of") != IMPLEMENTATION_IR_V1_SCHEMA_ARTIFACT
        or shape.get("const") != IMPLEMENTATION_IR_V2_SCHEMA
    ):
        raise InvalidSpec(
            "candidate schema is not the l9.schema/implementation-ir@2 successor of @1",
            diagnostics={
                "artifact_id": schema.get("artifact_id"),
                "successor_of": schema.get("successor_of"),
                "schema_const": shape.get("const"),
            },
        )
    bindings, binding_record = _candidate_catalog(
        store, tree, _BINDING_CATALOG, candidate_revision
    )
    if bindings.get("artifact_id") != _CANONICAL_CATALOG_PINS[_BINDING_CATALOG][0]:
        raise InvalidSpec(
            "candidate binding catalog is not the canonical binding catalog",
            diagnostics={"artifact_id": bindings.get("artifact_id")},
        )
    technology_raw = _canonical_blob(store, tree, _TECHNOLOGY_CAPABILITIES_CATALOG)
    technology_pin = _CANONICAL_CATALOG_PINS[_TECHNOLOGY_CAPABILITIES_CATALOG][1]
    if technology_raw is None or _git_blob_sha(technology_raw) != technology_pin:
        raise RevisionMismatch(
            "the technology catalog differs at the candidate revision; it is not consumed",
            diagnostics={
                "catalog": _TECHNOLOGY_CAPABILITIES_CATALOG,
                "admitted_blob_sha": technology_pin,
                "candidate_revision": candidate_revision,
            },
        )
    authority = ImplementationAuthority(
        revision=candidate_revision,
        schema=schema,
        binding_catalog=bindings,
        technology_catalog=admitted.technology_catalog,
    )
    label = {
        "gate": IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
        "status": IMPLEMENTATION_IR_V2_PENDING_ADMISSION,
        "admitted": False,
        "operational_realization": "not_claimed",
        "admitted_authority_revision": _CANONICAL_AUTHORITY_REVISION,
        "manifest_authority_revision": admitted.revision,
        "candidate_authority_revision": candidate_revision,
        "candidate_catalogs": [schema_record, binding_record],
        "admitted_catalogs": [
            {
                "catalog": f"{_CANONICAL_CATALOG_ROOT}/{_TECHNOLOGY_CAPABILITIES_CATALOG}",
                "blob_sha": technology_pin,
                "authority_status": "admitted",
            }
        ],
    }
    return ImplementationV2Candidate(authority, label)


def require_public_surface_capabilities(build: ProductBuild) -> None:
    """Refuse a public surface whose capability the topology does not declare, naming the surface.

    Judged where a surface is published. Stage 14 owns every other rule of a surface: its shape, its
    unique id, and a contract an inbound port carries, which that port's own gate resolves
    (``passes/implementation.py`` ``_admit_public_surfaces``). It relates no capability.
    """
    declared = _declared_capability_refs(
        build.product_manifest.get("capabilities") or {}
    )
    surfaces = manifest_public_surfaces(build.product_manifest)
    unresolved = [
        {"surface": surface.get("id"), "capability_ref": surface["capability_ref"]}
        for surface in (surfaces if isinstance(surfaces, list) else [])
        if isinstance(surface, Mapping)
        and "capability_ref" in surface
        and not (
            _explicit_ref(surface["capability_ref"])
            and surface["capability_ref"] in declared
        )
    ]
    if unresolved:
        raise UnresolvedReference(
            "a public programmatic surface names a capability the product does not declare",
            diagnostics={"surfaces": unresolved},
        )


def _selection_not_evaluated(
    authority: ImplementationAuthority, binding_ref: str
) -> dict[str, Any] | None:
    """The statement that *binding_ref*'s declared ``selection`` was not evaluated, else None."""
    if "selection" not in (authority.binding(binding_ref) or {}):
        return None
    return {
        "status": "not_evaluated",
        "binding_ref": binding_ref,
        "reason": "the implementation stage does not evaluate the binding's declared selection; "
        "whether this binding is compatible with the product is not claimed",
    }


def compile_implementation(
    build: ProductBuild,
    *,
    authority_lock_path,
    repository_path,
    target_binding: str,
    candidate: ImplementationV2Candidate | None = None,
    binding_declared_ir: bool = False,
    stages: frozenset[str] = BUILD_STAGES,
) -> ImplementationBuild:
    """Lower *build*'s resolved ProductManifest to a validated ImplementationIR plus its receipt.

    Refusals are typed and leave no receipt. A produced IR that still records a required
    obligation as unresolved is valid evidence but not realizable: its receipt result is
    ``unresolved``, never ``pass``.

    With *binding_declared_ir* the admitted route lowers from the ImplementationIR contract the
    target binding's own rules declare (:func:`implementation_authority` with the binding): a
    binding that consumes ``l9.implementation-ir/v2`` yields the admitted v2 IR, with no
    pending-admission label. Without it the output is the v1 output for every binding. The Stage 14
    command passes it, and so does ``birth-closure`` for a non-node product (operator ruling
    2026-12-22, docs/adr/0014). Its node branch does not: no node binding consumes v2.

    With *candidate* (only from ``candidate_implementation_authority`` or
    ``behavior_candidate.candidate_behavior_authority``, each under its named gate), the IR is lowered
    from that authority at an unadmitted revision and its receipt carries the pending-admission label.

    *stages* are the build stages a material unknown of the product must not block. The Stage 14 command
    names its own alone, because its output is an analysis; every stage that builds on it asks for all.
    """
    require_declared_shapes(
        build.product_topology_ir.get("payload"), build.repository_ir.get("payload")
    )
    repo_root = Path(repository_path).resolve().parent
    if candidate is not None:
        authority = candidate.authority
        require_consumed_ir(authority, target_binding)
    elif binding_declared_ir:
        authority = implementation_authority(
            authority_lock_path, target_binding=target_binding
        )
    else:
        authority = implementation_authority(authority_lock_path)
        if binding_generates_behavior(authority.binding(target_binding)):
            authority = implementation_authority(
                authority_lock_path, target_binding=target_binding
            )
    authority = _with_product_behavior(
        authority, build, target_binding=target_binding, repo_root=repo_root
    )
    # W2-RG02: the target binding's declared selection, under the ImplementationIR v2 candidate route
    # only. The admitted path passes no product kinds and never evaluates a selection, so its output is
    # unchanged. The behavior-contract route follows the admitted one: Stage 15 evaluates it.
    selection = (
        select_declared_binding(
            build.product_manifest,
            resolved=build.resolved,
            authority=authority,
            binding_ref=target_binding,
            product_kinds=_pinned_catalog(
                _load_authority_lock(authority_lock_path),
                Path(authority_lock_path).resolve().parent,
                _PRODUCT_KIND_CATALOG,
            ),
        )
        if candidate is not None and candidate.authority.behavior_schema is None
        else None
    )
    if selection is not None:
        # A label, never admission: the binding whose selection was evaluated is a candidate read at
        # the exact candidate revision consumed, so a later candidate head can be rebound unambiguously.
        selection = {
            **selection,
            "binding_authority_status": "candidate_not_admitted",
            "candidate_revision": authority.revision,
        }
    ir = lower_implementation_ir(
        manifest=build.product_manifest,
        topology_ir=build.product_topology_ir,
        resolved=build.resolved,
        authority=authority,
        binding_ref=target_binding,
        repo_root=repo_root,
        compiler_version=SemanticCompiler.version,
        pattern_placements=build.pattern_obligations.get("placements") or (),
        stages=stages,
    )
    blockers = tuple(realization_blockers(ir))
    selection_blocked = selection_blocks_realization(selection)
    if candidate is None and authority.carries_public_surfaces:
        # The admitted v2 and v3 route does not evaluate the binding's declared selection (ADR-0012), and
        # its receipt says so: ``pass`` is a claim about the lowering, never about selection.
        selection = _selection_not_evaluated(authority, target_binding)
    # The receipt names the catalogs actually consumed: the pins of the authority's own revision,
    # and the v2 contract in place of v1 when the admitted route lowered from it.
    revision_pins = _authority_pins(authority)
    contract = _IMPLEMENTATION_IR_SCHEMA_CATALOG
    if candidate is None and authority.carries_public_surfaces:
        contract = (
            _IMPLEMENTATION_IR_V4_SCHEMA_CATALOG
            if authority.emits_v4
            else _IMPLEMENTATION_IR_V3_SCHEMA_CATALOG
            if authority.emits_v3
            else _IMPLEMENTATION_IR_V2_SCHEMA_CATALOG
        )
    consumed = {name: name for name in _IMPLEMENTATION_AUTHORITY_CATALOGS}
    consumed[_IMPLEMENTATION_IR_SCHEMA_CATALOG] = contract
    if candidate is None and authority.behavior_schema is not None:
        consumed[_BEHAVIOR_CONTRACT_SCHEMA_CATALOG] = _BEHAVIOR_CONTRACT_SCHEMA_CATALOG
    pins = {
        name: revision_pins.get(source, _CANONICAL_CATALOG_PINS[name])
        for name, source in consumed.items()
    }
    manifest = build.product_manifest
    inputs = [
        {"ref": "l9.product-manifest/v1", "digest": manifest["manifest_digest"]},
        *(
            {"ref": artifact_id, "digest": semantic}
            for artifact_id, _, semantic in pins.values()
        ),
    ]
    governing: dict[str, Any] = {
        "authority_revision": authority.revision_ref,
        "authority_status": "candidate_not_admitted",
        "target_binding": target_binding,
        "stage": STAGE,
    }
    if candidate is not None:
        # Only under the gate, so default receipts are unchanged. A label, never admission.
        inputs = [
            inputs[0],
            *(
                {"ref": record["artifact_id"], "digest": record["semantic_digest"]}
                for record in candidate.label["candidate_catalogs"]
            ),
            *(
                {"ref": pins[name][0], "digest": pins[name][2]}
                for name in (
                    PurePosixPath(record["catalog"]).name
                    for record in candidate.label["admitted_catalogs"]
                )
            ),
        ]
        governing["pending_admission"] = copy.deepcopy(candidate.label)
    elif build.topology_inputs_label is not None:
        # The product build read gated candidate fields, so what is lowered from it is candidate
        # output too: labelled, and refused by every admitted consumer.
        governing["pending_admission"] = copy.deepcopy(
            dict(build.topology_inputs_label)
        )
    residuals = implementation_residuals(build, ir)
    receipt = emit_receipt(
        subject_ref=str(manifest["product"]["id"]),
        operation=_IMPLEMENTATION_OPERATION,
        # The behavior contracts the IR was lowered from: a changed document changes this receipt.
        inputs=[*inputs, *(dict(e) for e in ir["provenance"]["behavior_contracts"])],
        profile={
            "ref": COMPILATION_PROFILE,
            "digest": (manifest.get("compiler") or {}).get("profile_digest"),
        },
        output={"ref": authority.ir_schema, "digest": digest(ir)},
        governing=governing,
        result="unresolved" if blockers or selection_blocked else "pass",
        verification={
            "shape": "pass",
            "semantic_rules_checked": len(authority.rules),
            "semantic_rules": "pass",
            "realization_blockers": [b["obligation_ref"] for b in blockers],
            # Present only for a binding that declares a selection: its evaluation under the
            # candidate route, or the statement that the admitted v2 route did not evaluate it.
            **({"binding_selection": selection} if selection is not None else {}),
            # The document written beside the IR, bound here so that a missing or replaced one
            # fails verification (verify_implementation_build).
            **(
                {
                    _RESIDUALS_BASIS: {
                        "ref": residuals["schema"],
                        "digest": residuals["document_digest"],
                    }
                }
                if residuals is not None
                else {}
            ),
        },
        compiler_version=SemanticCompiler.version,
    )
    return ImplementationBuild(
        ir,
        normalize(asdict(receipt)),
        blockers,
        residuals=residuals,
        diagnostics=tuple(
            blocker_diagnostics(
                ir,
                manifest=build.product_manifest,
                authority=authority,
                repo_root=repo_root,
            )
        ),
    )


def write_implementation_build(
    build: ImplementationBuild, output_dir
) -> tuple[Path, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ir_path, receipt_path = (
        out / _IMPLEMENTATION_IR_FILE,
        out / _IMPLEMENTATION_RECEIPT_FILE,
    )
    documents = [
        (ir_path, build.implementation_ir),
        (receipt_path, build.receipt),
    ]
    residuals_path = out / _IMPLEMENTATION_RESIDUALS_FILE
    if build.residuals is not None:
        documents.append((residuals_path, build.residuals))
    else:
        # No residuals were computed: an earlier run's document must not stand beside this IR.
        residuals_path.unlink(missing_ok=True)
    for path, document in documents:
        atomic_write_if_changed_text(
            path, yaml.safe_dump(document, sort_keys=True, allow_unicode=True)
        )
    # The gated writer re-reads its own candidate output; every other reader refuses it.
    verify_implementation_build(
        out,
        allow_pending_admission="pending_admission"
        in (build.receipt.get("governing_coordinates") or {}),
    )
    return ir_path, receipt_path


def clear_implementation_build(output_dir) -> None:
    """Remove this stage's own outputs, so a refused rebuild cannot leave a prior ``pass`` behind."""
    out = Path(output_dir)
    for name in (
        _IMPLEMENTATION_RECEIPT_FILE,
        _IMPLEMENTATION_IR_FILE,
        _IMPLEMENTATION_RESIDUALS_FILE,
    ):
        (out / name).unlink(missing_ok=True)


def refuse_pending_admission(
    ir: Any, receipt: Any, *, admitted_schemas: tuple[str, ...] | None = None
) -> None:
    """No consumer reads a pending-admission ImplementationIR as admitted output.

    Admitted consumers accept only an admitted ImplementationIR whose receipt carries no
    pending-admission label: ``l9.implementation-ir/v1``, or ``/v2`` lowered on the admitted route.
    A candidate v2 output (the named gate) is evidence for the Foundation, never input. A consumer
    that lowers only one of the two (Stage 15 lowers only v1) names it in *admitted_schemas*.
    """
    governing = (receipt or {}).get("governing_coordinates") or {}
    schema = ir.get("schema") if isinstance(ir, Mapping) else None
    accepted = admitted_schemas or (
        IMPLEMENTATION_IR_SCHEMA,
        IMPLEMENTATION_IR_V2_SCHEMA,
        IMPLEMENTATION_IR_V3_SCHEMA,
        IMPLEMENTATION_IR_V4_SCHEMA,
    )
    if schema not in accepted or "pending_admission" in governing:
        raise UnsatisfiedPrecondition(
            "ImplementationIR is a pending-admission candidate, not admitted input",
            diagnostics={
                "schema": schema,
                "pending_admission": (governing.get("pending_admission") or {}).get(
                    "status"
                ),
            },
        )


def verify_implementation_build(
    output_dir, *, allow_pending_admission: bool = False
) -> dict:
    """The written IR still has the exact bytes its receipt claims; an altered IR fails closed.

    So does a residuals document the receipt names when it is missing, altered or replaced. A
    receipt written before the receipt named it claims none.

    A pending-admission (candidate v2) build is refused unless the caller is the gated writer
    itself, re-reading what it just wrote.
    """
    out = Path(output_dir)
    refuse_partial_output(out)
    receipt = _load_yaml_mapping(
        out / _IMPLEMENTATION_RECEIPT_FILE, "implementation receipt"
    )
    validate_receipt_document(receipt)
    ir = _load_yaml_mapping(out / _IMPLEMENTATION_IR_FILE, "implementation IR")
    claimed = (receipt.get("output") or {}).get("digest")
    if receipt.get("operation") != _IMPLEMENTATION_OPERATION or digest(ir) != claimed:
        raise RevisionMismatch(
            "ImplementationIR does not match its compilation receipt",
            diagnostics={"claimed": claimed, "observed": digest(ir)},
        )
    if not allow_pending_admission:
        refuse_pending_admission(ir, receipt)
    residuals = read_implementation_residuals(out, ir)
    named = (receipt.get("verification_basis") or {}).get(_RESIDUALS_BASIS)
    if named is not None:
        expected = named.get("digest")
        observed = (residuals or {}).get("document_digest")
        if observed != expected:
            raise RevisionMismatch(
                "implementation residuals are missing or are not the document the receipt names",
                diagnostics={"claimed": expected, "observed": observed},
            )
    return ir


def read_implementation_residuals(output_dir, ir: Mapping[str, Any]) -> dict | None:
    """The written residuals document, verified against itself and *ir*; None when absent.

    An altered document, or one written for another ImplementationIR, fails closed.
    """
    path = Path(output_dir) / _IMPLEMENTATION_RESIDUALS_FILE
    if not path.is_file():
        return None
    document = _load_yaml_mapping(path, "implementation residuals")
    body = {k: v for k, v in document.items() if k != "document_digest"}
    bound = (document.get("implementation_ir") or {}).get("digest")
    if (
        document.get("schema") != _IMPLEMENTATION_RESIDUALS_SCHEMA
        or document.get("document_digest") != digest(body)
        or bound != digest(ir)
    ):
        raise RevisionMismatch(
            "implementation residuals do not match their ImplementationIR",
            diagnostics={"claimed": bound, "observed": digest(ir)},
        )
    return document


# ─────────────────────────────────────────────────────────────────────────────
# Compilation Stage 15 (target_artifacts): validated ImplementationIR -> Python Gate Node
# ─────────────────────────────────────────────────────────────────────────────

_NODE_MANIFEST_FILE = "evidence/artifact-manifest.yaml"
_NODE_RECEIPT_FILE = "evidence/compilation-receipt.yaml"
_NODE_OPERATION = "target_artifacts"
# Compiler-local evidence shape (like the self-host proof), never a canonical schema.
_NODE_MANIFEST_SCHEMA = "l9.semantic-compiler.node-artifact-manifest/v1"


@dataclass(frozen=True)
class NodeBuild:
    plan: ArtifactPlan
    manifest: dict
    receipt: dict


def _require_candidate_label(
    receipt: Mapping[str, Any], candidate: ImplementationV2Candidate
) -> None:
    """A gated Stage 15 reads only the Stage 14 output of the exact same candidate."""
    label = (receipt.get("governing_coordinates") or {}).get("pending_admission")
    if label != candidate.label:
        raise RevisionMismatch(
            "the Stage 14 output was not produced under this candidate authority",
            diagnostics={
                "expected": candidate.label["candidate_authority_revision"],
                "observed": (label or {}).get("candidate_authority_revision"),
            },
        )


def _verified_implementation(
    product: ProductBuild,
    implementation: ImplementationBuild,
    authority: ImplementationAuthority,
    repo_root: Path,
    candidate: ImplementationV2Candidate | None = None,
) -> dict:
    """Admit only a realizable Stage 14 output whose bytes, receipt and rules still hold."""
    ir = implementation.implementation_ir
    receipt = implementation.receipt
    validate_receipt_document(receipt)
    # Stage 15 lowers only l9.implementation-ir/v1 (the Python Gate Node binding consumes v1).
    if candidate is None or ir.get("schema") != IMPLEMENTATION_IR_SCHEMA:
        refuse_pending_admission(
            ir, receipt, admitted_schemas=(IMPLEMENTATION_IR_SCHEMA,)
        )
    if candidate is not None:
        _require_candidate_label(receipt, candidate)
    claimed = (receipt.get("output") or {}).get("digest")
    if receipt.get("operation") != _IMPLEMENTATION_OPERATION or digest(ir) != claimed:
        raise RevisionMismatch(
            "ImplementationIR does not match its Stage 14 receipt",
            diagnostics={"claimed": claimed, "observed": digest(ir)},
        )
    if receipt.get("result") != "pass" or implementation.blockers:
        raise UnsatisfiedPrecondition(
            "ImplementationIR records unresolved required obligations; realization is refused",
            diagnostics={
                "blockers": [b.get("obligation_ref") for b in implementation.blockers]
            },
        )
    violations = implementation_ir_violations(
        ir,
        manifest=product.product_manifest,
        resolved=product.resolved,
        authority=authority,
        repo_root=repo_root,
    )
    if violations:
        raise StructuralValidationFailed(
            "ImplementationIR violates its canonical contract",
            diagnostics={"violations": violations},
        )
    return ir


def _bound_coordinates(value: Any) -> set[str]:
    """Every implementation_ref an obligation is ``bound`` to, wherever it sits in the IR."""
    found: set[str] = set()
    if isinstance(value, dict):
        if value.get("disposition") == "bound" and isinstance(
            value.get("implementation_ref"), str
        ):
            found.add(value["implementation_ref"])
        for item in value.values():
            found |= _bound_coordinates(item)
    elif isinstance(value, list):
        for item in value:
            found |= _bound_coordinates(item)
    return found


def _conformance_driver_seeds(
    repository: Mapping[str, Any], repo_root: Path
) -> tuple[str, ...]:
    """The declared conformance driver module as an import-closure seed, or nothing if undeclared.

    A declared driver that does not resolve (``resolve_driver_factory`` refusals) fails closed: the
    node cannot be shown to carry the product modules its conformance harness imports.
    """
    structure = repository.get("repository_structure")
    driver = (
        structure.get("conformance_driver") if isinstance(structure, Mapping) else None
    )
    if driver is None:
        return ()
    record, refusals = resolve_driver_factory(driver, repository, repo_root)
    if record is None:
        raise UnresolvedReference(
            "declared conformance driver does not resolve; its import closure cannot be packaged",
            diagnostics={
                "field": "repository_structure.conformance_driver",
                "refusals": refusals,
            },
        )
    return (record["module_path"],)


def _realization_records(realized: Sequence[Realization]) -> dict[str, Any]:
    """The manifest entry for the adapters whose source this compiler wrote from a declaration (docs/adr/0036)."""
    if not realized:
        return {}
    return {"port_realizations": [dict(r.record) for r in realized]}


def compile_node(
    product: ProductBuild,
    implementation: ImplementationBuild,
    *,
    authority_lock_path,
    repository_path,
    packaging_mode: str,
    topology_path=None,
    workflow_path=None,
    candidate: ImplementationV2Candidate | None = None,
) -> NodeBuild:
    """Stage 15: lower a validated, realizable ImplementationIR to a Python Gate Node package.

    The Stage 14 output is re-verified (receipt digest, realizability, every canonical rule)
    rather than trusted, its dispositions are executed rather than reclassified, and the whole
    package plus its evidence is planned as one transactional artifact plan.

    *topology_path* and *workflow_path* name the ProductTopology and WorkflowSpec files the
    product build read; the birth package's ``.l9/architecture.yaml`` lists them. When either is
    not supplied, it is a typed Unknown there, never a guessed file name.

    *candidate* is the behavior-contract candidate the Stage 14 output was produced under (docs/adr/0019).
    Only with it is a pending-admission IR read, and the node carries the same label.
    """
    repo_root = Path(repository_path).resolve().parent
    binding_ref = (implementation.implementation_ir.get("target") or {}).get(
        "binding_ref"
    )
    authority = _with_product_behavior(
        implementation_authority(authority_lock_path, target_binding=binding_ref)
        if candidate is None
        else candidate.authority,
        product,
        target_binding=binding_ref,
        repo_root=repo_root,
    )
    # SCE-M2-LOCKED-INSTALL: the product's dependency lock, beside its RepositorySpec; the image
    # installs exactly the closure it records (absent: a typed Unknown, never declared ranges).
    dependency_lock_path = repo_root / DEPENDENCY_LOCK
    dependency_lock = (
        dependency_lock_path.read_bytes() if dependency_lock_path.is_file() else None
    )
    ir = _verified_implementation(
        product, implementation, authority, repo_root, candidate
    )
    binding = authority.binding(ir["target"]["binding_ref"]) or {}
    # Before anything binds them, as for a package: a declared adapter whose source is not what its
    # declaration generates.
    realized = current_port_realizations(
        product.product_topology_ir.get("payload") or {},
        product.repository_ir.get("payload") or {},
        repo_root,
    )
    structure = (product.repository_ir.get("payload") or {}).get(
        "repository_structure"
    ) or {}
    behaviors, behavior_modules = lower_node_behaviors(ir, authority.behavior_contracts)
    payload = lower_python_node(
        ir,
        binding=binding,
        repo_root=repo_root,
        implementation_roots=structure.get("implementation_roots") or [],
        ir_digest=digest(ir),
        compiler_version=SemanticCompiler.version,
        behaviors=behaviors or None,
        request_schemas=request_schemas(
            ir,
            repository=product.repository_ir.get("payload") or {},
            repo_root=repo_root,
            grammar=_pinned_catalog(
                _load_authority_lock(authority_lock_path),
                Path(authority_lock_path).resolve().parent,
                _STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG,
            ),
            binding=authority.binding(JSON_SCHEMA_2_BINDING),
        ),
    )
    # Birth package (lane P3, ADR-0004): the declared node_runtime construction graph, if any.
    repository = product.repository_ir.get("payload") or {}
    runtime = resolve_node_runtime(
        repository,
        ir,
        payload["inbound"],
        repo_root=repo_root,
        implementation_roots=structure.get("implementation_roots") or [],
        behavior_ports=[ref for ref, _ in payload["behavior_ports"]]
        if behaviors
        else None,
    )
    payload["runtime"] = runtime
    binding_ref = ir["target"]["binding_ref"]
    product_ref = str(ir["subject"]["product_ref"])

    def target(kind: str, body: Any) -> TargetIR:
        return TargetIR(
            "l9.target-ir/v1", product_ref, digest(ir), (binding_ref,), kind, body
        )

    modules = node_modules(payload)
    behavior_outputs = [
        (f"src/{payload['package']}/{name}.py", body)
        for name, body in behavior_modules.items()
    ]
    # A behavior document may nest as deep as its schema allows, whoever calls this stage.
    plan_code = (
        own_stack(construct_artifact_plan) if behaviors else construct_artifact_plan
    )
    code_plan = plan_code(
        tuple(target(PYTHON_TARGET, body) for _, body in modules)
        + tuple(target(PYTHON_BEHAVIOR_TARGET, body) for _, body in behavior_outputs),
        [{"id": f"{binding_ref}#{path}", "path": path} for path, _ in modules]
        + [
            {"id": f"{PYTHON_BEHAVIOR_BINDING}#{path}", "path": path}
            for path, _ in behavior_outputs
        ],
    )
    generated = [
        {
            "path": art.relative_path,
            "artifact_ref": art.artifact_ref,
            "target_ir_digest": art.target_ir_digest,
            "digest": digest_bytes(art.content),
        }
        for art in code_plan.artifacts
    ]
    # Packaging boundary (operator decisions D-PKG, D-CLOSURE): the static import closure of the
    # bound product source is carried byte for byte, digested, in its original namespace; it may
    # never collide with a generated path. Imports outside the product roots are dependencies.
    require_packaging_mode(packaging_mode)
    # Conformance harness roots (operator decision): conformance-only source never enters the node.
    harness = declared_harness_roots(structure)
    require_declared_for_surface(
        product.product_topology_ir.get("payload") or {}, harness
    )
    harness = harness or ()
    check_disjoint(harness, structure)
    # The declared conformance driver runs against the node: its product imports are node source.
    driver_seeds = _conformance_driver_seeds(repository, repo_root)
    closure = bound_import_closure(
        repo_root,
        sorted(_bound_coordinates(ir) | set(runtime_seeds(runtime))),
        implementation_roots=structure.get("implementation_roots") or [],
        excluded_roots=harness,
        harness_seeds=driver_seeds,
    )
    bound_paths = closure.files
    included = collect_bound_sources(
        repo_root,
        bound_paths,
        generated_paths=[a.relative_path for a in code_plan.artifacts]
        + [_NODE_MANIFEST_FILE, _NODE_RECEIPT_FILE, PYPROJECT_FILE, *_BIRTH_FILES],
    )
    included_plan = bound_source_artifacts(included, binding_ref)
    # Node distribution (D-DIST, F-M2-1, F-M2-2): only from the product's declared packaging intent.
    distribution, pyproject_plan = _node_distribution_plan(
        product, authority, code_plan, bound_paths, closure.external_modules, target
    )
    # python-gate-node@1 final_conformance_is_required_before_generated_artifacts_count_as_realized:
    # without compiled Stage 12 conformance the package is built but never realized.
    conformance_status = stage_12_status(product.conformance_stages)
    conformance_compiled = conformance_status == COMPILED
    inbound = payload["inbound"]
    sources, source_unknowns = authority_sources(
        {
            "product_topology": topology_path,
            "repository_spec": repository_path,
            "workflow_spec": workflow_path,
            AUTHORITY_LOCK: authority_lock_path,
        },
        repo_root,
    )
    upstream = upstream_authority(_load_authority_lock(authority_lock_path))
    package = payload["package"]
    node_facts = {
        "package": package,
        "distribution": distribution,
        "entrypoint": (
            f"{package}.asgi:{ASGI_FACTORY} (health {SDK_HEALTH_PATH}, readiness "
            f"{SDK_READY_PATH}, port ${SDK_PORT_ENV} default {SDK_PORT_DEFAULT})"
        )
        if runtime is not None
        else None,
        "target_binding": binding_ref,
        "binding_rules": binding.get("rules"),
    }
    birth, birth_plan = _birth_plan(
        product,
        payload,
        runtime,
        distribution,
        target,
        repo_root=repo_root,
        sources=sources,
        source_unknowns=source_unknowns,
        upstream=upstream,
        dependency_lock=dependency_lock,
        documents_for=lambda emitted: _documents_for(
            product,
            authority_lock_path=authority_lock_path,
            repo_root=repo_root,
            sources=sources,
            upstream=upstream,
            emitted=emitted,
            node=node_facts,
        ),
    )
    manifest = {
        "schema": _NODE_MANIFEST_SCHEMA,
        "product_ref": product_ref,
        "target_binding": binding_ref,
        "authority_revision": ir["authority"]["authority_revision"],
        "authority_status": "candidate_not_admitted",
        "implementation_ir_digest": digest(ir),
        "manifest_digest": ir["subject"]["manifest_digest"],
        "package": payload["package"],
        "generated": generated,
        "conformance": {"status": conformance_status},
        "distribution": distribution,
        # Never set by node-build's own run: realization needs a final conformance receipt
        # issued by l9-conformance (stage 15 final_conformance_receipt), an external input.
        "realized": False,
        "packaging": {
            "mode": packaging_mode,
            "closure": "static_import",
            "included_bound_sources": included_manifest_entries(included),
            "external_modules": list(closure.external_modules),
            "excluded_harness_roots": ["/".join(r) + "/" for r in harness],
            "conformance_driver_seeds": list(driver_seeds),
        },
        "bound": [
            {
                "port_ref": e["port_ref"],
                "implementation_ref": e["implementation_ref"],
                "implementation": f"{e['implementation_module']}.{e['implementation_class']}",
                "adapter_ref": e["adapter_ref"],
                "registration_ref": e["registration_ref"],
                "registration": f"{e['registration_module']}.{e['registration_callable']}",
                "actions": e["actions"],
            }
            for e in inbound
        ],
        # Ownership is read from each action's executed disposition, never asserted: a bound
        # action imports product code and is not generated behavior (R5-B §13.5).
        "obligations": {
            "generated": ["composition_root", "runtime_configuration"],
            "generated_behavior": [
                a["action_ref"]
                for a in ir["interfaces"]["actions"]
                if a["behavior"]["disposition"] == "generable"
            ],
            "bound": [
                a["action_ref"]
                for a in ir["interfaces"]["actions"]
                if a["behavior"]["disposition"] == "bound"
            ],
            "unresolved_optional": [u["obligation_ref"] for u in ir["unresolved"]],
        },
        "behavior_contracts": payload["behavior_contracts"],
        "actions": payload["actions"],
        "consequential_actions": payload["consequential_actions"],
        "forbidden_actions": payload["forbidden_actions"],
        "birth": birth,
        # The adapters whose source this compiler wrote from a declaration (docs/adr/0036). A node names
        # them as bound, because the product binds them; this says which of those nobody wrote.
        **_realization_records(realized),
        # Only under the behavior-contract gate: the inbound surface the binding generated, the
        # port objects a caller injects, and the label. A label, never admission.
        **(
            {
                "generated_inbound": payload.get("generated_inbound") or [],
                "injected_ports": payload.get("behavior_ports") or [],
                "pending_admission": copy.deepcopy(candidate.label),
            }
            if candidate is not None
            else {}
        ),
    }
    receipt = normalize(
        asdict(
            emit_receipt(
                subject_ref=product_ref,
                operation=_NODE_OPERATION,
                inputs=[
                    {"ref": IMPLEMENTATION_IR_SCHEMA, "digest": digest(ir)},
                    {
                        "ref": "l9.receipt/compilation@1",
                        "digest": implementation.receipt["receipt_digest"],
                    },
                    {
                        "ref": _authority_pins(authority)[_BINDING_CATALOG][0],
                        "digest": _authority_pins(authority)[_BINDING_CATALOG][2]
                        if candidate is None
                        else digest(authority.binding_catalog),
                    },
                    # The exact behavior dependency closure the IR was validated against, so a
                    # changed behavior-contract digest changes this receipt's inputs.
                    *(
                        {"ref": e["ref"], "digest": e["digest"]}
                        for e in payload["behavior_contracts"]
                    ),
                ],
                profile={
                    "ref": COMPILATION_PROFILE,
                    "digest": (product.product_manifest.get("compiler") or {}).get(
                        "profile_digest"
                    ),
                },
                output={
                    "ref": _NODE_MANIFEST_SCHEMA,
                    "digest": _digest_of_declared(
                        manifest, repository_spec=product.repository_ir["payload"]
                    ),
                },
                governing={
                    "authority_revision": ir["authority"]["authority_revision"],
                    "authority_status": "candidate_not_admitted",
                    "target_binding": binding_ref,
                    "stage": _NODE_OPERATION,
                    **(
                        {"pending_admission": copy.deepcopy(candidate.label)}
                        if candidate is not None
                        else {}
                    ),
                },
                result="pass",
                verification={
                    "implementation_ir_rules": "pass",
                    "bound_sources_verified": len(inbound),
                    "python_compiled": sum(
                        entry["path"].endswith(".py") for entry in generated
                    ),
                    "included_bound_sources": len(included),
                    "conformance": "compiled_not_executed"
                    if conformance_compiled
                    else "not_compiled",
                },
                compiler_version=SemanticCompiler.version,
            )
        )
    )
    evidence = construct_artifact_plan(
        (target("yaml", manifest), target("yaml", receipt)),
        [
            {"id": f"{binding_ref}#{_NODE_MANIFEST_FILE}", "path": _NODE_MANIFEST_FILE},
            {"id": f"{binding_ref}#{_NODE_RECEIPT_FILE}", "path": _NODE_RECEIPT_FILE},
        ],
    )
    plan = ArtifactPlan(
        code_plan.schema,
        code_plan.artifacts
        + included_plan
        + pyproject_plan
        + birth_plan
        + evidence.artifacts,
    )
    # Each sub-plan rejects its own duplicates; the union is re-checked across both.
    paths = [a.relative_path for a in plan.artifacts]
    check_packaged_paths(paths, harness)
    if len(paths) != len(set(paths)):
        raise InvalidRequest("duplicate output path", diagnostics={"paths": paths})
    build = NodeBuild(plan, manifest, receipt)
    # Phase A structural closure (fail-closed): only a build that carries both a declared
    # distribution and a rendered Dockerfile can be sealed, so partial builds keep the
    # exploratory ABI. A sealed build is refused when its artifacts disagree.
    if distribution.get("status") == DECLARED and DOCKERFILE in paths:
        compile_realization_closure(build)
    return build


# ─────────────────────────────────────────────────────────────────────────────
# Compilation Stage 15 (target_artifacts): validated ImplementationIR v2 -> installable package
# (ADR-0013). The peer of compile_node for a binding ``passes/python_dependency.applies`` accepts.
# ─────────────────────────────────────────────────────────────────────────────

_PACKAGE_MANIFEST_FILE = "evidence/artifact-manifest.yaml"
_PACKAGE_RECEIPT_FILE = "evidence/compilation-receipt.yaml"
# Compiler-local evidence shape (like the node manifest), never a canonical schema.
_PACKAGE_MANIFEST_SCHEMA = "l9.semantic-compiler.package-artifact-manifest/v1"
# The binding and its declared selection are read from the catalog byte-pinned at the lock's
# revision; a candidate (pending-admission) ImplementationIR is refused before either is read.
_PACKAGE_BINDING_ADMISSION = "admitted"


@dataclass(frozen=True)
class PackageBuild:
    plan: ArtifactPlan
    manifest: dict
    receipt: dict


def _verified_package_implementation(
    product: ProductBuild,
    implementation: ImplementationBuild,
    authority: ImplementationAuthority,
    repo_root: Path,
    candidate: ImplementationV2Candidate | None = None,
) -> dict:
    """Admit only a Stage 14 output whose bytes, receipt and canonical rules still hold.

    Realizability and the IR contract version are judged by the emitter itself
    (``passes/python_dependency.py``), with its own typed refusals; this function decides only
    whether the Stage 14 output is the one its receipt attests.
    """
    ir = implementation.implementation_ir
    receipt = implementation.receipt
    validate_receipt_document(receipt)
    if candidate is None:
        refuse_pending_admission(ir, receipt)
    else:
        _require_candidate_label(receipt, candidate)
    claimed = (receipt.get("output") or {}).get("digest")
    if receipt.get("operation") != _IMPLEMENTATION_OPERATION or digest(ir) != claimed:
        raise RevisionMismatch(
            "ImplementationIR does not match its Stage 14 receipt",
            diagnostics={"claimed": claimed, "observed": digest(ir)},
        )
    if receipt.get("result") != "pass" and not implementation.blockers:
        raise UnsatisfiedPrecondition(
            "Stage 14 receipt does not record a passing ImplementationIR",
            diagnostics={"result": receipt.get("result")},
        )
    if authority.carries_public_surfaces and ir.get("schema") == authority.ir_schema:
        violations = implementation_ir_violations(
            ir,
            manifest=product.product_manifest,
            resolved=product.resolved,
            authority=authority,
            repo_root=repo_root,
        )
        if violations:
            raise StructuralValidationFailed(
                "ImplementationIR violates its canonical contract",
                diagnostics={"violations": violations},
            )
    return ir


def _require_ecosystem_resolved(
    binding: Mapping[str, Any], selection: Mapping[str, Any] | None
) -> None:
    """Refuse, naming the binding's own predicate, when it did not resolve the Python ecosystem.

    The emitter refuses the same case through the distribution plan; this names what the product
    declaration lacks: the predicate's own verdict and the manifest paths the binding reads.
    """
    if not isinstance(selection, Mapping):
        return
    predicate = (selection.get("predicates") or {}).get(ECOSYSTEM_CLAUSE)
    if not isinstance(predicate, Mapping) or predicate.get("status") == "resolved":
        return
    clause = (binding.get("selection") or {}).get(ECOSYSTEM_CLAUSE) or {}
    raise UnsatisfiedPrecondition(
        "the target binding's own python_ecosystem predicate does not resolve over the "
        "ProductManifest; its installable artifact is an unresolved realization",
        diagnostics={
            "binding": binding.get("id"),
            "predicate": dict(predicate),
            "resolved_when_any": copy.deepcopy(clause.get("resolved_when_any")),
            "incompatible_when_any": copy.deepcopy(clause.get("incompatible_when_any")),
        },
    )


def compile_package(
    product: ProductBuild,
    implementation: ImplementationBuild,
    *,
    authority_lock_path,
    repository_path,
    candidate: ImplementationV2Candidate | None = None,
) -> PackageBuild:
    """Stage 15: lower a validated, realizable ImplementationIR v2 to an installable package or a site.

    A binding that realizes a static site (docs/adr/0024) takes the same route: the same
    re-verification, manifest, receipt and transactional write, with its own emitter.

    The Stage 14 output is re-verified rather than trusted. The target binding's own declared
    ``selection`` is evaluated here, over the resolved ProductManifest and the pinned catalogs: the
    binding's rule realizes the installable artifact only when its own ``python_ecosystem``
    predicate resolves, so that predicate is an input of this stage. The outcome decides nothing
    about Stage 14 (ADR-0012): every predicate, carried requirement and realization it leaves
    unresolved is recorded in the emission record, and the package is never reported realized.

    Product source is read and verified, never written: only ``pyproject.toml`` and the import
    package's ``__init__`` module are generated, plus the evidence of this stage.

    *candidate* is the behavior-contract candidate the Stage 14 output was produced under
    (docs/adr/0020). Only with it is an ``l9.implementation-ir/v3`` read; the package then also holds
    one module per generated public surface and carries the same pending-admission label.
    """
    require_public_surface_capabilities(product)
    ir = implementation.implementation_ir
    target = ir.get("target") if isinstance(ir, Mapping) else None
    binding_ref = target.get("binding_ref") if isinstance(target, Mapping) else None
    if not isinstance(binding_ref, str):
        raise UnsatisfiedPrecondition(
            "ImplementationIR names no target binding",
            diagnostics={"field": "target.binding_ref"},
        )
    repo_root = Path(repository_path).resolve().parent
    authority = _with_product_behavior(
        implementation_authority(authority_lock_path, target_binding=binding_ref)
        if candidate is None
        else candidate.authority,
        product,
        target_binding=binding_ref,
        repo_root=repo_root,
    )
    admission = _PACKAGE_BINDING_ADMISSION if candidate is None else "pending_admission"
    ir = _verified_package_implementation(
        product, implementation, authority, repo_root, candidate
    )
    binding = authority.binding(binding_ref) or {}
    # Before anything binds them: a declared adapter whose source is not what its declaration generates.
    realized = current_port_realizations(
        product.product_topology_ir.get("payload") or {},
        product.repository_ir.get("payload") or {},
        repo_root,
    )
    selection = (
        select_declared_binding(
            product.product_manifest,
            resolved=product.resolved,
            authority=authority,
            binding_ref=binding_ref,
            product_kinds=_pinned_catalog(
                _load_authority_lock(authority_lock_path),
                Path(authority_lock_path).resolve().parent,
                _PRODUCT_KIND_CATALOG,
            ),
        )
        if python_dependency_applies(binding)
        else None
    )
    _require_ecosystem_resolved(binding, selection)
    ir_digest = digest(ir)
    repository = product.repository_ir.get("payload") or {}
    package: DependencyPackage | SiteSource
    if static_site_applies(binding):
        package = emit_static_site(
            ir,
            binding=binding,
            capabilities=product.product_manifest["capabilities"],
            repository=repository,
            contracts=product.target_contract_index or {},
            repo_root=repo_root,
            ir_digest=ir_digest,
            compiler_version=SemanticCompiler.version,
        )
    else:
        # A behavior document may nest as deep as its schema allows, whoever calls this stage.
        emit = (
            own_stack(emit_python_dependency_package)
            if authority.behavior_contracts
            else emit_python_dependency_package
        )
        package = emit(
            ir,
            binding=binding,
            binding_catalog=authority.binding_catalog,
            repository=repository,
            selection=selection,
            admission=admission,
            repo_root=repo_root,
            ir_digest=ir_digest,
            compiler_version=SemanticCompiler.version,
            behavior_contracts=authority.behavior_contracts,
            host=http_service_host(
                ir,
                binding=binding,
                manifest=product.product_manifest,
                repository=repository,
                repo_root=repo_root,
                compositions=product.adapter_compositions,
                realizations=realized,
            )
            if http_service_applies(binding)
            else None,
        )
    record = normalize(copy.deepcopy(dict(package.record)))
    supplied: tuple[ArtifactSpec, ...] = ()
    if http_service_applies(binding):
        # Copied, never judged: a product builds once before it can lock again (docs/adr/0046).
        record, supplied = with_product_lock(record, binding_ref, repo_root)
    product_ref = str(ir["subject"]["product_ref"])
    residuals = implementation.residuals
    consumed = product.product_manifest["provenance"].get(_CONSUMED_PACKAGES) or []
    manifest = {
        "schema": _PACKAGE_MANIFEST_SCHEMA,
        "product_ref": product_ref,
        "target_binding": binding_ref,
        "authority_revision": ir["authority"]["authority_revision"],
        "binding_admission": admission,
        "implementation_ir_schema": ir["schema"],
        "implementation_ir_digest": ir_digest,
        "manifest_digest": ir["subject"]["manifest_digest"],
        # The binding's declared selection as evaluated for this stage; what it leaves unresolved
        # is repeated in ``emission.unresolved_realizations``.
        "binding_selection": normalize(copy.deepcopy(dict(selection or {}))),
        # The emitter's own record (EMISSION_SCHEMA): artifacts, residual seams, unresolved
        # realizations. Carried whole; its record_digest is re-checked on every read.
        "emission": record,
        # The compiled packages the product was resolved against, as its ProductManifest has them.
        **({_CONSUMED_PACKAGES: copy.deepcopy(consumed)} if consumed else {}),
        **_realization_records(realized),
        # ADR-0013: the WorkflowSpec's residual obligations, by reference to the Stage 14
        # document. Never part of the package and never counted as realized.
        "residual_obligations": residuals_summary(residuals),
        # Never set by this stage: the binding reserves realization for final conformance.
        "realized": False,
        # Only under the behavior-contract gate. A label, never admission.
        **(
            {"pending_admission": copy.deepcopy(candidate.label)}
            if candidate is not None
            else {}
        ),
    }
    catalog_pin = _authority_pins(authority)[_BINDING_CATALOG]
    receipt = normalize(
        asdict(
            emit_receipt(
                subject_ref=product_ref,
                operation=_NODE_OPERATION,
                inputs=[
                    {"ref": ir["schema"], "digest": ir_digest},
                    {
                        "ref": "l9.receipt/compilation@1",
                        "digest": implementation.receipt["receipt_digest"],
                    },
                    {
                        "ref": catalog_pin[0],
                        "digest": catalog_pin[2]
                        if candidate is None
                        else digest(authority.binding_catalog),
                    },
                    # Empty for every ImplementationIR but v3.
                    *(dict(e) for e in ir["provenance"]["behavior_contracts"]),
                    *(
                        {
                            "ref": f"{e['product_ref']}#{e['manifest_schema']}",
                            "digest": e["manifest_digest"],
                        }
                        for e in consumed
                    ),
                    *(
                        [
                            {
                                "ref": residuals["schema"],
                                "digest": residuals["document_digest"],
                            }
                        ]
                        if residuals is not None
                        else []
                    ),
                ],
                profile={
                    "ref": COMPILATION_PROFILE,
                    "digest": (product.product_manifest.get("compiler") or {}).get(
                        "profile_digest"
                    ),
                },
                output={"ref": _PACKAGE_MANIFEST_SCHEMA, "digest": digest(manifest)},
                governing={
                    "authority_revision": ir["authority"]["authority_revision"],
                    "binding_admission": admission,
                    "target_binding": binding_ref,
                    "stage": _NODE_OPERATION,
                    **(
                        {"pending_admission": copy.deepcopy(candidate.label)}
                        if candidate is not None
                        else {}
                    ),
                },
                result="pass",
                verification={
                    "implementation_ir_rules": "pass",
                    "bound_references_verified": len(package.payload["bound"]),
                    "generated": len(package.artifacts),
                    "emission_record": {
                        "ref": record["schema"],
                        "digest": record["record_digest"],
                    },
                    "unresolved_realizations": len(record["unresolved_realizations"]),
                    "residual_obligations": (
                        residuals["summary"]["total"] if residuals is not None else None
                    ),
                    "realization": "not_claimed",
                },
                compiler_version=SemanticCompiler.version,
            )
        )
    )

    def target_ir(body: Any) -> TargetIR:
        return TargetIR(
            "l9.target-ir/v1", product_ref, ir_digest, (binding_ref,), "yaml", body
        )

    evidence = construct_artifact_plan(
        (target_ir(manifest), target_ir(receipt)),
        [
            {
                "id": f"{binding_ref}#{_PACKAGE_MANIFEST_FILE}",
                "path": _PACKAGE_MANIFEST_FILE,
            },
            {
                "id": f"{binding_ref}#{_PACKAGE_RECEIPT_FILE}",
                "path": _PACKAGE_RECEIPT_FILE,
            },
        ],
    )
    plan = ArtifactPlan(
        evidence.schema, package.artifacts + supplied + evidence.artifacts
    )
    paths = [a.relative_path for a in plan.artifacts]
    if len(paths) != len(set(paths)):
        raise InvalidRequest("duplicate output path", diagnostics={"paths": paths})
    return PackageBuild(plan, manifest, receipt)


def clear_package_build(output_dir) -> None:
    """Remove this stage's evidence, so a refused rebuild cannot leave a prior success behind."""
    out = Path(output_dir)
    for name in (_PACKAGE_RECEIPT_FILE, _PACKAGE_MANIFEST_FILE):
        (out / name).unlink(missing_ok=True)


def _package_paths(manifest: Mapping[str, Any]) -> set[str]:
    """Every file the package manifest attests, plus the two evidence files themselves."""
    emission = manifest.get("emission") or {}
    return {_PACKAGE_MANIFEST_FILE, _PACKAGE_RECEIPT_FILE} | {
        str(entry.get("path")) for entry in emission.get("artifacts") or []
    }


def write_package_build(build: PackageBuild, output_dir) -> list[str]:
    """Write the generated package files and their evidence transactionally; return rewritten paths.

    Refuses, writing nothing, when the directory already holds anything outside the plan.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    planned = {a.relative_path for a in build.plan.artifacts}
    strays = _stray_node_entries(out, planned)
    if strays:
        raise OutputPathForbidden(
            "package output directory holds entries outside the artifact plan",
            diagnostics={"output_dir": str(out), "stray": strays},
        )
    _, rewritten, _ = _render_transactionally(
        root=out, plan=build.plan, affected=planned
    )
    verify_package_build(out)
    return rewritten


def verify_package_build(output_dir, *, consumed_packages=()) -> dict:
    """Every generated file still has the bytes its manifest and receipt claim.

    With *consumed_packages*, directories of compiled packages, the package must also have been
    compiled against exactly those: one that was not is stale.
    """
    out = Path(output_dir)
    refuse_partial_output(out)
    try:
        receipt = _load_yaml_mapping(out / _PACKAGE_RECEIPT_FILE, "package receipt")
        manifest = _load_yaml_mapping(out / _PACKAGE_MANIFEST_FILE, "package manifest")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise UnsatisfiedPrecondition(
            "a compiled package has no readable evidence at this path",
            diagnostics={"package": str(out), "observed": type(exc).__name__},
        ) from exc
    validate_receipt_document(receipt)
    if receipt.get("operation") != _NODE_OPERATION or digest(manifest) != (
        receipt.get("output") or {}
    ).get("digest"):
        raise RevisionMismatch(
            "package artifact manifest does not match its compilation receipt",
            diagnostics={"observed": digest(manifest)},
        )
    emission = manifest.get("emission")
    if not isinstance(emission, dict) or emission.get("record_digest") != digest(
        {k: v for k, v in emission.items() if k != "record_digest"}
    ):
        raise RevisionMismatch(
            "package emission record does not match its recorded digest",
            diagnostics={"manifest_schema": manifest.get("schema")},
        )
    for entry in emission.get("artifacts") or []:
        path = out / str(entry.get("path"))
        raw = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        if raw is None or digest_bytes(raw) != entry.get("digest"):
            whose = (
                "the product's own file"
                if entry.get("classification") == PRODUCT_SUPPLIED
                else "generated artifact"
            )
            raise RevisionMismatch(
                f"{whose} does not match its recorded digest",
                diagnostics={"path": entry.get("path")},
            )
        if str(entry.get("path")).endswith(".py"):
            try:
                compile(raw, str(entry.get("path")), "exec", dont_inherit=True)
            except SyntaxError as exc:
                raise RevisionMismatch(
                    "generated artifact is not valid Python",
                    diagnostics={"path": entry.get("path")},
                ) from exc
    # The whole directory is attested, not only the listed files.
    strays = _stray_node_entries(out, _package_paths(manifest))
    if strays:
        raise RevisionMismatch(
            "package directory holds entries its manifest does not attest",
            diagnostics={"stray": strays},
        )
    recorded = {
        e["product_ref"]: e["manifest_digest"]
        for e in manifest.get(_CONSUMED_PACKAGES) or []
    }
    for package in map(verify_package_build, consumed_packages):
        observed = digest(package)
        if recorded.get(package["product_ref"]) != observed:
            raise RevisionMismatch(
                "package was not compiled against the package it is used with",
                diagnostics={
                    "product_ref": package["product_ref"],
                    "compiled_against": recorded.get(package["product_ref"]),
                    "observed": observed,
                },
            )
    return manifest


def package_files(output_dir) -> tuple[dict, dict[str, bytes]]:
    """The verified manifest of a written package and every file it attests, by relative path."""
    manifest = verify_package_build(output_dir)
    return manifest, {
        path: (Path(output_dir) / path).read_bytes()
        for path in sorted(_package_paths(manifest))
    }


# ─────────────────────────────────────────────────────────────────────────────
# The package or node build as a predecessor (docs/adr/0043)
# ─────────────────────────────────────────────────────────────────────────────

PACKAGE_STAGE = "product.package-build"
# The kinds whose closure carries a compiled package. The closure of a node carries the node.
PACKAGE_STAGE_KINDS = ("dependency", "service")
NODE_STAGE = "product.node-build"


def _texts(document: Any) -> set[str]:
    """Every string *document* holds as a value."""
    if isinstance(document, Mapping):
        return set().union(*map(_texts, document.values()))
    if isinstance(document, list | tuple):
        return set().union(*map(_texts, document))
    return {document} if isinstance(document, str) else set()


def _file_named(text: str, base: Path) -> Path | None:
    """The existing file *text* names from *base*, as a path or ``<path>::<symbol>``."""
    name = text.partition("::")[0]
    if not name or len(name) > 1024 or not name.isprintable():
        return None
    try:
        path = (base / name).resolve()
        return path if path.is_file() else None
    except (OSError, ValueError):
        return None


def _named_files(document: Any, base: Path) -> set[Path]:
    """Every existing file a string of *document* names from *base*."""
    found = (_file_named(text, base) for text in _texts(document))
    return {path for path in found if path is not None}


# No import can name it, and it changes with every commit.
_HISTORY = ".git"
# ``calls.cpython-312.pyc``, or the same while the interpreter still writes it.
_BYTECODE = re.compile(r".*\.pyc(\.\d+)?")


def _is_bytecode_cache(path: Path) -> bool:
    """Whether *path* is the interpreter's cache and nothing else: source can lie in a folder of that name."""
    if path.name != _BYTECODE_DIR or path.is_symlink():
        return False
    return all(_BYTECODE.fullmatch(name) for name in os.listdir(path))


def _directory_listings(root: Path) -> dict[str, str]:
    """What stands in every directory of the product, by name and sort: one digest for each directory.

    Stages 14 and 15 also decide from what is *not* there: the base class of an adapter is looked for up to
    the root, and a generated file must not already stand in the source. A file that was looked for and not
    found is named nowhere, so every name of the tree counts. A link counts with where it leads, and one that
    leads to a file outside also with that file's bytes, since no listing holds it. Bytecode that the
    interpreter keeps for itself does not count.
    """

    def refuse(exc: OSError) -> None:
        raise _unbound_input([str(exc.filename)]) from exc

    listings = {}
    for directory, names, files in os.walk(root, onerror=refuse):
        here = Path(directory)
        try:
            names[:] = [
                name
                for name in names
                if name != _HISTORY and not _is_bytecode_cache(here / name)
            ]
        except OSError as exc:
            refuse(exc)
        entries: dict[str, Any] = {}
        for name in (*names, *files):
            path = here / name
            if name == _HISTORY:
                continue
            if here.name == _BYTECODE_DIR and _BYTECODE.fullmatch(name):
                continue
            if not path.is_symlink():
                entries[name] = "file" if name in files else "directory"
                continue
            entry: list[str | None] = [os.readlink(path)]
            if path.is_file():
                outside = not path.resolve().is_relative_to(root)
                entry += ["file", digest_bytes(path.read_bytes()) if outside else None]
            elif path.is_dir():
                entry += ["directory"]
            entries[name] = entry
        name = here.relative_to(root).as_posix()
        listings["product" if name == "." else f"product/{name}"] = digest(entries)
    return listings


def _modules_from_outside(root: Path) -> list[str]:
    """Links an import could follow to a directory outside the product, where no listing sees a change."""
    return [
        (Path(directory) / name).relative_to(root).as_posix()
        for directory, names, _ in os.walk(root)
        for name in names
        if name.isidentifier()
        and (Path(directory) / name).is_symlink()
        and not (Path(directory) / name).resolve().is_relative_to(root)
    ]


def _unbound_input(files: list[str]) -> UnsatisfiedPrecondition:
    return UnsatisfiedPrecondition(
        "the artifact was made from product files its stage record would not name",
        diagnostics={"problem": "stage_input_not_bound", "files": files},
    )


def _stage_sources(
    product: ProductBuild,
    authority_lock_path: Path,
    repo_root: Path,
    documents_read: Sequence[Path] = (),
) -> dict[str, Path]:
    """Every source file and directory Stages 14 and 15 may depend on, by the name both sides give it.

    That is what the declarations or the authority lock name, and everything in a declared root or in a
    package directory. A directory counts too, because one beside a generated module would replace it.
    *documents_read* are the declarations themselves, where their bytes count and not only what they say: a
    node names the digest of each file.
    """
    root, held = repo_root.resolve(), authority_lock_path.resolve()
    repository = product.repository_ir.get("payload") or {}
    documents = [
        product.product_topology_ir.get("payload"),
        repository,
        product.workflow_ir.get("payload"),
    ]
    found = {p for p in _named_files(documents, root) if p.is_relative_to(root)}
    declared = (product.product_topology_ir.get("payload") or {}).get("product") or {}
    if (
        declared.get("kind") in ("service", "node")
        and (root / DEPENDENCY_LOCK).is_file()
    ):
        # The package of a service holds its lock (docs/adr/0046), and the image of a node installs it.
        found.add(root / DEPENDENCY_LOCK)
    found.update(
        p.resolve() for p in documents_read if p.resolve().is_relative_to(root)
    )
    system = (repository.get("packaging") or {}).get("build_system") or {}
    layout = system.get("package_dir") or {}
    directories = [
        root / str(rel)
        for group in _STRUCTURE_ROOT_GROUPS
        for rel in (repository.get("repository_structure") or {}).get(group) or []
    ] + [
        root / package_directory(str(name), layout)
        for name in system.get("packages") or []
    ]
    for directory in directories:
        if directory.is_dir() and directory.resolve().is_relative_to(root):
            found.update(
                path
                for path in directory.rglob("*")
                if _BYTECODE_DIR not in path.relative_to(directory).parts
            )
    # A lock may name a catalog anywhere. One that is not there yet gets its name when it is.
    lock = {held} | _named_files(
        _load_yaml_mapping(held, "authority lock"), held.parent
    )
    return {f"product/{p.relative_to(root).as_posix()}": p for p in found} | {
        "authority/"
        + (
            p.relative_to(held.parent) if p.is_relative_to(held.parent) else p
        ).as_posix(): p
        for p in lock
    }


def _declaration_digest(value: Any) -> str:
    """What *value* says, for comparing two builds.

    A build accepts a date without quotes wherever no digest of an artifact holds it. Such a declaration has
    no canonical form, so it is compared by its YAML text, where a date and a text of the same letters differ.
    """
    try:
        return digest(value)
    except UnquotedDate:
        text = yaml.safe_dump(value, sort_keys=True, allow_unicode=True)
        return digest_bytes(text.encode())


def _build_handover(
    product: ProductBuild,
    stage_ref: str,
    *,
    stage_store: Path,
    authority_lock_path: Path,
    repository_path: Path,
    target_binding: str,
    documents_read: Sequence[Path] = (),
) -> StageHandover:
    """The coordinates a package or node build of *product* is recorded under, and looked up by."""
    manifest = product.product_manifest
    root = repository_path.resolve().parent
    sources = _stage_sources(product, authority_lock_path, root, documents_read)
    compiled = {
        "product-manifest": manifest,
        "product-topology": product.product_topology_ir,
        "repository-spec": product.repository_ir,
        "workflow-spec": product.workflow_ir,
        "workflow-lowering": product.workflow_lowering,
        "pattern-obligations": product.pattern_obligations,
        "contract-index": product.target_contract_index,
    }
    return StageHandover(
        store=stage_store,
        stage_ref=stage_ref,
        operation=_NODE_OPERATION,
        subject_ref=str(manifest["product"]["id"]),
        subject_digest=str(manifest["manifest_digest"]),
        profile={
            "ref": COMPILATION_PROFILE,
            "revision": None,
            "digest": (manifest.get("compiler") or {}).get("profile_digest"),
        },
        authority_revision=str(manifest["authority"]["authority_revision"]),
        compiler_version=SemanticCompiler.version,
        inputs={
            "source": {
                name: digest_bytes(path.read_bytes())
                if path.is_file()
                else digest(None)
                for name, path in sources.items()
            },
            "directory": _directory_listings(root),
            "consumed_package": {
                e["product_ref"]: e["manifest_digest"]
                for e in manifest["provenance"].get(_CONSUMED_PACKAGES) or []
            },
            "declaration": {
                name: _declaration_digest(value) for name, value in compiled.items()
            },
            "target_binding": {target_binding: digest(target_binding)},
        },
    )


def _record_build(
    product: ProductBuild,
    stage_ref: str,
    build: PackageBuild | NodeBuild,
    reads: Iterable[SourceReads],
    *,
    stage_store: Path,
    authority_lock_path: Path,
    repository_path: Path,
    documents_read: Sequence[Path] = (),
) -> str:
    """Record *build* in *stage_store* under exactly what it was made from; return the checkpoint digest.

    *reads* is what Stages 14 and 15 opened. A product file among it that the coordinates leave out would
    let a later change of that file go unnoticed, so then nothing is recorded. The same holds for a module
    directory that is a link out of the product.
    """
    root = repository_path.resolve().parent
    with digests_only():
        handover = _build_handover(
            product,
            stage_ref,
            stage_store=stage_store,
            authority_lock_path=authority_lock_path,
            repository_path=repository_path,
            target_binding=build.manifest["target_binding"],
            documents_read=documents_read,
        )
        known = {
            path.resolve()
            for path in _stage_sources(
                product, authority_lock_path, root, documents_read
            ).values()
        }
        unbound = sorted(
            p.as_posix()
            for p in set().union(*(r.below(root) for r in reads))
            if (root / p) not in known
        )
        if unbound := unbound or sorted(_modules_from_outside(root)):
            raise _unbound_input(unbound)
        return handover.record(
            [
                {**asdict(a), "content": a.content.decode("utf-8")}
                for a in build.plan.artifacts
            ],
            receipt_digest=build.receipt["receipt_digest"],
        )


def record_package_stage(
    product: ProductBuild,
    package: PackageBuild,
    reads: Iterable[SourceReads],
    *,
    stage_store: Path,
    authority_lock_path: Path,
    repository_path: Path,
) -> str:
    """Record *package* as the predecessor of this product's closure (:func:`_record_build`)."""
    return _record_build(
        product,
        PACKAGE_STAGE,
        package,
        reads,
        stage_store=stage_store,
        authority_lock_path=authority_lock_path,
        repository_path=repository_path,
    )


def record_node_stage(
    product: ProductBuild,
    node: NodeBuild,
    reads: Iterable[SourceReads],
    *,
    stage_store: Path,
    authority_lock_path: Path,
    repository_path: Path,
    topology_path: Path,
    workflow_path: Path,
) -> str:
    """Record *node* as the predecessor of this product's closure (:func:`_record_build`)."""
    return _record_build(
        product,
        NODE_STAGE,
        node,
        reads,
        stage_store=stage_store,
        authority_lock_path=authority_lock_path,
        repository_path=repository_path,
        documents_read=(topology_path, repository_path, workflow_path),
    )


def reuse_package_stage(
    product: ProductBuild,
    *,
    stage_store: Path,
    authority_lock_path: Path,
    repository_path: Path,
    target_binding: str,
) -> tuple[PackageBuild, str]:
    """The package *stage_store* holds for exactly these inputs, and the digest of its checkpoint.

    Refused by name when there is none. It is never made from source in its place.
    """
    refuse_partial_output(stage_store)
    with digests_only():
        artifacts, checkpoint = _build_handover(
            product,
            PACKAGE_STAGE,
            stage_store=stage_store,
            authority_lock_path=authority_lock_path,
            repository_path=repository_path,
            target_binding=target_binding,
        ).reuse()
    try:
        build = _recorded_package(artifacts)
    except (KeyError, TypeError, ValueError, AttributeError, InvalidRequest) as exc:
        raise _not_its_evidence("package", checkpoint, exc) from exc
    return build, checkpoint


def reuse_node_stage(
    product: ProductBuild,
    *,
    stage_store: Path,
    authority_lock_path: Path,
    repository_path: Path,
    topology_path: Path,
    workflow_path: Path,
    target_binding: str,
) -> tuple[NodeBuild, str]:
    """The node *stage_store* holds for exactly these inputs, and the digest of its checkpoint.

    Refused by name when there is none. It is never made from source in its place.
    """
    refuse_partial_output(stage_store)
    with digests_only():
        artifacts, checkpoint = _build_handover(
            product,
            NODE_STAGE,
            stage_store=stage_store,
            authority_lock_path=authority_lock_path,
            repository_path=repository_path,
            target_binding=target_binding,
            documents_read=(topology_path, repository_path, workflow_path),
        ).reuse()
    try:
        build = _recorded_node(artifacts)
    except (
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        OSError,
        InvalidRequest,
        RevisionMismatch,
    ) as exc:
        raise _not_its_evidence("node", checkpoint, exc) from exc
    return build, checkpoint


def _not_its_evidence(
    artifact: str, checkpoint: str, exc: Exception
) -> RevisionMismatch:
    return RevisionMismatch(
        f"the recorded {artifact} does not match its own evidence",
        diagnostics={
            "problem": "predecessor_damaged",
            "checkpoint": checkpoint,
            "detail": f"{type(exc).__name__}: {exc}",
        },
    )


def _recorded_plan(artifacts: Sequence[Mapping[str, Any]]) -> ArtifactPlan:
    return ArtifactPlan(
        "l9.artifact-plan/v1",
        tuple(
            ArtifactSpec(**{**a, "content": a["content"].encode()}) for a in artifacts
        ),
    )


def _recorded_node(artifacts: Sequence[Mapping[str, Any]]) -> NodeBuild:
    """The node of recorded *artifacts*, judged by the check of a written node: there is no second one."""
    plan = _recorded_plan(artifacts)
    held = {a.relative_path: a.content for a in plan.artifacts}
    manifest, receipt = (
        safe_load_yaml(held[name].decode())
        for name in (_NODE_MANIFEST_FILE, _NODE_RECEIPT_FILE)
    )
    build = NodeBuild(plan, manifest, receipt)
    with tempfile.TemporaryDirectory() as written:
        write_node_build(build, written)
        verify_node_build(written)
    return build


def _recorded_package(artifacts: Sequence[Mapping[str, Any]]) -> PackageBuild:
    """The package of recorded *artifacts*; raises when they are not what its manifest and receipt attest."""
    plan = _recorded_plan(artifacts)
    held = {a.relative_path: a.content for a in plan.artifacts}
    manifest, receipt = (
        safe_load_yaml(held[name].decode())
        for name in (_PACKAGE_MANIFEST_FILE, _PACKAGE_RECEIPT_FILE)
    )
    validate_receipt_document(receipt)
    claimed = {a["path"]: a["digest"] for a in manifest["emission"]["artifacts"]}
    if (
        digest(manifest) != receipt["output"]["digest"]
        or set(held) != _package_paths(manifest)
        or any(digest_bytes(held[path]) != claimed[path] for path in claimed)
    ):
        raise ValueError("a file, or the manifest, does not have its recorded digest")
    return PackageBuild(plan, manifest, receipt)


_BIRTH_FILES = (
    REPO_MK_FILE,
    CI_FILE,
    RUNTIME_CONTRACT_FILE,
    GATE_REGISTRATION_FILE,
    ARCHITECTURE_FILE,
    OWNERSHIP_FILE,
    REPO_CONTRACTS_FILE,
    DEPLOYMENT_FILE,
    DOCKERFILE,
    *COMPILED_DOCUMENT_FILES,
)


def _birth_plan(
    product,
    payload,
    runtime,
    distribution,
    target,
    *,
    repo_root: Path,
    sources,
    source_unknowns,
    upstream,
    dependency_lock: bytes | None = None,
    documents_for: Callable[[list[str]], DocumentsFor] | None = None,
) -> tuple[dict, tuple]:
    """The birth-package record and its non-Python artifacts; undetermined ones are typed Unknowns."""
    repository = product.repository_ir.get("payload") or {}
    manifest = product.product_manifest
    # Refused before anything is planned: every repository contract names this coordinate.
    repository_coordinate(repository, manifest.get("identity") or {})
    documents: list[tuple[str, str, Any]] = [
        (CI_FILE, "json", ci_consumer((manifest.get("product") or {}).get("kind")))
    ]
    unknowns: list[dict] = []
    make, make_unknowns = repo_mk(
        repository,
        distribution,
        repo_root=repo_root,
        package=payload["package"],
        entrypoint=runtime is not None,
    )
    unknowns += make_unknowns
    if make is not None:
        documents.append((REPO_MK_FILE, REPO_TARGET, make))
    if runtime is None:
        unknowns.append(
            {
                "field": "node_runtime",
                "reason": "the RepositorySpec declares no node_runtime construction graph, so the "
                "inbound implementation and its adapters cannot be constructed",
                "blocks": f"src/{payload['package']}/asgi.py, {RUNTIME_CONTRACT_FILE}",
            }
        )
    else:
        documents.append(
            (RUNTIME_CONTRACT_FILE, "json", runtime_contract(payload, runtime))
        )
    documents.append(
        (
            GATE_REGISTRATION_FILE,
            "json",
            gate_registration(
                payload, (manifest.get("identity") or {}).get("semantic_owner")
            ),
        )
    )
    # Deploy artifacts (lane E, ADR-0009): the product-determined deployment profile and the
    # image build, each emitted only when fully determined; never the human-owned targets.
    coordinate = repository_coordinate(repository, manifest.get("identity") or {})
    profile, profile_unknowns = deployment_profile(
        repository,
        coordinate=coordinate,
        runtime=runtime,
        readiness_path=SDK_READY_PATH,
    )
    unknowns += profile_unknowns
    if profile is not None:
        documents.append((DEPLOYMENT_FILE, "yaml", profile))
    packaging = repository.get("packaging")
    image, image_unknowns = image_build(
        package=payload["package"],
        asgi_factory=ASGI_FACTORY,
        runtime=runtime,
        distribution=distribution,
        resolved={
            "python_runtime_constraint": packaging.get("requires_python"),
            "dependency_intent": packaging.get("runtime_dependencies"),
            "optional_dependency_groups": packaging.get("optional_dependencies"),
            "distribution_name": packaging.get("distribution_name"),
        }
        if isinstance(packaging, Mapping)
        else None,
        lock=dependency_lock,
    )
    unknowns += image_unknowns
    if image is not None:
        documents.append((DOCKERFILE, DOCKERFILE_TARGET, image))
    deploy = deploy_record(
        [path for path, _, _ in documents if path in (DEPLOYMENT_FILE, DOCKERFILE)]
    )
    # One Unknown per undeclared field: the deploy artifacts an absent node_runtime blocks join
    # the node_runtime Unknown recorded above.
    runtime_unknowns = [u for u in unknowns if u["field"] == "node_runtime"]
    if len(runtime_unknowns) > 1:
        first, *rest = runtime_unknowns
        first["blocks"] = ", ".join([first["blocks"], *(u["blocks"] for u in rest)])
        unknowns = [u for u in unknowns if not any(u is r for r in rest)]
    # Repository contracts (ADR-0004 "Emitted repository contracts"): the same builder the
    # standalone repo-contracts command uses, indexing everything this package emits.
    unknowns += source_unknowns
    contracts, contract_unknowns = repository_contract_documents(
        repository,
        manifest,
        sources=sources,
        upstream=upstream,
        emitted=documents,
        documents_for=documents_for([path for path, _, _ in documents])
        if documents_for is not None
        else None,
        topology=product.product_topology_ir.get("payload") or {},
    )
    unknowns += contract_unknowns
    documents += contracts
    documents.sort(key=lambda d: d[0])
    plan = construct_artifact_plan(
        tuple(target(kind, body) for _, kind, body in documents),
        [
            {"id": f"{NODE_BIRTH_BINDING}#{path}", "path": path}
            for path, _, _ in documents
        ],
    )
    record = {
        "binding": NODE_BIRTH_BINDING,
        "authority_status": CANDIDATE,
        "generated_obligations": ["server_entrypoint"] if runtime is not None else [],
        "deploy": deploy,
        "artifacts": [
            {"path": a.relative_path, "digest": digest_bytes(a.content)}
            for a in plan.artifacts
        ],
        "unknowns": sorted(unknowns, key=lambda u: u["field"]),
    }
    return record, plan.artifacts


AGENTS_FILE = "AGENTS.md"


def _compiled_document_files(rules: Mapping[str, Any], kind: Any) -> tuple[str, ...]:
    """The compiled root documents: the four, plus ``CLAUDE.md`` when a rule names it (ADR-0011)."""
    if AGENT_INSTRUCTIONS_FILE not in rules:
        return COMPILED_DOCUMENT_FILES
    if kind == "node":
        raise UnresolvedReference(
            "operating rules name CLAUDE.md, but whether a Node repository gets it is undecided",
            diagnostics={"field": "rules[].documents", "document": "CLAUDE.md"},
        )
    return (*COMPILED_DOCUMENT_FILES, AGENT_INSTRUCTIONS_FILE)


def _documents_for(
    product,
    *,
    authority_lock_path,
    repo_root: Path,
    sources: Mapping[str, str],
    upstream: str | None,
    emitted: Sequence[str],
    node: Mapping[str, Any] | None,
) -> DocumentsFor:
    """The compiled root documents of the node (ADR-0005), from compiled facts only.

    The ProductKind law is read from the pinned, byte-verified ProductKind catalog; a catalog the
    lock does not bind leaves it ``unresolved``. Declared product prose is read (and refused when
    malformed) before any document is planned.
    """
    lock = _load_authority_lock(authority_lock_path)
    kinds = _pinned_catalog(
        lock, Path(authority_lock_path).resolve().parent, _PRODUCT_KIND_CATALOG
    )
    manifest = product.product_manifest
    repository = product.repository_ir.get("payload") or {}
    topology = product.product_topology_ir.get("payload") or {}
    kind_entry = _resolve_product_kind(
        (manifest.get("product") or {}).get("kind"), kinds
    )
    coordinate = repository_coordinate(repository, manifest.get("identity") or {})
    prose = declared_prose(repository, repo_root)
    rules = declared_operating_rules(repository, repo_root)
    files = _compiled_document_files(rules, (manifest.get("product") or {}).get("kind"))

    def build(index: list[dict[str, str]]) -> list[tuple[str, dict[str, Any]]]:
        facts = document_facts(
            repository=repository,
            topology=topology,
            manifest=manifest,
            kind_entry=kind_entry,
            coordinate=coordinate,
            sources=sources,
            upstream=upstream,
            contracts=index,
            emitted=emitted,
            node=node,
        )
        if AGENT_INSTRUCTIONS_FILE in files:
            projected, _ = agent_instructions(repository, manifest)
            facts["claude"] = {
                "forbidden": projected["forbidden"]
                if projected is not None
                else {
                    "unresolved": "l9.binding/repository-agent-claude@1 did not resolve"
                }
            }
        return [(doc, document_payload(doc, facts, prose, rules)) for doc in files]

    return build


@dataclass(frozen=True)
class RepoContractsBuild:
    """The standalone repository contracts and compiled root documents, plus their Unknowns."""

    plan: ArtifactPlan
    unknowns: tuple[dict, ...]
    # W2-RG06: the RepositorySpec /projection_compilation plan (repository_projection.py). Never
    # written to the output directory, so node output is byte-identical; reported by the CLI.
    projection: dict[str, Any] | None = None


def _repository_projection(
    repository: Mapping[str, Any],
    *,
    gate: str | None,
    compiled_targets: Sequence[str],
) -> dict[str, Any]:
    """The projection plan, or a refusal of the projection alone: never of the contracts."""
    try:
        return projection_plan(repository, gate=gate, compiled_targets=compiled_targets)
    except InvalidSpec as exc:
        return {
            "schema": PROJECTION_PLAN_SCHEMA,
            "status": "refused",
            "message": str(exc),
            "diagnostics": exc.diagnostics,
        }


def compile_repo_contracts(
    product: ProductBuild,
    *,
    topology_path,
    repository_path,
    workflow_path,
    authority_lock_path,
    pending_admission_gate: str | None = None,
    emitted: Sequence[tuple[str, str, Any]] = (),
    package_facts: Mapping[str, Any] | None = None,
) -> RepoContractsBuild:
    """The born repository's contracts from the declared product inputs alone (ADR-0004).

    *emitted* are further ``(path, target, body)`` documents of the same birth package: they join
    the plan, the ownership list, the contract index and the compiled documents' facts, as
    ``node-build`` passes its own. *package_facts* are the facts of the package built with them, for
    the documents. The ``repo-contracts`` command builds nothing and passes neither.

    No implementation stage runs: only the compiled ProductManifest, the RepositorySpec IR, the
    authority lock and the input paths are read, through the same builder ``node-build`` uses.
    The plan's target IRs cite the node birth binding only for a node product (W2-RG06); the
    RepositorySpec ``/projection_compilation`` plan is returned beside them, candidate only under
    *pending_admission_gate*.
    """
    if pending_admission_gate is not None:
        repository_projection_gate(pending_admission_gate)
    require_declared_shapes(
        product.product_topology_ir.get("payload"), product.repository_ir.get("payload")
    )
    repo_root = Path(repository_path).resolve().parent
    sources, source_unknowns = authority_sources(
        {
            "product_topology": topology_path,
            "repository_spec": repository_path,
            "workflow_spec": workflow_path,
            AUTHORITY_LOCK: authority_lock_path,
        },
        repo_root,
    )
    repository = product.repository_ir.get("payload") or {}
    manifest = product.product_manifest
    upstream = upstream_authority(_load_authority_lock(authority_lock_path))
    contracts, unknowns = repository_contract_documents(
        repository,
        manifest,
        sources=sources,
        upstream=upstream,
        emitted=emitted,
        topology=product.product_topology_ir.get("payload") or {},
        # W2-RG0405 RG-05: CLAUDE.md for every non-node product repository. Whether a Node
        # repository gets it is an open decision, so Node output stays byte-identical here.
        agent_instructions_document=(manifest.get("product") or {}).get("kind")
        != "node",
        compiled_document_files=_compiled_document_files(
            declared_operating_rules(repository, repo_root),
            (manifest.get("product") or {}).get("kind"),
        ),
        documents_for=_documents_for(
            product,
            authority_lock_path=authority_lock_path,
            repo_root=repo_root,
            sources=sources,
            upstream=upstream,
            emitted=[path for path, _, _ in emitted],
            node=package_facts,
        ),
    )
    contracts = [*emitted, *contracts]
    product_ref = str((manifest.get("product") or {}).get("id"))
    manifest_digest = digest(manifest)
    contracts.sort(key=lambda d: d[0])
    binding = cited_binding((manifest.get("product") or {}).get("kind"))
    plan = construct_artifact_plan(
        tuple(
            TargetIR(
                "l9.target-ir/v1",
                product_ref,
                manifest_digest,
                (binding,),
                kind,
                body,
            )
            for _, kind, body in contracts
        ),
        [{"id": f"{binding}#{path}", "path": path} for path, _, _ in contracts],
    )
    return RepoContractsBuild(
        plan,
        tuple(sorted(source_unknowns + unknowns, key=lambda u: u["field"])),
        _repository_projection(
            repository,
            gate=pending_admission_gate,
            compiled_targets=[path for path, _, _ in contracts],
        ),
    )


def write_repo_contracts(build: RepoContractsBuild, output_dir) -> list[str]:
    """Write the contract files and the four compiled root documents; return the rewritten paths.

    Every byte is computed before anything is written; reruns rewrite nothing.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    _, rewritten, _ = _render_transactionally(
        root=out,
        plan=build.plan,
        affected={a.relative_path for a in build.plan.artifacts},
    )
    return sorted(rewritten)


def check_repo_contracts(build: RepoContractsBuild, output_dir) -> list[dict[str, str]]:
    """Recompiled bytes versus *output_dir*: ``{path, status}`` per drifted file; reads only.

    ``status`` is ``missing`` or ``modified``. An empty list means the directory holds exactly the
    bytes this compile produces for every planned file.
    """
    out = Path(output_dir)
    drift: list[dict[str, str]] = []
    for art in build.plan.artifacts:
        path = out / art.relative_path
        if not path.is_file() or path.is_symlink():
            drift.append({"path": art.relative_path, "status": "missing"})
        elif path.read_bytes() != art.content:
            drift.append({"path": art.relative_path, "status": "modified"})
    return sorted(drift, key=lambda d: d["path"])


def _generated_imports(artifacts) -> set[str]:
    """Top-level modules the generated package imports absolutely (it has no relative imports)."""
    tops: set[str] = set()
    for art in artifacts:
        for node in ast.walk(ast.parse(art.content)):
            if isinstance(node, ast.Import):
                tops.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                tops.add(node.module.split(".")[0])
    return tops


def _node_distribution_plan(
    product, authority, code_plan, bound_paths, external_modules, target
) -> tuple[dict, tuple]:
    """The node distribution record and its pyproject artifact, or ``not_declared`` and nothing."""
    python_paths = [a.relative_path for a in code_plan.artifacts] + [
        p for p in bound_paths if p.endswith(".py")
    ]
    repository = product.repository_ir.get("payload") or {}
    if repository.get("packaging") is None:
        return {"status": NOT_DECLARED}, ()
    layout = package_layout(python_paths)
    node_tops = {name.split(".")[0] for name in layout["packages"]}
    modules = (
        set(external_modules) | _generated_imports(code_plan.artifacts)
    ) - node_tops
    declared = node_distribution(repository, layout=layout, modules=modules)
    if declared is None:  # packaging is present, so this is a defect, never a fallback
        raise InvalidRequest("declared packaging produced no node distribution")
    binding = authority.binding(PYPROJECT_BINDING)
    if binding is None:
        raise InvalidRequest(
            "pyproject binding is not in the authority binding catalog",
            diagnostics={"binding": PYPROJECT_BINDING},
        )
    # python-gate-node@1 realizes a Python package, so the ecosystem is Python by binding.
    document = declared.complete(
        lower_pyproject(binding, declared.resolved, ecosystem="python")
    )
    plan = construct_artifact_plan(
        (target("toml", document),),
        [{"id": f"{PYPROJECT_BINDING}#{PYPROJECT_FILE}", "path": PYPROJECT_FILE}],
    )
    (artifact,) = plan.artifacts
    record = {
        **declared.record,
        "pyproject": {"path": PYPROJECT_FILE, "digest": digest_bytes(artifact.content)},
    }
    return record, plan.artifacts


def clear_node_build(output_dir) -> None:
    """Remove this stage's evidence, so a refused rebuild cannot leave a prior success behind."""
    out = Path(output_dir)
    for name in (_NODE_RECEIPT_FILE, _NODE_MANIFEST_FILE):
        (out / name).unlink(missing_ok=True)


def _stray_node_entries(out: Path, planned: set[str]) -> list[str]:
    """Every entry of the node directory the plan does not account for (coordinator ruling F-NB-1).

    A planned path is a regular file; its ancestors are the only directories. Any other regular
    file, any directory with no planned file beneath it, and every symlink (even at a planned path)
    is a stray. Nothing is deleted: the caller refuses and names the strays.
    """
    expected_dirs = {
        str(parent)
        for path in planned
        for parent in PurePosixPath(path).parents
        if str(parent) != "."
    }
    strays: list[str] = []
    for dirpath, dirnames, filenames in os.walk(out):
        base = Path(dirpath).relative_to(out)
        for name in list(dirnames):
            rel = (base / name).as_posix()
            if (Path(dirpath) / name).is_symlink() or rel not in expected_dirs:
                strays.append(rel)
                dirnames.remove(name)
        for name in filenames:
            rel = (base / name).as_posix()
            entry = Path(dirpath) / name
            if entry.is_symlink() or not entry.is_file() or rel not in planned:
                strays.append(rel)
    return sorted(strays)


def _manifest_paths(manifest: dict) -> set[str]:
    """Every file the node manifest attests, plus the two evidence files themselves."""
    paths = {_NODE_MANIFEST_FILE, _NODE_RECEIPT_FILE}
    paths.update(str(e.get("path")) for e in manifest.get("generated") or [])
    paths.update(
        str(e.get("path"))
        for e in (manifest.get("packaging") or {}).get("included_bound_sources") or []
    )
    pyproject = (manifest.get("distribution") or {}).get("pyproject")
    if pyproject is not None:
        paths.add(str(pyproject.get("path")))
    paths.update(
        str(e.get("path")) for e in (manifest.get("birth") or {}).get("artifacts") or []
    )
    return paths


def write_node_build(build: NodeBuild, output_dir) -> list[str]:
    """Write the package and its evidence through the transactional renderer; return rewritten paths.

    Refuses, writing nothing, when the node directory already holds anything outside the plan.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    strays = _stray_node_entries(out, {a.relative_path for a in build.plan.artifacts})
    if strays:
        raise OutputPathForbidden(
            "node output directory holds entries outside the artifact plan",
            diagnostics={"output_dir": str(out), "stray": strays},
        )
    _, rewritten, _ = _render_transactionally(
        root=out,
        plan=build.plan,
        affected={a.relative_path for a in build.plan.artifacts},
    )
    verify_node_build(out)
    return rewritten


def verify_node_build(output_dir) -> dict:
    """Every generated file still has the bytes its manifest and receipt claim, and still parses."""
    out = Path(output_dir)
    refuse_partial_output(out)
    receipt = _load_yaml_mapping(out / _NODE_RECEIPT_FILE, "node receipt")
    validate_receipt_document(receipt)
    manifest = _load_yaml_mapping(out / _NODE_MANIFEST_FILE, "node manifest")
    if receipt.get("operation") != _NODE_OPERATION or digest(manifest) != (
        receipt.get("output") or {}
    ).get("digest"):
        raise RevisionMismatch(
            "node artifact manifest does not match its compilation receipt",
            diagnostics={"observed": digest(manifest)},
        )
    for entry in manifest.get("generated") or []:
        path = out / entry["path"]
        raw = path.read_bytes() if path.is_file() else None
        if raw is None or digest_bytes(raw) != entry["digest"]:
            raise RevisionMismatch(
                "generated artifact does not match its recorded digest",
                diagnostics={"path": entry["path"]},
            )
        try:
            compile(raw, entry["path"], "exec", dont_inherit=True)
        except SyntaxError as exc:
            raise RevisionMismatch(
                "generated artifact is not valid Python",
                diagnostics={"path": entry["path"]},
            ) from exc
    verify_included_sources(
        out, (manifest.get("packaging") or {}).get("included_bound_sources") or []
    )
    pyproject = (manifest.get("distribution") or {}).get("pyproject")
    if pyproject is not None:
        path = out / PYPROJECT_FILE
        raw = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        if (
            pyproject.get("path") != PYPROJECT_FILE
            or raw is None
            or digest_bytes(raw) != pyproject.get("digest")
        ):
            raise RevisionMismatch(
                "node pyproject does not match its recorded digest",
                diagnostics={"path": PYPROJECT_FILE},
            )
    for entry in (manifest.get("birth") or {}).get("artifacts") or []:
        path = out / str(entry.get("path"))
        raw = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        if raw is None or digest_bytes(raw) != entry.get("digest"):
            raise RevisionMismatch(
                "birth artifact does not match its recorded digest",
                diagnostics={"path": entry.get("path")},
            )
    # Conformance harness source is never part of a node, listed or not.
    excluded = [
        tuple(p for p in str(r).split("/") if p)
        for r in (manifest.get("packaging") or {}).get("excluded_harness_roots") or []
    ]
    present = [
        p.relative_to(out).as_posix()
        for p in sorted(out.rglob("*"))
        if p.is_file() or p.is_symlink()
    ]
    try:
        check_packaged_paths(_manifest_paths(manifest) | set(present), excluded)
    except OutputPathForbidden as exc:
        raise RevisionMismatch(
            "node directory or manifest holds conformance harness source",
            diagnostics=exc.diagnostics,
        ) from exc
    # The whole directory is attested, not only the listed files (F-NB-1).
    strays = _stray_node_entries(out, _manifest_paths(manifest))
    if strays:
        raise RevisionMismatch(
            "node directory holds entries its manifest does not attest",
            diagnostics={"stray": strays},
        )
    return manifest


def write_pattern_obligations(build: ProductBuild, path) -> Path:
    """Write the build's pattern-obligation record to *path*, only where a caller asks for it.

    It is not part of :func:`write_product_build`: a product build's files stay the ones every
    recorded build has.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_if_changed_text(
        target,
        yaml.safe_dump(
            normalize(dict(build.pattern_obligations)),
            sort_keys=True,
            allow_unicode=True,
        ),
    )
    return target


# What Stages 8 and 12 came to, beside the manifest they belong to. Compiler-owned evidence, no canonical schema.
CONFORMANCE_STAGES_FILE = "conformance-stages.yaml"
_CONFORMANCE_STAGES_SCHEMA = "l9.semantic-compiler.conformance-stages/v1"


def conformance_stages_record(build: ProductBuild) -> dict[str, Any]:
    """Status and reasons of Stages 8 and 12, with the product and the digest of the manifest they belong to."""
    return {
        "product_ref": build.product_manifest["product"]["id"],
        "manifest_digest": build.product_manifest["manifest_digest"],
        **build.conformance_stages,
    }


def write_product_build(build: ProductBuild, output_dir="build/product"):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "product-topology.ir.yaml": build.product_topology_ir,
        "repository-spec.ir.yaml": build.repository_ir,
        "workflow-spec.ir.yaml": build.workflow_ir,
        "product-manifest.yaml": build.product_manifest,
        CONFORMANCE_STAGES_FILE: {
            "schema": _CONFORMANCE_STAGES_SCHEMA,
            **conformance_stages_record(build),
        },
    }
    paths = []
    for name, doc in files.items():
        p = out / name
        atomic_write_if_changed_text(
            p, yaml.safe_dump(doc, sort_keys=True, allow_unicode=True)
        )
        paths.append(p)
    return tuple(paths)
