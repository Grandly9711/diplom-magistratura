# Evidence: N-5 — необходимый контроль возврата журнала

[Ответ владельца](../REVIEW-RESPONSE-codex-n05-2026-10-14.md).
Расширение runner **unreviewed**, прежний RP-02 принят Claude.

`before/result.json` воспроизводит `restore-control.py` Claude без правок:
n0/nkc exit 0, nk exit 1, accepted true, hashes неизменны.

`acceptance/run.json` фиксирует зелёный core/application/store baseline,
11/11 semantic kills, допустимый нулевой отказ load и два full-package
ablation controls. В новом runner импортируются точные kc edits Claude;
исторический RP-02 runner и его девять вариантов остаются неизменными.
Сохранены hashes каждого Go input и всех импортируемых Python helpers.

Повторить из корня с новым каталогом:

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/N05-cache-control-codex-2026-10-14-evidence/run-mutants.py --output /tmp/aprime-n05-review-new
sha256sum -c handoff/N05-cache-control-codex-2026-10-14-evidence/acceptance/sources.sha256
```

Runner не переписывает repository sources; overlays живут во временных
каталогах. Build/setup failure, data race, source drift, посторонний FAIL
и wall/monotonic drift более 60 секунд не засчитываются как kill.
Без блока возврата kc должен пройти весь пакет; с ним оба исхода должны
отказать на положительном commit-контроле с точной диагностикой.
Это evidence модели/suite, не PostgreSQL или криптографических свойств.
