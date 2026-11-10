# Saved v2 trust-state publication and delivery evidence

Code: `34c1aab7e358b246e0fee968264529e506a82384` on base
`028a36de9b1c2811f573dec793df811231845e75`;15 changed paths.
Scope and open gates: `../HANDOFF-codex-pod-trust-state-2026-11-10.md`.
Author/self-review: solo Codex; independent/general audit deferred.

`live-03/report.json` is the qualified run:16 checks, cleanup=true,
sourcesUnchanged=true.22 publisher processes (13 success/9 refusal),21 fetch
processes (9 success/12 refusal),8 current processes,2 historical offline runs.
One actual Create201/eight independent Witness reads/one KMS envelope, with
unchanged producer accounting. Actual SQL roles, RC semantic control, source
locks, atomic rollback, three publisher COMMIT losses, one independent floor
COMMIT loss, exact forward recovery, bad-root/TLS/profile/purpose refusals and
sticky deny/expiry/rollback checks. Public snapshots and consumer inputs remain;
private credentials/runtime state were removed.

`live-01` and `live-02` remain explicitly failed drafts, with their runner source
snapshots: duplicate029 installation and string-vs-integer OID oracle comparison.
These failures do not count as security detections. Both have confirmed cleanup.
The qualified runner uses actual operator events, not operator-authored denial
fixtures. Initial active states remain explicit trusted enrollment fixtures.

`current-gate-02` binds the final source set: current build/vet/gofmt/race/evidence
checks and five PG nested vets pass. Root Go:48 passing test packages,2679 PASS
events,0 FAIL, one existing Groovy SKIP. `current-gate-01` is the earlier complete
run with the older harness version. Both overall gates exit1 only for the absent
historical revision45512a8. No historical failure is converted to acceptance.
`unit-01.jsonl` is the initial focused race run:4 packages/717 PASS/0 FAIL.

`mutations-01` records five copied-source GREEN→named RED→restored GREEN controls.
The exact-scope mutant snapshot is losslessly base64 encoded to preserve its
actual trailing-space byte; the verifier decodes and hashes the tested bytes.
All other mutation snapshots remain direct text. No executed mutant was trimmed.
`cli-controls-01` records two compiled administrative-error exit controls.
`consumer-refactor-check.json` compares the old consumer AST methods and scenario
sequence against the exact base commit. `openssl-verification.json` records17
actual valid saved-byte signatures and two deliberately invalid controls, using
manual DSSE PAE plus OpenSSL, separately from Go. `test-verifier.py` exercises the
actual checker core on disposable rehashed copies; explicit FAIL/cleanup/source
changes must all reject, then restored evidence must pass.

`source-bindings.json` binds708 code/data inputs to the code commit and three
prepared tool inputs by hash. Two temporary control-script paths alias the exact
new committed script bytes. Earlier harness versions use retained snapshots.
`MANIFEST.sha256` pins the exact file set. Hashes and logs provide consistency,
not external authentication or independent coverage. Verification:

```sh
python3 -I -B handoff/POD-TRUST-STATE-codex-2026-11-10-evidence/verify.py --repo .
```

The verifier reads public evidence/Git only. Mathematical signature verification
can be repeated using `verify-signatures.py --output /tmp/pod-state-math.json`.
Use `-I -B` to avoid bytecode inside this sealed packet. The owned lab used cached
Debian/UBI Docker assets only. Production root custody/refresh/HA/physical crash,
unknown withheld revocations, full architecture acceptance and historical
reconstruction remain open; an administrative receipt never grants CI success.
