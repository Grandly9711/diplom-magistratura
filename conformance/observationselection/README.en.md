# Selecting witness evidence

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The service selects an eligible observation from inspected candidates and stores a proposal for one attempt. Subsequent readers can identify that exact selection.

**How to interpret the result**

Use the selection version on reread. A finalizer performs its own checks before deciding terminal state.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · Details](../../internal/aprime/application/observationselection/service.go#L71)

Check or fixture · [check.py · main](check.py#L207)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/observationselection/check.py --help
```

<a id="record"></a>

<a id="typed-observed-absence-selection-and-cas"></a>

## Typed observed-absence selection and CAS

Author implementation/self-review; general/independent audit remains deferred. The [implementation profile](../../docs/wiki/records/handoff/ADR-2026-11-08-OBSERVATION-SELECTION.en.md) extends inspection with a durable nonterminal proposal record. The existing collection finalization prohibition is preserved.

```sh
go build ./cmd/aprime-observation-select
aprime-observation-select /explicit/controller-config.json /explicit/selection.json
```

Controller bootstrap is the existing strict observation schema: its own DB mTLS credential and externally pinned Witness trust, without a Witness signing key or Kube credential. The separate closed selection request schema is `application/observationselection.Expected`: stable SelectionID, independently retained Work from observationmatch, and Conditions (Attempt state/version, Operation version, current FenceEpoch and previous SelectionVersion).

Prepare authenticates actual signature/body/context/freshness and returns an opaque in-memory proposal only for `observed_current_absence/v1`. Present facts, including fields_match/unbound, cannot mint it. Caller mutation cannot change the retained template, and a public Details value is not a recording capability.

Record begins a fresh READ COMMITTED transaction, loads locked current evidence and repeats the same signature/body assessment. Its exact binding must equal the frozen proposal; even a newer valid absence cannot silently replace it. SQL repeats metadata CAS, exact latest IDs/digests, freshness and active key, trust/fence/lease checks immediately before writing. A DB valid label never substitutes for actual application verification; an invalid check refuses. The SQL gateway also rejects REPEATABLE READ/SERIALIZABLE instead of selecting an older transaction snapshot; READ COMMITTED is an explicit protocol requirement.

Install `017_observation_selection.sql` after 016 on an explicitly owned, quiescent store. Parent locks use the existing admitted head → Operation → plan order, then Attempt NO KEY UPDATE → evidence UPDATE → key/trust/store/fence/epoch SHARE. New challenge issuance waits on the same Attempt lock; it is compatible with the INSERT's FK KEY SHARE. The transaction records an immutable selection event and advances one per-Attempt head atomically. Two proposals prepared at the same selection version cannot both record. Current FenceEpoch is distinct from the historical Attempt epoch in the signed challenge.

No Attempt/Operation verdict, ResourceBinding, hold release, budget debit, Kube mutation, retry or attestation is produced. This is selection metadata: future terminal consumers must re-verify the bytes and repeat selection/currentness/CAS. The 013 collection-only finalization barrier remains intact even when selection metadata and a real valid signature check both exist.

Failed/lost COMMIT acknowledgements return an error without a receipt; the adapter never retries. `pipeline_api.read_observation_selection(stable_id)` and Store.ReadSelection provide scoped historical metadata recovery. A missing read does not prove an in-flight commit failed. Successful recovery does not make an old selection currently usable; later rounds/epochs/trust changes may supersede it.

Run cached ordinary Debian Docker profiles, without Alpine/downloads:

```sh
python3 -I -B conformance/observationselection/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/observationselection/mutate.py --output /new/evidence/mutations
```

The live profile uses real signed Executor Create and Witness GET, separate Controller production processes, and explicit stdin pauses in a conformance-only driver retaining opaque proposals. It checks newer pending/invalid/valid rounds, forged valid, concurrent CAS, epoch/state changes, late write rollback, queued issuance, actual lost COMMIT completion and scoped metadata recovery. It also calls the same SQL CAS refusal oracle with one clause removed, then rolls that transaction back and restores the function. Build/setup errors never count as RED.

Global fence/lease remains the existing historical profile, not scoped HA or database restore protection. Clock health/current root distribution, observation budget scheduling and the terminal proof consumer remain open. Current absence still means unknown historical effect; no Create causality follows from a match.
