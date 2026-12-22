# Revocation delivery queue

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The relay enqueues an exact revision for one consumer. The worker selects a live job and receives its reporting token only after a confirmed claim.

Exercise the route through the worker’s `run-next` entry point. Record the same job ID and status before and after the call, the `Claim` count and recipient state. An empty SOCKS address should leave it `queued` with zero `Claim` calls. In the populated-address control verify that the worker reaches the claim. For certificate validity observe `Open`, dial counts and service reads separately.

**How to interpret the result**

Compare status before and after the run, stream ID, revision and checkpoint receipt. After a lost acknowledgement the saved history is available for reconciliation.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [next.go · RunNext](../../internal/aprime/application/deliveryjob/next.go#L22)

Check or fixture · [check.py · main](check.py#L289)

[Definitions](../../docs/wiki/entities.en.md#feed) · [Algorithm](../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/deliveryjob
```

<a id="record"></a>

<a id="scoped-v2-delivery-jobs"></a>

## Scoped v2 delivery jobs

Install floor migration [003](../../sql/checkpointfloor/003_v2_delivery_jobs.sql) after [002](../../sql/checkpointfloor/002_incarnation_cutover.sql) in the independent floor database. For each consumer purpose, the floor owner opts in the exact current incarnation, checkpoint and enrollment. Use its existing floor writer LOGIN and original consumer snapshot ID.

~~~sql
INSERT INTO floor_core.delivery_streams
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose,
     snapshot_id, worker_login, worker_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose',
       :'snapshot_id', rolname, oid
FROM pg_roles WHERE rolname = 'consumer_login';
GRANT aprime_floor_delivery_worker TO consumer_login;
~~~

The floor owner queues a specific signed deny publication with its original scope and exclusive event window. The descriptor can come from the selected publication receipt and its public signed state. The consumer checks the actual signature, root enrollment and exact pin before advancing the floor.

~~~sql
INSERT INTO floor_core.delivery_jobs
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose,
     revision, epoch, deny_status, envelope_digest, issued_at, not_after)
VALUES (:'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose',
        :revision, :epoch, :'status', :'envelope_digest', :'issued_at', :'not_after');
~~~

Use the existing bounded v2 follower config with the enrolled floor writer's mTLS connection. The command selects the configured stream for the purpose.

~~~sh
aprime-pod-trust-state-delivery-job status CONFIG outcome_attestation
aprime-pod-trust-state-delivery-job status CONFIG outcome_attestation 4
aprime-pod-trust-state-delivery-job run CONFIG outcome_attestation 4
~~~

Status uses only the scoped job connection. Run confirms the one durable claim, then opens pinned HTTPS transfer. The follower retries acquisition within the original signed window. A complete response reaches one adoption attempt. A different digest, authenticated revision or time window refuses before floor CAS. A known or superseded revision cannot be adopted again through this job.

Completion records a confirmed floor sequence and digest for the exact signed envelope, after independent floor COMMIT and local checkpoint persistence. It is an administrative result. CI trust comes from the separate current outcome verifier. Delivery enrollment is specific to the floor incarnation.

After a lost claim reply, inspection can show a permanent claim. An expired claim projects attention with its original claim time. After an uncertain floor CAS, the worker stops and records attention when it can confirm that report. The operator can separately run the existing read-only recovery command to reconcile a lagging checkpoint. After a lost report reply, status can show the committed completion. A repeated run of a claimed job refuses. The [automatic delivery setup](../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md) adds a scoped relay and `run-next` for confirmed future publications.

<a id="checks"></a>

### Checks

For the pre-claim Tor route check, the standalone runner starts a private PostgreSQL primary on loopback and uses floor migrations 001–004. The native `status` command confirms the live pin over mTLS before the first `run-next`. An operator connection over a private Unix socket reads the job, committed claims and reports, checkpoint history and head digest. PostgreSQL logs executed statements for the actual worker login with bind values suppressed.

```sh
bash conformance/deliveryjob/run-tor-postgres.sh
bash conformance/deliveryjob/run-tor-postgres.sh --review-baseline
```

The first command expects a queued job and zero Claim executions with an empty SOCKS address. With the enrolled address it expects one committed Claim for the same job. The loopback peer then refuses CONNECT, the worker records `attention_required`, and a new invocation leaves the claim and receiver untouched. Both invocations that return a worker error are evaluated using their SQL, state and proxy observations. The baseline command runs the same test against the CLI from `d15004d3c2e0077ca194351bf67e151c239f0911`; it returns exit 1 when that CLI claims the job with the empty address.

The runner prints a fresh directory under `tmp/` containing checkout and worker source information, the executable SHA-256, test output and component exit codes. Docker pipes compiled binaries into the runtime container. Set `APRIME_GO_DOWNLOAD_CACHE` to a populated Go module download directory to also build with the network disabled. With the cache unset, Go downloads dependencies inside the builder. The PostgreSQL container always uses `--network none`. The runner removes its containers and any images newly pulled by that invocation. [Recorded observations](../../docs/security-local.en.md#r1-на-postgresql)

The default command also runs `TestTorWorkerPostgresSignedDelivery`. Two private PostgreSQL primaries start from identical checkpoint bytes. Their queued jobs pin the same signed revocation. Both clients use the same SOCKS listener and mTLS handler. The first receiver gets the preceding, still-valid signed active revision. The exact-revision control gets the pinned revocation. Each receiver is observed through a separate `run-next`, another `run-next` after the current revision is available, and a read-only `status` process.

`test.log` contains the signed bytes served by the handler, the SQL log interval for each process, and the checkpoint bytes separately read from PostgreSQL and the local file after the first invocation. The completion receipt must identify that exact floor sequence and digest. The historical switch runs the original pre-claim check only. [Signed delivery observations](../../docs/security-local.en.md#доставка-подписанного-отзыва-на-postgresql)

`TestTorWorkerPostgresCheckpointRecovery` runs the native current verifier and delivery worker. A fresh policy-head primary, the receiving floor and a control floor each have a separate data directory and CA. The verifier first accepts the signed outcome. A single authenticated GET delivers the pinned revocation. The test restarts the floor postmaster using its existing data directory and then replaces just the receiver's file with its original active bytes.

The writer's rejected recovery request appears in PostgreSQL as a permission error and a failed statement. The scoped recovery login makes two successful `recover_head` reads, copies the exact retained bytes to the file, and leaves the floor sequence intact. A new verifier refuses the recovered revocation. A separate receiver with the matching original floor still verifies the same signed report within its validity window. The log records process exits, each primary's SQL, the authenticated GET, both files' digests and the postmaster identity across the restart. [Measured results](../../docs/security-local.en.md#отзыв-после-перезапуска-postgresql-и-восстановления-файла)

The same command runs `TestTorWorkerPostgresPolicyOutage`. Two independent receivers start with the same signed report, current policy and active state. The stand stops their shared policy primary. It brackets the commands with `pg_ctl status` and TCP probes of the enrolled loopback address. During this interval, only one receiver runs its delivery worker against the HTTPS feed. After restarting the same primary, separate native verifiers check each receiver. The logs identify the pending job, the adopted revocation, the source of each refusal and the last positive decision inside the report's original validity window. [Policy outage observations](../../docs/security-local.en.md#остановка-бд-политики-при-доступном-https)

Run the application and consumer tests with the cached Go Docker image. The live runner exercises the actual v2 producer, pinned feed and separately configured floor in owned Docker PostgreSQL, kind and OpenBao. It qualifies COMMIT and re-read on running primary/floor tmpfs volumes.

~~~sh
python3 -I -B conformance/deliveryjob/check.py --output tmp/delivery-job-live-new \
  --scratch tmp --kind <cached-kind> --kubectl <cached-kubectl> \
  --cilium-manifest <cached-manifest> --oci-directory <cached-oci> \
  --kind-subnet <owned-subnet>
~~~
