# Typed observed-absence proposal and transactional selection profile

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OBSERVATION-SELECTION.ru.md) · **English** · [简体中文](ADR-2026-11-08-OBSERVATION-SELECTION.zh-CN.md)

</details>

<a id="typed-observed-absence-proposal-and-transactional-selection-profile"></a>

Author implementation/self-review under the owner's continuation instruction; general/independent audit remains deferred. Extends the matching prerequisite without weakening the existing collection-profile terminal prohibition.

- Prepare authenticates the independently retained target/template, actual signed response and latest issued challenge. Only current absence produces the opaque `observed_current_absence/v1` proposal; present fields_match never creates one.
- Record repeats verification under the same database transaction that locks admitted parents, Attempt, selected evidence, current fence/epoch and trust. Expected Attempt/Operation versions, current coordinator epoch, latest round and selection version are CAS pins. Newer pending/invalid data blocks recording.
- SQL records immutable selection metadata and atomically advances a separate per-Attempt selection head. It does not alter Attempt/Operation state, consume budgets, release holds, bind a UID or issue an external outcome. Its assertions are not cryptography; future consumers must re-verify the exact Witness bytes.
- The current coordinator epoch is distinct from the historical Attempt epoch. Existing single-store global fence/lease semantics are retained; scoped reconciliation ownership/HA and database-restore fencing remain open.
- Stable selection ID permits read-only recovery after an uncertain COMMIT. Metadata reads are historical only; neither missing results nor replay grant retry permission. No automatic COMMIT or Effect retry is added.
- The next terminal writer must repeat currentness/selection/CAS and use a verdict-specific proof. The 013 collection finalization barrier stays intact; Create causality/success/ResourceBinding do not follow from this record.

[Source document](../../../../handoff/ADR-2026-11-08-OBSERVATION-SELECTION.md)
