# Unsigned observed-absence outcome preparation

Production `aprime-outcome-prepare <controller-config.json> <retained-request.json>`
reads one qualified terminal proof through new operationstore 019, re-verifies
actual Witness bytes and retained CI/work context, and emits a bounded wrapper:

```json
{"unsigned":true,"payloadType":"application/vnd.in-toto+json","predicateType":"https://example.invalid/aprime/outcome-preparation/observed-absence/v1","digest":"sha256:…","statement":{"_type":"https://in-toto.io/Statement/v1","subject":[{"name":"oci-artifact","digest":{"sha256":"…"}}],"predicateType":"https://example.invalid/aprime/outcome-preparation/observed-absence/v1","predicate":{}}}
```

The abbreviated predicate above is illustrative. The exact profile is in
[`statement.schema.json`](statement.schema.json); deterministic golden bytes are
[`../observationmatch/testdata/absence-statement.json`](../observationmatch/testdata/absence-statement.json).
The wrapper digest covers the exact inner Statement bytes, without trailing LF.
The codec uses bounded typed JSON, canonical base64 and UTC RFC3339Nano times.
This is deterministic serialization for this profile, not a general JCS codec.
There is no verification-time field in the Statement.

The retained request is `outcomepreparation.Expected`: `FinalizationID`, `PlanID`,
`PlanDigest`, `AttemptVersion`, `OperationVersion`, full authenticated intake
`Context`, and `Work` from observation matching. Context and IDs/digests must be
retained independently before evaluating the candidate proof. Bootstrap restores
the JSON-omitted `Context.Intent.Template` from `Work.Template` (base64). A DB
read cannot establish the authority of a request copied from that same DB.

Use separate explicit Controller mTLS configuration and externally digest-pinned,
root-signed Witness trust, as in observation matching. Kube/Witness credentials
are rejected. Request parsing refuses unknown fields, case aliases, duplicates,
null and invalid Unicode before opening the DB connection. No signer or automatic
network fetch/fallback is present. Error produces no statement. A successful
wrapper is unsigned preparation data, never CI success.

New 019 is a read API, with existing scoped LOGIN/OID authorization and RC locks.
It does not relax the nonterminal phase guards in 013/016 or write terminal state.
It requires the exact qualified/legacy/journal/selected-head/latest-round linkage,
active current trust/check and fresh selected proof. Actual signature/body/context
verification is performed separately by Go, including when valid/terminal
metadata has been fabricated through otherwise allowed DB APIs.

Run with cached ordinary Debian Docker, not Alpine:

```sh
python3 -I -B conformance/outcomepreparation/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/outcomepreparation/mutate.py --output /new/evidence/mutations
```

Output directories must not exist. The live profile owns disposable PG/kind and
per-process keys/certificates. It exercises actual signed Executor Create,
independent exact Witness 404, selection/qualified finalization, production
preparation/repeat, wrong CI/plan/Attempt/target/versions, unsupported isolation,
runtime role/scope/OID refusal, write-once valid check, actual key revocation and forged terminal metadata with an
actual signature by an unrelated issuer. It preserves public bytes, SQL/runtime
transcripts, cluster audit and cleanup; no private key or kubeconfig is evidence.
Mutants must fail the named Go assertions; build/setup failure does not count.

Only observed current absence is supported. No UID, historical NO_EFFECT,
success/causality, ResourceBinding, same-Effect retry, budget refund or hold release
is derived. Workloads have replicas=0 and no Pods. KMS/DSSE outcome publication,
separate outcome authority, persistent frozen bytes, final attestation schema and
offline verifier remain separate gates. A future signing consumer must freshly
verify the proof/context, freeze exact bytes before Sign and qualify its envelope;
it must not trust this wrapper, its digest or a historical snapshot as permission.

[Author profile and limits](../../handoff/ADR-2026-11-08-OUTCOME-PREPARATION.md).
