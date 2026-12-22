# Observed-absence outcome preparation profile

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-OUTCOME-PREPARATION.ru.md) · **English** · [简体中文](ADR-2026-11-08-OUTCOME-PREPARATION.zh-CN.md)

</details>

<a id="observed-absence-outcome-preparation-profile"></a>

Author implementation/self-review under the owner's continuation instruction. General/independent audit remains deferred. This is a bounded precursor to the accepted [attestation ADR](ADR-2026-09-29-ATTESTATION-INTEROP.en.md), not its completion.

<a id="implemented-boundary"></a>

## Implemented boundary

- Prepare only the qualified `reconciled_absent` verdict from 018. Caller supplies independently retained authenticated CI/intake context, exact Create template, work/plan IDs/digests, finalization command ID and terminal versions. Copying these fields from the candidate DB proof is not a trusted bootstrap procedure.
- New 019 is a scoped Controller RC reader. Resolve the immutable qualified row, matching terminal journal/selected legacy proof, current selection head/latest round, exact retained body and admitted request. Parent -> Attempt -> evidence -> key/trust/store locks follow existing order. All locks end with the read; the returned snapshot grants no future signing or mutation permission.
- A terminal DB row and its recorded valid check never replace actual crypto. Application re-verifies the exact Witness DSSE bytes, complete challenge and current externally pinned key/bundle/epoch, DB receipt/challenge freshness, response body/digest, full selected binding and terminal time. A later invalid check, unavailable trust, expiry, different CI context/plan/target or actual signature failure returns no preparation.
- The codec validates the exact Create template against the retained immutable artifact digest before placing that digest in `subject`. Resource presence is explicitly absent, with no invented UID. `effectHistory` remains `unknown`.
- Output is unsigned in-toto Statement/v1 with a **preparation-only** predicate: `https://example.invalid/aprime/outcome-preparation/observed-absence/v1`. This local identifier is versioned; it is not a registered/published external VerifiedOutcomeAttestation vocabulary. Its JSON Schema and golden bytes ship with this profile. The predicate embeds exact public Witness payload/envelope, response, receipt/window and qualified proof references for the next consumer.
- The payload contains fixed terminal/receipt/challenge times, not verification wall time. Repeated successful reads of this same proof produce the same bytes and SHA-256 digest while the proof remains current and fresh.

<a id="deliberately-separate-gates"></a>

## Deliberately separate gates

There is no KMS, `outcome_attestation` key/bundle/epoch, DSSE outcome envelope, publish/CI-success API, persistent statement freeze or one-attestation-per-Attempt table. The production command labels its wrapper `unsigned: true`. Do not sign this preparation predicate and call it VerifiedOutcomeAttestation.

The next signing slice must re-verify verdict-specific proof and retained CI context at its use site, define the separate outcome authority and full predicate, persist the exact accepted Statement bytes once before KMS Sign, retain identical bytes across KMS errors/uncertain replies, and accept one verified envelope per Attempt. A saved draft/digest or old read is not a signing capability. Offline verification/publication/revocation distribution need their own acceptance tests.

Freshness is conservative: preparation is allowed only while the selected proof is still fresh **at the new read**, not merely because it once finalized. Once expired, a historical completion can still be read through its existing metadata API; this new profile emits no statement. Historical attestation after expiry is not defined here.

No terminal transition, new observation, ownership/adoption, retry, hold release, budget refund or Kubernetes call is performed by preparation. Historical SQL sources 001–018 and evidence packets are preserved. The read does not depend on a live coordinator lease after terminal completion and introduces no HA/restore or clock-health guarantee.

Format references: [Statement/v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) and [envelope layer](https://github.com/in-toto/attestation/blob/main/spec/v1/envelope.md). Using their container format is not evidence of Archivista/Chainloop compatibility.

[Source document](../../../../handoff/ADR-2026-11-08-OUTCOME-PREPARATION.md)
