# ADR-0042: Compositions that are refused although each package fits

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-31, the defects of COMPOSITION-CENSUS.md, section 5. It extends
[ADR-0023](0023-compiled-packages-as-inputs.md). [ADR-0025](0025-closure-v3-consumed-packages-and-admitted-authority.md), point 3,
is unchanged: a required capability that no given package provides is reported and not refused.

## Context

`resolve_consumed_packages` judged each given package alone against what the product declares. Four compositions passed in which every
package fits and the set does not. With two providers the order of the products decided the report, and with one
import name twice the order of the path decided which module runs. A shared package in two builds was refused by the closure alone, and
of two packages under one distribution name an installer installs one.

## Decision

The checks stand in `resolve_consumed_packages`, so `product-build`, `package-build` and `birth-closure` refuse alike, before
anything is written. Each names the products in its message. The packages are judged in the order of their names, so the order in which
they are given decides neither the verdict nor a byte.

1. **One import name twice** (`two_packages_have_one_import_name`): refused. So is **one distribution name twice**
   (`two_packages_have_one_distribution_name`), compared as an installer compares names: an installer installs one of the two, and one
   pin of the product stood for both. l9-conformance refuses both closures as an ambiguous composition.
2. **One package in two builds** (`one_package_is_composed_in_two_builds`): refused, with every digest and version and who brought it, the
   command or the package that was compiled against it. It is read from `consumed_packages` in the manifests of the given packages. The
   refusals of the closure are in the same report, in their own form.
3. **Two providers of one required contract** (`two_packages_provide_one_contract`): refused, unless a declaration says which one is
   meant.

**When the compiler can tell.** In the pinned topology schema one declaration names a product for a call: `composition` of an outbound
adapter. `capabilities.requires` names no product, and `relationships.products` no capability. So a provider is meant when, for every
contested contract, compositions name that one product and no other. Contested are the contracts of every entry of
`capabilities.requires` that names the capability. A composition names a surface, and the manifest of the package says which contract
that surface has, also when several surfaces have one contract and the `consumed_packages` record keeps only one of them.
The report of a build reads the same manifests, from the directories it was given, when two packages provide one capability. From the records
of an accepted build alone a composed surface that no record keeps still names its product, and what that leaves open is refused. Nothing is kept between two
calls. An outbound adapter without a composition that states the contract
or the capability, itself or through its port, keeps the question open: it is source of the product, and what it calls is declared
nowhere. Such source is not read to find out.

## Rejected

| Alternative | Why not |
| --- | --- |
| Report every provider | `provided_by` holds one product, and it would still not say which one the code calls. |
| Read the imports of the product's own source | A guess about code in place of a declaration. |
| Refuse two providers always | A composition names one, and the generated adapter calls exactly that one. |
| Refuse a shared package that nobody gave | Nothing disagrees yet. The closure needs it and says so. |

## Consequences

- A dependency has no field that says which of two providers it means, because its adapters are its own source. It needs two
  capabilities, or one provider, until the request below is decided.
- A package that offers the same contract as the package it is built on, such as a cache in front of a price service, has to offer it
  under a capability of its own. A dependency cannot consume it otherwise: the closure needs both packages, so "one provider" is no way
  out, and nothing says which one is meant.
- Two products may offer one contract under two capabilities. Each requirement names its own, so nothing is open.
- A product that composes both providers, each through its own adapter, is refused too: the report has room for one.

## Request to Quantum-L9/.github

Not filed. The CTO of the campaign collects these requests.

- **Asked for:** an optional field of an entry of `capabilities.requires` in `product_topology.schema.yaml`, for example `product_ref`, that
  names the product which provides the capability to this one. Rules: it equals the `product_ref` of exactly one entry of
  `relationships.products`; the package of that product offers every contract of the entry; a topology without the field keeps its
  meaning, its obligations and its digest.
- **Why the compiler cannot infer it.** `capabilities.requires` names a capability and contracts and no product.
  `relationships.products` names products and no capability. The one declaration that connects a product with a call is the
  `composition` of an outbound adapter, and `l9.binding/python-dependency-package@2` generates no adapter for a dependency: its adapters
  are its own source, bound by `implementation_ref`. What is left is the order of the packages, their names, or the imports of that
  source. The first two say nothing about what is meant. The third is a guess about code, and the law decides
  the same question for a composition: it `is_never_inferred_from_names_or_shapes`.
- **What it would change here:** two providers of one contract are accepted for a dependency when the entry names one, and
  `provided_by` reports that one.

## Limits

- A disagreement below a package that is not given is not visible: a manifest records what its package was compiled against, and not
  what that was compiled against. The closure refuses it, because it needs every one of them.
- An adapter that calls a provider and states neither its contract nor its capability is not seen.

## Evidence

`tests/test_recursive_composition.py`, section "what fits alone and not together", and the two tests about a composition that names one
of two providers.
