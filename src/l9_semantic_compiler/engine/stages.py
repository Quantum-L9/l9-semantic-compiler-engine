from __future__ import annotations

import copy
import re
from collections.abc import Collection
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

from .canonical import atomic_write_immutable_text, digest, normalize
from .errors import InternalFailure, InvalidRequest
from .loader import _refuse_alias_expansion
from .models import Coordinate, PassObservation
from .solver_profile import NOT_APPLICABLE, PASS, RECEIPT_RESULTS, StageVerdict
from .source_identity import compiler_source_digest

_SAFE_LOADER: Any = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

CHECKPOINT_SCHEMA = "l9.semantic-compiler.stage-checkpoint/v1"
DEFAULT_STAGE_LEDGER_ROOT = ".l9/compiler/stages"
LEGACY_CANDIDATE_SCHEMA = "l9.semantic-compiler.stage-checkpoint-candidate/v1"
ATTEMPT_LINK_SCHEMA = "l9.semantic-compiler.stage-attempt-link/v1"
STAGE_RECEIPT_SCHEMA = "l9.compiler-stage-receipt/v1"
STAGE_RECEIPT_TYPE = "l9.receipt/compiler-stage@1"
RESUMABLE_STAGE_CONTRACT = "l9.contract/semantic-compiler-resumable-stage@1"
WORKFLOW_REF = "l9.workflow/semantic-compilation"
WORKFLOW_REVISION = "version:1"
COMPILER_IDENTITY = "l9-semantic-compiler"

# P0-P2 must execute to establish request validity and the exact dependency closure.
# P10.5 onward is current-target/effect/observation work and must execute each attempt.
REUSABLE_STAGE_REFS = {
    "P3.type_and_dimension_checking",
    "P4.canonical_normalization",
    "P5.domain_calculus_expansion",
    "P6.semantic_ir_construction",
    "P7.dependency_graph_construction",
    "P8.target_binding_composition",
    "P9.target_lowering",
    "P10.artifact_planning",
}


ENGINE_OPERATION_BASIS = "compiler_operation_checks"


def operation_verdict(observation: PassObservation, *, operation: str) -> StageVerdict:
    """The verdict of an engine pass that is not a stage of a canonical compilation profile.

    Engine passes (P0-P15) run under ``l9.workflow/semantic-compilation``, whose profiles are not
    entries of ``compilation_profiles.yaml``; no solver is projected for them, so none is named.
    The pass's own mechanical checks raise on failure, and ``record`` has already verified the
    output digest, so reaching this point is the evidence the result rests on. The receipt says
    exactly that: ``validator_or_solver_ref`` is null and the basis is named.
    """
    return StageVerdict(
        stage_id=observation.pass_id,
        result=PASS,
        validator_or_solver_ref=None,
        validator_or_solver_version=None,
        validation_profile_or_ruleset_digest=None,
        applicable_constraint_refs=(),
        evidence={
            "basis": ENGINE_OPERATION_BASIS,
            "operation": operation,
            "pass_state": observation.state,
            "output_digest_verified": True,
            "solver_projection": "not_projected_by_a_canonical_compilation_profile",
        },
    )


def receipt_is_genuine_pass(receipt: dict[str, Any]) -> bool:
    """Reuse keys only on a receipt whose own verdict is a pass with no unknown reason (A2)."""
    validation = receipt.get("validation")
    return (
        receipt.get("result") == PASS
        and receipt.get("result") in RECEIPT_RESULTS
        and isinstance(validation, dict)
        and validation.get("unknown_reason") is None
        and "validator_or_solver_ref" in validation
        and isinstance(validation.get("applicable_constraint_refs"), list)
    )


@dataclass(frozen=True)
class StageCheckpoint:
    schema: str
    stage_ref: str
    stage_operation: str
    checkpoint_identity: str
    compilation_key: str
    exact_subject_coordinates: dict[str, Any]
    exact_profile_coordinates: dict[str, Any]
    source_coordinates: tuple[dict[str, Any], ...]
    dependency_closure_digest: str | None
    authority_revision: str
    compiler_version: str
    input_digest: str
    output_digest: str
    output_payload: Any
    upstream_checkpoint_digest: str | None
    stage_receipt: dict[str, Any] | None
    stage_receipt_digest: str | None
    grants_authority: bool
    reusable: bool
    reuse_blocker: str | None
    checkpoint_digest: str
    # None in a record from before docs/adr/0045, which no compiler takes for its own.
    compiler_source: str | None = None


@dataclass(frozen=True)
class StageCandidateStatus:
    stage_ref: str
    checkpoint_digest: str
    status: str
    reason: str
    input_digest: str
    output_digest: str
    stage_receipt_digest: str | None = None


class StageCheckpointStore:
    """Immutable content-addressed stage evidence store.

    Checkpoints remain derived evidence. Reuse authority comes only from a valid
    l9.receipt/compiler-stage@1 satisfying the admitted resumable-stage contract.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.objects = self.root / "objects"
        self.attempts = self.root / "attempts"
        # SCE-08 lookup index: index/<compilation key hex>/<checkpoint hex>, one immutable
        # marker per checkpoint, written after its object. It is a lookup hint only: every
        # object it names is still read and digest-verified, and the object's own
        # compilation_key decides membership.
        self.index = self.root / "index"
        # file name -> ((mtime_ns, ctime_ns, size, inode), verified document or None)
        self._verified: dict[
            str, tuple[tuple[int, int, int, int], dict[str, Any] | None]
        ] = {}
        self._index_complete: bool | None = None

    def _path_for(self, checkpoint_digest: str) -> Path:
        return self.objects / f"{checkpoint_digest.split(':', 1)[1]}.yaml"

    def _index_dir(self, compilation_key: str, stage_ref: str | None = None) -> Path:
        key_dir = self.index / compilation_key.split(":", 1)[-1]
        if stage_ref is None:
            return key_dir
        # A stage ref is not a safe file name; its digest is.
        return key_dir / digest({"stage_ref": stage_ref}).split(":", 1)[1]

    def write(self, checkpoint: StageCheckpoint) -> Path:
        self.objects.mkdir(parents=True, exist_ok=True)
        path = self._path_for(checkpoint.checkpoint_digest)
        content = yaml.safe_dump(asdict(checkpoint), sort_keys=True, allow_unicode=True)
        try:
            atomic_write_immutable_text(path, content)
        except FileExistsError as exc:
            raise InternalFailure(
                "content-addressed stage checkpoint collision",
                diagnostics={
                    "checkpoint_digest": checkpoint.checkpoint_digest,
                    "path": str(path),
                },
            ) from exc
        # A crash between the object and its marker leaves the store "not fully indexed",
        # which only sends lookups back to the full scan (_indexed); nothing becomes invisible.
        marker_dir = self._index_dir(checkpoint.compilation_key, checkpoint.stage_ref)
        marker_dir.mkdir(parents=True, exist_ok=True)
        try:
            atomic_write_immutable_text(
                marker_dir / path.stem, f"{checkpoint.checkpoint_digest}\n"
            )
        except FileExistsError as exc:
            raise InternalFailure(
                "immutable stage index marker collision",
                diagnostics={
                    "checkpoint_digest": checkpoint.checkpoint_digest,
                    "path": str(marker_dir / path.stem),
                },
            ) from exc
        return path

    def load_all(self) -> tuple[dict[str, Any], ...]:
        """Every verified checkpoint object, in path order, as caller-owned copies."""
        return tuple(copy.deepcopy(x) for x in self._verified_objects())

    def _indexed(self) -> bool:
        """True when every stored object has an index marker (decided once per store instance).

        A store written before SCE-08 has objects and no markers; it keeps the full scan, so
        no checkpoint it holds becomes invisible.
        """
        if self._index_complete is None:
            objects = (
                {p.stem for p in self.objects.glob("*.yaml")}
                if self.objects.exists()
                else set()
            )
            markers = (
                {p.name for p in self.index.glob("*/*/*")}
                if self.index.exists()
                else set()
            )
            self._index_complete = objects <= markers
        return self._index_complete

    def _verified_path(self, path: Path) -> dict[str, Any] | None:
        """One object, parsed and digest-checked once per file state; None if absent or not a checkpoint.

        SCE-08: lookups used to re-read and re-verify every stored object on every call
        (``candidates_for`` and ``attempt_chain`` per reused stage), so warm reuse cost
        O(stages x objects) parses and was slower than recompute. A file is now verified on
        first read and again only when its (mtime_ns, ctime_ns, size, inode) changes, so a
        replaced or rewritten object is re-verified and still refused. ctime is in the key
        because a process can restore mtime (``os.utime``) but not ctime, so a same-length
        rewrite with the original mtime is still seen. A refusal is never memoized: an
        invalid object fails on every read. The returned document is this store's own and
        must not leave it uncopied.
        """
        try:
            stat = path.stat()
        except FileNotFoundError:
            self._verified.pop(path.name, None)
            return None
        state = (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
        cached = self._verified.get(path.name)
        if cached is not None and cached[0] == state:
            return cached[1]
        self._verified.pop(path.name, None)
        document = self._verify_object(path)
        self._verified[path.name] = (state, document)
        return document

    def _verified_objects(self) -> tuple[dict[str, Any], ...]:
        """Every verified checkpoint document in the store, in path order (the full scan)."""
        if not self.objects.exists():
            self._verified.clear()
            return ()
        out = []
        for path in sorted(self.objects.glob("*.yaml")):
            document = self._verified_path(path)
            if document is not None:
                out.append(document)
        return tuple(out)

    def _verified_for_key(
        self, compilation_key: str, stage_ref: str | None = None
    ) -> tuple[dict[str, Any], ...]:
        """Verified checkpoints whose own compilation_key (and stage_ref, when given) match.

        Through the index when the store is fully indexed (O(matching checkpoints)),
        otherwise through the full scan. A marker whose object is gone is skipped, so the
        checkpoint is absent and recomputed, as a missing object always was.
        """
        if not self._indexed():
            candidates: tuple[dict[str, Any], ...] = self._verified_objects()
        else:
            directory = self._index_dir(compilation_key, stage_ref)
            pattern = "*" if stage_ref is not None else "*/*"
            found = []
            markers = sorted(directory.glob(pattern)) if directory.exists() else ()
            for marker in markers:
                path = self.objects / f"{marker.name}.yaml"
                # A marker whose object is gone names nothing: the checkpoint is absent and
                # its stage is recomputed, exactly as a missing object was before the index.
                document = self._verified_path(path)
                if document is not None:
                    found.append(document)
            candidates = tuple(found)
        return tuple(
            x
            for x in candidates
            if x.get("compilation_key") == compilation_key
            and (stage_ref is None or x.get("stage_ref") == stage_ref)
        )

    def _verify_object(self, path: Path) -> dict[str, Any] | None:
        """One stored object verified, or None when it is not a reusable checkpoint; raises on tampering."""
        # libyaml's safe loader when present (PyYAML ships it): same safe resolver, several
        # times faster. Any parse difference cannot pass unnoticed: the digests below bind the
        # parsed document to the digest recorded at write time, so a mismatch is a refusal.
        raw = path.read_bytes()
        # nosemgrep: l9.baseline.python.broad-except -- third-party parser boundary, as in loader.safe_load_yaml: the parser raises more than YAMLError, and any failure is a damaged object
        try:
            text = raw.decode("utf-8")
            document = yaml.load(text, Loader=_SAFE_LOADER)  # noqa: S506
            _refuse_alias_expansion(document, len(text))
        except Exception as exc:
            raise InternalFailure(
                "stage checkpoint is not readable",
                diagnostics={
                    "path": str(path),
                    "detail": f"{type(exc).__name__}: {exc}",
                },
            ) from exc
        if not isinstance(document, dict):
            return None
        if document.get("schema") == LEGACY_CANDIDATE_SCHEMA:
            # v0.5.0 cache evidence remains immutable history but is not reusable
            # under the admitted receipt contract because it has no stage receipt.
            return None
        if document.get("schema") != CHECKPOINT_SCHEMA:
            return None
        supplied = document.get("checkpoint_digest")
        base = dict(document)
        base.pop("checkpoint_digest", None)
        observed = digest(base)
        if supplied != observed:
            raise InternalFailure(
                "stage checkpoint digest mismatch",
                diagnostics={
                    "path": str(path),
                    "expected": supplied,
                    "observed": observed,
                },
            )
        if digest(document.get("output_payload")) != document.get("output_digest"):
            raise InternalFailure(
                "stage checkpoint payload digest mismatch",
                diagnostics={
                    "path": str(path),
                    "stage_ref": document.get("stage_ref"),
                },
            )
        receipt = document.get("stage_receipt")
        if receipt is not None:
            self._validate_receipt_integrity(receipt, path=path)
            if receipt.get("receipt_digest") != document.get("stage_receipt_digest"):
                raise InternalFailure(
                    "stage checkpoint receipt binding mismatch",
                    diagnostics={
                        "path": str(path),
                        "stage_ref": document.get("stage_ref"),
                    },
                )
        return document

    @staticmethod
    def _validate_receipt_integrity(
        receipt: dict[str, Any], *, path: Path | None = None
    ) -> None:
        if (
            receipt.get("schema") != STAGE_RECEIPT_SCHEMA
            or receipt.get("receipt_type") != STAGE_RECEIPT_TYPE
        ):
            raise InternalFailure(
                "invalid compiler stage receipt family",
                diagnostics={
                    "path": str(path) if path else None,
                    "schema": receipt.get("schema"),
                    "receipt_type": receipt.get("receipt_type"),
                },
            )
        supplied = receipt.get("receipt_digest")
        base = dict(receipt)
        base.pop("receipt_digest", None)
        observed = digest(base)
        if supplied != observed:
            raise InternalFailure(
                "compiler stage receipt digest mismatch",
                diagnostics={
                    "path": str(path) if path else None,
                    "expected": supplied,
                    "observed": observed,
                },
            )

    @staticmethod
    def _attempt_dir_name(attempt_identity: str) -> str:
        return digest({"attempt_identity": attempt_identity}).split(":", 1)[1]

    def link_attempt(
        self, *, attempt_identity: str, ordinal: int, checkpoint: StageCheckpoint
    ) -> Path:
        directory = self.attempts / self._attempt_dir_name(attempt_identity)
        directory.mkdir(parents=True, exist_ok=True)
        safe_stage = re.sub(r"[^A-Za-z0-9_.-]+", "_", checkpoint.stage_ref)
        path = directory / f"{ordinal:03d}-{safe_stage}.yaml"
        document = {
            "schema": ATTEMPT_LINK_SCHEMA,
            "attempt_identity": attempt_identity,
            "ordinal": ordinal,
            "stage_ref": checkpoint.stage_ref,
            "checkpoint_digest": checkpoint.checkpoint_digest,
            "upstream_checkpoint_digest": checkpoint.upstream_checkpoint_digest,
            "stage_receipt_digest": checkpoint.stage_receipt_digest,
            "compilation_key": checkpoint.compilation_key,
        }
        content = yaml.safe_dump(document, sort_keys=True, allow_unicode=True)
        try:
            atomic_write_immutable_text(path, content)
        except FileExistsError as exc:
            raise InternalFailure(
                "immutable stage attempt link collision",
                diagnostics={
                    "attempt_identity": attempt_identity,
                    "ordinal": ordinal,
                    "path": str(path),
                },
            ) from exc
        return path

    def attempt_chain(self, attempt_identity: str) -> tuple[dict[str, Any], ...]:
        directory = self.attempts / self._attempt_dir_name(attempt_identity)
        if not directory.exists():
            return ()
        chain: list[dict[str, Any]] = []
        expected_ordinal = 0
        prior_digest: str | None = None
        for path in sorted(directory.glob("*.yaml")):
            link = yaml.safe_load(path.read_text())
            if not isinstance(link, dict) or link.get("schema") != ATTEMPT_LINK_SCHEMA:
                raise InternalFailure(
                    "invalid stage attempt link", diagnostics={"path": str(path)}
                )
            if link.get("attempt_identity") != attempt_identity:
                raise InternalFailure(
                    "stage attempt identity mismatch", diagnostics={"path": str(path)}
                )
            if link.get("ordinal") != expected_ordinal:
                raise InternalFailure(
                    "stage attempt ordinal gap",
                    diagnostics={
                        "path": str(path),
                        "expected_ordinal": expected_ordinal,
                        "observed": link.get("ordinal"),
                    },
                )
            checkpoint_digest = str(link.get("checkpoint_digest"))
            # SCE-08: read only the object the link names (content-addressed path), not the
            # whole store. A file whose verified content names another digest is not this
            # checkpoint, exactly as when objects were keyed by their own checkpoint_digest.
            item = (
                self._verified_path(self._path_for(checkpoint_digest))
                if ":" in checkpoint_digest
                else None
            )
            if item is not None and item.get("checkpoint_digest") != checkpoint_digest:
                item = None
            if item is None:
                raise InternalFailure(
                    "stage attempt references missing checkpoint",
                    diagnostics={
                        "path": str(path),
                        "checkpoint_digest": checkpoint_digest,
                    },
                )
            if (
                link.get("upstream_checkpoint_digest") != prior_digest
                or item.get("upstream_checkpoint_digest") != prior_digest
            ):
                raise InternalFailure(
                    "stage attempt predecessor mismatch",
                    diagnostics={"path": str(path), "expected_upstream": prior_digest},
                )
            if link.get("stage_ref") != item.get("stage_ref"):
                raise InternalFailure(
                    "stage attempt stage mismatch", diagnostics={"path": str(path)}
                )
            if link.get("stage_receipt_digest") != item.get("stage_receipt_digest"):
                raise InternalFailure(
                    "stage attempt receipt mismatch", diagnostics={"path": str(path)}
                )
            chain.append(copy.deepcopy(item))
            prior_digest = checkpoint_digest
            expected_ordinal += 1
        return tuple(chain)

    def candidates_for(
        self, compilation_key: str, stage_ref: str | None = None
    ) -> tuple[dict[str, Any], ...]:
        return tuple(
            copy.deepcopy(x) for x in self._verified_for_key(compilation_key, stage_ref)
        )


class StageCheckpointSession:
    def __init__(
        self,
        *,
        profile: dict[str, Any] | None,
        semantic_spec_ref: str,
        semantic_spec_revision: str,
        semantic_spec_digest: str,
        compilation_profile: dict[str, Any],
        outputs: list[dict[str, Any]],
        equivalence_mode: str,
        target_observation_profile: dict[str, Any] | None,
        authority_revision: str,
        compiler_version: str,
        pending_admission: dict[str, Any] | None = None,
        reusable_stages: Collection[str] | None = None,
    ) -> None:
        # The stages this caller may reuse: those of the projection pipeline, unless it names its own.
        self.reusable_stages = (
            REUSABLE_STAGE_REFS if reusable_stages is None else reusable_stages
        )
        # The label of a compile under a pending-admission gate; every receipt of it carries it.
        self.pending_admission = pending_admission
        self.profile = profile or {}
        self.enabled = bool(self.profile.get("enabled", False))
        self.mode = (
            self.profile.get("mode", "record_only") if self.enabled else "disabled"
        )
        self.attempt_identity = str(
            self.profile.get("attempt_identity") or f"l9.compile-attempt/{uuid4().hex}"
        )
        self.store: StageCheckpointStore | None = None
        self.recorded: list[StageCheckpoint] = []
        self.reused: list[StageCheckpoint] = []
        self._upstream_checkpoint_digest: str | None = None
        self._upstream_receipt_digest: str | None = None
        self._source_coordinates: tuple[Coordinate, ...] = ()
        self._dependency_closure_digest: str | None = None
        self.exact_subject_coordinates = {
            "ref": semantic_spec_ref,
            "revision": semantic_spec_revision,
            "digest": semantic_spec_digest,
        }
        self.exact_profile_coordinates = {
            "ref": compilation_profile.get("ref"),
            "revision": compilation_profile.get("revision"),
            "digest": compilation_profile.get("digest"),
        }
        self.authority_revision = authority_revision
        self.compiler_version = compiler_version
        # Two working copies can state one version. Only a session with a store asks which one this is.
        self.compiler_source = compiler_source_digest() if self.enabled else None
        self.compilation_key = digest(
            {
                "semantic_spec_ref": semantic_spec_ref,
                "semantic_spec_revision": semantic_spec_revision,
                "semantic_spec_digest": semantic_spec_digest,
                "compilation_profile": self.exact_profile_coordinates,
                "outputs": outputs,
                "equivalence_mode": equivalence_mode,
                "target_observation_profile": target_observation_profile,
                "authority_revision": authority_revision,
                "compiler_version": compiler_version,
                "compiler_source": self.compiler_source,
            }
        )
        if not self.enabled:
            return
        root = self.profile.get("store_root") or DEFAULT_STAGE_LEDGER_ROOT
        if self.mode not in {"record_only", "reuse"}:
            raise InvalidRequest(
                "unsupported resume_profile.mode",
                diagnostics={"mode": self.mode, "supported": ["record_only", "reuse"]},
            )
        self.store = StageCheckpointStore(root)

    def bind_source_coordinates(
        self, coordinates: tuple[Coordinate, ...], dependency_closure_digest: str
    ) -> None:
        self._source_coordinates = coordinates
        self._dependency_closure_digest = dependency_closure_digest

    def _emit_stage_receipt(
        self,
        observation: PassObservation,
        *,
        operation: str,
        verdict: StageVerdict,
    ) -> dict[str, Any] | None:
        if self._dependency_closure_digest is None:
            return None
        if verdict.stage_id != observation.pass_id:
            raise InternalFailure(
                "stage verdict judged a different stage",
                diagnostics={
                    "stage_ref": observation.pass_id,
                    "verdict_stage": verdict.stage_id,
                },
            )
        if verdict.result == NOT_APPLICABLE:
            # This receipt schema cannot say it, and must never say pass for it (docs/adr/0027).
            raise InvalidRequest(
                "a compiler-stage receipt cannot state not_applicable",
                diagnostics={"stage_ref": observation.pass_id},
            )
        validation = verdict.receipt_fields()
        upstream_receipt_digest = self._upstream_receipt_digest
        predecessor_required = upstream_receipt_digest is not None
        inputs = [
            {
                "ref": f"{self.exact_subject_coordinates['ref']}#stage-input/{observation.pass_id}",
                "digest": observation.input_digest,
            }
        ]
        inputs.extend(
            {"ref": c.ref, "digest": c.digest} for c in self._source_coordinates
        )
        base: dict[str, Any] = {
            "schema": STAGE_RECEIPT_SCHEMA,
            "receipt_identity": "pending",
            "receipt_type": STAGE_RECEIPT_TYPE,
            "exact_subject_ref": self.exact_subject_coordinates["ref"],
            "claim": "exact compiler stage output produced under current governing coordinates",
            "workflow": {"ref": WORKFLOW_REF, "revision_or_digest": WORKFLOW_REVISION},
            "stage": {"id": observation.pass_id, "operation": operation},
            "inputs": inputs,
            "profile": self.exact_profile_coordinates,
            "dependency_closure_digest": self._dependency_closure_digest,
            "output": {
                "ref": f"{self.exact_subject_coordinates['ref']}#stage-output/{observation.pass_id}",
                "digest": observation.output_digest,
            },
            "predecessor": {
                "required": predecessor_required,
                "receipt_ref": f"l9.compiler-stage-receipt/{upstream_receipt_digest.split(':', 1)[1]}"
                if upstream_receipt_digest is not None
                else None,
                "receipt_digest": upstream_receipt_digest,
            },
            "governing_coordinates": {
                "authority_revision": self.authority_revision,
                "compiler_identity": COMPILER_IDENTITY,
                "compiler_version": self.compiler_version,
                "subject_revision": self.exact_subject_coordinates["revision"],
                "subject_digest": self.exact_subject_coordinates["digest"],
                "contract_ref": RESUMABLE_STAGE_CONTRACT,
                **(
                    {"pending_admission": self.pending_admission}
                    if self.pending_admission is not None
                    else {}
                ),
            },
            # A2: the verdict's own result, never a literal; plus the Foundation validation
            # receipt fields (receipt_catalog.yaml receipts.validation) it was judged under.
            "result": validation["result"],
            "validation": {
                "validator_or_solver_ref": validation["validator_or_solver_ref"],
                "validator_or_solver_version": validation[
                    "validator_or_solver_version"
                ],
                "validation_profile_or_ruleset_digest": validation[
                    "validation_profile_or_ruleset_digest"
                ],
                "applicable_constraint_refs": validation["applicable_constraint_refs"],
                "unknown_reason": validation["unknown_reason"],
                "evidence": validation["evidence"],
            },
            "currentness_basis": {
                "input_digest": observation.input_digest,
                "profile_digest": self.exact_profile_coordinates.get("digest"),
                "dependency_closure_digest": self._dependency_closure_digest,
                "authority_revision": self.authority_revision,
                "compiler_version": self.compiler_version,
            },
            "verification_basis": {
                "stage_output_digest": observation.output_digest,
                "checkpoint_store_grants_authority": False,
            },
            "producer_identity": {
                "compiler": COMPILER_IDENTITY,
                "version": self.compiler_version,
            },
            "diagnostics": [],
        }
        identity_seed = digest(
            {k: v for k, v in base.items() if k != "receipt_identity"}
        )
        base["receipt_identity"] = (
            "l9.compiler-stage-receipt/" + identity_seed.split(":", 1)[1]
        )
        base["receipt_digest"] = digest(base)
        return base

    def record(
        self,
        observation: PassObservation,
        output_payload: Any,
        *,
        operation: str,
        verdict: StageVerdict | None = None,
    ) -> StageCheckpoint | None:
        if not self.enabled or self.store is None:
            return None
        payload = normalize(output_payload)
        output_digest = digest(payload)
        if output_digest != observation.output_digest:
            raise InternalFailure(
                "stage payload digest did not match pass observation",
                diagnostics={
                    "stage_ref": observation.pass_id,
                    "expected": observation.output_digest,
                    "observed": output_digest,
                },
            )
        if verdict is None:
            verdict = operation_verdict(observation, operation=operation)
        receipt = self._emit_stage_receipt(
            observation, operation=operation, verdict=verdict
        )
        reusable = (
            observation.pass_id in self.reusable_stages
            and receipt is not None
            and verdict.is_pass
        )
        reuse_blocker = (
            None
            if reusable
            else (
                "dependency_closure_not_yet_resolved"
                if receipt is None
                else (
                    "stage_not_declared_reusable"
                    if observation.pass_id not in self.reusable_stages
                    else "stage_result_not_pass"
                )
            )
        )
        base = {
            "schema": CHECKPOINT_SCHEMA,
            "stage_ref": observation.pass_id,
            "stage_operation": operation,
            "checkpoint_identity": "pending",
            "compilation_key": self.compilation_key,
            "exact_subject_coordinates": self.exact_subject_coordinates,
            "exact_profile_coordinates": self.exact_profile_coordinates,
            "source_coordinates": [asdict(c) for c in self._source_coordinates],
            "dependency_closure_digest": self._dependency_closure_digest,
            "authority_revision": self.authority_revision,
            "compiler_version": self.compiler_version,
            "compiler_source": self.compiler_source,
            "input_digest": observation.input_digest,
            "output_digest": observation.output_digest,
            "output_payload": payload,
            "upstream_checkpoint_digest": self._upstream_checkpoint_digest,
            "stage_receipt": receipt,
            "stage_receipt_digest": receipt.get("receipt_digest") if receipt else None,
            "grants_authority": False,
            "reusable": reusable,
            "reuse_blocker": reuse_blocker,
        }
        identity = digest({k: v for k, v in base.items() if k != "checkpoint_identity"})
        base["checkpoint_identity"] = "l9.stage-checkpoint/" + identity.split(":", 1)[1]
        checkpoint_digest = digest(base)
        checkpoint = StageCheckpoint(
            base["schema"],
            base["stage_ref"],
            base["stage_operation"],
            base["checkpoint_identity"],
            base["compilation_key"],
            base["exact_subject_coordinates"],
            base["exact_profile_coordinates"],
            tuple(base["source_coordinates"]),
            base["dependency_closure_digest"],
            base["authority_revision"],
            base["compiler_version"],
            base["input_digest"],
            base["output_digest"],
            base["output_payload"],
            base["upstream_checkpoint_digest"],
            base["stage_receipt"],
            base["stage_receipt_digest"],
            base["grants_authority"],
            base["reusable"],
            base["reuse_blocker"],
            checkpoint_digest,
            base["compiler_source"],
        )
        self.store.write(checkpoint)
        self.store.link_attempt(
            attempt_identity=self.attempt_identity,
            ordinal=len(self.recorded) + len(self.reused),
            checkpoint=checkpoint,
        )
        self.recorded.append(checkpoint)
        self._upstream_checkpoint_digest = checkpoint_digest
        self._upstream_receipt_digest = checkpoint.stage_receipt_digest
        return checkpoint

    @staticmethod
    def _checkpoint_from_dict(item: dict[str, Any]) -> StageCheckpoint:
        return StageCheckpoint(
            item["schema"],
            item["stage_ref"],
            item["stage_operation"],
            item["checkpoint_identity"],
            item["compilation_key"],
            item["exact_subject_coordinates"],
            item["exact_profile_coordinates"],
            tuple(item.get("source_coordinates") or ()),
            item.get("dependency_closure_digest"),
            item["authority_revision"],
            item["compiler_version"],
            item["input_digest"],
            item["output_digest"],
            item["output_payload"],
            item.get("upstream_checkpoint_digest"),
            item.get("stage_receipt"),
            item.get("stage_receipt_digest"),
            bool(item.get("grants_authority")),
            bool(item.get("reusable")),
            item.get("reuse_blocker"),
            item["checkpoint_digest"],
            item.get("compiler_source"),
        )

    def _validate_reuse_candidate(
        self, item: dict[str, Any], *, stage_ref: str, operation: str, input_digest: str
    ) -> bool:
        if not item.get("reusable") or stage_ref not in self.reusable_stages:
            return False
        if (
            item.get("stage_ref") != stage_ref
            or item.get("stage_operation") != operation
        ):
            return False
        if item.get("input_digest") != input_digest:
            return False
        if item.get("exact_subject_coordinates") != self.exact_subject_coordinates:
            return False
        if item.get("exact_profile_coordinates") != self.exact_profile_coordinates:
            return False
        if (
            item.get("authority_revision") != self.authority_revision
            or item.get("compiler_version") != self.compiler_version
        ):
            return False
        if item.get("dependency_closure_digest") != self._dependency_closure_digest:
            return False
        receipt = item.get("stage_receipt")
        if not isinstance(receipt, dict):
            return False
        StageCheckpointStore._validate_receipt_integrity(receipt)
        if receipt.get("exact_subject_ref") != self.exact_subject_coordinates["ref"]:
            return False
        if receipt.get("workflow") != {
            "ref": WORKFLOW_REF,
            "revision_or_digest": WORKFLOW_REVISION,
        }:
            return False
        if receipt.get("stage") != {"id": stage_ref, "operation": operation}:
            return False
        if receipt.get("profile") != self.exact_profile_coordinates:
            return False
        if receipt.get("dependency_closure_digest") != self._dependency_closure_digest:
            return False
        if not receipt_is_genuine_pass(receipt):
            return False
        governing = receipt.get("governing_coordinates") or {}
        if governing.get("authority_revision") != self.authority_revision:
            return False
        if governing.get("pending_admission") != self.pending_admission:
            return False
        if (
            governing.get("compiler_identity") != COMPILER_IDENTITY
            or governing.get("compiler_version") != self.compiler_version
        ):
            return False
        if (
            governing.get("subject_revision")
            != self.exact_subject_coordinates["revision"]
            or governing.get("subject_digest")
            != self.exact_subject_coordinates["digest"]
        ):
            return False
        pred = receipt.get("predecessor") or {}
        expected_required = self._upstream_receipt_digest is not None
        if bool(pred.get("required")) != expected_required:
            return False
        if pred.get("receipt_digest") != self._upstream_receipt_digest:
            return False
        if receipt.get("output", {}).get("digest") != item.get("output_digest"):
            return False
        if digest(item.get("output_payload")) != item.get("output_digest"):
            return False
        stage_input = (receipt.get("inputs") or [{}])[0]
        if stage_input.get("digest") != input_digest:
            return False
        return True

    def try_reuse(
        self, *, stage_ref: str, operation: str, input_payload: Any
    ) -> StageCheckpoint | None:
        if not self.enabled or self.mode != "reuse" or self.store is None:
            return None
        if (
            self._dependency_closure_digest is None
            or stage_ref not in self.reusable_stages
        ):
            return None
        input_digest = digest(input_payload)
        candidates = [
            x
            for x in self.store.candidates_for(self.compilation_key, stage_ref)
            if x.get("stage_ref") == stage_ref
        ]
        valid = [
            x
            for x in candidates
            if self._validate_reuse_candidate(
                x, stage_ref=stage_ref, operation=operation, input_digest=input_digest
            )
        ]
        if not valid:
            return None
        # Same exact coordinates imply equivalent content-addressed evidence. Pick deterministically.
        item = sorted(valid, key=lambda x: str(x.get("checkpoint_digest")))[0]
        checkpoint = self._checkpoint_from_dict(item)
        self.store.link_attempt(
            attempt_identity=self.attempt_identity,
            ordinal=len(self.recorded) + len(self.reused),
            checkpoint=checkpoint,
        )
        self.reused.append(checkpoint)
        self._upstream_checkpoint_digest = checkpoint.checkpoint_digest
        self._upstream_receipt_digest = checkpoint.stage_receipt_digest
        return checkpoint

    def inspect(
        self, observations: tuple[PassObservation, ...] | list[PassObservation]
    ) -> tuple[StageCandidateStatus, ...]:
        if not self.enabled or self.store is None:
            return ()
        candidates = self.store.candidates_for(self.compilation_key)
        by_stage: dict[str, list[dict[str, Any]]] = {}
        for item in candidates:
            by_stage.setdefault(str(item.get("stage_ref")), []).append(item)
        reused_digests = {x.checkpoint_digest for x in self.reused}
        statuses: list[StageCandidateStatus] = []
        for obs in observations:
            options = by_stage.get(obs.pass_id, [])
            exact = next(
                (
                    x
                    for x in options
                    if x.get("input_digest") == obs.input_digest
                    and x.get("output_digest") == obs.output_digest
                ),
                None,
            )
            if exact:
                statuses.append(
                    StageCandidateStatus(
                        obs.pass_id,
                        str(exact["checkpoint_digest"]),
                        "reused_current"
                        if str(exact["checkpoint_digest"]) in reused_digests
                        else "current_receipted"
                        if exact.get("stage_receipt_digest")
                        else "current_nonreusable",
                        "admitted_stage_receipt_current"
                        if exact.get("stage_receipt_digest")
                        else str(exact.get("reuse_blocker")),
                        obs.input_digest,
                        obs.output_digest,
                        exact.get("stage_receipt_digest"),
                    )
                )
                continue
            if options:
                newest = sorted(options, key=lambda x: str(x.get("checkpoint_digest")))[
                    -1
                ]
                statuses.append(
                    StageCandidateStatus(
                        obs.pass_id,
                        str(newest["checkpoint_digest"]),
                        "stale_candidate",
                        "stage_input_or_output_digest_changed",
                        obs.input_digest,
                        obs.output_digest,
                        newest.get("stage_receipt_digest"),
                    )
                )
        return tuple(statuses)

    def report(
        self, observations: tuple[PassObservation, ...] | list[PassObservation]
    ) -> dict[str, Any]:
        if not self.enabled:
            return {"enabled": False, "mode": "disabled", "stage_reuse": False}
        statuses = self.inspect(observations)
        frontier_chain = (
            self.store.attempt_chain(self.attempt_identity) if self.store else ()
        )
        receipted = [x for x in frontier_chain if x.get("stage_receipt_digest")]
        reusable = [
            x
            for x in frontier_chain
            if x.get("reusable") and x.get("stage_receipt_digest")
        ]
        frontier = {
            "candidate_stage_count": len(frontier_chain),
            "receipted_stage_count": len(receipted),
            "reusable_stage_count": len(reusable),
            "stage_refs": [str(x.get("stage_ref")) for x in frontier_chain],
            "deepest_observed_stage_ref": str(frontier_chain[-1].get("stage_ref"))
            if frontier_chain
            else None,
            "deepest_observed_checkpoint_digest": str(
                frontier_chain[-1].get("checkpoint_digest")
            )
            if frontier_chain
            else None,
            "deepest_reusable_stage_ref": str(reusable[-1].get("stage_ref"))
            if reusable
            else None,
            "deepest_reusable_checkpoint_digest": str(
                reusable[-1].get("checkpoint_digest")
            )
            if reusable
            else None,
            "deepest_reusable_stage_receipt_digest": str(
                reusable[-1].get("stage_receipt_digest")
            )
            if reusable
            else None,
            "authoritative_reuse_eligible": bool(reusable),
            "reuse_contract_ref": RESUMABLE_STAGE_CONTRACT,
        }
        return {
            "enabled": True,
            "mode": self.mode,
            "attempt_identity": self.attempt_identity,
            "compilation_key": self.compilation_key,
            "store_root": str(self.store.root if self.store else ""),
            "recorded_checkpoint_digests": [x.checkpoint_digest for x in self.recorded],
            "reused_checkpoint_digests": [x.checkpoint_digest for x in self.reused],
            "reused_stage_refs": [x.stage_ref for x in self.reused],
            "candidate_status": [asdict(x) for x in statuses],
            "recovery_frontier": frontier,
            "stage_reuse": bool(self.reused),
            "stage_reuse_count": len(self.reused),
            "stage_reuse_contract": RESUMABLE_STAGE_CONTRACT,
            "stage_receipt_family": STAGE_RECEIPT_TYPE,
            "cache_grants_authority": False,
            "historical_stage_artifacts_immutable": True,
        }
