# COG-SEMANTIC-REBIRTH-01: campaign intake

`pack-v0.4/` is the operator-supplied campaign pack *Cog | Semantic rebirth campaign*, handoff v0.4, received 2026-12-04 at 21:06 EST. It is stored byte-identical to what the operator supplied: `cd pack-v0.4 && sha256sum -c SHA256SUMS.txt` passes on every line.

Pack candidate decisions:

- **D1** (operator-accepted candidate): a `dependency` product with archetype `l9.dependency-archetype/semantic-subsystem@1`.
- **D2** (operator-accepted candidate): destination `Quantum-L9/l9-cognitive-runtime-next`.
- **D3** (repo class): unresolved.

This campaign also holds its own operator decisions, numbered D1–D10 in its decision ledger. The pack's D1–D3 are a separate series and do not refer to those.

The three files under `pack-v0.4/semantic-source/` are **candidate-0.2** product inputs. They are evidence, not compiler inputs. Nothing in this directory is compiled, tested or admitted.

Lane W4-COG executes runbook §1–§3 (W0 pins, W2 native compile, W3 read-only factory probe). It publishes its evidence beside this README on this same branch and PR. Remote birth (runbook §6) is gated on W1–W5 closure and on the publication authorizations.
