# Scoped v2 delivery jobs

Install floor migration [003](../../sql/checkpointfloor/003_v2_delivery_jobs.sql)
after [002](../../sql/checkpointfloor/002_incarnation_cutover.sql) in the
independent floor database. For each consumer purpose, the floor owner opts
in the exact current incarnation, checkpoint and enrollment. Use its existing
floor writer LOGIN and original consumer snapshot ID.

~~~sql
INSERT INTO floor_core.delivery_streams
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose,
     snapshot_id, worker_login, worker_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose',
       :'snapshot_id', rolname, oid
FROM pg_roles WHERE rolname = 'consumer_login';
GRANT aprime_floor_delivery_worker TO consumer_login;
~~~

The floor owner queues a specific signed deny publication with its original
scope and exclusive event window. The descriptor can come from the selected
publication receipt and its public signed state. The consumer checks the
actual signature, root enrollment and exact pin before advancing the floor.

~~~sql
INSERT INTO floor_core.delivery_jobs
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose,
     revision, epoch, deny_status, envelope_digest, issued_at, not_after)
VALUES (:'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose',
        :revision, :epoch, :'status', :'envelope_digest', :'issued_at', :'not_after');
~~~

Use the existing bounded v2 follower config with the enrolled floor writer's
mTLS connection. The command selects the configured stream for the purpose.

~~~sh
aprime-pod-trust-state-delivery-job status CONFIG outcome_attestation
aprime-pod-trust-state-delivery-job status CONFIG outcome_attestation 4
aprime-pod-trust-state-delivery-job run CONFIG outcome_attestation 4
~~~

Status uses only the scoped job connection. Run confirms the one durable claim,
then opens pinned HTTPS transfer. The follower retries acquisition within the
original signed window. A complete response reaches one adoption attempt. A
different digest, authenticated revision or time window refuses before floor
CAS. A known or superseded revision cannot be adopted again through this job.

Completion records a confirmed floor sequence and digest for the exact signed
envelope, after independent floor COMMIT and local checkpoint persistence.
It is an administrative result. CI trust comes from the separate current
outcome verifier. Delivery enrollment is specific to the floor incarnation.

After a lost claim reply, inspection can show a permanent claim. An expired
claim projects attention with its original claim time. After an uncertain
floor CAS, the worker stops and records attention when it can confirm that
report. The operator can separately run the existing read-only recovery
command to reconcile a lagging checkpoint. After a lost report reply, status
can show the committed completion. A repeated run of a claimed job refuses.
The [automatic delivery setup](../../handoff/APRIME-V2-DELIVERY-DISPATCH.md)
adds a scoped relay and `run-next` for confirmed future publications.

## Checks

Run the application and consumer tests with the cached Go Docker image. The
live runner exercises the actual v2 producer, pinned feed and separately
configured floor in owned Docker PostgreSQL, kind and OpenBao. It qualifies
COMMIT and re-read on running primary/floor tmpfs volumes.

~~~sh
python3 -I -B conformance/deliveryjob/check.py --output tmp/delivery-job-live-new \
  --scratch tmp --kind <cached-kind> --kubectl <cached-kubectl> \
  --cilium-manifest <cached-manifest> --oci-directory <cached-oci> \
  --kind-subnet <owned-subnet>
~~~
