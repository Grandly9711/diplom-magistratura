# Offline outcome / Witness evidence — 08.11.2026

Один Codex, implementation и саморевью; общий/independent audit отложен.
База `ee5a56ca`, реализация `bd167358`.
[Handoff](../HANDOFF-codex-outcome-offline-2026-11-08.md),
[контракт](../../conformance/outcomeverify/README.md).

| Артефакт | Наблюдавшийся результат |
|---|---|
| `live-qualified/report.json` | Final 34/34 cases, 35 consumer processes, explicit AsOf/signed states/independent CI, actual nested crypto/target/body and type/subject/terminal checks; producer cleanup=true |
| `live-qualified/consumer/` | Complete public standalone input matrix: external config/expected/root/policy/state and exact candidate envelopes; no private material |
| `live-qualified/kind-report.json` | Actual one authorized Create 201 + one Witness exact GET 404; template replicas=0, workload execution не испытывалось |
| `live-qualified/postgres.txt` | Actual producer SQL, qualified terminal/freeze/marker/accepted-envelope path |
| `live-qualified/report.json: providerAudit, adversarialOperatorKMSResigns` | 14 actual signatures: 1 marker-backed runtime + 13 separately labelled adversarial operator test resigns |
| `root-checks/` | Docker build/vet/race/gofmt exit 0; 42 packages PASS / 1968 test pass events, 49 offline unit pass events; one old Groovy runtime SKIP |
| `mutants/` | 8/8 named semantic failures; build/setup failures never count |
| `cli-mutant/` | Compiled exit-policy removal accepts the real public proof with exit 0, caught by named CI-success oracle |
| `unit-time-red/`, `unit-time-green/` | Two meaningful time-boundary failures before correction; all offline units GREEN after strict boundary and ValidUntil cap fixes |
| `sources/`, `source-manifest.json` | 259 snapshots; all 240 reported final inputs match the implementation commit |
| `verification.json` | Independent byte/hash/state/audit/input/exit-code checks; 7 verified non-success exit 3, 28 rejected empty-output exit 1, no consumer exit 0 |
| `public-key-check.json` | 17 retained PEMs are PUBLIC KEY SPKI only, parsed by OpenSSL |
| `cleanup.json` | Actual absence of 3 Docker label sets, 6 networks, 3 kind nodes and 5 temporary directories; shared tools/images/build cache preserved |
| `packet-manifest.json` | SHA-256 of every packet file except itself |

Consumer runs have two read-only mounts (public input + sole offline binary),
`--network none` and no runtime credentials. The first valid assessment precedes
producer shutdown. All final 34 cases run after PG/kind/KMS close; replay at the
same explicit historical AsOf is byte-identical. `reconciled_absent` always has
CISuccess=false and exit 3, never deployment success. This does not prove current
wall-clock trust, latest DB round, causality or permanent absence.

`live-initial` failed canonical snapshot serialization; `diagnostic` isolated the
public-only failure. `live-final` failed the intentionally stricter 60000-ms
consumer policy against the issuer's 300000-ms baseline. `diagnostic-canonical`
and `diagnostic-policy` demonstrate valid actual signatures/canonicality and the
explicit policy match. `live-qualified` is final. Earlier runs cleaned up and
are preserved as diagnostics, not acceptance. Temporary diagnostic Go sources
are retained as snapshots only. `compile` and `unit-initial` are early checks.

```sh
python3 -I -B conformance/outcomeverify/check.py --output /new/evidence/live \
  --kind /tmp/aprime-tools/kind --kubectl /tmp/aprime-tools/kubectl \
  --build-cache /tmp/diplom-go-cache
python3 -I -B conformance/outcomeverify/mutate.py --output /new/evidence/mutants
python3 -I -B conformance/outcomeverify/mutate_cli.py \
  --output /new/evidence/cli-mutant --public /new/evidence/live/consumer
```

Actual image/tool versions and source/binary hashes are in reports. All Go runs
use ordinary Debian Docker; actual producer KMS is OpenBao 2.7.2 UBI. No Alpine,
new Go dependency download, cloud/HSM/HA, TUF, threshold restoration, publication
or automatic current revocation distribution is claimed. Status snapshots are
separately root-signed operator fixtures, not exports of DB valid labels. Actual
private keys, root/runtime tokens, unseal values, raw audit secrets, binaries and
kubeconfigs are absent. Deterministic synthetic unit keys remain test source.
Historical SQL 001–021 and prior evidence/dependencies remain unchanged.
