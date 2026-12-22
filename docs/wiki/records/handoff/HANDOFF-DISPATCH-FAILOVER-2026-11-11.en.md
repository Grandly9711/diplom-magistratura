# Physically switching OperationStore to straggled PostgreSQL standby

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-FAILOVER-2026-11-11.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-FAILOVER-2026-11-11.zh-CN.md)

</details>

<a id="физическое-переключение-operationstore-на-отставшую-postgresql-standby"></a>

Audited revision of `2e6c29da45e9b7d476a288fed9377352685444b3`. Implementation, verification and self-review are performed by one developer.

<a id="сценарий"></a>

## Scenario

1. In a separate Docker circuit, the second PostgreSQL 18.6 was raised. test environment tested the physical backup via `pg_verifybackup` and waited for WAL to flow through mTLS. The transaction request to record in standby was refused.
2. Before the first operation, the operator stopped replication. Original primary executed one Create via proxy. The marker appeared in OperationStore, an external magazine that added Use in the 1 era. The marker in standby was missing, her WAL lagged behind.
3. The operator closed the scope and revoked the policy head. The previous OperationStore session ended and the new connection was denied. The standby boost team refused twice. The first failure was received when the primary was connected, the second after disconnecting it from the network while PostgreSQL was still running.
4. After stopping the previous container and checking its network connections, the operator increased the standby at a closed scope. PostgreSQL retained the cluster ID and switched from timeline 1 to timeline 2. The new primary has a separate network address and a TLS key. The previous client certificate did not pass authentication on the new primary.
5. With the change of proxy and independent GET, the operator ushered in the 2 era. The old request has not been re-registered. The new authorized request received one HTTP 201 and a new UID Deployment. Dispatch Authority retained the original Use and added a second with the 2 sequence.

Nine physical switching checks and six logical recovery checks passed, both test environment cleared. The first physical run stopped at an incomplete SQL runner request. His stderr is saved. All 13 source checks have been completed. Verified by 712 inputs with Git, the Go race recorded 2427 PASS test events while bypassing 166 packets.

The working circuit is checked by reading. Floor kept the sequence 3, hash and inode checkpoint matched. The Create worker retained the 1 era and the former UID available Deployment.

The run covers controlled switching with a single Docker-demon, intentional backlog of WAL and an independent Dispatch Authority. Switching between hosts and restoring the Dispatch Authority itself requires separate checks.

<a id="воспроизведение"></a>

## Reproduction

Prepare cached images and tools of the Docker working profile, a new result directory and four free internal subnets.

~~~sh
mkdir -p tmp/dispatch-failover-repro/scratch
python3 -I -B conformance/dispatchfailover/check.py \
  --output tmp/dispatch-failover-repro/evidence \
  --scratch tmp/dispatch-failover-repro/scratch \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --source-subnet 172.30.235.0/24 --policy-subnet 172.30.236.0/24 \
  --kind-subnet 172.30.237.0/24 --fence-subnet 172.30.238.0/24
~~~

[Scenario Docker](../../../../conformance/dispatchfailover/check.py) · [Physical switch report](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/physical-report.json) · [Journal PostgreSQL](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/postgres-timeline.txt) · [Summary of inspections](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.md)
