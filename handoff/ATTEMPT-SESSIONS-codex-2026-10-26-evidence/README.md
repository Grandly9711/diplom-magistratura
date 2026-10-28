WIP AD-03/AD-04, 26.10.2026. Fresh run after source recovery.

latest-run.json: PostgreSQL 18.6, partial profile only. 3 required RED on 011,
29 GREEN, 4 semantic mutant kills (including early DDL commit), 3 installation
checks and 21 unchanged outcome oracles from 010. Constructor and retired
proposal signature are adapted explicitly; outcome conclusions are unchanged.
cleanup=true, sources_unchanged=true. Proposed cancellation is NOT implemented.

current-gate.checks.json: 11/11, Go 1.27.3, no fresh run of the five nested
live PG profiles. Historical protocol checks are revision-pinned, not fresh
reproduction of old local-preservation audits. GitHub CI was not observed.

raw-runs.tar.gz holds the complete fresh run10 and gate3. raw-files.json gives
every member SHA-256, checked by reopening the archive. Source hashes from both
reports were checked against actual files. Previous run1-run9 raw directories
were lost with /tmp and are NOT reconstructed or claimed by this packet.

The source checkpoint was recovered from 28 assistant-authored file edits;
see WIP handoff. No test/network/Git commands were replayed during recovery.
A new live run qualifies the restored bytes independently of that operation.
SQL signature records remain metadata: this is not Ed25519/DSSE, TLS, PEP,
kind delivery, scoped leases, HA/restore protection or TI-01 acceptance.
