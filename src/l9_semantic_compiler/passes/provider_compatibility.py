"""Provider compatibility: ``RequiredCapabilities ⊆ ProviderCapabilities``, decided per token.

This is the compiler's single evaluator of the admitted two-tier provider compatibility relation,
``technology_capabilities.yaml#binding_rules.provider_compatibility_tiers``. It reads the
provider-neutral token definitions from ``capability_definitions`` and the vendor-cited facts of a
``class: provider`` binding from ``binding_catalog.yaml``. The rule order, the aggregate rules, the
empty-set result, the mapping onto the resolution algebra and the receipt family all come from
the admitted catalog. A rule, aggregate or outcome this evaluator does not implement is a refusal,
never a guess.

What it does not do:

- It does not decide where a product's required tokens, deployment profile or deployed server
  version come from. No admitted product-side field carries them yet (B02b, BLK-1), so binding
  this result into the ProductManifest or Stage 14 is out of scope here.
- It takes no provider-independence input. Structural independence
  (``provider_bindings_admissible``) is a separate check, and it is never compatibility evidence.
- It never fetches a receipt and never qualifies a provider at runtime by itself. It only reads
  the receipts it is given.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import UnresolvedReference
from .implementation import UNRESOLVED_RESULTS

TIERS_REF = "technology_capabilities.yaml#binding_rules.provider_compatibility_tiers"
ADMITTED = "admitted"
RESOLVED = "resolved"

INCOMPATIBLE = "incompatible"
UNTIL_RESOLVED = "incompatible_until_resolved"
SEMANTIC = "semantically_compatible"
RUNTIME = "runtime_qualified"

# D2-EVAL-09 is the receipt-qualification filter used by D2-EVAL-08; the admitted ``rule_order``
# orders the token rules, so it does not list D2-EVAL-09.
RECEIPT_RULE = "D2-EVAL-09"
EMPTY_RULE = "empty_required_capabilities"
# D2-EVAL-09: "names an in-memory, fake or mock subject".
_NON_LIVE_SUBJECTS = frozenset({"in_memory", "fake", "mock"})


@dataclass(frozen=True)
class CapabilitySemantics:
    """The admitted inputs one evaluation reads; nothing else is consulted."""

    # canonical token -> {"admission": ..., "probe_id": ...}
    definitions: Mapping[str, Mapping[str, Any]]
    aliases: Mapping[str, str]
    rule_order: tuple[str, ...]
    overall: tuple[str, ...]
    # Typed Any: these are read from the catalog and proven to be strings by ``_checked``.
    empty_result: Any
    outcomes: Mapping[str, str]
    receipt_family: Any
    # capability_definitions.runtime_receipt.additional_bound_coordinates
    receipt_coordinates: tuple[str, ...] = ()
    # capability_definitions.deployment_profiles
    deployment_profiles: tuple[str, ...] = ()


def admitted_semantics(
    technology_capabilities: Mapping[str, Any], *, admission: str = ADMITTED
) -> CapabilitySemantics:
    """Read the evaluator's inputs from an admitted ``technology_capabilities`` document.

    ``admission`` is the admission state of the definitions, which is the state of the catalog
    revision they were read from.
    """
    tiers = (technology_capabilities.get("binding_rules") or {}).get(
        "provider_compatibility_tiers"
    )
    block = technology_capabilities.get("capability_definitions")
    if not isinstance(tiers, Mapping) or not isinstance(block, Mapping):
        raise UnresolvedReference(
            f"{TIERS_REF} or capability_definitions is not declared"
        )
    definitions = {
        token: {
            "admission": admission,
            "probe_id": (entry.get("runtime_probe") or {}).get("probe_id"),
        }
        for token, entry in (block.get("tokens") or {}).items()
        if isinstance(entry, Mapping)
    }
    receipt = block.get("runtime_receipt") or {}
    return _checked(
        CapabilitySemantics(
            definitions=definitions,
            aliases=dict(block.get("aliases") or {}),
            rule_order=tuple(tiers.get("rule_order") or ()),
            overall=tuple(tiers.get("overall") or ()),
            empty_result=tiers.get("empty_required_capabilities"),
            outcomes=dict(tiers.get("technology_binding_outcomes") or {}),
            receipt_family=receipt.get("family"),
            receipt_coordinates=tuple(
                receipt.get("additional_bound_coordinates") or ()
            ),
            deployment_profiles=tuple(block.get("deployment_profiles") or ()),
        )
    )


def provider_bindings(binding_catalog: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Every ``class: provider`` binding of an admitted binding catalog, by id."""
    return {
        entry["id"]: dict(entry)
        for entry in binding_catalog.get("bindings") or []
        if isinstance(entry, Mapping) and entry.get("class") == "provider"
    }


def evaluate(
    required_capabilities: Sequence[str],
    *,
    semantics: CapabilitySemantics,
    binding: Mapping[str, Any],
    binding_admission: str,
    deployment_profile: Any,
    server_version: Any,
    receipts: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Decide every required token, then the aggregate.

    ``binding_admission`` is the admission state of the binding's facts; a fact's own
    ``admission`` key overrides it. The result carries the binding id and digest, each token's
    result with the rule that decided it, and the aggregate's outcome in the resolution algebra.
    """
    _checked(semantics)
    binding_digest = digest(dict(binding))
    base = {
        "tiers_ref": TIERS_REF,
        "binding_id": binding.get("id"),
        "binding_digest": binding_digest,
    }
    required = list(required_capabilities)
    if not required:
        return {
            **base,
            "overall": semantics.empty_result,
            "decided_by": EMPTY_RULE,
            "outcome": semantics.outcomes[semantics.empty_result],
            "tokens": {},
            "runtime_evidence": {},
        }
    context = _Context(
        semantics=semantics,
        binding=binding,
        binding_digest=binding_digest,
        binding_admission=binding_admission,
        deployment=deployment_profile,
        server_version=server_version,
        receipts=list(receipts),
    )
    tokens = {token: context.decide(token) for token in required}
    overall = _aggregate(semantics.overall, [t["result"] for t in tokens.values()])
    return {
        **base,
        "overall": overall,
        "decided_by": "overall",
        "outcome": semantics.outcomes[overall],
        "tokens": tokens,
        "runtime_evidence": {
            token: context.runtime_evidence(token, tokens[token]) for token in required
        },
    }


# ---------------------------------------------------------------------------
# The admitted rules
# ---------------------------------------------------------------------------


@dataclass
class _Trace:
    """What D2-EVAL-08 saw for one token; explanation only, never an input to a result."""

    reached: bool = False
    rejected: list[tuple[Mapping[str, Any], str]] = field(default_factory=list)
    qualifying: list[Mapping[str, Any]] = field(default_factory=list)


@dataclass
class _Context:
    semantics: CapabilitySemantics
    binding: Mapping[str, Any]
    binding_digest: str
    binding_admission: str
    deployment: Any
    server_version: Any
    receipts: list[Mapping[str, Any]]
    traces: dict[str, _Trace] = field(default_factory=dict)

    def decide(self, token: str) -> dict[str, Any]:
        canonical = self.semantics.aliases.get(token, token)
        definition = self.semantics.definitions.get(canonical)
        facts = self.binding.get("facts")
        fact = facts.get(canonical) if isinstance(facts, Mapping) else None
        # A fresh trace per decision: a repeated token must not re-append the same receipts.
        trace = self.traces[token] = _Trace()
        for rule in self.semantics.rule_order:
            result = _TOKEN_RULES[rule](self, canonical, definition, fact, trace)
            if result is not None:
                return {
                    "canonical": canonical,
                    "result": result,
                    "rule": rule,
                    "receipts_ignored": len(trace.rejected),
                }
        raise UnresolvedReference(
            f"{TIERS_REF}: no rule in rule_order decided token {token!r}"
        )

    def runtime_evidence(
        self, token: str, decided: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Runtime qualification as separate evidence: the receipt that decided it, or the gap.

        Status ``qualified`` binds the newest qualifying receipt. Status ``gap`` names why the
        token is not runtime-qualified: ``no_receipt``, ``all_receipts_rejected`` (each receipt
        with the coordinate it failed) or ``newest_qualifying_verdict_negative`` (binding that
        receipt). ``not_reached`` means a rule before D2-EVAL-08 decided the token, so no receipt
        was considered. Currentness is checked only through the binding identity and digest; the
        conformance family's subject and fixture-closure coordinates are not carried by this
        receipt shape (B03 evidence, BLK-4), and no time-based expiry is admitted.
        """
        trace = self.traces[token]
        rejected = [
            {"executed_at": r.get("executed_at"), "reason": reason}
            for r, reason in trace.rejected
        ]
        if not trace.reached:
            return {"status": "not_reached", "decided_by": decided["rule"]}
        evidence: dict[str, Any] = {
            "currentness_basis": [
                "provider_binding_id",
                "provider_binding_digest_sha256",
            ],
            "rejected": rejected,
        }
        if decided["result"] == RUNTIME:
            return {
                "status": "qualified",
                "receipt": self.bound(_newest(trace.qualifying)),
                **evidence,
            }
        if trace.qualifying:
            gap = "newest_qualifying_verdict_negative"
            evidence["receipt"] = self.bound(_newest(trace.qualifying))
        elif trace.rejected:
            gap = "all_receipts_rejected"
        else:
            gap = "no_receipt"
        return {"status": "gap", "gap": gap, **evidence}

    def bound(self, receipt: Mapping[str, Any]) -> dict[str, Any]:
        """The receipt's family and every admitted bound coordinate, with the parsed instant."""
        instant = _instant(receipt.get("executed_at"))
        return {
            "family": receipt.get("family"),
            **{c: receipt.get(c) for c in self.semantics.receipt_coordinates},
            "executed_at_instant": instant.isoformat() if instant else None,
        }

    def in_range(self, version: Any) -> bool | None:
        """True inside the binding's server range, False outside, None when unknown."""
        bounds = self.binding.get("server_version_range")
        got = _version(version)
        low = (
            _version(bounds.get("min_inclusive"))
            if isinstance(bounds, Mapping)
            else None
        )
        high = (
            _version(bounds.get("max_exclusive"))
            if isinstance(bounds, Mapping)
            else None
        )
        if got is None or low is None or high is None:
            return None
        return low <= got < high

    def qualifies(
        self, receipt: Mapping[str, Any], canonical: str, probe_id: Any
    ) -> bool:
        """D2-EVAL-09, inverted: True only for a receipt that is not ignored."""
        return self.rejection(receipt, canonical, probe_id) is None

    def rejection(
        self, receipt: Mapping[str, Any], canonical: str, probe_id: Any
    ) -> str | None:
        """D2-EVAL-09: the first coordinate a receipt fails, or None when it qualifies."""
        if receipt.get("family") != self.semantics.receipt_family:
            return "family"
        # Every admitted bound coordinate must be present: a receipt that omits one binds
        # nothing, even when the evaluation's own value is missing too.
        for coordinate in self.semantics.receipt_coordinates:
            if not str(receipt.get(coordinate) or "").strip():
                return f"missing:{coordinate}"
        # The deployment profile a receipt binds must be a known, declared one.
        if self.deployment in (None, "unknown"):
            return "deployment_unknown"
        if receipt.get("deployment_profile") not in self.semantics.deployment_profiles:
            return "deployment_not_declared"
        if not str(receipt.get("executor_identity") or "").strip():
            return "executor_identity"
        if _instant(receipt.get("executed_at")) is None:
            return "executed_at"
        if str(receipt.get("subject_kind", "")).lower() in _NON_LIVE_SUBJECTS:
            return "non_live_subject"
        version = receipt.get("provider_server_version")
        if _version(version) is None or _version(version) != _version(
            self.server_version
        ):
            return "server_version"
        if isinstance(
            self.binding.get("server_version_range"), Mapping
        ) and not self.in_range(version):
            return "server_version_outside_range"
        for coordinate, expected in (
            ("provider_binding_id", self.binding.get("id")),
            ("provider_binding_digest_sha256", self.binding_digest),
            ("token", canonical),
            ("probe_id", probe_id),
            ("deployment_profile", self.deployment),
        ):
            if receipt.get(coordinate) != expected:
                return coordinate
        return None


_Rule = Callable[
    [_Context, str, Mapping[str, Any] | None, Mapping[str, Any] | None, _Trace],
    str | None,
]


def _rule_01(c, canonical, definition, fact, ignored):
    # the token has no admitted definition, directly or through an alias
    if not isinstance(definition, Mapping) or definition.get("admission") != ADMITTED:
        return UNTIL_RESOLVED
    return None


def _rule_02(c, canonical, definition, fact, ignored):
    # the provider binding has no admitted fact for the token, or its status is unknown
    if (
        not isinstance(fact, Mapping)
        or fact.get("admission", c.binding_admission) != ADMITTED
        or fact.get("status") not in ("provided", "not_provided")
    ):
        return UNTIL_RESOLVED
    return None


def _rule_03(c, canonical, definition, fact, ignored):
    # the admitted fact has status not_provided
    if isinstance(fact, Mapping) and fact.get("status") == "not_provided":
        return INCOMPATIBLE
    return None


def _rule_06(c, canonical, definition, fact, ignored):
    # the fact has status provided but no vendor citation
    if (
        isinstance(fact, Mapping)
        and fact.get("status") == "provided"
        and not fact.get("citations")
    ):
        return UNTIL_RESOLVED
    return None


def _rule_10(c, canonical, definition, fact, ignored):
    # the binding declares a server_version_range and the deployed version is unknown or outside it
    if isinstance(c.binding.get("server_version_range"), Mapping) and not c.in_range(
        c.server_version
    ):
        return UNTIL_RESOLVED
    return None


def _requires_deployment(fact) -> list:
    return (
        list(fact.get("requires_deployment") or []) if isinstance(fact, Mapping) else []
    )


def _rule_04(c, canonical, definition, fact, ignored):
    # the fact declares requires_deployment and the deployment profile is unknown
    if _requires_deployment(fact) and c.deployment in (None, "unknown"):
        return UNTIL_RESOLVED
    return None


def _rule_05(c, canonical, definition, fact, ignored):
    # the fact declares requires_deployment and the deployment profile is not listed
    required = _requires_deployment(fact)
    if required and c.deployment not in required:
        return INCOMPATIBLE
    return None


def _rule_08(c, canonical, definition, fact, ignored):
    # the newest receipt, ordered by parsed execution instant, bound to the exact binding id and
    # digest, token, probe, deployment profile and deployed server version passes
    probe_id = definition.get("probe_id") if isinstance(definition, Mapping) else None
    ignored.reached = True
    for receipt in c.receipts:
        if receipt.get("token") != canonical:
            continue
        reason = c.rejection(receipt, canonical, probe_id)
        if reason is None:
            ignored.qualifying.append(receipt)
        else:
            ignored.rejected.append((receipt, reason))
    if ignored.qualifying and _newest(ignored.qualifying).get("verdict") == "pass":
        return RUNTIME
    return None


def _rule_07(c, canonical, definition, fact, ignored):
    # admitted definition and admitted, cited, deployment-satisfied fact, no qualifying receipt
    return SEMANTIC


_TOKEN_RULES: dict[str, _Rule] = {
    "D2-EVAL-01": _rule_01,
    "D2-EVAL-02": _rule_02,
    "D2-EVAL-03": _rule_03,
    "D2-EVAL-04": _rule_04,
    "D2-EVAL-05": _rule_05,
    "D2-EVAL-06": _rule_06,
    "D2-EVAL-07": _rule_07,
    "D2-EVAL-08": _rule_08,
    "D2-EVAL-10": _rule_10,
}

_OVERALL_RULES: dict[str, Callable[[list[str]], str | None]] = {
    "any_token_incompatible_gives_incompatible": lambda r: (
        INCOMPATIBLE if INCOMPATIBLE in r else None
    ),
    "otherwise_any_token_incompatible_until_resolved_gives_incompatible_until_resolved": (
        lambda r: UNTIL_RESOLVED if UNTIL_RESOLVED in r else None
    ),
    "otherwise_every_token_runtime_qualified_gives_runtime_qualified": lambda r: (
        RUNTIME if all(x == RUNTIME for x in r) else None
    ),
    "otherwise_semantically_compatible": lambda r: SEMANTIC,
}


def _aggregate(names: tuple[str, ...], results: list[str]) -> str:
    for name in names:
        decided = _OVERALL_RULES[name](results)
        if decided is not None:
            return decided
    raise UnresolvedReference(f"{TIERS_REF}: the overall rules decided nothing")


def _checked(semantics: CapabilitySemantics) -> CapabilitySemantics:
    """Refuse admitted semantics this evaluator does not implement exactly."""
    unknown = [r for r in semantics.rule_order if r not in _TOKEN_RULES]
    if unknown or set(semantics.rule_order) != set(_TOKEN_RULES):
        raise UnresolvedReference(
            f"{TIERS_REF}: rule_order {list(semantics.rule_order)} is not the implemented "
            f"token rule set {sorted(_TOKEN_RULES)}"
        )
    if semantics.rule_order[-1] != "D2-EVAL-07":
        raise UnresolvedReference(f"{TIERS_REF}: D2-EVAL-07 must close rule_order")
    if list(semantics.overall) != list(_OVERALL_RULES):
        raise UnresolvedReference(
            f"{TIERS_REF}: overall {list(semantics.overall)} is not the implemented aggregate"
        )
    algebra = {RESOLVED, *UNRESOLVED_RESULTS}
    results = {INCOMPATIBLE, UNTIL_RESOLVED, SEMANTIC, RUNTIME}
    if (
        set(semantics.outcomes) != results
        or not set(semantics.outcomes.values()) <= algebra
    ):
        raise UnresolvedReference(
            f"{TIERS_REF}: technology_binding_outcomes {dict(semantics.outcomes)} does not map "
            f"every result into the resolution algebra {sorted(algebra)}"
        )
    if semantics.empty_result not in results:
        raise UnresolvedReference(
            f"{TIERS_REF}: empty_required_capabilities {semantics.empty_result!r} is not a result"
        )
    if "deployment_profile" not in semantics.receipt_coordinates or not (
        semantics.deployment_profiles
    ):
        raise UnresolvedReference(
            "capability_definitions.runtime_receipt.additional_bound_coordinates and "
            "deployment_profiles must declare the deployment a receipt binds"
        )
    if not isinstance(semantics.receipt_family, str) or not semantics.receipt_family:
        raise UnresolvedReference(
            "capability_definitions.runtime_receipt.family is not declared"
        )
    return semantics


def _version(value: Any) -> tuple[int, ...] | None:
    if value is None or value == "unknown":
        return None
    try:
        return tuple(int(part) for part in str(value).split("."))
    except ValueError:
        return None


def _newest(receipts: list[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The newest receipt by parsed execution instant (D2-EVAL-08); only qualifying ones."""

    def instant(receipt: Mapping[str, Any]) -> datetime:
        stamp = _instant(receipt.get("executed_at"))
        if stamp is None:  # rejection() refuses such a receipt before it can qualify
            raise UnresolvedReference(
                "a qualifying receipt has no parseable executed_at"
            )
        return stamp

    return max(receipts, key=instant)


def _instant(value: Any) -> datetime | None:
    """A timezone-aware ISO-8601 instant, or None when missing, unparseable or naive."""
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None
