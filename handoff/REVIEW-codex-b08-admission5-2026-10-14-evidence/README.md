# Evidence независимого ревью A-13 и текста 5.5

[Ревью/границы](../REVIEW-codex-b08-admission5-2026-10-14.md).
Код, план, контракт и evidence Claude не редактировались.

- `reviewed.diff`, `slice-audit.json` — три reviewed paths к HEAD `b49e39f`,
  все diff artifacts Claude совпадают с текущим деревом.
- `sources.sha256` — code/stand inputs, план, контракт, handoff и helpers.
- `kind/` — independent fresh cluster: 61 PASS, 0 FAIL/SKIP под `-race`,
  пять semantic kills, успешный cleanup, неизменные hashes.
- `a13-matrix.json` — двенадцать основных запросов, четыре matching fresh
  controls, полная server history: один dry-run и шесть real calls. Stale
  JSON Patch не вызывает webhook; fresh JSON Patch вызывает его.
- `gates/` — vet `-tags b08`, format/diff exit 0; прежние 39 anchors сохранены.
- `acceptance-summary.json` — аудит peer/reviewer manifests, named FAILs,
  diagnostic regex, no build/setup failures/races/skips/suspension,
  совпадение tested/current inputs, boundary К15/К16.

Повторить из корня с новым output directory:

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/B08-admission-5-evidence-claude-2026-10-14/run-admission5.py --bin-dir /home/user/.local/aprime-b08-bin --output /tmp/aprime-a13-review-new --rounds 20
sha256sum -c handoff/REVIEW-codex-b08-admission5-2026-10-14-evidence/sources.sha256
```

Нужны Docker и локальные sockets. Runner создаёт только свой disposable
cluster, затем удаляет его; credentials не копируются. Baseline использует
`-race`, mutants — обычный Go test. 20 ambiguity rounds — регрессия.
К16 остаётся кандидатом, B08/B3/B09 и runtime enforcement — открытыми.
