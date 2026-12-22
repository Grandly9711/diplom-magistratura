# PostgreSQL as a protected operation store

<details>
<summary>In other languages</summary>

[Русский](POSTGRES-SECURITY.md) · **English** · [简体中文](POSTGRES-SECURITY.zh-CN.md)

</details>

<a id="postgresql-как-защищённый-operation-store"></a>

Status: Mandatory Solution TARGET-A. SQLite is excluded from the target architecture. PostgreSQL stores operation/effect/attempt state, budgets, trust state, evidence metadata and audit trail.

<a id="1-почему-postgresql-теперь-оправдан"></a>

## 1. Why PostgreSQL is now justified

PostgreSQL isn’t just for the sake of data. It creates a separate trust boundary between the controller and the decision log, allows you to issue different DB roles, centrally revoke access, apply mTLS, conduct backup /PITR and connect read-only audit without providing access to the controller host.

PostgreSQL does not turn Kubernetes into exactly-once effect. A lost response after a dispatch still requires `INDETERMINATE → Reconcile`.

<a id="2-размещение-и-сетевая-изоляция"></a>

## 2. Accommodation and isolation

Preferred topology:

- PostgreSQL is located in a separate management security zone, not in a target Kubernetes cluster.
- private endpoint, no public IP and no public ingress
- a separate subnet/VLAN or a separate namespace/management cluster;
- firewall/security group allows TCP only from the controller workload identity/IP and backup job.
- default-deny for the rest of ingress and egress;
- Administrative access is possible only through a separate bastion/VPN and break-glass procedure.
- DNS - database name is fixed in server certificate, the client uses `sslmode=verify-full`;
- Application access to replication, backup and administration endpoints is shared.

If PostgreSQL is deployed in Kubernetes, NetworkPolicy must simultaneously isolate ingress and egress, and the CNI used must actually support NetworkPolicy. Kubernetes emphasizes that the policy is only supported by network plugin: [Kubernetes Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

Do not place PostgreSQL in the same failure domain that is the subject of the experiment, otherwise losing the network to the target cluster will simultaneously destroy access to the operation store and distort the recovery results.

<a id="3-защита-соединения"></a>

## 3. Protection of the connection

Mandatory configuration:

- `hostssl` and plaintext `host` rules are not available.
- TLS with server hostname verification and CA (`sslmode=verify-full`)
- Required client certificate (`clientcert=verify-full` or `cert` authentication)
- a separate short-lived certificate for the controller writer;
- CRL /rotation for compromised client certificates
- database/user/CIDR in `pg_hba.conf`, followed by an explicit `reject`.
- `listen_addresses` is limited to a private interface.
- The connection pool has a small fixed limit and timeouts.

PostgreSQL supports TLS and customer certificate verification, including `verify-full` and CRL:[Secure TCP/IP Connections with SSL](https://www.postgresql.org/docs/current/ssl-tcp.html). The `pg_hba.conf` rules apply on the principle of first coincidence; if none of the rules match, access is prohibited: [The pg_hba.conf File](https://www.postgresql.org/docs/current/auth-pg-hba-conf.html).

The password is not the primary credential. If a password is used in an emergency, only SCRAM-SHA-256, separate secret manager and short rotation. MD5 is prohibited.

<a id="4-db-роли-и-минимальные-привилегии"></a>

## 4. DB Roles and Minimum Privileges

| Role | LOGIN | Purpose | Prohibitions |
|---|---:|---|---|
| `pipeline_owner` | no | Owner of schemas/functions/tables | Not used in runtime |
| `pipeline_migrator` | temporarily | Signatured migrations | Turned off between migrations |
| `pipeline_writer` | No, group role. | Runtime controller | No owner, no superuser, no DDL/TRUNCATE |
| `pipeline_reader` | No, group role. | Status/reporting | Only Permitted Views |
| `pipeline_auditor` | No, group role. | Verification of audit/evidence | Read-only, a separate network |
| `pipeline_backup` | No, group role. | Backup/PITR | No runtime mutation |
| `break_glass_admin` | usually disabled | Emergency recovery | MFA, approval and full audit |

Short-lived certificate-mapped LOGIN principals are granted membership only in the required group role. All roles: `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`. The app doesn't own the tables. `PUBLIC` loses `CREATE` in database/schema and all rights to /functions tables by default.

Preferred Writer Mode is limited stored procedures with fixed `search_path`; direct `UPDATE` audit/security tables are not issued. Migrations are not automatically triggered by a runtime process.

Initialization order: create a separate database → execute core DDL by a trusted administrator → execute `postgres-role-bootstrap.sql`, which transfers ownership of objects to the role of `pipeline_owner` and issues point grants → apply research extension if necessary. `pipeline_writer` can only update mutable core projections/lease/budget rows and `pipeline_audit.audit_streams`; immutable intentions, sessions, plans, receipts, evidence and decisions are available to it for read/add purposes only.

<a id="5-разделение-schemas"></a>

## 5. Separation of schemas

- `pipeline_core` - intentions, plans, operations, effects, attempts, budgets and projections
- `pipeline_audit` - Append-only transitions, receipts and evidence metadata
- `pipeline_security` – trust epochs, signer identities, compromise events and authorizations
- `pipeline_research` – Optional Experimental Journal
- `pipeline_api` - Views and Security-Definer Procedures for runtime/read-only Roles

This separation is not a stand-alone protection against superuser, but it reduces accidental border violations and allows for the granting of precise rights.

<a id="6-шифрование-данных"></a>

## 6. Data encryption

<a id="в-канале"></a>

### In the canal.

All traffic controller ⁇  PostgreSQL is encrypted with mTLS. PostgreSQL specifies that TLS protects password, queries and returned data: [PostgreSQL Encryption Options](https://www.postgresql.org/docs/current/encryption-options.html).

<a id="на-носителе"></a>

### On the carrier

- Data volume is encrypted to block/filesystem level with a separate KMS-managed key.
- WAL, snapshots, base backups and object-storage archives are encrypted with separate keys.
- backup key is not stored on DB node.
- Recover only in an isolated recovery environment.
- key rotation and a regular restore test are required.

Disk encryption protects the stolen/disabled media, but does not protect data from an attacker who already controls a running DB host with a mounted filesystem. This line is clearly marked in the threat model.

<a id="в-таблицах"></a>

### In the tables

Private signing keys, Kubernetes credentials, DB passwords and decrypted secret values are not stored in PostgreSQL. The database contains only `credential_ref`, public-key/certificate digest, key ID, evidence digest and status metadata.

Client-side envelope encryption is only used if a really sensitive payloads appear. The decryption key remains in KMS/client. `pgcrypto` does not protect against a completely compromised DB host, as plaintext and key may be present on the server during an operation; this is expressly stipulated by the PostgreSQL documentation.

<a id="7-транзакции-и-конкурентный-доступ"></a>

## 7. Transactions and competitive access

Critical procedures `admit_intent`, `reserve_attempt`, `commit_dispatch_marker`, `record_receipt`, `finalize_verification`, `advance_trust_epoch` are executed transactionally.

For the contested aggregate, the following shall be used:

- `SELECT ... FOR UPDATE` for a specific operation/effect/budget/trust-state;
- version columns and compare-and-set in `UPDATE ... WHERE state_version = $expected`
- partial unique indexes for one unresolved attempt and one active binding
- Append-only history in the same transaction as projection.
- database constraints/triggers as the last local barrier
- idempotency key with a unique index.

`SERIALIZABLE` can be applied to rare trust/lease operations. It is not possible to make all `SERIALIZABLE` requests without the retry protocol: PostgreSQL legitimately returns serialization failure, which the application is obliged to process.

<a id="8-writer-coordination"></a>

## 8. Writer coordination

PostgreSQL allows multiple processes to connect to the store, but thesis controller retains a single active mutation coordinator model. The database stores lease/fence token with a monotonous generation; the new controller receives it under a row lock.

The limitation of the guarantee remains the same:

> Lease /fence token restricts the writer to the available PostgreSQL, but is not a fencing token.
> The Kubernetes API server checks each mutation request.

Therefore, the old process after a network pause is still required to recheck lease, epoch, trust epoch, session identity and GuardDecision term immediately before dispatch. Even this test does not give a exactly-once external effect.

<a id="9-аудит-и-защита-от-удаления-следов"></a>

## 9. Audit and protection against trace removal

Inside PostgreSQL:

- transition/decision/receipt/evidence/compromise rows append-only;
- Runtime role does not have UPDATE/DELETE/TRUNCATE.
- The audit chain links `previous_hash → event_hash` events.
- Modification of projection and addition of audit event occur in a single transaction.
- All security changes include actor identity, reason, ticket/evidence and trust epoch.

The DB superuser/compromised host is not protected by internal triggers. For maximum insulation, audit events are exported asynchronously to an independent append-only/WORM sink. The loss of exports should not block a local transaction that has already begun, but should transfer the system to the degraded/attention state according to a given lag budget.

<a id="10-backup-recovery-и-наблюдаемость"></a>

## 10. Backup, recovery and observability

- encrypted base backup + continuous WAL archiving;
- fixed RPO/RTO;
- Automatic verification of backup checksum;
- Regularly restore drill;
- individual alerts for authentication failures, privilege changes, replication lag, disk/WAL pressure, backup age and audit-export lag;
- Logs do not contain SQL parameters with secrets.
- role monitoring only receives the system views required for metrics.

<a id="11-что-должно-быть-доказано-тестами"></a>

## 11. What needs to be proven by tests

1. From any network other than controller/backup/audit paths, a TCP connection is not possible.
2. Without a client certificate or with an incorrect CN/SAN, access is prohibited.
3. Controller cannot read CREATE/ALTER/DROP/TRUNCATE and cannot read credential material.
4. Reader cannot perform mutation.
5. Writer cannot change or delete the append-only audit row.
6. The compromised client certificate is revoked without reissue of the server identity.
7. Crash between reserve, dispatch marker and receipt is restored without blind retry.
8. Two competitive attempts do not exceed the budget and do not create two unresolved Attempt.
9. The old trust epoch deflects before the dispatch.
10. Backup is recoverable and restored store_uuid is failed closed.
11. Expired executor lease or replaced current epoch do not allow you to write a message marker.

<a id="12-научная-формулировка-выбора"></a>

## 12. Scientific formulation of choice

> PostgreSQL is used as an isolated transactional state and audit repository
> Recovery protocol. Network, role-playing and cryptographic isolation of the database reduces the likelihood
> The knowledge state does not eliminate the uncertainty of the external Kubernetes effect.
