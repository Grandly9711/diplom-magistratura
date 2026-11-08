# Trust-state delivery evidence — 08–09.11.2026

Base `88e4e099`, implementation `28dc85de`. One Codex, implementation/self-review;
general/independent audit deferred by owner. Directory date is the slice start.

Final `live-qualified`: **17 checks PASS, cleanup=true**, **291/291** reported
source inputs match its recorded implementation Git revision. Manifest snapshots
those sources plus supplementary conformance/test/contract inputs.
`prequalified-live` is the first 17-check PASS before canonical-target correction;
its prior server snapshot/hash is preserved, not claimed identical to final code.

```sh
python3 -I -B handoff/TRUST-STATE-DELIVERY-codex-2026-11-08-evidence/verify-packet.py
```

This checks saved bytes/Git pins and recorded oracles, not fresh live behavior or
a general audit. Reproduction/provisioning/limits are in
`conformance/truststatedelivery/README.md`; the handoff is
`handoff/HANDOFF-codex-trust-state-delivery-2026-11-09.md`.

`root-checks`: Go 1.27.3 Debian Docker build/vet/test -race/gofmt exit 0;
**43 packages PASS / 2119 test pass events**, including **21 delivery events**.
One existing Groovy runtime SKIP. `mutants-qualified`: seven named semantic RED,
baseline/restored PASS. Complete source, HTTP 200, redirect refusal, both leaf
SPKI checks, canonical target and actual root crypto are independently removed.
Build/setup failures are not detections. `root-before-route` and
`mutants-before-route` preserve the earlier exploratory checks.

## Actual qualified path

PG 18.6, kind/Kubernetes 1.37 and UBI OpenBao 2.7.2 produce one actual authorized
Create 201, Witness GET 404 and production KMS Sign. Owned SecurityOperator LOGIN
fixtures drive actual Witness suspect/outcome revoke; existing purpose-root
publishers sign the states. External identity issuance is not qualified.
Replicas=0/no workload Pods; rollout/execution are not qualified.

Separate production feed processes mount only public output RO, dedicated TLS
server identity, reader CA/SPKI and binaries. No signing root, producer/floor DB,
KMS or Kubernetes key is mounted. Fetch processes have public roots/baselines,
one cache, floor writer credential and separate feed reader identity. Actual
TLS 1.3/CA/name/both leaf pins, full HTTP response, root verification, remote CAS
and local durability are exercised. No proxy/DNS failover, redirect, compression,
reused connection, file fallback or automatic checkpoint recovery is supplied.

Checks include HTTP active-baseline refusal; both purpose routes/roots; bad CA/
name/server SPKI/valid-CA unenrolled client; bad-root/malformed files; unsigned
misleading metadata; controlled registered TLS responders for 202/304/type/gzip/
size/truncation/timeout; ambient proxy ignored with direct positive; actual feed
stop/restart; real floor CAS COMMIT reply loss after HTTPS with separate explicit
recovery; restored feed active replay refusal; producer shutdown before actual
expiry, unknown expired deny refusal and exact-window known replay.

One compiled redirect mutant follows a second GET and actually adopts valid
known deny through crypto/CAS/fsync. Its deliberately bad admin exit 0 triggers
`feed-redirect-followed-and-adopted`. Restored binary refuses again. It is not a
fake payload or CI success. Fault responder request journals and before/after
floor data are in `faults`/`controls`; these responders are fixtures, not production
server logic. Actual feed mount/exit records are in `feedProcesses`.

32 fetch processes: ordinary 10 administrative exit 0 / 21 expected exit 1, one
compiled mutant bad exit 0 detected. Three feed processes (including restart)
exit 0; seven ordinary fenced consumers are three baseline absence exit 3,
three known-deny exit 1 and one administrative recovery exit 0. Expected errors
have empty stdout. Administrative success grants no outcome/freshness/CI permit.

## Self-review and retained limits

`route-red`: raw authenticated TLS HTTP request with empty query unexpectedly
reads the public stream on the before server. `route-green` runs the SAME test
after IsAbs/ForceQuery guards; encoded/query/absolute aliases, foreign Host and
non-GET also refuse. Before-source matches prequalified hash. The qualified
canonical-target removal reproduces the named semantic assertion. This is a
transport-contract gap, not a claimed bypass of root signatures.

`cleanup.json` checks six Docker label sets, six owned networks and two temporary
stand roots absent across both runs, including all feed containers. Shared tools/
images/build caches remain. Ten runtime PEMs are OpenSSL-parsed PUBLIC KEY in
`public-material.json`; no live private key/token/unseal/kubeconfig/executable or
raw secret audit is retained. Source test seeds are not live credentials.

Go TLS/crypto/files are actual; authority/transfer-error/cancellation wrappers are
explicit unit models. Live sockets/COMMIT/expiry/process cases are separate.
The independently pinned roots/transports/floor, clock and filesystem/owner are
trusted. Compromised/restored feed withholding, globally unseen revocations,
recurring polling/active refresh/issuer restoration, new-root rotation, HA/load,
physical storage/power loss and whole-world rollback remain outside the profile.
General gate/govulncheck/general or independent audit were not run.
