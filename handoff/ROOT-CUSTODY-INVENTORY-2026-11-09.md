# Focused root-key capability inventory

Scope: current source composition and recorded **owned lab** mounts, not a new
general audit, production deployment inventory or RCE experiment. Exact source
and immutable-report hashes plus observed mount destinations/directory labels are
in [inventory JSON](ROOT-CUSTODY-INVENTORY-2026-11-09.json). The earlier delivery
packet was read-only; no historical report, hash or success state was rewritten.

| Component | Required mounts / source boundary | Root-private result |
|---|---|---|
| Publisher | `bootstrap/truststatepublish.Run` explicitly loads RootPrivateKey; dedicated publisher DB client and stream output | Root private **present by design** in file-root profile; arbitrary signing after publisher compromise is not contained |
| Feed | `bootstrap/truststatedelivery` feed config: public Directory + explicit transport TLS; recorded `/feed`, `/state` readonly, `/binary` readonly | No publisher signing root, DB/floor/KMS client or publisher role in this composition; only own server TLS private key |
| Consumer/floor client | Recorded `/public`, narrow `/authority`, own `/feed` client identity and writable `/checkpoint` | Public root/delegation/state inputs, own mTLS keys; no publisher root private key |
| Controller | `bootstrap/observation.Run` rejects Witness signing/mutation authority on Controller path; dedicated client folder | Public trust roots/policy plus own DB key, no root-private or Witness signer capability |
| Witness | Separate Witness client folder/signing key and read-only Kubernetes/DB identity | Its own Witness private key, not a trust root; independent public root verification |
| Outcome signer | `bootstrap/observation/sign.go`, dedicated signer folder and narrow KMS token/mTLS; fixture asserts only db.key/kms.key | No root or outcome private key; nonexportable outcome key stays with the tested UBI provider |

The newer023 live regression rechecked actual finalization/freeze/outcome-sign
paths and their existing runtime key-folder assertions. Feed/consumer recorded
mounts come from the already accepted `live-qualified` delivery run and their
explicit source preparation; these were not newly redeployed here. Directory
names alone do not prove contents. The claim combines recorded mounts with the
reviewed allowlist construction/assertions, and remains limited to those lab
inputs and trusted provisioning. Reused/overbroad real deployment mounts or
deliberate root/TLS-key reuse are not ruled out for an uninspected installation.

All these containers can share a thesis host/admin. Capability separation is not
proof of physical trust-domain independence or host-root containment. The selected
[offline-root/delegated-signer proposal](PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md)
therefore remains an open design/release gate. It constrains purpose/scope/status
at independent signer and consumer boundaries; unconstrained HSM Sign is not
treated as a deny-only policy proof. No current key/profile was rotated or changed.
