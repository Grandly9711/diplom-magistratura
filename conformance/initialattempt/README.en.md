# Creating the first execution attempt

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The transaction owner supplies the composite work key and expected version. The SQL function creates a Proposed entry for an effect with an empty history.

**How to interpret the result**

After commit, a reread must return the same entry. Executing the external action requires a separate grant.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [writer.sql · write_api.initial_keys](writer.sql#L16)

Check or fixture · [run.py · main](run.py#L388)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/initialattempt/run.py --help
```

<a id="record"></a>

<a id="первая-попытка-атомарная-запись-proposed-и-genesis"></a>

## First Attempt: Atomic Recording of Proposed and Geneis

**TESTED prototype**, base 66ff68c, 17.10.2026. PostgreSQL 18.6, Go 1.27.1. Run6: **26 GREEN / 20 mutants / 1 expected RED**, 1082 SQL calls, 4 confirmed server barriers, 376 function receipts and 42 validation by existing Go codec/query. Cleanup true. It's author's review, no independent review.

`write_api.commit_initial_attempt` creates **Just the first attempt at an empty Effect.**. One caller transaction records Proposed with AttemptVersion = 0, EffectVersion = 1 and one `BeginAttempt` journal entry with zero Input. It saves the original authenticated worker/epoch/LOGIN OID in the audit payload. Operation, Plan, placement, lease, grants and neighboring records do not change.

This is the first SQL writer over experimental scoped records, not a full `application.AttemptStore` implementation: no retry/Advance, production schema, Go DB writer, processes or Argo CD. Unchanged AttemptStore Run on PostgreSQL is still **NOT RUN**. Caller only transmits key, expected CAS and AttemptID, not new state, aggregate, Input, Guard or proof.

```sh
python3 -I -B conformance/initialattempt/run.py --output /tmp/aprime-initial-new
python3 -I -B conformance/initialattempt/review.py --output /tmp/aprime-initial-review-new
python3 -I -B scripts/check-historical-evidence.py --original-audit INITIAL-ATTEMPT
```

Runner requires Python 3, Go, Docker and a pre-set pinned image of the former PostgreSQL - test environment. Does not accept someone else's endpoint, does not download the image, creates your container without network/ports/host mounts and removes it from volumes. New output is mandatory. The old authority.sql, projection.sql and writecontext kernel are loaded unchanged, then the new overlay. Attempts/journal should be empty when installed. Production SQL/001/002/003/K24 is unchanged.

<a id="профиль-и-проверка-записи"></a>

### Profile and record verification

Exact LOGIN/OID mapping and separate write ACL of the previous checkpoint. Execute initial API receives only `initial_attempt_writer`. The read-only or checkpoint group does not have this right. WorkerID is assertion, not credential. There is no direct DML runtime on private tables.

Under gate→claim → Operation → Effect locks are checked full scoped key, primary READ COMMITTED READ WRITE, synchronous_commit =on, live holder/epoch/lease, Active Operation /registration and CAS. Additionally, cancel/supersession flags, retained Plan vs accepted Intent and exact placement target are checked. Non-empty Attempts/journal at EffectVersion = 0 are rejected without repair.

Plan validator is a clearly limited form profile of codec v1: exact JSON keys, integer revision to MaxInt64, apps/v1 Deployment target, Create/SSA Update preconditions. Nonempty metadata refs are limited to printable ASCII without spaces. IDs — native UUID. The subset does not normalize strings and does not add UUID aliases. UID/resourceVersion is saved by rows; in Update, opaque RV `rv/9007199254740993` is checked. Positive Plan fixtures uses direct_mtls. These are structural checks, not authorization/evidence/signature verification.

AttemptID is unique to the **logically store/domain** of the current `control_domains.store_uuid UNIQUE` prototype; tested conflict in another scope. Another logical store may have the same local ID. This is not an adoption of the final production ID/registry policy, nor is it a duplicate physical-cluster enrollment solution.

After the last INSERT/UPDATE, a protected context check is repeated: a unique index of another scope can delay INSERT after an initial lease test. In a tested race, the waiter holds his Effect lock, locks on the ID of another gate, lease expires, the first writer rolls back. The current writer rolls back all its changes; mutant without final check successfully commits an expired attempt.

<a id="транзакция-ошибки-и-журнал"></a>

### Transaction, Errors and Journal

Return of SQL-function **preceded by the caller COMMIT**. It is not durable receipt and does not resolve I/O. Success is checked by a separate fresh read after COMMIT. ROLLBACK, journal trigger error, savepoint rollback and termination backend to COMMIT leave the original records. Request replay after commit receives a refusal, not a repeated successful resolution; there is no automatic retry.

| SQLSTATE | Refusal |
|---|---|
| PIA01 | Outside initial-only profile: nonzero expected Effect version or NULL AttemptID |
| PIA02 | Incorrectly retained Plan /Intent/target or cancelled /superseded Operation |
| PIA03 | No Empty History, Double AttemptID or Known Conflict |
| PIA04 | Deferred commit-profile guard detects accidental synchronous_commit =off |
| PWC01…03 | Profile, authority/key and eligibility/CAS from the previous checkpoint |

Journal UPDATE/DELETE/TRUNCATE spurn 55000 Even the operator. Owner/superuser can change DDL/disable trigger; no independent WORM/anti-tamper proof. Projection and genesis are built by SQL, the expected snapshot is built separately via Go `ProposeAttempt`. Raw inventory of all 16 tables compares full footprint; actor time is allowed only within the measured server-time interval.

Deferred constraint trigger catches the usual synchronous_commit change after a call. **This is a protection against error, not a sealed transaction policy.** `SET CONSTRAINTS ALL IMMEDIATE` allows you to check your profile earlier, then change it and commit it. This method is based on the GREEN boundary control. A future trusted adapter is required to keep the profile up to COMMIT. Crash/HA/disk durability and real loss of network COMMIT response have not been tested.

Fixture LOGIN has an idle transaction timeout 10s, the caller specifies lock_timeout 3s. These are the test environment settings that USERSET caller may change; production policy and Go pool/transaction lifecycle are yet to be implemented. Local trust – no TLS or password checks.

<a id="evidence-и-self-review"></a>

### Evidence and self-review

The Typed fixture tool does not have DB credentials. It builds an independent expected Create/Update proposals to SQL, then checks the returned SQL documents with existing Decode/Replay/QueryService. This is psql→file→Go path; the real Go DB reader is verified by the previous cut, Go write adapter is not added here.

20 mutants check journal/state/dispatch/Input/counters, CAS forwarding, Intent/Plan/placement/flags/history, store-wide ID, final lease fence, actor, append-only journal and commit guard. One mutant does not write bad records, but refuses the correct query: final checkpoint notices a missed counter increment. It is functional regression control, not unsafe-write counterexample.

IA-03 P3 in runner corrected: exit 0 checker without correct confirmation now SetupFailure. Frozen before plays the wrong category, after **12/12**. In actual SQL runs, all checker outputs were correct; false kill was not claimed. Rejected setup runs are saved, not counted. The Root build/vet/race/gofmt and seven previous auditors passed; one old optional Groovy SKIP.

[Report and limitations](../../handoff/ARCHIVE.en.md#handoff-implementation-initial-attempt-2026-10-17.md).
