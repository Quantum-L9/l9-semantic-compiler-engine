"""The obligations of the bound conformance profiles, as fixture-IR law entries.

A profile is owned by l9-conformance. The product's lock materializes its exact bytes and binds them
by digest (ADR-0008). Its ``obligations`` name law (``law_ref``), state it (``statement``) and assign
how it is verified (``verification_class``). The conformance IR derives exactly one obligation per
``law_index`` entry (``conformance_ir.schema.yaml#obligation_derivation``), so an obligation reaches
that IR only as a ``law_index`` entry. This module copies those three fields verbatim and names the
profile, at its bound revision and digest, as the source. Nothing here knows a profile, a law or a
class by name.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..engine.errors import SemanticCompilerError
from ..engine.loader import load_document
from .fixture_lowering import Refusal

# ``law_index[].law_kind`` is closed (product_invariant, admitted_contract, admitted_invariant) and
# neither the profile schema nor the Foundation maps a profile obligation to one. Only a ref that
# names a versioned canonical artifact (``<artifact id>@<version>``, with or without ``#<selector>``)
# is read as an admitted contract. Any other ref has no determined kind: it is usable only when the
# product's own verified law index states it (:func:`.fixture_lowering.lower_fixture_ir`).
PROFILE_LAW_KIND = "admitted_contract"
_ARTIFACT_REF = re.compile(r"[^\s@#]+@[0-9]+(?:#\S+)?")
_FIELDS = ("law_ref", "statement", "verification_class")
_VERIFICATION_CLASSES = (
    "fixture_replay",
    "static_inspection",
    "external_runtime_evidence",
)


def profile_laws(
    lock_entries: Sequence[Mapping[str, Any]],
    lock_root: Path,
    profile_refs: Sequence[str],
) -> tuple[list[dict[str, Any]], list[Refusal]]:
    """One law entry per obligation of each bound profile, in *profile_refs* then profile order.

    *lock_entries* are the lock's ``conformance_profiles`` bindings. The bytes are verified against
    the bound digest again here. A profile without ``obligations`` contributes nothing. A malformed
    obligation, or one law assigned two verification classes, is a refusal.
    """
    by_ref = {e.get("semantic_ref"): e for e in lock_entries if isinstance(e, Mapping)}
    laws: dict[str, dict[str, Any]] = {}
    refusals: list[Refusal] = []
    for ref in profile_refs:
        where = f"conformance.profile_refs({ref})"
        entry = by_ref.get(ref)
        if entry is None:
            refusals.append(
                Refusal(
                    "conformance_profile_not_bound",
                    where,
                    "the authority lock binds no profile bytes for this ref, so the "
                    "obligations it carries cannot be read",
                )
            )
            continue
        try:
            loaded = load_document(lock_root / str(entry.get("path")))
        except (OSError, SemanticCompilerError) as exc:
            refusals.append(Refusal("conformance_profile_unreadable", where, str(exc)))
            continue
        document = loaded.document
        if loaded.digest != entry.get("digest") or not isinstance(document, Mapping):
            refusals.append(
                Refusal(
                    "conformance_profile_digest_mismatch",
                    where,
                    f"bound {entry.get('digest')}, observed {loaded.digest}",
                )
            )
            continue
        obligations = document.get("obligations")
        if obligations is None:
            continue
        if not isinstance(obligations, list):
            refusals.append(
                Refusal(
                    "profile_obligation_malformed", where, "obligations is not a list"
                )
            )
            continue
        for position, obligation in enumerate(obligations):
            at = f"{where}.obligations[{position}]"
            values = (
                {k: obligation.get(k) for k in _FIELDS}
                if isinstance(obligation, Mapping)
                else {}
            )
            if (
                not values
                or not all(isinstance(v, str) and v.strip() for v in values.values())
                or values["verification_class"] not in _VERIFICATION_CLASSES
            ):
                refusals.append(
                    Refusal(
                        "profile_obligation_malformed",
                        at,
                        f"an obligation states {', '.join(_FIELDS)}",
                    )
                )
                continue
            known = laws.get(str(values["law_ref"]))
            if known is not None:
                if known["verification_class"] != values["verification_class"]:
                    refusals.append(
                        Refusal(
                            "profile_obligation_class_differs",
                            at,
                            f"{values['law_ref']} is verified by "
                            f"{known['verification_class']} and by {values['verification_class']}",
                        )
                    )
                continue
            law_ref = str(values["law_ref"])
            laws[law_ref] = {
                "law_ref": law_ref,
                "law_kind": PROFILE_LAW_KIND
                if _ARTIFACT_REF.fullmatch(law_ref)
                else None,
                "statement": values["statement"],
                "verification_class": values["verification_class"],
                "source": {
                    "artifact": ref,
                    "revision": entry["owner_revision"],
                    "digest": loaded.digest,
                },
            }
    return list(laws.values()), refusals


__all__ = ["PROFILE_LAW_KIND", "profile_laws"]
