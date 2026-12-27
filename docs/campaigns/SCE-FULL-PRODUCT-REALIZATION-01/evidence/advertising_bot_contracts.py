"""Scratch behavior contracts and request structures of Advertising-Bot, derived from its own files.

Evidence of SCE-FULL-PRODUCT-REALIZATION-01, never product authority: the product's semantic owner owns
every behavior contract. ``status: authoritative`` below is what the grammar asks of a document that may
generate; here it holds only inside the scratch copy the witness builds.

``advance_effect`` is computed from ``contracts/EffectTransitions.yaml``. The four other contracts state
every refusal the grammar can state and list each other one in ``unresolved``, so none of them generates.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

FOUNDATION = "Quantum-L9/.github"
MAX_INTEGER = 2**53 - 1
OWNER = "l9.advertising-bot"


def urn(name: str) -> str:
    return f"urn:l9:advertising-bot:{name}:1.0"


def var(name: str) -> dict[str, Any]:
    return {"var": name}


def const(value: Any) -> dict[str, Any]:
    return {"const": value}


def op(name: str, *args: Any) -> dict[str, Any]:
    return {"op": name, "args": list(args)}


def every(*args: Any) -> dict[str, Any]:
    return args[0] if len(args) == 1 else op("and", *args)


def either(*args: Any) -> dict[str, Any]:
    return args[0] if len(args) == 1 else op("or", *args)


def symbol(value: str, sort: str) -> dict[str, str]:
    return {"sym": value, "sort": sort}


def _refusal(reason: str) -> dict[str, Any]:
    return {
        "id": reason,
        "class": "refusal",
        "contract": "result",
        "reason_code": reason.upper(),
        "result": {"record": {"outcome": const("refused"), "reason": const(reason)}},
    }


def _guard(require: Any, reason: str) -> dict[str, Any]:
    return {"guard": {"require": require, "otherwise": {"outcome": reason}}}


def _document(surface: str, contract: str, source: str, revision: str, **parts: Any):
    stem = surface.replace("_", "-")
    return {
        "schema": "l9.behavior-contract/v1",
        "contract": {
            "ref": f"l9.advertising-bot.behavior/{stem}@1",
            "owner": OWNER,
            "status": "authoritative",
            "statement": f"Scratch witness of the {surface} decision. Not product authority.",
            "source": {
                "artifact": urn(source),
                "locator": source,
                "revision": revision,
            },
        },
        "operation": {
            "kind": "public_programmatic_surface",
            "ref": surface,
            "request_contract_ref": urn(contract),
            "result_contract_ref": urn(contract),
        },
        "ports": [],
        "invalid_input": "request_malformed",
        "effects": [],
        "idempotency": {"mode": "none"},
        "unresolved": [],
        **parts,
    }


def _input(name: str, path: str, sort: str) -> dict[str, Any]:
    where = path.split(".")
    flags = {"optional": False, "nullable": False}
    return {"name": name, "from": "request", "path": where, "sort": sort, **flags}


def _bounded(name: str, least: int) -> dict[str, Any]:
    held = var(f"input.{name}")
    return op("and", op("ge", held, const(least)), op("le", held, const(MAX_INTEGER)))


def advance_effect(files: Mapping[str, Any], revision: str) -> dict[str, Any]:
    """The transition table as a program: one refusal for a pair it does not list, one move for each it does."""
    fields = files["AdvanceEffectRequest"]["fields"]
    steps = files["AdvanceEffectResult"]["fields"]["next_step"]["values"]
    rows = files["EffectTransitions"]["transitions"]
    sorts = {"state": "effect_state", "event": "effect_event", "next": "effect_step"}

    def among(chosen: list[Mapping[str, str]]) -> dict[str, Any]:
        return either(
            *(
                every(
                    *(
                        op("eq", var(f"input.{k}"), symbol(row[k], sorts[k]))
                        for k in ("state", "event")
                    )
                )
                for row in chosen
            )
        )

    def choose(column: str, value: Any) -> dict[str, Any]:
        """The value of *column* for the matched row; the commonest value is the last branch."""
        groups: dict[str, list[Mapping[str, str]]] = {}
        for row in rows:
            groups.setdefault(row[column], []).append(row)
        *rare, (common, _) = sorted(groups.items(), key=lambda g: (len(g[1]), g[0]))
        found = value(common)
        for name, chosen in reversed(rare):
            found = op("ite", among(chosen), value(name), found)
        return found

    held = {
        "keep": var("input.reserved_minor"),
        "release": const(0),
        "restore": var("input.authorized_minor"),
        "bill": var("input.billed_minor"),
    }
    assert set(held) == set(files["EffectTransitions"]["reservations"])
    kinds = {"integer": "int", "string": "string"}
    numbers = {n: f["minimum"] for n, f in fields.items() if f["type"] == "integer"}
    return _document(
        "advance_effect",
        "AdvanceEffectRequest",
        "EffectTransitions",
        revision,
        enums=[
            {"id": "effect_state", "values": fields["state"]["values"]},
            {"id": "effect_event", "values": fields["event"]["values"]},
            {"id": "effect_step", "values": steps},
        ],
        inputs=[
            _input(name, name, sorts.get(name) or kinds[field["type"]])
            for name, field in fields.items()
        ],
        steps=[
            _guard(
                every(*(_bounded(n, least) for n, least in numbers.items())),
                "request_malformed",
            ),
            _guard(among(rows), "event_not_legal_in_state"),
            {
                "derive": {
                    "name": "next_state",
                    "sort": "effect_state",
                    "value": choose("to", lambda v: symbol(v, "effect_state")),
                }
            },
            {
                "derive": {
                    "name": "next_step",
                    "sort": "effect_step",
                    "value": choose("next_step", lambda v: symbol(v, "effect_step")),
                }
            },
            {
                "derive": {
                    "name": "reserved",
                    "sort": "int",
                    "value": choose("reservation", held.__getitem__),
                }
            },
        ],
        finish={"outcome": "advanced"},
        outcomes=[
            {
                "id": "advanced",
                "class": "success",
                "contract": "result",
                "result": {
                    "record": {
                        "outcome": const("advanced"),
                        "state": var("next_state"),
                        "next_step": var("next_step"),
                        "reserved_minor": var("reserved"),
                    }
                },
            },
            _refusal("request_malformed"),
            _refusal("event_not_legal_in_state"),
        ],
    )


# What the grammar leaves out (behavior_contract.schema.yaml#outside_fragment), by a short name.
LIMITS = {
    "membership": "membership of a value in a supplied list",
    "over_a_list": "a condition over every item of a list, or a list matched with another",
    "lookup": "the item of a list that has a given key",
    "time_order": "the order of two moments given as text",
    "day_product": "the days between two moments, times an amount",
    "map": "one result item for each item of a list, with a digest in each",
}


def _unresolved(reason: str, clause: str, *limits: str) -> dict[str, str]:
    needs = "; ".join(LIMITS[limit] for limit in limits)
    return {
        "obligation": f"{reason}: {clause}",
        "reason": f"outside_fragment [{', '.join(limits)}]: {needs}",
        "owner": FOUNDATION,
    }


def _partial(surface, contract, revision, inputs, guards, finish, missing, enums=()):
    """A contract with every guard that can be stated. *missing* keeps it from generating."""
    reasons = [reason for _, reason in guards]
    outcomes = [finish, *(_refusal(r) for r in dict.fromkeys(reasons))]
    if "request_malformed" not in reasons:
        outcomes.append(_refusal("request_malformed"))
    steps: list[dict[str, Any]] = []
    for require, reason in guards:
        steps += require if isinstance(require, list) else [_guard(require, reason)]
    return _document(
        surface,
        contract,
        contract,
        revision,
        enums=list(enums),
        inputs=[_input(*entry) for entry in inputs],
        steps=steps,
        finish={"outcome": finish["id"]},
        outcomes=outcomes,
        unresolved=[_unresolved(*entry) for entry in missing],
    )


def _success(name: str, **members: Any) -> dict[str, Any]:
    record = {"outcome": const(name), **members}
    return {
        "id": name,
        "class": "success",
        "contract": "result",
        "result": {"record": record},
    }


def _same(left: str, right: str) -> dict[str, Any]:
    return op("eq", var(f"input.{left}"), var(f"input.{right}"))


_DRAFT_HASH = {
    "derive": {
        "name": "draft_hash",
        "sort": "digest",
        "value": {
            "op": "digest",
            "canonicalization": "rfc8785",
            "encoding": "prefixed",
            "of": {
                "record": {
                    "tenant_ref": var("input.tenant"),
                    "plan": var("input.plan"),
                    "landing_release_ref": var("input.release"),
                }
            },
        },
        "undigestible": {"outcome": "request_malformed"},
    }
}
_VERIFICATION = {"id": "verification", "values": ["pass", "fail", "not_run"]}
_LANDING = (
    ("page_tenant", "landing.tenant_ref", "string"),
    ("page_url", "landing.url", "string"),
    ("release", "landing.release_ref", "string"),
    ("verification", "landing.verification", "verification"),
    ("plan_url", "plan.landing_url", "string"),
    ("plan", "plan", "opaque"),
)
_PAGE = every(
    op("eq", var("input.verification"), symbol("pass", "verification")),
    _same("page_url", "plan_url"),
)


def draft_campaign(files: Mapping[str, Any], revision: str) -> dict[str, Any]:
    return _partial(
        "draft_campaign",
        "DraftCampaignRequest",
        revision,
        (("tenant", "tenant_ref", "string"), *_LANDING),
        [
            (_same("page_tenant", "tenant"), "tenant_mismatch"),
            (_PAGE, "landing_not_verified"),
            ([_DRAFT_HASH], "request_malformed"),
        ],
        _success("drafted", draft_hash=var("draft_hash")),
        [
            ("tenant_mismatch", "every creative and organic signal", "over_a_list"),
            ("plan_already_started", "starts_at before requested_at", "time_order"),
            ("landing_not_verified", "the proof is current", "time_order"),
            ("creative_not_cleared", "each creative of the plan", "over_a_list"),
            ("evidence_expired", "every signal", "over_a_list", "time_order"),
        ],
        [_VERIFICATION],
    )


def authorize_launch(files: Mapping[str, Any], revision: str) -> dict[str, Any]:
    texts = {
        "operation": "operation_id",
        "tenant": "tenant_ref",
        "zone": "account_timezone",
        **{f"plan_{k}": f"plan.{k}" for k in ("platform", "account_ref", "currency")},
        **{f"grant_{k}": f"grant.{k}" for k in ("platform", "account_ref", "currency")},
        **{f"grant_{k}": f"grant.{k}" for k in ("grant_id", "tenant_ref", "timezone")},
        "approved_operation": "approval.operation_id",
        "approved_grant": "approval.grant_id",
        "approval_tenant": "approval.tenant_ref",
    }
    numbers = {
        "reserve": "reserve_minor",
        "reserve_day": "reserve_day_minor",
        "committed": "committed_total_minor",
        "committed_day": "committed_day_minor",
        "cap": "grant.total_cap_minor",
        "cap_day": "grant.daily_cap_minor",
        "revision": "grant.revision",
        "approved_revision": "approval.grant_revision",
        "approved_reserve": "approval.reserve_minor",
        "approved_day": "approval.reserve_day_minor",
        "budget": "plan.budget_minor",
    }
    flags = {
        "stopped": "stop_active",
        "grant_revoked": "grant.revoked",
        "approval_revoked": "approval.revoked",
    }
    modes = files["AuthorizeLaunchRequest"]["fields"]["mode"]["values"]

    def within(committed: str, reserve: str, cap: str) -> dict[str, Any]:
        total = op("add", var(f"input.{committed}"), var(f"input.{reserve}"))
        return op("le", total, var(f"input.{cap}"))

    return _partial(
        "authorize_launch",
        "AuthorizeLaunchRequest",
        revision,
        (
            *((n, p, "string") for n, p in texts.items()),
            *((n, p, "int") for n, p in numbers.items()),
            *((n, p, "bool") for n, p in flags.items()),
            ("mode", "mode", "mode"),
            ("approver_kind", "approval.approver_kind", "approver"),
            ("decision", "approval.decision", "decision"),
            ("approved_hash", "approval.draft_hash", "digest"),
            *_LANDING,
        ),
        [
            (op("not", var("input.stopped")), "stop_active"),
            (
                op("eq", var("input.mode"), symbol("approval_gated_live", "mode")),
                "mode_not_live",
            ),
            (
                every(
                    _same("grant_tenant_ref", "tenant"),
                    _same("approval_tenant", "tenant"),
                    _same("page_tenant", "tenant"),
                ),
                "tenant_mismatch",
            ),
            (
                every(
                    _same("plan_platform", "grant_platform"),
                    _same("plan_account_ref", "grant_account_ref"),
                    _same("plan_currency", "grant_currency"),
                    _same("zone", "grant_timezone"),
                ),
                "grant_for_another_account",
            ),
            (op("not", var("input.grant_revoked")), "grant_not_current"),
            (_PAGE, "landing_not_verified"),
            (
                op("eq", var("input.approver_kind"), symbol("person", "approver")),
                "approver_not_allowed",
            ),
            ([_DRAFT_HASH], "request_malformed"),
            (
                every(
                    _same("approved_operation", "operation"),
                    op("eq", var("input.approved_hash"), var("draft_hash")),
                    _same("approved_grant", "grant_grant_id"),
                    _same("approved_revision", "revision"),
                    _same("approved_reserve", "reserve"),
                    _same("approved_day", "reserve_day"),
                ),
                "approval_different",
            ),
            (
                every(
                    op("eq", var("input.decision"), symbol("approved", "decision")),
                    op("not", var("input.approval_revoked")),
                ),
                "approval_not_current",
            ),
            (
                every(
                    op("ge", var("input.reserve_day"), var("input.budget")),
                    op("ge", var("input.reserve"), var("input.budget")),
                ),
                "reservation_too_small",
            ),
            (
                every(
                    within("committed", "reserve", "cap"),
                    within("committed_day", "reserve_day", "cap_day"),
                ),
                "cap_exceeded",
            ),
        ],
        _success(
            "authorized",
            operation_id=var("input.operation"),
            draft_hash=var("draft_hash"),
            grant_revision=var("input.revision"),
            reserve_minor=var("input.reserve"),
            reserve_day_minor=var("input.reserve_day"),
        ),
        [
            ("tenant_mismatch", "every creative clearance", "over_a_list"),
            ("plan_already_started", "starts_at before requested_at", "time_order"),
            ("grant_not_current", "valid_from and valid_until", "time_order"),
            ("runs_past_grant", "ends_at after valid_until", "time_order"),
            ("landing_not_verified", "the proof is current", "time_order"),
            ("creative_not_cleared", "each creative of the plan", "over_a_list"),
            ("approver_not_allowed", "approver_ref in approver_refs", "membership"),
            ("approval_not_current", "decided_at and expires_at", "time_order"),
            ("reservation_too_small", "a daily budget for each day", "day_product"),
        ],
        [
            {"id": "mode", "values": modes},
            {"id": "approver", "values": ["person", "agent"]},
            {"id": "decision", "values": ["approved", "rejected"]},
            _VERIFICATION,
        ],
    )


def change_settings(files: Mapping[str, Any], revision: str) -> dict[str, Any]:
    modes = files["TenantSettings"]["fields"]["mode"]["values"]
    grant = files["SpendGrant"]["fields"]
    renamed = {
        "grant_id": "spending_period_ref",
        "issuer_ref": "changed_by",
        "revoked": "spending_stopped",
    }
    sorts = {"string": "string", "integer": "int", "boolean": "bool", "array": "opaque"}
    copied = [
        (f"to_{name}", f"settings.{renamed.get(name, name)}", sorts[field["type"]])
        for name, field in grant.items()
    ]

    def rank(name: str) -> dict[str, Any]:
        found = const(len(modes) - 1)
        for index, mode in reversed(list(enumerate(modes[:-1]))):
            same = op("eq", var(f"input.{name}"), symbol(mode, "mode"))
            found = op("ite", same, const(index), found)
        return found

    return _partial(
        "change_settings",
        "ChangeSettingsRequest",
        revision,
        (
            ("tenant", "tenant_ref", "string"),
            ("current_revision", "current_revision", "int"),
            ("kind", "settings.changed_by_kind", "changer"),
            ("mode", "settings.mode", "mode"),
            ("highest", "service.highest_mode", "mode"),
            *copied,
        ),
        [
            (_same("to_tenant_ref", "tenant"), "tenant_mismatch"),
            (
                op("eq", var("input.kind"), symbol("person", "changer")),
                "changed_by_not_allowed",
            ),
            (
                op(
                    "eq",
                    var("input.to_revision"),
                    op("add", var("input.current_revision"), const(1)),
                ),
                "revision_not_next",
            ),
            (
                either(
                    var("input.to_revoked"), op("le", rank("mode"), rank("highest"))
                ),
                "mode_not_allowed",
            ),
        ],
        _success(
            "accepted",
            grant={"record": {name: var(f"input.to_{name}") for name in grant}},
        ),
        [
            ("changed_by_not_allowed", "changed_by in operator_refs", "membership"),
            ("above_service_ceiling", "the ceiling of the currency", "lookup"),
        ],
        [
            {"id": "mode", "values": modes},
            {"id": "changer", "values": ["person", "agent"]},
        ],
    )


def derive_signals(files: Mapping[str, Any], revision: str) -> dict[str, Any]:
    return _partial(
        "derive_signals",
        "DeriveSignalsRequest",
        revision,
        (("minimum", "minimum_clicks", "int"),),
        [(_bounded("minimum", 1), "request_malformed")],
        _success("derived"),
        [
            ("tenant_mismatch", "every observation", "over_a_list"),
            ("conversions_not_verified", "every observation", "over_a_list"),
            ("below_minimum_sample", "every observation", "over_a_list"),
            ("derived", "one signal for each observation", "map"),
        ],
    )


CONTRACTS = {
    "change_settings": change_settings,
    "draft_campaign": draft_campaign,
    "authorize_launch": authorize_launch,
    "advance_effect": advance_effect,
    "derive_signals": derive_signals,
}


# ── the request contracts as structural requirements ─────────────────────────

# ``^\\S+$`` names no engine, and ECMA-262 and Python disagree on white space. The class below is refused by
# both: a proposal to the product's owner, used only where ``proposed`` is set.
_NO_WHITE_SPACE = (
    r"^[^ \t\n\r\f\v\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"
    r"\ufeff]+$"
)
_UTC_SECOND = "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"
# Stated in the ``rule`` text of these contracts and by no field.
_CROSS_FIELD = {
    "EffectPlan": "It starts before it ends.",
    "TenantSettings": "It starts before it ends.",
    "AuthorizeLaunchRequest": "reserve_day_minor is not above reserve_minor.",
    "PaidObservation": "Its window starts before it ends and has ended when the request is made.",
    "DeriveSignalsRequest": "It expires after it is made.",
}


def request_structure(
    name: str, files: Mapping[str, Any], digests: Mapping[str, str], *, proposed: bool
) -> dict[str, Any]:
    """*name* and every contract it holds as one document; what the grammar cannot say is unresolved."""
    revision, definitions = files["_revision"], {}
    used: list[str] = []
    unresolved: dict[str, dict[str, str]] = {}

    def missing(at: str, reason: str, statement: str) -> None:
        entry = {"id": at, "reason": reason, "statement": statement, "locator": at}
        unresolved.setdefault(at, entry)

    def held(ref: str) -> dict[str, str]:
        contract = ref.split(":")[3]
        assert ref == urn(contract)
        key = "".join(f"_{c.lower()}" if c.isupper() else c for c in contract)[1:]
        if contract not in used:
            used.append(contract)
            definitions[key] = {}
            definitions[key] = body(contract)
        return {"definition": key}

    def shape(field: Mapping[str, Any], at: str) -> dict[str, Any]:
        if "contract" in field and field.get("type", "object") == "object":
            return held(field["contract"])
        if field["type"] == "array":
            if "unique_by" in field:
                missing(
                    at, "outside_grammar", f"no two items share {field['unique_by']}"
                )
            items = shape(field["items"], at)
            return {"type": "array", "min_items": field["min_items"], "items": items}
        if field["type"] == "integer":
            limits = {"minimum": field["minimum"], "maximum": MAX_INTEGER}
            return {"type": "integer", **limits}
        if field["type"] == "boolean":
            return {"type": "boolean"}
        if "values" in field:
            return {"enum": list(field["values"])}
        if field["format"] == "sha256":
            return {"type": "semantic_digest"}
        if field["format"] == "utc_second":
            text = {"type": "string"}
            real = {**text, "format": "rfc3339_date_time_no_leap_second"}
            return {"all_of": [{**text, "pattern": _UTC_SECOND}, real]}
        assert field["format"] == "reference"
        if not proposed:
            missing(
                "ValueRules.reference",
                "pattern_outside_dialect",
                "^\\S+$: the engines disagree on which characters are white space",
            )
            return {"type": "reference"}
        return {"type": "string", "pattern": _NO_WHITE_SPACE}

    def body(contract: str) -> dict[str, Any]:
        fields = files[contract]["fields"]
        if contract in _CROSS_FIELD:
            missing(contract, "cross_field_relation", _CROSS_FIELD[contract])
        return {
            "type": "object",
            "properties": {k: shape(f, f"{contract}.{k}") for k, f in fields.items()},
            "required": [k for k, f in fields.items() if f["required"]],
            "additional_properties": False,
        }

    root = body(name)

    def source(contract: str) -> dict[str, str]:
        return {
            "artifact": f"contracts/{contract}.yaml",
            "locator": urn(contract),
            "revision": revision,
            "digest": digests[contract],
        }

    supporting = [source(c) for c in ("ValueRules", *used)]
    return {
        "schema": "l9.structural-requirements-ir/v1",
        "contract": {
            "ref": urn(name),
            "owner": OWNER,
            "source": source(name),
            "supporting": supporting,
        },
        "root": root,
        "definitions": definitions,
        "unresolved": [unresolved[k] for k in sorted(unresolved)],
        "provenance": {
            "ir_transition": {
                "from": "l9.contract-ir/v1",
                "to": "l9.structural-requirements-ir/v1",
            },
            "operations": ["derivation"],
            "authoring": "candidate_formalization",
        },
    }
