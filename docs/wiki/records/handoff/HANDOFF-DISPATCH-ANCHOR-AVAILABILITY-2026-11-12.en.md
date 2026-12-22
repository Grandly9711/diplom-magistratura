# Inaccessibility and restart of the Dispatch Authority independent anchor

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.zh-CN.md)

</details>

<a id="недоступность-и-перезапуск-независимого-якоря-dispatch-authority"></a>

Audited revision of `3bdfc429663bdce3c79110fa74a05992a197c364`. Checking and self-review are performed by one developer.

<a id="отказ-при-недоступном-якоре"></a>

## Refusal at unavailable anchor

On a separate Docker - test environment prepared an approved Create. After checking metadata, the operator suspended only the independent anchor container. Proxy confirmed locally produced OperationStore and returned the 1 code with a diagnosis of unconfirmed log continuity. The pre-Use rolled back. In Dispatch Authority, there were zero Use records left, in the Kubernetes audit zero Create, the independent GET received HTTP 404.

After the `docker unpause`, the magazine mark and the 1 revision of the anchor were preserved. Two new approved HTTP 201 requests have been received. Separate checks into the restoration of an old journal, the restoration of OperationStore and the return of a current journal have kept the expected lock. All seven test environment inspections and cleanups have been completed.

<a id="рабочий-docker"></a>

## Working Docker

The operator held `dispatch_lock` and checked for no work to be done before `docker restart --time 20 aprime-delivery-work-dispatch-anchor`. Only the anchor container restarted. Its identifier, constant PGDATA, TLS-pin and PostgreSQL system identifier are preserved. The story, LOGIN/OID bindings, 2 operating scope revision and the operator stop of the former scope at 1 revision coincided.

The customer with the pre- and post-certificate completed the TLS 1.3 request with `sslmode=verify-full`. LOGIN retained scoped advance rights and no access to the internal scheme. `dispatch-local.py verify` and `verify --legacy` confirmed the previous UID and available replicas of both Deployment. The floor sequence remained 3. SHA-256 and inode checkpoint, a 5 source revision and the status of the six shipping containers matched.

<a id="проверки-исходников"></a>

## Source checks

The Docker source gate has passed all 13 checks. 720 inputs are verified with Git. The Go race recorded 2433 PASS test events without FAIL.

[Inaccessibility scenario](../../../../conformance/dispatchanchor/check.py) · [Report test environment](../../../../handoff/DISPATCH-ANCHOR-AVAILABILITY-2026-11-12-evidence/docker-report.json) · [Work restart reconciliation](../../../../handoff/DISPATCH-ANCHOR-AVAILABILITY-2026-11-12-evidence/working-restart.json) · [Summary of inspections](../../../../handoff/DISPATCH-ANCHOR-AVAILABILITY-2026-11-12-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.md)
