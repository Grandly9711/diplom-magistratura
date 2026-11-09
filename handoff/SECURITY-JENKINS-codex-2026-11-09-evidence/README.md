# Jenkins capability and network qualification — 9 November 2026

Solo authored implementation/self-review, with general audit deferred. Code:
`75672799` (owned CNI bootstrap), `cd53ff73` (capabilities/API/actual build),
`38803c68` (network controls and documentation). No user cluster was touched.
This packet is new; all earlier packets/migrations/goldens remain unchanged.

## Accepted observations

| Run | Actual result |
|---|---|
| bootstrap-07 | Kubernetes 1.37.0 / Cilium 1.20.4 Ready in 33s; cleanup and source pins true; no network qualification inferred |
| api-05 | 32 Forbidden responses; old controller Role Secret GET 200 then same JWT 403; removed build binding foreign-SA Pod 201 then restored 403 + valid Pod201; separate deployer valid patch and bounded actual running app Pod |
| runtime-01 | Real Jenkins 2.580.2 Debian/JDK21 core Freestyle SUCCESS on one disposable UID10001 agent; actual artifact; controller executors=0, private operator realm, no installed plugins; no checked credential/socket mounts/env; cleanup true |
| network-01 | Repeated build/API + 20 real flows: 6 healthy/allowed, 10 denied, 4 named illegal successes during individual removal of the three policies; restored denials and allowed dependencies; seven realized Cilium revision barriers; cleanup/source pins true |
| go-01 | Build/vet/race/gofmt exit0; 43 tested packages, 2119 test PASS events, no FAIL; existing Groovy runtime test SKIP |

Network flows include job→neighbor/API and neighbor→controller/app. API network
controls use the public CA and normal TLS, no token. Authorization is checked
separately by actual API calls from short identities held by the external runner,
never mounted in jobs. Endpoint-local health and exact removal/restoration
controls distinguish network blocking from an unavailable service. This proves
the named controls on this one-node tuple, not completeness or production HA.
Cilium's published support through Kubernetes 1.36 is distinct from this measured
1.37 tuple. The agent connection key is one-use Jenkins node authentication;
it is not a Kubernetes/controller-admin/deploy credential.

## Preserved failed setup/oracle attempts

- bootstrap-01: Docker-save lost a digest-only reference; ImagePullBackOff.
- bootstrap-02: transfer importer left dangling index alias; CRI lookup failed.
- bootstrap-03: archive copied to node runtime tmpfs was unavailable.
- bootstrap-04/06: no default route on internal bridge; implicit Service VIP
  could not bootstrap Cilium. The fixed profile uses the verified owned node API
  IP with CA/name validation, without granting a new route or changing budgets.
- bootstrap-05: interruption erased `/tmp` tools; preflight failed, cleanup=false
  conservatively, no node/network created. Tools/private runs moved to ignored
  workspace caches. This is not a semantic detection.
- API-01: existing-name409 preceded admission; free the allowed name first.
- API-02: VAP default Invalid422; explicit Forbidden reasons added, rules identical.
- API-03: incoherent privileged=true/escalation=false was schema Invalid422;
  hostile request now sets escalation=true so real PSA/VAP must deny it.
- API-04: asynchronous deleted-binding cache still denied. A bounded dry-run
  observation barrier was added; the required real removal/restored calls remain.
- offline-agent first attempt: noexec Docker tmpfs prevented running the compiled
  CLI. `offline-agent-02` uses explicit exec matching Kubernetes disk emptyDir.

Failure reports, early snapshots and original diagnostics remain failures, with
their cleanup status. They are not counted as security detections. No negative
case, invariant, resource/timeout budget, TTL or runtime right was weakened.

## Inputs and reproduction

`packet.json` fixes code/tool/image identities. Runtime report inputs match the
listed Git revisions; the AGENTS file map was updated after the successful test,
so its tested bytes match `cd53ff73`. Native tools and the exact public Cilium
template have explicit SHA256. The template snapshot is included; its four
`OWNED_API_HOST` placeholders are replaced only after verifying the owned node.
Published images use verified OCI manifests/config/layers and local ctr import;
see `preparation.json`/`prepare_oci.py`. OCI transport changes no published bytes.

Owned Debian/scratch fixture images have exact image/config IDs in `packet.json`.
Their public source export was `8ae5a77d` (main/cmd/internal/go.mod/go.sum), with
only six public modules, no Git or user config/credentials. Original fixture
probe source before the optional public-CA reader is saved separately. The
network-agent extends that cached image with the current Go probe. Docker image
IDs describe the actual qualified builds; reproducible byte-identical Docker
rebuilds are not claimed. A regenerated public image must be explicitly reenrolled
and qualified, never accepted under an invented digest alias.

For a prepared pinned cache, fresh directories and non-overlapping owned /24:

```sh
python3 -I -B conformance/jenkinsisolation/check_network.py \
  --output /tmp/new-jenkins-qualification \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.97.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B handoff/SECURITY-JENKINS-codex-2026-11-09-evidence/verify-packet.py
```

All mandatory failures return nonzero. The verifier checks inventory hashes,
Git-bound sources and the explicit result/negative/semantic-control inventories;
it rejects Go fail events and mismatched API/network outcomes. This is consistency
checking of author evidence, not an external signature or independent acceptance.
No CA/client key, kubeconfig, real JWT, operator password or agent connection
secret is archived. Actual agent Pod env secret values are redacted.

Signed A′ v1 bytes, KMS/DSSE semantics, formal invariants and historical migrations
were not changed. The new running-app Pod is a legacy CI policy fixture, not
qualification of the existing A′ signed workload profile. k3s live upgrade,
real credential revocation and the missing-revision historical gate remain
outside these observations. SQL scope/TLS expiry and separate design tasks follow.
