"""The deployment profile and the Dockerfile in the birth package of a service (docs/adr/0037)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import yaml
from test_product import _canonical_authority_store
from test_service_closure import _closure, _provider

HASH = "sha256:" + "a" * 64
LOCK = f"""version = 1
requires-python = ">=3.12"

[[package]]
name = "example-order-service"
version = "0.3.0"
source = {{ editable = "." }}
dependencies = [{{ name = "example-pricing" }}, {{ name = "uvicorn" }}]

[[package]]
name = "example-pricing"
version = "1.2.0"
source = {{ registry = "https://packages.example/simple" }}
wheels = [{{ url = "https://packages.example/p.whl", hash = "{HASH}" }}]

[[package]]
name = "uvicorn"
version = "0.58.0"
source = {{ registry = "https://pypi.org/simple" }}
wheels = [{{ url = "https://files.example/u.whl", hash = "{HASH}" }}]
"""


def _deploys(repository: dict[str, Any]) -> None:
    repository["deployment"] = {
        "schema": "l9.node-deployment/v1",
        "owner_team": "example",
        "secrets_project_slug": "example-orders",
    }


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[str, tuple[Path, dict[str, str]]]:
    """The birth package and the open deploy fields, of a service that says all, and of one that says nothing."""
    base = tmp_path_factory.mktemp("deploy")
    store = _canonical_authority_store(base / "authority")
    package = _provider(store, base)
    found = {}
    for name, edit in (("said", _deploys), ("silent", None)):
        root = shs.write_conforming_service(base / name, store, edit_spec=edit)
        if edit is not None:
            (root / "uv.lock").write_text(LOCK)
        code, _, _ = _closure(store, root, base / f"{name}-out", package)
        assert code == 0
        report = json.loads((base / f"{name}-out/birth-requirements.json").read_text())
        unknowns = report["conformance"]["birth_package"]["unknowns"]
        found[name] = (
            base / f"{name}-out/birth-package",
            {
                u["blocks"]: u["field"]
                for u in unknowns
                if u["blocks"] in ("Dockerfile", ".l9/deployment.yaml")
            },
        )
    return found


def test_the_profile_asks_the_readiness_path_and_leaves_the_targets_open(built):
    root, unknowns = built["said"]
    profile = yaml.safe_load((root / ".l9/deployment.yaml").read_text())
    assert unknowns == {}
    assert profile["health"]["startup"]["path"] == "/ready"
    assert profile["runtime"]["environment"] == {}
    assert profile["project"]["id"] == "order-service"
    assert "targets" not in profile


def test_the_image_installs_the_lock_and_serves_the_entrypoint(built):
    text = (built["said"][0] / "Dockerfile").read_text()
    assert "l9.binding/python-http-service-image@1 (candidate_not_admitted)" in text
    assert f"example-pricing==1.2.0 --hash={HASH}" in text
    assert "--require-hashes" in text and "constellation" not in text
    assert '"--factory", "example_order.asgi:build_app"' in text
    assert "USER 10001" in text


def test_what_is_not_said_is_open_and_not_guessed(built):
    root, unknowns = built["silent"]
    assert unknowns == {
        "Dockerfile": "packaging.dependency_lock",
        ".l9/deployment.yaml": "deployment",
    }
    assert not (root / "Dockerfile").exists()
    assert not (root / ".l9/deployment.yaml").exists()


# ── what a service that 0.26.0 built is told (audit of #276) ─────────────────
#
# Each service below declares no port realization, and released 0.26.0 writes its closure (exit 0). The
# notes of 0.27.0 say its owner has nothing to do. So the release builds it too, or its notes drop that
# claim and name what is refused.

NOTES = Path(__file__).resolve().parents[1] / "docs/release/v0.27.0/RELEASE-NOTES.md"
CLAIM = "It refuses nothing that 0.26.0 built."
_PRICING = LOCK[LOCK.index('[[package]]\nname = "example-pricing"') :].split("\n\n")[0]
# What uv writes when the consumed package is a sibling directory.
PATH_SOURCE = LOCK.replace(
    _PRICING,
    '[[package]]\nname = "example-pricing"\nversion = "1.2.0"\n'
    'source = { directory = "../pricing" }',
)
# What uv writes when two interpreters need two versions of one package.
FORKED = LOCK.replace(_PRICING, f"{_PRICING}\n\n{_PRICING.replace('1.2.0', '1.3.0')}")


def _values_an_unread_variable(repository: dict[str, Any]) -> None:
    _deploys(repository)
    repository["deployment"]["environment"] = {"LOG_LEVEL": "info"}


@pytest.mark.parametrize(
    ("lock", "edit", "named"),
    [
        (PATH_SOURCE, None, "uv.lock"),
        (FORKED, None, "uv.lock"),
        (None, _values_an_unread_variable, "deployment.environment"),
    ],
    ids=["path-source-lock", "forked-lock", "unread-deployment-variable"],
)
def test_a_service_0_26_0_built_is_built_or_its_refusal_is_in_the_notes(
    tmp_path, lock, edit, named
):
    store = _canonical_authority_store(tmp_path / "authority")
    package = _provider(store, tmp_path)
    root = shs.write_conforming_service(tmp_path / "service", store, edit_spec=edit)
    if lock is not None:
        (root / "uv.lock").write_text(lock)
    code, report, _ = _closure(store, root, tmp_path / "out", package)
    notes = " ".join(NOTES.read_text("utf-8").split())
    assert code == 0 or (CLAIM not in notes and named in notes), {
        "claim": CLAIM,
        "exit": code,
        "refused": report.get("typed_failure"),
        "message": report.get("message"),
        "diagnostics": report.get("diagnostics"),
    }
