# Unsigned outcome preparation evidence — Codex, 08.11.2026

Один Codex, author implementation/self-review; общий аудит и независимая приёмка
отложены. База `8b2c5f98`, реализация `98482985`.
[Handoff](../HANDOFF-codex-outcome-preparation-2026-11-08.md),
[контракт](../../conformance/outcomepreparation/README.md).

| Артефакт | Наблюдавшийся результат |
|---|---|
| `live-run3/report.json` | 13/13, actual qualified terminal proof, production unsigned preparation/repeat, wrong context/versions, scope/OID/ACL/isolation, write-once check, actual revoke, forged terminal with wrong actual signature; cleanup=true |
| `live-run3/statement.json` | Exact production inner Statement bytes; digest независимо проверен |
| `live-run3/independent-request.json` | Retained CI/context/work input; финальный signer должен заново проверить его происхождение |
| `live-run3/public/` | Public trust/root, retained public requests и exact captured responses; полный список captures также в report |
| `live-run3/kind-report.json` | Actual versions/roles/RBAC, audit: два Create 201 и два exact Witness GET 404; no Pods |
| `live-run3/postgres.txt` | Actual SQL/error log с отказами scope/OID/isolation/write-once/current trust |
| `root-checks/` | Docker build/vet/race/gofmt exit 0; 42 packages PASS, 1848 test pass events, один Groovy runtime test SKIP |
| `mutations-run1/` | 6/6 named semantic Go failures, изменённые sources и JSON logs; compile/setup failures не засчитываются |
| `unit-initial/`, `live-run1/`, `live-run2/` | Предварительные golden/runner/write-once protocol ошибки; не final acceptance и не semantic security RED |
| `sources/`, `source-manifest.json` | 221 snapshots; все 212 reported final live source inputs совпали с implementation commit |
| `verification.json` | Source/mutant/statement/audit/forged-terminal checks и точные root test counts |
| `public-key-check.json` | Три PEM — только Ed25519 PUBLIC KEY SPKI |
| `cleanup.json` | Три runtime/PG label sets, три kind nodes, шесть networks и четыре temporary directories отсутствуют |
| `packet-manifest.json` | SHA-256 всех файлов пакета, кроме самого manifest |

Этот пакет доказывает bounded unsigned preparation, не внешнюю аттестацию.
Current signed absence даёт только reconciled_absent с unknown history. Нет
KMS/DSSE outcome envelope, outcome key/epoch, durable payload freeze, publication,
CI success, UID binding, retry, hold release или refund. SQL metadata сами
не являются crypto. Future signer обязан заново проверить proof/context,
зафиксировать exact полный payload до Sign и отдельно квалифицировать envelope.

Ordinary cached Debian Docker, без Alpine/downloads. Все три live stand cleanup
проверены отдельно. Private keys/operator kubeconfig/binaries отсутствуют;
PUBLIC roots намеренно включены явно. Historical SQL sources/evidence не менялись.
