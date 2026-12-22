# Legacy Jenkins capability separation

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-09-JENKINS-CAPABILITIES.ru.md) · **English** · [简体中文](ADR-2026-11-09-JENKINS-CAPABILITIES.zh-CN.md)

</details>

<a id="legacy-jenkins-capability-separation"></a>

Status: implemented reference profile for the owner's PLAT-01 task. Bootstrap, actual API/admission, real Jenkins build and NetworkPolicy removal/restoration controls passed on the pinned tuple. This is a legacy CI reference profile, not an A′ signed workload profile, release authority, Witness or Guard bypass. No user cluster is changed here.

<a id="capabilities-and-placement"></a>

## Capabilities and placement

| Principal/process | Required API capability | Placement and credentials |
|---|---|---|
| Jenkins controller (`jenkins/jenkins`) | None | Zero built-in executors, no projected SA token, no Kubernetes credentials provider or dynamic Kubernetes cloud credential |
| Untrusted job (`jenkins-build/ci-build`) | None | One disposable non-root agent Pod per job, no controller home, kubeconfig, token projection, Secret/PVC/hostPath/CRI socket |
| External agent launcher (`jenkins-build/ci-launcher`) | Create Pods only in that namespace; get/delete/log only the fixed agent/probe names; read the public admission parameter | Trusted operator process outside Jenkins/controller/job; short credential never enters a job |
| Kubernetes credentials provider | Disabled; none | No namespace-wide Secret discovery; no credential-bearing deploy node registered in Jenkins |
| External legacy deployer (`ci-target/ci-deployer`) | Get/patch only pre-provisioned `Deployment/app`; get public admission parameter | Trusted external process; no create/list/Secret/exec/RBAC, no credential stored in Jenkins |
| Bootstrap operator | Install namespace/RBAC/admission/CNI and public images, enroll ephemeral Jenkins nodes | Out of CI; admin credential remains private and is never supplied to a job |

Separate images/processes in one Pod or a shared credential directory are not an isolation boundary. Agent connection secrets authenticate only their ephemeral Jenkins node and are retired with it; they are not controller admin, deploy or Kubernetes credentials. Host root, API/admission/CNI administrators and the container runtime remain trusted. No malicious-controller containment is claimed for Jenkins's own application data; cluster mutation credentials are absent there.

<a id="server-policy-and-network-prerequisite"></a>

## Server policy and network prerequisite

RBAC create is not field/name authorization. The launcher namespace requires PSA restricted and a fail-closed ValidatingAdmissionPolicy/binding, with public operator-owned image parameters. It permits only fixed agent/probe names and `ci-build` SA, explicit token opt-out, one registered image/container, emptyDir volumes, non-root UID, no privilege escalation/capabilities, RuntimeDefault seccomp and bounded resources. Secret/envFrom/valueFrom, projected/PVC/hostPath volumes, host namespaces and alternate SA/image/targets refuse on direct API requests. The deploy namespace independently constrains the exact app, image allowlist, replica/resource bounds and hardened template. Pods after admission are inspected.

Build, controller and protected-endpoint namespaces use default-deny network policies, with only DNS and the agent-to-controller dependency allowed. This requires an enforcing CNI, not kindnet alone. The test profile will use a pinned Cilium release on an owned kind bridge with preloaded Debian/scratch images. Cilium 1.20.4 documents support through Kubernetes 1.36; the prepared node is 1.37, so forward compatibility is an explicit qualification question, not a vendor support claim. No change to daemon/host network settings or a weaker CNI fallback is allowed. If the selected tuple cannot pass readiness and real network controls, this part remains BLOCKED and no CI/deploy enrollment is qualified.

Positive reachability to live fixtures and removal/restoration of the selected policy must distinguish enforcement from an unavailable server. Job/neighbor traffic to protected endpoints must fail while allowed dependencies work. L3/L4 policies are not a proof against all exfiltration or application-level attacks.

<a id="functional-and-negative-qualification"></a>

## Functional and negative qualification

1. Prove controller executors=0 and a real build on the disposable agent. Inspect actual job Pod/environment/mounts; keep controller/deploy/API credentials absent.
2. From separately issued job identity, require actual API Forbidden for Secrets, exec, RBAC and own/foreign workload mutations. Check the controller separately.
3. From launcher and deploy identities, exercise valid calls then direct malicious SA/token, Secret/env, privileged/hostPath/host namespaces, image, resource, replica and foreign target calls. Capture exact Status responses, not can-i.
4. Inspect the created hardened Pod and perform a separate allowed deployment; no privileged deploy node or admin kubeconfig is added to Jenkins to make it work.
5. Record semantic controls (policy removed → named illegal request accepted; restored → forbidden with positive control), source pins, versions and cleanup.

Existing installations require an operator upgrade: drain jobs, disconnect old agents, set controller executors to zero, remove old broad/group/cluster grants and credentials, install admission/CNI policies, then reenroll. Applying a narrow Role cannot subtract unknown external grants or revoke exported admin certs. No automatic production upgrade or credential rotation is part of this work.

<a id="sources"></a>

## Sources

- [Jenkins Java support](https://www.jenkins.io/doc/book/platform-information/support-policy-java/): controller and agent use a currently supported JVM.
- [Cilium kind installation](https://docs.cilium.io/en/stable/installation/kind/): disable default CNI, preload images, then qualify real enforcement.
- [Cilium Kubernetes compatibility](https://docs.cilium.io/en/stable/network/kubernetes/compatibility/): published release matrix is distinct from a local tested tuple.

Bootstrap result: Kubernetes v1.37.0/Cilium 1.20.4 became Ready in 33 seconds with verified OCI local-import and explicit owned-node API address. Internal bridges have no default route to Service VIPs; the CNI uses the enrolled API IP with normal CA/name validation. Image digests, bridge isolation and readiness budgets were retained. Earlier setup failures are preserved separately and are not NetworkPolicy detections. Tools/public OCI cache now live under ignored `tmp/security-tools/`; private temporary runs use `tmp/security-runs/` (0700).

Observed qualification: `api-05` returned 32 expected Forbidden replies and both named capability controls; `runtime-01` and `network-01` built the real CLI on a disposable UID10001 agent, with controller executors=0 and no installed plugins. `network-01` measured 20 flows: six allowed/healthy replies, ten blocked replies, and four named forbidden successful replies while individually removing the three policies. Restored policies blocked the same flows. This includes job→API using only its public CA, job→neighbor, neighbor→controller and neighbor→app; the allowed DNS/controller dependency continued working. Seven bounded Cilium barriers checked exact policy names and realized endpoint revisions before I/O. The actual app Pod and separate deploy principal also passed their positive and negative API controls. All accepted runs removed their owned cluster/network. These results qualify this one-node reference tuple and these explicit controls; they do not assert vendor support for 1.37, completeness or production isolation.

[Source document](../../../../handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.md)
