# State of A′ at 11 November 2026

<details>
<summary>In other languages</summary>

[Русский](PROJECT-STATUS-2026-11-11.ru.md) · **English** · [简体中文](PROJECT-STATUS-2026-11-11.zh-CN.md)

</details>

<a id="состояние-a-на-11-ноября-2026"></a>

The summary point captures the implementation and results prior to OperationStore recovery protection. The full snapshot implementation and initial evidence is enshrined in `a09d5e1035783722737badddf0015030fe099c98`. [Catalogue of evidence](../../../../handoff/ARCHIVE.en.md)

- Release authorization, admission, and guard are related to the exact context of the operation. Executor v2 allows you to send a single file before creating.
- ObservationWitness uses separate credentials. The selected observation Pod is associated with the outcome. KMS signs fixed bytes, and the independent consumer repeats the proof check.
- The publication of a trusted state is handled by revocation. Relay and consumer deliver confirmed revisions on schedule to Docker. The outer floor protects the local checkpoint from rollback.
- The scheduler in Docker checks the registration deadline for Witness and TLS. On a separate test environment, delivery after renewal, completion of an interrupted switch and new release after both chains have expired are confirmed. In the operating circuit, floor and checkpoint retained the 3 sequence.

The 13 source gate and 2421 Go race PASS were tested. The timing and boundaries of the launches are indicated in the reports.

[Architecture's self-review](../../../../handoff/ARCHIVE.en.md#review-implementation-aprime-2026-11-11.md) · [Extension scenarios](../../../../handoff/ARCHIVE.en.md#v2-delivery-renewal-fix-implementation-2026-11-11-evidence) · [Protection plan OperationStore](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.en.md)

<a id="защита-восстановления-operationstore"></a>

## OperationStore Recovery Protection

In a secure profile, the proxy confirms Create in an external log. On a one-time Docker-test environment, after pg_restore, the same token passed the local consume, and the number of Create queries remained equal to one. The working floor and checkpoint have retained the 3 sequence. [Report and journals](HANDOFF-DISPATCH-RESTORE-2026-11-11.en.md)

<a id="защищённый-create-в-рабочем-docker"></a>

## Protected Create in the working Docker

The proxy assignment was approved by HTTP 201 and left one entry with the independent Dispatch Authority. The replay ended without a second Create. Deployment is confirmed by a separate GET. The working floor and checkpoint have retained the 3 sequence. [Deployment report](HANDOFF-DISPATCH-DOCKER-2026-11-11.en.md)

The regular restart of four Create containers retained the token, external resolution, policy head, UID Deployment and working checkpoint. The `dispatch-local.py verify` team repeats the reconciliation by reading. [Relaunch report](HANDOFF-DISPATCH-RESTART-2026-11-11.en.md)

<a id="новая-эпоха-после-восстановления-operationstore"></a>

## A New Era After OperationStore Recovery

On Docker - test environment checked the change of proxy powers and the opening of the era after logical recovery, as well as the physical enhancement of the straggler standby after disconnecting and stopping the previous primary. In both scenarios, the old Use survived, with a new authorized query receiving one HTTP 201. [Logical recovery](HANDOFF-DISPATCH-RECOVERY-2026-11-11.en.md) · [Physical switching](HANDOFF-DISPATCH-FAILOVER-2026-11-11.en.md)

<a id="блокировка-при-откате-журнала-dispatch-authority"></a>

## rollback lock of Dispatch magazine Authority

The proxy v2 profile confirms the log checkmark in a separate PostgreSQL. On the Docker - test environment rollback caused a scope stop and zero new Create. The return of the current magazine kept the stop. The working floor and checkpoint are aligned with reading. [Implementation and results](HANDOFF-DISPATCH-ANCHOR-2026-11-11.en.md)

<a id="proxy-v2-в-рабочем-docker"></a>

## Proxy v2 in the working Docker

The independent anchor is installed in the working circuit. The newly approved Create for `test-ns/test-app-anchor` received a HTTP 201, the replay is blocked. The original Use, former Deployment, floor and checkpoint are saved. [Deployment and verification](HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.en.md)

[Source document](../../../../handoff/PROJECT-STATUS-2026-11-11.md)
