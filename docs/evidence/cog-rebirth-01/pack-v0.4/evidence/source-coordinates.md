# Revision-bound source observations

Observation: 2026-12-04 local time / 2026-12-05 UTC. Current main recheck performed after candidate authoring for Foundation, compiler and factory. No authenticated live execution or complete authority receipt. Main is not admission.

| Source | Exact revision | Role |
|---|---|---|
| Quantum-L9/.github | 7ed3ac561c24443b4d687511beab8be940ef527f | Observed main; v3.48.0 is candidate, not admitted. |
| Quantum-L9/.github | 95015fcb19fa5125073d38b1f706088676853598 | Admitted v3.47.0 semantic baseline (ADR-044). |
| Quantum-L9/l9-cognitive-runtime | 50621935a3b745c52313f443fd802212b6a5daa9 | Existing historical donor, not writable. |
| Quantum-L9/l9-semantic-compiler-engine | 6bc49d8036de663f6baa2c405c0e4347829fd45e | Observed current engine; root contracts, raw-byte loader, source coordinate index, authority lock. |
| Quantum-L9/l9-repo-template | f621f95be567c3dc2f8966006c8472450a717d66 | Factory source and pin owner. |
| Quantum-L9/l9-semantic-compiler-engine | f3883cbbb4f4e982f96bfac0b3eca08ad7e711a6 | Factory's admitted compiler pin v0.17.0; separate historical compatibility basis. |
| Quantum-L9/Cursor-Governance | e98eba2b7b37b14eebfdf452db482851865ebc62 | Current observed governance head; no reverified projection execution. Earlier observed binding code `37f54da16cfeabd6e9c77fc5548c378f6e61e0d9` in donor analysis. |
| Quantum-L9/L9-Ops-MCP | e372d303ee03cefc56f0179098eb6a2ebb011257 | External acquisition boundary, previous source inspection. |

## Discriminating evidence

- [Admitted Foundation ProductKind](https://github.com/Quantum-L9/.github/blob/95015fcb19fa5125073d38b1f706088676853598/semantics/product_kinds.yaml): Node and Dependency consumption/deployment obligations; repo shape cannot select kind.
- [ProductTopology schema](https://github.com/Quantum-L9/.github/blob/95015fcb19fa5125073d38b1f706088676853598/semantics/product_topology.schema.yaml): explicit material Unknown blocks resolved manifest. Proposed shape based on this and current compiler example. No native validation executed.
- [Current engine authority lock](https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/6bc49d8036de663f6baa2c405c0e4347829fd45e/semantics.lock.yaml): current sources bound to v3.47.0; workflow schema/calculus in separate assumed-admitted compiler bundle, applicability for Cog unresolved.
- [Engine exact binding and target contract index](https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/6bc49d8036de663f6baa2c405c0e4347829fd45e/src/l9_semantic_compiler/product/compiler.py#L909-L962): authoritative single-file `coordinate` binds raw bytes. [Exact topology binding](https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/6bc49d8036de663f6baa2c405c0e4347829fd45e/src/l9_semantic_compiler/product/compiler.py#L1166-L1188); [loader](https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/6bc49d8036de663f6baa2c405c0e4347829fd45e/src/l9_semantic_compiler/engine/loader.py) computes raw bytes digest. Candidate RepositorySpec uses actual SHA256 of authored topology bytes.
- [Factory documented regular path](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/scripts/birth-runner/README.md), [Repo.mk](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/Repo.mk#L162-L245), [existing-name refusal](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/scripts/birth-runner/new_repo_legacy.py#L1026-L1035): no adopt/overwrite path. Proposed distinct repo lookup returned 404 only, not proof of create permission.
- [Factory pin](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/scripts/birth-runner/semantic-compiler.pin.json): v0.17.0, authority dcd9d009. The current CTO compiler and factory pin must be handled separately.
- [Declared-product activation](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/.github/workflows/repo-birth-dispatch.yml#L936-L1000): sealed root with product-topology triggers activation even absent NODE input. [Gate proposal step](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/.github/workflows/repo-birth-dispatch.yml#L1160-L1184) explicitly checks `kind == node` and actions before registering, but the prior activation path still applies.
- [Factory activation conformance](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/scripts/birth-runner/birth_activation.py#L457-L490) invokes birth closure; [factory target binding](https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/scripts/birth-runner/product_resolution.py#L722-L770) passes `NODE_TARGET_BINDING` (defined at lines 142-144 as `l9.binding/python-gate-node@1`); [pinned engine required birth closure](https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/f3883cbbb4f4e982f96bfac0b3eca08ad7e711a6/src/l9_semantic_compiler/product/birth_closure.py#L269-L311) invokes Node implementation/build and refuses when no node package. **Source-derived incompatibility requiring owner-native reproduction; no full birth run performed.** This is not a reason to change Cog into a Node or remove required conformance.
- [Org repo classes](https://github.com/Quantum-L9/.github/blob/95015fcb19fa5125073d38b1f706088676853598/policies/repo-classes.yml): `non_constellation_python` exists, independent of ProductKind; resolver/currentness must prove class. No exemption from current required workflow assumed.
- [Donor Context Planning Bridge](https://github.com/Quantum-L9/l9-cognitive-runtime/blob/50621935a3b745c52313f443fd802212b6a5daa9/docs/CONTEXT_PLANNING_BRIDGE.md): typed demand, external fulfillment, plan-bound recompute. Historic route and kernel authority not preserved wholesale.

## Validation limitations

Architecture expression native validator ran on a partial transcript and the three YAML artifacts. No independent original export, independent omission review, authority resolution receipt, live GAR projection, native compiler build, actual comparative experiment, or factory run. Local YAML is a candidate schema-shaped expression, not validated native L9 semantic authority. Explicitly no code written or remote mutation. Source references are GitHub connector reads at pinned revisions, not bundled complete repositories.

## v0.2 acceptance and rehearsal update

D1/D2 accepted in the visible YNP exchange; exact current Foundation main rechecked at the unchanged observed commit above, both manifest statuses verified. Exact compiler pinned for this historical rehearsal. See `REALIZATION-GAPS.md` and `native-entrypoint-attempt.json` for source preflight and actual environment refusal; no native compiler result. Candidate selection is not admission.
