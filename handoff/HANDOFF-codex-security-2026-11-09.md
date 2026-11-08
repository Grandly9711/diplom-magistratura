# Security implementation handoff — 9 November 2026

Owner task: external `security/DEVELOPER-TASK-2026-11-09.md`, based on `382a1b06`.
Work is solo with self-review/local commits. General audit remains deferred.
The prior evidence-gate work is complete in `51a6a18c`, `382a1b06`, `71b0a868`,
with its separate packet in `0461048f`; it is not counted as a security fix here.

| Finding/slice | Change | Observed test | Status |
|---|---|---|---|
| PLAT-04 admin k3s config | `a584f72c`: persistent private CLI prefix, read-only systemd/effective launch/PID and file metadata guard on fresh/re-run/skip; no admin copy to CI | 13 root/systemd/shell fixtures, real other-UID access denial, 6 baseline shell assertions, two protection-removal RED/restored GREEN controls | FIXED / TESTED supported fixture profile |
| PLAT-04 separate CI principal | Same commit: exact GET-only reference Role and private short TokenRequest/tokenFile config writer | 5 file-writer methods; actual kind API, client-go positive, 10 initial Forbidden cases, two broadened-Role semantic controls and restored denial/positive reads | FIXED / TESTED reference RBAC profile |
| PLAT-01 Jenkins capabilities | Pending next slice | Not yet rerun or changed | OPEN |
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
