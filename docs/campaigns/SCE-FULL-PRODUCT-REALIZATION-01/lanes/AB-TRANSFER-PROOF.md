# AB-TRANSFER-PROOF: what Advertising-Bot gets from the compiler of today

Brief-SHA256: f8746cfc9817af621a04850695df86e277b281ab768087b5e7137fc91ec17371

**One gain reaches the product directly.** When the answer to a COMMIT is lost, its service now gives the true answer. Before, it said
`undecided` and somebody had to ask again. The product's source did not change. The primitive came from l9-state (#305), so a second product has it.
Of #304 to #309 nothing else changes what this product does. #314 adds a guard that it has from now on, and that shows only when it changes its
declaration.

## Repeat it

```bash
python docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/transfer-witness/transfer.py --new <commit> \
  --wip <git dir of l9-wip> --authority <git dir of Quantum-L9/.github> --conformance <git dir of l9-conformance> <new folder>
```

It needs git, uv, Python 3.12 and PostgreSQL 16, and took 13 minutes on four cores. It prints every number below. It ends with exit status 1
when one of them differs, when a file of the product is not the one of its commit, or when a step fails. Each of these was tried: a changed
witness, one file too many, a source edited by hand, another count, and the same compiler on both sides. All five were noticed.

| | Old side | New side |
| --- | --- | --- |
| Compiler | `v0.27.0`, `5ef1bbb3` | main, `afc96b19` |
| Product | `l9-wip@14b5e3e1`, `Advertising-Bot/`, 224 files, equal to their commit before and after the run | the same files |
| Foundation and conformance | `d0078430` and `d3d06f32`, the ones the product names | the same |
| `compile.sh` of the product | 20 to 22 s, nothing unresolved, no obligation left for a hand | the same |

## Inventory

Every recorded number was measured again, and none differs.

| Counted | Number |
| --- | --- |
| Core functions | 7 |
| Service operations | 17 |
| Operations of its ledger port, and of its sign-in port | 22 and 2 |
| Cases, their calls and their checks | 124, 1,852 and 9,274 |
| Witnesses, and requirements broken on purpose | 56 and 46 |

## Without a failure, both sides are alike

| Run | 0.27.0 | Today |
| --- | --- | --- |
| The cases | 124 of 124 | 124 of 124 |
| The witnesses on ports in memory | 56 of 56 | 56 of 56 |
| Broken requirements that a witness noticed | 46 of 46 | 46 of 46 |
| The same calls on the ports in memory and on PostgreSQL 16 | 135,708 alike, no difference | 135,708 alike, no difference |

## With a failure

The failures are put in from outside ([`store_witness.py`](../transfer-witness/store_witness.py)). The harness and the witnesses are the product's own.
*Compared* means that the answer of the store is held against the port in memory. *Served* means that the operation goes on with the
answer of the store, and the product's own witness judges what comes of it.

| Failure | Judged by | Failures put in | 0.27.0 | Today |
| --- | --- | --- | --- | --- |
| The connection dies after every third COMMIT took effect | compared | 11,347 of 34,093 commits | **53 of 56 witnesses fail** | **none fails** |
| The same | served | 53 with the old store, because a witness stops at the first; 11,347 with the new one | **53 of 56 fail** | **none fails** |
| The server is killed and started again after every tenth COMMIT, before its answer | compared, 3 witnesses | 11 | **3 of 3 fail** | **none fails** |
| The same | served, 3 witnesses | 5 and 11 | **2 of 3 fail** | **none fails** |
| The connection dies before the COMMIT is sent | compared, 3 witnesses | 27 | 3 of 3 fail | 3 of 3 fail |

- The three witnesses that pass with the old store write nothing.
- With the old store the operation answers `undecided`. That is no wrong answer: its contract says so. It is an answer somebody has to act on.
- The last row is no gain, and it is meant so: nothing was written, and the store says nothing. The product could declare an outcome for it (below).
- The restart is a killed process, not a lost disk. The server ran without `fsync`.

## A database that the old store filled

One whole flow of the product, 136 calls with 35 commits, was written by the store of 0.27.0. The store of today then opened the same
database. It started, because both stores have the same database digest. All 35 commits were sent again with their old identities. Each was
answered as a repeat, with the fields the old store gives, and no row changed.

**The operator of such a database has something to do.** It does not say what its identities count within, because 0.27.0 did not write that down.
So the store of today logs a warning at each start, for all 12 commits of the ledger, with the statements that add it. After those statements
were run as the owner of the database, it started in silence, and the 35 repeats were answered as before. A database that the store of today
created has the lines, and there is no warning.

A last run changes the product's declaration in a copy: two commits of its ledger say `identity_within`, and one of the two parts is taken out, under
the stored data. One commit was sent again with its old identity.

| | Opens the data | Says to the repeat |
| --- | --- | --- |
| 0.27.0 | yes | `moved`. It no longer knows that this was done. Nothing took effect twice, only because the commit also compares a revision |
| Today | no, it refuses to start | |

## What each change is for this product

| Change | For Advertising-Bot | Reason |
| --- | --- | --- |
| #304 adapters of a node, and its stage store | General infrastructure. Nothing new for it | It is a dependency and a service, and `package-build` held both to this before. An edited adapter is refused by both compilers (run) |
| #305 asking what became of a lost COMMIT | **Directly** | The runs above |
| #305 the forms a store can declare | General infrastructure | Its stores declare none of them (counted), so they are not in its code |
| #306 the typed refusal at the entrance | General infrastructure. It cannot use it | Only for a node behind Gate. This is a service on HTTP |
| #307 a store in MongoDB | It cannot use it because of its provider | Both of its stores name PostgreSQL 16. The commit protocol was split into its own module for #307, and the runs above show that it answers as before |
| #308 contracts found in every group of sources | General infrastructure. Nothing new for it | Its group is called `domain`, the one name that was always read |
| #309 | Nothing | Documents only |
| #314 what an identity means does not change under stored data | It has the guard without a change in its source. Not counted as *directly*, because its source as it is does not need it | The run above. The product declares `identity_within`, so the half of F305-1 that is in 0.27.0 is there for it too |
| #314 the repairs of MongoDB and of identity spaces | It cannot use them because of its provider, or does not declare them | PostgreSQL, and no space |

Nothing is blocked. Between the two compilers there is one more change that reaches the product and was not asked for here: its package
now says which port is the sign-in (#302). l9-conformance reads that.

## What moved from a person to the compiler

| Obligation | Before | After |
| --- | --- | --- |
| Find out what became of a commit whose answer was lost, by asking the same again | 17 commits of its service: 6 that a person asked for, 11 of its schedule | 0, as long as the server can be asked within the time of the call, 10 seconds |

That is one named obligation in 17 places. Nothing runs the schedule yet, so until something does, its 11 are also a person's.
No line written by hand went away: the five functions that add up money and the adapter to SEO-Bot are still needed.

## No special case

- [`tests/test_no_witness_product.py`](../../../../tests/test_no_witness_product.py) searches every file under `src/` for the names of both witness
  products. The only hits are two schemas of the Foundation that name l9-state as their source. The test holds them to the digest that is pinned for each.
- What judges both sides is the product's own, with the digest of its commit:

| File of the product | sha256 |
| --- | --- |
| `spec/product/conformance/fixture-cases.yaml` | `d6041e85ead44707c7f68b79cf168ad124929af0064c1861a5c603c80a81d9be` |
| `spec/service/conformance/fixture-cases.yaml` | `07975ee3a6f585c31b8d7659ee1feb9cc0fc9e03c95258793f9b1aeb8f005e5c` |
| `spec/service/witnesses/witnesses.py` | `12feb2b90a503ac31ff2cf63ed5abcc9b4f720cfa2ccc09178b25c4b13bc4253` |
| `spec/service/witnesses/reference_ports.py` | `0bff19b5dd63a32d17dbe0bda9f10eeb03fc899dad865f9fb2ebf4a6597121ea` |
| `authoring/run_witnesses.py` | `89f789a2769da32c99fde362e43da91434512dccb0b7261f12160d0f7cb137a0` |
| `authoring/run_on_postgres.py` | `2ab545b83b6c5991aafd33fc32fb3dd3539bf0789b4af45354e578ee00e86e24` |

## What is not shown

- No live advertising platform. Its seven operations have no provider, so nothing was created or spent.
- No live sign-in. The world of a witness says who holds a token.
- No deployed SEO-Bot, no image and no deployment. The product has no `uv.lock`.
- The operations were called in the process and not over HTTP.
- A server that hangs without closing the connection, a failover to another server, and a loss of power.
- A server that stays away for longer than the time of the call. The answer is then `undecided`, as before.
- A lost answer to a read. Both stores give none, and nothing was changed by it.
- To gain more, the product would have to declare it: what a repeat has to say again (`identity_says`), which refusals are kept and with which
  outcome (`refused`), what a rolled back commit answers (`interrupted`), and a limit for each call (`deadline`).

## Checks

| Check | Result |
| --- | --- |
| `transfer.py` with `afc96b19` | as expected, exit 0 |
| An earlier state of it, without the last run on a changed declaration, with `1f5bac57`, before #314 | as expected, exit 0 |
| `tests/test_no_witness_product.py` with `tests/test_ci_selection_guard.py` | 31 passed |
| `make check` | exit 0 |
| The full suite | NOT RUN here; CI |

No defect of the store was found.
