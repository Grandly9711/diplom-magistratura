# Native Pod v2 body prerequisite — author evidence, 09.11.2026

Code revision: `d52e717632c81a31eb150d249427773cc8db2f84`; base `610add3f`.
Solo Codex with self-review/local commits. General audit is deferred. This packet
does not accept the complete v2 design or enable production v2 dispatch.

| Evidence | Recorded outcome and scope |
|---|---|
| `go-01` | build/vet/race/gofmt exit0;44 tested packages,2201 test PASS, zero FAIL; one old Groovy test SKIP |
| `mutations-01` | Full GREEN, four named semantic REDs, full restored GREEN after each; cleanup/source pins true |
| `live-03` | Native Go codec+actual Go DSSE over17 independently retained-key fixtures,16 signed negatives; direct API16 Forbidden, binding removal201/restoration403, positive201 and actual Running Pod; cleanup/source pins true |
| `v1-live-02` | Actual supported v1 PEP/Witness/PG selection/finalization/freeze/UBI OpenBao KMS regression23 checks/13 envelopes; unchanged cases/budgets, cleanup/source pins true |
| `current-gate-01` |12/13 accepted checks; historical protocol exits1 on missing `45512a800a3db5471acf5e532b513176fa11b4a1`; overall accepted=false and sources_unchanged=true |

New product fields/code do not change the original v1 body validator, old signed
document schemas, SQL, FSM/formal or historical goldens/evidence. v2 body validation
does not enroll a platform, SA UID, image repository or trust anchor. A matching
`QualificationRef` label does not permit consume. Version selection remains
explicit through the frozen PEP wire and refuses unsupported transport before TLS.
Read the [bounded handoff](../HANDOFF-codex-running-pod-v2-2026-11-09.md) for the
implemented/tested/target distinction and the remaining platform authority gate.

The native live fixture verifies **proposal-only**, not production release,
DSSE messages with an independently retained public key, then calls the actual
product body codec. Its candidate direct-API principal is outside production PEP.
The different Go PEP tests independently verify actual production-profile release
signatures before requiring qualification refusal. The v1 live path remains the
supported real release/Guard/PEP regression. No candidate Running Pod is claimed
as independent Witness evidence, deployment success or a signed v2 outcome.

The owned tuple is cached kind0.33.0/Kubernetes1.37.0/Cilium1.20.4, pinned Debian
Go1.27.3/PostgreSQL18.6 and UBI OpenBao2.7.2; local candidate image is immutable
`docker.io/library/aprime-running-pod-candidate@sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323`.
Runtime UID/GID10001, zero effective capabilities, token/checked secret/socket
absence, protected admitted fields and HTTP200 were observed. These checks
qualify this candidate tuple, not arbitrary workloads or a physical trust domain.
No Alpine image, user cluster, broader rights, longer TTL/budget or failed-negative
skip was used. Public module/build caches are outside source inventories.

## Reproduction

Use fresh output paths. Public cached tools/images/modules must exist; their
preparation and the two bounded commands are in
[`conformance/runningpodv2/README.md`](../../conformance/runningpodv2/README.md).
The existing unchanged v1 regression entry point is:

```sh
python3 -I -B conformance/signaturescope/check_live.py \
  --output handoff/native-v2-new-v1-regression \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl
```

`go-01/run.py` records the full Go commands in the pinned Go Docker image with
read-only source/module mounts and a writable public build cache. The required
`scripts/check-aprime.py` ran in the same image with public cache mounts at its
existing fixed paths; no gate code or historical revision was changed. Freeze
all inventoried inputs, including conformance README files, while checks run.

## Failed/preliminary attempts retained

- `codec-red` and `codec-before.go.snapshot`: initial TDD control delegates v2 to
  unchanged v1 and fails the valid-v2 assertion; `codec-green` passes after native
  implementation. This is a development control, not a defect attributed to v1.
- `profile-green`, `profile-green-02`: preliminary bootstrap fixture could refuse
  nil DTO fields for the wrong reason. They are not accepted profile evidence.
- `profile-green-03`: explicit fixture-decode controls expose wrong-capitalization
  JSON tags. The setup failure is not a semantic detection. Snapshots are retained.
  `profile-green-04` fixes the tags; final mutation/full-Go runs additionally use
  a valid-v2 positive control and specific v1 session-error boundary.
- `live-01`: map input to the intentionally struct-only strict JSON decoder
  fails before test Mutate use. The final closed typed17-case DTO fixes the
  fixture without widening the decoder. Cleanup=true; this run remains false.
- `live-02`: successful intermediate native candidate run; `live-03` pins the
  final code/conformance files after added guards/tests and README.
- `v1-live-01`: all23 behavioral cases pass, but adding a README changes its
  mandatory source inventory. `passed=false`, `sourcesUnchanged=false` remain;
  `v1-live-02` is the accepted fixed-source repeat.
- `verifier-setup-failure.json`: the first packet verifier compared a plain
  hexadecimal hash with a `sha256:`-prefixed binding. The false mismatch and old
  verifier snapshot are retained; final verification compares the same format.

## Packet consistency

`MANIFEST.sha256` covers the exact packet file set. `source-bindings.json` binds
the current code inputs, including fixtures/schemas and command sources. Optional
`--repo` compares those inputs to the current checkout. Go JSON is checked for
explicit FAIL, complete package/test counts and the single expected test SKIP;
mutation REDs must name their intended assertion. Native DSSE/API/runtime results,
mandatory cleanup/source pins and the historical blocked status are checked.
Preliminary failures are retained separately and never relabeled accepted.
`check-verifier.py` records five isolated-copy controls in
`verifier-controls.json`: inject a Go FAIL, clear required cleanup, accept a
forbidden native body, add an unrelated RED failure and substitute a source hash.
Each fault has a freshly rebuilt manifest and must fail its named condition,
followed by restored GREEN; manifest integrity alone cannot satisfy these tests.

```sh
python3 -I -B handoff/RUNNING-POD-V2-codex-2026-11-09-evidence/verify.py \
  --repo /home/user/Documents/diplom-magistr-main
```

This consistency check and unkeyed manifest are author evidence, not independent
execution, an external timestamp or acceptance of all architecture requirements.
The four removed defenses demonstrate four specific detections, not exhaustive
coverage. The full historical gate remains red and v2 dispatch remains closed.
