"""One hand-written reading of l9.binding/python-http-service@1, to show that its text can be executed.

Qualification evidence only. It is no compiler output, no template and no product code: the compiler that
implements the binding generates its own modules from an ImplementationIR. Standard library only.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

Handler = Callable[..., Any]
MAX_BODY = 1048576


class Application:
    """The ASGI application of one service."""

    def __init__(
        self,
        *,
        surfaces: Mapping[str, Handler],
        ports: Mapping[str, Any],
        statuses: Mapping[str, int],
        identity: Mapping[str, str],
        startup: tuple[Any, ...] = (),
    ) -> None:
        self.surfaces, self.ports, self.statuses = surfaces, ports, statuses
        self.identity, self.startup, self.ready = identity, startup, not startup

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
        elif scope["type"] == "http":
            status, value = await self._answer(scope, receive)
            if status:
                body = json.dumps(value, separators=(",", ":")).encode()
                headers = [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ]
                if status == 405:
                    headers.append((b"allow", value["allow"].encode()))
                await send(
                    {
                        "type": "http.response.start",
                        "status": status,
                        "headers": headers,
                    }
                )
                await send({"type": "http.response.body", "body": body})

    async def _answer(
        self, scope: Any, receive: Callable[[], Awaitable[Any]]
    ) -> tuple[int, Any]:
        path, method = scope["path"], scope["method"]
        if path in ("/health", "/ready"):
            if method != "GET":
                return 405, {"error": "method_not_allowed", "allow": "GET"}
            if path == "/health":
                return 200, dict(self.identity)
            return (
                (200, {"ready": True}) if self.ready else (503, {"error": "not_ready"})
            )
        surface = self.surfaces.get(path[1:])
        if surface is None:
            return 404, {"error": "not_found"}
        if method != "POST":
            return 405, {"error": "method_not_allowed", "allow": "POST"}
        media = dict(scope["headers"]).get(b"content-type", b"").split(b";")[0]
        if media.strip().lower() != b"application/json":
            return 415, {"error": "unsupported_media_type"}
        body, more = b"", True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return 0, None
            body, more = (
                body + message.get("body", b""),
                message.get("more_body", False),
            )
            if len(body) > MAX_BODY:
                return 413, {"error": "body_too_large"}
        try:
            request = json.loads(body)
        except (ValueError, RecursionError):
            return 400, {"error": "body_is_not_json"}
        try:
            outcome = await surface(request=request, ports=self.ports)
        except Exception:
            return 500, {"error": "internal"}
        observer = scope.get("qualification.observer")
        if observer is not None:
            observer(outcome)
        return self.statuses[outcome.outcome_class], outcome.value

    async def _lifespan(self, receive: Any, send: Any) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                try:
                    for item in self.startup:
                        await item.startup()
                except Exception:
                    await send({"type": "lifespan.startup.failed", "message": ""})
                    return
                self.ready = True
                await send({"type": "lifespan.startup.complete"})
            else:
                self.ready = False
                for item in reversed(self.startup):
                    await item.shutdown()
                await send({"type": "lifespan.shutdown.complete"})
                return


def composition_root(
    *,
    surfaces: Mapping[str, Handler],
    calls: Mapping[str, set[str]],
    generated: Mapping[str, Callable[[], Any]],
    statuses: Mapping[str, int],
    identity: Mapping[str, str],
    startup: tuple[Any, ...] = (),
) -> Callable[[Mapping[str, Any]], Application]:
    """The one function that takes a port object for every port that is not generated."""

    def create_app(ports: Mapping[str, Any]) -> Application:
        wanted = set(calls) - set(generated)
        if set(ports) != wanted:
            raise TypeError(f"port objects differ at {sorted(set(ports) ^ wanted)}")
        objects = {**ports, **{ref: make() for ref, make in generated.items()}}
        for ref, operations in calls.items():
            for operation in sorted(operations):
                if not callable(getattr(objects[ref], operation, None)):
                    raise TypeError(f"{ref} has no {operation}")
        return Application(
            surfaces=surfaces,
            ports=objects,
            statuses=statuses,
            identity=identity,
            startup=startup,
        )

    return create_app
