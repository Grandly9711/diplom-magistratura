# Kubernetes updates and field ownership

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

After the initial Create, the suite checks the preconditions for a Server-Side Apply update. Object identity and field-manager information constrain changes.

**How to interpret the result**

Match the UID, resource version and API response. An adapter result applies to the enrolled profile and Kubernetes version.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [ownership_migration_test.go](ownership_migration_test.go)

Check or fixture · [conditional_ssa_test.go · TestB08ConditionalSSA](conditional_ssa_test.go#L48)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

Three local tests check the ownership patch, full update body and conflict-cause interpretation. An API acceptance verdict requires a separate cluster run.

```sh
go test -count=1 -v -tags b08 -run '^(TestOwnershipMigrationBody|TestFullTemplateUpdateBody|TestConflictCauseOracle)$' ./conformance/kubernetes
```

<a id="record"></a>

<a id="кандидат-conformance-b08-conditional-ssa"></a>

## Candidate for conformance B08: conditional SSA

Implementation slice, 01.10.2026. **K13 is accepted by the owner. POST Create → Conditional Ownership Migration → Full SSA Update Verified Implementation on v1.37.0: 21 live case and 33 offline PASS check, exit 0; full B08 gate not passed.** [Report and precise artifacts](../../handoff/ARCHIVE.en.md#review-response-implementation-b08-k13-2026-10-01.md) contains matching source hashes before/after and manifest outside the test environment directory. The previous 9 live PASS Reviewer is from the previous full-SSA fixture edition. The first live run of the original candidate from Reviewer received FAIL `fresh`/D1 on apiserver v1.37.0: [report](../../handoff/ARCHIVE.en.md#b08-live-reviewer-2026-10-01.md). Implementation did not repeat this run. This is a test client on the Go standard library, not a trusted Kubernetes adapter. It does not implement Guard, enrollment, ResourceBinding, PEP or ObservationWitness. Basis: `handoff/POTENTIAL-BUGS-AND-GATES.md` B08/I05 and [D1 selection / D5 response](../../handoff/ARCHIVE.en.md#review-response-implementation-b08-d1-d5-2026-10-01.md).

<a id="точный-кандидат-запроса"></a>

### Exact query candidate

```http
PATCH /apis/apps/v1/namespaces/<fixture-ns>/deployments/<exact-name>?fieldManager=a-prime-executor&force=false
Content-Type: application/apply-patch+yaml
```

Create uses **POST Collections** with `fieldManager=a-prime-executor`, without UID/RV and without Apply fallback. The occupied name requires `409 AlreadyExists`. A separate JSON Patch with the same manager translates its managedFields `Update → Apply` record and takes possession of replicas. It verifies UID/RV, the entire selected recording and its operation. A single record of the main resource executor, `apps/v1`, `FieldsV1` is selected; the index is not fixed, subresource records are not migrated. `remove f:spec/f:replicas` is only activated if it has its own ownership: the scale between POST and migration can already transfer this field to another manager. Other fields and owners are retained. The ambiguous snapshot does not give the request body.

Update uses the route above, copies the full original fixture **no replicas**, changes the image of `app` and adds UID/RV from the observation. From GET, only preconditions are taken: status, managedFields, defaults and other fields do not become intent. Fixture replaces a future authorized template in this test; the signature is not verified.

An example of an Update body is JSON (permissible representation for this media type):

```json
{
  "apiVersion": "apps/v1",
  "kind": "Deployment",
  "metadata": {
    "name": "<exact-name>",
    "namespace": "<fixture-ns>",
    "labels": {"b08": "<exact-name>"},
    "annotations": {"b08.example.test/purpose": "conditional-ssa"},
    "uid": "<observed-uid>",
    "resourceVersion": "<observed-rv>"
  },
  "spec": {
    "selector": {"matchLabels": {"b08": "<exact-name>"}},
    "template": {
      "metadata": {"labels": {"b08": "<exact-name>"}},
      "spec": {
        "containers": [
          {"name": "app", "image": "example.invalid/b08@sha256:<digest>",
           "env": [{"name": "SCOPE_SENTINEL", "value": "keep"}]},
          {"name": "sidecar", "image": "example.invalid/b08@sha256:<sidecar-digest>"}
        ]
      }
    }
  }
}
```

UID/RV s are sent to the body, not verified by a client-side GET. This is **candidate** of the future request; a match with the real adapter needs to be checked when it appears. [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/#patch-and-apply) describes Apply’s creation semantics for a missing object. You can't close B08 with the fact that a client serialized UID/RV..

<a id="запуск-на-явно-выбранном-одноразовом-стенде"></a>

### Run on a clearly selected disposable test environment

The regular `go test ./...` does not include these live tests: build tag `b08` is required. The tag also runs offline `TestConflictCauseOracle` (11 Status fixtures), `TestOwnershipMigrationBody` (21 snapshot/patch fixture) and `TestFullTemplateUpdateBody` (complete template without replicas, excluding other people's fields). They don't require endpoint. PASS does not cover live B08. Harness does not run a cluster or proxy, nor does it read kubeconfig,.env, or key files. To prepare the bare apiserver+etcd, use [`scripts/b08-disposable-stand.sh`](../../scripts/b08-disposable-stand.sh): `up`, `status`, `down [--purge]`. It requires an all-new `B08_STAND_DIR` and `B08_BIN_DIR` with the already installed etcd /kube-apiserver/ **real kubectl**. The k3s multibinary that rewrites argv is not suitable for verifying process ownership. The script captures /SHA-256/argv/admission/authorization versions in manifest and compares the UID kube-system directly and through a loopback proxy. It is a fixture operator, not a production enrollment. Failures of occupied ports and inconsistencies of UID are not bypassed.

Run from the root of the repository without parallel editing the package. Evidence is stored **outside** of the test environment catalog so that the subsequent purge does not destroy it:

```sh
export B08_BIN_DIR=/absolute/path/to/envtest/binaries
B08_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-evidence.XXXXXX)"
export B08_STAND_DIR="$B08_EVIDENCE_DIR/stand"
bash scripts/b08-disposable-stand.sh up
bash scripts/b08-disposable-stand.sh status
cp "$B08_STAND_DIR/manifest.txt" "$B08_EVIDENCE_DIR/manifest.txt"
go version > "$B08_EVIDENCE_DIR/go-version.txt"
sha256sum go.mod conformance/kubernetes/*.go scripts/b08-disposable-stand.sh \
  scripts/test-b08-disposable-stand.sh > "$B08_EVIDENCE_DIR/source-before.sha256"
probe_exit=0
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true \
  APRIME_B08_NO_CONTROLLERS=true GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes \
  > "$B08_EVIDENCE_DIR/probe.log" 2>&1 || probe_exit=$?
printf '%s\n' "$probe_exit" > "$B08_EVIDENCE_DIR/test-exit.txt"
sha256sum go.mod conformance/kubernetes/*.go scripts/b08-disposable-stand.sh \
  scripts/test-b08-disposable-stand.sh > "$B08_EVIDENCE_DIR/source-after.sha256"
bash scripts/b08-disposable-stand.sh down
diff -u "$B08_EVIDENCE_DIR/source-before.sha256" "$B08_EVIDENCE_DIR/source-after.sha256"
```

Acceptance requires matching source hashes, exit 0 and all live cases PASS. Intermediate edition, separate PASS and SKIP do not close the gate. Reviewer fixed [S1: The False Success of Stopping](../../handoff/ARCHIVE.en.md#review-response-reviewer-b08-stand-s1-2026-10-01.md). Implementation has tested new hashes, offline fault injection and live down: processes are complete, four ports are free. If the signal error or unfinished process down now returns the error, keeping PID/state. Evidence stored separately and at purge.

Offline Script Verification: `bash scripts/test-b08-disposable-stand.sh`. It uses fake binaries and a proprietary process that ignores TERM, doesn’t listen to ports, and doesn’t prove live B08. You can use a separately prepared proxy with explicit kubeconfig/context; its loopback address alone does not prove backend identity or disposable status. Harness still requires a separate explicit disposable approval.

Without endpoint, the test writes `B08 NOT RUN` and **SKIP**, not conformance. Endpoint allows only literal loopback IP, explicit port and HTTP without credentials, parameters, path prefix and redirect. Transport does not use an environment proxy; keep-alive is turned off, every call is limited to timeout, the PATCH candidate does not repeat. HTTP is selected only for local fixture proxy, not as a product transport NeGNU SHUE.

Each launch creates a new namespace `aprime-b08-<random>` and its own Deployment. Removal is limited to UID created fixture objects; there is no delete by label, force or actions over existing namespace. Namespace cleanup is requested with UID precondition. On the envtest without controllers, namespace may remain terminating; destroying a one-time control plane completes its lifecycle. If the test is interrupted, the name of the created namespace is in the log, its deletion remains the task of the operator test environment.

The basic fixtures s have replicas=0. Five `replicas_*` controls use 2/3 or default 1; missing create-valid is also created with default 1, since the complete Update body does not contain replicas. These six cases require an additional `APRIME_B08_NO_CONTROLLERS=true`: the operator claims that it is a bare disposable apiserver without a controllers/scheduler. without this flag they are **SKIP**. On such test environment Pods are not created and images are not run. This is a specially test Deployment, not production allowlist Q3 and not evidence of PSA admission/start image. Namespace POST/fixture Delete - Preparation authority for test environment, not adding Delete to NeGNU SHUE. Deployment is created by POST in the new fixture namespace, then migrates its own ownership under `a-prime-executor`. Only missing control intentionally uses SSA Create without UID/RV, proving the validity of the Update body to create. Guard/Attempt, Witness and binding are not implemented; POST does not close the entire production of I04.

<a id="проверки-и-oracle"></a>

### Checks and oracle

| Chance. | Expected result |
|---|---|
| Fresh UID/RV | HTTP 200; changed only the image `app`, RV has changed; all other spec, sidecar/env, UID and protected metadata are saved. |
| Stale UID | Final 400/404/409/422; object and RV unchanged. |
| Stale RV | HTTP 409, Status reason=Conflict, no cause FieldManagerConflict; object and RV unchanged. RV is pre-enlarged by a separate UID conditional fixture mutation. |
| Missing | The same complete Update body without UID/RV first successfully creates an object (201). Control is removed by UID; the original body with the previous UID/RV is rejected, the next GET 404. This separates the preconditions from the validation error; a separate duplicate missing_create_valid is no longer needed. |
| `recreated` | The new UID is confirmed, the replacement has migrated; the old UID+RV gives 409 without FieldManagerConflict, and replacement/RV is retained. |
| `recreated_current_rv` | Old UID + **Current RV replacement after migration** give 422 with cause `FieldValueInvalid` on `metadata.uid`. replacement/RV saved. This is UID validation, not B09 proof. |
| Other field manager | The minimum fixture-only Apply `b08-other-manager` shares the previous image. Full-template Update executor receives 409, Status reason=Conflict and FieldManagerConflict **Image app with b08-other-manager**, without self-conflict executor; object /RV is saved. |
| `same_snapshot_updates` | The two changing Updates are frozen on one UID/RV; the first changes image to b, the second with image c gets 409 without FieldManagerConflict; the state of the first and RV are retained. |
| `applied_then_fresh_then_replay` | A with the previous RV changes the image to b; GET changes the image to c. Both modify RV and maintain scope. Repeat frozen A receives 409 without FieldManagerConflict; state B and RV are retained. |
| `template_omission` | After POST/migration, the intentionally minimal Apply Executor receives 422. spec/metadata/RV saved. This is a negative control omission not authorized by the Update Body. |
| `create_already_exists` | A second POST with a different image on the occupied name gives 409 AlreadyExists. spec/metadata/managedFields/RV saved. |
| `migration_stale_rv` | Frozen patch, then advance RV; migration gives 422, spec/metadata/managedFields/RV saved Update's not going. |
| `migration_stale_uid` | Incorrect UID at current RV gives 422 and the same no-write oracle. Update's not going. |
| `migration_replay` | Successful migration, then repeating the original patch with the previous RV yields 422; Apply ownership and /RV object are retained. |
| `migration_other_manager` | Before migrating, another manager records annotation; the migration saves his fields/possession, then Update changes only the app image. |
| `replicas_unscaled` | POST replicas=2 → migration with withdrawal of ownership → Update without replicas; 2 is saved without scale. |
| `replicas_scaled` | After the migration, fixture writes `/scale` under hpa-controller: replicas=3. Update saves 3 and only changes the app image. This is a scale query, not the work of real HPA. |
| `replicas_scaled_before_migration` | Scale 2 → 3 has already removed its replicas ownership before migrating. Literally, unconditionally remove from the ed. 5 gives 422 without a record; correct migration without remove and Update retains 3. |
| `replicas_create_omitted` | POST without replicas → default 1; migration and Update retain 1. |
| `replicas_owned_omission` | **Intentionally unsafe controls:** migration without replicas removal, then Update without replicas gives HTTP 200 and reset 2 → 1. PASS proves defect detection, this path is prohibited. |
| `foreign_sidecar` | The other manager changes the sidecar image; the full Update gets 409 FieldManagerConflict on the sidecar with b08-other-manager, no self-conflict; the other person's change and RV are saved. |

For each non-2xx, the client writes a raw response body, `reason`, `message`, and `details.causes` (if no fields are available – null). The reason for [`FieldManagerConflict`](https://pkg.go.dev/k8s.io/apimachinery/pkg/apis/meta/v1#CauseType) is verified separately from HTTP 409: denial of ownership is not taken as stale-RV enforcement. Oracle looks at all causes: at least one should call `b08-other-manager` in `.spec.template.spec.containers[name="app"].image`, and any FieldManagerConflict cause with `"a-prime-executor"` is rejected. For manager/field control, the diagnostic message and the exact field path of the fixed version are used; the message text is not stable API. Changing the format gives FAIL before reviewing oracle and live-checking. This is not a production classifier B09.

`fresh` is a mandatory positive control for the entire set. Subtests are performed independently: PASS of individual failures in FAIL `fresh` does not prove preconditions. According to the first live report, Reviewer POST with manager `a-prime-executor` → image-only Apply of the same manager gets FieldManagerConflict due to managedFields ownership (D1). The current candidate uses POST, a separate conditional migration, then full-template SSA without replicas. The v1.37.0 positive control runs without self-conflict. Force/fallback is not included, the new Effect is not modeled after uncertain outcome.

403/5xx, timeout, redirect, non-valid response and unconfirmed control are not accepted as successful negative tests. After failure, spec/metadata and immutable RV are checked, so the detected competitive controller record also makes the case unsuitable for a pure no-write certificate. A controlled apiserver/etcd without controllers is preferred, followed by a separate kind run.

The client compares before/after observations; it is not an audit of the entire history or a signed proof. The sample does not classify responses as production NO_EFFECT and does not close B09. The API server version is printed from `/version`; the admission/proxy configuration and binary versions are fixed separately by the operator. The word "" Kubernetes "" can't be replaced in the report.

<a id="граница-результата"></a>

### Boundary of the result

Even live PASS refers to this body, manager, POST//Update migration history and server configuration. You need to separately check the supported versions, the real adapter and its scope validator. Fake API does not close B08; dry-run is not the equivalent of a recording request.

`protected` checks all spec/protected metadata, including sidecar/env. `assertMigrationOnly` separately checks the entire managedFields projection, excluding only the order of records and time: only its own Update→Apply and replicas removal are expected if available. After the failure of the migration, managedFields is compared in full. Neither the successful HTTP nor GET harness is a substitute for the independent Witness evidence and typed release proof C5. No production update is planned until verified success migration. The future adapter should check the full template, defaults, webhooks and admission.

Create/Create with intermediate removal, Update/Create, SQL race release/dispatch, several old Attempt, revoked authorization, I31/DSSE and finalizer are not checked here. This cut does not automatically include B3 and does not freeze CRD/SQL..

A separate [B08-ext Reviewer Package](../../handoff/ARCHIVE.en.md#b08-ext-reviewer-2026-10-01.md) with Create/Create, concurrent Update and the real PSA Pod appeared during the surrender. The results are not included in our 21 live case. [Independent review](../../handoff/ARCHIVE.en.md#review-implementation-b08ext-2026-10-01.md) reproduced baseline with -race and three FAIL mutants. After [Reviewer](../../handoff/ARCHIVE.en.md#review-response-reviewer-b08ext-2026-10-01.md), [cross-checking](../../handoff/ARCHIVE.en.md#review-implementation-b08ext-recheck-2026-10-01.md) closed the EXT-01 scope oracle and EXT-02 precise late migration body: 200 Create and 200 Update rounds with -race PASS, all four mutants of FAIL, the original and late K13 body matched. B08/B3 remains open.
