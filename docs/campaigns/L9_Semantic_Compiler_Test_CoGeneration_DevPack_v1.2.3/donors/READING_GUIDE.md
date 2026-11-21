# Donor archive reading and selective primitive admission

This pack does **not** include the entire Dropbox archives. They remain externally referenced research and historical generated prototype code. This avoids silently importing unvalidated tests, old policy and TypeScript dependencies into the current Python compiler.

Read in this order:

1. `Fixture Compilation.md`: law-index/fixture derivation and source-vs-code oracle independence. **Architectural donor** for this campaign.
2. `Primitives Dive.md`: collision analysis across eight old bundles; establishes which portions are already owned by newer L9 repos. **Corpus map**.
3. `l9-testing-primitives.md`: reusable determinism, isolation, contract, fixtures, execution and evaluation concepts. **Design options**, not authority.
4. `l9-testkit.md`: testkit primitives versus eval framework versus CI orchestration distinction. **Ownership clarification**.
5. `DEV PACK - l9-testkit REPO.md`: concrete five-package testkit mechanics; **deferred independent repo**, not prerequisite for initial Python test suite.
6. `gitingest_l9_primitives.md` and `gitingest_l9_testkit.md`: old file-level donor source census. Only inspect a specific implementation if a current test need remains unmet.

Read source metadata in `donors/SOURCE_INDEX.yaml`. The file paths and archive sizes were observed via Dropbox connector in this conversation. The archives have not been verified by this pack as correct, compiled, licensed for reuse, or currently installed.

**Decision rule:** copy an algorithmic idea, not an old repo boundary. When current compiler or Harness code already covers an obligation, reusing it is better than introducing another dependency or wrapper.
