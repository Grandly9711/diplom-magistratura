# Signed trust-state publication evidence — 08.11.2026

Implementation `97656037`, explicit RC follow-up `6492dbe2`, base `ed24639a`.
One Codex, self-review only; general/independent audit deferred by owner.

`live-qualified/report.json`: **18 checks PASS, cleanup=true**. All **253**
reported inputs match `6492dbe2`. `qualified-97656037` separately preserves the
17-check implementation profile; its 253 inputs match that commit. `manifest.json`
pins both to exact Git bytes and includes 448 current source snapshots plus two
older differing files. Supplementary snapshots include tracked internal/cmd/
conformance/sql inputs, module pins and the retained historical SQL baseline;
this does not turn historical packets into new acceptance.

`root-checks`: Go 1.27.3 Debian Docker, build/vet/test -race/gofmt exit 0;
43 packages PASS, 2009 test pass events, including 41 publication events.
One legacy Groovy runtime test SKIP; packages without tests are not counted.
The later follow-up changes SQL/Python/docs only; qualified Go inputs are the
same bytes. No general gate, govulncheck or independent audit was run.

`mutants-qualified`: baseline PASS, eight named Go semantic RED, restored PASS.
Actor OID, exclusive expiry, epoch/scope, actual root signature, file rollback/
fork and deny-only signer are removed separately in disposable copies. A live
SQL control actually removes the RC guard, verifies installed `prosrc`, detects
`publisher-non-RC-context-accepted`, restores the original, and gets 22023 again.
Compile/setup/control failures are not detections.

## Actual qualified path

The producer performs one actual authorized Create 201, Witness GET 404 and
production OpenBao KMS Sign before revocation. Replicas=0; the test explicitly
checks no workload Pods. Image execution and rollout are not qualified.

Actual source LOGINs produce outcome revoke and Witness suspect/revoke events.
Those operator calls use owned psql LOGIN connections on the disposable PG;
external SecurityOperator identity issuance/authentication is not qualified.
The one-shot purpose-specific publisher has its own DB mTLS credential and
explicit operator root file. Tests cover atomic source/outbox rollback, late
acceptance rollback, signed stale revision refusal, a source event actually
blocked through file delivery, all three lost COMMIT completions, refusal to
deliver SQL-accepted invalid root signatures, role/purpose/OID separation,
rotation blocking and actual 30-second expiry. Root signatures are independently
verified by OpenSSL. Local delivery uses the real monotonic Linux file adapter.

Public-only consumers run with network disabled and a separate binary mount,
then repeat after PG/kind/KMS shutdown. At the SAME external AsOf, old active pins
remain valid controls and new deny pins reject. **10 processes: 6 exit 3, 4 exit
1, none exit 0**. Valid absence never becomes CI success. Publisher process exits
are separate: 12 delivery exit 0 and 10 expected exit 1; three paused fixture
processes are recorded separately. Sanitized provider audit has one completed
production Sign and no adversarial KMS re-signs.

State v1 is root-signed, but the accompanying Source metadata is outside that
payload and is not an offline signed event proof. This is deny-only operator
file custody, not root KMS/HSM custody. No active issuance, daemon, periodic
refresh, network distribution, root rotation or consumer checkpoint is claimed.
Old distributed snapshots with old pins remain usable until their own expiry.
Host/process crash and injected fsync/rename errors are not qualified.

## Preserved diagnostic runs

| Directory | Observed result | Acceptance |
| --- | --- | --- |
| diagnostic-record-alias | SQL record/alias conflict | no |
| diagnostic-OID-wire | PostgreSQL OID string vs numeric DTO | no |
| diagnostic-rotation-alias | SQL rotation alias conflict | no |
| prequalified-live | 16 checks PASS | intermediate |
| qualified-97656037 | 17 checks PASS | exact initial commit |
| diagnostic-SQL-control-DDL | unterminated fixture DDL; mutant not installed | no detection |
| live-qualified | 18 checks PASS incl. actual SQL removal/restoration | final |

All seven stands reported cleanup=true. The three initial diagnostic SQL snapshots
match their originally reported hashes; no failed packet was rewritten as PASS.
The SQL control diagnostic remains a failed harness result.

`cleanup.json` independently checks the owned 14 label sets/14 networks (including
seven kind cluster selectors) and seven actual temporary stand roots are absent.
Shared images, tools and caches remain. `public-material.json` records actual
OpenSSL PUBLIC KEY parsing of all 15 saved PEMs and absence of live private-key
files/markers. No live private keys, token/unseal/raw secret audit, kubeconfig or
binary is included. Deterministic unit seeds are test source, not live credentials.
One pinned legacy test source also contains a malformed PRIVATE KEY marker with
the literal `TEST-ONLY-SECRET`; it is a refusal fixture, not parseable key material.
The private-marker check is scoped to runtime/public artifacts; this source
literal is separately recorded in `public-material.json`.

To check saved byte integrity, source/Git pins and recorded result consistency:

```sh
python3 -I -B handoff/TRUST-STATE-PUBLICATION-codex-2026-11-08-evidence/verify-packet.py
```

This command checks the packet, not fresh live behavior. Reproduction commands,
capability boundaries and provisioning are in `conformance/truststatepublish/README.md`
and `handoff/HANDOFF-codex-trust-state-publication-2026-11-08.md`.
