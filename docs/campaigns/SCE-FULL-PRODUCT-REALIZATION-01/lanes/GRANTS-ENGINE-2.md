# GRANTS-ENGINE-2: the second auditor on the main of this repository

Brief-SHA256: 7af09e5fb59e350e661a63df15c0920f6b6fa35ed6cc3b511aedf5d41b6ac7c4

A builder here can apply an auditor's test only when that auditor stands in [cto-grants.json](../cto-grants.json) on
this repository's main (lane GRANTS-ENGINE). Cursor-Governance allows two auditors for one CTO since
`db9d5a2f60fd929fbdaeca93f843e7f1c95bee83`. This adds the second.

- AC-1: the file holds both auditors, the first entry is unchanged, `grants` is empty, and
  `ops/scripts/validate_cto_grants.py` of Cursor-Governance accepts it.
- AC-2: the pull request changes that file, adds this one, and changes nothing else.
- AC-3: the file is git blob `c2b97f4657b8932ce3bd384ff9c409ee680b25b0`, sha256
  `b145492bd3f08a9a275b3391c2a017afe1c84a607fb7e9e1e6aa8a45cfa8932c`. Lane GRANTS-CG-2 gives Cursor-Governance the same
  bytes.

The record names auditors and grants no path to anyone.
