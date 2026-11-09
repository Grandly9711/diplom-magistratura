# Security implementation handoff — 9 November 2026

Owner task: external `security/DEVELOPER-TASK-2026-11-09.md`, based on `382a1b06`.
Work is solo with self-review/local commits. General audit remains deferred.
The prior evidence-gate work is complete in `51a6a18c`, `382a1b06`, `71b0a868`,
with its separate packet in `0461048f`; it is not counted as a security fix here.

| Finding/slice | Change | Observed test | Status |
|---|---|---|---|
| PLAT-04 admin k3s config | `a584f72c`: persistent private CLI prefix, read-only systemd/effective launch/PID and file metadata guard on fresh/re-run/skip; no admin copy to CI | 13 root/systemd/shell fixtures, real other-UID access denial, 6 baseline shell assertions, two protection-removal RED/restored GREEN controls | FIXED / TESTED supported fixture profile |
| PLAT-04 separate CI principal | Same commit: exact GET-only reference Role and private short TokenRequest/tokenFile config writer | 5 file-writer methods; actual kind API, client-go positive, 10 initial Forbidden cases, two broadened-Role semantic controls and restored denial/positive reads | FIXED / TESTED reference RBAC profile |
| PLAT-01 Jenkins capabilities | `cd53ff73`: empty controller Role; external launcher/deployer; PSA and fail-closed field admission; fresh private controller home and disposable offline build | API-05: 32 Forbidden cases and two semantic controls; runtime-01/network-01: actual Jenkins 2.580.2 builds and hardened Pods; 20 network flows with three policy removal/restoration controls; full Go build/vet/race/gofmt green | FIXED / TESTED one-node reference profile |
| SQL-01 caller scope hypothesis | Full installed-chain/ACL/caller-OID matrix pending; do not assume exploit | Not yet reproduced | NOT REPRODUCED |
| Feed reader TLS session expiry | Supplied probe and pre/post-read checks pending | Not yet rerun | OPEN |
| Running Pod profile | Versioned contract diff/ADR/probes pending; v1 stays unchanged | No nonzero Pod qualification claimed | OPEN DESIGN |
| OperationStore restore / root custody | Separate decisions and acceptance matrices pending | No new restore/custody protocol claimed | OPEN DESIGN |

P1 packet: `SECURITY-K3S-codex-2026-11-09-evidence/`. The actual kind profile was
Kubernetes v1.37.0, kind v0.33.0 on the existing pinned Debian node image and an
owned internal Docker bridge (`10.239.91.0/24`); cleanup succeeded. CA/client keys,
admin config and the real short-lived token were private temporary files and were
removed. The packet contains safe API responses, public object metadata, command
metadata and source pins. Two real Role mutations are detections of those exact
errors, not completeness of the capability threat model.

The k3s installer itself was not run on a VPS or real k3s service. Its shell
branches and systemd records are explicit fixtures. Linux owner/mode, PID and
cross-UID filesystem access are real inside the disposable Debian Docker
container. Original world-readable mode and guard bypasses give six semantic
failures; the same oracles pass after the fix. The systemd JSON signature was
checked read-only on the host without logging arguments. Self-review found that
k3s hides process title: a positive counterexample is retained, and checking
`/proc/cmdline` was replaced by typed systemd ExecStart linked to MainPID. The
supported unit has literal private flags first, no conflicting drop-ins/hooks,
no pending reload, a root process and actual root:root 0600 file. Unknown profiles
refuse; the tool does not restart, chmod, copy or rotate existing credentials.

Early root-fixture setup attempts used a noexec tmpfs and a cross-filesystem
hardlink. Their failures remain in `fixture-setup-failures/`; they are not semantic
detections. The corrected fixture uses an executable private /stand and links
within the synthetic config filesystem. No TTL, timeout, authority or negative
case was relaxed to make it pass.

The reference CI Role cannot subtract external group/ClusterRoleBinding grants;
those require operator inspection on another installation. No Jenkins build
placement, workload-creation admission or NetworkPolicy enforcement is qualified
by this read-only CI slice. No production/user cluster, real credential rotation,
Go domain/application, signed profile, historical migration/evidence or golden
bytes were changed. The historical gate with its missing Git revision remains
BLOCKED / NOT REPRODUCED. Next work is PLAT-01 in the owner's priority order.

## PLAT-01 bounded API/build/network result

The new `SECURITY-JENKINS-codex-2026-11-09-evidence/` packet records the exact tuple.
`api-05` passed with cleanup/source pins unchanged. The old Role let the same
valid controller token GET a synthetic Secret (200); applying the empty Role
changed the real response to Forbidden (403). Removing the build admission
binding let the launcher create a Pod with the foreign SA (201); restoring it
gave Forbidden and the valid positive Pod still passed. The deploy token changed
only its enrolled app template; direct foreign-target/Secret/replica/template
deviations were refused. This does not subtract unknown external grants.

`runtime-01` passed on Kubernetes 1.37.0/Cilium 1.20.4 with fresh storage and the
published Jenkins 2.580.2 Debian/JDK21 image. Operator-only core Freestyle ran on
one disposable inbound agent with one executor, no workflow/provider plugins and
controller executors=0. A real offline CLI build completed SUCCESS and archived
the binary. Runtime inspect and actual admitted Pods are recorded, with the
one-use connection value redacted. The agent had UID/GID 10001, zero effective
capabilities and no checked Kubernetes/control/cloud/DB tokens or runtime sockets.
The deploy identity stayed outside Jenkins. The whole owned cluster was removed.
This first build result by itself did not qualify NetworkPolicy enforcement.
The separate `network-01` run repeated the actual build/API checks and measured
20 real connections: six healthy/allowed replies, ten denied replies and four
named illegal successes after individually removing the three network policies.
Restoration blocked those same flows, while DNS/agent→controller and live backend
controls passed. Job→API used normal TLS and a public CA only, no job credential;
this is network evidence, separate from the actual scoped API Forbidden checks.
Seven Cilium barriers required exact policy names and realized endpoint revisions.
Cleanup and source pins passed. This qualifies only the measured one-node tuple,
not a vendor support claim for Kubernetes 1.37 or a complete containment proof.

Go qualification after adding the public fixture: build/vet/race/gofmt all exit0,
43 tested packages and 2119 test PASS events, zero FAIL events; the pre-existing
Groovy runtime test remains SKIP. Architecture checks ran within the full Go run.

Harness corrections retained as failed attempts: API-01 name conflict ran before
admission; API-02 lacked explicit Forbidden reasons (validation rules unchanged);
API-03 used an incoherent privileged/escalation combination rejected as Invalid
before admission. API-04 hit the asynchronous binding cache. API-05 uses a bounded
dry-run watch barrier, followed by the same real negative/removal/restored-positive
calls. No schema/setup refusal counts as a semantic detection, and no security
condition, authority, TTL, resource or timeout was increased to obtain PASS.
