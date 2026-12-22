# Cryptographic Model and Compromise private key

<details>
<summary>In other languages</summary>

[Русский](CRYPTOGRAPHY-KEY-COMPROMISE.md) · **English** · [简体中文](CRYPTOGRAPHY-KEY-COMPROMISE.zh-CN.md)

</details>

<a id="криптографическая-модель-и-компрометация-закрытого-ключа"></a>

TARGET-A' security extension. The document refers primarily to the signature key of OCI artifacts. The mTLS keys for PostgreSQL and Kubernetes have separate, shorter credential lifecycles, but use the same principle of immediate revocation and rotation.

<a id="1-непреодолимое-ограничение"></a>

## 1. An insurmountable limitation

If the attacker received a private key signer, the correct signature no longer proves who created it. A cryptographic algorithm cannot distinguish the owner of a key from an attacker using an exact copy of that key.

Therefore, the decision cannot be reduced to a re-check of the same signature. Required:

- revocation trusting the key;
- Restriction of the time window;
- Independent evidence of identity/provenance;
- inventory of all artifacts associated with the key;
- Re-authorization of already deployed digest;
- release of a new key or transition to short-lived keys.

Intentional transfer of private key to a third party is considered no less serious than theft: the event immediately receives the status of `confirmed`, and the beginning of the compromise window is taken no later than the first moment when the recipient could copy the key. “Take the key back” is not enough – a digital copy cannot be considered destroyed, so the previous key generation is no longer returned to `active`.

NIST refers to compromise recovery detection and notification, revocation, release of replacement key, account for affected information and audit actions: [NIST SP 800-57 Part 2 Rev. 1](https://csrc.nist.gov/pubs/sp/800/57/pt2/r1/final).

<a id="2-рекомендуемая-базовая-модель-подписания"></a>

## 2. Recommended baseline model for signature

For thesis scope, the identity-based/keyless signature of Sigstore is preferred:

1. CI receives a short-lived workload identity via OIDC.
2. Cosign creates an ephemeral key pair in memory.
3. Fulcio associates public key with a short identity certificate.
4. Signature, certificate and proof of inclusion are recorded in Rekor.
5. Pipeline-tool checks digest, issuer, subject/workflow identity, certificate validity, transparency proof and local trust policy.

The closed ephemeral key is not saved to PostgreSQL, Kubernetes Secret or the file system. Sigstore explicitly describes short-lived certificates, ephemeral keys, and append-only transparency log as reducing the long-lived key problem: [Sigstore security model](https://docs.sigstore.dev/about/security/), [Sigstore keyless overview](https://docs.sigstore.dev/cosign/signing/overview/).

Keyless does not eliminate CI/OIDC identity compromise. It reduces the time and scope of stolen key material, and transparency log makes suspicious signatures detectable. Monitoring logs are an essential part of the model.

If keyless is not available, let’s say KMS/HSM-backed key for which:

- private key is non-exportable.
- CI only gets the `sign` right, not the key read.
- Signing permission is short-lived and associated with workload identity;
- root key trust policy is stored offline;
- High-risk release requires independent threshold approval, such as 2-of-3.

Separation of roles and threshold signatures reduce the consequences of compromising a single key; this principle underlies TUF:[Survivable Key Compromise in Software Update Systems](https://theupdateframework.io/papers/survivable-key-compromise-ccs2010.pdf).

<a id="3-что-должна-проверять-artifactauthorization"></a>

## 3. What should ArtifactAuthorization check out?

The `signatureRef` line field from diagram No. 03 is not enough. The result of the test shall be invariant `ArtifactAuthorization` with the following references:

| field | Meaning. |
|---|---|
| `artifact_digest` | Precise OCI manifest digest |
| `signature_bundle_digest` | Digest full verification bundle |
| `signer_identity` | Expected CI/workload identity, not arbitrary string |
| `issuer` | OIDC issuer or PKI CA allowed |
| `key_id/certificate_fingerprint` | Identification of the used verification material |
| `signed_at/integrated_time` | Checked time of signature/inclusion in log |
| `transparency_log_entry` | Reference and digest inclusion proof |
| `trust_policy_id + version` | Exact version of the authorization rules |
| `trust_epoch` | Global version of the state of trust |
| `verdict` | allow, deny, quarantined or indeterminate |
| `evidence_id` | Immutable evidence of verification |
| `valid_until` | Limitation of the term of use of the decision |

Cosign connects signature payload with digest image and allows you to verify certificate identity and issuer: [Sigstore verification](https://docs.sigstore.dev/cosign/verifying/verify/).

<a id="4-trust-epoch"></a>

## 4. Trust epoch

Each change in key trust increases the monotonous `trust_epoch`.

- Adding/deleting signer identity;
- suspected or confirmed compromise;
- revocation certificate/key;
- Change of threshold;
- Replacement of root/intermediate material
- Changes to the Acceptable Signing Time Rule.

`ArtifactAuthorization`, `ActionPlan`, `GuardDecision` and `AuthorizedCommand` record the epoch in which they were created. Executor PEP, just before the network dispatch, compares the epoch of the command to the current epoch PostgreSQL. Discordance means abandonment to an external effect and new planning.

This closes the race: the key could have been revoked after the Guard decision, but before the Kubernetes request. trust epoch does not make external effect exactly-once and does not replace reconciliation.

<a id="5-протокол-при-подозрении-или-подтверждении-компрометации"></a>

## 5. Protocol in case of suspicion or confirmation of compromise

<a id="фаза-a--containment"></a>

### Phase A - containment

1. Write append-only `KeyCompromiseEvent` with `suspected_at`, `detected_at`, source evidence and an undefined lower bound compromise window.
2. Translate key/identity to `suspected` or `revoked`.
3. Atomically increase `trust_epoch` and publish a new immutable trust-policy version.
4. Disable new deployments immediately if authorization depends only on this key.
5. Disable unsent AuthorizedCommand from the old era.
6. Stop signing permission in CI/KMS/OIDC and revoke active credentials.

One specially authorized incident-responder is allowed for fail-closed containment. Returning the key or identity to `trusted` must require independent approval, such as 2-of-3, so that an attacker cannot restore trust with the same compromised channel.

<a id="фаза-b--определение-области-воздействия"></a>

### Phase B - Determination of the impact area

For `key_id`, signer identity and trust-policy version find:

- all `ArtifactSignatureEvidence`;
- all `ArtifactAuthorization`;
- all accepted intentions and plans with the appropriate artifact digest;
- all current `ResourceBinding` s deployed under these authorizations;
- All pending and indeterminate attempts.

If the reliable time of initiation of the compromise is not known, all signatures with this key are considered suspicious. You cannot automatically declare signatures “before detection” secure.

If there is a verifiable transparency timestamp and an independently established upper limit of compromise, the policy may separately allow a historical signature created before that border. Such a decision should be explicit, versioned and audited.

<a id="фаза-c--уже-работающие-workload"></a>

### Phase C – Workload already in operation

For each affected active binding:

1. perform read-only revalidation of the actual image digest
2. Transfer the binding to `quarantined` while the new authorization is not available.
3. prohibit automatic update/retry for this artifact digest;
4. If a previously approved digest with independent evidence is known, then offer rollback as the new Plan /Effect and hold the Guard again.
5. If known-good digest is missing, then `attention_required` is not automatically deleted.

key compromise should not automatically remove workload: deletion can increase damage and is itself an external effect. A safe automatic action is to block new mutations and set revalidation/quarantine..

<a id="фаза-d--восстановление-доверия"></a>

### Phase D: Restoring trust

1. Release a new identity/key generation; with long-lived key, it is in KMS/HSM as non-exportable.
2. Update the trust policy with an independent root/threshold approval.
3. Reassemble or independently verify known-good OCI digest.
4. Sign a new identity and get a new transparency proof.
5. Create a new `ArtifactAuthorization` with the new trust epoch.
6. Re-plan/redeploy is only available through regular Guard-constrained workflow.
7. Closing the incident only after considering all binding and pending attempts affected.

<a id="6-состояния-ключа"></a>

## 6. Key condition

| Status. | New installs | Workload already in operation |
|---|---|---|
| `active` | Permitted under policy | Normal control |
| `suspected` | Fail closed | Revalidation + quarantine |
| `revoked` | Banned. | Reauthorization is mandatory |
| `retired` | New signatures banned; old signatures banned by historical policy | It is permissible only with a verified time. |
| `destroyed` | Banned. | metadata key ID saved for audit |

<a id="7-разные-уровни-компрометации"></a>

## 7. Different levels of compromise

| What's compromised | Reaction |
|---|---|
| Artifact signing key | revocation signer, trust epoch++, revalidate affected digests |
| CI/OIDC workload identity | identity/issuer claims ban, CI credentials rotation, transparency log analysis |
| Trust-policy signing/root key | Emergency root rotation through pre-independent offline keys; full freeze deploy |
| PostgreSQL client mTLS key | revocation client certificate/CRL, stop DB role, new certificate and credential ref |
| PostgreSQL server TLS key | Server cert/key Rotation, pin/CA Update, Client Lockdown to Check-Full |
| Kubernetes client credential | revocation RBAC credential, session closure, capacity-scoped credentials re-creation |

<a id="8-необходимые-тесты"></a>

## 8. Tests required

1. Key becomes `suspected` between Guard allow and PEP dispatch - no mutation is sent.
2. The old AuthorizedCommand after `trust_epoch++` is deflected.
3. Artifact with mathematically correct signature revoked key receives denial.
4. The unknown compromise time key translates all associated authorization into quarantine.
5. Transparency evidence previously confirmed compromise boundary is processed only according to an explicitly defined historical policy.
6. One valid signer does not satisfy policy 2-of-3.
7. Re-trust is not possible through a compromised signer channel.
8. Active bindings are listed in key/identity without bypassing or full external scanning.
9. Automatic rollback does not run without independently authorized known-good digest.
10. PostgreSQL does not have private signing keys and plaintext credentials.

<a id="9-граница-научного-утверждения"></a>

## 9. The Boundary of Scientific Confirmation

The work may state that the protocol limits the effects of detected compromise, revokes old permissions, and provides traceable revalidation. It should not claim to be able to identify theft of a key by signature alone or to ensure that all malicious signatures are identified before an independent signal of compromise appears.
