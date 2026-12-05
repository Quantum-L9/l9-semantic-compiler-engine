# Semantic Compiler CTO runbook | Next semantic build test through regular repo birth

Campaign: `COG-SEMANTIC-REBIRTH-01` · Handoff revision: `0.4` · Product inputs: `candidate-0.2`.

## 0. Objective, scope and finish line

**Operator directive:** “It goes to the https://github.com/Quantum-L9/l9-semantic-compiler-engine  cto add a runbook saying to use this as the next build test all the way through to birthing the repo with its new name”.

Use Cog as the next end-to-end **regular dependency-product** build witness. Prove the factory can accept product meaning, compile its determined artifacts, realize the irreducible behavior, independently qualify it, and birth a regular repository. Coordinate the entire journey. Do not simply add a specimen and stop after generating files. Queue this as the next distinct build test in the compiler CTO lane. Begin isolated setup and owner coordination without disrupting in-flight work; advance the build at the first safe checkpoint, respecting shared dependencies and existing owner commitments. The existing G1 independent-runner issue and CEG Node witness retain their scope; recheck their actual status and reuse any accepted correction rather than reopening or duplicating the campaign.

| Locked input | Value |
|---|---|
| Coordinator | CTO of `Quantum-L9/l9-semantic-compiler-engine` |
| Birth destination | `Quantum-L9/l9-cognitive-runtime-next` |
| Visibility | Private (RepositorySpec) |
| Distribution / import | `l9-cognitive-runtime-next` / `l9_cognitive_runtime_next` |
| Product identity | `product.id: l9.cognitive-runtime`; product identity dimension / RepositorySpec binding: `l9.product/l9-cognitive-runtime`. Verify native reference resolution and continuity; do not silently collapse or rename the coordinates. |
| ProductKind / archetype | `dependency` / `l9.dependency-archetype/semantic-subsystem@1` |
| Runtime | Local composition, consumer-owned process; no independent Node runtime |
| Candidate starting inputs | Three semantic roots in `semantic-source/`; preserve source meaning and exact digests; native validation and admission remain separate |
| Birth owner | `Quantum-L9/l9-repo-template` |
| Donor | `Quantum-L9/l9-cognitive-runtime` read-only, preserve repository and history |
| Conformance | `core`; final conformance required; W01-W14 retained |
| Out of scope | Node birth, Gate action/route registration, hosted deployment, Memory writes, new global meaning absent demonstrated gap, donor migration, org-wide rollout |

D1/D2 are accepted; do not reopen. D3 (repo class) is unresolved: resolve by current policy, not by guessing that Dependency means exempt from canonical CI. Do not waive CI. A normal authorized repository registration is distinct from product release admission and Gate participation.

### Authority and routing

This is the operator-directed birth objective, not a grant of new app permissions. Use existing scoped access, owner authority, protected-file rules, PR publisher (`make pr` where applicable), independent audits, required checks and actual merge/publication approvals. Record exact authorized staging branch/repo and destination. The existing factory's privileged PUBLISH path is responsible for the initial root, not an agent raw push. Do not ask the operator to reconfirm the already selected name or end-to-end goal. Ask only for a genuinely missing decision or scope/approval needed to proceed. The Semantic Compiler CTO may coordinate other owners, not impersonate them or take over their current campaigns.

| Concern | Execution owner |
|---|---|
| End-to-end sequence, resource isolation, compilation and closeout | Semantic Compiler CTO |
| Candidate local meaning and residual code | Cog product owner / scoped implementation lane |
| Compiler lowering, lock and binding defects | Semantic Compiler CTO (own demonstrated compiler-side gaps; ordinary change gates apply) |
| Independent qualification and runner gaps | l9-conformance owner / independent reviewer |
| Birth, pins, activation, privileges | l9-repo-template owner |
| Canonical CI classification and gates | Actual Core / org CI owner |
| Missing global meaning or normal registry admission | Actual .github semantic/governance owner |

## 1. Entry: pin, isolate and prepare (W0/W1)

- Verify `SHA256SUMS.txt`; preserve the original pack and make a scratch realization copy. Verify the three root digests and source lineage; place the files at the scratch product root without changing their meaning. Resolve current authority and actual skill projections; use the exact pinned authority expected by the selected engine. Start with the previously observed engine `6bc49d8036de663f6baa2c405c0e4347829fd45e`, admitted Foundation `95015fcb19fa5125073d38b1f706088676853598` (v3.47.0), and factory `f621f95be567c3dc2f8966006c8472450a717d66` as reproducible references, not assertions of current HEAD. If using a successor, prove its compatibility and rebind actual inputs. Do not mix candidate v3.48.0 law into the older admitted pin.
- Read the actual factory compiler pin, current repo-class policy, Core enrollment and required workflow. Inventory active PRs and campaign write paths across the relevant owners. Select a non-colliding staging location and bounded runner resources; reuse approved existing infrastructure. Confirm target name is genuinely free using authorized factory preflight; a historical connector 404 is not proof. Stop if it exists; do not adopt, overwrite or rename the donor. Verify product identity continuity and release/owner distinctions.
- Obtain the native compiler installation and exact `.github` Git object store in an isolated environment. The chat container failed before native execution; that is an environment failure, not a compiler refusal. Confirm installed package version, revision, provenance, clean source, usable CLI and relevant conformance-owner revision. Verify real entrypoint help before executing the examples below.
- Review candidate semantic scope, exact source coordinates, contract index and witness expectations with GAR/product owner and independent reviewer; preserve all material Unknowns. Resolve only those that evidence or the correct owner resolves. Recompute raw topology SHA-256, revision binding and capture on accepted changes. Do not treat structural validation or the partial donor as independent semantic review.

**Exit:** revision-bound authority evidence, permission and overlap map, initial input hashes, identity and source-staging record, accepted candidate scope or precise blockers. W2 and W3 may then proceed in parallel on disjoint scratch workspaces.

## 2. Native compile and coverage (W2)

Use the actual compiler as an installed product, not recreated logic. At the observed engine revision `cli.py` defines the following interface. Run from the isolated product root; the uppercase shell variables below must be set to actual verified absolute paths or exact SHAs. These are conditional examples, not execution receipts. Inspect successor help and adjust only if it documents a different interface.

```sh
l9-semantic-compiler product-lock \
  --topology product-topology.yaml \
  --repository-spec repository-spec.yaml \
  --workflow-spec workflow-spec.yaml \
  --authority-root "$FOUNDATION_ROOT" \
  --authority-revision "$AUTHORITY_SHA" \
  --output semantics.lock.yaml

l9-semantic-compiler product-build \
  --topology product-topology.yaml \
  --repository-spec repository-spec.yaml \
  --workflow-spec workflow-spec.yaml \
  --authority-lock semantics.lock.yaml \
  --authority-root "$FOUNDATION_ROOT" \
  --output-dir "$ISOLATED_PRODUCT_BUILD"
```

If actual resolved profile requirements call for conformance-owner bindings, use the verified `product-lock` profile arguments, exact owner revision and real owner catalog. Do not hand-author a lock or copy the compiler's self-host lock. Preserve input bytes, lock/catalogs, command, exits, diagnostic output, manifests/IR/receipts only when emitted by the compiler, and version information. Native unresolved result is not tool access failure. Material Unknowns block resolved manifests. Report each obligation as generated, externally bound, product-owned residual or unresolved, with source pointer/digest, binding, exact emitted artifact or evidence and owner. Independently review whether the native interpretation preserves behavior. Do not force Cog through `node-build` or `python-gate-node@1`. Treat dependency-specific unsupported lowering as a measured capability gap. Only request a new semantic contract/binding after a minimal representation-loss counterexample; prefer existing owner-native coordinates.

**Exit:** real native diagnostics and coverage matrix, exact generated output and reproducibility evidence or owner-routed blockers. Repeat same-input compile and record deterministic output / no-change behavior where supported. No fabricated green ProductManifest.

## 3. Factory compatibility probe (W3, parallel with W2)

Reproduce the existing factory's regular-product path locally before remote creation. The previous source census found two separate constraints: factory compiler v0.17.0 `f3883cbbb4f4e982f96bfac0b3eca08ad7e711a6` is older than engine `6bc49d80`; and declared-product activation calls required birth closure with `NODE_TARGET_BINDING` even when the regular dispatch has no `NODE` input. Its Gate registration step is correctly kind-guarded, but that alone does not prove a dependency can finish activation. See `evidence/source-coordinates.md` and `evidence/REALIZATION-GAPS.md` G08. Verify whether already fixed by current owners. Do not assume this is still open or silently bypass it.

Required positive witness: a real local-composition dependency with required conformance can traverse the current factory's PREPARE/seal and activation/conformance path without Node lowering or Gate registration. Required negative witness: Node/Gate-inconsistent inputs are rejected, stale/mismatched payload or pin is refused, existing destination is refused, unresolved required conformance cannot pass. Reuse existing owner tests and authorized fixes. If a factory/compiler generic defect remains, send exact revision, minimal reproduction, expected vs observed, required owner correction, affected closure and regression probes. Never set final conformance false, omit topology, bypass factory, fake a profile or change kind to pass.

**Exit:** actual local regular-product compatibility and privilege isolation evidence, and compatible factory/engine/authority pins. Until this is established, remote birth is blocked; work on other safe lanes continues.

## 4. Minimal realization (W4)

Realize the exact accepted roots. Generate every determined artifact with the compiler; bind compatible existing capability implementations; hand-author only indispensable deterministic residual. Resolve packaging build system and required source/test/generated roots truthfully. Use the current Python packaging/CI controls authorized by the repository class. Keep source, generated artifacts and factory-owned files distinct. No placeholder code, dummy tests, duplicate global laws or legacy kernel migration. Resolve actual workflow operations/contract/harness requirements using owner-native paths. Keep a file-by-file generated/bound/residual matrix and capture any accepted source-semantic changes. Use existing publication gates for any staged PRs. Neither Cog nor compiler can self-admit.

**Exit:** clean immutable product candidate, installable package, native resolved manifest, complete source and generated artifact set, repeatable install/run, reproducible output and exact digest closure. No unexplained material Unknowns.

## 5. Independent qualification and CI (W5)

Preserve all fourteen witness IDs in WorkflowSpec. Run W01-W13 against the actual installable candidate using a genuinely independent expected-result oracle and conformance runner, with revision-bound fixture, driver, contract and result evidence. Bind actual core class/profile as required; distinguish generated tests from independent proof. Review case-level results and obligation coverage, not a summary `PASS`. No fixture-setup failure, missing evidence, skipped test or compiler self-check may count as an independent behavior pass. Resolve l9-conformance issue #10/G1 if still applicable, at its owner; independently show the harness data arrives and cases execute. Do not duplicate an active G1 correction. If this dependency uses a different valid independent path, prove equivalently scoped conformance through the real owner rather than claiming G1 is fixed universally.

Run W14 on a real read-only mission: baseline authorized host + skill versus the same baseline + Cog. Compare correctness, required obligation coverage, unknown preservation, context size, latency, cost, operator intervention and added complexity; do not manufacture improvement. If baseline suffices and Cog adds no demonstrated value, record that result and stop further product-promotion investment; never claim demonstrated utility. W14 requires a truthful comparison and no authority/scope regression, not a predetermined win. The operator explicitly requests the qualified regular-repository birth as the build-test endpoint. A negative value result alone is not a compiler or factory failure; it prevents adoption/promotion, not the isolated birth witness, unless an applicable accepted requirement or owner decision actually bars birth. Route any such conflict rather than waive a gate.

Run actual repository CI fast/required suites and any applicable independent gates at the same candidate revision. Record all failures, retries, coverage and unexecuted evidence separately. Prove no Node runtime/transport or Gate actions required.

**Exit:** independent positive and negative proof, truthful comparative disposition, green applicable qualification gates on the exact payload and any required owner acceptance. Product utility and consumer adoption are evaluated separately from repository birth. If a shared owner gap blocks, route it and continue independent work, not a fake pass.

## 6. Seal and birth the real regular repository (W6)

### A. Prepare the factory inputs

Confirm current authorized factory pin, scope, repo class, exact candidate source commit and actual packaging. Do not dispatch from scratch/dirty source. Use a permitted staging repo/branch inside the organization. Produce the immutable source snapshot through the existing authorized publisher. Use the factory's own `package_birth_handoff.py` with the selected factory-pinned engine to derive the payload, manifest and birth binding from that clean snapshot; prove the native adapter accepts the result. Never invent manifest coordinates; derive the manifest ref through the factory or supply the exact producer-ref when required by its actual interface. Reconcile the distinct topology product id and RepositorySpec product_ref using the actual identity/binding contract, not a guessed string replacement. Store the bundle outside the source checkout during generation. Use the documented separate bundle commit in the same permitted source repository, not a self-referential source commit. Reproduce the exact manifest with the pinned engine in PREPARE; verify paths, source bytes, bundle digests, factory/engine pin and initial root seal.

At the observed factory revision, a documented local-only debug path uses `make new-repo` with `NO_REMOTE=1`, actual `PAYLOAD`, `PAYLOAD_CONTRACT`, `PRODUCT_BIRTH_BINDING`, `PRODUCT_MANIFEST`, `SEMANTIC_COMPILER_SRC`, `ORG_PROFILE_SRC`, class, and separate scratch `WORK_DIR`. Use only the actual supported options; this is not the production remote front door and does not by itself prove activation. Run the complete regular-product activation probe in W3 as well.

### B. Execute the governed remote birth

Once W1-W5 and actual permissions/required approvals are satisfied, **dispatch the actual birth**, not just a recommended command. Use the verified regular, compiler-backed factory path with no `NODE` value. At `f621f95b`, the front door exposes these Make variables (`Repo.mk` lines 162-187; factory README). All variable values must be resolved from the actual approved source/bundle/owner class and workflow ref. No literal placeholders are executable inputs. Check environment/Make overrides so `NODE`, `MODE=reactivate`, and `CI_UNVERIFIED_REASON` cannot enter the initial regular dispatch. Confirm the factory workflow ref and resolved SHA are the one qualified in W3; do not dispatch a moving unverified factory branch.

```sh
make birth \
  REPO=l9-cognitive-runtime-next \
  PKG=l9_cognitive_runtime_next \
  DESC="Mission-bound cognitive demand dependency" \
  BIRTH_VISIBILITY=private \
  CLASS="$RESOLVED_REPO_CLASS" \
  FACTORY_REF="$VERIFIED_FACTORY_REF" \
  GOVERNANCE_REF="$VERIFIED_GOVERNANCE_REF" \
  PAYLOAD_REPO="$APPROVED_SOURCE_REPO" \
  PAYLOAD_REF="$SOURCE_SNAPSHOT_SHA" \
  PAYLOAD_BUNDLE_REF="$BUNDLE_COMMIT_SHA" \
  PAYLOAD_CONTRACT_PATH="$COMPILED_PAYLOAD_PATH" \
  PRODUCT_BIRTH_BINDING_PATH="$PRODUCT_BINDING_PATH" \
  PRODUCT_MANIFEST_PATH="$PRODUCT_MANIFEST_PATH" \
  NODE= MODE= CI_UNVERIFIED_REASON=
```

Use `PAYLOAD_SUBPATH` only if the actual payload resides in a validated subdirectory and the factory supports this arrangement. If the currently admitted factory has replaced the explicit-bundle interface, use its verified equivalent **regular-product** front door. A Node-only replacement is a blocker, not permission to change Cog's kind. Keep required authority, factory privileges and source execution segregated. Record actual dispatch/run id, workflow SHA, PREPARE and PUBLISH/seal receipts, remote repository id and root commit. Do not run privileged product code locally or create a repo via an alternative API to simulate factory success.

### C. Activate and verify actual lifecycle

Follow the factory through post-PUBLISH activation, applicable governed metadata/topology and required independent conformance, first governed PR, and accepted canonical CI event. Verify any applicable organization registry proposal separately. Use normal audit and merge approvals, not an auto-merge assumption. Verify the actual repo contents: three roots, lock, compiler and factory provenance, installable dependency and tested implementation, correct owner/class, protection and CI enrollment. Confirm no Gate registration PR or action, no constellation runtime identity and no deployment; ordinary repository inventory/topology evidence is not Gate admission.

At the observed factory revision the documented read-only lifecycle query is:

```sh
make birth-status REPO=Quantum-L9/l9-cognitive-runtime-next JSON=1
```

Use the actual current owner-native lifecycle semantics and retain the run/receipt. `make birth` accepted, `PUBLISH` success, or `push` CI alone is not BORN. The previously inspected factory accepts canonical required-workflow `pull_request` or `merge_group` success as lifecycle evidence. If PROVISIONAL or QUARANTINED, report actual status and use only authorized repair/reactivation for the existing factory-created target after diagnosing the failed stage; do not rebirth, delete, or recreate. Verify exact root/final head, CI evidence, receipt bindings and no Gate changes. Close only when BORN is independently supported under the applicable lifecycle (or explicitly blocked with evidence and owner).

## 7. Final dossier (W7)

Return a compact outcome record with the following evidence, not an aspirational checklist:

| Proof | Required output |
|---|---|
| Authority and boundaries | Exact authority/engine/factory/Core revisions, verified mode/projection evidence, permissions, semantic and repo-class decisions |
| Native compilation | Three source digests, derived lock, actual ProductManifest/IR/receipts, coverage matrix, deterministic replay and unresolved dispositions |
| Product qualification | Exact installed artifact and independent W01-W13 case/obligation results; W14 comparative evidence and decision; required CI checks |
| Factory | Regular-path positive and negative compatibility, source and bundle commits, adapter verdict, seal and dispatch/run evidence |
| Remote | Repository URL/id, root/final HEAD, visibility, class, lifecycle receipt, required canonical CI event and resulting actual BORN status |
| Guardrails | Donor unchanged, no Node or Gate registration, no deployment, no bypass, no collisions or unresolved material gaps |
| Factory improvement evidence | Measured manual work, first divergence, minimal reproducible gaps and owners, actual fixes/retests, reusable general lesson (not a Cog-specific workaround) |

Report each gate as observed PASS, FAIL, BLOCKED or NOT_RUN with evidence. A failed witness is useful factory evidence but not a successful birth. No auto-admission, mandatory consumer adoption or Gate enrollment after birth. Stop at actual operator/owner gates only; otherwise drive the test to completion. The Semantic Compiler CTO owns end-to-end integration closeout for this test. Keep the existing G1/CEG witness work intact and reuse its accepted outputs; do not convert Cog into another Node witness.

## Revision-bound command/source anchors

- Compiler CLI: https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/6bc49d8036de663f6baa2c405c0e4347829fd45e/src/l9_semantic_compiler/cli.py#L237-L248 and #L385-L396; `evidence/REALIZATION-GAPS.md` records the attempted local entrypoint and source constraints.
- Factory front door and local-debug parameters: https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/Repo.mk#L162-L251
- Factory documentation for the bundle, PREPARE/PUBLISH split and live lifecycle: https://github.com/Quantum-L9/l9-repo-template/blob/f621f95be567c3dc2f8966006c8472450a717d66/scripts/birth-runner/README.md
- Factory pin/activation mismatch: source anchors in `evidence/source-coordinates.md`. Independent runner gap: https://github.com/Quantum-L9/l9-conformance/issues/10 (historical observed blocker; recheck current state).

All examples are verified against the cited historical interfaces, not run against a current live factory. Resolve successors and exact values before use.
