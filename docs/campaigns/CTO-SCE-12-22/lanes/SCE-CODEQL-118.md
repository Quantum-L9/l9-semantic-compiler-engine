# CTO-SCE-12-22 — SCE-CODEQL-118

Fix CodeQL #118 `py/bad-tag-filter` (high) in `src/l9_semantic_compiler/passes/operating_rules.py`
at its root cause.

Source: Core nightly run 51290723821 on SCE main `d2488487` (issue #190). It found one new counted
alert, and the ratchet failed. The file came from SCE#227. No waiver covers the alert. The master
approved the lane under FIX-FIRST on 2026-12-23 at 09:19Z.

## Spec (acceptance)

1. Fix the defect the rule names at its root cause, with no suppression, waiver, `# codeql` or
   lgtm comment. A real parser or a structural approach is preferred to a regex over markup.
2. Add a regression test in `tests/test_operating_rules.py` over the inputs the old filter
   mishandles. It fails on main `d2488487`, passes on the PR head, and every existing
   operating-rules test still passes.
3. Compiler output for l9-state `90dfe8d9` stays byte-identical, because State declares no rules.
   Record the before and after sha256 manifests.
4. After the merge, the next nightly shows `codeql-python` going from 1 to 0, and the ratchet
   passes.

## The defect

At `d2488487`, `operating_rules.py:30` was `_MARKER = re.compile(r"<!--|-->")`. `_line` used it to
refuse rule text (`statement`, `topic`) that carries an HTML comment marker. The compiled
`AGENTS.md` and `CLAUDE.md` delimit their compiler-owned regions with HTML comments (`node_docs`
`PROSE_BEGIN`/`PROSE_END`, `HEADER_MARKER`, the `<!-- operating rules: … -->` line written by
`render_operating_rules`). Rule text that opens or closes a comment could hide or expose those
regions.

The WHATWG HTML tokenizer closes a comment at `-->` and also at `--!>` (comment end bang state).
The regex did not match `--!>`, so a rule such as `x --!>` passed the guard. That is the
incomplete markup filter `py/bad-tag-filter` reports.

The code exists to refuse comment delimiters. It does not escape text, and it does not sanitize
markup in general: other markup in rule text was copied unchanged before #227 and still is.

## Choice

The fix tests the closed set of comment delimiters, `("<!--", "-->", "--!>")`, by plain substring
on both the raw text and the whitespace-collapsed line the compiler writes.

- `<!--` also covers the abrupt `<!-->` and `<!--->` forms.
- None of the three delimiters has a case or whitespace variant, so a set of substrings is complete
  for them and needs no regex.
- Checking the collapsed line as well guards the bytes the compiler actually writes.
- The refusal message is unchanged.

Rejected alternatives:

| Option | Why not |
|---|---|
| Escape every markup-significant character | changes the compiled bytes of rules that render today (e.g. `<` and `>` in a statement), which is a behaviour change beyond the fix |
| stdlib `html.parser` | on 3.11.18, 3.12.13 and 3.13.18 here it does end a comment at `--!>` (probe: `<!-- a --!> after` gives the comment ` a ` and the data ` after` on all three). But the package allows `requires-python >=3.11` with no patch floor, and comment-end handling depends on the interpreter's patch release, so refusal would depend on which interpreter runs the compiler. The compiler must be deterministic for a given input |
| Refuse all raw HTML in rule text | widens the guard beyond comment delimiters; the mandate forbids changing behaviour beyond the fix |

## Tests

Added to `tests/test_operating_rules.py`:

- `test_every_html_comment_delimiter_is_refused`: 8 inputs, each tried as `statement` and as
  `topic`, for 16 cases. The inputs are `--!>` mid-line, `--!>` at the end, `--!>` on its own line
  between newlines, the abrupt `<!-->` and `<!--->`, `<!--` followed by a newline, a region marker
  closed by `--!>`, and a plain `-->`.
- `test_markup_that_opens_no_comment_is_copied_unchanged`: 6 cases that pin the guard's unchanged
  scope. Mixed-case `<SCRIPT>…</Script>`, a tag with attributes, an unclosed `<b`, a newline inside
  a tag (collapsed to a space), `</script >` and `</SCRIPT\t>` variants, and near misses (`<!-`,
  `-- >`, `-- ! >`, `<! --`) are all copied with whitespace collapsed, exactly as before.

Results:

- At main `d2488487` with only the test file replaced: `python -m pytest -q
  tests/test_operating_rules.py` gives 6 failed, 45 passed. The six failures are exactly the three
  `--!>` inputs, each as `statement` and as `topic`.
- At the fix commit `ed8ce19`: 51 passed.
- `tests/test_operating_rules.py`, `tests/test_node_docs.py`,
  `tests/test_agent_instructions_claude.py`, `tests/test_node_repo_contracts.py` and
  `tests/test_node_birth.py`: 125 passed, 1 skipped. The skip is `test_node_birth.py:483`, which
  needs `L9_GATE_RUNTIME_PYTHON`. It is environment-gated and already existed.
- `ruff check` and `ruff format --check`: clean.
- Full suite: NOT RUN in-session (the execution gate refuses it).

## State 90dfe8d9 byte identity

I ran `tools/g1d_state_witness.sh` with l9-state `90dfe8d9c0103acb89e7ce66c373be65be7ce136` on two
compilers, and wrote `sha256sum` over every file of the birth-closure output (48 files):

| Compiler | birth-closure | Manifest sha256 |
|---|---|---|
| main `d2488487` (before) | exit 0 | `1b405c80fbf8504237e4d801aa50295656513fbc6a84bc46b6a16f220f6e6735` |
| `ed8ce19fc5daa01ffdddb360151d98c5a32c0412` (after) | exit 0 | `1b405c80fbf8504237e4d801aa50295656513fbc6a84bc46b6a16f220f6e6735` |

The manifests are identical. This includes `conformance/node/AGENTS.md`
(`08d75f54a50d1474acf64149f92c5a980c8de3352aff22a76b9d729fe3d51537`) and `closure.json`
(`505a831e…39d2`). The witness's own runner step exits 2 on both, with the known fixture-ir v1/v2
binding refusal on main that SCE#226 fixes. That refusal is unrelated to this lane.

## Audit finding F-239-1 (2026-12-24)

The PR audit (P2) found that a rule's `authority` reaches the compiled document as well:
`render_operating_rules` writes it in backticks. `_authority` never applied the delimiter guard. The
rules file always contains its own authority string, so `docs/rules.yaml#--!>` and similar values
passed the "fragment occurs in its file" check. The base behaves the same.

Fix (code commit `9c4c6896cec0900c5478e7c84638d411ebf51afc`): `_authority` applies the same
comment-marker refusal and names the rule's `authority` field.

- New test `test_an_authority_carrying_a_comment_delimiter_is_refused` covers 4 authorities:
  `#--!>`, `#-->`, `#<!--`, and `#<!-- l9:product-prose:end -->`. At main `d2488487` it gives
  4 failed. At the head, `tests/test_operating_rules.py` gives 55 passed.
- The five operating-rules and node-docs test files give 129 passed, 1 skipped (the same
  environment-gated skip as before).
- l9-state `90dfe8d9` output at `9c4c689` is byte-identical again, with manifest
  `1b405c80fbf8504237e4d801aa50295656513fbc6a84bc46b6a16f220f6e6735`.

## Alert closure

No CodeQL CLI is available in this session, so the alert was not re-scanned locally. Its status is
UNKNOWN until the next Core nightly. The only markup regex in the file is removed. The remaining
regex, `_ID` (`[a-z0-9]+(?:-[a-z0-9]+)*`), contains no markup. Acceptance item 4 is verified after
the merge, from the nightly.

## Non-goals

No change outside `operating_rules.py`, its test file and this spec. No waiver, no suppression, no
weakened test, and no change to which rules compile or to their rendered bytes.
