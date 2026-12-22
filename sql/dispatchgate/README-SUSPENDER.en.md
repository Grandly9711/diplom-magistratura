# Dispatch suspension role

<details>
<summary>In other languages</summary>

[Русский](README-SUSPENDER.md) · **English** · [简体中文](README-SUSPENDER.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The migration adds a separate suspension role on top of the base gate. Its actions change admission state in the assigned scope.

**How to interpret the result**

Apply migrations in the recorded order. Verify privileges with the designated role login in a disposable database.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [002_suspender.sql · aprime_gate.require_suspender](002_suspender.sql#L27)

Check or fixture · [roles.sql](roles.sql)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --help
```

<a id="record"></a>

<a id="к24-отдельная-роль-для-suspend"></a>

## K24: separate role for suspend

Implementation slice over `001_gate.sql` and SR-02... 05. The old SQL/runner is retained; it is additive conformance migration, not production operation-store rollout. On behalf of the owner, an author's self-review was carried out. Shared commit is authorized by the owner.

The operator of the one-time test environment applies `roles.sql`, `roles_suspender.sql` once to the server, then in each new database - `001_gate.sql` and `002_suspender.sql`. Repeat migration fails, runtime fails. Existing platform credentials no longer have EXECUTE suspension; the detector receives a separate LOGIN, purpose suspender, and exact suspender_clusters record. The rest of the API platform is saved. There is no runtime enrollment or license issuance, this SQL does not implement.

aprime_gate_suspender has only USAGE API schema and EXECUTE suspend_untrusted. Private tables/helpers, DML/DDL, dispatch/consume/close/refuse/roster/generation and platform/owner roles are not available. SESSION_USER with incorrect purpose, no mapping or just another cluster gets PGA03. Group membership does not replace enrollment. Platform and executor receive 42501 on suspension. There is no Abort/Resume/requalification in the kernel; the addition of such API should retain the EXECUTE suspensioner ban and pass a separate acceptance.

The suspension entry remains `(store UUID/schema/canon, physical UUID, request_id, observation jsonb)`. Observation-v1:

```json
{
  "schema_version": 1,
  "physical_cluster_id": "00000000-0000-4000-8000-000000000002",
  "endpoint": "https://cluster.example:6443",
  "expected": {
    "kube_system_uid": "expected-uid",
    "spki_sha256": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "incarnation": 1
  },
  "observed": {
    "kube_system_uid": "observed-uid",
    "spki_sha256": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "incarnation": 1,
    "error": null
  },
  "mismatch": "tls",
  "observed_at": "2026-10-16T00:00:00Z",
  "session_ref": "caller-session-reference"
}
```

The version is JSON number 1. UID is a non-empty opaque string SPKI is a lower case sha256 with 64 hex; incarnation is a positive bigint JSON number. Timestamp – UTC date/time profile RFC3339 with accuracy to 6 characters, clock 00... 23 and minutes/seconds 00... 59; leap-second form in this profile is not supported ([RFC 3339 §5.6–5.7](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.6)). endpoint rejects spaces, credentials/query/fragment; it is a form check, not a URL/roster verifier. Observed values can only be null with a non-empty error; for example, TLS did not allow the UID/incarnation. TLS error to be read and with the same SPKI (for example, another handshake failure). Bare flag, no field, wrong type, someone else's physical UUID or fully matched report without error - PGA01 without partial effects. Additional diagnostic fields are preserved, rights are not given; gate_version_observed in the test demonstrates an outdated snapshot.

There is no CAS on gate version, roster version or current incarnation and no age cutoff: the old certificate is not discarded. Expected fields come from a certified caller snapshot, but registry/verifier is missing. SQL checks for structure and mismatch, not network authenticity or freshness. DoS captured detector received by K24. The endpoint/TLS certificate and local PEP refusal remain TARGET.

Store pin/profile and exclusive gate lock are held to caller COMMIT. Incident/history/active-ref/request-id, qualification/recheck, hold/use and irrevocable permits retain the SR-05/K22 rules. Changing the gate version only and the suspension state does not change admission/roster/incarnation. The recheck error rolls back the entire transition. The new role doesn't open the gate.

LOGIN fixture has lock_timeout = 2s. 55P03 does not confirm the closure; the caller must securely store pending request_id/observation and repeat until confirmed COMMIT/receipt. Exact replay does not duplicate the event. The permit is late; the repeat suspend does not give a new consumption or HTTP retry. Durable queue/adapter is not available. The Commit profile guard remains a protection against honest adapter error; the well-known SET CONSTRAINTS bypass is not eliminated.

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --output <новый каталог>
```

Runner uses the PostgreSQL 18.6 Docker digest fixed from the previous runner, without the network/ports of /host mounts, with separate LOGIN and mandatory cleaning. 13 new cases, 14 semantic mutants, 35 previous compatible scenarios after the new migration. The seven old platform-detector cases are explicitly replaced: mismatch, typed observation, scope/purpose, commit profile, receipt and timeout are validated by the new role. The old runner 42/26 is stored separately and checks the original kernel. Suite counters do not add up to proof of full registration or B3.

[Specification ed. 6](../../handoff/ARCHIVE.en.md#dispatch-gate-store-boundary-implementation-2026-10-15.md), [report](../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-suspender-2026-10-16.md).
