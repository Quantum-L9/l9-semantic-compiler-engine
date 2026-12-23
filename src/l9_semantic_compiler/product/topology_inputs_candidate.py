"""Loader of the candidate topology provider inputs, behind their named gate only.

Reads exactly one file, ``product_topology.schema.yaml``, at an explicit candidate revision of a
Quantum-L9/.github object store. Capability tokens, provider bindings and patterns stay the pinned,
admitted catalogs. A candidate with a part whose meaning is not the one ``passes/topology_inputs.py``
implements is refused with the name of that part, never approximated. Its other parts are not read.
"""

from __future__ import annotations

from typing import Any

from ..engine.errors import InvalidRequest, InvalidSpec
from ..passes.topology_inputs import (
    TOPOLOGY_INPUTS_PENDING_ADMISSION,
    TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE,
    TopologyInputsCandidate,
    topology_inputs_gate,
    unimplemented_parts,
)
from .compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _PRODUCT_TOPOLOGY_SCHEMA_CATALOG,
    _SHA1_REVISION,
    _candidate_catalog,
    _canonical_tree,
)


def candidate_topology_inputs(
    *, gate: Any, authority_root: Any, candidate_revision: Any
) -> TopologyInputsCandidate:
    """The candidate ProductTopology schema at *candidate_revision*, with its label."""
    topology_inputs_gate(gate)
    if (
        authority_root is None
        or not isinstance(candidate_revision, str)
        or not _SHA1_REVISION.match(candidate_revision)
    ):
        raise InvalidRequest(
            "the topology inputs candidate is read only from an authority root at an exact "
            "candidate revision",
            diagnostics={
                "authority_root": authority_root is not None,
                "candidate_revision": candidate_revision,
            },
        )
    store, tree = _canonical_tree(authority_root, candidate_revision)
    schema, record = _candidate_catalog(
        store, tree, _PRODUCT_TOPOLOGY_SCHEMA_CATALOG, candidate_revision
    )
    expected = _CANONICAL_CATALOG_PINS[_PRODUCT_TOPOLOGY_SCHEMA_CATALOG][0]
    problems = unimplemented_parts(schema)
    if schema.get("artifact_id") != expected or problems:
        raise InvalidSpec(
            "the candidate topology schema is not the provider-input revision this compiler "
            "implements",
            diagnostics={
                "artifact_id": schema.get("artifact_id"),
                "expected_artifact_id": expected,
                "differs_at": problems,
            },
        )
    return TopologyInputsCandidate(
        schema=schema,
        label={
            "gate": TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE,
            "status": TOPOLOGY_INPUTS_PENDING_ADMISSION,
            "admitted": False,
            "operational_realization": "not_claimed",
            "admitted_authority_revision": _CANONICAL_AUTHORITY_REVISION,
            "candidate_authority_revision": candidate_revision,
            "candidate_catalogs": [record],
        },
    )
