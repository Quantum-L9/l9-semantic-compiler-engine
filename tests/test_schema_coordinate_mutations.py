"""DEFECT S6: every governing coordinate is bound; no mutation leaves a PASS unchanged.

Each leaf coordinate of a real, independently pinned request (synthetic Git
authority and governance) is mutated on its own. A mutation must produce a
typed failure, or, for caller-asserted identity, a different candidate that
records the assertion as such. It must never reproduce the original bytes
(DOD-06: a material input change invalidates the prior result).
"""

from __future__ import annotations

from copy import deepcopy

import pytest
from test_schema_synthesis_end_to_end import _synthetic_fixture

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    candidate_bytes,
    synthesize_candidate,
)

_NOT_COORDINATES = {".authority.root", ".governance.root"}
# Identities the request asserts and the operation cannot fully verify. Changing
# one must either fail a consistency check or change the recorded provenance,
# which labels it as an assertion.
_CALLER_ASSERTED = {
    ".authority.repository",
    ".governance.repository",
    ".compiler.repository",
    ".compiler.revision",
    ".compiler.executable_digest",
}


def _leaves(value, path=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _leaves(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _leaves(child, f"{path}[{index}]")
    else:
        yield path


def _steps(path):
    steps = []
    for part in path.strip(".").split("."):
        name, _, index = part.partition("[")
        steps.append(name)
        if index:
            steps.append(int(index.rstrip("]")))
    return steps


def _mutated(value: str) -> str:
    if value.startswith("sha256:"):
        return "sha256:" + ("0" * 64 if value[7:] != "0" * 64 else "1" * 64)
    if len(value) == 40 and all(c in "0123456789abcdef" for c in value):
        return "0" * 40 if value != "0" * 40 else "1" * 40
    return value + "-mutated"


@pytest.fixture(scope="module")
def specimen(tmp_path_factory):
    specimen = _synthetic_fixture(tmp_path_factory.mktemp("coordinates"))
    baseline = candidate_bytes(synthesize_candidate(deepcopy(specimen["request"])))
    return specimen, baseline


def _coordinate_paths():
    # Paths are fixed by the request contract; enumerate them from a template.
    return [
        ".mode",
        ".authority.repository",
        ".authority.revision",
        ".projection_profile.ref",
        ".projection_profile.digest",
        ".composition_profile.ref",
        ".composition_profile.digest",
        ".selector_model.ref",
        ".selector_model.path",
        ".selector_model.digest",
        ".source_order[0]",
        ".source_order[1]",
        *(
            f".sources[{i}].{k}"
            for i in (0, 1)
            for k in ("source_class", "ref", "path", "revision", "digest")
        ),
        ".governance.repository",
        ".governance.revision",
        *(
            f".governance.{kind}.{k}"
            for kind in ("operation", "dialect", "bindings")
            for k in ("ref", "path", "owner", "digest")
        ),
        *(
            f".governance.grammars[{i}].{k}"
            for i in (0, 1)
            for k in ("ref", "path", "owner", "digest", "revision")
        ),
        ".compiler.repository",
        ".compiler.revision",
        ".compiler.executable_digest",
    ]


def test_mutation_list_covers_every_request_coordinate(specimen):
    request = specimen[0]["request"]
    assert set(_coordinate_paths()) == set(_leaves(request)) - _NOT_COORDINATES


@pytest.mark.parametrize("path", _coordinate_paths())
def test_each_coordinate_mutation_fails_or_changes_the_result(specimen, path):
    spec, baseline = specimen
    request = deepcopy(spec["request"])
    *parents, leaf = _steps(path)
    target = request
    for step in parents:
        target = target[step]
    target[leaf] = _mutated(target[leaf])
    try:
        result = synthesize_candidate(request)
    except SemanticCompilerError:
        # Verified coordinates must fail. An asserted identity may also fail
        # when it is cross-checked against document-declared owners.
        return
    assert path in _CALLER_ASSERTED, f"{path} mutation produced an unchanged PASS"
    assert candidate_bytes(result) != baseline
    provenance = result["provenance"]
    assert provenance["authority"]["repository_identity_basis"] == "caller_asserted"
    assert (
        provenance["compiler"]["verification_basis"]
        == "caller_asserted_not_independently_verified"
    )
    if path.startswith(".governance."):
        assert (
            provenance["governance"]["repository_identity_basis"] == "caller_asserted"
        )
