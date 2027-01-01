"""W2-RG06: RepositorySpec ``/projection_compilation``, consumed generically and fail closed.

The declared calculus ``l9.repository-projection/v1`` is not admitted at ``Quantum-L9/.github``
(absent at 95015fcb and at main aa10386), and neither are the output modes, the compiler-owned
region semantics or the target bindings it names. So nothing here is claimed admitted:

* without the named pending-admission gate, every declared output and target binding is
  ``unresolved`` with reason ``projection_calculus_not_admitted``;
* under the gate the plan is labelled ``candidate_pending_admission``. A ``fully_compiled`` output
  whose target the caller actually compiled is ``candidate``. An
  ``authored_shell_with_compiled_regions`` output is consumed region by region, but no region
  has admitted content, so each region and the output stay ``unresolved``. Any other mode is
  ``unresolved``. A target binding that is compiler-local is ``candidate_local``; any other is
  ``unresolved``.

:func:`apply_authored_shell` compiles only named compiler-owned regions into an authored shell and
preserves every other byte, through the existing ``engine/owned_regions`` markers. Nothing here
invents region content, a mode, a binding or a contract-local mapping (D22W).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from importlib import resources
from typing import Any

import yaml

from ..engine.errors import InvalidRequest, InvalidSpec
from ..engine.owned_regions import upsert_marker

REPOSITORY_PROJECTION_CALCULUS = "l9.repository-projection/v1"
REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/repository-projection-pending-foundation-admission@1"
)
PLAN_SCHEMA = "l9.semantic-compiler.repository-projection-plan/v1"
# The ``status`` that claims a declared projection; it is a contradiction beside no output.
DECLARED = "declared"
# ``diagnostics.reason`` of that contradiction; other malformed outputs share its ``field``.
DECLARED_WITHOUT_OUTPUT = "declared_without_output"
FULLY_COMPILED = "fully_compiled"
AUTHORED_SHELL = "authored_shell_with_compiled_regions"
CALCULUS_NOT_ADMITTED = "projection_calculus_not_admitted"
CALCULUS_UNSUPPORTED = "projection_calculus_unsupported"
MODE_NOT_ADMITTED = "projection_mode_not_admitted"
TARGET_NOT_COMPILED = "projection_target_not_compiled"
REGION_MEANING_NOT_ADMITTED = "projection_region_meaning_not_admitted"
UNOWNED_POLICY_NOT_ADMITTED = "projection_unowned_content_policy_not_admitted"
TARGET_BINDING_NOT_DECLARED = "target_binding_not_declared"
AUTHORED_SHELL_ABSENT = "authored_shell_absent"


def repository_projection_gate(value: Any) -> str:
    """The gate value, or a refusal before any input is read."""
    if value != REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for repository projection",
            diagnostics={
                "field": "--pending-admission-gate",
                "value": value,
                "gate": REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE,
            },
        )
    return value


def compiler_local_bindings() -> frozenset[str]:
    """The compiler-local binding ids (``resources/bindings.yaml``); none is admitted."""
    text = (
        resources.files("l9_semantic_compiler.resources")
        .joinpath("bindings.yaml")
        .read_text(encoding="utf-8")
    )
    document = yaml.safe_load(text) or {}
    return frozenset(
        str(entry["id"])
        for entry in document.get("bindings") or []
        if isinstance(entry, Mapping) and isinstance(entry.get("id"), str)
    )


def _malformed(message: str, field: str, **facts: str) -> InvalidSpec:
    return InvalidSpec(
        f"RepositorySpec projection_compilation {message}",
        diagnostics={"field": f"projection_compilation{field}", **facts},
    )


def declared_without_output(plan: Mapping[str, Any]) -> bool:
    """Whether *plan* is the refusal of a projection that is declared and names no output."""
    diagnostics = plan.get("diagnostics")
    return (
        plan.get("status") == "refused"
        and isinstance(diagnostics, Mapping)
        and diagnostics.get("reason") == DECLARED_WITHOUT_OUTPUT
    )


def _outputs(block: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    outputs = block.get("outputs")
    if not isinstance(outputs, list):
        raise _malformed("outputs is not a list", ".outputs")
    ids: set[str] = set()
    targets: set[str] = set()
    for position, output in enumerate(outputs):
        where = f".outputs[{position}]"
        if not isinstance(output, Mapping):
            raise _malformed("output is not a mapping", where)
        for key in ("id", "target", "mode"):
            if not isinstance(output.get(key), str) or not output[key]:
                raise _malformed(f"output declares no string {key}", f"{where}.{key}")
        if output["id"] in ids:
            raise _malformed("output id repeats", f"{where}.id")
        if output["target"] in targets:
            raise _malformed("output target repeats", f"{where}.target")
        ids.add(output["id"])
        targets.add(output["target"])
    return outputs


def _unresolved(entry: dict[str, Any], *reasons: str) -> dict[str, Any]:
    return {**entry, "disposition": "unresolved", "reasons": list(reasons)}


def _authored_shell_output(
    entry: dict[str, Any], output: Mapping[str, Any]
) -> dict[str, Any]:
    regions = output.get("compiler_owned_regions")
    if (
        not isinstance(regions, list)
        or not regions
        or not all(isinstance(r, str) and r for r in regions)
        or len(set(regions)) != len(regions)
    ):
        raise _malformed(
            "authored-shell output declares no distinct compiler_owned_regions",
            f".outputs({entry['id']}).compiler_owned_regions",
        )
    reasons = [REGION_MEANING_NOT_ADMITTED]
    if output.get("preserve_unowned_content") is not True:
        reasons.append(UNOWNED_POLICY_NOT_ADMITTED)
    return {
        **_unresolved(entry, *reasons),
        "regions": [
            {
                "name": name,
                "disposition": "unresolved",
                "reasons": [REGION_MEANING_NOT_ADMITTED],
            }
            for name in regions
        ],
    }


def projection_plan(
    repository: Mapping[str, Any],
    *,
    gate: str | None,
    compiled_targets: Iterable[str] = (),
) -> dict[str, Any]:
    """The plan for every declared output and target binding of ``/projection_compilation``.

    *compiled_targets* are the repository paths the caller actually compiled; only those can
    realize a ``fully_compiled`` output. *gate* is the pending-admission gate value (checked by
    :func:`repository_projection_gate`) or ``None``. Deterministic: declaration order is kept.
    A block that says ``declared`` and names no output is refused: it is neither declared nor not.
    Only a list with an entry names one: not a missing key, not an empty value, not a wrong type.
    """
    block = repository.get("projection_compilation")
    if (
        isinstance(block, Mapping)
        and block.get("status") == DECLARED
        and not (isinstance(block.get("outputs"), list) and block["outputs"])
    ):
        raise _malformed(
            "has status declared and declares no output; name each output in the list outputs, or state that none is declared",
            ".outputs",
            reason=DECLARED_WITHOUT_OUTPUT,
        )
    if (
        isinstance(block, Mapping)
        and "outputs" not in block
        and "target_bindings" not in block
    ):
        calculus = block.get("calculus_ref")
        not_declared: dict[str, Any] = {
            "schema": PLAN_SCHEMA,
            "calculus_ref": calculus,
            "status": "not_declared",
            "outputs": [],
            "target_bindings": [],
        }
        if "status" in block:
            not_declared["declared_status"] = block["status"]
        return not_declared
    if gate is not None:
        repository_projection_gate(gate)
    if not isinstance(block, Mapping):
        raise _malformed("is not a mapping", "")
    outputs = _outputs(block)
    bindings = block.get("target_bindings")
    if not isinstance(bindings, list) or not all(
        isinstance(b, str) and b for b in bindings
    ):
        raise _malformed("target_bindings is not a list of strings", ".target_bindings")
    calculus = block.get("calculus_ref")
    entries = [
        {"id": o["id"], "target": o["target"], "mode": o["mode"]} for o in outputs
    ]
    if gate is None:
        return {
            "schema": PLAN_SCHEMA,
            "calculus_ref": calculus,
            "authority_status": "not_admitted",
            "outputs": [_unresolved(e, CALCULUS_NOT_ADMITTED) for e in entries],
            "target_bindings": [
                {
                    "id": b,
                    "disposition": "unresolved",
                    "reasons": [CALCULUS_NOT_ADMITTED],
                }
                for b in bindings
            ],
        }
    plan: dict[str, Any] = {
        "schema": PLAN_SCHEMA,
        "calculus_ref": calculus,
        "authority_status": "candidate_pending_admission",
        "gate": gate,
    }
    if calculus != REPOSITORY_PROJECTION_CALCULUS:
        plan["outputs"] = [_unresolved(e, CALCULUS_UNSUPPORTED) for e in entries]
        plan["target_bindings"] = [
            {"id": b, "disposition": "unresolved", "reasons": [CALCULUS_UNSUPPORTED]}
            for b in bindings
        ]
        return plan
    compiled = set(compiled_targets)
    planned: list[dict[str, Any]] = []
    for entry, output in zip(entries, outputs, strict=True):
        if output["mode"] == FULLY_COMPILED:
            planned.append(
                {**entry, "disposition": "candidate", "reasons": []}
                if output["target"] in compiled
                else _unresolved(entry, TARGET_NOT_COMPILED)
            )
        elif output["mode"] == AUTHORED_SHELL:
            planned.append(_authored_shell_output(entry, output))
        else:
            planned.append(_unresolved(entry, MODE_NOT_ADMITTED))
    local = compiler_local_bindings()
    plan["outputs"] = planned
    plan["target_bindings"] = [
        {"id": b, "disposition": "candidate_local", "reasons": []}
        if b in local
        else {
            "id": b,
            "disposition": "unresolved",
            "reasons": [TARGET_BINDING_NOT_DECLARED],
        }
        for b in bindings
    ]
    return plan


def apply_authored_shell(shell: bytes | None, regions: Mapping[str, str]) -> bytes:
    """Compile only the named compiler-owned *regions* into the authored *shell*.

    Every byte outside an ``<!-- L9:BEGIN name -->`` / ``<!-- L9:END name -->`` region is kept;
    a region absent from the shell is appended after it. A malformed, duplicate or misordered
    marker is refused (``engine/owned_regions``), never guessed. An absent shell is refused: the
    shell is authored, never invented.
    """
    if shell is None:
        raise InvalidRequest(
            "an authored-shell output has no authored shell",
            diagnostics={"reason": AUTHORED_SHELL_ABSENT},
        )
    text = shell.decode("utf-8")
    for name in sorted(regions):
        text = upsert_marker(text, name, regions[name])
    return text.encode("utf-8")
