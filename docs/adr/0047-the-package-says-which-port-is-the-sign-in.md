# ADR-0047: The package of a service says which port is its sign-in

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane SERVICE-SIGNIN-PORT, 2027-01-01. The field was decided by the
coordinator in SCEF-M306 and SCEF-M318. It extends [ADR-0030](0030-the-http-service-binding.md) and
[ADR-0036](0036-declared-port-realizations.md). No semantics change.

## Context

- The sign-in of a service has to be proven on its own (`SERVICE-CONFORMANCE-SPEC.md`, section 4.2). A program that reads a package
  could not see which of its ports that is, nor how the port is asked.
- The compiler knows it. The topology names the authentication contracts, a port names the contracts it answers, and the binding routes
  a surface only when its behavior asks such a port before anything else.

## The field (normative)

The package manifest of a service, `evidence/artifact-manifest.yaml`, has **`emission.sign_in_ports`**. A program reads the key first:

| `emission.sign_in_ports` | Means |
| --- | --- |
| a list with entries | **determined.** These are all sign-in ports of the service, one entry for each |
| an empty list | **determined: no port is a sign-in.** `python-http-service@1` refuses such a service, so no package has it today |
| `null` | **not determined.** Which port it is stays open, and nothing may be concluded |
| the key is absent | the package is not one of a service, or an older compiler built it. Nothing is said |

**Every `null`, of the field or inside an entry, has an open item** in `emission.unresolved_realizations` with
`realization: sign_in_ports`, a `reason`, the `contract_refs` and the `port_refs`. An item about a value inside an entry also has `field`,
the key that is `null` or that holds one. A reader never fills a `null` with an assumption.

An entry:

| Key | Value | `null` when |
| --- | --- | --- |
| `port_ref` | the outbound port | never |
| `contract_refs` | the authentication contracts of the topology that this port answers, and no other contract of the port | never |
| `operation` | the operation a surface asks first | the surfaces ask different ones, or none asks this port |
| `credential_parameter` | the parameter of that operation that carries the credential | the sign-in is not generated, and more than one argument goes back to the request, directly or through any number of derivations. Or the surface does not hand the value over as the caller sent it, such as a digest of it: then nobody can choose it by what they send |
| `verdict.outcome`, `verdict.field` | the outcome, and its field that has to be true, before a surface goes on | the whole `verdict`: more than one outcome or field is possible |
| `realized_by` | `generated`: the compiler wrote the check. `product_source`: the product did | it is neither, see below |
| `credential` | **only with `generated`**: what the written check asks of a token | never |
| `environment` | **only with `generated`**: the names of the variables `issuer`, `audience` and `database` | one name: that value is not read from a variable |

`credential` has `kind: signed_access_token`, `algorithms`, `token_types` (compared in lower case; a token without a type counts as
`jwt`), `required_claims`, `subject_claim`, `clock_skew_seconds` and `keys_kept_seconds` (how long read keys are used while the issuer is
down). Two more things hold for every token, and who makes tokens from this field has to know them:

- **The header names the key.** A token without `kid`, or with one the issuer does not publish, is refused.
- **The algorithm is the one of the key.** A published key that names no algorithm counts as `RS256` if it is an RSA key. A token signed with
  `PS256` by that key is refused, so a key for `PS256` has to say `alg: PS256`.

`realized_by` is `null` for a port that a consumed package answers, for one without a provider, for a store that reads no token, and for a
generated store that the product builds with a token check or a source of keys of its own. Without a construction graph nobody can see
which check is used.

## Decision

1. **The product states nothing new, and no name decides.** The relation comes from `security.authentication_contract_refs`. If two
   ports answer one of these contracts, or none does, the whole field is `null`. A list is never incomplete.
2. **What the written check asks is read from the source that is written**, `resources/access_token_runtime.py.txt`. There is no second
   list of algorithms or times.
3. **Names of variables, never a value.** An issuer or an address that the repository states itself is not repeated.
4. **The closure stays version 3.** It binds the manifest by its digest, and so this field.

## Consequences

- The package of every service gets a new digest. The files that run do not change. Packages of dependencies, nodes and websites keep
  their bytes.
- The open item `authentication_port` stays: that the port conforms to its contract is not shown by this.
- A genuine token is not yet a caller who gets through. A store can look for a record under another claim than `subject_claim`, and a
  behavior can ask more after the verdict. The declaration of the store and the behavior contract say so.
