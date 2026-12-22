# Proxy v2 with independent anchor in working Docker

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.zh-CN.md)

</details>

<a id="proxy-v2-с-независимым-якорем-в-рабочем-docker"></a>

Audited revision of `891c2c588f8bb1dba55732133cfe91edabd6f03e`. Deployment, verification and self-review are performed by one developer.

In the `aprime-delivery-work` circuit, a separate PostgreSQL anchor is launched. It has its own permanent PGDATA, internal network, CA and mTLS LOGIN. The proxy v2 task received five internal networks and five read-only file connections. The image and routes are fixed in the operator's record. The anchor is set to restart along with Docker.

The original Dispatch Authority log is retained. The old scope is anchored and stopped for 1 revision. The old policy head has been revoked, the previous Kubernetes certificate has received a HTTP 403 dry-run Create. For the new job, the exact purpose of `test-ns/test-app-anchor` was added, separate scope and lane in the former OperationStore and a new mutator. kind was restarted to download audit rules for new certificates. The former Deployment retained the UID and the available replica.

The signed release passed Authorizer, Intake and Guard. Proxy received HTTP 201, API audit recorded one Create from `aprime-dispatch-proxy-v2`. The independent Observe received the HTTP 200 and the same UID. The anchor advanced from 1 revision to 2, the current mark coincided with Dispatch Authority. The original Use is saved, the new one is recorded in a separate scope of the same journal. The replay ended with the 1 code without the new Use and no second Create.

Preparatory errors are eliminated before the start of the final task. OperationStore retained the 1 draft revision marker with `unused` status. Intake has accepted the signed 2 revision by the CAS staff. The status of the draft attempt is saved for reconciliation. Diagnostic preparation is included in the package.

The working floor state, SHA-256 and inode checkpoint, 5 source revision, identifiers and launch times of the six shipping containers matched. The floor sequence remained 3. The `dispatch-local.py verify` command reads the current scope and anchor. `verify --legacy` checks the previous Deployment and its original Use record.

At the final revision, 13 source checks and Go race with 2433 PASS test events without FAIL were passed. 720 inputs are verified with Git. An isolated replay of the rollback script has passed six checks and a clean-up. The previous source gate recorded a change of source when correcting the preparation.

[Working arrangements](../../../../scripts/docker-delivery/WORK-LOCAL.en.md#переход-действующего-create-на-v2) · [Recording a work Create](../../../../handoff/DISPATCH-ANCHOR-DOCKER-2026-11-11-evidence/rollout.json) · [Floor and checkpoint reconciliation](../../../../handoff/DISPATCH-ANCHOR-DOCKER-2026-11-11-evidence/working-verification.json) · [Regression rollback](../../../../handoff/DISPATCH-ANCHOR-DOCKER-2026-11-11-evidence/regression-report.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.md)
