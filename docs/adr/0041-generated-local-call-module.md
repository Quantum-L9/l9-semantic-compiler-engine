# ADR-0041: The module a conformance case calls is written by the compiler

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-31. Closes finding CG-7. Compiler-owned: only this compiler
reads the declaration, and the file is the product's own bound source, as in ADR-0036. ADR-0014, decision 4, is unchanged.

## Context

- A generated behavior takes keyword parameters and returns an outcome object (`l9.binding/python-behavior@1`). A step of the
  `local-call/v2` table calls with one mapping and reads plain JSON data (l9-conformance ADR-002). So every product wrote a module
  between the two.
- For a behavior that reads the request only, one thing in that module is a choice, the form of the answer (decision 7). The call is
  not: the package exports the callable by the surface
  id (`l9.binding/python-dependency-package@2`), it has one parameter, and it is no coroutine, because only a document with a port
  is `async def`.
- For any other behavior it is a choice. Somebody decides which object answers a port, and what a context holds.

## Decision

1. **RepositorySpec `local_call_module`** (`l9.local-call-module/v1`) names one file of a package the product ships.
   `l9-semantic-compiler local-call-module` writes it: for each public surface whose behavior reads the request only, one function
   that has the id of the surface, passes the mapping as `request` and returns `{"outcome": ..., "value": ...}`.
2. **Every other surface is named with its reason** and left out: it calls a port, reads a context, names no behavior contract, its
   contract is not authoritative, or its id cannot be a function here. The others are written. No test double is generated.
3. **A behavior contract that cannot be read is refused**, for example after it changed without its digest. Leaving its surface out
   would make a function disappear without a reason.
   The same holds for a contract that lacks a member the command reads (`contract.status`, `unresolved`, `inputs`, `ports`) or gives it
   another shape, for a public surface that is no mapping with an id of its own, and for a specification file that is not there. Each
   ends with exit 2 and names what is wrong, never with exit 1. The product build judges the whole contract against the schema its lock
   pins; this command reads no lock and judges only the members it reads.
4. **`--check` writes nothing and exits 1** when the file is not what the documents generate. It names the surfaces the file lacks
   and the functions that belong to no surface any more. A file that was not generated is refused by both, and never replaced.
5. **The link stays declared.** The command prints what a product can name in `local_call_surfaces`. It does not write it, and nothing
   reads the link from the module.
6. **A product without the field is not touched.** It keeps its own module, and no build reads the field.
7. **The answer has the outcome beside the value.** The binding does not determine this form; the CTO of the campaign chose it
   (SCEF-M64). Two outcomes can have the same value, and an answer with the value alone would hide which one was chosen. The
   handwritten modules of the synthetic dependency and of the synthetic HTTP service already answer in this form.

## Rejected

| Alternative | Why not |
| --- | --- |
| Write it into the compiled package | A bound target has to be product source at the closed revision (ADR-0014). It would also change what every package ships. |
| Take the surfaces from `local_call_surfaces` | The link would become the reason for the function it points to. |
| A command line option in place of the field | Nobody could say later that the file is not current. |
| Return `value` alone | No case could tell two outcomes with the same value apart. |

## Limits

- `birth-closure` does not run the check. A module that was edited after it was written is bound and called as it stands. The check
  belongs into the closure, whose file has another owner.
- A module written this way proves nothing about a port. The cases of such a surface stay the product's.

## Evidence

`tests/test_local_call_module.py`, and `tests/test_local_call_module_closure.py`: a synthetic dependency with three such surfaces and no
handwritten module between them and its cases. All cases pass. With one contract that decides wrongly only the case of that surface
fails, in the table and in the runner of l9-conformance `6b7bd968`.
