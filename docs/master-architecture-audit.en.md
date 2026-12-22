# Architectural audit of the master's version of pipeline-tool

<details>
<summary>In other languages</summary>

[Русский](master-architecture-audit.md) · **English** · [简体中文](master-architecture-audit.zh-CN.md)

</details>

<a id="архитектурный-аудит-магистерской-версии-pipeline-tool"></a>

Date: 2026-09-05. Status: analysis and project recommendations; the new platform has not yet been implemented.

Source document: `master_prompt_astra_fable_bachelor_to_master_self_healing.md` from Downloads, 70 sections. His tasks for implementation are considered as the author's proposals. The scope of this work is to test the proposed architecture using the current source code, the trust model, the adjustment of the scientific formulation and the migration plan.

<a id="1-основной-вывод"></a>

## 1. Main conclusion

Prompt provides a useful direction, but so far it is a program of several research and infrastructure projects, rather than an agreed technical assignment for one master's work. Keep independent vetting of artifacts, policy-restricted recovery, separation of observation and action, verification of outcome, and evolutionary transition from Jenkins.

The main drawbacks are not the lack of another technology, but incomplete connections between components:

1. The pre-assembly `PipelinePlan` and the signed `DeploymentIntent` with the known digest have different life cycles.
2. Obtaining an image via Tor/I2P does not explain how this image will get a container runtime on the Kubernetes node.
3. `Safety Guard` is not related to a specific plan revision, policy, condition or executive authority.
4. Budget/cooldown s exist as ideas, but they are not defined as being retained in restarts, competition, and uncertain outcomes.
5. Automatic rollback conflicts with anti-rollback until the artifact version and the revision of deployment authorization are tracked separately.
6. The current DORA/resilience data are not reliable enough to compare recovery methods.
7. Concurrently claimed Tor, I2P, publication, artifact distribution, identity recovery, node containment, temporal encoder and RL over-extend the scope of research.

Recommended scientific core: **adaptive choice of acceptable action in case of failures to deliver an artifact with verifiable recovery and a stable limitation of the number of actions**. Kubernetes provides executable test environment. ML is likened to a strong deterministic policy. Full-fledged security containment of nodes and its own block distribution system are separate extensions.

<a id="2-основание-и-пределы-проверки"></a>

## 2. Reason and scope of verification

The source prompt, Go packets, Jenkins/Kubernetes manifests, Dockerfile, provisioning script, CI and existing documentation are studied. Independent code, runtime, and research performance checks were carried out with subsequent comparison of the results.

`go test ./...` ended successfully with seven test packages; a root package and a domain without test files. The installed `go1.26.7-X:nodwarf5 linux/amd64` is used. This does not confirm compatibility with the minimum Go 1.22. The first launch limited the inaccessibility of the standard Go cache for recording; the re-launch with permissioned access passed.

In the provided work directory, `git status` reports the absence of a Git repository: it is impossible to link the conclusions to commit SHA. The `путь:строка` references below refer to the current snapshot file. Go -code, manifests and provisioning have not changed. Live cluster, Jenkins and external transport adapters were not launched; exploit and chaos experiments were not conducted.

“Confirmed” below means code/configuration confirmation, not proof of operation in a particular environment. External technical provisions are checked with primary sources, references are given next to the corresponding conclusions.

<a id="3-что-действительно-есть-в-проекте"></a>

## 3. What is really in the project

~~~text
main -> cli
cli -> analyzer, generator, integration, dora, k8sruntime, domain
integration -> analyzer, generator, k8sruntime, domain
generator -> projectfs, k8sruntime, domain
analyzer -> projectfs, domain
dora -> domain
k8sruntime -> domain
~~~

The graph is acyclic, there are no external Go modules in `go.mod`. The absence of external Go dependencies reduces one part of the supply-chain surface: toolchain, containers, Jenkins plugins installed by CLI and dependencies of the analyzed projects remain.

`analyzer` and `projectfs` read files. `GeneratePipeline` combines validation, additional filesystem probes, rendering and writing. `integration.TestPipeline` itself calls analysis and generation, checks text, and with the appropriate options, addresses the cluster and performs fault injection. This is not a long-lasting reconciliation controller.

Determinism is limited: the result depends not only on `ProjectInfo + Config`, but also on the re-readable file system and `KUBERNETES_RUNTIME`. The order of `Dependencies` depends on the circumvention of Go map (`internal/analyzer/analyzer.go:219,280`). These dependencies are not currently inserted into Jenkinsfile, so they cannot prove the instability of its text. For the contracts to be signed, snapshot, normalization and separate serialization are required.

<a id="4-перепроверка-замечаний-раздела-5-промпта"></a>

## 4. Rechecking comments of section 5 of the prompt

| Item | Results of the verification | Ground and clarification |
|---|---|---|
| 5.1 Jenkins RBAC | Confirmed with reservation | `k8s/jenkins/rbac.yaml:14–21`: secrets, pods/exec, wide verbs. This is Role in namespace jenkins, not cluster-admin. Build identity should be separated from deploy identity. |
| 5.2 NodePort | Confirmed, port number needs correction | `k8s/jenkins/service.yaml:7–17`: UI has a nodePort 32000; in the port/targetPort agent 50000, its nodePort is clearly not specified. External reachability depends on the /firewall. network. |
| 5.3 Pod hardening | Confirmed in part | `k8s/jenkins/deployment.yaml:18–63`: There are fsGroup, requests/limits, probes; there are no restrictions listed in the securityContext Prompt. You can’t say that Pod is already running root, just because there’s no explicit field. |
| 5.4 hostPath | Confirmed. | `k8s/jenkins/pv-pvc.yaml:13–14`: Local hostPath. This is not a portable production storage design. |
| 5.5 Mutable images | Confirmed. | Jenkins lts-tag, `generator.go:683,692–696,764`, `security.go:48`, `k8s/deployment.yaml:18`. Digest captures content, but requires signature credibility and an update policy. |
| 5.6 Late scanning | Confirmed. | `internal/generator/generator.go:212–228`: Deploy before Security Scan; kube-hunter is added inside deploy flow. Separate pre-deploy and runtime checks are required. |
| 5.7 Opt-in security | Prompt generalization too strong | kube-bench/Kubescape opt-in (`cli/run.go:251,254`), but security is generally enabled by default (`392`), kube-hunter is added for a range of deployment strategies (`generator.go:738–747`). There is no mandatory pre-deploy gate. |
| 5.8 curl installer | Confirmed. | `scripts/k3s-test-server-setup.sh:148,168,181`: Remote scripts are executed without locally fixed verification of their content. Go/kompose can also be downloaded without checking checksum (`117,173`). |
| 5.9 kubeconfig 644 | Confirmed. | `scripts/k3s-test-server-setup.sh:148`. The actual availability to other users depends on the rights of the parent directories. |
| 5.10 Shell composition | Confirmed. | `generator.go:683,692–709,784,839–842`, `security.go:35–72`: The values are combined in shell text. Groovy escaping does not retain shell argument boundaries. |
| 5.11 Jenkins-centric generator | Confirmed. | `generator.go:25–77` connects API, platform and record. Planner, renderer and publisher are required; no full rewrite is required. |
| 5.12 kubectl API seam | Confirmed as a characteristic | For local diagnosis, allow. The need for controller-runtime arises with reconcile/watch/status, not from the presence of subprocess itself. |
| 5.13 DORA wildcard bind | Confirmed. | `cli/run.go:225`, `dora/dora.go:261`: `:9091`. There is ReadHeaderTimeout (`266`), so “HTTP server without timeout at all” would be wrong. |
| 5.14 Go versions | Policy divergence confirmed, incompatibility not proven | `go.mod:3` – 1.22, `Dockerfile:1` – 1.25, script `23` requires minor >= 25, CI takes go.mod. We need an announced minimum/build/test policy. |

The application of Pod Security Restricted, storage, RBAC and network restrictions must be checked separately. Jenkins requires a real writable home/tmp paths; turning off automount without providing a separate deploy identity breaks API access. Restricted does not replace network restrictions. See. [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/).

<a id="5-существенные-проблемы-сверх-промпта"></a>

## 5. Substantial problems beyond the prompt

Priority P1 means "before use in privileged CI or recovery research" P2 – “up to a new service/profile with untrusted logins.” This is an engineering priority, not CVSS.

| ID | Priority | Observation | Practical consequence |
|---|---|---|---|
| F01 | P1 | `--image` → `cli/run.go:247,389` → TrimSpace → `generator.go:683,692–696`; scanner options → `security.go:35–72`. Chart directory → `generator.go:779–784`. | Untrusted values become shell syntax when running Jenkinsfile. analyze/generate doesn't perform them. You need a grammar, shell quoting and a separate Groovy encoder. |
| F02 | P1 | `generator.go:709`: `kubectl set image deployment,statefulset,daemonset '*=…' --all`. There is no target namespace in `domain.Config`. | Opt-in mode replaces images of all containers listed by the current namespace workloads, including sidecars and other applications. We need specific target/container/ownership. s |
| F03 | P1 | `generator.go:434`: pytest failure is completed by a successful echo. `419` is similar to C build. `483` uses a pipe in tee. | Pipeline success may not mean successful build/tests. Handling no tests apart from their downfall; maintaining the exit status of the core team. |
| F04 | P1 | `security.go:47–50`: run Pod → logs → delete without waiting for the container exit code to be completed and checked. | The presence of a scanner stage does not guarantee a completed scan/gate. Scanner error, incomplete coverage and no findings should vary. |
| F05 | P1 | `generator.go:224,235–245,340–357`: branch gate, normal report stage, status from config, recovery=0. | False success with skipped deploy and no failed events. MTTR/CFR baseline is not suitable for research. |
| F06 | P1 | `kubernetes_resilience.go:64–87,178–188`: The first healthy snapshot is called recovery. | The old healthy state may be observed before the action has yet to be reflected. Target UID/revision, Action Confirmation, and a stable verification window are required. |
| F07 | P1 | `kubernetes_resilience.go:164–170,219–250`: 0 replicas is replaced by 1; restore uses the original ctx. | The original desired state is mistakenly changed; the canceled ctx may prevent replicas from being restored after scale-to-zero. You need a cleanup deadline and a saved recovery operation. |
| F08 | P2 | `generator.go:64–74`, `observability.go:45–52`: Direct entry, Jenkinsfile before assets, symlink policy missing. | In an untrusted tree, it is possible to overwrite the available external file via symlink and a partial bundle if an error occurs. You need a secure publisher with a clear overwrite policy. |
| F09 | P2 | Repeated probes, rounds without limits / exclusion of large dependency directories; `analyzer.go:359–375`. | When switching to a service, excessive costs and false test signs are possible. Heuristic detection cannot be used as security authorization. |
| F10 | P1 | `integration.go:184–205`: minikube status failure can run bootstrap/update-context; Kubernetes commands use ambient context. | You need separate Observe/Bootstrap/Mutate capabilities and a clear cluster identity. Unattended recovery cannot be built over a globally switchable context. |
| F11 | P1 | `kubernetes.go:108–134`, `kubernetes_resilience.go:203–216`: Health scope wider than workload `integration.go:408–414`: Warning does not make the report failed. | An extraneous service/node can distort recovery; a missed check may fall into the general Passed. Separate target health, incident history and unknown/not-run outcomes. |
| F12 | P2 | `kubernetes_diagnostics.go:74–89`: Logs of all containers without redaction `integration.go:122`: report mode 0644. | Telemetry/audit is capable of revealing credentials and sensitive metadata. Policy redaction, access and retention are required before centralized collection. |

F01 is a standalone risk even in typed Command: Jenkins still turns arguments into shell program. The `npm run build` call intentionally executes the design code and requires build workers isolation; quoting does not make an untrusted build secure.

F05 has another reason for incorrect lead time: `build_started_at` is filled with `env.BUILD_ID` (`generator.go:352`), and parser waits for a date (`dora.go:158–169`). In modern Jenkins BUILD_ID corresponds to the assembly number. See. [Jenkins environment variables](https://www.jenkins.io/doc/book/pipeline/jenkinsfile/#using-environment-variables).

F10 does not mean hidden bootstrap in a conventional analysis: it is located in an explicitly enabled live integration path. The Go adapter itself uses `exec.CommandContext` with argv; this is different from the shell composition problem generated by Jenkinsfile.

<a id="6-исправленная-целевая-архитектура"></a>

## 6. Fixed Target Architecture

~~~mermaid
flowchart TD
    Project["Project snapshot"] --> Planner["Build planner"]
    Planner --> Pipeline["PipelinePlan"]
    Pipeline --> Jenkins["Jenkins renderer and isolated build"]
    Jenkins --> Artifact["Artifact descriptor and attestations"]
    Artifact --> Authorize["Release authorization"]
    Authorize --> Intent["Signed DeploymentIntent"]
    Intent --> Admission["Intent authentication and policy admission"]
    Admission --> Delivery["Delivery orchestrator"]
    Delivery --> Transport["Direct TLS / Tor / I2P adapters"]
    Transport --> Quarantine["Bounded quarantine store"]
    Quarantine --> Verify["Artifact verification"]
    Verify --> Registry["Approved internal OCI registry"]
    Registry --> Runtime["Kubelet and container runtime"]
    Verify --> Gate["Execution policy check"]
    Gate --> Executor["Scoped Kubernetes executor"]
    Executor --> API["Kubernetes API"]
    API --> Runtime
    Runtime --> Observe["Observers and telemetry"]
    Observe --> Recovery["Recovery planner: rules or model"]
    Recovery --> Guard["Guard and durable budget reservation"]
    Guard --> Actions["Typed action executors"]
    Actions --> PostVerify["Post-action verifier"]
    PostVerify --> Observe
    Guard <--> Journal["Durable operation journal"]
    Actions --> Journal
    PostVerify --> Journal
~~~

The scheme is the proposed solution. Policy enforcement applies to initial deployment, deterministic recovery actions and ML proposals in the same way. An internal registry is a bridge between delivery and runtime, not another proprietary registry protocol.

<a id="61-разделить-build-plan-и-deployment-authorization"></a>

### 6.1 Separate build plan and deployment authorization

`PipelinePlan` describes the assembly and checks before the result appears. After the build, digest and provenance are known, and `ArtifactDescriptor` appears. An authorized release actor allows the deployment of a specific result to a specific environment. Only then is the final signed `DeploymentIntent` created.

Build worker does not automatically receive the right to sign production deployment intent. If it is also a release actor in local test environment, this is clearly labeled as a trust facilitation.

The intent contract links artifact digest, manifest/config bundle digest, cluster identity, namespace, workload identity, policy digest, revision, expiration date and issuer. Changing replicas/transport in a pre-permitted range is a plan of action; going beyond the range requires a new resolution.

<a id="62-закрыть-путь-oci-bytes--runtime"></a>

### 6.2 Close the way OCI bytes → runtime

Kubernetes receives image reference and kubelet entrusts container runtime to download. The presence of `io.ReadCloser` in the controller does not place the image on the nodes. See. [Kubernetes images](https://kubernetes.io/docs/concepts/containers/images/).

Proposed MVP: fetch OCI content graph in limited quarantine storage → check index/manifest/config/layers and attestations → publish approved digest in existing internal registry → deploy `registry/repository@sha256:…`. Check digest after transfer; with a multi-platform image, clearly fix the platform and index→manifest ratio. Do not treat the archive’s digest as equivalent to a digest OCI manifest.

The distinction between manifest, config, layers and digest-addressed blobs follows from [OCI Distribution Specification](https://github.com/opencontainers/distribution-spec/blob/main/spec.md). Own chunks require an authenticated border map and hashes; the presence of Range/resume does not create such a map.

Trust evidence is linked to digest and is stored regardless of registry location. Init containers and sidecars also pass through the gate. Links to external blobs, redirects and auth endpoints are included in the transport policy.

test environment Verification Criterion: Workload is run on a new node with an empty image cache with an unavailable external registry using the allowed internal path. Separately measure upstream delivery, import and node pull.

The kubelet/host streams and the bootstrap of the test environment itself must be part of the network model. One Pod NetworkPolicy does not prove that there is no host egress bypass; the operability of the policy depends on the network plugin. See. [Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

<a id="63-разделить-transport-content-protocol-и-publication"></a>

### 6.3 Separate transport, content protocol and publication

HTTPS/OCI, Tor and I2P are at different levels. It is more useful to model `content protocol = OCI Distribution`, `delivery route = direct | tor | i2p`, `publication = private | https | onion | i2p`. TLS can be used on top of overlay; switching to TLS alone does not mean going public.

`require_anonymity: true` is too rude. Define the protected property: hides the address of the source or recipient, whether exit/outproxy is permissible, where DNS is allowed, which endpoint identities are trusted, whether credentials can be transferred between origins. The Tor → I2P transition is allowed only with compatible properties, an available source of the same digest and a policy resolution. It's not automatically safe.

SOCKS hostname handling is important to prevent local DNS lookups. SAM provides API with access to I2P, but not the finished OCI source model. See. [Tor SOCKS extensions](https://spec.torproject.org/socks-extensions), [I2P SAM v3](https://www.i2p.net/en/docs/api/samv3/).

Artifact transport and service publisher have different contracts: the first completes the transfer of bytes, the second supports address availability and identity life cycle. Their common implementation would hide different security and availability obligations.

<a id="64-trust-model-должен-предшествовать-ai"></a>

### 6.4 Trust model to precede AI

For the first test environment, trusted sources are release trust roots, policy store, operation store, controller, executor identity, Kubernetes control plane, execution nodes and internal approved registry. The sources of the artifacts and the network are mistrusted; telemetry can be erroneous or fake. The signature confirms the origin of the trust policy, but not the absence of vulnerabilities.

The fully compromised host/kernel is capable of affecting workloads and telemetry. His authentic "self-healing" doesn't follow from the Pod move. Hardware attestation, reimage and external node return confirmation are an independent project; in MVP security events, nodes are simulated, there is no automatic trust return.

| The border | Threat. | Required protection/verification |
|---|---|---|
| Repository → build | Project Scripts, path/symlink abuse | Isolated workers, bounded analysis, individual build credentials |
| Release actor → admission | Substitution of target, replay, use of withdrawn issuer | Signature intent, target binding, expiry, persisted revisions and trust policy |
| Source → fetcher | Damage, oversized content, redirects/SSRF | Digest graph, byte/time limits, endpoint allowlist, quarantine |
| Artifact → executor | Substitution of manifest after verification | Evidence links exact manifest/config digest and image digests; final policy recheck |
| Telemetry/model → planner | Stale/spoofed Signals and Dangerous Proposals | Source/sequence/time, missingness, provenance, correlation; model does not receive executor credentials |
| Planner → executor | TOCTOU, repeat or other target | Approval links plan hash, policy digest, target UID/revision and deadline; executor rechecks |
| Controller → state store | Loss of budget, competition, crash after action | Durable reservation, operation IDs, CAS/fencing for multiple workers, reconciliation of actual result |

Digest/signature/provenance is different checks. Provenance gate checks subject digest and allowed builder/source/build parameters, not just the presence of JSON. See. [SLSA artifact verification](https://slsa.dev/spec/v1.2/verifying-artifacts).

Deterministic protobuf is not canonical serialization between versions/implementations. For signatures, you need to choose the regulatory format of bytes and validation rules, for example, a strictly limited JCS scheme with test vectors, or sign and store the original envelope. A deterministic flag is not enough. See. [Protocol Buffers: serialization is not canonical](https://protobuf.dev/programming-guides/serialization-not-canonical/).

Anti-replay/anti-rollback requires the stored state of trusted versions, time models, and root rotation processing; the signature itself does not provide this. Use the existing trusted metadata model, do not collect your update protocol from algorithm names. See. [TUF specification](https://theupdateframework.github.io/specification/latest/index.html).

Repeated reconciliation of an already accepted intention is permissible and must be idempotent. Replay protection prohibits repeat unauthorized operations or old authorization, but does not prevent the controller from continuing to maintain the same desired state after restart.

<a id="65-разрешённый-rollback-и-защита-от-отката"></a>

### 6.5 Permitted rollback and rollback Protection

Separate monotonous `intentRevision` and workload artifact. For example, intention revision 12 may allow a return to the previous digest; after acceptance of 12, revision 10 is rejected. The same revision with the same payload allows for the necessary corrective effects within the valid envelope; the same revision with another payload is rejected. Revision scoped for cluster/namespace/workload. Rollback target is re-checked against the current revocation/security policy. It must be authorised in advance by an existing recovery envelope or a separate new intention. The rollback data schema capability is considered separately; restoring a stateless image does not guarantee database recovery.

<a id="66-recovery--протокол-а-не-набор-интерфейсов"></a>

### 6.6 Recovery is a protocol, not a set of interfaces

Minimum transaction record: `operationID, incidentID, intentRevision, targetUID, observedVersion, action, planDigest, policyDigest, budgetReservation, deadline, state, result, verificationEvidence`.

Conditions of operation: `proposed → reserved → executing → verifying → succeeded | failed | indeterminate`. Timeout API does not prove that the side effect did not occur. After restarting, first check target and operation evidence; do not automatically repeat the non-idlempotent action.

The budget takes into account started/reserved attempts and uncertain results, is stored with the log and is not reset when the process is restarted or incidentID is changed. Restrictions on workload/action, environment and total number of parallel actions apply. Several workers s require atomic redundancy and fencing; leader election alone does not prove the absence of duplicate side effects.

Cooldown, minimum dwelling, hysteresis, backoff with limited jitter and deadline all have different roles. Telemetry means unknown, not healthy. A deterministic planner obtains clock/random source through dependencies; replay uses stored external events.

Kubernetes is responsible for replica reconciliation and regular restart. Recovery controller owns only the described operations and fields; it does not compete with HPA/GitOps for replicas/spec.. Pod and scale-to-zero removal are not necessarily safe, all-round recovery.

Separate the state of service health, security trust and controller mode. For example: service=degraded, trust=unknown, controller=safe_mode. Safe Mode blocks new changes in a given area, retains surveillance and permitted state-preservation actions; does not have to stop all healthy workloads. It has its own policy preconditions and audit.

Excluding a node from the eligible pool does not isolate an already running workload or revoke credentials. Containment requires a separate contractor/authority. Credential rotation does not prove revocation old: the identity provider contract must describe real revocation/expiry semantics and verification of the result.

<a id="67-размещение-transport-plane"></a>

### 6.7 Accommodation of transport plane

| Option | Winning. | Price/restriction | Recommendation |
|---|---|---|---|
| Sidecar of each workload | Separate lifecycle and identity | Repeated bootstrap, resource consumption, state lost with Pod | Only if isolation is more important than the stability of the session |
| DaemonSet/host service | Warm session at each node | General blast radius, node privileges, host egress | Delay until substantiated |
| Separate transport gateway in namespace | Simple upstream fetch control, independent lifecycle | General failure and possible flow correlation | First lab MVP; separate identities by security domain |
| Dedicated nodes/external gateway | Stronger operational separation | Cost, more difficult fault tolerance | Subsequent expansion |

A long-lived session does not have to mean one common identity for all tenants. Stateful publication keys and recovery controller state are not destroyed along with ephemeral app workload. For the transport gateway, measure cold/warm bootstrap and the cost of its own failure.

<a id="68-security-audit-и-package-boundaries"></a>

### 6.8 Security audit and package boundaries

`[]Finding` is not enough: no findings can mean a failed scan. The result includes status (`passed/failed/error/unsupported/incomplete`), scope, scanner/version/ruleset digest, artifact/manifest digest, timestamps and findings. The policy gate decides whether coverage is sufficient. Privileged node scanner does not run with the same identity as a regular deploy.

Save DTO to the current `internal/domain` for compatibility. New wire contracts are versioned at the /API storage boundary; you do not need to immediately transfer all internal types to the protobuf. Narrow interfaces are defined by consumers. The proposed future boundaries are: `planning`, Jenkins renderer, artifact delivery/verification, `policy`, `recovery`, Kubernetes adapters, telemetry and operation store. Create a package only with the first consumer and the testable behavior.

<a id="7-исследовательская-постановка"></a>

## 7. Research staging

Proposed theme: **“Adaptive recovery of software artifact delivery and deployment under security policy constraints”**.

HTTPS/Tor/I2P integrations are an engineering contribution. Scientific hypothesis: observation of the history of degradation allows you to choose the allowed recovery action better configured static policy with the same guard, resources and budget. Improvement needs to be demonstrated; negative results are also meaningful.

<a id="71-последовательность-вопросов"></a>

### 7.1 Sequence of issues

| Question | Experiment | Main result |
|---|---|---|
| RQ-A | Same signed OCI artifact via accessible routes cold/warm separately | Verified completion time, goodput, bytes, failures |
| RQ-B | Static and adaptive recovery in one policy envelope | Probability of verified completion/recovery to the horizon, downtime, action cost |
| RQ-C | New Failure Combinations and stale/spoofed Telemetry | Generalization, guard rejects, executed violations, oscillation |
| RQ-D | Temporal features vs. point-in-time with learner/action set | Additional usefulness of the story, taking into account latency and data volume |

For the first study, action space is limited to `wait, retry_fetch, switch_allowed_source_or_route, abort`. The usual Pod recovery is left with Kubernetes. Recreate/rollback add a separate step for stateless workload; node quarantine and credential rotation do not mix with the first transport benchmark.

<a id="72-baselines-и-ablations"></a>

### 7.2 Baselines and ablations

A0: Kubernetes is a platform-native recovery, with an explicit indication that it does not choose the upstream overlay route. A1: bound static retry/failover. A2: configured telemetry-aware rule policy with EWMA/hysteresis. A3: simple learned/scoring policy; contextual bandit is only possible with appropriate feedback. The Temporal/RL variant is added after these baseline.

In the main comparative group, the same action set, available telemetry, policy/guard, budgets, deadlines, verification and compute envelope. Safety Guard does not disable production-capable options. Turning it off is only simulation ablation; zero violations with the guard on characterizes the enforcement system, not proves the safety of the model.

PPO/DQN — algorithms, MLP/GRU/TCN — representations, static rules — policy family. They should not be listed as independent alternatives. Checking the utility of temporal encoder, fix the optimizer/action space and separately control the size/cost of the model. Start with one temporal candidate, not all architectures at once.

Reward sets the cost of time, bandwidth, and actions; mandatory security invariants remain hard constraints beyond reward. Do not award abort as a successful recovery. RL is justified if actions change future dynamics and a simple predictor/scoring policy is insufficient.

<a id="73-протокол-воспроизводимости"></a>

### 7.3 Reproducibility protocol

Prior to the final runs, fix primary endpoint, deadline, stability window, minimally significant effect and analysis. Select the number of repetitions according to pilot variance and accuracy, rather than declaring any fixed N sufficient.

Separate train/validation/test with entire episodes, scripts, hosts, and time blocks. The overlaid telemetry windows should not fall into different splits. Scalers, imputation, self-supervised pretraining, and replay buffers are built on training data only; validation serves setup, test opens after fixation.

Comparing policies on agreed seeds of external faults, but not losing the same action-dependent trace to everyone as a full-fledged environment. Network errors in public overlays are not completely controlled by seed: save real traces, versions, timestamps and bootstrap state. Do multiple training seeds; calculate uncertainty intervals by independent episodes/scripts rather than by telemetry strings.

For fairness, record artifact graph, endpoints and source resources, load/concurrency, warm/cold caches, timeout and verify policy. Until the upstream transfer is completed, the service can remain available on the old version: delivery completion and service recovery are different endpoints.

<a id="74-измерение-recovery-и-связь-с-dora"></a>

### 7.4 Measurement of recovery and communication with DORA

Separate the two types of episode. For `DeliveryEpisode`, the success is obtained and verified the desired content graph, and when included in endpoint import, the availability of its digest in the approved registry is confirmed. Workload may not exist yet. If the initial delivery never fails, it is a successful delivery, but not a recovery.

For `ServiceRecoveryEpisode`, success is restored to the preset service/trust postconditions and maintained a continuous healthy window with service-level probe. When the rollout change action is applied, the corresponding workload revision/UID. is checked If you wait or Kubernetes-native restore, the action of your own controller may be absent: this is a valid outcome.

Save `t_fault, t_detect, t_action_start, t_action_end, t_verified`; timestamps of missing action – unknown/not-applicable. Evidence must confirm the actions performed, if any, and the final condition of the selected episode type. Uptime can not be interrupted with a correct rollout. If the outage is not observed, you can not give the rollout time for the duration of downtime.

For one episode: time-to-detect = detect−fault; recovery after detection = verified−detect; full recovery time = verified−fault. MTTD is the mean detection time for a predetermined population, with separate account of undetected incidents. In a real environment, the unknown onset of failure is marked with unknown/interval rather than being replaced by an alert time.

Primary endpoints: Probability of verified recovery to a fixed horizon, total downtime, integrity/policy share of violations and cost of actions. MTTR is the only successful episode in secondary conditional statistics. Do not remove unrepaired episodes. The administrative deadline gives right-wing censorship; terminal abort/SafeMode is considered as a separate outcome, not as an independent censorship. For service recovery and initial delivery, define different success criteria in advance.

Current `DORAEvent` can be read as a legacy approximation, but the study requires `DeploymentEvent` and `RecoveryEpisode` with unique IDs, delivery/service type, corresponding to the artifact/workload subject and cause of the incident. Separate the aggregation by application and environment, eliminate duplicates. The missing dimension is not encoded with zero.

DORA now defines a failed deployment recovery time that refers to a failed deployment; transport outage and security containment should not be automatically included in the same metric. The link to undergraduate work is reusing /observability events and refining measurements, not renaming any cyber MTTR to DORA. See. [DORA metrics](https://dora.dev/guides/dora-metrics/).

<a id="8-ответы-на-15-вопросов-из-раздела-70"></a>

## 8. Answers to 15 questions from 70

| № | Question | Project decision |
|---|---|---|
| 1 | What failures can be repaired? | In MVP, the temporary unavailability of the permitted source, timeout, corrupted download; the usual Pod restart performs Kubernetes. Integrity Failure does not allow launch. |
| 2 | What deterministic actions? | Retry, backoff, eligibility, budgets, transition to Safe Mode, verify and opt-out by policy. |
| 3 | Where do you want AI? | Only for a comparatively better choice among already permissible actions under uncertainty; the necessity is confirmed by experiment. |
| 4 | Where's human approval? | According to the proposed production policy: extension of target/privilege, node containment, trust-root changes and exit from security Safe Mode. In the lab, limited permission is allowed. This is the design of the future system, not a request for permission to audit. |
| 5 | How to Stop Recovery Loop Abuse | Verification of sources/freshness of signals, correlation, environmental restrictions, durable budget, concurrency caps. |
| 6 | How does the budget work? | Atomic reservation to side effect, persist across restart, accounting indeterminate, given by scope/window. |
| 7 | How do you stop flapping? | Hysteresis, minimum dwelling, cooldown, bounded backoff/jitter; exceptions are also limited to policy. |
| 8 | No safe recovery? | Scoped Safe Mode/abort with surveillance and audit; healthy service does not turn off automatically. |
| 9 | How do you measure MTTR? | Separate episode, defined timestamps, verified stability window, accounting for unrecovered outcomes. |
| 10 | Static vs AI? | Common guard/action set/resources and matched fault scenarios; strong customized rule baseline. |
| 11 | HA vs cyber-resilience? | Restart/replicas provides availability; integrity/trust/policy retention for distorted signals and limited containment is an additional property that can be checked separately. |
| 12 | How can the security profile be preserved? | Eligibility prior to selection, binding approval to policy/plan/target, pre-execution rechecking and independent network /identity restrictions. |
| 13 | policy/model versions? | Immutable content digest, schema version, feature schema, training dataset/simulator revision; event stores used versions. |
| 14 | Audit/replay? | Durable operation/event IDs, reasons for decision, observation revisions, execution/verification results; redaction and retention for sensitive metadata. |
| 15 | DORA succession? | Save exporter/legacy reader, fix lifecycle events, add separate recovery aggregation without mixing semantics. |

<a id="9-вердикт-миграции"></a>

## 9. The verdict of migration

| Component | Decision | Meaning. |
|---|---|---|
| main | KEEP | Maintain a thin entry point |
| analyzer | KEEP + HARDEN | Evidence, bounds, normalized snapshot; heuristics remain heuristics |
| projectfs | KEEP + HARDEN | Common probes with explicit path/symlink rules |
| domain | REFACTOR gradually | Legacy DTO Remains; New persisted/API Contracts Versioned Separately |
| generator | REFACTOR + HARDEN | Pure planner → Jenkins renderer → publisher; fix F01 – F05 |
| integration | REFACTOR | Variable Validation, read-only Observations and Opt-in Fault Injection |
| k8sruntime | KEEP now. | Resolver mode is useful; capability model will appear with real API consumers |
| dora | KEEP + HARDEN | First, fix the sources of events, then expand the aggregation. |
| CLI | KEEP + small REFACTOR | Clear normalization of config; application service in the second frontend |
| Jenkins manifests | HARDEN by profile | Working demo and verifiable hardened version |
| provisioning | HARDEN, local REWRITE | Fixed artifacts, verification, idempotence, errors |
| Jenkins as the only model | REWRITE concept | Jenkins remains adapter; build plan separates from deploy authorization |
| Tests. | KEEP + targeted EXPAND | Check semantics, failures, restart and competitive operations |
| Unnecessary technologies | DEFER | CRD/HA, native swarm, RaptorQ, HSM/TPM, several neural architectures – up to a specific hypothesis |

The work sequence, acceptance criteria and abbreviated task for the next step are found in [development plan](master-architecture-plan.en.md). This audit does not confirm the scientific novelty by comparison with a full body of publications: a separate literature review will be required after fixing a narrow research question.
