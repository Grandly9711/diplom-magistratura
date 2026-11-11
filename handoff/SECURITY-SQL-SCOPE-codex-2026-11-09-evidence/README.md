# SQL signature-result scope — 9 November 2026

Code: reproducer `72826219`, fix `8f2eb736` (new023, historical001–022 unchanged).
Solo implementation/self-review; general audit deferred. PostgreSQL18.6 Debian
imageID `8bca9649e52d…`; actual KMS regression also uses pinned Go/Debian, kind1.37
and UBI OpenBao2.7.2. No user database, credentials or production cluster involved.

## Observed outcomes

- `baseline-03` is a semantic **FAIL**, with cleanup/source pins true: full001–022,
  two legitimate registered A/B Controllers, each own unverifiable positive;
  A writes invalid for B under another bundle with SQLSTATE00000. Named oracle:
  `foreign-signature-result-accepted: a->b`. This confirms SQL-01 at runtime.
- `green-03` and all three green phases of `controls-02` pass6 own results and35
  expected denials. The full ledger, selections, Attempts and Operations remain
  byte-equivalent after every denied call. Matrices include A/B valid/invalid/
  unverifiable with current/foreign bundles; nested definer; SET ROLE; unknown,
  wrong-purpose, deleted and recreated-OID LOGIN; retained direct/default helper
  ACLs; own write-once and permanent-invalid policy. Effective ACL/default/member/
  SET ROLE/current registry inventories are stored in each report.
- `controls-02` enforces **GREEN → named RED → restored GREEN** separately for
  removal of plan-scope equality and regrant of retained-helper EXECUTE. The
  latter uses the original synthetic direct LOGIN already having schema USAGE.
  Every phase cleans its own fresh networkless DB; source pins stay unchanged.
- `live-01` adds022/023 after the unchanged outcome-sign suite's setup and runs
  all its real23 cases: kind/Witness/Controller selection, qualified absence
  finalization, freeze and KMS signing.13 envelopes, actual independent OpenSSL
  verification, expiry, scope/OID, budget, lost replies, concurrency, revocation
  and no-extra-Kubernetes-I/O assertions pass. Cleanup/source pins are true.

SQL scope fixtures explicitly use authorizer/Witness metadata, not actual crypto
or Kubernetes observations. They call real contextual release/intake/Guard and
bound evidence APIs with different real LOGINs. The separate live regression
supplies actual signatures/observations and exercises nested finalizer behavior.
Current_user/definer ownership never substitutes for SESSION_USER/pinned OID.

## Preserved failures and corrections

`baseline-01` used a composite response as nonce; its wrapper called nonexistent
`close` instead of `down`. Both setup and cleanup statuses remain failures in the
original report. The exact owned container was then removed. Its anonymous volume
was later identified read-only by two exact random Intent/Plan UUIDs from that
run's WAL and removed; the completed follow-up is recorded without rewriting the
failed report. No unrelated volumes were removed. The early manual-cleanup note's
ambiguous field is superseded by the explicit hash-bound cleanup follow-ups.

`baseline-02` reused a synthetic envelope violating existing authorizer uniqueness.
`green-01` incorrectly assumed evidence had attempt_id (the actual binding is via
Request); `green-02` reused an existing immutable target identity. The fixture now
uses separate legal target/envelope identities and the actual schema relationship.
These were setup failures, never scope denials or claimed fixes to old invariants.

`controls-01` correctly fails its parent acceptance: regranting EXECUTE to a LOGIN
without schema USAGE still denies the call. This was **not** counted as a mutant
detection. `controls-02` uses the already-USAGE direct-grant attacker and requires
actual forbidden helper success plus restored full green. No product right,
TTL/budget, negative assertion or permanent-invalid rule was weakened.

## Reproduction and adoption

```sh
python3 -I -B conformance/signaturescope/check.py --output /tmp/new-scope-green
python3 -I -B conformance/signaturescope/check_controls.py --output /tmp/new-scope-controls
python3 -I -B conformance/signaturescope/check_live.py \
  --output /tmp/new-scope-live --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl
```

Only fresh owned stands/new output directories are accepted. Public caches are
preprovisioned under ignored `tmp/security-tools/`; live private PKI lives in0700
temporary workspace directories and is removed. The wrapper remaps lost historical
`/tmp` cache paths without changing test cases, TTLs, resource/authority budgets.

Install023 quiescently after022 as trusted owner. Explicit operator registration
of each Controller purpose/scope/current role OID is required; the migration does
not assign scopes from group membership. Existing unregistered broad callers now
refuse intentionally. Private historical function and new guard have owner-only
EXECUTE even after direct/default grants; the public signature/return contract is
unchanged. Historical migrations, evidence, signed bytes, FSM/model and goldens
were not edited. Restore fencing/root custody remain separate open designs.

Manifest hashes check packet consistency, not external authorship. Failed runs
remain failed and must not be summed as green. Source pins, setup snapshots and
actual command/SQLSTATE transcripts are retained; no private key/token/password
material is included. The missing-revision historical gate is still unreproduced.
