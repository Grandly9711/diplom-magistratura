# Restart the Work Registry and Create through proxy v3

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.zh-CN.md)

</details>

<a id="перезапуск-рабочего-реестра-и-новый-create-через-proxy-v3"></a>

Audited revision of `426765ea7f71b946efec9856087bab53277c29c8`. The operation, verification and self-review were performed by one developer.

<a id="рабочий-перезапуск"></a>

## Working restart

Under `dispatch_lock`, the absence of active proxy jobs and runtime registry sessions was checked. The `docker restart --time 20` is designed for the exact ID `aprime-delivery-work-dispatch-continuity`. The start time of PostgreSQL has changed. ID containers, internal address, bind PGDATA, PostgreSQL system identifier, OID database and LOGIN, registry strings and digest public TLS certificates are preserved. Scoped LOGIN before and after has received TLS 1.3 clearance with `sslmode=verify-full`. The anchor and Dispatch Authority marks matched the original ones immediately after the restart.

[Reset reconciliation](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/registry-restart.json)

<a id="новый-одобренный-create"></a>

## Newly approved Create

Selected a separate target `test-ns/test-app-continuity-restart` with its own scope and lane. Precise Create was allowed during the inspection. The new release was released by Authorizer, Intake and Guard. The one-time Docker job used an installed image, six internal networks and the same TLS proxy v3 pins. One PostgreSQL session recorded `require_active` and checked the availability of the withholding tolerance after the COMMIT log and anchor.

Proxy has returned HTTP 201. The audit recorded exactly one Create, and the independent Observe received HTTP 200 and the same UID `bbab05b2-9e54-4e83-b183-2a449fb6c37a`. Dispatch Authority has retained three previous Uses and added a new one. Repeat the task ended with the 1 code without a new Use or POST entry.

The test scope is stopped at anchor. Observe's temporary authorization has been withdrawn. The previous exact purpose of Create has been restored, and UPDATE resolution has been retained for the new Deployment. The new Deployment is saved with one replica available. `test-ns` quota raised from three to four Pod The `operator-v3.json` staff record matched the original byte.

[Recorded Create](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/create.json) · [Log of the registry](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/registry-session.log)

<a id="сохранность-и-проверки-исходников"></a>

## Safety and verification of source materials

UID and available replicas of all three previous Deployment s have been verified. Floor matched the 3, SHA-256 and inode consumer checkpoint sequences, revision of the 5 source and status of six shipping containers. Only the start time of the registry has changed in the working dispatch.

The Docker source gate has passed 13 inspections. 728 inputs are verified with Git. Go race recorded 2440 PASS events in 166 packets without FAIL.

[Working reconciliation](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/working-verification.json) · [Summary of the original gate](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.md)
