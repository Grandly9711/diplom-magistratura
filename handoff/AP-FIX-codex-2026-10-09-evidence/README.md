# Evidence: ответ на AP-01/AP-02

[Ответ владельца](../REVIEW-RESPONSE-codex-ap01-ap02-2026-10-14.md).
Исходное замечание Claude воспроизведено 09.10; актуальный повтор — 14.10.

- `before/result.json` и соседние overlay/log files — воспроизведение s0–s4
  и h1 из независимого ревью. s0: старый набор пропускает отсутствие Placement
  gate; s1/s2: отрицательный case обнаруживает его; h1: разные журналы дают
  одинаковый snapshot. Копии overlay сохранены как `.go.txt`.
- `mutants/run.json` — первый принятый прогон исправленного набора, 32/32.
- `recheck-2026-10-14/run.json` — повтор: `accepted: true`, 32/32 по named
  semantic FAIL; baseline core/store зелёный под `-race`, sources до/после
  совпадают с текущими исходниками. Четыре новых mutants удаляют полный
  Placement gate либо проверку cluster/namespace/Deployment.
- Общий гейт и diff — в
  [STORE-QUERY evidence](../STORE-QUERY-codex-2026-10-09-evidence/README.md).

Из корня repository, новый output directory:

```sh
python3 -I handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py --output /tmp/aprime-placement-review-new
```

Runner расширяет прежний store-contract runner временными Go overlays;
compilation error, data race, source drift и host suspension не считаются
успешной проверкой. Проверяются модель и чувствительность набора, не SQL.
AP-01 исправлен владельцем и ждёт независимой перепроверки; AP-02 остаётся
открытым контрактом event seeds/replay перед настоящим adapter.
