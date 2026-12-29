"""Birth-ready node package: the product-determined files a born node repository needs.

CANDIDATE PLUMBING (campaign L9-NODE-PIPELINE-01, lane P3; ADR-0004). The admitted binding catalog
names no target for these artifacts, so they are rendered under the compiler-local candidate
binding ``l9.binding/node-birth-package@1`` and recorded ``candidate_not_admitted``. Nothing here
writes product behavior and nothing is guessed: every value is copied from the RepositorySpec, the
ProductManifest, the validated ImplementationIR or the python-gate-node lowering, and a coordinate
those inputs do not declare is a typed Unknown naming it (the artifact it would determine is not
emitted), never a default.

Core-owned files (``.l9/repo-workflow.json``, ``Makefile``, ``requirements-ci.txt``, tool configs)
are never emitted: Core's ``tools.l9_repo stamp`` writes them at birth.

Emitted, each only when fully determined:

* ``Repo.mk`` - the four Repository Execution V2 leaves, from the node distribution's carried
  extras, the declared ``dev`` requirements, the declared source and test roots that hold Python and
  the RepositorySpec's declared ``commands.validate``;
* ``.l9/ci.json`` - ``l9.ci-consumer/v1`` with ``product_kind`` from the resolved ProductManifest;
* ``src/<package>/asgi.py`` - rendered by ``python_node`` from the declared ``node_runtime`` block;
* ``.l9/node-runtime.json`` - the machine-readable runtime environment contract;
* ``.l9/gate-registration.json`` - the Gate registration manifest, as data;
* ``.l9/architecture.yaml`` - ``l9.architecture-spec/v1``: the repository coordinate, the role
  of the product kind, and the authority files this build actually read;
* ``.l9/ownership.yaml`` - ``l9.ownership-spec/v1``: what the product repository owns, as its
  RepositorySpec declares it, versus its upstream owners;
* ``.l9/repo-contracts.json`` - ``l9.repo-contracts/v1``: the index of every contract file above,
  plus ``compiled_documents`` (``{path, sha256}``) when the root documents are compiled;
* ``README.md``, ``AGENTS.md``, ``llm.txt``, ``ARCHITECTURE.md`` - the node's root documents,
  compiled from these same inputs by :mod:`.node_docs` (ADR-0005, superseding ADR-0004's
  "AGENTS.md is product-authored prose").

The deploy artifacts (``.l9/deployment.yaml``, ``Dockerfile``) are emitted by :mod:`.node_deploy`
(ADR-0009) against the pinned l9-deploy ``l9.deployment-profile/v2`` schema and the candidate
``l9.binding/python-gate-node-image@1``, each only when fully determined.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.canonical import digest_bytes
from ..engine.errors import AmbiguousSemantics, UnresolvedReference
from ..repo_contracts import (
    REPO_CONTRACTS_FILE,
    REPO_CONTRACTS_SCHEMA,
    TOOLING_PROFILES,
    compiled_document_entries,
    contract_entries,
)
from .declared_shapes import says_nothing
from .node_distribution import requirement_module
from .node_docs import (
    COMPILED_DOCUMENT_FILES,
    COMPILED_DOCUMENT_TARGET,
    NODE_BIRTH_BINDING,
    binding_unresolved_reason,
    cited_binding,
    render_compiled_document,
)
from .product_authored_source import root_grammar_violations
from .python_node import (
    _is_identifier,
    _parse,
    _top_level,
    misread_names,
    module_for_source,
    split_coordinate,
)
from .repository_operations import argv_from_command

NODE_RUNTIME_SCHEMA = "l9.node-runtime/v1"
RUNTIME_CONTRACT_SCHEMA = "l9.node-runtime-contract/v1"
GATE_REGISTRATION_SCHEMA = "l9.gate-registration-manifest/v1"
CI_CONSUMER_SCHEMA = "l9.ci-consumer/v1"
CANDIDATE = "candidate_not_admitted"

REPO_MK_FILE = "Repo.mk"
CI_FILE = ".l9/ci.json"
RUNTIME_CONTRACT_FILE = ".l9/node-runtime.json"
GATE_REGISTRATION_FILE = ".l9/gate-registration.json"
ARCHITECTURE_FILE = ".l9/architecture.yaml"
OWNERSHIP_FILE = ".l9/ownership.yaml"
ARCHITECTURE_SCHEMA = "l9.architecture-spec/v1"
OWNERSHIP_SCHEMA = "l9.ownership-spec/v1"
GENERATOR = "l9-semantic-compiler"
# The repository role of a resolved ProductManifest kind. Only kinds a node-build realizes are
# listed; any other kind is a typed Unknown, never a guessed role. No admitted record determines a
# repository role for a non-node kind (product_kinds.yaml carries none, and repository_classes.yaml
# forbids inferring a repository class from a product kind), so none is listed for one.
REPOSITORY_ROLE_BY_KIND = {"node": "l9-product-node"}
# The ProductManifest gate that says the declared kind resolved against the admitted ProductKind
# catalog. A resolved kind with no determined role keeps its architecture file, role omitted.
PRODUCT_KIND_GATE = "product_kind_resolved"
ASGI_FACTORY = "build_app"
REPO_TARGET = "repo-mk"

# Facts of the composition target ``gate_sdk_node_app_factory`` (python-gate-node@1): the
# constellation-node-sdk ``create_node_app`` routes and the ``get_runtime_config`` port default.
# They are binding-mechanism facts, like the SDK symbols python_node imports, not product facts.
SDK_HEALTH_PATH = "/v1/health"
SDK_READY_PATH = "/v1/ready"
SDK_PORT_ENV = "PORT"
SDK_PORT_DEFAULT = 8000
SDK_NODE_NAME_ENV = "L9_NODE_NAME"
SDK_REQUIRE_SIGNATURE_ENV = "L9_REQUIRE_SIGNATURE"
SDK_VERIFYING_KEYS_ENV = "L9_VERIFYING_KEYS_JSON"
SDK_HOST_ENV = "HOST"
# Core-owned file the Repo.mk setup leaf installs from (Core's ACTIVATION.md template).
CORE_REQUIREMENTS = "requirements-ci.txt"
# Files Core's ``tools.l9_repo stamp`` writes at birth; this package never emits them.
CORE_OWNED_FILES = (".l9/repo-workflow.json", CORE_REQUIREMENTS, "Makefile")

_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
_EXTERNAL = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*$"
)
_REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.][A-Za-z0-9_.-]*$")
_ENCODINGS = frozenset({"utf-8"})
_PYTHON_COMMANDS = frozenset({"python", "python3"})


def _refuse(message: str, field: str, **diagnostics: Any) -> UnresolvedReference:
    return UnresolvedReference(message, diagnostics={"field": field, **diagnostics})


# ─────────────────────────────────────────────────────────────────────────────
# node_runtime: declared construction of the inbound implementation and its adapters
# ─────────────────────────────────────────────────────────────────────────────


def _value(raw: Any, field: str, known: set[str]) -> dict[str, Any]:
    """One declared argument: ``{ref}``, ``{env[, secret][, encoding]}`` or ``{value}``."""
    if not isinstance(raw, Mapping) or len(set(raw) & {"ref", "env", "value"}) != 1:
        raise _refuse("argument must declare exactly one of ref, env, value", field)
    if "ref" in raw:
        if set(raw) != {"ref"} or raw["ref"] not in known:
            raise _refuse(
                "argument refers to no earlier declared object", field, ref=raw["ref"]
            )
        return {"ref": raw["ref"]}
    if "value" in raw:
        value = raw["value"]
        if set(raw) != {"value"} or not (
            value is None or isinstance(value, (str, int, bool))
        ):
            raise _refuse("literal argument must be a scalar", field)
        return {"value": value}
    extra = set(raw) - {"env", "secret", "encoding"}
    name = raw["env"]
    if extra or not isinstance(name, str) or not _ENV_NAME.fullmatch(name):
        raise _refuse("env argument must name an UPPER_SNAKE variable", field, env=name)
    secret = raw.get("secret", False)
    encoding = raw.get("encoding")
    if not isinstance(secret, bool) or (
        encoding is not None and encoding not in _ENCODINGS
    ):
        raise _refuse(
            "env argument secret must be a bool and encoding one of "
            + ", ".join(sorted(_ENCODINGS)),
            field,
        )
    return {"env": name, "secret": secret, "encoding": encoding}


def _product_tops(repo_root: Path, roots: Sequence[Any]) -> set[str]:
    tops: set[str] = set()
    for root in roots:
        if not isinstance(root, str):
            continue
        base = repo_root / root
        if base.is_dir():
            tops.update(
                p.stem if p.suffix == ".py" else p.name
                for p in base.iterdir()
                if p.suffix == ".py" or (p / "__init__.py").is_file()
            )
    return tops


def _generic(definition: ast.AST) -> bool:
    """Whether what *definition* constructs may leave a type parameter unsolved.

    A class is generic only through its own type parameters or a subscripted base, and a function
    can return such an object only through its own type parameters or a subscripted return type.
    """
    if isinstance(definition, ast.ClassDef):
        declared: list[ast.expr | None] = [*definition.bases]
    elif isinstance(definition, ast.FunctionDef):
        declared = [definition.returns]
    else:
        return True
    # A quoted annotation is subscripted in its text.
    return bool(getattr(definition, "type_params", None)) or any(
        isinstance(node, ast.Subscript)
        or (isinstance(node, ast.Constant) and "[" in str(node.value))
        for expression in declared
        if expression is not None
        for node in ast.walk(expression)
    )


def _callable(
    call: Any,
    field: str,
    *,
    repo_root: Path,
    roots: Sequence[Any],
    module_of: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """A product coordinate ``<path>::<Symbol>`` (verified by AST) or an external ``<module>:<attr>``."""
    if not isinstance(call, str):
        raise _refuse("call must be a string coordinate", field)
    path, symbol = split_coordinate(call)
    if symbol is not None:
        if not _is_identifier(symbol):
            raise _refuse("call symbol is not a Python identifier", field, call=call)
        found = _top_level(_parse(repo_root, path), symbol)
        if len(found) != 1 or isinstance(found[0], ast.AsyncFunctionDef):
            raise _refuse(
                "call does not name exactly one top-level class or function",
                field,
                call=call,
            )
        return {
            "kind": "product",
            "coordinate": call,
            "path": path,
            "module": module_for_source(path, repo_root, roots)
            if module_of is None
            else module_of(path),
            "symbol": symbol,
            **({"generic": True} if _generic(found[0]) else {}),
        }
    if not _EXTERNAL.fullmatch(call):
        raise _refuse(
            "call is neither <path>::<Symbol> nor <module>:<attr>", field, call=call
        )
    module, _, attr = call.partition(":")
    if module.split(".")[0] in _product_tops(repo_root, roots):
        raise _refuse(
            "a product module must be named by its <path>::<Symbol> coordinate",
            field,
            call=call,
        )
    return {"kind": "external", "coordinate": call, "module": module, "symbol": attr}


def resolve_node_runtime(
    repository: Mapping[str, Any],
    ir: Mapping[str, Any],
    inbound: Sequence[Mapping[str, Any]],
    *,
    repo_root: Path,
    implementation_roots: Sequence[Any],
    behavior_ports: Sequence[str] | None = None,
    module_of: Callable[[str], str] | None = None,
    generated_ports: Collection[str] = (),
) -> dict | None:
    """The validated construction graph, or ``None`` when ``node_runtime`` is not declared.

    *behavior_ports* names the outbound ports generated behavior calls, or is None for a node without
    any. The object that realizes such a port is a root: it is injected at the composition root.
    *module_of* names the module of a source path where the packages are declared by the RepositorySpec's
    packaging and not found under *implementation_roots*. *generated_ports* are the outbound ports the
    composition root constructs a generated adapter for, so the graph constructs none for them.
    """
    declared = repository.get("node_runtime")
    if declared is None:
        return None
    if (
        not isinstance(declared, Mapping)
        or declared.get("schema") != NODE_RUNTIME_SCHEMA
    ):
        raise _refuse(
            f"node_runtime must declare schema {NODE_RUNTIME_SCHEMA}",
            "node_runtime.schema",
        )
    raw_objects = declared.get("objects")
    if not isinstance(raw_objects, list) or (
        not raw_objects and behavior_ports is None
    ):
        raise _refuse("node_runtime declares no objects", "node_runtime.objects")
    adapters = {a["adapter_ref"]: a for a in ir["adapters"]}
    objects: list[dict[str, Any]] = []
    known: set[str] = set()
    for index, raw in enumerate(raw_objects):
        field = f"node_runtime.objects[{index}]"
        if not isinstance(raw, Mapping) or set(raw) - {
            "id",
            "call",
            "adapter_ref",
            "args",
            "kwargs",
        }:
            raise _refuse("object declares unknown fields", field)
        obj_id = raw.get("id")
        misread = misread_names([obj_id])
        if misread:
            raise _refuse(
                "object id is a name Python would read as another",
                f"{field}.id",
                read_as=misread,
            )
        if not _is_identifier(obj_id) or obj_id in known:
            raise _refuse("object id must be a unique identifier", f"{field}.id")
        target = _callable(
            raw.get("call"),
            f"{field}.call",
            repo_root=repo_root,
            roots=implementation_roots,
            module_of=module_of,
        )
        adapter_ref = raw.get("adapter_ref")
        if adapter_ref is not None:
            adapter = (
                adapters.get(adapter_ref) if isinstance(adapter_ref, str) else None
            )
            if adapter is None or adapter.get("disposition") != "bound":
                raise _refuse(
                    "adapter_ref is not a bound ImplementationIR adapter",
                    f"{field}.adapter_ref",
                    adapter_ref=adapter_ref,
                )
            adapter_path, _ = split_coordinate(adapter["implementation_ref"])
            if target["kind"] != "product" or target["path"] != adapter_path:
                raise _refuse(
                    "call is not in the adapter's declared implementation source",
                    f"{field}.call",
                    adapter_ref=adapter_ref,
                    implementation_ref=adapter["implementation_ref"],
                )
            # Exact implementation binding: the constructed callable IS the adapter's declared
            # implementation, symbol included. Matching only the source file would let a graph
            # declare one adapter and construct a different callable that happens to live beside
            # it, so substitution could be reported in metadata while the target never changed.
            # A product that wants another factory declares another adapter for the port; it does
            # not get to reach a different symbol through this one.
            _, adapter_symbol = split_coordinate(adapter["implementation_ref"])
            if adapter_symbol is not None and target["symbol"] != adapter_symbol:
                raise _refuse(
                    "call is not the adapter's declared implementation symbol",
                    f"{field}.call",
                    adapter_ref=adapter_ref,
                    implementation_ref=adapter["implementation_ref"],
                    call=target["coordinate"],
                )
        args, kwargs = raw.get("args"), raw.get("kwargs")
        args = [] if says_nothing(args) else args
        kwargs = {} if says_nothing(kwargs) else kwargs
        if not isinstance(args, list) or not isinstance(kwargs, Mapping):
            raise _refuse("args must be a list and kwargs a mapping", field)
        misread = misread_names(kwargs)
        if misread:
            raise _refuse(
                "a kwargs key is a name Python would read as another",
                f"{field}.kwargs",
                read_as=misread,
            )
        if not all(_is_identifier(k) for k in kwargs):
            raise _refuse("kwargs keys must be identifiers", f"{field}.kwargs")
        objects.append(
            {
                "id": obj_id,
                **target,
                "adapter_ref": adapter_ref,
                "realizes_port_ref": adapters[adapter_ref]["realizes_port_ref"]
                if adapter_ref
                else None,
                "args": [
                    _value(v, f"{field}.args[{i}]", known) for i, v in enumerate(args)
                ],
                "kwargs": [
                    [k, _value(kwargs[k], f"{field}.kwargs.{k}", known)]
                    for k in sorted(kwargs)
                ],
            }
        )
        known.add(str(obj_id))
    by_id = {o["id"]: o for o in objects}
    inbound_map = declared.get("inbound")
    if not isinstance(inbound_map, Mapping):
        raise _refuse(
            "node_runtime.inbound must map port_ref to object id",
            "node_runtime.inbound",
        )
    roots: list[str] = []
    for entry in inbound:
        obj_id = inbound_map.get(entry["port_ref"])
        obj = by_id.get(obj_id) if isinstance(obj_id, str) else None
        if obj is None or obj.get("coordinate") != entry["implementation_ref"]:
            raise _refuse(
                "inbound port is not constructed by an object calling its implementation_ref",
                "node_runtime.inbound",
                port_ref=entry["port_ref"],
                implementation_ref=entry["implementation_ref"],
            )
        roots.append(obj["id"])
    extra_inbound = sorted(set(inbound_map) - {e["port_ref"] for e in inbound})
    if extra_inbound:
        raise _refuse(
            "node_runtime.inbound names ports with no bound inbound registration",
            "node_runtime.inbound",
            port_refs=extra_inbound,
        )
    # An optional lifecycle object is a second root: it is constructed and handed to the app's
    # lifespan, which runs its startup before the node reports readiness. The compiler knows only
    # that the object satisfies the SDK's hook protocol; what it does is the product's business.
    lifecycle: str | None = None
    raw_lifecycle = declared.get("lifecycle")
    if raw_lifecycle is not None:
        if (
            not isinstance(raw_lifecycle, Mapping)
            or set(raw_lifecycle) != {"ref"}
            or not isinstance(raw_lifecycle.get("ref"), str)
        ):
            raise _refuse(
                "node_runtime.lifecycle must declare exactly {ref: <object id>}",
                "node_runtime.lifecycle",
            )
        lifecycle = str(raw_lifecycle["ref"])
        if lifecycle not in by_id:
            raise _refuse(
                "node_runtime.lifecycle names an object the graph does not declare",
                "node_runtime.lifecycle",
                ref=lifecycle,
            )
    injected: list[list[str]] = []
    for port_ref in behavior_ports or []:
        realizing = [o["id"] for o in objects if o["realizes_port_ref"] == port_ref]
        if len(realizing) != 1:
            raise (AmbiguousSemantics if realizing else UnresolvedReference)(
                "a port that generated behavior calls needs exactly one constructed adapter",
                diagnostics={
                    "field": "node_runtime.objects",
                    "port_ref": port_ref,
                    "objects": realizing,
                },
            )
        injected.append([port_ref, realizing[0]])
    # Every declared object is reachable from an inbound, behavior-port or lifecycle root: nothing is
    # constructed unused.
    reachable: set[str] = set()
    pending = [
        *roots,
        *(obj_id for _, obj_id in injected),
        *([lifecycle] if lifecycle else []),
    ]
    while pending:
        current = pending.pop()
        if current in reachable:
            continue
        reachable.add(current)
        obj = by_id[current]
        pending += [a["ref"] for a in obj["args"] if "ref" in a]
        pending += [v["ref"] for _, v in obj["kwargs"] if "ref" in v]
    unused = sorted(set(by_id) - reachable)
    if unused:
        raise _refuse(
            "declared objects are never used", "node_runtime.objects", unused=unused
        )
    # Every required, bound outbound port is realized by exactly one constructed adapter.
    for port in ir["ports"]:
        if port["direction"] != "outbound" or port.get("disposition") != "bound":
            continue
        if port["port_ref"] in generated_ports:
            continue
        realizing = [
            o["id"] for o in objects if o["realizes_port_ref"] == port["port_ref"]
        ]
        if port.get("required") and len(realizing) != 1:
            raise (AmbiguousSemantics if realizing else UnresolvedReference)(
                "a required outbound port needs exactly one constructed adapter",
                diagnostics={
                    "field": "node_runtime.objects",
                    "port_ref": port["port_ref"],
                    "objects": realizing,
                },
            )
    env: dict[str, dict[str, Any]] = {}
    for obj in objects:
        for value in [*obj["args"], *(v for _, v in obj["kwargs"])]:
            if "env" in value:
                prior = env.get(value["env"])
                record = {"name": value["env"], "secret": value["secret"]}
                if prior is not None and prior["secret"] != record["secret"]:
                    raise _refuse(
                        "one variable is declared both secret and not secret",
                        "node_runtime.objects",
                        env=value["env"],
                    )
                env.setdefault(value["env"], {**record, "consumed_by": []})
                env[value["env"]]["consumed_by"].append(obj["id"])
    return {
        "objects": objects,
        "inbound": roots,
        "lifecycle": lifecycle,
        "environment": [env[name] for name in sorted(env)],
        **({"behavior_ports": injected} if injected else {}),
    }


def runtime_seeds(runtime: Mapping[str, Any] | None) -> list[str]:
    """Product coordinates the generated entrypoint imports: extra seeds of the bound closure."""
    if runtime is None:
        return []
    return sorted(
        {o["coordinate"] for o in runtime["objects"] if o["kind"] == "product"}
    )


# ─────────────────────────────────────────────────────────────────────────────
# Repo.mk, .l9/ci.json, runtime contract, Gate registration manifest
# ─────────────────────────────────────────────────────────────────────────────


def _unknown(field: str, reason: str, blocks: str) -> dict[str, str]:
    return {"field": field, "reason": reason, "blocks": blocks}


_TYPED_ROOT_GROUPS = ("implementation_roots", "validation_roots")
_TYPED_SUFFIXES = frozenset({".py", ".pyi"})
_MYPY_SKIPPED = frozenset({"__pycache__", "node_modules", "site-packages"})
DEV_EXTRA = "dev"


def _mypy_reads(path: PurePosixPath) -> bool:
    """Whether mypy looks at *path* when it walks a directory above it.

    mypy skips the names in :data:`_MYPY_SKIPPED` and every name with a leading dot, and Core's
    stamped ``mypy.ini`` excludes the top-level ``docs`` directory.
    """
    return path.parts[:1] != ("docs",) and not any(
        part in _MYPY_SKIPPED or part.startswith(".") for part in path.parts
    )


def typed_roots(repository: Mapping[str, Any], repo_root: Path) -> list[str]:
    """The declared source and test roots mypy is run on, in declaration order.

    Core's stamped ``mypy.ini`` names no path and mypy reads no other configuration beside it, so
    the leaf must. A root is named only when mypy finds Python under it, because one root without
    any fails the whole check. An empty directory and an absent one are therefore the same, as they
    are to git. A root that mypy reaches through another declared root is left to the outer one,
    since mypy refuses a module it finds twice.
    """
    structure = repository.get("repository_structure") or {}
    problems = root_grammar_violations(structure)
    if problems:
        raise _refuse(
            "declared roots are not repository-relative directories",
            "repository_structure",
            problems=problems,
        )
    declared = dict.fromkeys(
        PurePosixPath(root)
        for group in _TYPED_ROOT_GROUPS
        for root in structure.get(group) or []
    )

    def holds_python(root: PurePosixPath) -> bool:
        return root.parts[:1] != ("docs",) and any(
            found.suffix in _TYPED_SUFFIXES
            and found.is_file()
            and _mypy_reads(PurePosixPath(found.relative_to(repo_root / root)))
            for found in (repo_root / root).rglob("*")
        )

    def reached(root: PurePosixPath) -> bool:
        return any(
            outer in root.parents and _mypy_reads(root.relative_to(outer))
            for outer in declared
        )

    return [r.as_posix() for r in declared if holds_python(r) and not reached(r)]


def repo_mk(
    repository: Mapping[str, Any],
    distribution: Mapping[str, Any],
    *,
    repo_root: Path,
    package: str,
    entrypoint: bool,
    product_kind: Any = "node",
) -> tuple[dict | None, list[dict]]:
    """The four make-v1 leaves, or ``None`` and the Unknowns that keep a leaf undetermined.

    The leaves are the same for every product kind. A kind other than ``node`` installs its one
    declared distribution, with its ``dev`` extra when it declares one; imports its package instead
    of a node entrypoint; and cites no node binding: the payload carries the binding line
    :func:`render_repo_mk` prints. A node installs the extras its node distribution carries, which is
    its owner's declaration, and beside it the requirements the product declares as ``dev``: the
    repository's checks need those tools and the shipped distribution does not carry them.
    """
    node = product_kind == "node"
    unknowns: list[dict] = []
    record = (distribution.get("pyproject") or {}) if distribution else {}
    if not record:
        unknowns.append(
            _unknown(
                "packaging.node_distribution" if node else "packaging",
                f"the {'node' if node else 'product'} declares no installable distribution, so "
                "repo-setup has nothing to install",
                REPO_MK_FILE,
            )
        )
    command = (repository.get("commands") or {}).get("validate")
    test_args: list[str] | None = None
    if command is None:
        unknowns.append(
            _unknown(
                "commands.validate", "no validation command is declared", REPO_MK_FILE
            )
        )
    else:
        argv = argv_from_command(command)
        if argv[0] not in _PYTHON_COMMANDS or len(argv) < 2:
            raise _refuse(
                "commands.validate must be a 'python <args>' command for the python repo class",
                "commands.validate",
                command=command,
            )
        test_args = argv[1:]
    roots = typed_roots(repository, repo_root)
    if not roots:
        unknowns.append(
            _unknown(
                "repository_structure.implementation_roots",
                "no declared source or test root holds Python, so repo-check has nothing to "
                "type-check",
                REPO_MK_FILE,
            )
        )
    if unknowns or test_args is None:
        return None, unknowns
    packaging = repository.get("packaging") or {}
    groups = packaging.get("optional_dependencies") or {}
    tools: list[str] = []
    if node:
        extras = sorted((packaging.get("node_distribution") or {}).get("extras") or [])
        if DEV_EXTRA not in extras:
            tools = list(groups.get(DEV_EXTRA) or [])
            for tool in tools:
                requirement_module(tool)  # refuses what is no requirement
    else:
        extras = [DEV_EXTRA] if DEV_EXTRA in groups else []
    target = "." + (f"[{','.join(extras)}]" if extras else "")
    validate_module = f"{package}.asgi" if entrypoint else package
    return {
        **({} if node else {"binding": cited_binding(product_kind)}),
        "leaves": [
            {
                "name": "repo-setup",
                "help": "Install the node distribution with its carried extras, the declared dev tools and the Core-pinned toolchain"
                if node
                else "Install the declared distribution and the Core-pinned toolchain",
                "recipes": [
                    [
                        "-m",
                        "pip",
                        "install",
                        "-e",
                        target,
                        *tools,
                        "-r",
                        CORE_REQUIREMENTS,
                    ]
                ],
            },
            {
                "name": "repo-validate",
                "help": "Import the generated node entrypoint and its whole composition graph (no mutation)"
                if node
                else "Import the declared import package (no mutation)",
                "recipes": [
                    [
                        "-c",
                        f'import importlib; importlib.import_module("{validate_module}")',
                    ]
                ],
            },
            {
                "name": "repo-check",
                "help": "Static checks: ruff check, ruff format --check, mypy",
                "recipes": [
                    ["-m", "ruff", "check", "."],
                    ["-m", "ruff", "format", "--check", "."],
                    ["-m", "mypy", "--", *roots],
                ],
            },
            {
                "name": "repo-test",
                "help": "The declared repository validation command (RepositorySpec commands.validate)",
                "recipes": [test_args],
            },
        ],
    }, []


def ci_consumer(product_kind: Any) -> dict:
    if product_kind not in ("node", "dependency", "service"):
        raise _refuse(
            "resolved ProductManifest kind is not a CI consumer product_kind",
            "product.kind",
            kind=product_kind,
        )
    # python-gate-node@1 realizes a Python package, so the repo class is python by binding. So does
    # a dependency binding with the python target technology, the only one a package build accepts.
    # l9-ci-core accepts a service since its #806. No admitted binding builds one yet, so none gets
    # here; a service binding of another technology must decide the repo class itself.
    return {
        "schema": CI_CONSUMER_SCHEMA,
        "repo_class": "python",
        "product_kind": product_kind,
        "waiver_refs": [],
    }


def runtime_contract(payload: Mapping[str, Any], runtime: Mapping[str, Any]) -> dict:
    package = payload["package"]
    return {
        "schema": RUNTIME_CONTRACT_SCHEMA,
        "product_ref": payload["product_ref"],
        "authority_status": CANDIDATE,
        "binding": NODE_BIRTH_BINDING,
        "implementation_ir_digest": payload["implementation_ir_digest"],
        "asgi": {"module": f"{package}.asgi", "factory": ASGI_FACTORY},
        "environment": {
            "required": [dict(e) for e in runtime["environment"]],
            "runtime_assigned": [
                {
                    "name": SDK_NODE_NAME_ENV,
                    "reason": "identity.dimensions.runtime is dynamic and assigned per running "
                    "realization; it is not a static product fact",
                }
            ],
        },
        "actions": {
            "allowed": list(payload["actions"]),
            "require_idempotency": list(payload["consequential_actions"]),
            "forbidden": list(payload["forbidden_actions"]),
            "enforced_by": f"{package}.composition.runtime_config",
        },
        "health": {"path": SDK_HEALTH_PATH, "readiness_path": SDK_READY_PATH},
        "port": {"env": SDK_PORT_ENV, "default": SDK_PORT_DEFAULT},
        # Present only when the product declares a startup object: the lifespan runs it before the
        # node reports ready, and a failure there means the process never serves traffic.
        **(
            {
                "lifecycle": {
                    "object": runtime["lifecycle"],
                    "runs": "startup before readiness; shutdown on stop",
                    "on_failure": "the ASGI lifespan aborts and the node never becomes ready",
                }
            }
            if runtime.get("lifecycle")
            else {}
        ),
        # The SDK lifespan preflight fails closed on unsigned Gate-only ingress outside dev mode.
        # Signing material is chassis/Gate trust configuration provisioned per environment; the
        # generated code never sets or defaults it.
        "gate_ingress_security": {
            "provisioned_by": "deployment_environment",
            "required": [{"name": SDK_REQUIRE_SIGNATURE_ENV, "value": "true"}],
            "signing_key_one_of": [
                {"algorithm": "hmac-sha256", "name": "L9_SIGNING_KEY", "secret": True},
                {
                    "algorithm": "ed25519",
                    "name": "L9_SIGNING_PRIVATE_KEY",
                    "secret": True,
                },
            ],
            "algorithm_env": "L9_SIGNING_ALGORITHM",
            "verifying_keys": {"name": SDK_VERIFYING_KEYS_ENV, "secret": False},
        },
        # Gate SDK runtime config: HOST defaults to loopback; a container must bind all interfaces.
        "bind": {"env": SDK_HOST_ENV, "container_value": "0.0.0.0"},  # nosec B104
    }


def gate_registration(payload: Mapping[str, Any], owner: Any) -> dict:
    if not isinstance(owner, str) or not owner:
        raise _refuse(
            "product identity declares no semantic owner", "identity.semantic_owner"
        )
    return {
        "schema": GATE_REGISTRATION_SCHEMA,
        "product_ref": payload["product_ref"],
        "authority_status": CANDIDATE,
        "binding": NODE_BIRTH_BINDING,
        "owner": owner,
        "supported_actions": list(payload["actions"]),
        "idempotency_required_actions": list(payload["consequential_actions"]),
        "forbidden_actions": list(payload["forbidden_actions"]),
        "health_endpoint": SDK_HEALTH_PATH,
        "unknowns": [
            _unknown(
                "node_id",
                "identity.dimensions.constellation is established by Gate runtime admission, "
                "not authored as a static product fact",
                "registration node identity",
            ),
            _unknown(
                "internal_url",
                "per-environment deployment input, not product-determined",
                "registration routing address",
            ),
        ],
    }


def render_repo_mk(payload: Mapping[str, Any]) -> bytes:
    """Render the make-v1 leaves; every recipe is ``$(PYTHON)`` plus shell-quoted arguments."""
    import shlex

    leaves = payload["leaves"]
    names = [leaf["name"] for leaf in leaves]
    binding = payload.get("binding", NODE_BIRTH_BINDING)
    lines = [
        f"# Generated by l9-semantic-compiler through {binding} ({CANDIDATE})."
        if binding == NODE_BIRTH_BINDING
        else f"# Generated by l9-semantic-compiler; repository binding: {binding} ({CANDIDATE}).",
        "# Repository Execution V2 leaves for the generated make-v1 facade. Derived; not semantic",
        "# authority. Do not edit: regenerate.",
        "PYTHON ?= python3",
        "",
        ".PHONY: " + " ".join(names),
    ]
    for leaf in leaves:
        lines += ["", f"{leaf['name']}: ## {leaf['help']}"]
        for args in leaf["recipes"]:
            if any(ch in a for a in args for ch in ("\n", "\r", "\0")):
                raise _refuse("recipe argument holds a line break", leaf["name"])
            quoted = " ".join(shlex.quote(a) for a in args).replace("$", "$$")
            lines.append(f"\t@$(PYTHON) {quoted}")
    return ("\n".join(lines) + "\n").encode("utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# Repository contracts: .l9/architecture.yaml, .l9/ownership.yaml, .l9/repo-contracts.json
# ─────────────────────────────────────────────────────────────────────────────

# Compiles the root documents from the sorted contract index: [(path, compiled-document payload)].
DocumentsFor = Callable[[list[dict[str, str]]], list[tuple[str, dict[str, Any]]]]

# The authority files a node-build reads, in the order the architecture spec lists them.
AUTHORITY_SOURCES = ("product_topology", "repository_spec", "workflow_spec")
AUTHORITY_LOCK = "authority_lock"


def repository_coordinate(
    repository: Mapping[str, Any], identity: Mapping[str, Any]
) -> str:
    """The ``<owner>/<name>`` coordinate the RepositorySpec declares as ``repository.id``.

    Refused when absent or malformed, and when the RepositorySpec's ``canonical_repository`` or the
    product identity's ``canonical_repository`` names a different repository.
    """
    declared = repository.get("repository")
    declared = declared if isinstance(declared, Mapping) else {}
    coordinate = declared.get("id")
    if not isinstance(coordinate, str) or not _REPOSITORY.fullmatch(coordinate):
        raise _refuse(
            "RepositorySpec declares no <owner>/<name> repository coordinate",
            "repository.id",
            repository_id=coordinate,
        )
    for field, other in (
        ("repository.canonical_repository", declared.get("canonical_repository")),
        ("identity.canonical_repository", identity.get("canonical_repository")),
    ):
        if other is not None and other != coordinate:
            raise AmbiguousSemantics(
                "declared repository coordinates disagree",
                diagnostics={"field": field, "repository_id": coordinate, field: other},
            )
    return coordinate


def authority_sources(
    paths: Mapping[str, Any], repo_root: Path
) -> tuple[dict[str, str], list[dict]]:
    """Repository-relative names of the input files the build read; Unknown when not determined."""
    root = repo_root.resolve()
    found: dict[str, str] = {}
    unknowns: list[dict] = []
    for name in (*AUTHORITY_SOURCES, AUTHORITY_LOCK):
        raw = paths.get(name)
        if raw is None:
            unknowns.append(
                _unknown(
                    f"authority.{name}",
                    "the input file path was not supplied to this build",
                    f"{ARCHITECTURE_FILE} product_semantics",
                )
            )
            continue
        try:
            found[name] = Path(raw).resolve().relative_to(root).as_posix()
        except ValueError:
            unknowns.append(
                _unknown(
                    f"authority.{name}",
                    "the input file lies outside the product repository root, so it has no "
                    "repository path",
                    f"{ARCHITECTURE_FILE} product_semantics",
                )
            )
    return found, unknowns


def upstream_authority(lock: Mapping[str, Any]) -> str | None:
    """The source repository of the authority lock (``authority.repository``), when declared."""
    authority = lock.get("authority")
    repository = authority.get("repository") if isinstance(authority, Mapping) else None
    return (
        repository
        if isinstance(repository, str) and _REPOSITORY.fullmatch(repository)
        else None
    )


def _declared_ownership(
    repository: Mapping[str, Any],
) -> tuple[dict[str, list[str]], list[dict]]:
    """RepositorySpec ``ownership.owns`` / ``ownership.does_not_own``; each absent one is Unknown."""
    declared = repository.get("ownership")
    if declared is None:
        declared = {}
    if not isinstance(declared, Mapping):
        raise _refuse("ownership must be a mapping", "ownership")
    result: dict[str, list[str]] = {}
    unknowns: list[dict] = []
    for key, blocks in (
        ("owns", f"{ARCHITECTURE_FILE} boundaries.owns, {OWNERSHIP_FILE} product_owns"),
        (
            "does_not_own",
            f"{ARCHITECTURE_FILE} boundaries.does_not_own, "
            f"{OWNERSHIP_FILE} product_does_not_own",
        ),
    ):
        values = declared.get(key)
        if values is None:
            unknowns.append(
                _unknown(
                    f"ownership.{key}",
                    f"the RepositorySpec declares no ownership.{key}",
                    blocks,
                )
            )
            continue
        if not isinstance(values, list) or not all(
            isinstance(v, str) and v for v in values
        ):
            raise _refuse(
                f"ownership.{key} must be a list of non-empty strings",
                f"ownership.{key}",
            )
        if len(set(values)) != len(values):
            raise _refuse(f"ownership.{key} lists an entry twice", f"ownership.{key}")
        result[key] = list(values)
    overlap = sorted(set(result.get("owns", ())) & set(result.get("does_not_own", ())))
    if overlap:
        raise AmbiguousSemantics(
            "ownership both owns and does not own an entry",
            diagnostics={"field": "ownership", "entries": overlap},
        )
    return result, unknowns


def _provenance(kind: Any) -> dict[str, str]:
    provenance = {
        "generated_by": GENERATOR,
        "binding": cited_binding(kind),
        "authority_status": CANDIDATE,
    }
    if kind != "node":
        provenance["binding_unresolved_reason"] = binding_unresolved_reason(kind)
    return provenance


def _product_ref(repository: Mapping[str, Any], manifest: Mapping[str, Any]) -> str:
    product_ref = (manifest.get("product") or {}).get("id")
    bound = (repository.get("product_binding") or {}).get("product_ref")
    if not isinstance(product_ref, str) or bound != product_ref:
        raise AmbiguousSemantics(
            "RepositorySpec product_binding.product_ref does not name the compiled product",
            diagnostics={
                "field": "product_binding.product_ref",
                "product_ref": product_ref,
                "bound": bound,
            },
        )
    return product_ref


# Agent instructions (RG-05): every product repository's CLAUDE.md, projected through the
# compiler-local binding the self-host repository already uses. The binding reads the product
# through the product-neutral source alias ``$product`` (the resolved ProductManifest) and the
# RepositorySpec as ``$root``; nothing here names a product.
AGENT_INSTRUCTIONS_FILE = "CLAUDE.md"
AGENT_INSTRUCTIONS_BINDING = "l9.binding/repository-agent-claude@1"
AGENT_INSTRUCTIONS_TARGET = "markdown"
PRODUCT_MANIFEST_REF_PREFIX = "l9.product-manifest/"


def agent_instructions(
    repository: Mapping[str, Any], manifest: Mapping[str, Any]
) -> tuple[dict | None, list[dict]]:
    """``CLAUDE.md`` through ``l9.binding/repository-agent-claude@1``, or ``None`` and its Unknown.

    The projection reads only the RepositorySpec (``$root``) and the resolved ProductManifest
    (``$product``). A value the binding selects and the inputs do not declare is an Unknown that
    withholds the file; it is never defaulted.
    """
    # Imported here: the engine and the projection pass import this module's renderer.
    from ..engine.canonical import normalize
    from ..engine.compiler import PRODUCT_SOURCE_ALIAS, SemanticCompiler
    from ..engine.models import Coordinate, SemanticIR
    from .bind import DEFAULT_BINDINGS_PATH, BindingRegistry
    from .projection import project_for_binding

    product_id = (manifest.get("product") or {}).get("id")
    manifest_digest = manifest.get("manifest_digest")
    if not isinstance(product_id, str) or not product_id:
        return None, [
            _unknown(
                "product.id",
                "the ProductManifest declares no product id",
                AGENT_INSTRUCTIONS_FILE,
            )
        ]
    if not isinstance(manifest_digest, str) or not manifest_digest:
        return None, [
            _unknown(
                "manifest_digest",
                "the ProductManifest carries no manifest digest",
                AGENT_INSTRUCTIONS_FILE,
            )
        ]
    validate = (repository.get("commands") or {}).get("validate")
    if not isinstance(validate, str) or not validate.strip():
        return None, [
            _unknown(
                "commands.validate",
                "the RepositorySpec declares no validation command",
                AGENT_INSTRUCTIONS_FILE,
            )
        ]
    binding = BindingRegistry(DEFAULT_BINDINGS_PATH).bindings[
        AGENT_INSTRUCTIONS_BINDING
    ]
    # Canonical form for hashing: YAML dates and datetimes become their ISO text.
    root = normalize(_iso_dates(dict(repository)))
    semantic_ir = SemanticIR(
        "l9.semantic-ir/v1",
        product_id,
        (Coordinate(PRODUCT_MANIFEST_REF_PREFIX + product_id, manifest_digest),),
        root,
    )
    payload = project_for_binding(
        semantic_ir,
        binding,
        sources={
            "$root": root,
            PRODUCT_SOURCE_ALIAS: normalize(_iso_dates(dict(manifest))),
        },
        compiler_version=SemanticCompiler.version,
    )
    return payload, []


def _iso_dates(value: Any) -> Any:
    """*value* with every ``date`` / ``datetime`` replaced by its ISO-8601 text, as YAML writes it."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {k: _iso_dates(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_iso_dates(v) for v in value]
    return value


def _kind_resolved(manifest: Mapping[str, Any], kind: Any) -> bool:
    """True when *kind* is a declared kind the manifest's gate resolved against the admitted catalog."""
    gate = manifest.get("resolved_manifest_gate")
    return (
        isinstance(kind, str)
        and bool(kind)
        and isinstance(gate, Mapping)
        and gate.get(PRODUCT_KIND_GATE) is True
    )


def architecture_spec(
    repository: Mapping[str, Any],
    manifest: Mapping[str, Any],
    *,
    coordinate: str,
    sources: Mapping[str, str],
    upstream: str | None,
) -> tuple[dict | None, list[dict]]:
    """``l9.architecture-spec/v1`` from declared inputs only, or ``None`` with the blocking Unknown.

    It is an index: it names the authority files and copies declared values; it restates no
    product meaning. A kind the manifest resolved against the admitted ProductKind catalog, but
    whose repository role no admitted record determines, keeps the file: the role is omitted and
    named as an Unknown, never defaulted. A kind that did not resolve withholds the file.
    """
    unknowns: list[dict] = []
    kind = (manifest.get("product") or {}).get("kind")
    role = REPOSITORY_ROLE_BY_KIND.get(kind) if isinstance(kind, str) else None
    if role is None and not _kind_resolved(manifest, kind):
        return None, [
            _unknown(
                "product.kind",
                f"no repository role is defined for product kind {kind!r}",
                ARCHITECTURE_FILE,
            )
        ]
    product_ref = _product_ref(repository, manifest)
    declared = repository.get("repository")
    status = declared.get("status") if isinstance(declared, Mapping) else None
    metadata: dict[str, Any] = {"repository": coordinate}
    if isinstance(status, str) and status:
        metadata["status"] = status
    else:
        unknowns.append(
            _unknown(
                "repository.status",
                "the RepositorySpec declares no repository status",
                f"{ARCHITECTURE_FILE} metadata.status",
            )
        )
    identity: dict[str, Any] = {}
    if role is not None:
        metadata["role"] = role
        identity["role"] = role
    else:
        unknowns.append(
            _unknown(
                "repository.role",
                f"no admitted record determines a repository role for product kind {kind!r}",
                f"{ARCHITECTURE_FILE} metadata.role, identity.role",
            )
        )
    summary = (repository.get("mission") or {}).get("summary")
    if isinstance(summary, str) and summary.strip():
        identity["description"] = " ".join(summary.split())
    else:
        unknowns.append(
            _unknown(
                "mission.summary",
                "the RepositorySpec declares no mission summary",
                f"{ARCHITECTURE_FILE} identity.description",
            )
        )
    semantics: dict[str, Any] = {
        "position": "product_owned",
        "product_ref": product_ref,
        "authority": {k: sources[k] for k in AUTHORITY_SOURCES if k in sources},
        "rule": "This file is derived from the authority files listed here and restates no "
        "product meaning. Where it and they disagree, they win.",
    }
    if upstream is not None:
        semantics["upstream_semantic_authority"] = upstream
    else:
        unknowns.append(
            _unknown(
                "authority_lock.authority.repository",
                "the authority lock declares no source repository",
                f"{ARCHITECTURE_FILE} upstream_semantic_authority",
            )
        )
    if AUTHORITY_LOCK in sources:
        semantics["derived_compiler_inputs"] = [sources[AUTHORITY_LOCK]]
    document: dict[str, Any] = {
        "schema": ARCHITECTURE_SCHEMA,
        "metadata": metadata,
        "product_semantics": semantics,
    }
    if identity:
        document["identity"] = identity
    ownership, ownership_unknowns = _declared_ownership(repository)
    unknowns += ownership_unknowns
    if ownership:
        document["boundaries"] = {key: ownership[key] for key in sorted(ownership)}
    document["provenance"] = _provenance(kind)
    return document, unknowns


def ownership_spec(
    repository: Mapping[str, Any],
    manifest: Mapping[str, Any],
    *,
    coordinate: str,
    upstream: str | None,
    derived_files: Sequence[str],
) -> dict:
    """``l9.ownership-spec/v1``: what the product repository owns versus its upstream owners.

    Unknowns are recorded by :func:`architecture_spec`, which reads the same declarations.
    """
    owner = (manifest.get("identity") or {}).get("semantic_owner")
    if not isinstance(owner, str) or not owner:
        raise _refuse(
            "product identity declares no semantic owner", "identity.semantic_owner"
        )
    document: dict[str, Any] = {
        "schema": OWNERSHIP_SCHEMA,
        "repository": coordinate,
        "product_ref": _product_ref(repository, manifest),
        "semantic_owner": owner,
    }
    ownership, _ = _declared_ownership(repository)
    for key, field in (
        ("owns", "product_owns"),
        ("does_not_own", "product_does_not_own"),
    ):
        if key in ownership:
            document[field] = ownership[key]
    upstream_owns: dict[str, str] = {"product_meaning": owner}
    if upstream is not None:
        upstream_owns["global_semantics"] = upstream
    document["upstream_owns"] = upstream_owns
    document["core_runtime_owns"] = sorted(CORE_OWNED_FILES)
    document["compiler_derived"] = sorted(derived_files)
    document["provenance"] = _provenance((manifest.get("product") or {}).get("kind"))
    return document


# ProductTopology distribution.artifact_forms token -> ecosystem. Exact tokens only: no admitted
# .github vocabulary maps artifact forms to ecosystems, so a token not listed here determines
# nothing (ADR-0006). `python_package` is the form State declares.
ECOSYSTEM_BY_ARTIFACT_FORM = {"python_package": "python"}
TOOLING_PROFILE_FIELD = "distribution.artifact_forms"


def tooling_profile(
    topology: Mapping[str, Any] | None,
) -> tuple[str | None, list[dict]]:
    """The node's tooling profile from its declared ecosystems, or ``None`` with the Unknown.

    Read only from the ProductTopology's ``distribution.artifact_forms``, never from file shapes
    in the source tree. ``python``, ``typescript`` or ``python+typescript`` (ecosystems sorted and
    joined). Undeclared, empty, malformed, or holding a token with no declared ecosystem: ``None``
    and a typed Unknown, so a consumer refuses rather than guesses.
    """
    blocks = f"{REPO_CONTRACTS_FILE} tooling_profile"
    distribution = (
        topology.get("distribution") if isinstance(topology, Mapping) else None
    )
    forms = (
        distribution.get("artifact_forms")
        if isinstance(distribution, Mapping)
        else None
    )
    if topology is None:
        reason = "the ProductTopology was not supplied to this build"
    elif not isinstance(forms, list) or not forms:
        reason = f"the ProductTopology declares no {TOOLING_PROFILE_FIELD}"
    elif not all(isinstance(f, str) for f in forms):
        reason = f"{TOOLING_PROFILE_FIELD} holds a non-string entry"
    else:
        unmapped = sorted({f for f in forms if f not in ECOSYSTEM_BY_ARTIFACT_FORM})
        if unmapped:
            reason = (
                f"{TOOLING_PROFILE_FIELD} declares {', '.join(unmapped)}, which names no "
                "declared ecosystem"
            )
        else:
            profile = "+".join(sorted({ECOSYSTEM_BY_ARTIFACT_FORM[f] for f in forms}))
            if profile not in TOOLING_PROFILES:  # defect in the table, never a fallback
                raise ValueError(f"unknown tooling profile {profile!r}")
            return profile, []
    return None, [_unknown(TOOLING_PROFILE_FIELD, reason, blocks)]


def repo_contracts(
    product_ref: str,
    contracts: Sequence[Mapping[str, str]],
    *,
    compiled_documents: Sequence[Mapping[str, str]] | None = None,
    profile: str | None = None,
    product_kind: Any,
) -> dict:
    """``l9.repo-contracts/v1``: the sorted index of contract files, including itself.

    With *compiled_documents* it also records the compiler-owned root documents as sorted
    ``{path, sha256}`` entries (ADR-0005), so a consumer can install them, refuse a differing copy
    and detect drift.
    """
    entries = [
        *contracts,
        {"path": REPO_CONTRACTS_FILE, "schema": REPO_CONTRACTS_SCHEMA},
    ]
    document: dict[str, Any] = {
        "schema": REPO_CONTRACTS_SCHEMA,
        "product_ref": product_ref,
        **_provenance(product_kind),
        "contracts": contract_entries(entries),
    }
    if compiled_documents is not None:
        document["compiled_documents"] = compiled_document_entries(compiled_documents)
    if profile is not None:
        document["tooling_profile"] = profile
    return document


def repository_contract_documents(
    repository: Mapping[str, Any],
    manifest: Mapping[str, Any],
    *,
    sources: Mapping[str, str],
    upstream: str | None,
    emitted: Sequence[tuple[str, str, Any]] = (),
    documents_for: DocumentsFor | None = None,
    topology: Mapping[str, Any] | None = None,
    agent_instructions_document: bool = False,
    compiled_document_files: Sequence[str] = COMPILED_DOCUMENT_FILES,
) -> tuple[list[tuple[str, str, dict]], list[dict]]:
    """The repository contracts as ``(path, target, body)`` documents, plus their Unknowns.

    The one builder both ``node-build`` (with the rest of the birth package as *emitted*) and the
    standalone ``repo-contracts`` command (nothing else emitted) use. Refuses an absent or
    ambiguous repository coordinate. ``.l9/ownership.yaml`` lists every emitted file as
    compiler-derived, and ``.l9/repo-contracts.json`` indexes every emitted file that declares a
    schema, itself included.

    *documents_for*, when given, compiles the node's root documents (ADR-0005): it is called with
    the sorted contract index and returns ``(path, compiled-document payload)`` pairs. Their bytes
    are rendered here, listed as compiler-derived in ``.l9/ownership.yaml`` and recorded with
    their digests under ``compiled_documents`` in ``.l9/repo-contracts.json``.

    *topology* (the ProductTopology payload) determines ``tooling_profile`` there (ADR-0006); when
    it does not, the field is omitted and the Unknown is returned.

    *agent_instructions_document* adds ``CLAUDE.md`` (:func:`agent_instructions`), listed as
    compiler-derived in ``.l9/ownership.yaml``. The caller decides; ``node-build`` does not ask for
    it, so a Node birth's outputs are unchanged.

    *compiled_document_files* names the documents *documents_for* compiles. It adds ``CLAUDE.md``
    when declared operating rules name it (ADR-0011); that document replaces the plain projection.
    """
    coordinate = repository_coordinate(repository, manifest.get("identity") or {})
    documents: list[tuple[str, str, Any]] = list(emitted)
    contracts: list[tuple[str, str, dict]] = []
    architecture, unknowns = architecture_spec(
        repository, manifest, coordinate=coordinate, sources=sources, upstream=upstream
    )
    if architecture is not None:
        contracts.append((ARCHITECTURE_FILE, "yaml", architecture))
    if (
        agent_instructions_document
        and AGENT_INSTRUCTIONS_FILE not in compiled_document_files
    ):
        instructions, instruction_unknowns = agent_instructions(repository, manifest)
        unknowns = [*unknowns, *instruction_unknowns]
        if instructions is not None:
            contracts.append(
                (AGENT_INSTRUCTIONS_FILE, AGENT_INSTRUCTIONS_TARGET, instructions)
            )
    derived = [path for path, _, _ in documents + contracts] + [
        OWNERSHIP_FILE,
        REPO_CONTRACTS_FILE,
    ]
    if documents_for is not None:
        derived += list(compiled_document_files)
    contracts.append(
        (
            OWNERSHIP_FILE,
            "yaml",
            ownership_spec(
                repository,
                manifest,
                coordinate=coordinate,
                upstream=upstream,
                derived_files=derived,
            ),
        )
    )
    indexed = [
        {"path": path, "schema": body["schema"]}
        for path, kind, body in documents + contracts
        if kind in ("json", "yaml")
        and isinstance(body, Mapping)
        and isinstance(body.get("schema"), str)
    ]
    product_ref = _product_ref(repository, manifest)
    profile, profile_unknowns = tooling_profile(topology)
    unknowns = [*unknowns, *profile_unknowns]
    compiled: list[tuple[str, str, Any]] = []
    if documents_for is not None:
        index = contract_entries(
            [*indexed, {"path": REPO_CONTRACTS_FILE, "schema": REPO_CONTRACTS_SCHEMA}]
        )
        compiled = [
            (path, COMPILED_DOCUMENT_TARGET, payload)
            for path, payload in documents_for(index)
        ]
        if sorted(path for path, _, _ in compiled) != sorted(compiled_document_files):
            raise ValueError(
                "documents_for must compile exactly "
                + ", ".join(compiled_document_files)
            )
    contracts.append(
        (
            REPO_CONTRACTS_FILE,
            "json",
            repo_contracts(
                product_ref,
                indexed,
                compiled_documents=[
                    {
                        "path": path,
                        "sha256": digest_bytes(render_compiled_document(payload)),
                    }
                    for path, _, payload in compiled
                ]
                if documents_for is not None
                else None,
                profile=profile,
                product_kind=(manifest.get("product") or {}).get("kind"),
            ),
        )
    )
    return contracts + compiled, unknowns
