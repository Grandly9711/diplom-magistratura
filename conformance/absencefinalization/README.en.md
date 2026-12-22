# Finalizing observed absence

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The controller reassesses the selected absence proof against the current request, target and time window. Its terminal record binds the attempt to that selection.

**How to interpret the result**

`reconciled_absent` describes the resource at the time of the read. Retrying requires separate evidence about the attempt’s historical effect.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [service.go · Details](../../internal/aprime/application/absencefinalization/service.go#L51)

Check or fixture · [check.py · main](check.py#L135)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/absencefinalization/check.py --help
```

<a id="record"></a>

<a id="qualified-observed-absence-finalization"></a>

## Qualified observed-absence finalization

Author implementation/self-review; general/independent audit remains deferred. The [profile](../../docs/wiki/records/handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.en.md) consumes a current `observed_current_absence/v1` selection and derives only `reconciled_absent` after actual signature/body verification inside terminal locks.

```sh
go build ./cmd/aprime-observation-finalize
aprime-observation-finalize /explicit/controller-config.json /explicit/request.json
```

Bootstrap is the existing strict Controller observation schema, with its own DB mTLS identity and externally pinned Witness trust. No Kube credential, Witness key or outcome signer is loaded. The closed Expected request contains CommandID, SelectionID, independently retained Work and current CAS Conditions. No caller chooses a terminal verdict.

Authorize re-verifies the selected exact signed response and work bindings. Its opaque Authorization owns retained template bytes. Finalize begins a new READ COMMITTED transaction, reloads and locks parents/Attempt/evidence/trust/current fence, repeats actual verification and compares the frozen binding. The recorded selection must still be the latest head, tied to the same round and original Attempt/Operation versions. Current coordinator epoch may differ from the historical Attempt epoch, but the caller must pin the current epoch.

Install `018_observed_absence_finalization.sql` after 017 only on an owned, quiescent store. It retains NO KEY UPDATE on Attempt throughout. Upgrading that lock after a queued issuer acquired FK KEY SHARE would recreate a deadlock. READ COMMITTED is required even for direct SQL calls. A current exact valid signature check is reused after application re-verification; otherwise the Controller assertion is recorded atomically. SQL labels are not cryptography.

The terminal transaction writes Attempt state/version, the existing transition journal, Operation projection, an immutable qualified absence record and the selected legacy proof together. A late proof failure rolls everything back, including a new signature check. Operation uses its existing projection; a one-effect observation of absence yields failed/ReconciledAbsent.

The 013 trigger permits only the exact new qualified reconciled_absent proof. Old raw collection finalize still refuses even with selection + real valid. Present fields_match, unknown incarnation, stale/newer evidence and altered CAS cannot produce this terminal authorization. No ResourceBinding/UID adoption, budget refund, hold release, same-Effect retry, Kube mutation or signed outcome follows. Current absence does not prove that no historical effect occurred.

Success prints a confirmed database receipt, not a trusted external attestation. Failed/lost COMMIT acknowledgement prints no receipt. Scoped stable-command lookup through `read_observed_absence_finalization` recovers historical proof metadata; missing does not prove an in-flight transaction failed. No automatic COMMIT or Effect retry is added. Future attestation consumers must re-verify the exact verdict-specific evidence; a Controller DB credential alone is not trust.

Run the owned cached ordinary Debian Docker profile without Alpine/downloads:

```sh
python3 -I -B conformance/absencefinalization/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/absencefinalization/mutate.py --output /new/evidence/mutations
```

Separate production processes and a conformance-only opaque-authorization driver exercise real Create/GET/signatures, old API refusal, forged valid/selection, pending/valid round changes, epoch/CAS/invalid-check changes, late proof rollback, queued issuer serialization, actual lost COMMIT completion and stable-ID recovery. The same SQL CAS oracle is executed with one guard removed, then the terminal transaction is rolled back and the function restored. Setup/build errors do not count as semantic RED. Actual audit and retained spend/hold are checked.

Create success/causality, owned Update/adoption, full FW-03/FW-04, external outcome attestation, observation budgets, current root distribution, clock health, scoped HA and database restore fencing remain open. This profile adds one qualified observed-absence verdict, not a general finalization or production acceptance.
