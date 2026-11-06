# Evidence независимого ревью A-07

[Ревью и границы](../REVIEW-codex-b08-admission4-2026-10-14.md).
Владельческий срез Claude не редактировался.

- `reviewed.diff` — точный diff admission code/плана к HEAD `911b2f1`,
  совпадает с diff Claude к `0d79393`.
- `sources.sha256` — reviewed code, план, handoff и runner/helpers.
- `kind/` — независимый свежий kind-прогон: 60 PASS, 0 FAIL/SKIP под
  `-race`, семь именованных semantic kills, cleanup успешен, hashes равны.
- `a07-matrix.json` — UID/RV и HTTP codes двенадцати основных запросов,
  плюс статусы четырёх matching fresh JSON Patch controls из raw лога.
- `gates-sandbox/` — build/vet, vet `-tags b08`, format/diff exit 0.
- `gates-tests/` — общий test/test-race вне sandbox, exit 0.
- `acceptance-summary.json` — аудит обоих live manifests, named FAILs,
  diagnostic regex, absence of skips/build failures/races/suspension,
  совпадения tested/current/peer source hashes и общих gates.
- `kind-sandbox/`, `gates-tests-sandbox/` — сохранённые отказы sandbox:
  Docker socket и legacy httptest TCP socket. Это не accepted evidence.

Повторить из корня с новым output directory:

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/B08-admission-4-evidence-claude-2026-10-14/run-admission4.py --bin-dir /home/user/.local/aprime-b08-bin --output /tmp/aprime-a07-review-new --rounds 20
sha256sum -c handoff/REVIEW-codex-b08-admission4-2026-10-14-evidence/sources.sha256
```

Нужны Docker и доступ к локальным сокетам. Runner создаёт только собственный
одноразовый кластер и удаляет его; credentials не копируются в evidence.
20 раундов ambiguity probes — регрессия, не приёмка полного B08/B3.
Подтверждён только этот kind/Kubernetes v1.37.0 профиль; Guard/PEP/P* и
B09 не реализуются и не принимаются данным пакетом.
