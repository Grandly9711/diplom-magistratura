# Restoration of the independent anchor Dispatch Authority

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.zh-CN.md)

</details>

<a id="восстановление-независимого-якоря-dispatch-authority"></a>

Audited revision of `126516ad2c3586caaab5b86219e2fdb2b380809a`. The implementation and self-review are performed by one developer.

<a id="операторский-контур"></a>

## Operator circuit

The `aprime-dispatch-proxy/v3` profile uses a separate PostgreSQL continuity. Its operator closes Create via `freeze` and confirms the exact new incarnation through `confirm`. Runtime holds a shared registry lock during anchor and Dispatch Authority recording and until the HTTP call is completed. The candidate base checks its PostgreSQL system identifier and OID database. Each operating scope receives a separate fresh LOGIN/OID..

A full, current mark is submitted for restoration, stored regardless of the archive. The operator checks it against the candidate, checks all the marks of the preserved Dispatch Authority and protects the old channels. If the reliability of the full mark or fence is not confirmed, the registry remains closed. The script uses the `pg_dump -Fc` and `pg_restore --exit-on-error` logical archives as a separate database. Before transferring data from a physical copy with the same identity, you need fencing and logical unloading to a new database. The new cluster separately prepares the ownership roles from the 001 migration and the `EXECUTE` owner’s right to `pg_catalog.pg_control_system()` in the restored database.

[Reconstruction arrangements](../../../../sql/dispatchcontinuity/README.en.md)

<a id="отдельный-docker-стенд"></a>

## Separate Docker - test environment

The script used six isolated PostgreSQL and a cluster of kind with Cilium. The operator disabled the original anchor's endpoint network, restored two real-world archives, and verified the log, recovery record, and Kubernetes audit. All eight test environment inspections and cleanups have been completed.

- The original incarnation was performed by one approved Create with HTTP 201.
- After freeze, new requests were refused until restoration, after preparation of an accurate archive and when handling the old pin after confirmation. None of these calls added Use to Dispatch Authority or sent POST. The independent GET returned the HTTP 404.
- The old archive had the same journal marks, but lost a late stop of one scope. The full mark was rejected by the archive. An incomplete LOGIN set and reuse of LOGIN for the two scopes are also rejected.
- Confirmation with an incorrect mark kept the freeze. After confirming the actual recovery record, the new approved Create received HTTP 201 and the new UID. The original Use, the stopped scope and the adjacent operating scope are preserved.

[Scenario](../../../../conformance/dispatchanchorrestore/check.py) · [Report test environment](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/docker-report.json)

<a id="рабочий-контур-и-проверки-исходников"></a>

## Operating circuit and source checks

The v3 profile is qualified on a separate test environment. In the working v2, the live anchor and available replicas of the two Deployment are checked by reading. Floor matched the 3, SHA-256 and inode consumer checkpoint sequences, 5 source revisions, UID of both Deployment and the status of all six shipping containers.

The Docker source gate has passed 13 inspections. SHA-256 of all 726 verified inputs are checked against the specified Git revision. Go race recorded 2440 PASS test events in 166 packets without FAIL. Including checked the retention of admission until the completion of transport, loss of response and a closed registry before the call of transport.

[Working circuit](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/working-preservation.json) · [Source checks](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/qualification.json)

The former proxy v2 profile has passed seven checks and cleared on a separate Docker-test environment with initial migrations. Behavior with the inaccessibility of the anchor and the restoration of the old magazine remained.

[Regression of proxy v2](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/proxy-v2-report.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.md)
