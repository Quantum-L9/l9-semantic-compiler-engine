from __future__ import annotations

from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import (
    InvalidProfile,
    TargetBindingMissing,
    TargetCapabilityInsufficient,
)
from ..engine.loader import safe_load_yaml
from .lower import SUPPORTED_TARGETS

DEFAULT_BINDINGS_PATH = (
    Path(__file__).resolve().parents[1] / "resources" / "bindings.yaml"
)
_REQUIRED_FIELDS = ("id", "source_ir", "target_ir", "target")


class BindingRegistry:
    def __init__(self, path: str | Path):
        source = Path(path)
        try:
            doc = safe_load_yaml(source.read_text())
        except (OSError, ValueError) as exc:
            raise InvalidProfile(
                "binding registry could not be parsed",
                diagnostics={"path": str(source), "exception_type": type(exc).__name__},
            ) from exc
        if not isinstance(doc, dict):
            raise InvalidProfile(
                "binding registry must be a mapping", diagnostics={"path": str(source)}
            )
        if doc.get("schema") != "l9.semantic-compiler-local-bindings/v1":
            raise InvalidProfile(
                "unsupported binding registry schema",
                diagnostics={"path": str(source), "schema": doc.get("schema")},
            )
        entries = doc.get("bindings")
        if not isinstance(entries, list):
            raise InvalidProfile(
                "binding registry 'bindings' must be a list",
                diagnostics={"path": str(source)},
            )

        bindings: dict[str, dict[str, Any]] = {}
        for index, item in enumerate(entries):
            if not isinstance(item, dict):
                raise InvalidProfile(
                    "binding registry entry must be a mapping",
                    diagnostics={"path": str(source), "index": index},
                )
            missing = [
                field
                for field in _REQUIRED_FIELDS
                if not isinstance(item.get(field), str) or not item.get(field)
            ]
            if missing:
                raise InvalidProfile(
                    "binding registry entry is missing required fields",
                    diagnostics={
                        "path": str(source),
                        "index": index,
                        "missing": missing,
                    },
                )
            binding_id = item["id"]
            if binding_id in bindings:
                raise InvalidProfile(
                    "duplicate binding identity",
                    diagnostics={
                        "path": str(source),
                        "binding_id": binding_id,
                        "index": index,
                    },
                )
            if item["target"] not in SUPPORTED_TARGETS:
                raise InvalidProfile(
                    "binding registry entry uses unsupported target",
                    diagnostics={
                        "path": str(source),
                        "binding_id": binding_id,
                        "target": item["target"],
                    },
                )
            bindings[binding_id] = item
        self.bindings = bindings

    def add_candidate(self, binding: dict[str, Any]) -> None:
        """Add one pending-admission binding; a registry file can neither hold nor shadow it."""
        if binding["id"] in self.bindings:
            raise InvalidProfile(
                "a candidate binding is already defined by the binding registry",
                diagnostics={"binding_id": binding["id"]},
            )
        self.bindings[binding["id"]] = binding

    def definition_digest_for_outputs(self, outputs: list[dict[str, Any]]) -> str:
        selected: dict[str, dict[str, Any]] = {}
        for output in outputs:
            chain = output.get("binding_chain", []) if isinstance(output, dict) else []
            for ref in chain:
                if ref not in self.bindings:
                    raise TargetBindingMissing(str(ref))
                selected[str(ref)] = self.bindings[str(ref)]
        return digest([selected[key] for key in sorted(selected)])

    def compose(self, chain: list[str]) -> tuple[dict, ...]:
        if not chain:
            raise TargetBindingMissing("empty binding chain")
        out = []
        for ref in chain:
            if ref not in self.bindings:
                raise TargetBindingMissing(ref)
            out.append(self.bindings[ref])
        for left, right in zip(out, out[1:]):
            if left.get("target_ir") != right.get("source_ir"):
                raise TargetCapabilityInsufficient(
                    f"binding IR mismatch: {left['id']} -> {right['id']}"
                )
        return tuple(out)
