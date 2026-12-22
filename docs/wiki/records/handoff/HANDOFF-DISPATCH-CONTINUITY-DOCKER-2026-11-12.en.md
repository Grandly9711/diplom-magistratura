# Proxy v3 and the Continuity Registry in Docker

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.zh-CN.md)

</details>

<a id="proxy-v3-и-реестр-непрерывности-в-рабочем-docker"></a>

Audited revision of `441491f0d56ff4b94eb4b307eea632de393bbbb5`. Deployment, verification and self-review are performed by one developer.

<a id="рабочий-профиль"></a>

## Working profile

In the `aprime-delivery-work` circuit, `aprime-delivery-work-dispatch-continuity` works with PostgreSQL 18.6 (Debian). The registry has its own PGDATA, PostgreSQL system identifier, CA and scoped mTLS LOGIN. The network is internal, ports on the host are not published. The container is configured to restart from Docker, server TLS files are stored in PGDATA. Runtime can obtain admission through `require_active`, and the confirmation of restoration belongs to the registry operator. The previous SQL proxy and anchor calls have been recalled for runtime.

In a separate scope and lane, Create is approved for `test-ns/test-app-continuity`. The current Kubernetes mutator and its audit are preserved, the kind has continued to work without restarting. Admission allows Create only for a new purpose and retains the old UPDATE rules. The old anchored scope is stopped, its history and Deployment are preserved.

The first start of the new database stopped at the preparation of a bind catalog. With `umask 077`, PostgreSQL could not pass through the PGDATA catalog with `0700` mode. Preparation now explicitly establishes `0755` at the bind root inside the operator's private directory. The first start ended before the migrations of the working anchor, Dispatch Authority and Kubernetes changes. Re-installation's gone.

[Installation and inspection command](../../../../scripts/docker-delivery/WORK-LOCAL.en.md#переход-действующего-create-на-v3)

<a id="подтверждённый-create"></a>

## Confirmed Create

Authorizer, Intake, and Guard have prepared new work. The one-time Compose job used a fixed v3 image, six internal networks and six read-only connections, including `/continuity`. One backend registry recorded `require_active` and session verification after the COMMIT anchor and log. API returned HTTP 201. Independent Observe received HTTP 200 and UID `eb8d250a-0a7d-4506-ad79-c064deb16095`, coinciding with the audit of the only Create. The new Use was recorded once. The replay returned the 1 code without a new Use and POST entry. The active recording of the operator is fixed as v3.

[Deployment recording](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/rollout.json) · [Journal of the registry](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/registry-session.log)

<a id="сохранность-и-проверка-исходников"></a>

## Safety and verification of source materials

`dispatch-local.py verify` confirmed active v3. The `--anchor-v2` and `--legacy` variants confirmed the previous UID, available replicas, and previous Use records. The states of all six shipping containers, the floor with the 3 sequence, SHA-256 and inode consumer checkpoint and the 5 source revision matched.

At the final revision, 13 source inspections were completed, including the Go race. Source reconciliation and a summary of raw events are saved next to the journal. The first gate recorded a change in the script after fixing PGDATA.

[Reconciliation of the working circuit](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/working-verification.json) · [Summary of the original gate](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.md)
