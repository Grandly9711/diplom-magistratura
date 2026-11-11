# Independent floor evidence — 08.11.2026

Base `84b2bf5d`, implementation `c5cf26e0`. One Codex, implementation and
self-review; general/independent audit deferred by owner.

`live-qualified`: **15 checks PASS, cleanup=true**, **276/276** reported source
inputs match the implementation Git bytes; the report records that exact
revision. The manifest snapshots those inputs plus supplementary conformance,
unit-test and contract sources. `prequalified-live` is the earlier 15-check PASS,
kept separately; its pre-final source hashes are not claimed to match the final
source set. No historical packet was rewritten.

```sh
python3 -I -B handoff/INDEPENDENT-FLOOR-codex-2026-11-08-evidence/verify-packet.py
```

This checks saved hashes/Git pins and recorded semantic oracles. It does not run
a fresh lab or general audit. Reproduction/provisioning and trust assumptions:
`conformance/checkpointfloor/README.md`. Narrative and open boundaries:
`handoff/HANDOFF-codex-independent-floor-2026-11-08.md`.

`root-checks`: Go 1.27.3 Debian Docker build/vet/test -race/gofmt exit 0;
**43 packages PASS / 2075 test pass events**, including **22 floor events**.
One existing Groovy runtime test SKIP; packages without tests are not counted.
`mutants`: six named semantic RED, baseline/restored PASS, using disposable source
copies. Service/incarnation pins, exact head equality above old static minimum,
confirmed CAS reply, post-persistence equality and actual recovery root crypto
are each removed separately. Build/setup failures are not detections.

## Actual qualified path

PostgreSQL 18.6, kind/Kubernetes 1.37 and nonexportable OpenBao 2.7.2 UBI KMS
produce one actual Create 201, Witness GET 404 and production outcome Sign.
Owned SecurityOperator LOGIN fixtures drive actual outcome revoke/Witness suspect;
the purpose-specific publisher uses actual root-file signing. Operator identity
issuance outside the owned fixture is not qualified. No workload Pods,
replicas=0: workload execution/rollout are not qualified.

The consumer uses a different PG primary/data volume/CA/network/label, exact
service/incarnation/enrollment pins, actual mTLS and scoped LOGIN/OID. Runtime
mounts public inputs, one cache and one scoped client credential folder. It has
no producer/authority server/root signing/KMS/Kubernetes private capability.
The report captures 41 ordinary new floor consumer processes: verify writer
6 exit 3 / 15 exit 1, verify recovery 1 exit 1; adopt writer 6 administrative
exit 0 / 6 exit 1; recover recovery 6 administrative exit 0, recover writer
1 exit 1. Every error has empty stdout; valid absence is CISuccess=false.

Actual checks include bad CA/name/SPKI/unenrolled client with active positive
control; rollback above old minimum; rollback cache plus old config after deny;
separate read-only recovery; SIGKILL 137 after remote COMMIT before local write;
TLS-proxy loss of each of three COMMIT responses; late SQL failure atomicity;
actual installed SQL digest-CAS guard removal with named semantic assertion,
rollback and restored refusal; recreated LOGIN/OID; outage without fallback;
primary restart; producer shutdown while separate authority remains available.
Exact stages/results are in report `faults`, `controls`, `floorSessions`,
`floorCommands`, `fencedProcesses` and `finalHeads`.

The authority primary/storage/operator/identity remain trusted independently
of consumer rollback. Authority backup rollback/cloning, multi-host HA, active
refresh/restoration/new-root rotation and global unseen revocations are outside
this profile. Unit authority timing is a model; actual directory permission
failure is not disk/power-loss injection. Remote equality is point-in-time,
not a promise against an advance after the final read.

`cleanup.json` checks six Docker label sets, six networks and two temporary stand
roots absent across both runs. Shared tools/images/build caches remain. Ten
runtime PEMs are parsed as PUBLIC KEY by actual OpenSSL Docker commands in
`public-material.json`; runtime artifacts contain no private-key files/markers.
Only public records, sanitized provider audit and source snapshots are retained;
no live private key/token/unseal/kubeconfig/binary. Deterministic unit seeds and
malformed refusal-test source literals do not represent live credentials.
General gate/govulncheck/independent audit were not run.
