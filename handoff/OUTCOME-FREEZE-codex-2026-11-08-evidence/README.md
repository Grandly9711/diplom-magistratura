# Outcome authority / pre-KMS payload freeze evidence — 08.11.2026

Один Codex, author implementation/self-review; общий аудит и independent
acceptance отложены. База `b43eff30`, реализация `05715baf`.
[Handoff](../HANDOFF-codex-outcome-freeze-2026-11-08.md),
[контракт](../../conformance/outcomefreeze/README.md).

| Артефакт | Наблюдавшийся результат |
|---|---|
| `live-run3/report.json` | 17/17, actual root policy/qualified Witness/CI recheck, scoped SecurityOperator, CAS/epoch, late audit rollback, concurrent commits, fixed first issuedAt/replay, actual authority wait/rotation/revoke, no payload regeneration, production first write и real COMMIT loss; cleanup=true |
| `live-run3/kind-report.json` | Actual versions/RBAC/audit: три Create 201 и три exact Witness GET 404; no Pods |
| `live-run3/postgres.txt` | Actual errors/statements, включая late audit failure, immutable payload conflicts, metadata permission/version/epoch/refusal |
| `payloads/` | Exact recovered payload bytes и отдельные payload/DSSE-PAE hashes, три unique Attempts |
| `root-checks/` | Docker build/vet/race/gofmt exit 0; 42 packages PASS, 1878 test pass events, один Groovy test SKIP |
| `mutations-run3/` | 6/6 current-source named Go failures, altered sources и JSON logs |
| `mutations-issuedAt-run1/` | 1/1 current-source named issuedAt retry failure |
| `live-run3/report.json: sqlRed` | Named `conflicting-frozen-payload-not-refused` с SQL semantic mutant; ROLLBACK/restore/original bytes confirmed |
| `unit-initial/`, `mutations-run1/`, `mutations-run2/`, `live-run1/`, `live-run2/` | Preliminary golden/helper/PAE-harness и earlier time profile; не final acceptance. `live-run2` 15/15 и cleanup=true, `live-run1` cleanup=true |
| `sources/`, `source-manifest.json` | 231 snapshots, все 222 reported final live source inputs совпали с implementation commit |
| `verification.json` | Source/mutant/raw payload/PAE/audit/epoch/real lost COMMIT checks и root counts |
| `public-key-check.json` | Шесть PEM — только Ed25519 PUBLIC KEY SPKI; P-256 public SPKI содержится в signed policy |
| `cleanup.json` | Три runtime/PG label sets, три kind nodes, шесть networks и семь temporary directories отсутствуют |
| `packet-manifest.json` | SHA-256 каждого файла пакета, кроме самого manifest |

Authority и frozen bytes не являются подписью или KMS capability. Runtime имеет
только Controller DB и public roots/policy. Management mirror не проверяет crypto;
actual rooted policy отдельно проверяется приложением. Management SQL role
проверена через owned SESSION_USER/OID fixture, не production mTLS installer.
Отсутствуют KMS, signed outcome envelope, accepted attestation/publication/CI
success. Future signer обязан заново проверить exact frozen bytes, independent
CI/proof/current authority и provider SPKI; затем подписать exact DSSE PAE digest,
никогда не пересобирать payload при retry и отдельно квалифицировать envelope.

Ordinary cached Debian Docker без Alpine/downloads. Exact source/binary/image
hashes сохранены; private keys/operator kubeconfig/binaries не входят в evidence.
Public roots включены явно. Historical SQL 001–019 sources/evidence не менялись.
