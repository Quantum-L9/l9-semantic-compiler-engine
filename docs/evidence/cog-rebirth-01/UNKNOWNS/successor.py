"""Candidate-0.3 successor of the three Cog roots (UNKNOWNS.md). Proposal only.

usage: python3 -I successor.py <pack-v0.4/semantic-source> <empty-output-dir>

Reads the pack roots, never writes them; writes candidate copies to the output
directory and rebinds the ProductTopology raw sha256 into the RepositorySpec.
"""

import hashlib
import pathlib
import sys

src = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2])


def sub(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


pt = (src / "product-topology.yaml").read_text()
pt = sub(
    pt,
    "  current_revision: l9.cognitive-runtime.root/product-topology@candidate-0.2\n",
    "  current_revision: l9.cognitive-runtime.root/product-topology@candidate-0.3\n",
)
pt = sub(
    pt,
    "  - 'U03: Exact native WorkflowSpec/RepositorySpec owner authority and workflow contract coordinate support at the\n    selected engine and factory pin.'\n",
    "  - 'U03: WorkflowSpec/RepositorySpec schema owner authority (no admitted Quantum-L9/.github owner at 95015fcb) and\n    factory engine-pin compatibility (Quantum-L9/l9-repo-template#82).'\n",
)
pt = sub(
    pt,
    "  - 'U04: Cog-local capability/effect-class ownership and independent conformance profile and native target-binding\n    closure.'\n",
    "  - 'U04: Independent core conformance profile for the dependency kind (Quantum-L9/l9-conformance#13) and native\n    target-binding closure for the dependency kind (Quantum-L9/.github#305, Quantum-L9/l9-repo-template#83).'\n",
)
(out / "product-topology.yaml").write_text(pt)
ptd = hashlib.sha256(pt.encode()).hexdigest()
rs = (src / "repository-spec.yaml").read_text()
rs = sub(
    rs,
    "    revision_ref: l9.cognitive-runtime.root/product-topology@candidate-0.2\n",
    "    revision_ref: l9.cognitive-runtime.root/product-topology@candidate-0.3\n",
)
rs = sub(
    rs,
    "    digest: sha256:ad01c86c32abc52767d72e96e6b05eefd7d42de01bea55f06b707379c328531d\n",
    f"    digest: sha256:{ptd}\n",
)
rs = sub(
    rs,
    "  current_revision: l9.cognitive-runtime.root/repository-spec@candidate-0.2\n",
    "  current_revision: l9.cognitive-runtime.root/repository-spec@candidate-0.3\n",
)
rs = sub(
    rs,
    "  - 'U02R: Candidate successor name accepted. Verify remote name availability, canonical repository/identity continuity\n    and applicable authority before any future publication; no create permission is claimed.'\n",
    "",
)
rs = sub(
    rs,
    "  - 'U03: Scope and native validation of RepositorySpec, workflow contract coordinate and exact compiler/factory\n    compatibility.'\n",
    "  - 'U03: RepositorySpec schema owner (Quantum-L9/.github@95015fcb product_topology.schema.yaml disclaims it) and\n    factory engine-pin compatibility (Quantum-L9/l9-repo-template#82).'\n",
)
rs = sub(
    rs,
    "  - 'U05: Packaging build system, source roots, realized payload and factory regular-product activation compatibility.'\n",
    "  - 'U05: Packaging build system (operator decision pending), realized payload and factory regular-product activation\n    compatibility (Quantum-L9/l9-repo-template#83).'\n",
)
rs = sub(
    rs,
    "  - Future independent runtime or Gate participation is out of scope.\n",
    "  - Future independent runtime or Gate participation is out of scope.\n  - 'U02R: Remote name availability and create permission are publication facts the factory preflight verifies at\n    birth; they are not product-resolution inputs. No create permission is claimed.'\n",
)
(out / "repository-spec.yaml").write_text(rs)
ws = (src / "workflow-spec.yaml").read_text()
ws = sub(
    ws,
    "  - 'U04: Exact executable predicate and realization bindings, native contract identity resolution, independent\n    conformance profile.'\n",
    "  - 'U04: Exact executable predicate and realization bindings (Quantum-L9/.github#305) and independent conformance\n    profile (Quantum-L9/l9-conformance#13).'\n",
)
ws = sub(
    ws,
    "  current_revision: l9.cognitive-runtime.root/workflow-spec@candidate-0.2\n",
    "  current_revision: l9.cognitive-runtime.root/workflow-spec@candidate-0.3\n",
)
(out / "workflow-spec.yaml").write_text(ws)
print("pt", ptd)
