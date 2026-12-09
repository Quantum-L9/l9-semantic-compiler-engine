# DEPLOCK — committed runtime dependency lock for Core pip-audit

Spec: [`../DEPLOCK.spec.md`](../DEPLOCK.spec.md) (Brief-SHA256
`5afc59923efcc3a6483a4b12c0bf2b743a1d294211d1bd06aae960dcfc0ab5ea`).
Base: `origin/main` @ `cedf9d642fbafa58ddf874211a40ad4da0311df0`.
Core read at `Quantum-L9/l9-ci-core` @ `02c5c711811119ea952653d0c5e97bb542ab9e88`.

## Outcome

[`requirements.txt`](../../../../requirements.txt) at the repository root: a
hash-pinned, universal lock of the runtime dependencies (`PyYAML>=6.0`,
`jsonschema>=4.20` from `pyproject.toml`) and their transitive closure. It holds
7 pinned packages: `attrs`, `jsonschema`, `jsonschema-specifications`, `pyyaml`,
`referencing`, `rpds-py` and `typing-extensions`, the last only for
`python_full_version < '3.13'`.

## Choice of lock form, and the Core lines that justify it

Core's blocking pip-audit job (`.github/workflows/org-ci.yml`) accepts three
forms, in this order (org-ci.yml:856-911): `uv.lock` (exported with every group
and extra), then `requirements.txt` (org-ci.yml:898-899), then
`requirements/*.lock` (org-ci.yml:900-908).

The brief named `requirements/runtime.lock` as the prior plan. This lane uses
root `requirements.txt` instead, for three reasons Core's own lines settle:

1. **The job only runs on this PR if the lock file is a manifest it watches.**
   The change-detection regex (org-ci.yml:815) is
   `(^|/)(pyproject\.toml|uv\.lock|setup\.py|setup\.cfg|requirements[^/]*\.txt|constraints[^/]*\.txt|Pipfile(\.lock)?|poetry\.lock|pdm\.lock)$`.
   `requirements/runtime.lock` does not match it. A PR adding only that file
   reports `not_applicable (no dependency manifest or lock changed)`
   (org-ci.yml:836-839) and never audits the lock it adds. That fails target
   state 5. `requirements.txt` matches, so this PR audits its own lock.
2. **Every Core pip-audit site accepts `requirements.txt`.**
   `.github/workflows/security.yml:505-509` accepts only `uv.lock` or
   `requirements.txt`. It has no `requirements/*.lock` branch, and it fails
   with "no uv.lock or requirements.txt". The same regex appears at
   security.yml:421, nightly-sink.yml:2201 and promotion-canary.yml:756.
3. **Core's supply-chain job installs from it.**
   `.github/actions/run-supply-chain/action.yml:79-82` builds the SBOM
   environment from `requirements.txt` with `--only-binary :all:`. Without that
   file it falls back to an unlocked `pip install .` (action.yml:83-85).

This has the least new surface of the options: one file, no `uv.lock`
(which would also require the dev extra and a `[tool.uv]` project), and no
`pyproject.toml` change.

How Core audits it: `pip-audit --desc on -r requirements.txt`
(org-ci.yml:940-941). The file is fully pinned and hashed, so resolution
reproduces the locked set exactly.

## Generation (never hand-edited)

uv is the version Core pins: `"uv": "0.13.8"` in
`.github/actions/install-consumer-ci/toolchain-lock.json`. The command is also
recorded in the lock's own header:

```bash
uv pip compile pyproject.toml --universal --python-version 3.11 --generate-hashes --exclude-newer 2026-12-08T00:00:00Z --no-cache -o requirements.txt
```

- `--universal --python-version 3.11`: one lock valid for every platform and for
  `requires-python = ">=3.11"`, with environment markers where needed.
- `--exclude-newer 2026-12-08T00:00:00Z`: fixes the resolution date, so the
  same command resolves the same versions on any day.
- `--generate-hashes`: every artifact is hash-pinned.

To refresh the lock after a dependency range change, rerun the command with a
new `--exclude-newer` date and commit the regenerated file.

## Reproducibility proof

The second run started from a clean state: a fresh directory containing only
`pyproject.toml` from `origin/main`, a separate empty `UV_CACHE_DIR`, and
`--no-cache`. It produced a byte-identical file.

| Run | sha256 |
|---|---|
| lane checkout `requirements.txt` | `05bce20342f8198144250eb5477479c4683894cbeb87937575491766f5bb8dd4` |
| clean regeneration | `05bce20342f8198144250eb5477479c4683894cbeb87937575491766f5bb8dd4` |

`cmp` reported no difference.

## Local pip-audit

`pip-audit==2.9.0` (Core's pin) ran on `requirements.txt` in the same form as
Core: `pip-audit --desc on -r requirements.txt`. Result: `No known
vulnerabilities found`, exit 0. The authoritative result is the PR's pip-audit
check.

## Lock freshness check

**Not required by Core.** Core's pip-audit and supply-chain steps audit or
install the committed set as written. Neither checks that it is current against
`pyproject.toml`. The only freshness check in Core is `uv sync --locked`
(run-supply-chain/action.yml:76), which applies to `uv.lock` only. So no
`Repo.mk` target or test was added.

## Scope

Changed: `requirements.txt`, this report, and the spec. `pyproject.toml`
ranges, `src/**`, tests, `CHANGELOG.md` and `.github/**` are unchanged.
