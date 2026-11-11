# V2 publication job evidence

[Implementation and qualification](../HANDOFF-codex-trust-state-jobs-2026-11-11.md).
The source binding records the 13 implementation paths in `ac6a400b` and matches
them to the final live and source-gate inventories. Invocation records carry
the observed command exits.

- `live-02` is the qualified run with 11 checks, 23 CLI invocations, exact source
  pins and successful cleanup. It includes both observed COMMIT reply losses,
  two root-signed Outcome snapshots and a separate consumer adoption.
- `live-01` is the failed run with successful cleanup. Its changed input
  snapshots preserve the status serialization and oracle that failed.
  `log-redactions.json` records the removed disposable claim-token literals
  in the two PostgreSQL logs. SQL error and event lines are retained.
- `current-gate-02` records 12 successful current checks and the missing
  `45512a8` historical revision. The saved race log is checked for complete
  package and test lifecycles and zero failures.
  `historical-protocol-with-main.json` records the successful rerun of the
  historical check using the original main checkout's read-only Git objects.
- `mutations-02` contains the initial and restored GREEN logs and three named
  semantic RED results. `saved-signatures.json` contains the OpenSSL results.

```sh
python3 -I -B handoff/TRUST-STATE-JOBS-codex-2026-11-11-evidence/verify.py
```

The verifier checks the exact file inventory, saved results and code commit.
Rehashed copies with an explicit Go FAIL, cleanup=false or a changed source
binding were refused. The restored copy passed.
The live PostgreSQL tmpfs profile covers reply loss and re-read on running
servers. This packet records author qualification of the publication job slice.
