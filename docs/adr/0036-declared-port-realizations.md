# ADR-0036: An outbound adapter written from a declaration

## Status

Accepted for this compiler. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-30. The Foundation session judged it as a
candidate (`.github#514`, closed): it needs no admission. RepositorySpec leaves every field beyond its six to the compiler,
the adapter stays bound product source, and only this compiler reads the declaration. So every record of it says
`compiler_owned`. It goes back to the Foundation with a second reader, a second provider, or a second real product.
A product counts when its own repository holds a store declaration that is merged there and compiles. A specimen, a fixture,
a witness or a candidate that is not merged does not (decided 2026-12-31, SCEF-M59).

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

## Amendment 2026-12-31: `when` and `otherwise` have one meaning (CG-1)

The text above did not say what the two words mean, and the compiler read them in two ways. Inside an expression `otherwise`
applied when `when` failed. On top of a column of `set`, `when` was taken out first, so `otherwise` stood only for a missing
value and a failed `when` kept the old one. So a window written the plain way never began again, and the compiler said nothing.

The meaning, wherever they stand:

| Said | The value |
| --- | --- |
| `x`, `otherwise: y` | `x`, or `y` when `x` has no value |
| `x`, `when: c` | `x` when `c` holds, or no value |
| `x`, `when: c`, `otherwise: y` | `x` when `c` holds and `x` has a value, or `y` |

One rule belongs to `set` alone: a column that says `when` and no `otherwise` is not set when `c` fails, so it keeps what it
has. A `when` that is written and says nothing is refused, on top as it was inside.

Rejected: to refuse the two words together on top of a column. It is as safe, but then a window can only be written inside an
expression that does nothing, such as `+ 0`, which is what the author who found this had to do.

What changes for a declaration that exists: one that says both words on top of a column gets another adapter. It does not get
it silently. The file it has is no longer current, so `port-realize --check` names it and `package-build` refuses it until it is
generated again. Who wants the old meaning (keep the old value when `c` fails, `y` when `x` has none) writes `when: c` on top
and `x`, `otherwise: y` inside. Every other declaration keeps its bytes.

Evidence: `a_window_that_is_over_begins_again` in `tests/register_probe.py`, on PostgreSQL 16, with the plain and the nested
spelling side by side in one commit.

## Amendment 2026-12-31, second: what the first one left out, and how the schema is written

**Refused since the one meaning of `when` and `otherwise`.** The amendment above names one declaration that is refused now and
was not before, a `when` that says nothing. There is a second: a needed column of `set` that says both words, when its `otherwise`
can itself have no value. Before, such a value was replaced by the old one. Now it would leave a needed column empty, so the
declaration is refused with `is needed and can be absent`. So "every other declaration keeps its bytes" holds for a declaration
that does not say both words on top of a column.

**The schema is written with `sys.stdout.write` (RC-4).** A repository that the factory creates has no call of `print`, `eval` or
`exec` under `src/`, and a generated store had one. `python -m <package>.<module>` writes the same bytes as before.

A product that generated its stores earlier gets two other lines in each: `package-build` refuses the old file until
`port-realize` wrote it again. The digest of the database schema does not change, so a store that holds data still starts.

## Amendment 2027-01-01: a node is held to its declarations as a package is

Source: the reverse realization audit of 2027-01-01, finding G1.

- `node-build` read `port_realizations` only to learn which ports have no provider. It did not compare the adapter with what the
  document generates, so an edited or outdated one was built in. It now refuses it as `package-build` does
  (`current_port_realizations`), and the node manifest lists each realization. A node that declares none keeps its bytes.
- The topology of a node binds its adapters under `adapters.provider` or `adapters.integration`. Only `adapters.outbound` was
  read, so no realization of a node was ever accepted. All three groups count now, for every kind.
- A node that declares `l9.unbound-port/v1` and keeps an adapter written by hand is refused now. `port-realize` writes the one the
  document states. No committed node of the organization declares one.

Evidence: `tests/test_generated_behavior_node.py`.

## Amendment 2027-01-01, second

[ADR-0048](0048-what-a-store-can-promise-about-one-identity.md) changes point 5: a connection lost while it commits no longer always
raises, and a repeat can be held to what its call said.

## Amendment 2027-01-02: every group of sources is read

Source: l9-state, compiled in a scratch copy with a store that is declared ([record](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/REVERSE-REALIZATION.md)).

A RepositorySpec names the groups of its authoritative sources itself. Every stage finds a behavior contract by its role, in any group.
`port-realize` looked only into a group called `domain`, so a product that calls it `state_domain` was told that its store declares
operations nobody calls. It reads every group now. A product with a group `domain` keeps its files.

## Consequences

- The generated store needs `psycopg[binary,pool]`, and sign-in `PyJWT>=2.14` and `cryptography>=50.0` (raised on 2027-01-02: the first versions
  without a known defect of high severity). The product
  declares them, and the manifest lists them as `requires`. An older PyJWT accepts a token with an unknown `crit` header.
- A product keeps its RepositorySpec valid without this field, and its generated files keep their bytes, but for the logging
  of a failed startup and a type on an empty adapter table.
