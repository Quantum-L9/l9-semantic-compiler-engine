# SERVICE-SIGNIN-PORT: the package says which port is the sign-in

Ordered by SCEF-M306; the field was decided in SCEF-M318. No digest of the brief was given. Basis:
[SERVICE-CONFORMANCE-SPEC.md](SERVICE-CONFORMANCE-SPEC.md), section 4.2. The decision is
[ADR-0047](../../../adr/0047-the-package-says-which-port-is-the-sign-in.md).

## Spec (acceptance)

- AC-1: the package manifest of a service says for each sign-in port what SCEF-M318 lists, derived from the authentication contracts of
  the topology and the binding. The product fills in nothing new.
- AC-2: `credential` is written from the constants of the generated check. `environment` holds names and no values.
- AC-3: a relation that is not determined is an open item with its reason: no reference, two candidate ports, a reference no port
  answers. It is no entry and no empty list. The ADR says how a program tells the cases apart.
- AC-4: closure v3 and its schema do not change. Packages of dependencies, nodes and websites stay byte for byte the same.
- AC-5: the smallest synthetic product with a generated sign-in and a lock is a test helper that another program can compile.
- AC-6: each new check has a test that fails when the check is taken out.

## What shows it

Tests are in `tests/test_sign_in_ports.py`.

| | |
| --- | --- |
| AC-1 | `test_a_generated_sign_in_is_said_whole`, `test_a_sign_in_of_the_product_is_said_without_what_only_a_generated_one_has`, `test_every_surface_of_a_service_with_stores_asks_the_same_port` |
| AC-2 | `test_the_credential_is_what_the_generated_check_holds`, `test_a_changed_check_changes_what_is_said`, `test_a_value_that_stands_in_the_repository_is_not_repeated` |
| AC-3 | `test_a_relation_that_is_not_determined_is_none_and_no_list`. A service without any authentication contract is refused by the binding before there is a package, so the first of the three cases needs no item |
| AC-4 | `test_a_product_of_another_kind_keeps_its_bytes`. By hand against `204612be`: two dependencies, a node and a website have no different byte, and of three services only the manifest and the receipt differ |
| AC-5 | `tests/synthetic_sign_in_service.py`, as a module or as a script: `python tests/synthetic_sign_in_service.py <authority store> <new directory>`. Its lock is `tests/fixtures/http-service/sign-in.uv.lock`, a real one from the index. Its closure is accepted by l9-conformance `6b7bd968`, and both of its cases pass |

## Decided here

- SCEF-M318 asks for a field that is always there, and for no empty list where the relation is open. So it is `null` then.
- **A value inside an entry can be `null` too, with an open item.** Otherwise a service whose own sign-in takes a tenant and a session
  would lose the whole entry, although its port is certain. Only the credential parameter is open there.
- **`realized_by` can be `null`.** A store that is generated and then built with a token check of the product is not `generated` in the
  sense of the field: nothing under `credential` would be true of it.

## Not run

The sign-in service was not started. It needs a PostgreSQL and an issuer.
