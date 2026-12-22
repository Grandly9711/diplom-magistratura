# Running-Pod v2 proposal

<details>
<summary>In other languages</summary>

[Русский](running-pod-proposal.md) · **English** · [简体中文](running-pod-proposal.zh-CN.md)

</details>

[Overview](../../../README.en.md) · [Module directory](../modules.en.md)

The proposal specifies a resource template, container fields and ServiceAccount restrictions. Its schema and examples show the contract change under discussion at that date.

**How to interpret the result**

The manifest pins the package hashes. The implemented profile and current checks are available in conformance/runningpodv2.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [profile.schema.json](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/profile.schema.json)

Check or fixture · [probe.py · main](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe.py#L143)

[Definitions](../entities.en.md#plan) · [Algorithm](../workflows.en.md#admission) · [Cryptography and image admission](../cryptography.en.md)

[Primary record](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/README.md)

<a id="record"></a>

<a id="proposed-running-pod-v2--reviewable-contract-and-probes"></a>

## Proposed running Pod v2 — reviewable contract and probes

**PROPOSED, NOT ACCEPTED, NOT IMPLEMENTED IN A′.** Decision: [running-Pod ADR](../records/handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.en.md). This bundle contains an exact proposed closed schema, illustrative old/new bodies, their [contract diff](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/contract.diff) and runnable isolated experiments. Existing production v1, golden bytes/hashes and signed profiles are unchanged.

Selected policy: one replica/Recreate, exact enrolled image/target and dedicated app-runtime SA, no projected token/volumes/env/command overrides, UID/GID10001, nonroot/no escalation/dropALL/RuntimeDefault/read-only root; exact CPU/memory/ storage resource bounds in the schema. Runtime compatibility/prerequisite enrollment, full v2 release/capsule/observer/outcome integration remain future owner-approved work. These scripts cannot enable v2 in the product.

<a id="actual-candidate-observations"></a>

### Actual candidate observations

- `evidence/contract-01`: allowed contract and16 correctly signed prohibited bodies; actual OpenSSL Ed25519/DSSE PAE verification precedes each policy denial. Corrupt-signature refusal and removing token opt-out are separate controls.
- `evidence/live-01`: same client signatures plus16 actual direct API Forbidden cases under a separate create-only Mutate SA; restored foreign-SA denial adds one more403. Binding removal accepts the foreign-SA Deployment with201 and is detected; exact restoration plus allowed Create works. One actual Pod runs with UID10001/capabilities0 and no checked token/credential/socket mounts/env. Source pins/cleanup true. This is an owned kind1.37/Cilium1.20.4 experiment, not a production-supported tuple or the accepted A′ path.
- `evidence/live-02` repeats the experiment with mandatory comparisons of **all** actual Pod/container UID/GID/nonroot/seccomp, image/pull policy, capabilities, escalation/root filesystem and resource fields against the signed desired body.
- `evidence/v1-compat*`: isolated-copy real Go test proves the unchanged current v1 codec accepts the old example and rejects the proposed v2 body. No Go test or v2 parser was added to the accepted production path.

Client refusals cover token mount, foreign SA, root UID, privileged/escalation, hostPath, hostNetwork/PID/IPC, added capabilities, Secret volume/env, unauthorized image, resource/replica excess, foreign target name/namespace. Direct API bodies are the same cryptographically valid fixtures; an invalid signature is not substituted for a policy test. The limited candidate CEL security policy is copied under distinct names with extra v2 restrictions; full closed/default-aware server schema and independent running-Pod Witness are future acceptance gates.

Only public keys/envelopes/desired and actual objects are retained. Signing keys, Mutate token and operator kubeconfig are ephemeral and never mounted into the app. The sealed fixture image is public scratch probe configID `sha256:e7d8f92bf1981be8e7affdf3818be610c3cd403819bc4fbacefa0961900758a7`, derived from existing credential-free probe configID817846c2 by setting its public CMD. Its actual imported manifest digest, schema digest and exact signed body digest are in each request context. No invented registry signature/provenance is claimed.

<a id="reproduce-with-prepared-dockertool-cache"></a>

### Reproduce with prepared Docker/tool cache

Run from the repository root; use a new output directory and unused private /24. The pinned Debian Go image includes Python/OpenSSL. No Alpine/host installation or user cluster is involved.

```sh
APRIME_PROPOSAL_ROOT="$PWD/handoff/PROPOSED-RUNNING-POD-v2-2026-11-09"
docker run --rm --pull=never --network none --read-only --cap-drop ALL \
  --user 1000:1000 --tmpfs /tmp:rw,mode=1777 \
  --mount "type=bind,src=$APRIME_PROPOSAL_ROOT,dst=/proposal,readonly" \
  --mount "type=bind,src=$APRIME_PROPOSAL_ROOT/evidence,dst=/output" \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  python3 -I -B /proposal/probe.py --output /output/new-contract

# Require the declared base imageID817846c2 before building this local fixture.
docker build --pull=false --network none \
  -f "$APRIME_PROPOSAL_ROOT/running-probe.Dockerfile" \
  -t aprime-running-pod-candidate:20261109-v2 "$APRIME_PROPOSAL_ROOT"

python3 -I -B "$APRIME_PROPOSAL_ROOT/probe_live.py" \
  --output /tmp/new-proposed-pod-v2 \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.99.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci

python3 -I -B "$APRIME_PROPOSAL_ROOT/probe_v1.py" --output /tmp/new-v1-compat
```

The concrete body examples contain the exact illustrative bytes (no added newline). `contract.diff` pretty-prints their structural differences for review; it is not the signed byte representation. The standalone experimental payload type authenticates profile/schema/body digests; it is not a complete production release authorization and no v1 consumer accepts it. A real v2 implementation needs the ADR's independently retained full release context, profile/platform qualification and default-aware observation gates after owner acceptance.

Manifests establish consistency of this author experiment, not independent acceptance. Full/general architecture audit is still deferred.
