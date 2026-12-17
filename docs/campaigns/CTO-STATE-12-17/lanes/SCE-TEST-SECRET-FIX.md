# SCE-TEST-SECRET-FIX — stop SCE's own acceptance test from carrying a secret-shaped literal

Campaign: CTO-STATE-12-17. Master ruling (c), 2026-12-17T14:16Z: fix first, no suppression, and its
own PR, separate from SCE-GITLEAKS-FP (#222, merged as e6a8c08e).

## SPEC

`tests/test_state_runtime_acceptance.py:270` assigns a literal to `L9_STATE_CURSOR_SECRET` (gitleaks
`generic-api-key`, sha256 `dc38f5ab366ec1c57d830c432e446b7ada039665db07911250a90c2e6df48eb9`). It has
no reviewed precedent.

- Acceptance: gitleaks with the Core `.gitleaks.toml` reports 0 findings over the PR head (whole
  tree), with no `.gitleaksignore` or config change in this PR.
- Acceptance: `tests/test_state_runtime_acceptance.py` passes and still exercises the same code path
  with the same assertions. Before and after runs are recorded; no assertion is weakened, removed or
  skipped.

1. Replace the literal with a value generated at run time (for example `secrets.token_hex(32)`), or
   one derived so it is clearly not a secret, keeping the test on the cursor-secret path it drives
   today. If the test depends on a fixed value, derive the expected value from the generated secret
   inside the test; if that cannot be done without changing what is asserted, stop and ask.
2. Run that test file and the nearest affected test group, and record both.

## WRITE PATHS

- `tests/test_state_runtime_acceptance.py`
- `docs/campaigns/CTO-STATE-12-17/lanes/SCE-TEST-SECRET-FIX.md`

## MANDATE

Architecture frozen. Never suppress the finding, weaken the gitleaks config, skip the test or weaken
an assertion. Never paste the literal into chat or the PR; refer to it by file:line and sha256 only.

## Change

`"L9_STATE_CURSOR_SECRET"` in the node's environment is now `secrets.token_hex(32)` (stdlib
`secrets`), generated once per test run.

Why this keeps the code path and assertions:

- The secret reaches the runtime only through the subprocess environment. The node reads it with
  `_required_env("L9_STATE_CURSOR_SECRET")` and builds `CursorCodec(secret.encode("utf-8"))`
  (l9-state `node-image/src/l9_state_node/asgi.py:24,43`).
- `CursorCodec` requires at least 32 bytes and a key stable for the life of the process
  (l9-state `src/l9_state/cursor.py:46-48`). `token_hex(32)` is 64 ASCII bytes and is fixed for the
  whole run, since one environment dict starts the probe.
- Neither the test nor `tests/state_runtime_probe.py` reads, compares or derives anything from the
  secret's value; no golden digest depends on it. Every assertion is unchanged.

## Evidence

gitleaks 8.24.3, Core `.gitleaks.toml` (`[extend] useDefault = true`), repository `.gitleaksignore`
unchanged:

| Run | Findings |
|---|---|
| before (`tests/test_state_runtime_acceptance.py` at e6a8c08e) | 1: `generic-api-key` line 270, sha256 dc38f5ab…48eb9 |
| after, whole tree at the PR head (`gitleaks dir .`) | 0 (`no leaks found`) |

`ruff check` and `ruff format --check` pass on the changed file.

**acceptance test NOT RUN: host denied the run; CI skips it without prerequisites (Repo.mk:102).**
The prerequisites were provisioned locally (l9-state checkout and venv, mongod 9.0.9), but the session
host denied the `pytest tests/test_state_runtime_acceptance.py` run. Per CTO ANSWER it was not retried
in any form. The lane's second acceptance item (a passing run, before and after) is therefore open,
and merge waits on the master's ruling about how that run gets done. The nearest affected test group
was not run either, for the same reason.
