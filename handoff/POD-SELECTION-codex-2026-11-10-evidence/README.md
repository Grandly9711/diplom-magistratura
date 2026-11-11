# Qualified Pod selection author evidence — 10.11.2026

Code `dce355cd3ecf1823f18a9e0acde8527fa0d7f6dc`, base `67efc0ed`.
[Implementation and limits](../HANDOFF-codex-pod-selection-2026-11-10.md).
Solo self-review/local commits; general audit deferred. This is author evidence,
not independent acceptance, terminal v2 success or production certification.

| Record | Observed result |
|---|---|
| `live-02` |14 checks PASS; actual001–025 and independent head PG, real Executor/Witness/selector;2 Create201,40 GET/List responses,7 selections across2 isolated DBs; cleanup/source pins true |
| `mutations-02` |4 named semantic RED controls, each bracketed by full GREEN;4 tested packages/506 test PASS per green |
| `pod-regression-live-01` |Previous14-check signed Pod scenario passes with025 and shared Assess |
| `pod-regression-mutations-01` |Previous5 Pod controls retain named RED/restored full GREEN;4 packages/506 test PASS |
| `current-gate-02` |Build/vet/gofmt/race/evidence suites/5 driver vets pass;47 packages/2446 test PASS, zero FAIL, old Groovy SKIP; gate exit1 only missing historical45512a8 tree |
| `openssl-verification.json` |15 Pod envelopes and3 trust bundles verified by standalone PAE/OpenSSL3.5.7 without project Go |
| `source-bindings.json` |634 current-source hashes checked against code commit;3 cached tools;15 changed paths |
| `cleanup-observation.json` |No owned aprime containers/networks or private runtime residue; private root0700 |

`live-01` remains FAIL: its final counter expected7 in the second isolated DB,
which correctly held1; the first held6. The exact original runner snapshot is
bound to the saved source digest. The final runner asserts both counts and
their sum and includes additional SQL field/OID negatives. Initial `unit-01`,
`mutations-01` and `current-gate-01` are retained earlier successful checks;
they are not relabeled final-current inventories. No historical packet changes.

The actual lock, CAS, late-write rollback, lost recorder COMMIT and scope probes
are author-run controls with complete public lab process/SQL/audit records.
Raw synthetic owned-lab objects/signatures are public. Each runtime received its
own client keys; only Witness received its signing key. Admin/CA private keys
remained outside client mounts, and all private fixtures were removed. There is no user-cluster
credential, real KMS invocation, Alpine, new download or remote deployment.
Qualification/current enrollment publication remains an explicit operator fixture
and the existing qualification90s/capsule30s bounds are retained.

```sh
python3 -I -B handoff/POD-SELECTION-codex-2026-11-10-evidence/verify.py \
  --repo /home/user/Documents/diplom-magistr-main
python3 -I -B handoff/POD-SELECTION-codex-2026-11-10-evidence/verify-envelopes.py \
  --output /tmp/pod-selection-crypto-recheck.json
```

`verify.py` checks saved consistency: manifest/file set, explicit absence of Go
FAIL in green logs, named RED causes, completions, cleanup/source flags, exact
byte/context references, real actor/URI inventories, unchanged terminal/binding/
outcome/hold state, historical recovery, failed-run source and optional current
source hashes. It does not replay live currentness. The separate crypto command
actually re-verifies signatures. `check-verifier.py` requires rehashed injected
FAIL/cleanup/source faults to fail in public packet copies, then restored GREEN.
The unkeyed manifest can be recomputed; it is not authenticated provenance.

Selection is immutable historical metadata, never a future-use capability.
Terminal v2 verdict/binding, outcome/freeze/KMS/offline verification and production
qualification/custody/restore/HA/GitOps remain separate OPEN stages.
