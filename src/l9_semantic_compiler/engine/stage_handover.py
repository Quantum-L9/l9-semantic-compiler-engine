"""One stage of a product build, given by an earlier command to a later one (docs/adr/0043).

The store, its receipts and the rule of what must be equal are those of :mod:`.stages`. What this adds is
the caller that must not fall back: a projection compile that finds no checkpoint makes the stage again,
while a command that was *given* a predecessor refuses, and says what differs.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import digest, normalize
from .errors import InternalFailure, RevisionMismatch, UnsatisfiedPrecondition
from .models import Coordinate, PassObservation
from .solver_profile import PASS, StageVerdict
from .source_identity import compiler_source_digest
from .stages import StageCheckpointSession, StageCheckpointStore

_SEPARATOR = ":"


@dataclass(frozen=True)
class StageHandover:
    """The exact coordinates of one stage output: the same on the side that records and the side that reuses.

    *inputs* are digests by group and name. The groups are only for the reason of a refusal; every entry
    has to be equal.
    """

    store: Path
    stage_ref: str
    operation: str
    subject_ref: str
    subject_digest: str
    profile: Mapping[str, Any]
    authority_revision: str
    compiler_version: str
    inputs: Mapping[str, Mapping[str, str]]

    def _coordinates(self) -> dict[str, str]:
        return {
            f"{group}{_SEPARATOR}{name}": value
            for group, entries in sorted(self.inputs.items())
            for name, value in sorted(entries.items())
        }

    def _session(self, mode: str) -> StageCheckpointSession:
        coordinates = self._coordinates()
        session = StageCheckpointSession(
            profile={"enabled": True, "mode": mode, "store_root": str(self.store)},
            semantic_spec_ref=self.subject_ref,
            semantic_spec_revision=self.subject_digest,
            semantic_spec_digest=self.subject_digest,
            compilation_profile=dict(self.profile),
            outputs=[{"stage": self.stage_ref}],
            equivalence_mode="exact_bytes",
            target_observation_profile=None,
            authority_revision=self.authority_revision,
            compiler_version=self.compiler_version,
            reusable_stages=(self.stage_ref,),
        )
        session.bind_source_coordinates(
            tuple(Coordinate(ref, value) for ref, value in coordinates.items()),
            digest(coordinates),
        )
        return session

    def record(self, payload: Any, *, receipt_digest: str) -> str:
        """Record *payload*, whose own compilation receipt has *receipt_digest*; the checkpoint's digest."""
        try:
            checkpoint = self._session("record_only").record(
                PassObservation(
                    self.stage_ref,
                    self.operation,
                    digest(self._coordinates()),
                    digest(normalize(payload)),
                ),
                payload,
                operation=self.operation,
                verdict=StageVerdict(
                    stage_id=self.stage_ref,
                    result=PASS,
                    validator_or_solver_ref=None,
                    validator_or_solver_version=None,
                    validation_profile_or_ruleset_digest=None,
                    applicable_constraint_refs=(),
                    evidence={
                        "basis": "compilation_receipt",
                        "receipt_digest": receipt_digest,
                    },
                ),
            )
        except InternalFailure as exc:
            raise self._damaged(exc) from exc
        except OSError as exc:
            raise self._unusable(exc) from exc
        if checkpoint is None:
            raise InternalFailure("the stage session recorded nothing")
        return checkpoint.checkpoint_digest

    def reuse(self) -> tuple[Any, str]:
        """The recorded output made from exactly these coordinates and its checkpoint digest, or a refusal."""
        try:
            checkpoint = self._session("reuse").try_reuse(
                stage_ref=self.stage_ref,
                operation=self.operation,
                input_payload=self._coordinates(),
            )
            if checkpoint is None:
                raise self._refusal()
        except (
            InternalFailure,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
        ) as exc:
            # The store refuses text it cannot read. The rest is a record without the fields one has.
            raise self._damaged(exc) from exc
        except OSError as exc:
            raise self._unusable(exc) from exc
        return checkpoint.output_payload, checkpoint.checkpoint_digest

    def _damaged(self, exc: Exception) -> RevisionMismatch:
        """A file of the store is not what was written there. The store never replaces one, so a person has to."""
        path = getattr(exc, "diagnostics", {}).get("path")
        return RevisionMismatch(
            "the stage store holds a damaged file",
            diagnostics={
                "problem": "predecessor_damaged",
                "stage_store": str(self.store),
                "detail": str(exc),
                **({"damaged": path} if path else {}),
                "remedy": (
                    f"remove {path or 'the stage store'} and run "
                    f"{self.stage_ref.removeprefix('product.')} with --stage-store again"
                ),
            },
        )

    def _unusable(self, exc: OSError) -> UnsatisfiedPrecondition:
        return UnsatisfiedPrecondition(
            "the stage store cannot be read or written",
            diagnostics={
                "problem": "stage_store_unusable",
                "stage_store": str(self.store),
                "detail": str(exc),
            },
        )

    def _refusal(self) -> UnsatisfiedPrecondition:
        """Why no checkpoint of the store fits, told of the one that comes closest."""
        recorded = [
            item
            for item in StageCheckpointStore(self.store).load_all()
            if item.get("stage_ref") == self.stage_ref
        ]
        subjects = {str(i["exact_subject_coordinates"]["ref"]) for i in recorded}
        told: dict[str, Any] = {
            "stage": self.stage_ref,
            "stage_store": str(self.store),
            "product_ref": self.subject_ref,
        }
        if not recorded:
            return UnsatisfiedPrecondition(
                "the stage store holds no output of the stage before this one",
                diagnostics={**told, "problem": "predecessor_absent"},
            )
        if self.subject_ref not in subjects:
            return UnsatisfiedPrecondition(
                "the stage store holds only the output of another product",
                diagnostics={
                    **told,
                    "problem": "predecessor_of_another_product",
                    "recorded_products": sorted(subjects),
                },
            )
        differences = min(
            (
                self._differences(item)
                for item in recorded
                if item["exact_subject_coordinates"]["ref"] == self.subject_ref
            ),
            key=lambda found: (len(found), digest(found)),
        )
        return UnsatisfiedPrecondition(
            "the recorded output of the stage before this one was not made from these inputs",
            diagnostics={
                **told,
                "problem": "predecessor_stale",
                "differs_in": differences,
            },
        )

    def _differences(self, item: Mapping[str, Any]) -> dict[str, Any]:
        found: dict[str, Any] = {
            name: {"recorded": item.get(name), "expected": expected}
            for name, expected in (
                ("authority_revision", self.authority_revision),
                ("compiler_version", self.compiler_version),
                ("compiler_source", compiler_source_digest()),
            )
            if item.get(name) != expected
        }
        recorded = {c["ref"]: c["digest"] for c in item["source_coordinates"]}
        wanted = self._coordinates()
        for ref in sorted(recorded.keys() | wanted.keys()):
            if recorded.get(ref) != wanted.get(ref):
                group, _, name = ref.partition(_SEPARATOR)
                found.setdefault(group, []).append(name)
        return found


__all__ = ["StageHandover"]
