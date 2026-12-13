"""SCE-M2-LOCKED-INSTALL: the node image's dependency closure comes from the product's lock.

CNV-16 qualifiability correction (spec: docs/campaigns/state-first/SCE-M2-LOCKED-INSTALL.md). The
emitted image resolved declared ranges against the live index (``node_deploy.py`` "not a lock"),
so it was not reproducible from the qualified node artifact. ``locked_install_closure`` reads the
declared ``uv.lock`` and returns exactly the closure it records: hashed ``==`` pins for registry
packages and 40-hex-commit pins for git packages. These tests fix that reading; nothing here
resolves a dependency.

The State lock fixture is l9-state ``uv.lock`` at ``7ca84343f12717c55ee66c77bb0abddc72ee63ee``
(git blob ``be21024f52f3f3993f6cb1616e8c255f4e58bb2a``), copied byte for byte.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from l9_semantic_compiler.engine.errors import UnresolvedReference
from l9_semantic_compiler.passes.node_deploy import locked_install_closure

_STATE_LOCK = Path(__file__).parent / "fixtures" / "sce_m2" / "l9-state-7ca8434.uv.lock"
_STATE_LOCK_SHA256 = "f97b5209fb187ad5338acb3e4b1e53195830d0b1a9ace3e8e97fa0db864ba547"
_SDK_COMMIT = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"

_H1 = "sha256:" + "1" * 64
_H2 = "sha256:" + "2" * 64
_H3 = "sha256:" + "3" * 64
_COMMIT = "a" * 40


def _lock(body: str) -> bytes:
    return ('version = 1\nrevision = 3\nrequires-python = ">=3.12"\n\n' + body).encode()


_SYNTHETIC = _lock(
    f"""
[[package]]
name = "node"
version = "0.1.0"
source = {{ editable = "." }}
dependencies = [
    {{ name = "alpha" }},
    {{ name = "sdk" }},
]

[package.optional-dependencies]
server = [{{ name = "gamma" }}]
dev = [{{ name = "pytest" }}]

[[package]]
name = "alpha"
version = "1.0.0"
source = {{ registry = "https://pypi.org/simple" }}
dependencies = [{{ name = "beta", marker = "sys_platform == 'win32'" }}]
sdist = {{ url = "https://x/alpha-1.0.0.tar.gz", hash = "{_H2}" }}
wheels = [{{ url = "https://x/alpha-1.0.0-py3-none-any.whl", hash = "{_H1}" }}]

[[package]]
name = "beta"
version = "2.0.0"
source = {{ registry = "https://pypi.org/simple" }}
wheels = [{{ url = "https://x/beta-2.0.0-py3-none-any.whl", hash = "{_H1}" }}]

[[package]]
name = "gamma"
version = "3.0.0"
source = {{ registry = "https://pypi.org/simple" }}
wheels = [{{ url = "https://x/gamma-3.0.0-py3-none-any.whl", hash = "{_H3}" }}]

[[package]]
name = "pytest"
version = "9.0.0"
source = {{ registry = "https://pypi.org/simple" }}
wheels = [{{ url = "https://x/pytest-9.0.0-py3-none-any.whl", hash = "{_H3}" }}]

[[package]]
name = "sdk"
version = "1.3.2"
source = {{ git = "https://github.com/Example/sdk.git?rev=v1#{_COMMIT}" }}
dependencies = [{{ name = "beta" }}]
"""
)


def test_a_locked_product_yields_hashed_pins_and_commit_pinned_vcs():
    closure = locked_install_closure(_SYNTHETIC, distribution_name="node", extras=[])
    assert closure == {
        "direct": ["alpha", "sdk"],
        # beta is reached unconditionally through sdk, so alpha's win32 marker does not gate it.
        "hashed": [
            f"alpha==1.0.0 --hash={_H1} --hash={_H2}",
            f"beta==2.0.0 --hash={_H1}",
        ],
        "vcs": [f"sdk @ git+https://github.com/Example/sdk.git@{_COMMIT}"],
    }


def test_requested_extras_join_and_other_extras_do_not():
    closure = locked_install_closure(
        _SYNTHETIC, distribution_name="node", extras=["server"]
    )
    names = [line.split("==")[0] for line in closure["hashed"]]
    assert names == ["alpha", "beta", "gamma"]
    assert "pytest" not in names


def test_a_marker_only_edge_carries_its_marker_double_quoted():
    # Drop sdk's unconditional edge to beta: beta is then reached only through alpha's marker.
    lock = _SYNTHETIC.replace(b'dependencies = [{ name = "beta" }]\n', b"")
    closure = locked_install_closure(lock, distribution_name="node", extras=[])
    assert f'beta==2.0.0 ; sys_platform == "win32" --hash={_H1}' in closure["hashed"]


def test_the_project_itself_is_never_in_the_closure():
    closure = locked_install_closure(
        _SYNTHETIC, distribution_name="node", extras=["server"]
    )
    assert not any(
        line.startswith("node") for line in closure["hashed"] + closure["vcs"]
    )


@pytest.mark.parametrize(
    ("lock", "distribution", "extras", "reason"),
    [
        (b"not = [toml", "node", [], "not readable TOML"),
        (
            _SYNTHETIC.replace(b"version = 1\n", b"version = 2\n", 1),
            "node",
            [],
            "lock version",
        ),
        (_SYNTHETIC, "other-node", [], "does not hold the distribution"),
        (_SYNTHETIC, "node", ["absent"], "no such extra"),
        (
            _SYNTHETIC.replace(
                f'hash = "{_H3}" }}]\n\n[[package]]\nname = "pytest"'.encode(),
                b'hash = "md5:00" }]\n\n[[package]]\nname = "pytest"',
            ),
            "node",
            ["server"],
            "no sha256 hash",
        ),
        (
            _SYNTHETIC.replace(f"#{_COMMIT}".encode(), b""),
            "node",
            [],
            "no 40-hex commit",
        ),
        (
            _SYNTHETIC.replace(b'{ name = "alpha" },', b'{ name = "missing" },'),
            "node",
            [],
            "does not hold",
        ),
        (
            _SYNTHETIC.replace(
                b'source = { registry = "https://pypi.org/simple" }\nwheels = [{ url = "https://x/gamma',
                b'source = { directory = "../gamma" }\nwheels = [{ url = "https://x/gamma',
            ),
            "node",
            ["server"],
            "cannot pin",
        ),
    ],
)
def test_a_lock_this_binding_cannot_read_exactly_is_refused(
    lock, distribution, extras, reason
):
    with pytest.raises(UnresolvedReference, match=reason):
        locked_install_closure(lock, distribution_name=distribution, extras=extras)


def test_a_forked_lock_is_refused_not_chosen_from():
    forked = _SYNTHETIC + (
        b'\n[[package]]\nname = "beta"\nversion = "2.1.0"\n'
        b'source = { registry = "https://pypi.org/simple" }\n'
    )
    with pytest.raises(UnresolvedReference, match="more than once"):
        locked_install_closure(forked, distribution_name="node", extras=[])


# ─────────────────────────────────────────────────────────────────────────────
# The State lock
# ─────────────────────────────────────────────────────────────────────────────


def _state_lock() -> bytes:
    raw = _STATE_LOCK.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == _STATE_LOCK_SHA256, (
        "fixture is not the State lock"
    )
    return raw


def test_the_state_closure_pins_the_gate_sdk_at_the_locked_commit():
    closure = locked_install_closure(
        _state_lock(), distribution_name="l9-state", extras=["server"]
    )
    assert closure["vcs"] == [
        f"constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@{_SDK_COMMIT}"
    ]


def test_every_state_registry_pin_is_exact_and_hashed():
    closure = locked_install_closure(
        _state_lock(), distribution_name="l9-state", extras=["server"]
    )
    assert closure["hashed"]
    for line in closure["hashed"]:
        requirement, _, hashes = line.partition(" --hash=")
        assert "==" in requirement, line
        assert hashes, line
    names = {line.split("==")[0] for line in closure["hashed"]}
    # declared runtime dependencies and the server extra are present; dev-only ones are not.
    assert {
        "fastapi",
        "jsonschema",
        "pydantic",
        "pyyaml",
        "rfc8785",
        "pymongo",
    } <= names
    assert not names & {"mypy", "pytest", "pytest-asyncio", "ruff", "l9-state"}


def test_the_state_closure_is_byte_deterministic():
    first = locked_install_closure(
        _state_lock(), distribution_name="l9-state", extras=["server"]
    )
    second = locked_install_closure(
        _state_lock(), distribution_name="l9-state", extras=["server"]
    )
    assert first == second
    # Ordered by normalized package name (jsonschema before jsonschema-specifications).
    names = [line.split("==")[0] for line in first["hashed"]]
    assert names == sorted(names)
