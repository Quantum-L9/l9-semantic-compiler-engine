"""Birth-ready node package (campaign L9-NODE-PIPELINE-01, lane P3; ADR-0004).

Acceptance runs ``node-build`` on the real l9-state specimen plus its byte-exact implementation
evidence, with three test overlays on a temporary copy (never on the specimen): the Gate
registration coordinate (``_state_with_registration_symbol``), State's own declared ``packaging``
block (``STATE_PACKAGING``), and a RepositorySpec ``node_runtime`` construction graph modelling the
declaration State would carry. The emitted files are compared with the hand-made State
equivalents in meaning.
"""

from __future__ import annotations

import ast
import copy
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tomllib
import types
from pathlib import Path

import pytest
import yaml
from test_node_distribution import STATE_PACKAGING, _with_packaging
from test_python_node import (
    _STATE_ACTIONS,
    _cli,
    _node,
    _state_with_registration_symbol,
)

from l9_semantic_compiler.engine.errors import AmbiguousSemantics, UnresolvedReference
from l9_semantic_compiler.passes.node_birth import (
    ARCHITECTURE_FILE,
    CI_FILE,
    GATE_REGISTRATION_FILE,
    NODE_BIRTH_BINDING,
    OWNERSHIP_FILE,
    REPO_MK_FILE,
    RUNTIME_CONTRACT_FILE,
    _generic,
)
from l9_semantic_compiler.product.compiler import verify_node_build, write_node_build
from l9_semantic_compiler.repo_contracts import REPO_CONTRACTS_FILE

_GATE_PORT = "urn:l9:state:port:GateActions:1.0"
_STATE_MUTATIONS = {
    "state.create",
    "state.transition",
    "state.tombstone",
    "state.restore",
    "state.claim",
    "state.renew",
    "state.release",
    "state.ack",
}
STATE_NODE_RUNTIME = {
    "schema": "l9.node-runtime/v1",
    "inbound": {_GATE_PORT: "service"},
    "objects": [
        {
            "id": "mongo_client",
            "call": "pymongo:AsyncMongoClient",
            "args": [{"env": "L9_STATE_MONGO_URI", "secret": True}],
        },
        {
            "id": "store",
            "adapter_ref": "urn:l9:state:adapter:MongoStateStore:1.0",
            "call": "src/l9_state/adapters/mongodb.py::MongoStateStore",
            "args": [{"ref": "mongo_client"}, {"env": "L9_STATE_MONGO_DATABASE"}],
        },
        {
            "id": "catalog",
            "adapter_ref": "urn:l9:state:adapter:ConfiguredContractCatalog:1.0",
            "call": "src/l9_state/catalog.py::ConfiguredContractCatalog",
        },
        {
            "id": "cursor_codec",
            "call": "src/l9_state/cursor.py::CursorCodec",
            "args": [
                {"env": "L9_STATE_CURSOR_SECRET", "secret": True, "encoding": "utf-8"}
            ],
        },
        {
            "id": "service",
            "call": "src/l9_state/service.py::StateService",
            "args": [{"ref": "store"}, {"ref": "catalog"}],
            "kwargs": {"cursor_codec": {"ref": "cursor_codec"}},
        },
    ],
}


def _with_runtime(args, runtime):
    path = Path(args["repository_path"])
    repository = yaml.safe_load(path.read_text())
    repository["node_runtime"] = runtime
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


def _birth_args(tmp_path, runtime=STATE_NODE_RUNTIME):
    args = _with_packaging(
        _state_with_registration_symbol(tmp_path), copy.deepcopy(STATE_PACKAGING)
    )
    return _with_runtime(args, copy.deepcopy(runtime)) if runtime is not None else args


def _runtime(mutate):
    runtime = copy.deepcopy(STATE_NODE_RUNTIME)
    mutate(runtime)
    return runtime


def _object(runtime, obj_id):
    return next(o for o in runtime["objects"] if o["id"] == obj_id)


# ─────────────────────────────────────────────────────────────────────────────
# Acceptance: node-build on the State specimen emits the birth package
# ─────────────────────────────────────────────────────────────────────────────


def test_node_build_emits_the_state_birth_package(tmp_path, capsys):
    out = tmp_path / "build"
    assert _cli(_birth_args(tmp_path / "state"), out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    node = out / "node"
    manifest = verify_node_build(node)
    birth = manifest["birth"]
    assert birth["binding"] == NODE_BIRTH_BINDING
    assert birth["authority_status"] == "candidate_not_admitted"
    assert [a["path"] for a in birth["artifacts"]] == [
        ARCHITECTURE_FILE,
        CI_FILE,
        GATE_REGISTRATION_FILE,
        RUNTIME_CONTRACT_FILE,
        OWNERSHIP_FILE,
        REPO_CONTRACTS_FILE,
        # ADR-0005: the four compiled root documents are part of the birth package.
        "AGENTS.md",
        "ARCHITECTURE.md",
        # ADR-0009: the image build is fully determined for State.
        "Dockerfile",
        "README.md",
        REPO_MK_FILE,
        "llm.txt",
    ]
    assert "src/l9_state_node/asgi.py" in report["generated"]
    assert report["birth"]["artifacts"] == [a["path"] for a in birth["artifacts"]]
    # (b) .l9/ci.json equals the hand-made State file exactly.
    assert json.loads((node / CI_FILE).read_text()) == {
        "schema": "l9.ci-consumer/v1",
        "repo_class": "python",
        "product_kind": "node",
        "waiver_refs": [],
    }
    # (d) the runtime contract: the generated config sets the action surface itself.
    contract = json.loads((node / RUNTIME_CONTRACT_FILE).read_text())
    assert contract["asgi"] == {"module": "l9_state_node.asgi", "factory": "build_app"}
    assert tuple(contract["actions"]["allowed"]) == _STATE_ACTIONS
    assert set(contract["actions"]["require_idempotency"]) == _STATE_MUTATIONS
    assert contract["actions"]["forbidden"] == ["state.hard_erase", "state.hard_delete"]
    assert (
        contract["actions"]["enforced_by"] == "l9_state_node.composition.runtime_config"
    )
    assert contract["health"] == {"path": "/v1/health", "readiness_path": "/v1/ready"}
    assert contract["port"] == {"env": "PORT", "default": 8000}
    # The SDK preflight refuses unsigned Gate-only ingress; signing is environment-provisioned.
    security = contract["gate_ingress_security"]
    assert security["required"] == [{"name": "L9_REQUIRE_SIGNATURE", "value": "true"}]
    assert {k["name"] for k in security["signing_key_one_of"]} == {
        "L9_SIGNING_KEY",
        "L9_SIGNING_PRIVATE_KEY",
    }
    assert contract["environment"]["required"] == [
        {
            "name": "L9_STATE_CURSOR_SECRET",
            "secret": True,
            "consumed_by": ["cursor_codec"],
        },
        {"name": "L9_STATE_MONGO_DATABASE", "secret": False, "consumed_by": ["store"]},
        {"name": "L9_STATE_MONGO_URI", "secret": True, "consumed_by": ["mongo_client"]},
    ]
    # Neither L9_ALLOWED_ACTIONS nor L9_REQUIRE_IDEMPOTENCY_FOR_ACTIONS is a required input.
    assert not {"L9_ALLOWED_ACTIONS", "L9_REQUIRE_IDEMPOTENCY_FOR_ACTIONS"} & {
        e["name"] for e in contract["environment"]["required"]
    }
    # (e) Gate registration manifest, as data.
    registration = json.loads((node / GATE_REGISTRATION_FILE).read_text())
    assert registration["owner"] == "l9-state"
    assert tuple(registration["supported_actions"]) == _STATE_ACTIONS
    assert set(registration["idempotency_required_actions"]) == _STATE_MUTATIONS
    assert registration["health_endpoint"] == "/v1/health"
    assert registration["forbidden_actions"] == [
        "state.hard_erase",
        "state.hard_delete",
    ]
    assert {u["field"] for u in registration["unknowns"]} == {"node_id", "internal_url"}
    # (a) Repo.mk: exactly the four make-v1 leaves, each running a real command.
    text = (node / REPO_MK_FILE).read_text()
    assert "\trepo-" not in text
    leaves = [
        line.split(":")[0] for line in text.splitlines() if line.startswith("repo-")
    ]
    assert leaves == ["repo-setup", "repo-validate", "repo-check", "repo-test"]
    # The carried extras through the distribution; the declared dev tools beside it, because the
    # shipped distribution does not carry them and the repository's own checks need them.
    assert "dev" not in tomllib.loads((node / "pyproject.toml").read_text())[
        "project"
    ].get("optional-dependencies", {})
    tools = " ".join(
        shlex.quote(r) for r in STATE_PACKAGING["optional_dependencies"]["dev"]
    )
    assert (
        f"\t@$(PYTHON) -m pip install -e '.[server]' {tools} -r requirements-ci.txt\n"
        in text
    )
    assert (
        "\t@$(PYTHON) -c 'import importlib; importlib.import_module(\"l9_state_node.asgi\")'"
        in text
    )
    assert "\t@$(PYTHON) -m ruff check ." in text
    assert "\t@$(PYTHON) -m ruff format --check ." in text
    # The declared roots that hold Python (the specimen's tests/ holds none): Core's mypy.ini names
    # no path, and a bare mypy exits 2.
    assert "\t@$(PYTHON) -m mypy -- src\n" in text
    assert "\t@$(PYTHON) -m pytest" in text
    for forbidden in ("\nsetup:", "\nvalidate:", "\ncheck:", "\ntest:", "\nhelp:"):
        assert forbidden not in text
    # (f) the deployment profile stays a typed Unknown until State declares its deployment block
    # (ADR-0009); (g) the Dockerfile is emitted. Never placeholders.
    assert {u["blocks"] for u in birth["unknowns"]} == {".l9/deployment.yaml"}
    assert {u["field"] for u in birth["unknowns"]} == {
        "deployment",
        "deployment.environment.L9_STATE_MONGO_DATABASE",
    }
    assert not (node / ".l9" / "deployment.yaml").exists()
    assert (node / "Dockerfile").is_file()
    assert birth["deploy"]["emitted"] == ["Dockerfile"]
    # Core-owned files are never emitted.
    for core in ("Makefile", ".l9/repo-workflow.json", "requirements-ci.txt"):
        assert not (node / core).exists()


@pytest.mark.parametrize(
    ("definition", "generic"),
    [
        ("class Built: ...", False),
        ("class Built(Base): ...", False),
        ("class Built(Generic[T]): ...", True),
        ("class Built(Protocol[T], Base): ...", True),
        ("def Built() -> Base: ...", False),
        ("def Built() -> Box[T]: ...", True),
        ("def Built() -> 'Box[T]': ...", True),
        ("def Built(): ...", False),
    ],
)
def test_a_constructed_object_is_untyped_only_when_it_may_be_generic(
    definition, generic
):
    assert _generic(ast.parse(definition).body[0]) is generic


def test_a_generic_product_class_passes_strict_type_checking(tmp_path):
    """F-232-1: strict mypy rejects ``x = Generic()`` when nothing solves its parameters."""
    args = _birth_args(tmp_path / "state")
    root = Path(args["repository_path"]).parent
    cursor = root / "src/l9_state/cursor.py"
    text = cursor.read_text()
    assert "\nclass CursorCodec:" in text
    cursor.write_text(
        text.replace(
            "\nclass CursorCodec:", "\nclass CursorCodec(Generic[_Payload]):"
        ).replace(
            "\nCursorPurpose = ",
            '\nfrom typing import Generic, TypeVar\n\n_Payload = TypeVar("_Payload")\n'
            "CursorPurpose = ",
            1,
        )
    )
    source = next(
        a.content.decode()
        for a in _node(args).plan.artifacts
        if a.relative_path == "src/l9_state_node/asgi.py"
    )
    assert "obj_cursor_codec: Any = _Construct_cursor_codec(" in source
    # The generated statements, over a generic class nothing solves.
    probe = tmp_path / "probe.py"
    bodies = {"typed": "obj_x: Any = Box()", "bare": "obj_x = Box()"}
    for name, statement in bodies.items():
        probe.write_text(
            "from typing import Any, Generic, TypeVar\n\nT = TypeVar('T')\n\n\n"
            f"class Box(Generic[T]):\n    pass\n\n\ndef build() -> Any:\n    {statement}\n"
            "    return obj_x\n"
        )
        checked = subprocess.run(
            [sys.executable, "-m", "mypy", "--strict", "--config-file=", str(probe)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert (checked.returncode == 0) is (name == "typed"), checked.stdout


def test_asgi_entrypoint_constructs_exactly_the_declared_graph(tmp_path):
    build = _node(_birth_args(tmp_path))
    source = next(
        a.content
        for a in build.plan.artifacts
        if a.relative_path == "src/l9_state_node/asgi.py"
    ).decode()
    tree = ast.parse(source)
    imports = sorted(
        (n.module, a.name, a.asname)
        for n in tree.body
        if isinstance(n, ast.ImportFrom) and n.module != "__future__"
        for a in n.names
    )
    assert imports == [
        ("composition", "create_app", None),
        ("constellation_node_sdk", "get_runtime_config", None),
        ("l9_state.adapters.mongodb", "MongoStateStore", "_Construct_store"),
        ("l9_state.catalog", "ConfiguredContractCatalog", "_Construct_catalog"),
        ("l9_state.cursor", "CursorCodec", "_Construct_cursor_codec"),
        ("l9_state.service", "StateService", "_Construct_service"),
        ("pymongo", "AsyncMongoClient", "_Construct_mongo_client"),
        ("typing", "Any", None),
    ]
    # Only what may be generic is untyped: no product class of this graph is.
    assert [
        n.target.id
        for n in ast.walk(tree)
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
    ] == ["obj_mongo_client"]
    # The entrypoint's product imports are carried in the bound closure.
    included = {
        e["path"] for e in build.manifest["packaging"]["included_bound_sources"]
    }
    assert {"src/l9_state/catalog.py", "src/l9_state/cursor.py"} <= included
    assert build.manifest["birth"]["generated_obligations"] == ["server_entrypoint"]

    # Execute the generated module against recording stand-ins: construction order, argument
    # wiring, env reading and the missing-env refusal are the generated code's own behavior.
    calls: list[tuple] = []

    def recorder(name):
        def construct(*args, **kwargs):
            calls.append((name, args, kwargs))
            return name

        return construct

    stubs = {
        "fastapi": {"FastAPI": object},
        "constellation_node_sdk": {"get_runtime_config": lambda: "runtime-config"},
        "pymongo": {"AsyncMongoClient": recorder("mongo_client")},
        "l9_state": {},
        "l9_state.adapters": {},
        "l9_state.adapters.mongodb": {"MongoStateStore": recorder("store")},
        "l9_state.catalog": {"ConfiguredContractCatalog": recorder("catalog")},
        "l9_state.cursor": {"CursorCodec": recorder("cursor_codec")},
        "l9_state.service": {"StateService": recorder("service")},
        "l9_state_node": {},
        "l9_state_node.composition": {"create_app": recorder("create_app")},
    }
    saved = {name: sys.modules.get(name) for name in stubs}
    try:
        for name, attrs in stubs.items():
            module = types.ModuleType(name)
            module.__dict__.update(attrs)
            module.__path__ = []  # type: ignore[attr-defined]
            sys.modules[name] = module
        path = tmp_path / "asgi.py"
        path.write_text(source)
        spec = importlib.util.spec_from_file_location("l9_state_node.asgi", path)
        asgi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(asgi)
        mp = pytest.MonkeyPatch()
        for name in asgi.REQUIRED_ENVIRONMENT:
            mp.delenv(name, raising=False)
        with pytest.raises(RuntimeError) as missing:
            asgi.build_app()
        assert sorted(missing.value.args[1]) == sorted(asgi.REQUIRED_ENVIRONMENT)
        assert calls == []  # nothing is constructed before every variable is present
        mp.setenv("L9_STATE_MONGO_URI", "mongodb://db")
        mp.setenv("L9_STATE_MONGO_DATABASE", "state")
        mp.setenv("L9_STATE_CURSOR_SECRET", "s" * 32)
        assert asgi.build_app() == "create_app"
        mp.undo()
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    assert calls == [
        ("mongo_client", ("mongodb://db",), {}),
        ("store", ("mongo_client", "state"), {}),
        ("catalog", (), {}),
        ("cursor_codec", (b"s" * 32,), {}),
        ("service", ("store", "catalog"), {"cursor_codec": "cursor_codec"}),
        ("create_app", ("service",), {"config": "runtime-config"}),
    ]


def test_birth_package_is_byte_deterministic_and_replay_rewrites_nothing(tmp_path):
    outputs = []
    for name in ("one", "two"):
        build = _node(_birth_args(tmp_path / name))
        out = tmp_path / name / "node"
        assert write_node_build(build, out) == [
            a.relative_path for a in build.plan.artifacts
        ]
        outputs.append(
            {
                p.relative_to(out).as_posix(): p.read_bytes()
                for p in out.rglob("*")
                if p.is_file()
            }
        )
        assert write_node_build(build, out) == []
    assert outputs[0] == outputs[1]
    assert {
        REPO_MK_FILE,
        CI_FILE,
        RUNTIME_CONTRACT_FILE,
        GATE_REGISTRATION_FILE,
    } <= set(outputs[0])


def test_altered_birth_artifact_fails_verification(tmp_path):
    out = tmp_path / "node"
    write_node_build(_node(_birth_args(tmp_path / "state")), out)
    path = out / RUNTIME_CONTRACT_FILE
    path.write_text(path.read_text().replace("/v1/health", "/healthz"))
    with pytest.raises(Exception, match="birth artifact"):
        verify_node_build(out)


def test_undeclared_node_runtime_is_a_typed_unknown_not_a_default(tmp_path):
    build = _node(_birth_args(tmp_path, runtime=None))
    paths = {a.relative_path for a in build.plan.artifacts}
    assert "src/l9_state_node/asgi.py" not in paths
    assert RUNTIME_CONTRACT_FILE not in paths
    assert {CI_FILE, GATE_REGISTRATION_FILE, REPO_MK_FILE} <= paths
    unknown = {u["field"]: u for u in build.manifest["birth"]["unknowns"]}
    assert "asgi.py" in unknown["node_runtime"]["blocks"]
    assert build.manifest["birth"]["generated_obligations"] == []


def test_undeclared_validation_command_omits_repo_mk(tmp_path):
    args = _birth_args(tmp_path)
    path = Path(args["repository_path"])
    repository = yaml.safe_load(path.read_text())
    repository.pop("commands")
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    build = _node(args)
    assert REPO_MK_FILE not in {a.relative_path for a in build.plan.artifacts}
    assert "commands.validate" in {
        u["field"] for u in build.manifest["birth"]["unknowns"]
    }


@pytest.mark.parametrize(
    ("mutate", "field"),
    [
        (lambda r: r.update(schema="l9.node-runtime/v0"), "node_runtime.schema"),
        (lambda r: _object(r, "catalog").pop("adapter_ref"), "node_runtime.objects"),
        (
            lambda r: _object(r, "store").update(
                call="src/l9_state/catalog.py::ConfiguredContractCatalog"
            ),
            "node_runtime.objects[1].call",
        ),
        (
            lambda r: _object(r, "store").update(
                adapter_ref="urn:l9:state:adapter:Nope:1.0"
            ),
            "node_runtime.objects[1].adapter_ref",
        ),
        (
            lambda r: r["inbound"].update({_GATE_PORT: "catalog"}),
            "node_runtime.inbound",
        ),
        (
            lambda r: r["objects"].append(
                {"id": "spare", "call": "pymongo:AsyncMongoClient"}
            ),
            "node_runtime.objects",
        ),
        (
            lambda r: _object(r, "store")["args"].__setitem__(0, {"ref": "service"}),
            "node_runtime.objects[1].args[0]",
        ),
        (
            lambda r: _object(r, "catalog").update(
                call="src/l9_state/catalog.py::Missing"
            ),
            "node_runtime.objects[2].call",
        ),
        (
            lambda r: _object(r, "mongo_client").update(
                call="l9_state.catalog:ConfiguredContractCatalog"
            ),
            "node_runtime.objects[0].call",
        ),
        (
            lambda r: _object(r, "mongo_client")["args"].__setitem__(
                0, {"env": "lower"}
            ),
            "node_runtime.objects[0].args[0]",
        ),
        (
            lambda r: _object(r, "service").update(factory="x"),
            "node_runtime.objects[4]",
        ),
    ],
)
def test_undetermined_or_invalid_runtime_coordinates_are_refused(
    tmp_path, mutate, field
):
    with pytest.raises(UnresolvedReference) as raised:
        _node(_birth_args(tmp_path, runtime=_runtime(mutate)))
    assert raised.value.diagnostics["field"] == field


def test_two_adapters_for_one_required_port_are_ambiguous(tmp_path):
    def second_store(r):
        r["objects"].insert(
            2,
            {
                "id": "memory",
                "adapter_ref": "urn:l9:state:adapter:MemoryStateStore:1.0",
                "call": "src/l9_state/adapters/memory.py::InProcessStateStore",
            },
        )
        _object(r, "service")["kwargs"]["authorization"] = {"ref": "memory"}

    with pytest.raises(AmbiguousSemantics) as raised:
        _node(_birth_args(tmp_path, runtime=_runtime(second_store)))
    assert raised.value.diagnostics["port_ref"] == "urn:l9:state:port:StateStore:1.0"


# ─────────────────────────────────────────────────────────────────────────────
# Runtime smoke on the real Gate SDK (same opt-in interpreter as test_python_node)
# ─────────────────────────────────────────────────────────────────────────────

_RUNTIME = os.environ.get("L9_GATE_RUNTIME_PYTHON")
_START = """
import json, os
from fastapi.testclient import TestClient
from constellation_node_sdk import registered_actions
from l9_state_node.asgi import build_app
app = build_app()
with TestClient(app) as client:
    health = client.get(os.environ["HEALTH_PATH"])
    print(json.dumps({"registered": list(registered_actions()),
                      "health": health.status_code, "status": health.json().get("status")}))
"""


@pytest.mark.skipif(
    not _RUNTIME,
    reason="L9_GATE_RUNTIME_PYTHON unset: needs an interpreter with constellation-node-sdk, "
    "pymongo==4.18.2 and rfc8785; none is a compiler dependency",
)
def test_state_node_starts_from_the_runtime_contract_alone(tmp_path):
    out = tmp_path / "node"
    write_node_build(_node(_birth_args(tmp_path / "state")), out)
    contract = json.loads((out / RUNTIME_CONTRACT_FILE).read_text())
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("L9_") and k not in ("PORT", "HOST")
    }
    # Exactly the contract's inputs; no action-surface or idempotency variable is supplied.
    values = {
        "L9_STATE_MONGO_URI": "mongodb://127.0.0.1:1",
        "L9_STATE_MONGO_DATABASE": "state",
        "L9_STATE_CURSOR_SECRET": "k" * 32,
    }
    env.update(
        {e["name"]: values[e["name"]] for e in contract["environment"]["required"]}
    )
    security = contract["gate_ingress_security"]
    env.update({e["name"]: e["value"] for e in security["required"]})
    env[security["signing_key_one_of"][0]["name"]] = "s" * 40
    env.update(PYTHONPATH=str(out / "src"), HEALTH_PATH=contract["health"]["path"])
    result = subprocess.run(
        [_RUNTIME, "-W", "ignore", "-c", _START],
        capture_output=True,
        text=True,
        env=env,
        cwd=out,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    observed = json.loads(result.stdout.strip().splitlines()[-1])
    assert observed["registered"] == sorted(contract["actions"]["allowed"])
    assert (observed["health"], observed["status"]) == (200, "healthy")
