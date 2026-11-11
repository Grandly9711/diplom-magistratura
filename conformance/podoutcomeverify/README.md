# Independent present-Pod v2 outcome consumer

`aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE` reads bounded public files
only. It authenticates actual P256/DSSE BEFORE Statement decoding, then checks
independent exact CI/plan/terminal/work/node/head/qualification pins, actual
Witness and platform Ed25519, protected Pod projection and the original receipt/
challenge/deadline. Separate signed purpose/root states must be active and fresh
at explicit `Trust.AsOf`; signer issuedAt cannot renew proof. Only the unchanged
present-Pod/v2 `succeeded / fields_match / unknown / unbound` profile is accepted.

Exit0 plus `CISuccess=true, CurrentTrust=false` describes the exact request at
that explicit assessment time. It is historical knowledge under the named roots/
snapshots, not current wall-clock trust, causal authorship, ownership, no-effect,
a new binding or retry permission. Error gives exit1 and empty stdout; usage2.
V1 absence profiles and their separate non-success CLI remain unchanged.

Public `bootstrap/podoutcomeverify.Config` contains:

- `Version="aprime-pod-outcome-consumer/v2"`;
- `Trust`: the existing public scope/AsOf/limits, Outcome authority/root/state
  file pins, and independently rooted Witness bundle/state pins;
- `Qualification`: `RootPublicKey` PEM path, independent `Anchor` and full
  `Expected` physical spec/binding/separate-key enrollment.

Expected input is the complete independently retained `podoutcome.Expected`:
CI context, plan/terminal versions and `Pod` work/node/head/qualification. The
JSON-omitted Intent.Template is restored from retained Pod.Work.Template only.
Do not construct expected values or roots from the candidate. Inline root bytes,
credentials/endpoints/unknown fields, null and ambiguous aliases refuse.

`aprime-pod-outcome-current verify CONFIG EXPECTED ENVELOPE` additionally requires
fresh primary mTLS reads of an independent active policy head and a separate
floor CAS, Linux checkpoint persistence and process wall-clock samples. Exact
head is rechecked before/after crypto and after persistence. No config AsOf,
offline/static-floor fallback, KMS/OperationStore/Kubernetes capability exists.
Exit0 includes `Outcome.CISuccess=true, CurrentTrust=true` and the confirmed
`Checkpoint` receipt. This means bounded fresh known trust at the reported time,
not knowledge of unseen revocations or a distributed multi-authority snapshot.

The current config has `Version="aprime-pod-outcome-current/v2"`,
`CheckpointDirectory`, initial independently retained `Floor`, `Verification`
(the public config above with AsOf omitted/zero), `FloorAuthority` service/
incarnation and `Database`, and `HeadAuthority.Pin` plus a distinct `Database`.
Each connection fixes IP/port/name/LOGIN/TLS; PG* ambient inputs refuse. Runtime
has only floor writer and policy-head reader TLS keys, no outcome/Witness/root
signing key or token. The preprovisioned0700 checkpoint has0600 lock/head.json;
missing/corrupt state never initializes itself. Existing v1 checkpoint/floor and
signed key-state formats are reused as data protocols, never as a v1 verifier.

`... adopt CONFIG PURPOSE PUBLICATION` persists an actual signed deny independent
of outcome/head validity. `... recover CONFIG` requires the separately registered
read-only floor recovery LOGIN. Adoption/recovery exit0 is administrative, not CI
success. Lost remote CAS COMMIT returns zero; remote may be ahead, local state
is not silently repaired, verification cannot repeat blind CAS. Explicit recovery
only copies the authenticated exact head forward. Known deny stays deny after
expiry and old config; restoring local cache cannot lower the external floor.

Production root custody/distribution, active refresh/new-key enrollment, full
floor/head-authority restore and wall-clock integrity remain separate gates.
V2 SecurityOperator-to-snapshot publication is not added here; root-signed v2
status provisioning/delivery is an independent obligation. Current verification
uses known fresh snapshots, not an OperationStore accepted/status assertion.
Pod facts describe a bounded eight-read interval, not an atomic or runtime
measurement. General audit remains deferred.

The Docker runner composes real qualified Executor/kind/Cilium/Witness/PG/OpenBao
UBI with one marker-backed v2 signature and an independent consumer. Extra valid
outer signatures over malicious fixtures are explicitly operator KMS re-signs,
not production marker issuance. Current tests use distinct primary floor/head
credentials, real lost COMMIT and explicit recovery/rollback/deny cases. All
services then stop before the public-only network-none offline matrix. Mandatory
cleanup and source pins cannot be waived. Named source controls use complete
GREEN → named semantic RED → complete restored GREEN, not a coverage claim.

```sh
python3 -I -B conformance/podoutcomeverify/check.py --output <new-directory> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet <owned-unused-subnet> \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podoutcomeverify/mutate.py --output <new-directory>
```
