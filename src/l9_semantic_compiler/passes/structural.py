from __future__ import annotations

import json

from ..engine.errors import StructuralValidationFailed
from ..engine.loader import safe_load_yaml
from ..engine.models import ArtifactPlan
from .enforcing_json_schema import ENFORCING_JSON_SCHEMA_TARGET, parse_enforcing_schema
from .templated_text import OPAQUE_ASSET_TARGET


def structurally_validate(plan: ArtifactPlan) -> None:
    for a in plan.artifacts:
        if a.target == OPAQUE_ASSET_TARGET:
            # Opaque bytes: their only structure is the pinned digest, checked when rendered.
            continue
        try:
            text = a.content.decode("utf-8")
            if a.target == "json":
                json.loads(text)
            elif a.target == "yaml":
                safe_load_yaml(text)
            elif a.target == "json-schema":
                d = json.loads(text)
                if (
                    not isinstance(d, dict)
                    or d.get("$schema")
                    != "https://json-schema.org/draft/2020-12/schema"
                ):
                    raise ValueError("wrong schema")
            elif a.target == ENFORCING_JSON_SCHEMA_TARGET:
                parse_enforcing_schema(a.content)
            elif a.target == "markdown" and not text.strip():
                raise ValueError("empty markdown")
            elif a.target == "markdown-regions":
                d = safe_load_yaml(text)
                if (
                    not isinstance(d, dict)
                    or not isinstance(d.get("regions"), dict)
                    or not d["regions"]
                ):
                    raise ValueError("invalid markdown regions")
        except (ValueError, RecursionError) as exc:
            raise StructuralValidationFailed(f"{a.relative_path}: {exc}") from exc
