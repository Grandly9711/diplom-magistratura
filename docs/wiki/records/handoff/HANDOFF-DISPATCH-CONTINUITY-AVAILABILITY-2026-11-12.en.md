# Create Failure and Restart the Continuity Register

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.zh-CN.md)

</details>

<a id="отказ-create-и-перезапуск-реестра-непрерывности"></a>

Audited revision of `b3686e1758ae1fd3f77b944499f5d796074e62ac`. Checking and self-review are performed by one developer.

<a id="отдельный-docker-стенд"></a>

## Separate Docker - test environment

The script ran proxy v3 with real PostgreSQL 18.6 (Debian) and Kubernetes kind with Cilium. The registry received a separate network and its own Docker-volume PGDATA. Only the registry container was stopped by `docker stop --time 20`. Proxy returned the 1 code with an unconfirmed continuity diagnosis. OperationStore has retained the only local transition to `use_authorized`. Dispatch Authority has zero Use left, Kubernetes audited zero new Create, independent Observe returned HTTP 404. The Dispatch Authority and anchor marks matched the original ones.

The `docker start` team launched the same container with the same volume. The start time of PostgreSQL has changed. The system identifier, OID database and LOGIN, the current incarnation and registry bindings are preserved. The Scoped LOGIN has again been granted TLS 1.3 clearance on its previous route. Repeat the previous task is rejected as already used, without a new local transition, Use or POST.

A new approved assignment with another WorkID and a marker received HTTP 201. The audit recorded exactly one Create, the independent Observe received HTTP 200 and the same UID. In Dispatch Authority, there is one new work. The rest of the anchor recovery scenarios on this test environment have also passed. All 11 checks and cleanups have been confirmed, including the deletion of the registry volume.

[Scenario](../../../../conformance/dispatchanchorrestore/check.py) · [Report test environment](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/docker-report.json) · [Log run.](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/docker.stdout.txt)

<a id="рабочий-контур-и-исходники"></a>

## Operating circuit and source

The working circuit is checked by reading before and after the run. Floor matched the 3, SHA-256 and inode consumer checkpoint sequences, revision of the 5 source and status of six shipping containers. The identifiers and start times of the six working dispatch containers, including the registry, matched. All three Deployment workers retained the UID and available replicas.

The Docker source gate has passed 13 inspections. 728 of the original inputs are verified with Git. Go race recorded 2440 PASS events in 166 packets without FAIL.

[Reconciliation of the working circuit](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/working-preservation.json) · [Summary of the original gate](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.md)
