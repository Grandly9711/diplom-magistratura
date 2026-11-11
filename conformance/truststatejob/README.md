# V2 trust-state publication jobs

Install [`030`](../../sql/operationstore/030_pod_trust_state_jobs.sql) after `029`
on the owned OperationStore. In an owner transaction, register each existing
v2 stream that should create jobs and grant the job capability to its existing
enrolled publisher LOGIN.

```sql
INSERT INTO pipeline_admission.pod_trust_state_job_streams(snapshot_id)
VALUES (:snapshot_id);
GRANT pipeline_pod_trust_state_job_worker TO scoped_publisher_login;
```

The outbox INSERT creates the job in the same SecurityOperator transaction.
Enrollment applies to subsequent events. The revision, source LOGIN/OID and
exclusive 30-second event window come from the original immutable outbox row.
The job API checks the actual LOGIN, OID, stream enrollment and both memberships
at READ COMMITTED. Its projection omits the claim token.

Use the existing `aprime-pod-trust-state-publish-until/v2` configuration.
`status` reads the latest or selected job with only the scoped database client.
`run` needs the existing publisher root, delegation and output directory.

```sh
aprime-pod-trust-state-job status /path/to/publisher.json
aprime-pod-trust-state-job status /path/to/publisher.json 4
aprime-pod-trust-state-job run /path/to/publisher.json 4
```

One confirmed claim starts the bounded publisher for that exact event. The
worker confirms a single report after verified file installation. `completed`
correlates the report with the accepted envelope digest. A consumer separately
fetches and verifies the root-signed envelope using its own trust and floor.

After an uncertain reply, inspect the selected revision. `claimed` records a
permanent claim with no confirmed report. Once the event expires that job
projects `attention_required`, with no report timestamp. An explicit failure
report also projects `attention_required` and carries its report timestamp.
An unclaimed event can become `superseded` or `expired`. A historical
`completed` report stays visible after expiry. Every new attempt to claim an
already claimed revision fails, including after a worker exits. Operators
retain responsibility for selecting and launching each revision.

## Author checks

Run the Go application and publisher checks in the cached Debian Go container.
The live runner composes the owned v2 source fixture with the job CLI, pinned
PostgreSQL mTLS, and a separately configured HTTPS consumer. Use the prepared
cached images, tools and an unused stand subnet.

```sh
python3 -I -B conformance/truststatejob/check.py \
  --output /tmp/new-job-run \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci --kind-subnet 172.30.227.0/24
```

The runner requires successful cleanup and stable source inputs. Its disposable
PostgreSQL tmpfs profile exercises real COMMIT/re-read, including loss of the
backend reply. Physical storage crash durability belongs to a separate profile.
