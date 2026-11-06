# Review evidence: admission slice 2, Codex, 09.10.2026

Результат и findings: [review](../REVIEW-codex-b08-admission2-2026-10-09.md).
Это собственные read-only source reviews с одноразовыми kind fixtures.
Peer sources не меняются: все counterexamples применены Go overlays.

- `live/review.json` — четыре live baseline PASS с `-race`, четыре author kills,
  два дополнительных semantic kills и AD2-01 counterexample. Exact commands,
  timings, SHA before/after, cleanup и manifest сохранены. `reviewed.diff` —
  полный рассмотренный peer diff.
- `live/a04-suppress-short-request-io.{diff,txt}` — пять синтетических 504 без
  отправки short request; A-04 PASS. Остальные запросы обслуживает настоящий kind.
- `inventory-live/review.json` и `a08-unread-inventory.{diff,txt}` — 12
  синтетических LIST 403 до/после; A-08 PASS. Все write/control requests реальные.
- `authority.sha256` — local instructions, ADRs, context и scope/contract hashes.
- State/kubeconfig/keys не копировались; оба стенда уничтожены. Наличие пути
  бывшего kubeconfig в manifest не означает наличие credentials в evidence.

Воспроизведение из корня repository, новые output directories:

```sh
python3 -I -B handoff/REVIEW-codex-b08-admission2-2026-10-09-evidence/run-review.py --output /tmp/aprime-admission2-review-new
python3 -I -B handoff/REVIEW-codex-b08-admission2-2026-10-09-evidence/run-inventory-counterexample.py --output /tmp/aprime-admission2-inventory-new
```

Нужны Docker и заранее установленные kind/kubectl в
`/home/user/.local/aprime-b08-bin`; используются собственные fresh stands и
loopback proxy 18022. Общий step executor импортируется из сохранённого
`B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py`.

**Exit 0 этих review runners означает, что проверки ревью завершились и
counterexamples воспроизведены, а не приёмку среза.** На исправленной редакции
fault fixtures должны перестать давать описанные false PASS; их нынешний runner
в таком случае вернёт nonzero, а named test/diagnostic проверяются отдельно.
В случае сознательного сужения AD2-01 claim допустимость PASS его fixture
оценивается по новому заявленному контракту, не по одному exit code.
