Status: release 2026-12-30, ordered by the operator on 2026-12-29 (EST). The merge commit of this pull request is the release revision, unless `main` moves before Core's release engine runs.

# l9-semantic-compiler v0.26.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication.

Version: `0.26.0` (previous `0.25.0`, tag `v0.25.0`, published by Core's release engine). `pyproject.toml` and
`SemanticCompiler.version` read `0.26.0`.

Authority revision: `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff`

This is `_CANONICAL_AUTHORITY_REVISION`. It moved from `bd9cf664` (Semantic Foundation v3.64.0) to `6f4ab2cf` (v3.66.0,
#259), `4926bd02` (v3.67.0, #261) and `d0078430` (v3.67.1, #266). All are admitted.

## 1. Why this release exists

- Website-Bot can drop the pending-admission gate: the website binding is admitted since v3.67.0.
- A product of kind `service` can be built. Advertising-Bot's service needs it.
- l9-conformance can judge a compiled dependency as canonical. It needs a closure that names its package and its authority,
  compiled at a release that admits the profile.

## 2. Consumer-visible changes

`CHANGELOG.md` `## 0.26.0` states them in full.

| Pull request | Change |
|---|---|
| #253, #254 | Closure v3 for a dependency, with consumed packages and an admitted authority. No consumed package is dropped, deleted or silently missing. |
| #256 | Setup from a committed `uv.lock`. |
| #258 | The pin-move tool gives the right advice. A service is accepted as a CI consumer. |
| #259, #261, #266 | Authority pins v3.66.0, v3.67.0 and v3.67.1. |
| #260 | `not_applicable` for a stage in which nothing applied. |
| #262 | A named behavior decides a workflow guard. Packages carry their behavior contracts. |
| #263 | A product of kind `service` compiles to an HTTP service. |
| #264 | An outbound adapter is generated from its composition. |
| #265 | The conformance closure of a service. |
| #267 | A product declares its witness suite. |
| #269 | The status of a conformance profile comes from the ledger. |

#255 changes test output only. #257 and #268 are documents.

## 3. What a consumer has to do

1. Derive its lock again with `product-lock` at the revision above.
2. Compile a package with generated behavior again, and then every product that consumes it. Its manifest digest is new
   even where no behavior changed (#262).
3. Expect one more difference in a generated Node entrypoint that declares no required environment variable: the check over
   the empty list is no longer written (#263).

## 4. What is not in it

- No release of l9-conformance records v3.67.1 yet. Its v0.4.0 refuses a closure compiled here that claims an admitted
  authority. Its main (`26b2621`) records it. Until
  l9-conformance 0.5.0 is released, only that main judges such a closure.
- `--birth-ready` stays undefined for a service, and a service has no provider evidence.
- The compiler departs from the Foundation's fixture IR in two recorded respects (ADR-0014, ADR-0034).

## 5. Evidence

- Advertising-Bot's core, a scratch copy bound to `l9.fixture-profile/core@2`, judged by the unreleased l9-conformance
  `26b2621`: grade canonical, 124 of 124 cases, both obligations of the profile qualified, `birth_passable` true.
- Advertising-Bot's service, a rehearsal with stand-ins for what the product still lacks: 44 of 44 witnesses pass on the
  generated adapter, and 36 of 36 requirements broken on purpose are noticed (l9-wip#66).

## 6. Compatibility

This is a minor release. It adds a product kind that builds, an adapter form and declarations, moves the authority pin, and
turns silent omissions of a consumed package into refusals.

## 7. Version restamp

Every artifact embeds the compiler version, so every version-pinned digest moves. The moves are version-only and
re-recorded from tool output (`docs/release/v0.26.0/VERSION-RESTAMP.md`).

## 8. Downstream

- Website-Bot moves its pin and drops `--pending-admission-gate`.
- L9 State pins 0.24.0. Its repin needs a lock derived again at the revision above.
- Advertising-Bot is compiled with the unreleased main. It names this release once it exists.
