# Consumer-visible changes since v0.24.0

For the changelog section of the next release. `CHANGELOG.md` holds released versions only
(`tests/test_release_identity.py`), so they are kept here until one is prepared.

SCE-FULL-PRODUCT-REALIZATION-01, stage 1: defects the compiler owned.

- A ProductTopology, RepositorySpec or WorkflowSpec that states a mapping key twice is refused
  (`INVALID_SPEC`, with the key and its line). The parser kept the last value in silence. A law source,
  fixture-case document or harness surface that does so is refused with `law_source_repeats_a_key` or
  `product_file_repeats_a_key`.
- `interfaces`, `ports`, `providers`, `state` or `build` stated as null reads as left out, as the pinned
  topology schema admits. It was refused.
- The enforcing JSON Schema self-check compares required fields and closed objects for every object
  before its budgeted search, so a very wide object cannot lose one unnoticed.
- An inline entry of `requirements.hard_constraints` is written into the architecture document. It used
  to hide the whole list as "declares no".
- Generated assignments with long names are laid out as `ruff format` lays them out.
- Stage 9 and 10 evidence says how many entries were judged, so a pass over nothing is recognizable. An
  adapter without `adapter_ref` keeps Stage 11 `unknown`.
- `node-build` reports `residual_obligations`, as `package-build` does.

Generated files of well-formed products do not change.

Stage 2: the candidate routes implement the text of Semantic Foundation v3.63.0 (`Quantum-L9/.github` #461).

- A structural-requirements document whose text states a key twice, has a plain scalar with two readings,
  an explicit tag, a byte order mark or a raw YAML 1.1 line break is refused under the rule of the schema.
- `capability_port_unidentified` and `pattern_role_holder_unidentified` name a port or adapter without its
  ref that declares capabilities or pattern roles. Such an entry was dropped in silence.
- `principal_ref` is absent when the actor equals the organization, which the Gate SDK fills in.
- An inbound obligation with an `implementation_ref` is ambiguous only where the binding generates it, so
  a bound inbound adapter of a Dependency stays bound.
- An external effect settled by its own operation, and two public surfaces with one NFKC form, are refused
  under their own rules. White space alone is a valid enum value and path segment of a behavior contract.
- The tests of generated Dependency behavior need no other checkout: 109 cases no longer skip.

Stage 3: the pin is Semantic Foundation v3.63.0 (`docs/adr/0021`).

- A product that names `python-dependency-package@2` or `python-gate-node@2` and owns behavior contracts gets
  generated code without a gate. It derives its lock again first. Nothing changes for any other product.
- A product that declares provider inputs or pattern roles has them judged. An incompatible provider blocks it.
- `compile --authority-root` compiles an enforcing JSON Schema from `l9.structural-requirements-ir/v1`.
- Locks at v3.62.0 and earlier replay with the output they had. `--authority-root` verifies a lock at the current
  revision only, so a command that uses it needs a new lock.

Stage 4: the pin is Semantic Foundation v3.64.0 (`docs/adr/0022`), and packages compose (`docs/adr/0023`).

- A product may be of kind `service` or `website`. A Service that names no entry mode, or no authentication contract
  listed under `contracts`, stays unresolved, and the report names the field. No binding builds one yet.
- `product-build` and `package-build` take `--consumed-package <dir>`. The provider is resolved against the consumer's
  own declarations or refused, and the consumer's manifest and receipt name its digest.
- `verify_package_build(..., consumed_packages=[...])` refuses a package compiled against another build of its provider.
- Locks at v3.63.0 and earlier replay with the output they had.

## After v0.27.0

Everything above is in a released version. What follows belongs to the section of the release after 0.27.0.

- **Refused:** a store document (`port_realizations`) with a date without quotes, such as `2020-01-01`, at any place. In
  `in_shared_scope`, `shared`, `optional`, `exclusive` and `with` it was accepted, and the date was read as false, as
  true or as a text. In `reason` only `port-realize` and `implementation-build` accepted it. Write the date in quotes, or
  the value that was meant.
- A date without quotes that ended a build in a traceback is refused by name (`INVALID_SPEC`), with its place and what
  to write. Where a date was accepted in another declaration, such as `ownership.decided`, it still is.
- **Refused: a `uv.lock` that holds a declared dependency outside its range**, for a node and for a service. Names alone were
  compared, so an old lock went into the image unnoticed. The refusal names the requirement and the locked version.
  - To repair it, lock again and commit the lock. If `override-dependencies` of `uv` locks that version on purpose, declare the
    range the product runs with.
  - A lock that was made without a declared extra is refused too. A lock can give each kind of machine another version, and a
    requirement has to be held on every machine it applies to.
  - With a lock that fits, nothing changes.
- **Every product gets a new manifest digest.** The product manifest no longer has `conformance.compilation` while no
  conformance was compiled. It held null digests in a form that the admitted schema does not have.
  - The status and the reasons of both stages are in `conformance-stages.yaml` beside the manifest, and in the output of
    the build commands. A refusal names them once there is a product model, as with a refused behavior contract. One
    before that, such as for a lock outside the source root, names none. A partial output has them in
    `partial/conformance-stages.partial.yaml`.
  - A product that declares a projection which cites the manifest, such as `CLAUDE.md`, gets `drift` and exit code 1 from
    `repo-contracts --check`. Write the documents again with `repo-contracts`.
  - Build a product again, and a product that consumes a package against the newly built package. The closure digest does
    not change.
- **The closure of a service holds its `uv.lock`.** The compiled package has the file, listed in its manifest as
  `product_supplied` (`docs/adr/0046`). A service with a lock gets a new package digest, and another one with every new lock.
  - **Refused by `birth-closure`:** a lock that is not the one of the named commit, one that cannot be read, and one that does
    not hold each consumed package at the version the service was compiled against. Lock again and commit the lock.
  - **Accepted now:** a RepositorySpec that pins a consumed package with another spelling of its version, such as
    `==2027.1.1` for `2027.01.01` or `==1.2` for `1.2.0`. It was refused.
  - Without a lock the closure is written as before. The open item `packaging.dependency_lock` now says that the product
    supplies the file.
  - A dependency and a node get the same bytes as before.
- **The package of a service says which port is its sign-in**, in `emission.sign_in_ports` of its manifest (`docs/adr/0047`). The
  package of every service gets a new digest. The files that run do not change, and a product states nothing new.
  - `null` says that it is not determined: two ports answer one authentication contract, or none does. The reason is in the
    open items of `package-build`.
  - For a generated sign-in it names the variables of the issuer, the audience and the database. It repeats no value.
- **A node is held to its `port_realizations` as a package is** (`docs/adr/0036`, amendment of 2027-01-01). A node that declares
  none keeps every byte.
  - **Refused by `node-build` and by the closure of a node:** an adapter that is not what its document generates now. Run
    `port-realize` and commit the file. This includes a handwritten adapter of a port that an `l9.unbound-port/v1` document declares.
  - **Accepted now:** a document for an adapter that the topology binds under `adapters.provider` or `adapters.integration`.
  - The node manifest lists each realization under `port_realizations`.
- **`node-build --stage-store DIR`** records the node, and `birth-closure --stage-store DIR` takes it in place of Stages 14 and 15
  (`docs/adr/0043`, amendment of 2027-01-01). Without the option nothing changes. A declaration with a date without quotes can be
  recorded now, for a package too.
- **Generated stores: run `port-realize` again.** The runtime module has other bytes (`docs/adr/0048`). The database schema and its digest
  do not change unless a store declares something new, so a store that holds data still starts.
  - After a connection lost during COMMIT the server is asked what became of the transaction. A commit that took effect is answered as
    such now; before, it was `unknown`. One nobody can answer for is `unknown` as before.
  - **Who used 0.27.0 with a database has one thing to do.** There, a changed `identity_within` opened a database that held data, and an identity that was used
    before could take effect a second time. Nothing said so. Now the schema ends with one line for each commit that says what its identity counts within, and a
    store whose line differs does not start. A database from before has no such lines: it opens, with a warning that names the operations and the statements.
    - `identity_within` was never changed under the data: run those statements as the owner of the database, before you change it.
    - It was changed: look in `l9_receipt` for one operation and identity that stands there with the parts of before and with those of after. Each such pair took
      effect twice. Then run the statements; from there on a change is refused.
    - 0.26.0 and before do not have `identity_within`.
  - In a store that shares an identity space or keeps a refusal, a new operation that commits also changes the digest.
  - New in the declaration, and each optional: `identity_says`, `identity_space`, `not_committed`, `refused`, `interrupted`, `deadline`,
    `answer`, a row that is a receipt, and `null_is_absent`.
  - **Accepted now:** a commit with several outcomes of class `not_committed`, and two behaviors that read different fields of one answer.
- **A generated Gate handler answers a request its contract refuses with the `invalid_input` outcome of the behavior contract**
  (`docs/adr/0039`, amendment of 2027-01-01). Before, it raised, and the caller got a transport error with status 400. In
  `request_contracts.py`, `request_refusal` takes the place of `require_request`. Only a node with generated behavior is concerned.
- **A store can be in MongoDB** (`docs/adr/0049`): `provider_binding_ref: l9.binding/provider/mongodb@1`. The declaration is the same.
  - **Every generated store has one file more**, `record_store_core.py`, and `port-realize` writes it. A product that lists its sources file by file adds
    it. `record_store_runtime.py` still has `Database`, `Reader`, `Store` and `Transaction`.
- `port-realize` finds a behavior contract in every group of `source_surfaces.authoritative` (`docs/adr/0036`, amendment of 2027-01-02). It read only the
  group called `domain`. A list of mappings in any group is read now, so a contract that was overlooked before is found.
- **Generated stores: run `port-realize` again** (`docs/adr/0050`, and the repairs of #314). Every generated store module and its runtime have other bytes. A store that
  says nothing new keeps its schema, its digest and its answers.
  - New in an operation that commits, and each optional: `committed`, which says where the fields of the first answer come from, and `every`, which writes
    columns of every row with a part of the key.
  - In MongoDB `every` adds an index to the schema, and so another digest. In PostgreSQL the digest stays.
  - A `committed` outcome with a needed field was refused. It is accepted when the declaration states it and a repeat is answered with it too.
  - **Refused now:** an optional field of the `committed` outcome that the declaration states only under `answer`. It was missing in the first answer and there in
    the repeat. State it under `committed` instead. No declaration in this repository, its witnesses or Advertising-Bot does this.
- **A read can answer with a page of rows** (`docs/adr/0051`): `pages` in an operation of a store that reads, and `{page: [...]}` in its fields. Optional. The
  store states the order, the place to go on from and the most rows one answer holds. It also states whether that place is for one pass or can be followed, and the
  compiler refuses a feed that could miss a row.
  - Run `port-realize` again, as above: the runtime modules have other bytes. A store that does not use the word keeps its schema and its digest.
  - One that begins to use it gets an index, and so another digest, on both databases. A database that holds data then needs the change of its schema by hand.
- **New command: `store-upgrade`** (`docs/adr/0052`). It compares the stores of what runs now with those of the new source, and writes the script that brings a database with data to the new
  schema, for its owner to run while the old program goes on. A second script ends the old program's right to start.
  - It only adds. Any other change is refused by name, above all one that would make a used identity usable again.
  - A commit that the new declaration leaves out is refused too, until `--retired <name>` says that it is gone for good.
  - It changes no generated file. A database whose store was generated by 0.27.0 first needs the lines about its identities; the script gives the statements.
