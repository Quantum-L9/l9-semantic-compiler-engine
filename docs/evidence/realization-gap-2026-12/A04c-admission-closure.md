# A04c AC-03 — v3.47.0 downstream admission receipt

This record commits the downstream admission-closure receipt for the
`Quantum-L9/.github` v3.47.0 admission that A04c moved this compiler's pin to
(#88, `11bc428`). The receipt is
`docs/evidence/realization-gap-2026-12/A04c-admission-closure.json`, committed
verbatim: it is byte-identical to the checker's standard output (`cmp` clean).
The check was reproduced independently in a separate session. It was not copied
from another session's scratch output.

## Verdict: `DOWNSTREAM_USABLE` (rc = 0)

## Revisions

| What | Revision | How it was fixed |
|---|---|---|
| This compiler (sce) | `11bc428681a0abe1200ce1e0d85389b4a0d20e90` | a fresh clone of `main` (`git clone --depth 50` from GitHub); `HEAD == origin/main == 11bc428`; `git status --porcelain` empty |
| `Quantum-L9/.github` checkout | `7ed3ac561c24443b4d687511beab8be940ef527f` | the non-shallow, clean, read-only authority checkout; `HEAD == origin/main`, confirmed against the remote with `git ls-remote` |
| Admission | `95015fcb19fa5125073d38b1f706088676853598` | release `v3.47.0`, `ADR-044-admission-of-v3.47.0-stage-provider-bindings-v2.md` (from the receipt) |
| Subject | `sha256:30a93a9d96e0b30461e846712bb3dc373eb31e87e852af10a6a2a3b3fa4319c5` (file bytes) | the subject file below, written outside both repositories |

Subject file (`subject.json`, exactly these bytes, no trailing newline):

```json
{"schema":"l9.projection-admission-subject/v1","description":"discovered against base acbd296b0714d83000e4262c737e4aa34ace32d3","projection_profiles":["l9.projection/stage-provider-bindings@2"],"schemas":["stage_provider_bindings_projection_v2.schema.yaml"]}
```

The receipt's own `admission.decision_scope.subject_digest` is
`sha256:1b5194cdce9f917e1ef1fdfb9d6bac1835ab1d235701af05ca48bd1ebd788184`.

## Command

```
python3 <.github>/.claude/skills/l9-projection-admission/scripts/check_admission_closure.py \
  --checkout <.github> \
  --subject <scratch>/subject.json \
  --require downstream \
  --compiler-src <scratch>/sce \
  --output-root <scratch>/out
```

`<.github>` is the checkout at `7ed3ac5`, `<scratch>/sce` the clean clone at
`11bc428`, and `<scratch>` a directory outside both repositories. Its standard
output is the receipt.

## Section summaries (from the receipt)

| Section | Status | Detail |
|---|---|---|
| `admission` | current | `admission_commit` `95015fcb…`; release `v3.47.0`; ADR-044; nothing changed at head or on main since admission; decision scope `pass`, no gaps, introducing projection profile `l9.projection/stage-provider-bindings@2` and schema `stage_provider_bindings_projection_v2.schema.yaml`, predecessor `v3.46.0` |
| `downstream` | `pass` | compiler revision `11bc428…`, `dirty: false`, no gaps; `head_is_main: true`; `second_run_status: pass`; `deterministic_replay` `pass` over 12 files, 0 differing, none only in one run |
| `registration` | `pass` | no gaps, no unresolvable declarations |
| `validator` | `pass` | exit 0, no fail lines |
| `make` | `pass` | `check`, `test` (32 tests OK) and `validate` exit 0 |
| `release` | `pass` | open candidate on main `v3.48.0` (`CANDIDATE`); inventory 169 hashed, 121 semantic files |

`main_ref` is `origin/main` and `head` and `main_revision` are both `7ed3ac5…`,
so the check ran against the `.github` main tip.

## Receipt digest

- This receipt: `sha256:1742d3176d26cab4e27ab56457acabe43cc5db58da0a72a3721bdcdd9a0fc745`.
- Cross-reference, the coordinator's own run of the same command:
  `sha256:e7168dc1ebaf77694622b27ea4b9f7a514b62677c0c1723b3e64f37c8c9c3e12`.
  The two digests differ, as expected: the receipt carries run-specific fields,
  namely the absolute paths of each run's output root in every `downstream`
  artifact and receipt `path`. The verdict and every section status above match
  that run.
