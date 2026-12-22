# Quiescent floor-authority restore and incarnation cutover

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-FLOOR-REINCARNATION.ru.md) · **English** · [简体中文](ADR-2026-11-08-FLOOR-REINCARNATION.zh-CN.md)

</details>

<a id="quiescent-floor-authority-restore-and-incarnation-cutover"></a>

This bounded continuation implements owner-assisted recovery from an older floor DB backup. Before restore the operator fences the source, retains the complete fixed enrollment set's exact current public heads and floors outside the DB and consumer rollback domains, and pins a fresh incarnation and transport authority. The retained floors are exact expected heads, not lower bounds. The external recovery inputs, operator, clock and transport-key custody remain trusted.

A dedicated tool exports with a read-only floor credential, prepares a complete plan using independent roots and exact external floors, then installs all heads in one READ COMMITTED transaction through a separate service/LOGIN/OID-scoped restore capability and an owner-provisioned exact plan-digest permit. A stolen restore credential cannot choose another seed. No candidate status flag substitutes for root crypto. Expired known deny can be restored as deny; no outcome/freshness/CI clearance is granted.

New SQL 002 adds a current-incarnation pointer and lock to every existing gateway. Cutover takes that row exclusively; normal operations hold it shared to COMMIT. It checks the expected old incarnation, complete fixed enrollment set, forward sequence/time/state, exact equal-sequence bytes, fresh writer/recovery LOGINs, and nonreused incarnation. It seeds the new scope with exact retained bytes and fresh LOGIN/OID grants, records an immutable cutover and atomically switches the pointer. Old scope, receipts and runtime credentials cannot advance the new one. Old history is retained. Runtime cannot invoke the restore API or reset identity.

A lost cutover COMMIT emits no receipt and is not automatically retried. A separate confirm operation requires the same exact prepared plan, committed cutover digest and current incarnation. It cannot replay or modify a cutover.

The restore operator must prevent old-primary access and rotate server/client transport credentials outside the backup before enabling clients. The live profile restores an actual logical pg_dump, fences the source database, uses a new CA/server SPKI and new LOGINs, and pins these independently. It does not claim automatic detection of an arbitrary physical rollback, unsafe dual-primary/HA, backup freshness discovery, root/key rotation or continuing network distribution. Restoring DB AND the independent recovery anchors/transport keys/config can still recreate the old world; this protocol cannot infer lost revocations from it. Historical SQL 001 and previous packets remain unchanged. One developer implements the change and performs self-review. The owner deferred the general audit.

[Source document](../../../../handoff/ADR-2026-11-08-FLOOR-REINCARNATION.md)
