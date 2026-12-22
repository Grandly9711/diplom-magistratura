# Block Create with rollback Dispatch Authority

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-2026-11-11.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-ANCHOR-2026-11-11.zh-CN.md)

</details>

<a id="блокировка-create-при-откате-dispatch-authority"></a>

Audited revision of `08f867eb5389cb717accdd9ff0c16b014f177b0f`. The implementation and self-review are performed by one developer.

The `aprime-dispatch-proxy/v2` profile binds scope to an independent PostgreSQL anchor. Under the scope lock, the journal forms a preliminary Use and both checkpoints. Proxy confirms COMMIT anchor to COMMIT magazine. The current authority before POST is then checked. If there is a mismatch, the anchor fixes `journal_mismatch` and the log transaction rolls back. Local consumption OperationStore is counted separately.

The 003 migration revokes the former `burn` from the proxy. Once tied, local status change and recovery epoch are rejected. Operator stop scope is fixed by an independent anchor. For v1 and v2, separate strict configuration schemes are used. [Profile and boundary preparation](../../../../sql/dispatchanchor/README.en.md)

<a id="проверка-на-docker-стенде"></a>

## Check for Docker - test environment

1. Four separate PostgreSQL s served OperationStore, policy head, Dispatch Authority and anchor. PostgreSQL 18.6, kind and individual mTLS LOGIN were used. The v2 configuration without anchor has been rejected.
2. Two different approved requests received one HTTP 201 and two different UID Deployment. The anchor has reached the 3 revision. The backup of the log is removed between shipments, after registering the second request.
3. Backup was rebuilt under the base's former name. The address, TLS, UUID, LOGIN and the open era of 1 are preserved. The first Use was left in the magazine. The new approved request was rejected until POST. The anchor retained the 3 revision, the history and cause of `journal_mismatch`.
4. After OperationStore was restored, the original request was also rejected. After the return of the current journal, another new request was refused. For all three local consumption attempts confirmed, the Create number in the audit remained equal to two, Observe returned HTTP 404.

Six v2 checks and six v1 regression checks have passed, both test environment cleared. The first draft run stopped waiting for the English message CLI. The second found an index type that the strict decoder rejected. Both cases have been corrected, the stderr saved. Passed 13 source checks and Go race with 2433 PASS test events without FAIL. 718 inputs are verified with Git.

The working Docker circuit is checked by reading. Floor kept the sequence 3, hash and inode checkpoint matched. The Deployment worker has the former UID. The v2 profile and the 003 migration are verified on a separate test environment. The boundary of protection requires the preservation of an independent anchor.

<a id="воспроизведение"></a>

## Reproduction

Prepare cached Docker profile images and tools and five free internal subnets.

~~~sh
mkdir -p tmp/dispatch-anchor-repro/scratch
python3 -I -B conformance/dispatchanchor/check.py \
  --output tmp/dispatch-anchor-repro/evidence \
  --scratch tmp/dispatch-anchor-repro/scratch \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --source-subnet 172.30.235.0/24 --policy-subnet 172.30.236.0/24 \
  --kind-subnet 172.30.237.0/24 --fence-subnet 172.30.238.0/24 \
  --anchor-subnet 172.30.239.0/24
~~~

[Scenario Docker](../../../../conformance/dispatchanchor/check.py) · [Report v2](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/anchored-report.json) · [Reconciliation of working status](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/working-floor-checkpoint.json) · [Summary and logs](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.md)
