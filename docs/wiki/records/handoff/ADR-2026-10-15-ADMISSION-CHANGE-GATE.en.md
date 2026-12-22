# ADR: PostgreSQL dispatch gate and scheduled admission change

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-10-15-ADMISSION-CHANGE-GATE.ru.md) · **English** · [简体中文](ADR-2026-10-15-ADMISSION-CHANGE-GATE.zh-CN.md)

</details>

<a id="adr-postgresql-dispatch-gate-и-плановая-смена-admission"></a>

Date: 15.10.2026. Status: **adopted by the owner for TARGET A′; not implemented**. `333f2d4` database and documenting the protocol to the contract. 5.7. The Owner accepted the proposed procedure after discussing options, pause limits and availability limitations in UNKNOWN.

<a id="принятое-решение"></a>

## Decision taken

The first profile uses **Send a message gate to the authoritative PostgreSQL store** to stop new secure shipments. For a scheduled change, admission is taken by [protocol ed. 5](../../../../handoff/ARCHIVE.en.md#b3-admission-change-protocol-implementation-2026-10-15.md): close the gate, obtain sufficient completion of the entire late-set and continuity basis of P0, change and qualify P1, then separately allow renewal.

It is the adoption of a target mechanism and procedure, including the described loss of availability. It is **does not accept the actual basis of stability.** for B3, does not create issuer/verifier and does not mean passing gates.

<a id="механизм-паузы"></a>

### Pause mechanism

- Gate is stored sustainably in PostgreSQL, with a version/era and a proven area. All Controller /Executor replicas use one authoritative coordination procedure. Local worker setting does not replace this state.
- The resolution of the new marker/dispatch record is verified in the same transaction as the record, together with the current scope/claim/epoch/CAS. Closed gate prohibits such recording; started earlier B3 release also checks gate at commit. Executor Repeats Use-Site Testing Before I/O.
- The closure is experiencing restart and worker change. The old command/version does not receive a new right to send after reopen; the new cycle allowed requires its Plan /Effect/Guard and marker according to the current rules.
- The area of the first procedure is **all areas of A′ of one verified cluster**. It is a coordinated barrier over its ControlDomain/Placement, not a global singleton line for all clusters. Monitoring and evidence collection can continue with the gate closed.

<a id="порядок-смены-admission"></a>

### Change of admission procedure

1. Close the new marker/dispatch and B3 releases in all affected areas.
2. Install full late-set, including post-PEP queries, /released terminal Attempt without sufficient completion proof, and other stored old requests.
3. Check the **both** base: completion of each physical request and continuity of effective P0 from early marker to Drained. Only together they allow the usual drain certificate.
4. While the gate is closed, change the profile and qualify final P1 for each valid backend/route, with AR-02/K18 rules and other readiness gates.
5. Perform a separate permissible transition of the renewal according to the current version. The certificate itself does not exempt hold and does not allow retry. Enabling B3 requires you to go through all of its gates yourself.

The PostgreSQL gate coordinates future A′ operations. It does not revoke a request that has already passed PEP, nor does it protect Kubernetes API from its late application. Such a request is retained in the late-set until a sufficient reason for completion.

<a id="принятая-цена-доступности-и-границы"></a>

## Accepted Availability Price and Boundaries

If there is no completion proof for at least one potentially late request, the scheduled change of admission through this procedure is blocked for all areas of the A′ cluster. In the first profile **no** automatic release by timeout, expiration lease, stop worker, revocation RBAC or current snapshot Witness. If it is impossible to obtain proof, the lock can be unlimited.

The platform can urgently change the profile with its rights; this is an incident on the accepted K19: SuspendedUntrusted, closed dispatch/B3, hold retention and no auto-open. For the affected interval, the previous safety is not approved. Recovery C5/Q6 remains a separate protocol.

Executor shutdown is permissible as an operational measure in addition to gate. Separate write gateway, stop area narrowing, late-set interoperable change and independent stop/fencing proof are future solutions. K17 remains delayed. K15 /AR-02, K16, K18 and K19 are not weakened.

<a id="основание-и-незакрытая-приёмка"></a>

## Basis and unclosed acceptance

The solution complies with [ADR scaling](ADR-2026-09-29-GITOPS-SCALE.en.md): authoritative PostgreSQL, scoped keys, multiple worker, epoch/CAS and marker to I/O. Clarifies the accepted requirements of [contract ed. 5.7](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) and the candidate procedure considered by both parties. The contract and the requirements of the reviewer in this section remain valid.

Open: specific port/SQL schema and grants, real barrier serialization, independent B09 proofs/verifiers, profile/route trust, clock contract B13, platform/runtime enforcement and recovery. Neither DB-field `valid` nor matching fingerprint are accepted instead of a self-sufficient base.

AC-01...15, CT-01...07 and B3-01...14 – **NOT RUN** for this implementation. B3 is off. The next safe cut is the scoped gate/store boundary specification and negative close-versus-marker, stale epoch and restart cases; model checks are then accounted for separately from actual PostgreSQL/PEP/API gates.

Accurate fixation of the solution and documentary checks - [handoff](../../../../handoff/ARCHIVE.en.md#handoff-implementation-postgresql-dispatch-gate-2026-10-15.md).

[Source document](../../../../handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.md)
