# From release authorization to admission and Guard

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The authorizer verifies the signed release and stores its context. Intake matches it against its own request. Guard rechecks the plan and attempt before issuing a permit.

Authorize first authenticates signed bytes and retained context. Admit accepts the enrolled intent. Allow checks the attempt and current policy before the Guard grant. Retain target, intent and attempt identifiers across all three stages. Correlate OCI publisher verification with a separate Kubernetes admission event for the exact digest.

**How to interpret the result**

Authorization covers this release. OCI publisher provenance requires a registered publisher and a separate admission decision.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [service.go · New](../../internal/aprime/application/releaseadmission/service.go#L161)

Check or fixture · [check.py · main](check.py#L371)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/releaseadmission/check.py --help
```

<a id="record"></a>

<a id="release-authorization--admission--guard"></a>

## Release authorization, admission and Guard

The `internal/aprime/application/releaseadmission` application script and the driven adapter `internal/aprime/adapters/releasestore` are implemented on top of the new SQL profile `014_release_context.sql`. It is an integration with the existing disposable admission kernel `001–013`, non-production upgrade, Controller or SecureWorkload CRD. The old SQL files and historical evidence do not change.

<a id="три-действия"></a>

### Three actions

| Go API / Separate LOGIN | Action and the SQL gateway |
|---|---|
| `Service.Authorize` / Authorizer | Checks frozen DSSE bytes and independent Context `record_contextual_release` retains atomically complete document, expected, policy provenance and exact envelope/payload |
| `Service.Admit` / intake | Verifies the saved Context with the independently retained original, re-verifies the signature of the /current policy; `admit_released_intent` accepts **preserved** document, without replacement-document option |
| `Service.Allow` / Guard | Verifies Attempt with the full accepted context, re-verifies the signature of /current policy; `record_released_guard` replays Plan /session/observation/binding gates and records Allow |

`Store.Transact` performs each call once in READ COMMITTED on a separate mTLS connection. Verifier receives DB Clock and re-reads `clock_timestamp` after crypto. SQL retests store/domain/scope, release pin, signer material/status/validity, epoch and signed expiry, including stable-ID replay. Changing the pin between crypto and writing rolls back the entire transaction. Losing the COMMIT response returns error and zero Receipt, with no automatic resend. Caller must verify the status by stable IDs before explicit repetition.

`Context` contains all of the original admission Intent, including exact template bytes, principal, request, stream/revision, target, digest and Guard policy, as well as all of the `releaseauth.Expected` fields. This **independent** is the result of authenticated intake: it cannot be reconstructed from the just read DB record or Statement. `SpecDigest` and the corresponding version must already be computed/verified by upstream codec; there is no SecureWorkload canonicalization algorithm. Guard receives the original Context again and does not accept DB snapshot as a wait.

`Policies.Current` is an external, authenticated and up-to-date policy source. It's called up at every action. DB returns mirror only, without key bytes. Go compares it to an external pin and checks the signature of an external Ed25519 key. The new adapter does not download the signed trust bundle and does not provide online revocation on its own. Authenticity/currentness is the responsibility of the composition provider. The comparison of store UUID does not prove the integrity or absence of simultaneously working restored copies.

<a id="sql-и-полномочия"></a>

### SQL and permissions

`release_domains` registers operator-only store/domain/spec policy on scope. `release_contexts` — append-only provenance Authorizer. Registration is not automatically created from CR, envelope or empty database. `014` requires no admitted intentions; existing strings do not receive a new qualification retroactively.

Older raw Authorizer/intake implementations have been moved to owner-only helpers. The ACL cleanup also shoots direct LOGIN and DEFAULT PRIVILEGES. The old `record_admitted_guard` leaves only typed Deny/NoOp: the expiration of authorization should not prevent you from honestly maintaining the refusal. Allow wants a new gateway. Check the full accepted context and current pin is repeated on SQL reserve/marker. Reading the Guard projection checks the structure without pre-capturing the trust/key locks; the final Allow retains the previous binding → trust/key order.

SQL **not** checks for Ed25519. The stolen Authorizer DB credential can still record a false assertion. Go intake/Guard reject it after its bytes check. The ability to call a new SQL gateway does not directly replace Go verification or the future Executor PEP. The stored Allow/Receipt is not AuthorizedCommand and does not prove the result of Kubernetes mutation.

Retained-object adoption (`expectedDeploymentUID`) is rejected by this profile prior to the transaction: without a separate binding protocol, it does not turn into Create. ArtifactAuthorization/provenance, full CR codec, signed policy loader, Executor PEP/dispatch, FW-03/FW-04 matching/selection remain a separate work. The existing global SQL trust/worker fence is not scoped lease.

<a id="воспроизведение"></a>

### Reproduction

You need Python 3, Docker, cached regular Debian `golang:latest` and `postgres:latest` and already prepared module cache `/tmp/aprime-pg-modcache` with pinned root dependencies. Pull, module fetch, Alpine, existing database or cluster are not used.

```bash
python3 -I -B conformance/releaseadmission/check.py \
  --process-image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.222.0/24 --output /tmp/release-admission-new-run
python3 -I -B conformance/releaseadmission/mutate.py \
  --image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.223.0/24 --output /tmp/release-admission-new-mutants
```

Output should be missing. Subnet is an operator-selected free private Docker /24; in a conflict, the runner refuses, without fallingback on host networking. Images are allowed in local image IDs prior to use. Runner creates an internal Docker network and a proprietary PostgreSQL. Go executable runs each role in a separate non-root/read-only container, with a separate mTLS mount; release signing key remains in another OpenSSL mount without a network.

`fixture/main.go` is a test composition executable with generated config, not production parser. The signatures are real: Python independently forms DSSE PAE, OpenSSL signs, Go verifies. Intake/spec/Plan/session/observation inputs are synthetic. Kubernetes does not start and deployment success is not approved. The package saves public requests/key and magazines. private keys, client TLS credentials and binary are removed along with disposable directory/containers.

18 live scenarios cover three actions, replay, context substitution, fake DB assertions, purpose/scope ACLs, expiry with Deny/NoOp, key material with marker, change of actual admitted template, three deterministic verify→commit races and rollback when context journal fails. Barrier in fixture stops **post-crypto**, then the operator changes the DB pin. Mutation runner requires 7 Go and 2 SQL mutations; compilation or installation error is not considered detection. A general historical audit by this runner is not run.

<a id="первая-приёмка-secureworkload"></a>

### Initial SecureWorkload acceptance

From the root of the project, launch a local Kubernetes API and then a separate PostgreSQL 18.6. The first command leads the way `Reports`. In the `gate` variable, specify its subdirectory `gate`. The second command writes the results in stdout in JSONL format and returns the non-zero code when it diverges from the expectation.

```sh
sh conformance/gitopshealth/run-docker.sh
python3 -I -B conformance/releaseadmission/check-workload-intake.py --observations "$gate/intake-observations"
```

In the envtest, a reader with GET right to `test-ns/release` saves three answers. The first and second have one UID and the 1 and 2 generations. The recreated CR has the original specification and the new UID. For each release, test environment signs DSSE with the Ed25519 key. The publisher of the issue receives the expected fields from the test task. Acceptance receives the specification from the saved API response. Both parties compute SHA-256 of the compact JSON with sorted keys in the `fixture/secureworkload-spec/v1` training profile. The identity of the cluster is set in the experience settings.

| Scenario | Where to watch | Criterion |
|---|---|---|
| Two simultaneous submissions of one issue | Two processes Go and PostgreSQL | Both returned the same ID. One Intent, One CR Record and One Acceptance Event Prior to the planning of 0 operations. |
| One UID, two permitted generations | Separate LOGIN Scheduler and Acceptance Reading | Two different Operation ID s. For each read the original UID, generation, query, principal and SHA-256 release envelopes. |
| Recreated CR or modified generation with old release | Go, repeat SQL under the same LOGIN, database counters | Failure `23514`. The first binding and operation are maintained. |
| Repeat the generation or ID of a domain request when new acceptance | PostgreSQL | `23505`, the number of intentions and records of CR is retained. In a generational conflict, the previous operation remains `active`. |
| Attempt to link one UID to another stream or add it to a previously accepted intention | PostgreSQL | `23514`. In a competitive case, the database fixes the expectation of blocking the usual reception. After her COMMIT, the CR record does not appear. |
| authority boundary | Separate PostgreSQL compounds | The other area gets `23514` when reading the operation, the publisher receives `42501` status. Dedicated acceptance receives `42501` for the normal acceptance function. |

`Service.AdmitWorkload` re-verifies the signature and current policy. The 036 migration retains the origin of CR in the acceptance transaction and distinguishes between the principal release, LOGIN and OID acceptance. `read_secureworkload_operation` returns the result after fixing the plan. His `ReleaseEnvelopeDigest` refers to the release permit. The Pod result requires a signed result, a self-attempt of the operation, and a receipt reception. [Migration 036](../../sql/operationstore/036_secureworkload_intake.sql) · [Contract CR](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md)
<a id="попытка-принятой-операции"></a>

### Attempt for an accepted operation

From the root of the project, specify in `gate` the directory of the full launch of `sh conformance/gitopshealth/run-docker.sh`. The `intake-observations/first.json` and `next.json` files contain answers called GET for two generations of the same CR. The output catalogue should be new. Staff acceptance checks a new signed release for each generation.

```sh
python3 -I -B conformance/releaseadmission/check-workload-attempt.py --observations "$gate/intake-observations" --output "$gate/attempts"
```

| Verification | Source | Observation |
|---|---|---|
| Plan, effect and attempt for each generation | Responses to scheduling functions and worker, separate LOGIN acceptance | 037 exports match the stored transaction, plan, effect and attempt identifiers. The two generations have different operations and attempts. |
| Repeat the same worker command | One Attempt ID and one session before and after the second generation | First, the same ID was returned. After the generation change, the operation received `superseded`, a relapse with `23514`. The original attempt saved `proposed` and `not_committed`, the historical link reads. |
| Absence of issued receipt | Separate LOGIN signer reading and database line counting | Reading 028 brought back `23514`, receipt, to try 0. Cross-reading 037 on revisions returned `23514`, publisher status received `42501`. |
| Signed report of another operation | Staff Verifier and Archival receipt A for the same display purpose | Archival control has passed a historical check. A new attempt with this receipt and a new attempt without the receipt file returned the 1 code and an empty stdout. |

test environment retains the export of databases and signed release bytes in the subdirectories `first` and `next`. The positive control archive uses the saved work, SQL and a previously issued signature. The archive precedes the first reception of CR, so UID and the generation for display in this control are derived from local experience. New attempts in the database have reached the offer of worker. [037 circuit](../../sql/operationstore/037_secureworkload_attempt.sql) · [Conditions of registration](../podoutcomeverify/README.en.md#регистрация-по-попытке-operationstore)

<a id="удаление-cr-при-открытом-допуске"></a>

### Deleting the custom resource while admission is open

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --output "$PWD/tmp/retain-check"
```

The team requires Docker and a new results catalog. Names, UID, API versions, transaction identifiers and attempts are reassigned. The positive control publisher uses a signed archival certificate. For the worker experience, test environment signs a separate release for the same CR specification and takes it to PostgreSQL with 001-037 migrations. Once the dependencies are prepared, the isolation of the networks of the two executing test environment is checked.

| Moment. | Source of surveillance | Verified result |
|---|---|---|
| Up to DELETE | GET administrator and SQL | The UID and first-generation CR have already been issued with a plan, effect and worker session. Operation `active`, 0 attempts, and 0 closures. |
| Received `deletionTimestamp` | Second GET of the same CR and SQL with finalizer held | The specification and previously published status are retained. Operation is still `active`. The first `propose_admitted_attempt` command tries and returns the same ID. |
| Clear clearance is closed. | Separate role connections | For `fixture_status` and `fixture_intake`, cancellation is rejected with `42501`. `fixture_legacy`’s revocable role translates the operation into `cancelled`. A repeat of the old sentence and a request with a new ID and a separate valid session give `23514 operation is not active deploy`. |
| Coordinator classifies attempt | SQL based on DispatchGate installed | Before and after closing, `23514 proposed cancellation requires qualified gate ledger mapping` was returned. In the table one attempt `proposed`, sending status `not_committed`, marker time NULL, effect `not_checked`, completion records 0. The historic export of 037 reads. |
| Completion of experience | Independent GET administrators | Prior to removal, finalizer CR matches snapshot when removed. Then GET gives 404. The newly created object with the same name and specification has a different UID and an empty status. |

In `store.jsonl`, the database answers are recorded, in `api/store-publication/capture/` there are snapshot and the audit of the publisher's requests, in `api/health.jsonl` - the output of CLI Argo CD checks. The command returns the non-zero code when it diverges from the table. Successful completion reproduces, among other things, the gap discovered. The automatic closing of the tolerance at DELETE remains an open part of Retain. To conclude the fate of the already sent change will require observation of the target Deployment and qualified comparison with the DispatchGate journal. [Life cycle and Retain](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.en.md) · [Classification preconditions](../../sql/operationstore/012_attempt_sessions.sql)

<a id="закрытие-допуска-до-и-после-маркера"></a>

### Closing admission before and after the dispatch marker

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage reserved --output "$PWD/tmp/retain-reserved"
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage marked --output "$PWD/tmp/retain-marked"
```

In each run, the test environment administrator pre-registers its area in the 037 circuit and associated DispatchGate. Public fingerprint endpoint, API keys and test session certificates are taken from this envtest instance. The session key remains inside the API container. The identity of the cluster is specified by the operator fixture. The publisher of the historic receipt and the new attempt have different grounds for verification.

The client with GET right to `test-ns/application` checks for Deployment. After the 404 response, test environment transmits the observation to SQL. Guard re-verifies the issue's signature via mTLS. worker calls the standard `reserve_admitted_dispatch`. test environment verifies the result against the export of 037 by operation, plan and attempt, then verifies the purpose, effect, Guard decision, session and fingerprint. For `marked`, a separate LOGIN performer captures the `commit_admitted_dispatch` transaction and reads the token state. In both cases, Kubernetes retains CR after DELETE. Closing the admission initiates a separate acceptance role.

| When DELETE came | Until the apparent closure | Request awaiting closure fix | What's left of BD? |
|---|---|---|---|
| After the reserve. | Two tables contain one ID command. Repeat the reserve returns the same team. Use Events and 0 Tokens. | The perpetrator tried to fix the marker. After waiting, I received `23514 operation is not active deploy`. | Operation `cancelled`, attempt `reserved / not_committed`. 1 units are reserved in each of the two budgets, and 0 is written off. The coordinator requires a qualified link to Gate journal to complete the attempt. |
| After the marker. | Both journals have the same ID marker, `unused` event and one hold. The performer is still reading the agreed data of this attempt. | Reading the performer after waiting received `23514 dispatch sent plan or Operation context rejected`. Repeated marker confirmation is also rejected. | Closing `cancelled` saved, operation `indeterminate`, attempt `executing / may_have_been_sent`. Both budgets were accounted for by the 1 unit. The marker, `unused` and retention remained. |

In `store.jsonl`, the `executor_waited_for_closure` string links two PID roles and waiting event over `pg_blocking_pids`. test environment only allows COMMIT to be cancelled after observing this lock. `api/store-publication/capture/deployments.audit.jsonl` saves all completed requests to Deployments and their subresources in the namespace test. A separate GET by another name gave 403. Three GET target names gave 404 to DELETE, during deletion and before the removal of the test finalizer. For each response, the API event time is checked to be within the client query range.

Removing CR leaves a window until the tolerance is explicitly closed. In these two experiments, the performer had only SQL challenges. Shipping via Kubernetes is the experience below. Separate observation is required to classify the effect in OperationStore. [Model Retain](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.en.md) · [Communication migration with DispatchGate](../../sql/operationstore/015_executor_dispatch.sql) · [Measurements and boundaries of experience](../../docs/secureworkload-dispatch-2026-11-26.json)

<a id="удаление-после-выдачи-разрешения-в-postgresql"></a>

#### Deletion after PostgreSQL grants authorization

The `authorized` profile simulates the stop between the confirmed COMMIT issue and the first Deployment change request. The launch creates a private Kubernetes API with etcd and a separate PostgreSQL with migrations over 037 inclusive. For a new experience, enter the free catalog name.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage authorized --output "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/check-authorized-use.py "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/test-authorized-use.py "$PWD/tmp/retain-authorized"
```

| Moment. | Where it's been observed | Criterion |
|---|---|---|
| Before and after extradition. | PostgreSQL and separate processes with Go adapter `executorstore.Store.Recheck` | `fixture_executor` over mTLS receives receipt `consume_dispatch_use`. The other session reads `unused` events, `use_authorized` with sequential versions. Go sees the same ID call, command, try and guard. Repeated issuance is rejected from `PGA01`. |
| CR has a new `deletionTimestamp`. | GET Kubernetes, PostgreSQL, Go | Under the finalizer test, the original UID is stored. There's no closure at DB yet. SQL and Go read the original `invocationID`. |
| Clear closure | `pg_blocking_pids`, SQL and Go | The `fixture_legacy` transaction holds the lock. After her COMMIT, the waiting read gets `23514`. The new Go process connects to the database and is rejected in step `Recheck`. receipt, both log entries and budget write-offs are retained. |
| Deployment requests throughout the experience | kube-apiserver Audit and Personal Reader measurements | GET of the other name gives 403, three GET of the target name give 404. Change requests in this namespace – 0. The state of the effect in DB is `not_checked`. |

To obtain receipt, test environment calls a public SQL function under the registered role. The standard Go adapter is involved in subsequent readings. The containers are separated during the measurement. `TestOneExactCreateAndNoReplay`’s separate component control uses Go, a memory log, and a local mTLS server. [Primary results](../../docs/secureworkload-authorized-2026-11-26.json)

<a id="отмена-после-установки-tls-исполнителем"></a>

#### Cancellation after the executor establishes TLS

The team below creates private PostgreSQL, kube-apiserver and etcd in the same network space Docker with `--network none`. A separate container is assembled by a test client. For a local cache, you can set paths within the project. `APRIME_GITOPS_APISERVER_FILE` and `APRIME_GITOPS_KUBECTL_FILE` host kube-apiserver and kubectl 1.37.3 for Linux/amd64, `APRIME_GITOPS_ETCD_ARCHIVE` is the official etcd 3.7.4 archive. For the Kubernetes client and server binaries cache, `APRIME_GITOPS_ENVTEST_ARCHIVE` is supported in one archive. Known 1.37.0 files are updated in an assembly container. The container verifies the SHA-256 for each shipment. [Tool versions](../gitopshealth/prepare-tool.sh) private key and executable files remain inside the containers.

```sh
python3 -I -B conformance/releaseadmission/check-inflight.py --output "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/check-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/test-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
```

In two consecutive operations of the same intention, the reader receives template bytes from CR. test environment verifies them against a separately signed permit. The performer calls `Service.Execute` and records the use of permission in PostgreSQL. In the test assembly, the observer pauses after TLS, immediately before the regular reading of the tolerance in transport. In `cancel`, a separate connection confirms the COMMIT cancellation before the pause is lifted. In `deliver`, admission remains open. Both operations refer to one API with a single customer certificate.

| Scenario | Client and DB | API audit and independent GET audit |
|---|---|---|
| `cancel` | The performer confirmed the use, with his own server session receiving `23514` at the last reading. | Between GET 404 and GET 404, a 0 POST has been registered. |
| `deliver` and repeat | The last reading brought back the same `invocationID`. The performer received a 201. Reuse denied. | One POST from the artist certificate, then GET 200 with the same UID and specification. |

`postgres-before.log` and `postgres-after.log` contain strings of the same PID. `dispatch.json` associates it with the mTLS role of PostgreSQL, ID operation, attempt and closing moments. `prewrite-read.json` saves the result of reading in Go. `deployments.audit.jsonl` covers completed namespace Deployments requests. API version of 1.37 adds default values to `requestObject`. Offline verification checks all fields of this view and the specification of an individual GET. The SQL time in the journal is accurate to milliseconds.

The cancellation was performed by `fixture_legacy` after the observation of `deletionTimestamp`. The controller's response to DELETE is checked below. After the last reading, the cancellation remains a separate border. [Results and boundaries of experience](../../docs/secureworkload-inflight-2026-11-26.json)

<a id="реакция-контроллера-на-удаление-cr"></a>

#### Controller response to custom resource deletion

test environment runs `secureworkload.Register` through a controller-runtime manager. In a separate process, the manager receives a certificate for GET, LIST/WATCH with `metadata.name=release` filter and status updates. Its display source receives snapshot from an operation already approved in PostgreSQL. The appearance of `Accepted` status with its identifier is positive control.

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --output "$PWD/tmp/watched-retain"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/watched-retain" --observations-only
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/watched-retain"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/watched-retain"
```

The role of test environment removes CR with preconditions on UID and resourceVersion. The finalizer test holds CR. After API has audited the controller with `deletionTimestamp`, an independent PostgreSQL client will read the same operation for at least two seconds. The first process is then completed. The second launches with an empty cache and the same customer certificate. After its GET, a second window of the same duration begins. The projection update period for both managers is one hour.

If after both windows the clearance is open, a separate mTLS session calls the normal cancellation function as `fixture_legacy`. This is a positive control DB surveillance. Its time, PID and SQL are stored separately. `controller.audit.jsonl` contains Kubernetes events API, `store-samples.jsonl` contains the results of queries to the primary database. For each manager, its PID, the number of calls to the source of status and the GET revision of the same removable revision are saved.

The command with `--observations-only` returns 0 with consistent primary data and controls. A team without a flag additionally requires the clearance to be closed when the first manager is working in the measured window. The 1 code indicates that this criterion has not been met. The 2 code means that the primary output data is not enough. Two seconds are selected for local experience. The industrial standard of reaction time is determined separately.

API 1.37.0 in the experiment generation at reception was 1, after DELETE with stored finalizer - 2. Specification and UID matched. Verification compares the previous generation and resourceVersion with the acceptance record and preconditions of DELETE, and the version of the object to be removed with the response of API itself and the subsequent GET of both processes. [Surveillance windows and the result of readiness check](../../docs/secureworkload-watched-retain-2026-11-26.json)

<a id="автоматическое-закрытие-допуска-retain"></a>

#### Automatic closure of Retain admission

The `aprime-secureworkload-retain watch PROFILE.json` command runs a separate process for one previously adopted SecureWorkload. The operator pre-registers LOGIN and its OID in the `pipeline_admission.secureworkload_retain_principals` table, specifies the sealed plan identifier and the API group. The process profile specifies the UUID storage and plan, cluster, namespace, name, UID, and first generation of receipt acceptance. For Kubernetes and PostgreSQL, different client certificates and independently specified addresses are used, the names TLS, CA and SPKI. The profile diagram and its filling for test environment are given in the command code and function `enroll_retainer`. [Command](../../cmd/aprime-secureworkload-retain/main.go) · [Configuration test environment](check-watched-retain.py)

In Kubernetes, a `get/list/watch` account with `resourceNames` is enough for one CR. The event initiates a fresh named reading. To access SQL, a stored UID is required, a generation not lower than the accepted one and present `deletionTimestamp`. The 038 migration correlates the authority of the current LOGIN, the binding of the initial acceptance and the current flow revision. It stores the first receipt in a closing transaction. PostgreSQL trusts the registered reader’s message about the content of GET. In the experiment, a separate API audit allows you to verify this message. [Migration](../../sql/operationstore/038_secureworkload_retain.sql)

Two independent experiments from the root of the project require Docker and Python. Each exit path must be new.

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --with-retainer --output "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain.py --output "$PWD/tmp/retain-status-only"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py --observations-only "$PWD/tmp/retain-status-only"
```

In the mode with the handler, the owner and closing time in the database, generation and `resourceVersion` in the first receipt, stdout of both processes and GET of each of them are checked. After the restart and four parallel replays, one receipt is saved. In the mode with a single status publisher, after manual cancellation, a separate SQL-control `closed_elsewhere` is performed. The results are in `operator-replay/result.json`. Strictly checking this profile returns 1 at open tolerance in the first window. 2 is an incomplete or contradictory record of experience.

The test uses finalizer test environment, which holds the CR to read. For an object that has disappeared before GET, the handler misses 404. The choice of the owner and the time of withdrawal of the finalizer product remains a separate task. This is where the OperationStore security clearance is tracked. The Attempt test is located in `proposed/not_committed`. The artist experience between TLS and POST is described separately. [Verification of the perpetrator](check-inflight.py)

<a id="финализатор-retain-v2"></a>

### Retain v2 finalizer

test environment runs `aprime-secureworkload-retain watch PROFILE.json`, PostgreSQL, etcd and kube-apiserver on a loopback in a disposable Docker container with a `none` network. The assembly container may refer to the register of modules. To reuse the envtest archive, set `APRIME_GITOPS_ENVTEST_ARCHIVE` to an equal path within the project. The driver will check the SHA-256 archive. For each experience, a new subdirectory is needed.

```sh
mkdir -p tmp
run=$(mktemp -d "$PWD/tmp/lifecycle-XXXXXX")
for scenario in baseline sole restart missing recreated marked bound; do
    python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case "$scenario" --output "$run/$scenario" || exit 1
done
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$run/restart"
python3 -I -B conformance/releaseadmission/test-lifecycle-evidence.py "$run"/*/
```

Reconciliation reads local journals API, snapshot primary database, receipt processes and accepted release. The 0 code indicates that the recordings are consistent with the script. The `--require-finalizer` option returns 1 for the measured v1 space. Missing or conflicting entries give the code 2. In the `baseline` scenario, the driver selects the saved profile of v1. For published comparison, the v1 binary is also assembled from the previous source tree.

For v2, register a specific UID before the first CR reception. Once the plan is released, attach LOGIN to that plan. In the profile, specify `Version=aprime-secureworkload-retain/v2`, individual API and database identities, CA pins/certificate/server keys, and numerical addresses. The Kubernetes Role allows `get/list/watch/patch` for a single name. An example policy with `failurePolicy: Fail` is tied to the `aprime.example.test` group, the `test-ns/release` object, and the authenticated user name `aprime-lifecycle`. For another environment, the operator sets the value. In two dry-run PATCH requests, API verifies the protection of spec and the change of the service key by another user. [Politics](../../k8s/argocd/lifecycle-finalizer/policy.yaml) · [Registration scheme](../../sql/operationstore/README.en.md#039-финализатор-для-зарегистрированного-uid)

In `restart`, test environment interrupts three real-world processes and temporarily revokes the PATCH right. The `marked` uses the signed profile of `aprime/deployment-template-bytes/v1` and the exact bytes of `testdata/dispatch-create.json` read from API. Control of the same data with a true hashes in a foreign field ends with `hold/blocked` and rolls back before the process starts. The work path receives a signed Guard permission, before installing the key, SQLSTATE 23514 receives, after its installation, the marker is recorded. In `bound`, a previous revision of the same stream leaves a valid reference to the same resource. The historical observation and record of signature verification for this binding is given by the fixture database. Integrity restrictions are included. The safety of the existing link is checked when a new plan is closed. To evaluate the cryptography of Witness, the execution of Deployment and the exit from the uncertain state, you need your own experiences. [Observations](../../docs/security-local.en.md#финализатор-secureworkload)


<a id="проверки-восстановления-retain"></a>

#### Retain recovery checks

The `check-lifecycle-finalizer.py --help` command lists the available scenarios. The `replicas-pin` case checks that a delayed observation leaves the plan pinned. In `replicas-release`, the fixture temporarily denies PATCH and checks that the plan stays in `releasing` until the finalizer is removed and a new GET confirms it. The evidence ties the `retry` versions to both identities, the Kubernetes audit, and one closure receipt. Both scenarios use the current Retain v2 build and migration 040.

In the standard `pair` and `failover` scenarios, the `phase_evidence.pinned` field associates two completed GET names with the PostgreSQL `both_ready` sample. At this point, the operation is still `active`, the original version, the object has both finalizer. The `phase_evidence.released` field links the `recovered` sample to GET after closing, including from a restarted replica. Each GET has a `auditID` for `audit.jsonl`. The `closure_rows` and `retain_receipts` counters are taken from the history of the database. The availability of the application in these experiments was not measured.

Linux will require Docker, Python 3.11 or later, and OpenSSL 3 for offline verification of two signatures. Launch from the root of the project. Each script directory contains the result, snapshot primary database and Kubernetes audit. Create a new directory to re-start.

```bash
out=$(mktemp -d "$PWD/tmp/retain-check.XXXXXXXX")
(
  set -e
  for scenario in pair failover retired witness-present witness-absent; do
    python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case "$scenario" --output "$out/$scenario"
  done
  python3 -I -B conformance/releaseadmission/test-lifecycle-evidence.py "$out"/{pair,failover,retired,witness-present,witness-absent}
)
```

In `pair`, two `watch` team processes operate with different Kubernetes client certificates and one registered database login. In `failover`, one process is permanently stopped before a deletion request is made. In both cases, the first replica is re-run. The number of closing records and receipt for the plan is in `closure-history.json`, the operation version is in `primary.jsonl`, the finalizer list after the restart is in `final.json`. The audit program links these events to one UID and takes into account the certificate of each participant in the audit.

In `retired`, the initial binding of another operation is given by fixture. It is completed by the role of the table owner in a disposable database. In `owner-change.json`, the role, identifier and version of the modified binding are recorded. This test tests Retain's response to a confirmed change in the database.

In `witness-present` and `witness-absent`, the performer once sends a request to create a Deployment with zero replicas. After the security clearance is closed, an independent Witness reads the named object and signs the response. The verification process receives its database certificate and a public trusted key. In `current-observation.json`, the exact bytes of the response and the signed observation are stored, in `observation-match.json` - the assessment of the current state. Offline verification checks operator and Witness signatures, time, plan and request identifiers, API response and receipt executioner. Copies of logs with omitted or altered evidence must be refused.

One saved experience can be verified locally without Kubernetes or PostgreSQL.

```bash
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$out/pair"
```

[Measurements and boundaries of conclusions](../../docs/security-local.en.md#две-реплики-retain)

<a id="запросы-приложения-во-время-восстановления"></a>

#### Application requests during recovery

In `pair` and `failover`, the `--application-control` option runs one HTTP service on a loopback inside a disposable test environment. For each of the three windows, the client pre-plans three GET s for one URL. You need the expected HTTP status, SHA-256 response body and completion within a given time. The application client and HTTP service maintain separate journals.

| Window. | Starting inclusive | The end is exceptional. |
|---|---|---|
| `before` | For `side_window_ms` before receiving DELETE on registered UID | Getting DELETE in a API audit |
| `during` | Receiving DELETE | The observer read the first full line of `released` of the returned line for this plan and operation. |
| `after` | Receiving this line | Through `side_window_ms` after her. |

The measurement takes into account the request, whose beginning and end are placed in one planned window, taking into account the specified clock error. In `healthy` mode, nine suitable responses are expected. In `one-503`, `one-wrong-body` and `one-timeout` modes, the second `during` window request receives HTTP 503, HTTP 200 with another body, or the client timeout, respectively. With timeout, the server handler separately records the receipt of GET and the cancellation of the request. The next request goes to the same address.

```sh
out=$(mktemp -d "$PWD/tmp/retain-http.XXXXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case pair --application-control healthy --output "$out/run"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/run"
python3 -I -B conformance/releaseadmission/test-application-availability.py
```

The success of test environment means it has seen the expected control behavior. The offline team separately evaluates the result for the client.

| Code. | The meaning of the offline team result |
|---|---|
| 0 | All planned requests are confirmed and meet the conditions. |
| 1 | It's full. There are measured failures. The reasons and the received statuses are indicated on the windows. |
| 2 | For incomplete coverage, the proportion in the corresponding window is equal to `null`. The number of missed requests and entries with an undefined window is given. An archive without an applied measurement receives `not_measured`. In a conflicting entry, the cause is output in stderr. |

For an experience on a deployed application, save the following data in one directory. The offline team reads the files locally and correlates each GET’s URL with a measurement plan.

| Entrance | Source and mandatory fields |
|---|---|
| `retain-enrollment.json`, `work.json` | `registration` independent registration and `Operation` export with `StoreID`. The storage, plan and `Target` must match. |
| `audit.jsonl` | Audit Kubernetes. You need one completed record of a successful DELETE with the name and band from the registration, time stamps and `auditID`. UID confirms the returned removable object. `Status/Success` requires UID in the precondition of the request. |
| `processes.json`, `restart-stdout.json`, `restarted.jsonl` | The lifetime of an instance with `phase=restarted`, its PID, the reading time of the first line and SHA-256 of its exact bytes with a line translation. For a continuing instance, instead of the `stopped_at` release time, specify the time of its last confirmation in `last_seen_running_at`. For matching PID s in different Pod s, specify the `pod_uid` process and observation stdout. |
| `application-plan.json` | Prior to the first request, record `version=1`, unique `run_id`, `plan_id`, `uid`, time `planned_at`, one URL in `url`, expected 2xx in `expected_status`, `body_sha256`, positive `requests_per_window`, `side_window_ms` and `deadline_ms`. In `clock_uncertainty_ms`, specify the upper limit of the discrepancy between the client’s watches and both label sources. The `null` value leaves the connection of the queries to the windows uncertain. |
| `application-requests.jsonl` | For each attempt, the client saves `run_id`, `window`, `slot` from 1 inside the window, `method=GET`, actual `url`, `started_at` and `finished_at`. For HTTP, `status` and `body_sha256` are added. For an unanswered attempt, `error=timeout` or `error=transport_error` is indicated. |

Time is written in RFC 3339 with time zone, fingerprint body – in the form of `sha256:` and 64 lowercase hexadecimal digits. Training test environment further stores the processor log in `application-server.json`. It checks the identifiers of requests, path and observations of the server. The success rate refers to the claimed GET in each window. To assess continuous availability or behaviour under operational load, an appropriate traffic profile on the target test environment is required.

Four test runs are saved in a separate package. It contains the UTC client, service and tag sources. The SHA-256 archive is `011a823d8153be345bc811abcac29b301e48e92ace290e06359d83f52716beff`. Tests compare checksums and re-calculate the result for each run. [Archive of observations](testdata/retain-application-2026-12-04.zip) · [Table of results](../../docs/security-local.en.md#прикладные-get-во-время-восстановления-retain)

```sh
out=$(mktemp -d "$PWD/tmp/retain-http-replay.XXXXXXXX")
python3 -I -B -m zipfile -e conformance/releaseadmission/testdata/retain-application-2026-12-04.zip "$out"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/captures/pair-healthy"
```

<a id="соединения-retain-с-postgresql"></a>

#### Retain connections to PostgreSQL

In the `pair` and `failover` scenarios, PostgreSQL 18 retains the steps of customer certificate verification, authorization, backend readiness, and disconnection. The `postgres-sessions.log` log contains the initial events of two worker s between the server tags of the same plan. Both use the `fixture_retain` login. Events are grouped by session identifier PostgreSQL. Each replica has its own Kubernetes certificate, so its requests can be separately verified by API audit.

The change in the number of `pipeline_api.manage_secureworkload_finalizer` calls between two `pg_stat_user_functions` readings should coincide with the number of completed SQL Executes. snapshot in `postgres-function-calls.json` relates readings to the primary database, plan and time of experience. Parse and Bind are taken into account when verifying the integrity of the journal. Percentiles of Execute duration and connection preparation are calculated separately using the nearest rank method and are given in microseconds. Session frequency uses the window length between tags, including test environment expectations. [Journal of compounds PostgreSQL](https://www.postgresql.org/docs/18/runtime-config-logging.html#GUC-LOG-CONNECTIONS) · [Function call statistics](https://www.postgresql.org/docs/18/monitoring-stats.html#MONITORING-PG-STAT-USER-FUNCTIONS-VIEW)

```sh
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-sessions "$out/pair"
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip
python3 -I -B conformance/releaseadmission/test-retain-sessions.py
```

A `--require-sessions` check returns the 2 code if there are no measurements or discrepancies. The previous archives are still available for recalculation of the recovery time. [Results of the experiments](../../docs/security-local.en.md#соединения-retain-с-postgresql)

<a id="нагрузка-на-несколько-объектов-retain"></a>

#### Load on several Retain facilities

When recalculating the report, the decisions of each replica are checked in the order of writing in its stdout. The replica must confirm `pinned` for its plan before the release begins. Repeated `released` confirmations are permissible. A return to an earlier phase, incompatible action and phase or other solution after the first `released` gives the code 2.

In each experiment, one kube-apiserver with etcd and one PostgreSQL are operated. For each registered UID and plan, two replicas are launched. Each replica has its own API certificate. The pair uses a separate DB role tied to one plan. For the second name, test environment creates in its API a copy of the admission policy with the explicit object name and a separate ValidatingAdmissionPolicyBinding. Before loading, check the prohibition of changing finalizer by an outsider and the refusal to read the neighboring name for each replica.

On Linux with Docker from the root of the project, specify a new directory under `tmp/`. Both experiments use a single version of the source code. The `APRIME_GITOPS_ENVTEST_ARCHIVE` variable allows you to transfer an existing envtest archive within the project. The collector checks it SHA-256. Executable test environment files are transferred between containers.

```sh
out=$(mktemp -d "$PWD/tmp/retain-queue-XXXXXX")
python3 -I -B conformance/releaseadmission/check-retain-queue.py --objects 1 --output "$out/one"
python3 -I -B conformance/releaseadmission/check-retain-queue.py --objects 2 --output "$out/two"
python3 -I -B conformance/releaseadmission/retain_queue_evidence.py "$out/two/evidence.json"
python3 -I -B conformance/releaseadmission/test-retain-queue.py
```

Each object receives eight consecutive annotation changes and a DELETE request with the original UID and the current resourceVersion. The check maps the responses of API, the stdout of each replica, the histogram of its queue, the Execute PostgreSQL string and the finalizer function counter. Public `evidence.json` contains the initial measurements. `result.json` contains calculated averages. [Results table and measurement boundaries](../../docs/security-local.en.md#очередь-retain-и-общая-база)

<a id="расчёт-времени-по-сохранённым-журналам"></a>

#### Calculation of time by saved journals

From the root of the project, the team reads ZIP on-site, cross-checks checksums, and verifies each plan by API logs, databases, and processes. JSON lists UID, plan, identifiers of two audit events, initial timestamps, durations in microseconds, and scenario ranges.

The first archive contains five runs and has SHA-256 `d3394c35fa4f528110601e2f5e0d04ddee34358370bf74d75e22332cb7e46d1b`. In the second archive, test environment also notes the time of receiving the `released` string from the returned replica. In each archive, `sources.json` indicates the origin of the runs.

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-times-2026-11-27.zip
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip
python3 -I -B conformance/releaseadmission/test-retain-times.py -v
```

The same calculation applies to two self-completed runs from the previous section.

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py "$out/pair" "$out/failover"
```

The return metric requires the first completed GET of the same final object from the returned process. The audit is associated with the certificate and the life time of the process. A repeat of one UID and plan, a contradictory log or no such response to the `recovered` measurement yields the code 2. [Values for five runs](../../docs/secureworkload-retain-times-2026-11-27.json)

In the new runs `pair` and `failover`, the observer reads the stdout of the returning process. When the first line translation is received, it records the time UTC. In `restart-stdout.json`, this moment is stored, PID and SHA-256 of the first line together with the translation of the line. Verification compares bytes with `restarted.jsonl`, the `released` solution with plan and operation, and the time with the name request to API and the subsequent measurement of the primary database. To run with `timed_restart_stdout=true`, the absence of a record gives the code 2. In the joint calculation of both archives, the `timed_restart_count` field shows how many runs the time of receipt is measured directly. [Intervals with measurement of stdout](../../docs/secureworkload-retain-stdout-2026-11-27.json)
