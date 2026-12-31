# GRANTS-ENGINE: the auditor record on the main of this repository

Brief-SHA256: 222b643895476a9cdb2b6e98070f1290eca0f33f5f3a713ee14ae32a5e192ac5

`audit_patch.py receive` of Cursor-Governance accepts an auditor's test only when the auditor stands in
`docs/campaigns/<campaign>/cto-grants.json` on the main of the repository the test is for. Cursor-Governance has that
record and this repository did not, so no builder here could apply one.

- AC-1: [cto-grants.json](../cto-grants.json) has the bytes of the same path at
  `Quantum-L9/Cursor-Governance@93f84d1d23ccbc1272c0a88a13124a338e2a36e4`
  (sha256 `815bb819c09477759c3fc5fcb18e0554869fc024c707b4bfc63b553cd7b53e1e`), and `ops/scripts/validate_cto_grants.py`
  accepts it.
- AC-2: the pull request adds these two documents and changes nothing else.
- AC-3: neither file is in the built wheel or sdist. Both were built from this tree and listed.

The record names one auditor and grants no path to anyone.
