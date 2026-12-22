# Offline root and constrained deny publisher — proposed decision

<details>
<summary>In other languages</summary>

[Русский](PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.ru.md) · **English** · [简体中文](PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.zh-CN.md)

</details>

<a id="offline-root-and-constrained-deny-publisher--proposed-decision"></a>

Status: **OPEN DESIGN / NOT IMPLEMENTED / NOT ACCEPTED**. Slice6 of the security task. The existing bounded profile remains honestly described as **file-root custody by a trusted operator**. Root-holder compromise is not contained by a local `SignState` status check. No existing signed v1 type, consumer, bundle or checkpoint is silently changed by this proposal.

<a id="current-capabilities-and-evidence-boundary"></a>

## Current capabilities and evidence boundary

`bootstrap/truststatepublish` explicitly loads a PKCS8 Ed25519 root and copies it into the one-shot signer. RCE in that process can use the root outside the honest deny-only function. This is not proof that every consumer will accept arbitrary root-signed bytes: independent pins, context and sticky deny still apply.

The reviewed composition and owned live fixtures separate these mounts:

| Runtime | Required private material | Root private key allowed? |
|---|---|---|
| Current one-shot publisher | Its domain root file and its own publisher DB mTLS key | Yes, explicitly trusted file-root profile |
| Public feed | Feed server TLS key; enrolled reader CA/SPKI are public | No |
| Consumer/floor client | Its own feed/floor client TLS keys; public root/bundle/state pins and checkpoint | No |
| Controller | Its DB TLS key and public trust/policy inputs | No |
| Witness | Its own Witness signing key, read-only Kubernetes and Witness DB identities | No; Witness key is a separate delegated capability |
| Outcome runtime signer | Narrow KMS token/mTLS and its own DB TLS identity; public authority roots | No; outcome private key stays with the qualified provider |

Separate configurations/directories/container mounts are observed capability separation in the lab. They do not prove independent hosts/administrators or contain host-root compromise. Production topology, mount inventory and effective credential rights require their own deployment qualification. No broader RCE isolation result is inferred from DB-credential-only negative tests.

The focused [source/recorded-mount inventory](../../../../handoff/ARCHIVE.en.md#root-custody-inventory-2026-11-09.md) and hash-bound JSON identify the exact coverage. Earlier feed/consumer evidence was read-only; current023 outcome regression supplied the newer signing path.

<a id="selected-future-contract"></a>

## Selected future contract

Keep each root offline, per trust domain. Root ceremony signs an exact `aprime-deny-publisher-delegation/v1` statement containing:

- RootDomainID, DelegationID, monotonically increasing revision/epoch and status;
- purpose exactly `deny_state_publication`, one ScopeID/StreamID and one existing subject purpose/key/key-digest/enrolled-bundle-digest;
- online Ed25519 public key/digest, algorithm and audience exactly identifying the deny-state v2 verifier;
- allowed statuses exactly `suspected` and `revoked`, maximum event lifetime30s, delegation validity at most24h, and explicit issuance/expiry times.

No wildcards, keyid-based key discovery, active-state issuance, root/bundle/key enrollment, scope extension or credential minting is delegated. Active enrollment and replacement keys require the offline root ceremony. A database mirror is not the root authority. Unknown fields/profile/version are refused.

Online output is a **new** `aprime-deny-state/v2` payload/type, binding delegation ID/revision/digest, exact enrolled subject/context, status, epoch/revision, SourceEventDigest and immutable event-time expiry. It uses exact versioned bytes and DSSE PAE; no v1 reinterpretation, unsigned context or algorithm negotiation. The lifetime is bounded by event time+30s and delegation expiry. Re-sign/replay cannot refresh a stale event. SourceEventDigest commits to supplied source bytes; it is not proof of a specific SecurityOperator's identity unless a separately qualified event signature/authority is verified. Current v1 Source is unsigned provenance and remains so.

<a id="independent-enforcement-and-key-placement"></a>

## Independent enforcement and key placement

The online publisher has only its outbox-read identity and a scoped invocation credential. It holds neither root nor online private key. A separate policy signer holds a nonexportable online key and the independent read/policy capability. Its request is `PublishDeny(StreamID, Revision)`, never arbitrary bytes or Sign. It independently retrieves the current frozen event, verifies delegation/current pins and exact scope/key/purpose/status/time/revision, then serializes and signs the exact allowed payload itself. Missing/currentness ambiguity refuses signing.

The signing boundary needs separate authentication, deployment/admin control, policy state and audit. It cannot rely on publisher-provided SQL labels, JSON validation results or an unconstrained HSM `Sign` permission. A provider exposing arbitrary signing directly to the publisher does not meet this design, even if the key is nonexportable. Its actual Ed25519/DSSE/provider semantics must be qualified before enrollment; provider presence alone is not evidence.

Every consumer independently verifies the offline root's delegation signature, current delegation status/floor and context, the exact online signature, and the deny-only semantic restrictions. This remains mandatory even when the policy signer is honest. A compromised online key can cause denial within its delegated scope; cryptographically valid active/foreign-purpose/foreign-key documents still fail consumer policy. Publisher, signer and HSM compromise are separate threats.

<a id="revocation-rotation-and-migration"></a>

## Revocation, rotation and migration

Offline root signs delegation revocation/rotation with a higher revision/epoch. Consumers retain independent monotonic delegation and subject-state floors, reject equal-revision forks and keep subject deny sticky. A new delegated key does not clear an existing subject deny, replace a root or activate a subject. Revoked is absorbing for that enrolled subject: neither signer nor consumer may downgrade it to suspected, including after delegation rotation or checkpoint copy. Revoked keys/old delegations cannot be resurrected by a restored publisher/DB. Root changes require a separately reviewed out-of-band ceremony and external anchor/checkpoint cutover; they are not an online publisher API.

Distribution/availability is explicit: already distributed valid bytes can remain usable until their bounded expiry; revocation is not instantaneous worldwide. Policy signer stop/revoke closes new invocation immediately at that boundary; consumer assurance requires current delegation status/floor and time. Missing, expired or forked status refuses use. No recurring refresh/longer TTL is smuggled in to improve availability.

Migration is opt-in to the new verifier and independent delegation-floor contract. Old v1 file-root consumers retain their exact semantics and limitations. A new publisher output is not accepted by an old decoder. Root files are removed from online runtime only after the offline/delegated path passes its own acceptance; no existing key or production credential is rotated by this documentation.

<a id="threat-and-acceptance-matrix"></a>

## Threat and acceptance matrix

All future-protocol rows are **NOT RUN**. Current source/fixture capability separation is distinct from qualification of this proposal.

| Scenario | Required result |
|---|---|
| Valid current delegated deny for exact enrolled subject | Independent signer and consumer accept exact bytes; no activation capability |
| Correct online signature over active, foreign scope/key/purpose/bundle or extra fields | Consumer refuses each on semantics, independently of publisher/signer validation |
| Publisher RCE/DB credential theft, arbitrary Sign request | No raw Sign/root/key access; policy signer refuses; consumer rejects any out-of-profile signed output |
| Online key theft or signer compromise | Denial/DoS within delegation is acknowledged; no active/foreign-context acceptance |
| Replayed event, later signature, expired or rotated delegation | No refreshed lifetime or rollback; old/forked revisions refused |
| Revoke delegation, restore publisher/primary/checkpoint copy | Current independent floor/status blocks old authority; unsupported floor restore stays closed |
| Inspect effective process mounts/env/provider ACLs | Root absent from feed/consumer/Controller/Witness/outcome/publisher; narrow signer invocation and provider rights verified |
| Remove consumer purpose/status/context check individually | Correctly signed prohibited fixture becomes a named RED; restored verifier returns GREEN |
| Offline root compromise or common host-root/admin compromise | Explicitly outside the claimed containment domain; re-enrollment/rotation required |

Implementation requires owner approval, new versioned schemas/codec/ports, independent signer/verifier and floor tests, live provider/mount checks and a documented deployment trust-domain topology. Until then, root custody remains an open release/design gate and file-root compromise remains an explicit limitation.

[Source document](../../../../handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md)
