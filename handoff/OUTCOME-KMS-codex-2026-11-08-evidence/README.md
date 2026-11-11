# Outcome KMS / DSSE evidence — 08.11.2026

Один Codex: implementation и саморевью. Общий/independent audit отложен.
База `8e648724`, реализация `7bce8765`.
[Handoff](../HANDOFF-codex-outcome-kms-2026-11-08.md),
[контракт](../../conformance/outcomesign/README.md).

| Артефакт | Наблюдавшийся результат |
|---|---|
| `live-qualified/report.json` | Final 23/23: actual rooted/frozen proof, Transit Sign, strict exact-version ACL, actual ECDSA/DSSE/OpenSSL, poisoned accepted bytes, TLS expiry, error/lost responses, audit rollback, exhausted budget, both COMMIT-loss stages, blocked concurrency/revoke; cleanup=true |
| `live-qualified/kind-report.json` | Actual versions/RBAC/audit: 15 Create 201 + 15 exact Witness GET 404, no Pods/signer Kube I/O |
| `live-qualified/postgres.txt` | Real SQL statements/errors/locks; separate signer and SecurityOperator LOGINs |
| `live-qualified/report.json: kmsCalls, providerAudit` | 38 runtime HTTP requests; 17 completed backend signatures, confirmed by sanitized independent provider audit; no token/header/raw-secret retention |
| `root-checks-final/` | Docker build/vet/race/gofmt exit 0; 42 packages PASS / 1919 test pass events, one old Groovy runtime SKIP |
| `mutants-final/` | 6/6 current-source semantic removals detected by named Go assertions; compile/setup failures do not count |
| `outcomes/` | Exact payload/PAE hashes, rooted authority envelopes for 15 Attempts; canonical DSSE envelopes for 11 accepted Attempts; replays preserve bytes |
| `sources/`, `source-manifest.json` | 249 revision-pinned snapshots; all 232 reported live inputs match implementation commit |
| `verification.json` | Independently cross-checked source/byte/digest/audit counts and actual per-case accounting histories |
| `public-key-check.json` | 14 explicitly retained PEMs are only PUBLIC KEY SPKI, parsed by OpenSSL |
| `cleanup.json` | Actual absence of 14 Docker label sets, 19 networks, 5 kind nodes and 16 temporary directories; shared images/tools/build caches preserved |
| `packet-manifest.json` | SHA-256 of every packet file except the manifest itself |

Earlier `unit-initial`, `unit-wire`, `root-checks` are earlier Go checks, not the
final complete gate. `mutants` detected five removals but the copied-grant oracle
expected an unwrapped error and was marked FAILED HARNESS; its later direct
assertion is in `mutants-final`. `live-initial` stopped at removed file-storage
configuration, `live-expanded` at an inherited `sign` helper collision,
`live-verification` was interrupted for recursive `prepared` helper collision,
and `live-final` stopped on numeric-version ACL 403. All cleaned up. Their reports
are preserved and are not final acceptance.

`kms-probe*` and `kms-policy*` are isolated provider setup/API diagnostics (not
runtime outcome issuance). They show Raft/active/declarative-audit adaptation and
numeric vs exact-string ACL behavior. A probe's `passed=true` records completion
of that diagnostic, not satisfaction of the final protocol. Final canonical
fixture asserts strict parameter denials and the actual runtime signature.
Probe launchers were ad hoc; final reproducible test commands are below.

```sh
python3 -I -B conformance/outcomesign/check.py --output /new/evidence/live \
  --kind /tmp/aprime-tools/kind --kubectl /tmp/aprime-tools/kubectl \
  --build-cache /tmp/diplom-go-cache
python3 -I -B conformance/outcomesign/mutate.py --output /new/evidence/mutants
```

Use explicit cached tools/images. Final report pins their actual IDs/versions.
Go/PostgreSQL run in ordinary Debian Docker; OpenBao is official 2.7.2 UBI with
server-generated nonexportable P-256 material, non-dev Raft, TLS 1.3/mTLS and
declarative audit. No Alpine, cloud KMS/HSM/FIPS/HA claim or full CI offline
semantic verification is made. Provider credentials are separate from DB and
operator/root/Witness material. Private keys/tokens/unseal values, binaries,
kubeconfigs and raw secret audit data are absent. Historical SQL 001–020,
dependencies and earlier evidence packets remain unchanged.
Deterministic synthetic keys in unit-test source are fixtures only; they are
never the server-generated live outcome key.
