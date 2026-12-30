# ADR-0036: An outbound adapter written from a declaration

## Status

Accepted for this compiler. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-30. The Foundation session judged it as a
candidate (`.github#514`, closed): it needs no admission. RepositorySpec leaves every field beyond its six to the compiler,
the adapter stays bound product source, and only this compiler reads the declaration. So every record of it says
`compiler_owned`. It goes back to the Foundation with a second reader, a second provider, or a second real product.

## Context

- A service compiles to routes, behavior, a composition root and an entrypoint (ADR-0030). What stands behind its ports was
  written by hand in every product: sign-in, roles for each tenant, storage, transactions.
- Most of a store is no decision of the product. The port contract already states a commit: its identity, the stored value
  it compares, the records it writes, and what every answer means (`l9.schema/behavior-contract@1`).
- The mechanisms that exist cannot give it:

  | Mechanism | Why not |
  | --- | --- |
  | `implementation_ref` to product source | it is the handwritten adapter |
  | `composition` with a compiled package | reads only: a commit is `composition_operation_not_read`, a provider with a port or an effect is `composition_surface_not_composable`, and the generated class has no state, so no connection |
  | a shared library | it would not know the product's records, so each product writes the mapping by hand again |

## Decision

1. **RepositorySpec `port_realizations`** (`l9.port-realizations/v1`) lists documents. `port-realize` writes the adapter each
   one describes, at the path the topology binds as `implementation_ref`. `--check` says when a file is not current.
2. **The adapter stays bound product source.** `l9.binding/python-http-service@1` lets a binding generate an adapter only
   from a composition, and has every other one bound and verified. So nothing here is a target binding: Stage 14 verifies the
   file as before, and `package-build` refuses one whose bytes are not what its document generates. The package manifest
   lists each realization, its document, its files and the functions the product still owns.
3. **`l9.record-store/v1`** names the key and the revision of each record, and where a field of a read comes from: a record, a
   parameter, the clock, a setting, or a plain combination of them. The commit protocol is not declared, because the port
   contract states it. A field that is none of these is a named function of the product. It only reads, because the port contract states every record a commit writes: it gets copies and single queries, in a read-only
   part of the transaction that is rolled back. That stops a mistake, not a product that means to break its own store. What it
   computes can be written into such a record. The manifest lists it, so nothing is handed over silently. A setting states its form: a sort, one of
   some texts, or an integer that is not below one, and a store does not start with another value. A declaration is refused when
   its condition would
   be compared with another row than the one it writes, or with nothing stored.
4. **PostgreSQL, by the facts of `l9.binding/provider/postgresql@1`.** One transaction for a commit, under the lock of its
   scope. Identity first, then the conditions, then the writes, the revisions and the kept answer. A read sees one moment.
   The clock is the database's. A commit that reads a row every scope shares keeps it from changing until it ends. Only a
   commit declared `in_shared_scope` writes such rows, and the manifest names those. A first row counts as a
   change for `raises_when_changed`, whatever its values, because a read can ask whether it is there. A record that is kept
   `once` keeps
   its first version, so a record that a port contract writes cannot be one.
5. **An answer is one the port contract has.** `not_committed` only after a certain rollback. A connection lost while it
   commits raises, and the behavior answers with its outcome of class `unknown`; the repeat decides.
   A repeat of an identity gets the kept answer. Its content is not compared, because an honest repeat can carry a new
   time: whoever issues the identity binds it to the content. An identity counts within its scope, and within the fields
   `identity_within` adds, because one for all tenants would leak between them. The manifest says both, for every commit. `l9.behavior-contract/v1` does not
   say whose duty that is, which the Foundation has on the list for its successor, with the scope of an identity.
6. **The database keeps tenants apart.** Every table is under forced row security for the scope of the call. The service does
   not start with a role that is exempt, on a database without UTF-8, or on a schema it was not generated with.
   A scope that is stuck uses up no connection of another. Only what reads or writes the rows every scope shares waits for
   it, for at most the five seconds after which the server ends a silent session.
7. **Sign-in is the same store with a `credential`.** The caller is the verified `sub` of a signed access token of one
   configured issuer and audience. What the caller may do is a record, read anew for every call. A token is never a role.
   No issuer is named by the compiler. Its keys are read once for all callers, and used for up to
   30 minutes when it is down.
8. **`l9.unbound-port/v1`** gives a port, or the operations of it that no given object serves, no provider: a call raises, so
   the behavior answers as if nobody had answered. A service can start before every provider exists, and causes nothing.
9. **A failed startup is logged.** The ASGI answer still says nothing of the reason.

## Not here

- Creating the schema at deployment, and changing one that holds data. `python -m <package>.<module>` prints it.
- A way to give and take roles. It is an operation of the product.
- Google Ads, or any other provider's own rules.

## Evidence

- `tests/register_probe.py`, on PostgreSQL 16: a small service with nothing handwritten but one query. Racing writers and
  repeats, a connection that dies before and after its commit took effect, killed backends, another tenant with a connection
  of its own, twenty-three tokens that are not genuine, an issuer that is slow or down.
- An independent review of the first version found thirteen defects, the worst a launch that was committed after the stop for
  everyone. All are repaired. A second look at the repairs found
  five more, also repaired.
- Advertising-Bot (l9-wip): 17 of the 22 operations of its ledger and both of its sign-in port need no code. Five call the
  product's own sums of money. Its 46 witnesses give the same answers on the generated adapters as on the reference ports.

## Consequences

- The generated store needs `psycopg[binary,pool]`, and sign-in `PyJWT>=2.12` and `cryptography`. The product
  declares them, and the manifest lists them as `requires`. An older PyJWT accepts a token with an unknown `crit` header.
- A product keeps its RepositorySpec valid without this field, and its generated files keep their bytes, but for the logging
  of a failed startup and a type on an empty adapter table.
