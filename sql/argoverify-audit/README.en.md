# PostgreSQL audit log for the Argo CD profile

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

The audit schema is independent of OperationStore. Create a dedicated database, apply both migrations in order and give each of the five service roles its own LOGIN credentials. The lab uses PostgreSQL 18.

| Role | Permissions |
| --- | --- |
| negnu_audit_owner | NOLOGIN, owns schema and functions |
| negnu_audit_observer | Append observations and status confirmations |
| negnu_audit_panel | Append dashboard events including rollback intents |
| negnu_audit_cli | Record approval and verification outcomes |
| negnu_audit_checks | Record TLS and availability tests |
| negnu_audit_reader | SELECT, chain checks and export |

Service roles lack direct INSERT, UPDATE, DELETE, TRUNCATE and DDL privileges. SECURITY DEFINER restricts event types by session_user. PostgreSQL assigns timestamps, principals and sequence numbers. Each entry carries the previous hash, its own SHA-256 and event data, including DSSE for positive observations. Locking the head row serializes writers. The event and head commit together. Verification checks hashes, ordering, links and the head.

<a id="record"></a>

## Setup

1. As administrator create a database and apply 001_audit.sql then 002_security_events.sql using psql with ON_ERROR_STOP=1. Roles are global to the instance. Use an isolated server or coordinate names first.
2. For an existing 001 installation, run only 002 and compare checkpoints before and after. Set separate credentials over an administrative connection. Store URL files outside Git with mode 0600. Each specifies one PostgreSQL host, database and user, with sslmode=verify-full and a trusted CA. Only numeric loopback addresses permit sslmode=disable for the lab.
3. Add "AuditProfile": "/path/to/observer.url" to OBSERVER.json. With auditing enabled, negnu once and watch write an event before publishing status and a confirmation after Kubernetes replies. Audit failure returns an error. A missing confirmation leaves publication uncertain. Empty profiles preserve the previous behavior.
4. The dashboard can run negnu audit-append PANEL.url EVENT.json with Kind, Subject and Payload constrained by SQL. The database principal identifies the component. The component asserts the operator identity.
5. Use the reader profile for these commands.

```bash
negnu audit-check READER.url > checkpoint.json
negnu audit-check READER.url checkpoint.json
negnu audit-history READER.url
negnu audit-export READER.url > audit.jsonl
```

The check returns valid, entries and head, with a nonzero exit on error or mismatch. History selects the latest 200 incident events and negative observations. Export lists all rows in sequence. Keep checkpoints and exports independently with immutable retention. An administrator can rewrite an internally consistent database. Authorized writers can also submit false claims. Verify DSSE separately against trusted release approval.

Git, Kubernetes and PostgreSQL have separate transactions. Record rollback intent before updating Git, then record the result and new signed verification. Reconcile gaps with the repository and cluster. The local lab dashboard coordinates rollback.

## Search and investigation

Migration 002 assigns severity before appending. For legacy entries negnu_audit.security_events derives severity at read time, preserving content and hashes. The observation field links earlier confirmations to observations. Otherwise a legacy event gets its own event-<seq> identifier.

| Level | Examples |
| --- | --- |
| critical | TLS certificate or SPKI rejection, image B instead of A, stopped rollback |
| high | Invalid signature, failed status write, Degraded, connection or HTTP error, failed test |
| warning | Progressing, policy change, rollback intent, different inventories, successful negative TLS test |
| info | Positive control, verified recovery, normal events |

Send JSON on standard input with the reader role. A query returns up to 26 newest rows. The UI shows 25 and uses row 26 to indicate more results. Set before to the last displayed sequence number. Filters combine with AND. Search matches JSON text, sequence or trace without case sensitivity.

```bash
echo '{"severity":"critical"}' | negnu audit-query READER.url
echo '{"actor":"negnu_audit_checks","search":"changed_SPKI"}' | negnu audit-query READER.url
echo '{"trace":"ID_ИЗ_ВЫБРАННОЙ_СТРОКИ"}' | negnu audit-query READER.url
negnu approve TARGET.json RELEASE_PRIVATE.pem --audit CLI.url
negnu verify TRUST.json REPORT.dsse UID GENERATION --audit CLI.url
```

The CLI records the result and document digest. With --audit it requires an available log. For one operation, use AuditTrace in OBSERVER.json and the same identifier after --audit CLI.url in verify. Leave AuditTrace empty in watch for distinct cycles. PostgreSQL session_user determines permissions. HTTP transport logs trust failures, timeouts, unavailable services and status codes from 300. Early local configuration errors go to stderr.

After migration, run psql -X -v ON_ERROR_STOP=1 -f test_security.sql as administrator in a disposable database. The test rolls back after checking privileges, event_id retries and conflicts per role and all four levels. Producers remain responsible for accuracy.

## External verification

The [Argo CD lab dashboard](../../scripts/negnu-panel/README.en.md) records the account, role and investigation ID as payload.operator, payload.role and payload.login_session. Cookies and CSRF secrets stay out of these fields. Login and permission denials have high severity. Use search to find a username.

In one REPEATABLE READ transaction, negnu audit-check reads rows in order and locally recomputes SHA-256 over body::text, checking sequence, predecessor, head and an optional trusted checkpoint. Without a checkpoint it establishes only internal consistency of the supplied rows.

The lab anchor.py verifies the previous signature using private/vault.pub, then checks the full log. On growth, [vault](../../cmd/negnu/vault/main.go) requires an increasing sequence and the current predecessor. Ed25519 covers the domain, number, hash, predecessor and time. Use one key and volume per log. Checks run about every 15 seconds and on demand. The dashboard confirms intent before Git changes. On failure inspect the DB, container, volume and pinned key. Do not reinitialize.

Verify a downloaded receipt offline with a previously trusted public key.

```bash
./tools/vault verify private/vault.pub < receipt.json
./anchor.py check
```

The first command checks one signature. The second compares the latest receipt with the log. The shue-live-vault container has no network. Its private key and receipts use the shue-live-receipts volume, unavailable to PostgreSQL. Changes or deletions in the presented signed prefix are detectable. Keep a separate archive for recovery.

Initial enrollment, the host, Docker and the pinned key must remain trusted. Risks include changes after the last checkpoint, false new entries, outages and inconsistent views shown to the verifier and dashboard. Host compromise needs a separate administrative domain and independent storage and backups. Full scans were exercised at lab scale only.
