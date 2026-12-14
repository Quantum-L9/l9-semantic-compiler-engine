# SCE-04: v0.22.0 release candidate qualification and downstream readiness

- **Campaign:** CONSTELLATION-ADVANCE
- **Lane:** SCE
- **Package:** SCE-04
- **Date:** 2026-12-14

This record does not authorize anything. No tag, GitHub Release or package is created by this package. Publication of v0.22.0 stays with Core's release engine (`l9 release DISPATCH=1`, `docs/release/v0.22.0/RELEASE-NOTES.md` §2) under a separately authorized dispatch. That decision is reserved and is not taken here (CA5).

## Candidate

| Field | Value |
|---|---|
| Commit | `238928504fb2fe3951a0249ed59807801435089a` (main) |
| Version | `0.22.0` (`pyproject.toml`, `SemanticCompiler.version`) |
| `_CANONICAL_AUTHORITY_REVISION` | `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` (v3.55.0, unchanged) |
| Release status | DRAFT, undated (`docs/release/v0.22.0/RELEASE-NOTES.md`). Prior published release: `v0.21.0` at `0f3e789f`. |

**Re-qualification trigger: any change to the release commit.** The artifact digests below identify the artifacts of commit `23892850` only. `tools/release_build.py` sets `SOURCE_DATE_EPOCH` to the selected commit's timestamp, and both the wheel's zip entry times and the canonical sdist embed it. So **every** new commit moves the wheel and sdist sha256, including a commit that changes only tests or docs (#196, #199, this PR). #195 also changes `src/`. §1 and §2 must therefore be re-run on the exact commit Core's release engine is dispatched for, whatever that commit changed. That is the same three commands, with no judgement involved. The expected outcome is `identical: true`, `fixed_point: PASS`, and installed output equal to source output. Only the digests are expected to change, and only through the epoch, plus `src/` where #195 changed it.

## 1. Reproducible artifacts

Command: `python tools/release_build.py --revision 238928504fb2fe3951a0249ed59807801435089a --output SCE-04-release-build.json`. Exit 0, `identical: true`. The record is committed beside this file as `SCE-04-release-build.json`.

| Artifact | sha256 (both builds) |
|---|---|
| `l9_semantic_compiler-0.22.0-py3-none-any.whl` | `sha256:28bf556d5d356f16295149e11c0a27fb21af37d747824c4f26012a015649f0e1` |
| `l9_semantic_compiler-0.22.0.tar.gz` | `sha256:a470d2169f9632460d444ca285bc7307d00ade72aa37bcd455607b48f71cc67b` |

- **Toolchain:** Python 3.13.18, pip 26.2.2, `setuptools==84.1.0`, `wheel==0.46.2` (the pinned backend).
- **`SOURCE_DATE_EPOCH`:** `1797188884`, the commit time.
- **Third build:** the builder rebuilt the artifacts with the tool's own `export_tree` / `create_backend` / `build_artifacts` functions. That build reproduced both digests exactly, and its wheel is the one installed below.

## 2. Installed-artifact behaviour

The wheel above was installed with `pip install` into a fresh venv: non-editable, with no source tree on the path, and the import resolves to `site-packages`.

| # | Run | From the installed wheel | From source (`PYTHONPATH=src`) | Equal |
|---|---|---|---|---|
| 1 | `l9-semantic-compiler self-host --root .` on a clean clone of the candidate commit | exit 0, `fixed_point: PASS`, `proof_digest: sha256:4b3ff21bf561ca0bf54cc251169df5bb1ac3d3e7dc19bf714641250fe17e3e12` | exit 0, `fixed_point: PASS`, same `proof_digest` | stdout byte-identical; `diff -r` of the two self-hosted trees is empty |
| 2 | `l9-semantic-compiler node-build --birth-ready` over `l9-state@bf09595` (the SCE-03 witness input) | exit 0, `birth_ready` | the SCE-03 run (`SCE-03-state-witness.md`) | `diff -r` of the output trees is empty; stdout byte-identical |

The packaged resources, which are the conformance binding records and the vendored schemas, therefore load from the installed distribution exactly as they do from source. Their bytes are verified upstream in `SCE-02.md`.

## 3. Downstream consumers and the smallest compatibility gaps

Consumers were found by an org code search for `l9-semantic-compiler-engine` / `l9_semantic_compiler` outside the compiler and `.github`, then read at the revisions shown. The table lists only machine-read pins; documentation mentions are excluded.

| Consumer (read at) | Pin | Pinned revision | Qualified for 0.22.0? | Smallest gap |
|---|---|---|---|---|
| `Quantum-L9/l9-state@bf09595d` | `repository-spec.yaml:142` derived-input note: `l9-semantic-compiler-engine@7d14ca7d… (0.20.0) product-lock` | `7d14ca7d` (0.20.0, on main 2026-12-09) | **Yes.** SCE-03: birth-ready, deterministic, 74/74 conformance cases pass under 0.22.0. State carries a `uv.lock`, which the 0.21.0 breaking change (locked node-image install) requires. | Regenerate State's compiled root documents (finding S-1, `make-v1` to `make-v2`) and re-record the pin. To reach the v3.57.0 and v3.58.0 capabilities, State must also move its lock past `88f6f96c` (A-2). Both are State-lane work. |
| `Quantum-L9/Cursor-Governance` (main) | `generated/governance/**/bundle.lock.json` `producer` (16 locks), installed by `ops/scripts/semantic_compiler_pin.py` | `5226b027` (0.20.0) | **Not exercised here.** `project` is untouched by #171, #175 and #167, and 0.21.0 and 0.22.0 are version restamps for projection artifacts (`docs/release/v0.22.0/VERSION-RESTAMP.md`). | Re-pin: regenerate the 16 bundles at the new producer revision. Each bundle's `generated_by.version` and dependent digests move; no semantic change is expected. Cursor-Governance-owned. |
| `Quantum-L9/l9-repo-template@13ad0e40` | `scripts/birth-runner/semantic-compiler.pin.json` (capability `product-build`) | `6fa635d9` (0.18.0), with `authority_revision` `95015fcb` (v3.47.0) | **No.** | Moving the pin requires `authority_revision` = the engine's `_CANONICAL_AUTHORITY_REVISION` `88f6f96c` (`make pins-check` enforces agreement). Products born after the move need a `uv.lock` for node-image packaging (0.21.0 breaking). Template-owned. |
| `Quantum-L9/website-bot@41f2573b` | `config/semantic-compiler.json` (`sha`, `version`, `package_digest`) | `9294e4ef` (0.19.0) | **No.** | Re-pin `sha` and `version`, recompute `package_digest` with its own `semanticCompiler.ts packageDigest`, and re-run its compiler-qualification file (`docs/campaigns/campaign-11-sce-gdr-02/integration/compiler-qualification.yaml`). Website-Bot-owned. |
| `Quantum-L9/l9-conformance@58215d23` | `scripts/regen_compiled_closure.py --compiler-src <checkout>` (no stored pin). The State receipt evidence names compiler `9040ff9e` as the rehearsal source. | none (caller-supplied) | Indirectly, through SCE-03: the 0.22.0-compiled State suite runs green under the conformance runner. | None in the compiler. A new State receipt would be issued by l9-conformance over the 0.22.0 closure; that is l9-conformance-owned. |

No consumer needs a compiler change to adopt 0.22.0. Every gap is a re-pin or regeneration in the consumer's own lane, so none is a Compiler-owned failure.

## 4. Re-qualification after #195 (main `f63152a7aaec693f4698727da9d88a299d537248`)

#195 merged and changed `src/`, so §1 and §2 were re-run on the new main. The same commands were used and the same outcome was expected.

| Check | Result at `f63152a` |
|---|---|
| `tools/release_build.py --revision f63152a…` | exit 0, `identical: true`. Its record is reproduced verbatim at the end of this section. |
| Wheel | `sha256:416bc40a69842be112be0ed6b2333550a6fcd902429c13d6d2e3e0a30f64f2f6`, both builds and a third rebuild |
| sdist | `sha256:296939578baf202b13bcea9fc2a08e473ff4b5ee753d8e3d5c9ce0037be3e192`, both builds and a third rebuild |
| Installed-wheel `self-host --root .` on a clean clone at `f63152a` | exit 0, `fixed_point: PASS`, `proof_digest: sha256:4b3ff21bf561ca0bf54cc251169df5bb1ac3d3e7dc19bf714641250fe17e3e12`. The proof digest is unchanged: #195 moves no generated artifact. |
| The same run from source | stdout byte-identical; `diff -r` of the two trees is empty |
| Installed-wheel `node-build --birth-ready` over `l9-state@bf09595d` | exit 0, and the output tree is byte-identical to the SCE-03 witness output |

#195 changed behaviour on malformed and fault paths only. It changed nothing on the qualified paths. This candidate is current as of `f63152a`. The re-qualification trigger in the Candidate section still applies to every later commit.

`tools/release_build.py` record at `f63152a`, verbatim:

```json
{
  "authority_revision": "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
  "builds": [
    {
      "sdist": {
        "file": "l9_semantic_compiler-0.22.0.tar.gz",
        "sha256": "sha256:296939578baf202b13bcea9fc2a08e473ff4b5ee753d8e3d5c9ce0037be3e192"
      },
      "wheel": {
        "file": "l9_semantic_compiler-0.22.0-py3-none-any.whl",
        "sha256": "sha256:416bc40a69842be112be0ed6b2333550a6fcd902429c13d6d2e3e0a30f64f2f6"
      }
    },
    {
      "sdist": {
        "file": "l9_semantic_compiler-0.22.0.tar.gz",
        "sha256": "sha256:296939578baf202b13bcea9fc2a08e473ff4b5ee753d8e3d5c9ce0037be3e192"
      },
      "wheel": {
        "file": "l9_semantic_compiler-0.22.0-py3-none-any.whl",
        "sha256": "sha256:416bc40a69842be112be0ed6b2333550a6fcd902429c13d6d2e3e0a30f64f2f6"
      }
    }
  ],
  "commit": "f63152a7aaec693f4698727da9d88a299d537248",
  "identical": true,
  "schema": "l9.semantic-compiler.release-build/v1",
  "source_date_epoch": 1797219829,
  "toolchain": {
    "backend_requires": [
      "setuptools==84.1.0",
      "wheel==0.46.2"
    ],
    "pip": "26.2.2",
    "python": "3.13.18",
    "setuptools": "84.1.0",
    "wheel": "0.46.2"
  },
  "version": "0.22.0"
}
```

## 5. Final candidate qualification at main `d57b7f894edcb101d80bafeb78f0e52aa2b36c21` (after #199 and #196)

This is the last campaign main before this PR. #199 and #196 changed only docs and tests, and they still moved the digests through `SOURCE_DATE_EPOCH`, as the trigger above says. The same commands were run, and they gave the same outcome.

| Check | Result at `d57b7f8` |
|---|---|
| `tools/release_build.py --revision d57b7f8…` | exit 0, `identical: true`, `source_date_epoch` `1797222586` |
| Wheel `l9_semantic_compiler-0.22.0-py3-none-any.whl` | `sha256:a15d5a5defeb085f3d7f2e8c6e195d912947c3cd6065f11336d7b5c57d4936ad` (both builds and a third rebuild) |
| sdist `l9_semantic_compiler-0.22.0.tar.gz` | `sha256:4c8b07e67fcf0a52cc14ae7aa5a3d8c3bfc40a4d37017bfcbd5aa969b30ca4e2` (both builds and a third rebuild) |
| Installed-wheel `self-host --root .` (import resolves to `site-packages`) on a clean clone at `d57b7f8` | exit 0, `fixed_point: PASS`, `proof_digest: sha256:4b3ff21bf561ca0bf54cc251169df5bb1ac3d3e7dc19bf714641250fe17e3e12` |
| The same run from source | stdout byte-identical; `diff -r` of the two trees is empty |
| Installed-wheel `node-build --birth-ready` over `l9-state@bf09595d` | exit 0, and the output tree is byte-identical to the SCE-03 witness output |

**Final candidate:**

- commit `d57b7f894edcb101d80bafeb78f0e52aa2b36c21`
- version `0.22.0`
- authority `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`
- wheel `sha256:a15d5a5d…36ad`
- sdist `sha256:4c8b07e6…a4e2`

This PR's own merge commit becomes the next main. Its digests differ only through the epoch, because the PR changes only this evidence. Re-run §1 and §2 on whatever commit Core's release engine is dispatched for.

**Reserved decision, not taken here.** Release publication of v0.22.0 means three things:

- dating the `0.22.0` CHANGELOG section;
- dispatching Core's release engine (`l9 release DISPATCH=1`) for the exact commit;
- producing the annotated tag `v0.22.0`, the GitHub Release, the wheel, the sdist and `SHA256SUMS`.

That decision stays with the release authority (CA3, CA5). This campaign does not attempt it.

`tools/release_build.py` record at `d57b7f8`, verbatim:

```json
{
  "authority_revision": "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
  "builds": [
    {
      "sdist": {
        "file": "l9_semantic_compiler-0.22.0.tar.gz",
        "sha256": "sha256:4c8b07e67fcf0a52cc14ae7aa5a3d8c3bfc40a4d37017bfcbd5aa969b30ca4e2"
      },
      "wheel": {
        "file": "l9_semantic_compiler-0.22.0-py3-none-any.whl",
        "sha256": "sha256:a15d5a5defeb085f3d7f2e8c6e195d912947c3cd6065f11336d7b5c57d4936ad"
      }
    },
    {
      "sdist": {
        "file": "l9_semantic_compiler-0.22.0.tar.gz",
        "sha256": "sha256:4c8b07e67fcf0a52cc14ae7aa5a3d8c3bfc40a4d37017bfcbd5aa969b30ca4e2"
      },
      "wheel": {
        "file": "l9_semantic_compiler-0.22.0-py3-none-any.whl",
        "sha256": "sha256:a15d5a5defeb085f3d7f2e8c6e195d912947c3cd6065f11336d7b5c57d4936ad"
      }
    }
  ],
  "commit": "d57b7f894edcb101d80bafeb78f0e52aa2b36c21",
  "identical": true,
  "schema": "l9.semantic-compiler.release-build/v1",
  "source_date_epoch": 1797222586,
  "toolchain": {
    "backend_requires": [
      "setuptools==84.1.0",
      "wheel==0.46.2"
    ],
    "pip": "26.2.2",
    "python": "3.13.18",
    "setuptools": "84.1.0",
    "wheel": "0.46.2"
  },
  "version": "0.22.0"
}
```
