# Qualified Executor capsule v2 — author evidence

Code `095ff59e1468163c124227faf3ceb54683474d79`, base `4361d130`;
solo Codex/self-review/local commits; general audit deferred.
[Scope, exact implemented/tested/open boundaries](../HANDOFF-codex-executor-capsule-v2-2026-11-09.md).

| Evidence | Outcome |
|---|---|
| `live-04` |12 checks: actual001–023 intake/Guard/marker/consume, two PG instances/CA, loopback mTLS, exact one-POST/no replay, independent post-TLS revoke, restored files, actual lost head-read COMMIT, signature/scope/ACL/OID/CAS; cleanup/source pins true |
| `mutations-02` | Five copied-source full GREEN/named semantic RED/full restored GREEN cycles for head Active/recheck, exact image, pre/post-TLS authority |
| `v1-boundaries-01` | Original four version/body/bootstrap/consume/fallback controls remain effective |
| `qualification-boundaries-01` | Original three qualification enrollment/root/time controls remain effective |
| `current-gate-02` | Current build/vet/race/gofmt, evidence suites and five nested vets pass;46 tested packages/2328 test PASS/zero FAIL/old Groovy SKIP; historical-only failure remains |

The required overall gate stays exit1/accepted=false on missing historical Git
tree `45512a800a3db5471acf5e532b513176fa11b4a1`. This is not hidden as PASS.
Successful HTTP201 is receipt metadata only: Operation remains indeterminate,
Attempt executing/may_have_been_sent, use/budgets consumed and hold retained.
No ownership, terminal success, refund, retry, adoption or v2 outcome is inferred.

New public code is an explicit qualified v2 reference entry point; default v1
entries/Policy JSON/goldens remain separate. New SQL is an independent management
schema, not a change to old001–023. Runtime mounts only its own read-only client/
public files. Signing/CA/server keys and both database volumes stay outside them.
Images are pinned cached Debian Go1.27.3/PostgreSQL18.6; no Alpine/download/user
cluster. Both disposable instances, networks, volumes and private files are owned
by the stand and cleaned. Module/build caches are outside source inventories.

Platform facts/qualification issuer are controlled fixtures and the target API
is loopback mTLS, not Kubernetes. Earlier candidate Running Pod probes are separate
evidence. Production issuer/current Kubernetes facts, API admission, independent
default-aware Witness/Pod/outcome consumers, whole authority restore/incarnation
fencing and physical root custody remain open. Local restore protection assumes
the independent head authority itself has not been rolled back.

The outer capsule and inner platform qualification are independently OpenSSL-
signed outside runtime mounts. Native Go verifies exact bytes and current pins.
The inner-signature fault is re-signed by the correct outer root and forward-
published at a matching revision/hash so it cannot pass via wrong outer crypto.
Independent read-only head revocation completes TLS but permits no HTTP; consumed
use stays burned. A fresh restored-file process still sees that independent head.
A controlled PG TLS proxy drops the real read COMMIT completion and the result is
withheld before marker/spend. This is an owned fault fixture, not a hostile-network
security or crash-consistency proof.

Real LOGIN tests require exact SQLSTATE/reason for cross scope, SET ROLE, stale
transaction, publisher/data privileges and dropped/recreated OID. Owner publication
requires exact revision/digest; even intentionally granting reader publisher
EXECUTE cannot replace actual SESSION_USER owner identity. Removing enrollment
scope actually returns a foreign head; restoring refuses. Removing digest CAS
actually accepts stale publication; transaction rollback restores data/function
and the same stale call then refuses. No syntax/compile/setup error counts.

## Reproduce

Use fresh output directories and prepared cached tools/images/modules as described
in [`conformance/executorqualified/README.md`](../../conformance/executorqualified/README.md).
The final current gate ran in pinned Docker with public caches at its existing
fixed paths. Freeze all inventoried inputs throughout a run.

Check this public packet and its current source bindings from the repository root:

```sh
python3 -I -B handoff/EXECUTOR-CAPSULE-V2-codex-2026-11-09-evidence/verify.py --repo "$PWD"
```

`verifier-controls.json` records full GREEN → rehashed named RED → restored GREEN
for an injected Go `Action=fail`, mandatory cleanup failure and incorrect source
hash. The report remains unchanged when FAIL is injected: the checker reads raw
events rather than trusting the recorded exit code. These controls run only in
temporary public copies; `check-verifier.py --repo "$PWD" --output <new-file>`
repeats them. Store a repeated report outside this sealed packet.

## Preserved development attempts

- `regression-01`, `qualified-01`: initial successful Go compatibility/integration
  runs, followed by expanded final tests.
- `live-01`: incorrect fixture override unpacked an already prepared dictionary
  as a pair; setup ValueError, false status and source snapshot retained.
- `live-02`: successful intermediate8-check dual-primary run.
- `live-03`: runtime/ACL/OID/scope control pass, but the CAS control gets SQL42601:
  pg_get_functiondef lacked a terminator for a persistent psql fixture. This wrong
  reason is rejected, never a semantic detection. False report/snapshot retained.
- `live-04`: corrected statement terminator and added actual lost-read-COMMIT
  check; all12 accepted cases and both named SQL controls pass.
- `mutations-01` and `current-gate-01`: earlier successful current Go snapshots;
  final02 inventories include the completed live fixture. Production Go code/
  assertions are unchanged across those two runs.

`source-bindings.json` binds final inputs/code revision; `MANIFEST.sha256` covers
the exact packet file set. The consistency checker reads raw Go JSON for FAILs,
requires full green/named RED/restored green, validates runtime receipts/state,
mandatory cleanup/source pins and the explicit historical blocker. Unkeyed hashes
and author logs are not an independent execution/architecture acceptance or an
external timestamp. The seven new removal controls prove their specific cases,
not exhaustive requirements coverage.
