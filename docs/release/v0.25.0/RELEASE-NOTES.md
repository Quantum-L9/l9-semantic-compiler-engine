Status: release candidate 2026-12-27, prepared at an exact revision (campaign WB-SCE-CANONICAL-REALIZATION-01). The merge commit of this readiness PR is the release revision. Not yet published: no tag, GitHub Release or package exists until Core's release engine runs for that revision.

# l9-semantic-compiler v0.25.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication.

Version: `0.25.0` (previous `0.24.0`, tag `v0.24.0` at `289500ee`, published by Core's release
engine). `pyproject.toml` and `SemanticCompiler.version` read `0.25.0`.

Authority revision: `Quantum-L9/.github@bd9cf6641f8cd11837c5abce220381539e862227`

This is `_CANONICAL_AUTHORITY_REVISION`. It moved from `218057b0` (Semantic Foundation v3.62.0) to
`1a98aa83` (v3.63.0, #247, ADR-0021) and then to `bd9cf664` (v3.64.0, #248, ADR-0022). Both are
admitted.

## 1. Why this release exists

Two consumers pin the released compiler and need what `main` holds:

- Website-Bot compiles client websites through `package-build` (#250, ADR-0024). Its committed pin is
  a released compiler, so it cannot use the route until a release carries it.
- A product composed of compiled packages needs `--consumed-package` (#248, ADR-0023). Before it, a
  service was joined to its compiled core by hand, and nothing noticed when the core changed.

## 2. Consumer-visible changes

`CHANGELOG.md` `## 0.25.0` states them in full.

| Pull request | Change |
|---|---|
| #245 | Repeated mapping keys and other silent readings are refused. The candidate routes follow the v3.63.0 text. |
| #247 | Authority pin v3.63.0. Generated behavior is admitted for the `@2` Python bindings. |
| #248 | Authority pin v3.64.0. Kinds `service` and `website`. Compiled packages as inputs. |
| #250 | `package-build` compiles a website to its static site source, under the pending-admission gate. |
| #251 | The l9-deploy schemas that refuse a trailing line feed. |

This release's own pull request changes one line of behaviour: on Python 3.13 a symlink loop among a
site's inputs was refused under another error code than on 3.11 and 3.12, and now is not.

#249 brought #246 (documentation), #247 and #248 to `main`. #244 changes `make check` only.

## 3. What is not admitted

`l9.binding/astro-static-website@2` is a Foundation candidate (`.github` #479, v3.67.0, ADR-062). A
website package is labelled `pending_admission` and `built_unrealized`. This release admits nothing.
The binding also needs independent conformance before a website is realized.

The candidate is read at `.github` revision `36d2c760`, which is v3.64.0 plus the candidate. The
stacked revision `fdf611db` also holds v3.66.0, whose technology catalog differs from the pinned one,
so the compiler refuses it (`REVISION_MISMATCH`) until the authority pin moves.

## 4. Emitted bytes for existing consumers

Changes that reach a consumer who changes none of its own inputs:

- **Authority pin.** With `--authority-root`, a lock derived at `218057b0` is not verified and the
  product is unresolved. The consumer derives its lock again with `product-lock`. Without
  `--authority-root`, such a lock replays.
- **Refusals (#245).** An input that states a mapping key twice was compiled with the last value and
  is now refused.
- **Version.** Every artifact that embeds the compiler version moves (section 6).

Measured by the changes themselves, not repeated here: 199 files from 30 builds are byte-identical
between v0.24.0 and #245 (its pull request), and 46 files of the Advertising-Bot products between the
two pins (`docs/evidence/authority-pin-v3.64.0/PIN-MOVE.md`).

## 5. Compatibility

This is a minor release. It adds an option (`--consumed-package`) and a product kind that
`package-build` can emit, moves the authority pin and turns inputs that were read in silence into
typed refusals.

## 6. Version restamp

Every artifact embeds the compiler version, so every version-pinned digest moves. The moves are
version-only and re-recorded from tool output (`docs/release/v0.25.0/VERSION-RESTAMP.md`).

## 7. Downstream

- Website-Bot moves `config/semantic-compiler.json` to this release and binds the candidate authority
  for the website route.
- L9 State pins 0.24.0. Its repin needs a lock derived again at `bd9cf664`.
