# SCE-FULL-PRODUCT-REALIZATION-01: STORES-REQUESTS

Brief-SHA256: d1fffd6191a8c0e199c135d0f36e185e18c710b5acdbd8314d2579f8a74ade6b

One document holds every open request of this compiler to `Quantum-L9/.github`:
[FOUNDATION-REQUESTS.md](../FOUNDATION-REQUESTS.md). It files nothing and changes nothing there. Docs only. The rows of `docs/adr/README.md` are put in
order in the same pull request (SCEF-M121).

## Spec (acceptance)

- AC-1: every open request named in the sources is in the document once, or is dropped with its reason.
- AC-2: every quotation of the Foundation names file, rule and revision, and is checked against that revision.
- AC-3: no request proposes a meaning that the compiler already assumes silently; where it does, that is named as a defect with its owner.
- AC-4: nothing in it comes from a private repository.

## Evidence

| AC | Shown by |
| --- | --- |
| AC-1 | The table below |
| AC-2 | 92 quotations compared by a script with the files at `d00784301547a2e3fd97ff2fbb36b22093d7deff`, those of `binding_catalog.yaml` within the binding they name: all found. 27 of the 28 quoted files have the same bytes on Foundation `main` `5d390a219ad8abec7e9824e110fc28b5094cc183`; `projection_profiles.yaml` has further profiles there, and the quoted rule unchanged |
| AC-3 | "What the compiler already assumes without saying so" in the document: three defects, D1 to D3, each with its owner, and one that #286 repaired |
| AC-4 | Sources are this repository and `Quantum-L9/.github`, both public. All examples are synthetic. No product is named |

| Source | Where it is now |
| --- | --- |
| SHARED-FORMS-CENSUS.md, CG-4 | R3 |
| SHARED-FORMS-CENSUS.md, CG-5 | R4 (measures, correlation) and R7 (configuration) |
| COMPOSITION-CENSUS.md, section 3 | R1 (adapters that are not regenerated) and R2 (a surface that needs a port) |
| COMPOSITION-CENSUS.md, section 6 | R12 (package of a service) and R13 (origin) |
| lanes/NODE-C2B.md | R9 (CG-8) and R8 (SCE-1) |
| ADR-0042 | R6 |
| FOUNDATION-REQUEST-WITNESS.md | R5; the whole text stays there |
| SCEF-M121, the relation `integrate` | R11 |
| blockers.yaml | Dropped: answered by v3.66.0, or not the Foundation's |

## The search after audit finding F290-1

The first version named 16 requests from a list of sources. The auditor found four records it did not name. So the whole repository was
searched on 2026-12-31 at `c0f6413f`, in `docs/` and `src/`:

1. Every row of every table under `docs/` whose last cell names `Quantum-L9/.github`, `.github`, the Foundation, or a semantic or schema
   owner. Release notes were left out.
2. Every line with "not decided", "open question", "open point", "undecided", "no admitted", "admits no", "unadmitted", "does not define",
   "does not state" or "does not say", and every line where one of those owners decides, owns or is asked.
3. Every line of `docs/adr/` and `src/` with the word Foundation, and every constant in `src/` with `"owner": "Quantum-L9/.github"`.
4. Every issue or pull request of `Quantum-L9/.github` that `docs/` or `src/` names by number.

Each hit was read where it stands and compared with the pinned revision, because many are older than what was admitted since.

| Where | Open today | Answered, or no request |
| --- | --- | --- |
| ADR-0014, "Not decided here" | R24 (birth binding), R25 (law kind), R26 (surface-to-callable link), R5 (fixture IR) | repository role |
| `SCE-BEHAVIORAL-REALIZATION-01/C2.md` and ADR-0016 | R17, R18, R20 | defects of the reference script |
| Its `C3.md` | R22, R23 | five rows |
| Its `CLOSURE.md` | R14, R17 to R23 | three points in two rows |
| Its `C1.md`, ADR-0012, ADR-0015 | R28 | one flag |
| Its `C5.md`, `C6.md` | R14, R20 | admissions |
| ADR-0006, ADR-0013, ADR-0034, ADR-0037 | R16, R14 and R26, R5, R24 | the schema of an internal form |
| `scu-2026-12`: W2-1, RG02, RG03, W2-3, D22W, P1 | R27, R30 | eight points |
| `docs/evidence`: realization gap, realization fidelity, cog-rebirth, state-first | R18, R29 | six points |
| `CONSTELLATION-ADVANCE`, `MI-ACTIVATION-CLOSURE` | none | three points |
| `src/` | R5 (`FIXTURE_IR_GAP`, `WITNESS_IR_GAP`), R27 (`TARGET_DIGEST_BASIS_UNKNOWN`) | the label of the ecosystem, which is ours |

What the search cannot find: a point that names no owner and uses none of these words.

Four more stood in decision records and not in the named sources: R10 (ADR-0036), R14 (ADR-0020), R15 and R16 (ADR-0012). They are in the
document because it is to hold every one.

## To know

- The order in the document is a judgment about waiting work. No products were counted.
- No code was changed. The only test that reads these files is the auditor's `tests/test_foundation_requests.py` (F290-1), unedited: seven
  cases, all pass, all but the repository role failed before.
- R21 is the third request that changes who may do what, beside R3 and R13.
