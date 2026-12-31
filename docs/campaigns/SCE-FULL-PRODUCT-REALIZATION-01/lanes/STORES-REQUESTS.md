# SCE-FULL-PRODUCT-REALIZATION-01: STORES-REQUESTS

Brief-SHA256: d1fffd6191a8c0e199c135d0f36e185e18c710b5acdbd8314d2579f8a74ade6b

One document holds every open request of this compiler to `Quantum-L9/.github`:
[FOUNDATION-REQUESTS.md](../FOUNDATION-REQUESTS.md). It files nothing and changes nothing there. Docs only.

## Spec (acceptance)

- AC-1: every open request named in the sources is in the document once, or is dropped with its reason.
- AC-2: every quotation of the Foundation names file, rule and revision, and is checked against that revision.
- AC-3: no request proposes a meaning that the compiler already assumes silently; where it does, that is named as a defect with its owner.
- AC-4: nothing in it comes from a private repository.

## Evidence

| AC | Shown by |
| --- | --- |
| AC-1 | The table below |
| AC-2 | 39 quotations compared by a script with the files at `d00784301547a2e3fd97ff2fbb36b22093d7deff`, those of `binding_catalog.yaml` within the binding they name: all found. The 13 quoted files have the same bytes on Foundation `main` `5d390a219ad8abec7e9824e110fc28b5094cc183` |
| AC-3 | "What the compiler already assumes without saying so" in the document: two defects, D1 and D2, each with its owner, and one that #286 repaired |
| AC-4 | Sources are this repository and `Quantum-L9/.github`, both public. All examples are synthetic. No product is named |

| Source | Where it is now |
| --- | --- |
| SHARED-FORMS-CENSUS.md, CG-4 | R3 |
| SHARED-FORMS-CENSUS.md, CG-5 | R4 (measures, correlation) and R7 (configuration) |
| COMPOSITION-CENSUS.md, section 3 | R1 (adapters that are not regenerated) and R2 (a surface that needs a port) |
| COMPOSITION-CENSUS.md, section 6 | R11 (package of a service) and R12 (origin) |
| lanes/NODE-C2B.md | R9 (CG-8) and R8 (SCE-1) |
| ADR-0042 in #287 | R6 |
| FOUNDATION-REQUEST-WITNESS.md | R5; the whole text stays there |
| blockers.yaml | Dropped: answered by v3.66.0, or not the Foundation's |

Four more stood in decision records and not in the named sources: R10 (ADR-0036), R13 (ADR-0020), R14 and R15 (ADR-0012). They are in the
document because it is to hold every one.

## To know

- **R6 rests on a pull request that is not merged** (#287). The document says so with the date.
- The order in the document is a judgment about waiting work. No products were counted.
- No code was changed. No test was run, because no test reads these files.
