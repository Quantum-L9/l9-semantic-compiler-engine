from __future__ import annotations

import json

import yaml

from ..engine.errors import LoweringUnavailable
from ..engine.models import TargetIR
from .enforcing_json_schema import (
    ENFORCING_JSON_SCHEMA_TARGET,
    render_enforcing_json_schema,
)
from .node_birth import REPO_TARGET, render_repo_mk
from .node_deploy import DOCKERFILE_TARGET, render_dockerfile
from .node_docs import COMPILED_DOCUMENT_TARGET, render_compiled_document
from .python_behavior import PYTHON_BEHAVIOR_TARGET, render_python_behavior
from .python_dependency import PYTHON_DEPENDENCY_TARGET, render_python_dependency
from .python_node import render_python
from .repository_operations import render_makefile, render_pyproject
from .templated_text import PINNED_TARGETS, render_pinned_output


def render_markdown(value, level=1):
    if isinstance(value, dict):
        lines = []
        for k, v in value.items():
            if isinstance(v, (dict, list)):
                if not v:
                    lines.append(f"- **{k}**: {v}")
                else:
                    lines.append("#" * min(level, 6) + " " + str(k))
                    lines.append(render_markdown(v, level + 1))
            else:
                lines.append(f"- **{k}**: {v}")
        return "\n".join(lines)
    if isinstance(value, list):
        return "\n".join(
            f"- {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}"
            for v in value
        )
    return str(value)


def render_target_ir(ir: TargetIR) -> bytes:
    if ir.target == "json":
        return (
            json.dumps(ir.payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        ).encode()
    if ir.target == "yaml":
        return yaml.safe_dump(ir.payload, sort_keys=True, allow_unicode=True).encode()
    if ir.target == "markdown":
        return (render_markdown(ir.payload) + "\n").encode()
    if ir.target == "markdown-regions":
        return yaml.safe_dump(ir.payload, sort_keys=True, allow_unicode=True).encode()
    if ir.target == "python":
        # Stage 15 python-gate-node modules: structured payload rendered through ast.
        return render_python(ir.payload)
    if ir.target == PYTHON_BEHAVIOR_TARGET:
        # python-behavior@1 (ADR-0019, admitted by v3.63.0): one behavior module from one behavior contract.
        return render_python_behavior(ir.payload)
    if ir.target == PYTHON_DEPENDENCY_TARGET:
        # python-dependency-package@1 (ADR-0013): the generated public-surface module.
        return render_python_dependency(ir.payload)
    if ir.target == "toml":
        # repository-operations-pyproject@1: structured document, re-parsed before return.
        return render_pyproject(ir.payload)
    if ir.target == "makefile":
        # repository-operations-makefile@1: resolved operations only.
        return render_makefile(ir.payload)
    if ir.target == REPO_TARGET:
        # node-birth-package@1 (candidate): make-v1 Repo.mk leaves, argv rendered with quoting.
        return render_repo_mk(ir.payload)
    if ir.target == DOCKERFILE_TARGET:
        # python-gate-node-image@1 (candidate, ADR-0009): the node image build.
        return render_dockerfile(ir.payload)
    if ir.target == COMPILED_DOCUMENT_TARGET:
        # node-birth-package@1 (candidate, ADR-0005): a compiled root document from its facts.
        return render_compiled_document(ir.payload)
    if ir.target in PINNED_TARGETS:
        # Generic templated-text and opaque-asset targets (GDR-E3): pinned-input bytes.
        return render_pinned_output(ir.target, ir.payload)
    if ir.target == ENFORCING_JSON_SCHEMA_TARGET:
        # json-schema-2020-12@2 (ADR-0018, admitted by v3.63.0): enforcing keywords only.
        return render_enforcing_json_schema(ir.payload)
    if ir.target == "json-schema":
        payload = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": ir.subject_ref,
            "type": "object",
            "x-l9-source": ir.payload,
        }
        return (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode()
    raise LoweringUnavailable(ir.target)
