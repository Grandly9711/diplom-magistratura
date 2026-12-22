# Opening of a new era of Dispatch Authority after OperationStore restoration

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-RECOVERY-2026-11-11.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-RECOVERY-2026-11-11.zh-CN.md)

</details>

<a id="открытие-новой-эпохи-dispatch-authority-после-восстановления-operationstore"></a>

Audited revision of `3cf82b61cf520f7b53c21ea79ac1db56c12bb0b4`. Implementation, verification and self-review are performed by one developer.

The `002_live_proxy_enrollment.sql` migration verifies at the opening of the era that the registered PostgreSQL LOGIN is available for entry, kept OID, enters the proxy role and does not have owner privileges. revocation access and reconciliation confirmations are recorded by the operator in digest recovery log.

<a id="проверка-в-docker"></a>

## Testing in Docker

- The backup was removed from the original OperationStore prior to the first request. Create received HTTP 201. The independent mTLS GET confirmed UID Deployment, an external magazine retained Use with the 1 number in the 1 era.
- The operator closed the scope, revoked the previous policy head and completed the open PostgreSQL sessions of the original OperationStore and Dispatch Authority. New connections with old powers were refused. After the Kubernetes RoleBinding was removed, the old certificate received HTTP 403 in the new connection and in the previously opened TLS session.
- After `pg_restore`, the old marker was not found in the restored database. External Use is preserved. The refurbished base accepted a new certificate for scoped LOGIN and rejected the previous one. After checking the original UID, the operator removed the test Deployment.
- The record of the new proxy with `NOLOGIN` left scope closed. After activating a separate LOGIN, checking its mTLS route and failing the former LOGIN, the operator ushered in the 2 era. The uniqueness of principal/request_id has kept the re-registration of an old request blocked.
- The new request was released authorization, admission and Guard from the restored database. Kubernetes took one Create from the new proxy and issued a new UID. The external magazine added Use with the number 2 and kept the 1 era record unchanged.

All six final run checks passed, test environment cleared. The two intermediate runs stopped at runner errors when processing the policy head output and closing the TLS client. Causes and statuses are retained in the summary.

The 13 source gate checks have been completed. 711 inputs are verified with Git audited revision. Go race recorded 2427 PASS test events without FAIL when bypassing 166 packets.

<a id="рабочий-контур"></a>

## Working circuit

Migration was applied on a separate test environment. In the working circuit, a reconciliation is made by reading. Floor retained the 3 sequence, the source remained on the 5 revision. The hash and inode checkpoint matched. The six shipping containers still have their identifiers and launch times. The Create worker retained the 1 era and the former UID available Deployment.

test environment covers operator opening after logical recovery within one PostgreSQL primary. The Kubernetes reconciliation was performed by a separate Observe credential and recorded by the API audit. Physical switching primary and restoring the Dispatch Authority itself require separate qualifications.

[Scenario test environment](../../../../conformance/dispatchrecovery/check.py) · [Report Docker](../../../../handoff/DISPATCH-RECOVERY-2026-11-11-evidence/docker-report.json) · [Floor and checkpoint reconciliation](../../../../handoff/DISPATCH-RECOVERY-2026-11-11-evidence/working-floor-checkpoint.json) · [Summary of inspections](../../../../handoff/DISPATCH-RECOVERY-2026-11-11-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.md)
