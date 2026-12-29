"""The authentication boundary and the fixed HTTP side of l9.binding/python-http-service@1 (docs/adr/0030).

``fixtures/http-service`` holds byte copies from the Foundation at the current pin: its own suite of the boundary
(``ops/fixtures/compositional-realization/authentication-boundary.yaml``), every case of which runs here, and its
hand-written reading of the binding (``docs/candidates/compositional-realization/http_service_witness.py``). The
generated application must answer every request below as that reading does.
"""

from __future__ import annotations

import asyncio
import copy
import importlib.machinery
import importlib.util
import json
import types
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler import resources
from l9_semantic_compiler.passes import python_http_service as hs

FIXTURES = Path(__file__).parent / "fixtures/http-service"
SUITE = yaml.safe_load((FIXTURES / "authentication-boundary.yaml").read_text())
RUNTIME_NAME = "http_service_runtime.py.txt"
STATUSES = {
    "success": 200,
    "replay": 200,
    "refusal": 422,
    "unavailable": 503,
    "unknown": 500,
}


def _case(changes: dict[str, Any]) -> dict[str, Any]:
    case = copy.deepcopy(SUITE["base"])
    for path, value in changes.items():
        *parents, last = path.split("|")
        at: Any = case
        for key in parents:
            at = at[int(key) if isinstance(at, list) else key]
        at[int(last) if isinstance(at, list) else last] = copy.deepcopy(value)
    return case


@pytest.mark.parametrize(
    "entry", [*SUITE["positive"], *SUITE["negative"]], ids=lambda e: e["id"]
)
def test_the_foundation_s_own_boundary_cases(entry):
    case = _case(entry.get("set", {}))
    for document in case["documents"]:
        assert hs.boundary_problems(
            document, case["port_contracts"], case["authentication_refs"]
        ) == entry.get("codes", [])


# ── the fixed application ────────────────────────────────────────────────────


def _module(name: str, path: Path) -> types.ModuleType:
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _runtime() -> types.ModuleType:
    module = _module(
        "http_service_runtime", Path(resources.__file__).parent / RUNTIME_NAME
    )
    # The version of the installed distribution; none is installed here.
    module.version = lambda name: "0.3.0"  # type: ignore[attr-defined]
    return module


def _witness() -> types.ModuleType:
    return _module("http_service_witness", FIXTURES / "http_service_witness.py")


class Outcome:
    def __init__(self, outcome_class: str, value: Any) -> None:
        self.outcome_class, self.value = outcome_class, value


async def _echo(*, request: Any, ports: Any) -> Outcome:
    if request == "raise":
        raise RuntimeError("private detail")
    if request == "surrogate":
        return Outcome("success", "\ud800")
    if isinstance(request, dict) and "class" in request:
        return Outcome(request["class"], {"seen": request, "none": None})
    return Outcome("success", request)


class Port:
    async def ask(self) -> None: ...


class Hook:
    def __init__(self, log: list[str], name: str, fails: str = "") -> None:
        self.log, self.name, self.fails = log, name, fails

    async def startup(self) -> None:
        self.log.append(f"{self.name} up")
        if self.fails == "startup":
            raise RuntimeError("private detail")

    async def shutdown(self) -> None:
        self.log.append(f"{self.name} down")
        if self.fails == "shutdown":
            raise RuntimeError("private detail")


IDENTITY = {"product_ref": "p", "runtime_identity_ref": "r", "version": "0.3.0"}


def _generated(
    startup: tuple[Any, ...] = (), ports: Any = None, generated: Any = None
) -> Any:
    return _runtime().compose(
        surfaces={"echo": _echo},
        operations={"port/a": ("ask",)},
        statuses=STATUSES,
        product_ref="p",
        runtime_identity_ref="r",
        distribution="d",
        generated=generated or {},
        ports={"port/a": Port()} if ports is None else ports,
        startup=startup,
    )


def _reference(startup: tuple[Any, ...] = ()) -> Any:
    return _witness().composition_root(
        surfaces={"echo": _echo},
        calls={"port/a": {"ask"}},
        generated={},
        statuses=STATUSES,
        identity=IDENTITY,
        startup=startup,
    )({"port/a": Port()})


async def _ask(
    app: Any, method: str, path: str, chunks: list[bytes], media: list[bytes]
) -> list[dict[str, Any]]:
    messages = [
        {"type": "http.request", "body": c, "more_body": n < len(chunks) - 1}
        for n, c in enumerate(chunks)
    ] or [{"type": "http.disconnect"}]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return messages.pop(0)

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "headers": [(b"content-type", m) for m in media],
    }
    await app(scope, receive, send)
    return sent


JSON = [b"application/json"]
LIMIT = 1048576
REQUESTS: dict[str, tuple[str, str, list[bytes], list[bytes]]] = {
    "echo": ("POST", "/echo", [b'{"a": 1}'], JSON),
    "whole_body_in_parts": ("POST", "/echo", [b'{"a"', b": ", b"1}"], JSON),
    "charset": ("POST", "/echo", [b"[]"], [b"Application/JSON; charset=utf-8"]),
    **{
        f"class_{name}": (
            "POST",
            "/echo",
            [json.dumps({"class": name}).encode()],
            JSON,
        )
        for name in STATUSES
    },
    "raises": ("POST", "/echo", [b'"raise"'], JSON),
    "no_path": ("POST", "/other", [b"{}"], JSON),
    "longer_path": ("POST", "/echo/", [b"{}"], JSON),
    "root": ("POST", "/", [b"{}"], JSON),
    "other_method": ("PUT", "/echo", [b"{}"], JSON),
    "other_media": ("POST", "/echo", [b"{}"], [b"text/plain"]),
    "no_media": ("POST", "/echo", [b"{}"], []),
    "no_json": ("POST", "/echo", [b"{"], JSON),
    "no_utf8": ("POST", "/echo", [b"\xff"], JSON),
    "too_deep": ("POST", "/echo", [b"[" * 200000], JSON),
    "at_the_limit": ("POST", "/echo", [b"1" + b" " * (LIMIT - 1)], JSON),
    "over_the_limit": ("POST", "/echo", [b" " * LIMIT, b"1"], JSON),
    "left": ("POST", "/echo", [], JSON),
    "health": ("GET", "/health", [b""], []),
    "ready": ("GET", "/ready", [b""], []),
    "health_other_method": ("POST", "/health", [b"{}"], JSON),
    "ready_other_method": ("HEAD", "/ready", [b""], []),
}


def _read(sent: list[dict[str, Any]]) -> Any:
    if not sent:
        return None
    start, body = sent
    return start["status"], dict(start["headers"]), json.loads(body["body"])


@pytest.mark.parametrize("name", REQUESTS)
def test_it_answers_as_the_foundation_s_reading_of_the_binding(name):
    ours = _read(asyncio.run(_ask(_generated(), *REQUESTS[name])))
    theirs = _read(asyncio.run(_ask(_reference(), *REQUESTS[name])))
    if ours is not None and ours[0] == 405:
        # The reading states the allowed method in the body as well; a failure has one member.
        theirs[2].pop("allow")
        theirs[1][b"content-length"] = ours[1][b"content-length"]
    assert ours == theirs


@pytest.mark.parametrize(
    ("body", "media", "status", "code"),
    [
        (b"NaN", JSON, 400, "body_is_not_json"),
        (b"{}", [*JSON, b"text/plain"], 415, "unsupported_media_type"),
        (b'"raise"', JSON, 500, "internal"),
    ],
)
def test_a_failure_has_one_member_and_discloses_nothing(body, media, status, code):
    # RFC 8259 has no NaN, and two content types name no media type; the reading judges neither.
    observed = _read(asyncio.run(_ask(_generated(), "POST", "/echo", [body], media)))
    assert (observed[0], observed[2]) == (status, {"error": code})


def test_a_value_no_utf8_can_carry_is_still_a_json_document():
    sent = asyncio.run(_ask(_generated(), "POST", "/echo", [b'"surrogate"'], JSON))
    assert sent[1]["body"] == b'"\\ud800"'


def test_health_names_the_product_its_runtime_and_the_installed_version():
    observed = _read(asyncio.run(_ask(_generated(), "GET", "/health", [b""], [])))
    assert observed[2] == IDENTITY


# ── the lifespan ─────────────────────────────────────────────────────────────


async def _live(app: Any, *events: str) -> list[Any]:
    """The answer to each lifespan event, and the readiness status before and after each."""
    seen: list[Any] = [(await _ask(app, "GET", "/ready", [b""], []))[0]["status"]]
    incoming: asyncio.Queue[Any] = asyncio.Queue()
    answers: asyncio.Queue[Any] = asyncio.Queue()
    task = asyncio.create_task(app({"type": "lifespan"}, incoming.get, answers.put))
    for event in events:
        await incoming.put({"type": f"lifespan.{event}"})
        seen.append((await answers.get())["type"])
        seen.append((await _ask(app, "GET", "/ready", [b""], []))[0]["status"])
    await task
    return seen


def test_ready_only_between_a_complete_startup_and_the_shutdown():
    for build in (_generated, _reference):
        log: list[str] = []
        app = build((Hook(log, "a"), Hook(log, "b")))
        assert asyncio.run(_live(app, "startup", "shutdown")) == [
            503,
            "lifespan.startup.complete",
            200,
            "lifespan.shutdown.complete",
            503,
        ]
        assert log == ["a up", "b up", "b down", "a down"]


def test_a_startup_object_that_fails_stops_the_process():
    log: list[str] = []
    app = _generated((Hook(log, "a", "startup"), Hook(log, "b")))
    assert asyncio.run(_live(app, "startup")) == [
        503,
        "lifespan.startup.failed",
        503,
    ]
    assert log == ["a up"]


def test_every_object_is_shut_down_when_one_fails():
    log: list[str] = []
    app = _generated((Hook(log, "a"), Hook(log, "b", "shutdown")))
    assert asyncio.run(_live(app, "startup", "shutdown"))[3:] == [
        "lifespan.shutdown.failed",
        503,
    ]
    assert log[2:] == ["b down", "a down"]


# ── the composition root ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ports",
    [{}, {"port/a": Port(), "port/b": Port()}, {"port/a": object()}],
    ids=["missing", "extra", "incomplete"],
)
def test_other_port_objects_are_refused_before_the_application_exists(ports):
    with pytest.raises(TypeError):
        _generated(ports=ports)


def test_a_generated_adapter_is_constructed_and_never_given():
    with pytest.raises(TypeError, match="not used"):
        _generated(generated={"port/a": Port})
    assert _generated(ports={}, generated={"port/a": Port})
    with pytest.raises(TypeError, match="ask"):
        _generated(ports={}, generated={"port/a": object})


def test_a_startup_object_without_the_two_methods_is_refused():
    with pytest.raises(TypeError, match="shutdown"):
        _generated((object(),))
