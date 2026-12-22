# Protected Create in the working Docker loop

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-DOCKER-2026-11-11.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-DOCKER-2026-11-11.zh-CN.md)

</details>

<a id="защищённый-create-в-рабочем-docker-контуре"></a>

Audited revision of **aa4973e2856103a1b5428c11462d24665adec311**. The self-review was made by one developer.

Docker Compose `aprime-delivery-work` has a one-time service called `dispatch-proxy`. The permanent local scope contains a kind with Kubernetes v1.37.0 and Cilium, a separate OperationStore, a policy head and an independent Dispatch Authority. The three PostgreSQL s have separate internal networks, TLS and PGDATA. Kind data in `/var` is connected from the project section. The four permanent containers are set to `unless-stopped`.

Proxy is launched from an image with a verified SHA-256 binary. Docker confirmed the unprivileged UID, read-only rootfs and four accurate read-only mount. The administrative kubeconfig, PGDATA and signature keys are held by the local operator. The `test-ns/test-app` release is prepared in a dedicated scope through the current release authorization, admission and guard.

The final launch ended with the code 0 and HTTP 201. The Dispatch Authority contains one resolution with the digest Precision Command. The Kubernetes audit contains one physical Create for `aprime-v2-executor`. A separate Observe client received HTTP 200 and the same UID. When retested, Deployment had one available replica. Repeat the task ended with the code 1, the number of permissions and Create remained equal to one.

The first deployment used an anonymous Docker-to-kind and filled the system partition. The first scope is closed with the transition to the 2 era. Its sending record and PGDATA are saved, cold copies of the kind are verified by SHA-256. The re-deployment created a new scope and independently recorded work. In the final configuration on the system partition remained about 2 GB.

The working floor retained the 3 sequence and the 5 source revision. The original bytes and inode checkpoint, OID work roles and launch times of all six active shipping containers matched. Verification was performed by reading before and after deployment.

Source gate has completed all 13 checks. Sources are verified with Git-objects of the audited revision. Go race handled 166 packets and 2427 PASS events. Strict historical checks maintain the same status for missing local files.

[Launch of approved work](../../../../scripts/docker-delivery/WORK-LOCAL.en.md#защищённый-create-через-proxy) · [Final launch](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/rollout.json) · [Living circuit reconciliation](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/live-recheck.json) · [The first closed scope](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/retired-initial-scope.json) · [Gate results](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.md)
