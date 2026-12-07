# Candidate receipts: CAND-C2 and CAND-F02

**These are candidate-only observations. They are not qualification.** They admit, register and
promote nothing, and they grant no authority (L9-EVIDENCE-001, L9-PROMOTION-001). Every input not
in the admitted baseline (`Quantum-L9/.github` v3.47.0, `95015fcb19fa5125073d38b1f706088676853598`)
is labelled candidate in the receipts.

They are committed here so that an independent auditor can verify them from a clone. The
lane specification is `docs/campaigns/scu-2026-12/CAND-EVIDENCE.spec.md`.

## Verify

```bash
cd docs/evidence/scu-2026-12/cand-receipts
(cd CAND-C2 && sha256sum -c SHA256SUMS)
(cd CAND-F02 && sha256sum -c SHA256SUMS)
sha256sum CAND-C2/CAND-C2.tar.gz    # 3cc5f1c1e6429d24e916237f8ee4f0355fd431b0bf2bab931138544ce50e6fad
sha256sum CAND-F02/CAND-F02.tar.gz  # 5ecacd2d6b1aeb21bdee590c717c8fafe7376bf6c39a16649081bbabce4baf10
```

- Each tree is byte-identical to the contents of its tarball.
- The tarballs were built with
  `tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - <DIR> | gzip -n`.
- Ruff excludes this subtree via `ruff.toml`: the `driver/*.py` bytes are pinned by the digests
  above.

## CAND-C2: identity-assurance

| Pin | Value |
|---|---|
| Compiler | `9ce57a2358093005c1e7990bacf6aae9a32006ef` (executable `sha256:2716927ba0f97253371e6b1581b55d39f92b6bc4f189ff9b0222d01020c3cbee`) |
| .github admitted baseline | `95015fcb19fa5125073d38b1f706088676853598` |
| .github main | `aa10386465ed4945be11b1ce4c37678c8219fd39` |
| .github #324 (candidate) | `2755b8097e580c0b792e440c8165498d6d41cc86` |
| `SHA256SUMS` | `99bcf08e2ce5fd6698afd83c909626dd45c911adddb113f7dd24246361679212` (60 files) |

```bash
AUTH=<non-shallow Quantum-L9/.github checkout>; ENG=<this repo at 9ce57a2358093005c1e7990bacf6aae9a32006ef>; S=<scratch>
python3 -m venv $S/venv && $S/venv/bin/pip install -q -e $ENG
git -C $AUTH fetch -q origin +refs/heads/main:refs/remotes/origin/main +refs/pull/324/head:refs/l9-scratch/pr324
for p in A B; do $S/venv/bin/python -I CAND-C2/driver/cand_c2.py $AUTH 95015fcb19fa5125073d38b1f706088676853598 $ENG $S/work-$p $S/out-$p \
  baseline=refs/remotes/origin/main=95015fcb19fa5125073d38b1f706088676853598 \
  main=refs/remotes/origin/main=aa10386465ed4945be11b1ce4c37678c8219fd39 \
  pr324=refs/l9-scratch/pr324=2755b8097e580c0b792e440c8165498d6d41cc86; done
diff -r $S/out-A $S/out-B   # each out-<p> equals CAND-C2/run
```

## CAND-F02: State harness data_files and path identity

| Pin | Value |
|---|---|
| Compiler | `a162e9e8a1090c8baccef8a19a1d6d72068f68b1` (executable `sha256:15e0df6baba188a6cafe08db16c5e28e5efe62f553bf1ec017253dd840bfba38`) |
| .github main | `aa10386465ed4945be11b1ce4c37678c8219fd39` |
| .github #317 (candidate) | `40c80b4b9ed7100698084902705c9af8bf85638f` |
| .github #329 (candidate) | `9bb95cb4070ecd8ec8867801390faa8332fd4ec7` |
| Quantum-L9/l9-state | `354a177e0fa7e3e50d7954df00ea9b5f796fccf7` (read-only) |
| `SHA256SUMS` | `284e66bb949b14e104e671f7f2205292c69f7f35f0e7ee1c0164517b7ba414c7` (2 files) |

```bash
STATE=<Quantum-L9/l9-state clone with 354a177>; AUTH=<non-shallow Quantum-L9/.github checkout>; ENG=<this repo at a162e9e8a1090c8baccef8a19a1d6d72068f68b1>; S=<scratch>
python3 -m venv $S/venv && $S/venv/bin/pip install -q -e $ENG
git -C $AUTH fetch -q origin +refs/pull/317/head:refs/l9-scratch/pr317 +refs/pull/329/head:refs/l9-scratch/pr329 +refs/heads/main:refs/remotes/origin/main
for p in A B; do $S/venv/bin/python -I CAND-F02/driver/cand_f02.py $STATE 354a177e0fa7e3e50d7954df00ea9b5f796fccf7 $AUTH $ENG $S/out-$p \
  main=aa10386465ed4945be11b1ce4c37678c8219fd39 pr317=40c80b4b9ed7100698084902705c9af8bf85638f pr329=9bb95cb4070ecd8ec8867801390faa8332fd4ec7; done
diff -r $S/out-A $S/out-B   # each out-<p>/result.json equals CAND-F02/result.json
```

Each driver loads its sibling drivers by path (`cand_c2.py` loads `cand_a.py` and `cand_a2.py`),
so run it from the `driver/` directory where they sit together.

## CAND-C2-CC1: CC-1 addendum (units and the auditor's rule)

`CAND-C2-CC1/` answers the auditor's CC-1 discrepancy without modifying `CAND-C2/`.

- **What the CAND-C2 counts were:** admitted / candidate_changed / candidate_new over the
  *declared* manifest closure (`CAND-C2/driver/cand_a2.py:44-95`). The declared totals are 121,
  123 and 126.
- **The auditor's rule, measured:** under an instrumented `_GitObjectStore.blob_at`, the counts are
  82/0/0, 84/10/2 and 86/13/2, matching the auditor.
- **The "5 vs 2" at #324:** the receipt's 5 are new schema files, none of them a coordinate source.
  The 2 are the two coordinate sources whose blob differs (actor_registry, surface_registry).

Verify with `(cd CAND-C2-CC1 && sha256sum -c SHA256SUMS)`. The tarball sha256 is
`77c8d7c11f10a5f2ea4bde10d80e34b32b9297aea26abec9f6d6ee74fc26e149`.
