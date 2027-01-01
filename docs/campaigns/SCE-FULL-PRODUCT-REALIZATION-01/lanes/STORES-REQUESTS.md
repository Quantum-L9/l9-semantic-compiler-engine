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
| AC-2 | 106 quotations compared by a script with the files at `d00784301547a2e3fd97ff2fbb36b22093d7deff`, those of `binding_catalog.yaml` within the binding they name: all found. 31 of the 32 quoted files have the same bytes on Foundation `main` `5d390a219ad8abec7e9824e110fc28b5094cc183`; `projection_profiles.yaml` has further profiles there, and the quoted rule unchanged |
| AC-3 | "What the compiler already assumes without saying so" in the document: three defects, D1 to D3, each with its repair (#292), and one that #286 repaired |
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

## The search (audit findings F290-1 and F290-2)

The first version named 16 requests from a list of sources. The second searched the repository, but read the owner only in the last cell of a
row, so it missed three. This one starts from the name and not from a form: **every line** of every text file under `docs/` and `src/`, at
main `2339ae13`, that has `Quantum-L9/.github`, `.github` as a repository, the word Foundation, "semantic authority", "semantic owner" or
"schema owner". Cells, headings, lists, YAML fields, comments and code count alike. The two files of this lane are left out.

1,700 lines in 409 files. How each group was settled:

| Group | Lines | How |
| --- | --- | --- |
| Copies of files of the Foundation, and output of runs kept as evidence | 298, and 165 in the group below | Left out by path. They repeat other files or what a command printed |
| No word of ownership, question, gap or duty in the line or the one before it | 719, of which 554 are no copies | Of those that are no copies, table rows and sentences were read at a glance, and every row that names only an owner was followed up. Lines that hold a commit, a blob or a file of `semantics/` were sorted out by a pattern and not read one by one |
| A commit, release or pull request and nothing open beside it | 79 | Read |
| The records the first two versions took as sources | 89 | Read before, and again where the auditor named one |
| All others | 515 | Read one by one. Where a line points to a table or a list, all of it was read |

What came of it is in the next table. Every open point was compared with the pinned revision, because many are older than what was admitted
since.

| Where | Open today | Answered, or no request |
| --- | --- | --- |
| ADR-0014, "Not decided here" | R24 (birth binding), R25 (law kind), R26 (surface-to-callable link), R5 (fixture IR) | repository role |
| `SCE-BEHAVIORAL-REALIZATION-01/C2.md` and ADR-0016 | R17, R18, R20 | defects of the reference script |
| Its `C3.md` | R22, R23 | five rows |
| Its `CLOSURE.md` | R14, R17 to R23 | three points in two rows |
| Its `C1.md`, ADR-0012, ADR-0015 | R28 | one flag |
| Its `C5.md`, `C6.md` | R14, R20 | admissions |
| `scu-2026-12`: A0, A4, A5, IMPL-IR-V2, P3, W2-2, W2-RG06 | R26 (G1), R32 (RG-09), R33 | RG-06 and U-01, which are ours by the text of `repository_spec.schema.yaml`; U-05, U-06 and six others |
| ADR-0006, ADR-0013, ADR-0034, ADR-0037 | R16, R14 and R26, R5, R24 | the schema of an internal form |
| `scu-2026-12`: W2-1, RG02, RG03, W2-3, D22W, P1 | R27, R30 | eight points |
| `docs/evidence`: realization gap, realization fidelity, cog-rebirth, state-first | R18, R29 | six points |
| `CONSTELLATION-ADVANCE`, `MI-ACTIVATION-CLOSURE` | R31 (SCE-A2, L2) | five points |
| `docs/evidence`: schema synthesis, authority pin v3.62.0 | R35, R33 | none |
| `src/` | R5 (`FIXTURE_IR_GAP`, `WITNESS_IR_GAP`), R27 (`TARGET_DIGEST_BASIS_UNKNOWN`), R34 (`repository_operations.py`) | the label of the ecosystem, which is ours |

Four more stood in decision records and not in the named sources: R10 (ADR-0036), R14 (ADR-0020), R15 and R16 (ADR-0012). They are in the
document because it is to hold every one.

## To know

- The order in the document is a judgment about waiting work. No products were counted.
- No code was changed. The only test that reads these files is the auditor's `tests/test_foundation_requests.py` (F290-1, F290-2), unedited: ten
  cases, all pass.
- R21 is the third request that changes who may do what, beside R3 and R13.
