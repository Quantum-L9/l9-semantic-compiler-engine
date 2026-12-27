"""Node deploy artifacts (campaign L9-NODE-PIPELINE-01, lane E; ADR-0009).

``node-build`` emits the product-determined ``.l9/deployment.yaml`` against the pinned l9-deploy
``l9.deployment-profile/v2`` schema, and the ``Dockerfile`` through the candidate binding
``l9.binding/python-gate-node-image@1``. Three subjects:

* a fixture product (a synthetic RepositorySpec and resolved runtime graph) exercising the
  emitters directly;
* the State specimen through the whole ``node-build`` with the test overlays of
  ``test_node_birth`` plus a modelled ``deployment`` declaration;
* State's own RepositorySpec at l9-wip 9c97188 (``tests/specimens/l9-state-9c97188``), recording
  what State still has to declare.
"""

from __future__ import annotations

import copy
import hashlib
from importlib import resources
from pathlib import Path

import pytest
import yaml
from locked_products import lock_bytes
from test_node_birth import _birth_args
from test_python_node import _cli, _node

from l9_semantic_compiler.engine.errors import RenderFailed, UnresolvedReference
from l9_semantic_compiler.passes import node_deploy
from l9_semantic_compiler.passes.node_deploy import (
    BASE_IMAGE,
    BASE_IMAGE_DIGEST,
    DEPLOY_SCHEMA_PINS,
    DEPLOY_SCHEMA_REVISION,
    DEPLOYMENT_FILE,
    DOCKERFILE,
    IMAGE_BINDING,
    deploy_schemas,
    deployment_profile,
    image_build,
    profile_errors,
    python_satisfies,
    render_dockerfile,
    verify_schema_bytes,
)
from l9_semantic_compiler.product.compiler import verify_node_build

_SPECIMEN_9C97188 = Path("tests/specimens/l9-state-9c97188")
_L9_DEPLOY = Path(__file__).resolve().parents[2] / "l9-deploy"

# A human-owned target section: only ever added by a test, never by the compiler.
FIXTURE_TARGETS = {
    "staging": {
        "server": {
            "address": "staging.example.invalid",
            "ssh": {"user": "deploy", "port": 22},
            "host_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFixtureFixtureFixtureFixtureFixture",
        },
        "host": {"docker": "managed", "backup_tools": "none"},
        "ingress": {"mode": "none", "hostnames": []},
        "allowed_source_refs": ["refs/heads/main"],
        "secrets_environment": "staging",
    }
}
STATE_DEPLOYMENT = {
    "schema": "l9.node-deployment/v1",
    "owner_team": "l9-state",
    "secrets_project_slug": "l9-state",
    "environment": {"L9_STATE_MONGO_DATABASE": "l9_state"},
}

# Fixture product: a ledger node whose runtime graph consumes one secret and one plain variable.
FIXTURE_REPOSITORY = {
    "repository": {"id": "Quantum-L9/l9-ledger"},
    "deployment": {
        "schema": "l9.node-deployment/v1",
        "owner_team": "ledger",
        "secrets_project_slug": "l9-ledger",
        "environment": {"L9_LEDGER_REGION": "eu-1"},
    },
}
FIXTURE_RUNTIME = {
    "objects": [],
    "inbound": ["service"],
    "environment": [
        {"name": "L9_LEDGER_DSN", "secret": True, "consumed_by": ["store"]},
        {"name": "L9_LEDGER_REGION", "secret": False, "consumed_by": ["store"]},
    ],
}
FIXTURE_DISTRIBUTION = {"status": "declared", "extras": ["server"]}
FIXTURE_RESOLVED = {
    "python_runtime_constraint": ">=3.12",
    "dependency_intent": [
        "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1",
        "pydantic>=2.9.0",
    ],
    "optional_dependency_groups": {"server": ["psycopg==3.2.3"]},
    "distribution_name": "l9-ledger",
}
# SCE-M2-LOCKED-INSTALL: the fixture product's real lock (tests/fixtures/sce_m2/README.md).
FIXTURE_LOCK = lock_bytes("ledger-fixture")
FIXTURE_SDK_COMMIT = (
    "5c1cfc2049b7d8d762d6a08289b465929d6f732e"  # the lock's resolution of @v1
)


def _fixture_profile(**changes):
    repository = copy.deepcopy(FIXTURE_REPOSITORY)
    repository.update(changes)
    return deployment_profile(
        repository,
        coordinate=repository["repository"]["id"],
        runtime=FIXTURE_RUNTIME,
        readiness_path="/v1/ready",
    )


def _fixture_image(lock=FIXTURE_LOCK, **resolved):
    return image_build(
        package="l9_ledger_node",
        asgi_factory="build_app",
        runtime=FIXTURE_RUNTIME,
        distribution=FIXTURE_DISTRIBUTION,
        resolved={**FIXTURE_RESOLVED, **resolved},
        lock=lock,
    )


# ─────────────────────────────────────────────────────────────────────────────
# The pinned compiler input
# ─────────────────────────────────────────────────────────────────────────────


def test_deploy_schema_resources_equal_their_pins():
    root = resources.files("l9_semantic_compiler.resources").joinpath("l9_deploy")
    for name, (_, schema_id, blob_sha, sha256) in DEPLOY_SCHEMA_PINS.items():
        raw = root.joinpath(name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == sha256
        assert (
            hashlib.sha1(
                b"blob %d\0" % len(raw) + raw, usedforsecurity=False
            ).hexdigest()
            == blob_sha
        )
    assert {s["$id"] for s in deploy_schemas().values()} == {
        pin[1] for pin in DEPLOY_SCHEMA_PINS.values()
    }


@pytest.mark.skipif(
    not (_L9_DEPLOY / ".git").exists(),
    reason="cross-checks the owner bytes only when a Quantum-L9/l9-deploy checkout sits beside "
    "this repository; the pins above are verified unconditionally",
)
def test_deploy_schema_pins_equal_the_owner_bytes_at_the_pinned_revision():
    import subprocess

    for name, (owner_path, _, blob_sha, _) in DEPLOY_SCHEMA_PINS.items():
        observed = subprocess.run(
            [
                "git",
                "-C",
                str(_L9_DEPLOY),
                "rev-parse",
                f"{DEPLOY_SCHEMA_REVISION}:{owner_path}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if observed.returncode != 0:
            pytest.fail(
                f"pinned revision not in the l9-deploy checkout: {observed.stderr}"
            )
        assert observed.stdout.strip() == blob_sha, name


def test_altered_schema_bytes_are_refused():
    name = "deployment-profile.v2.schema.json"
    raw = (
        resources.files("l9_semantic_compiler.resources")
        .joinpath("l9_deploy", name)
        .read_bytes()
    )
    with pytest.raises(UnresolvedReference) as raised:
        verify_schema_bytes(name, raw.replace(b'"replace"', b'"rolling"'))
    assert raised.value.diagnostics["revision"] == DEPLOY_SCHEMA_REVISION
    with pytest.raises(UnresolvedReference):
        verify_schema_bytes("unpinned.schema.json", raw)


# ─────────────────────────────────────────────────────────────────────────────
# Fixture product: .l9/deployment.yaml
# ─────────────────────────────────────────────────────────────────────────────


def test_fixture_profile_is_the_product_determined_part_and_validates_once_targets_are_added():
    profile, unknowns = _fixture_profile()
    assert unknowns == []
    assert "targets" not in profile
    assert profile["project"] == {
        "id": "l9-ledger",
        "repository": "Quantum-L9/l9-ledger",
        "owner_team": "ledger",
        "runtime_profile": "container-service",
    }
    assert profile["artifact"] == {
        "registry": "ghcr.io",
        "image": "ghcr.io/quantum-l9/l9-ledger",
    }
    assert profile["runtime"]["container_port"] == 8000
    assert profile["runtime"]["user"] == "non_root"
    # Plain variables are valued; secrets are never written, only rendered from Infisical.
    assert profile["runtime"]["environment"] == {
        "L9_LEDGER_REGION": "eu-1",
        "L9_REQUIRE_SIGNATURE": "true",
    }
    assert profile["health"]["startup"]["path"] == "/v1/ready"
    assert profile["migrations"] == {"enabled": False, "backup_required": False}
    assert profile["secrets"]["project_slug"] == "l9-ledger"
    # Without the human-owned targets the full schema refuses it; with a target it validates.
    assert any("targets" in e for e in profile_errors(profile))
    assert profile_errors({**profile, "targets": FIXTURE_TARGETS}) == []


def test_a_value_with_a_trailing_line_feed_is_refused():
    """Python's ``$`` also matches before one final line feed; the pinned patterns must not."""
    profile, _ = _fixture_profile()
    complete = {**profile, "targets": FIXTURE_TARGETS}
    assert profile_errors(complete) == []
    for section, field in (("project", "id"), ("project", "repository")):
        altered = copy.deepcopy(complete)
        altered[section][field] += "\n"
        assert any(f"{section}/{field}" in e for e in profile_errors(altered)), field


def test_undeclared_deployment_values_are_typed_unknowns_and_nothing_is_emitted():
    profile, unknowns = _fixture_profile(
        deployment={"schema": "l9.node-deployment/v1", "environment": {}}
    )
    assert profile is None
    assert {u["field"] for u in unknowns} == {
        "deployment.owner_team",
        "deployment.secrets_project_slug",
        "deployment.environment.L9_LEDGER_REGION",
    }
    assert {u["blocks"] for u in unknowns} == {DEPLOYMENT_FILE}


def test_a_declaration_without_a_runtime_graph_is_unknown_not_a_refusal():
    """Consumption is unknowable with no graph: withhold the profile, never refuse the value."""
    profile, unknowns = node_deploy.deployment_profile(
        FIXTURE_REPOSITORY,
        coordinate="Quantum-L9/l9-ledger",
        runtime=None,
        readiness_path="/v1/ready",
    )
    assert profile is None
    assert [u["field"] for u in unknowns] == ["node_runtime"]


@pytest.mark.parametrize(
    "deployment, field",
    [
        ({"schema": "l9.node-deployment/v0"}, "deployment.schema"),
        ({"schema": "l9.node-deployment/v1", "targets": {}}, "deployment"),
        (
            {"schema": "l9.node-deployment/v1", "owner_team": ""},
            "deployment.owner_team",
        ),
        (
            {"schema": "l9.node-deployment/v1", "environment": {"L9_LEDGER_DSN": "x"}},
            "deployment.environment",
        ),
        (
            {"schema": "l9.node-deployment/v1", "environment": {"L9_UNUSED": "x"}},
            "deployment.environment",
        ),
        (
            {
                "schema": "l9.node-deployment/v1",
                "environment": {"L9_REQUIRE_SIGNATURE": "0"},
            },
            "deployment.environment",
        ),
    ],
)
def test_malformed_or_overreaching_deployment_declarations_are_refused(
    deployment, field
):
    with pytest.raises(UnresolvedReference) as raised:
        _fixture_profile(deployment=deployment)
    assert raised.value.diagnostics["field"] == field


def test_a_value_the_schema_refuses_is_a_render_defect_not_a_repair():
    with pytest.raises(RenderFailed):
        node_deploy.deployment_profile(
            {"deployment": FIXTURE_REPOSITORY["deployment"]},
            coordinate="Quantum-L9/l9-ledger",
            runtime=FIXTURE_RUNTIME,
            readiness_path="v1/ready",  # not absolute: the health-probe schema refuses it
        )


# ─────────────────────────────────────────────────────────────────────────────
# Fixture product: Dockerfile
# ─────────────────────────────────────────────────────────────────────────────


def test_fixture_dockerfile_serves_the_generated_composition_root():
    image, unknowns = _fixture_image()
    assert unknowns == []
    text = render_dockerfile(image).decode()
    assert text.startswith(
        f"# Generated by l9-semantic-compiler through {IMAGE_BINDING}"
    )
    # Both stages pin the same immutable base-image digest, never the floating ``python:3.12-slim``
    # tag.
    assert text.count(f"FROM {BASE_IMAGE}@{BASE_IMAGE_DIGEST}") == 2
    assert "FROM python:3.12-slim AS build\n" not in text
    assert "FROM python:3.12-slim\n" not in text
    # A git requirement needs git at build time only; the runtime stage never carries it.
    assert text.count("apt-get install") == 1
    # The package is installed dependency-free, never `pip install '.[server]'` (the open install).
    assert (
        "/opt/node/bin/python -m pip install --no-cache-dir --no-deps '.[server]'"
        in text
    )
    # SCE-M2-LOCKED-INSTALL: the closure is the one the product's lock records, hash-checked;
    # declared ranges are never installed (they appear only on the coverage comment line).
    assert (
        f"# Dependency closure: exactly the one locked by uv.lock sha256:{hashlib.sha256(FIXTURE_LOCK).hexdigest()}."
        in text
    )
    assert (
        "/opt/node/bin/python -m pip install --no-cache-dir --require-hashes --no-deps "
        "-r /tmp/node-requirements.lock"
    ) in text
    assert "'psycopg==3.2.3 --hash=sha256:" in text
    assert "'pydantic==2.14.4 --hash=sha256:" in text
    # The git package is installed at the commit the lock resolved, not at the moving ref.
    assert (
        "--no-deps 'constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git"
        f"@{FIXTURE_SDK_COMMIT}'"
    ) in text
    run_lines = [line for line in text.splitlines() if not line.startswith("#")]
    assert not any("'pydantic>=2.9.0'" in line for line in run_lines)
    assert not any("Gate_SDK.git@v1'" in line for line in run_lines)
    assert (
        "# Declared requirements (covered by the lock): "
        "'constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1' "
        "'psycopg==3.2.3' 'pydantic>=2.9.0'"
    ) in text
    assert "HOST=0.0.0.0 PORT=8000" in text
    assert "USER 10001\n" in text
    assert text.rstrip().endswith(
        'CMD ["python", "-m", "uvicorn", "--factory", "l9_ledger_node.asgi:build_app", '
        '"--host", "0.0.0.0", "--port", "8000"]'
    )
    assert render_dockerfile(image) == render_dockerfile(copy.deepcopy(image))


def test_no_git_requirement_installs_no_build_tools():
    # SCE-M2: git at build time follows the *locked* closure, so the product's lock must hold no
    # git package. A minimal lock of the same declaration with the SDK from an index (sha256
    # values are placeholders: this unit test only renders, it installs nothing).
    lock = b"""version = 1
revision = 3
requires-python = ">=3.12"

[[package]]
name = "l9-ledger"
version = "0.1.0"
source = { editable = "." }
dependencies = [{ name = "constellation-node-sdk" }]

[package.optional-dependencies]
server = [{ name = "psycopg" }]

[[package]]
name = "constellation-node-sdk"
version = "1.3.2"
source = { registry = "https://pypi.org/simple" }
wheels = [{ url = "https://x/c.whl", hash = "sha256:%s" }]

[[package]]
name = "psycopg"
version = "3.2.3"
source = { registry = "https://pypi.org/simple" }
wheels = [{ url = "https://x/p.whl", hash = "sha256:%s" }]
""" % (b"1" * 64, b"2" * 64)
    image, _ = _fixture_image(
        lock=lock, dependency_intent=["constellation-node-sdk==1.3.2"]
    )
    assert image["build_tools"] == []
    assert "apt-get" not in render_dockerfile(image).decode()


def test_a_git_package_in_the_lock_needs_git_at_build_time_only():
    image, _ = _fixture_image()
    assert image["build_tools"] == ["git"]


def test_a_product_without_a_lock_emits_no_image_and_never_falls_back_to_ranges():
    image, unknowns = _fixture_image(lock=None)
    assert image is None
    assert [(u["field"], u["blocks"]) for u in unknowns] == [
        ("packaging.dependency_lock", DOCKERFILE)
    ]


def test_a_lock_that_does_not_lock_the_declared_requirements_is_refused():
    with pytest.raises(UnresolvedReference, match="stale"):
        _fixture_image(
            dependency_intent=[*FIXTURE_RESOLVED["dependency_intent"], "rich>=13"]
        )


@pytest.mark.parametrize(
    "resolved, field",
    [
        ({"python_runtime_constraint": ">=3.13"}, "packaging.requires_python"),
        ({"python_runtime_constraint": None}, "packaging.requires_python"),
        ({"python_runtime_constraint": "~=3.12"}, "packaging.requires_python"),
        ({"dependency_intent": ["pydantic>=2"]}, "packaging.runtime_dependencies"),
    ],
)
def test_undeterminable_image_inputs_are_typed_unknowns(resolved, field):
    image, unknowns = _fixture_image(**resolved)
    assert image is None
    assert [u["field"] for u in unknowns] == [field]
    assert unknowns[0]["blocks"] == DOCKERFILE


def test_no_runtime_or_distribution_emits_no_image():
    image, unknowns = image_build(
        package="p",
        asgi_factory="build_app",
        runtime=None,
        distribution={"status": "not_declared"},
        resolved=None,
        lock=None,
    )
    assert image is None
    assert {u["field"] for u in unknowns} == {
        "node_runtime",
        "packaging.node_distribution",
    }


def test_unsafe_dockerfile_token_is_refused():
    image, _ = _fixture_image()
    image["command"] = [*image["command"], "; rm -rf /"]
    with pytest.raises(RenderFailed):
        render_dockerfile(image)


def test_the_pinned_base_image_digest_is_a_well_formed_manifest_digest():
    assert BASE_IMAGE_DIGEST.startswith("sha256:")
    hexdigest = BASE_IMAGE_DIGEST[len("sha256:") :]
    assert len(hexdigest) == 64
    assert all(c in "0123456789abcdef" for c in hexdigest)


def test_a_requirement_outside_the_safe_alphabet_is_refused():
    image, _ = _fixture_image()
    image["requirements"] = [*image["requirements"], "pkg; cat /etc/passwd"]
    with pytest.raises(RenderFailed):
        render_dockerfile(image)


def test_the_install_closure_is_deduplicated_and_sorted():
    image, _ = _fixture_image(
        dependency_intent=[
            "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1",
            "pydantic>=2.9.0",
            "pydantic>=2.9.0",
        ]
    )
    assert image["requirements"] == [
        "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1",
        "psycopg==3.2.3",
        "pydantic>=2.9.0",
    ]


@pytest.mark.parametrize(
    "constraint, expected",
    [
        (">=3.12", True),
        (">=3.11,<3.13", True),
        (">=3.13", False),
        ("<3.12", False),
        ("==3.12.*", True),
        ("!=3.12.*", False),
        ("~=3.12", None),
        (">=3.12.1", None),
        ("", None),
        (None, None),
    ],
)
def test_requires_python_evaluation_never_guesses(constraint, expected):
    assert python_satisfies(constraint) is expected


# ─────────────────────────────────────────────────────────────────────────────
# State specimen through node-build
# ─────────────────────────────────────────────────────────────────────────────


def _with_deployment(args, deployment):
    path = Path(args["repository_path"])
    repository = yaml.safe_load(path.read_text())
    repository["deployment"] = deployment
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


def test_state_with_a_deployment_declaration_emits_both_deploy_artifacts(tmp_path):
    out = tmp_path / "build"
    args = _with_deployment(
        _birth_args(tmp_path / "state"), copy.deepcopy(STATE_DEPLOYMENT)
    )
    assert _cli(args, out) == 0
    node = out / "node"
    birth = verify_node_build(node)["birth"]
    assert birth["deploy"]["emitted"] == [DEPLOYMENT_FILE, DOCKERFILE]
    assert birth["deploy"]["schema_input"]["revision"] == DEPLOY_SCHEMA_REVISION
    assert not [
        u for u in birth["unknowns"] if u["blocks"] in (DEPLOYMENT_FILE, DOCKERFILE)
    ]
    profile = yaml.safe_load((node / DEPLOYMENT_FILE).read_text())
    assert profile["project"]["id"] == "l9-state"
    assert profile["artifact"]["image"] == "ghcr.io/quantum-l9/l9-state"
    assert profile["runtime"]["environment"] == {
        "L9_REQUIRE_SIGNATURE": "true",
        "L9_STATE_MONGO_DATABASE": "l9_state",
    }
    assert "targets" not in profile
    assert profile_errors({**profile, "targets": FIXTURE_TARGETS}) == []
    dockerfile = (node / DOCKERFILE).read_text()
    assert '"l9_state_node.asgi:build_app"' in dockerfile
    # The exact dependency closure (base + the carried server extra) is installed explicitly:
    # SCE-M2, the closure the product's lock records, hash-checked, at locked versions.
    assert "--no-deps '.[server]'" in dockerfile
    assert "'pymongo==4.18.2 --hash=sha256:" in dockerfile
    assert "'rfc8785==0.1.4 --hash=sha256:" in dockerfile
    assert "'fastapi==0.167.0 --hash=sha256:" in dockerfile
    assert (
        "--no-deps 'constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git"
        "@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b'"
    ) in dockerfile
    # The deployment profile is indexed as a repository contract and listed as compiler-derived.
    contracts = yaml.safe_load((node / ".l9/repo-contracts.json").read_text())
    assert {"path": DEPLOYMENT_FILE, "schema": "l9.deployment-profile/v2"} in contracts[
        "contracts"
    ]
    ownership = yaml.safe_load((node / ".l9/ownership.yaml").read_text())
    assert {DEPLOYMENT_FILE, DOCKERFILE} <= set(ownership["compiler_derived"])


def test_state_deploy_artifacts_are_byte_deterministic(tmp_path):
    args = _with_deployment(
        _birth_args(tmp_path / "state"), copy.deepcopy(STATE_DEPLOYMENT)
    )
    first, second = _node(args), _node(args)
    pick = {DEPLOYMENT_FILE, DOCKERFILE}
    assert [a.content for a in first.plan.artifacts if a.relative_path in pick] == [
        a.content for a in second.plan.artifacts if a.relative_path in pick
    ]


# ─────────────────────────────────────────────────────────────────────────────
# State at l9-wip 9c97188: what State still must declare
# ─────────────────────────────────────────────────────────────────────────────


def test_state_9c97188_specimen_is_the_recorded_bytes():
    specimen = yaml.safe_load((_SPECIMEN_9C97188 / "SPECIMEN.yaml").read_text())
    for path, blob_sha in specimen["git_blob_sha1"].items():
        raw = (_SPECIMEN_9C97188 / path).read_bytes()
        assert (
            hashlib.sha1(
                b"blob %d\0" % len(raw) + raw, usedforsecurity=False
            ).hexdigest()
            == blob_sha
        )


def test_state_9c97188_determines_neither_deploy_artifact_and_names_what_it_must_declare():
    repository = yaml.safe_load(
        (_SPECIMEN_9C97188 / "repository-spec.yaml").read_text()
    )
    packaging = repository["packaging"]
    # State declares no node_runtime and no deployment block at 9c97188.
    assert "node_runtime" not in repository and "deployment" not in repository
    profile, profile_unknowns = deployment_profile(
        repository,
        coordinate=repository["repository"]["id"],
        runtime=None,
        readiness_path="/v1/ready",
    )
    image, image_unknowns = image_build(
        package="l9_state_node",
        asgi_factory="build_app",
        runtime=None,
        distribution={
            "status": "declared",
            "extras": packaging["node_distribution"]["extras"],
        },
        resolved={
            "python_runtime_constraint": packaging["requires_python"],
            "dependency_intent": packaging["runtime_dependencies"],
            "optional_dependency_groups": packaging["optional_dependencies"],
            "distribution_name": packaging["distribution_name"],
        },
        lock=None,  # the 9c97188 specimen carries no uv.lock
    )
    assert (profile, image) == (None, None)
    assert {u["field"] for u in profile_unknowns} == {"node_runtime", "deployment"}
    # Its packaging determines everything but the composition root and, since SCE-M2, the
    # dependency lock the image installs from.
    assert [u["field"] for u in image_unknowns] == [
        "node_runtime",
        "packaging.dependency_lock",
    ]
