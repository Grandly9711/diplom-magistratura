# Qualified observed-absence terminal consumer

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.ru.md) · **English** · [简体中文](ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.zh-CN.md)

</details>

<a id="qualified-observed-absence-terminal-consumer"></a>

Author implementation/self-review under the owner's continuation instruction; general/independent audit remains deferred. This enables only the accepted reconciled_absent verdict, not Create success or historical failed_no_effect.

- A current selected observed_current_absence/v1 record is a reference, never authority by itself. The consumer re-verifies exact Witness bytes, retained work/body/context, latest round, current selection head, trust/freshness and Attempt/Operation/current-fence CAS at authorization and inside terminal locks.
- Only verifying -> reconciled_absent is permitted. Record, state version, existing transition journal, qualified proof and selected legacy proof commit together. The existing Operation projection derives its own verdict/code.
- Attempt uses NO KEY UPDATE throughout. No upgrade to UPDATE after an issuer acquired FK KEY SHARE is allowed; that inversion caused the earlier deadlock.
- A new 018 qualification row is created only in this controlled terminal path. The old collection finalizer continues to refuse unqualified v1 evidence; the collection trigger admits only the exact new reconciled_absent proof. Historical migration sources/packets remain unchanged.
- SQL checks metadata and a current recorded signature check. Actual external crypto is mandatory in the application callback. A compromised Controller DB credential does not create a trusted external outcome; attestation/other consumers must independently verify their verdict-specific proof.
- Current absence does not deny historical effect. Budgets/uses/holds remain conservatively retained; no same-Effect retry, ownership, UID adoption, Kube mutation or signed outcome is issued. External attestation remains a later slice.
- Stable command lookup recovers historical metadata after an uncertain COMMIT; no receipt/replay/missing read grants new permission. No automatic retry.

[Source document](../../../../handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.md)
