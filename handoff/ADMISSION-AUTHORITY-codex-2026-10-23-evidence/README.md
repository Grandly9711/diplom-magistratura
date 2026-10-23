Авторский пакет `008`, база `a20c0c1`, 23.10.2026.
[Handoff](../HANDOFF-codex-admission-authority-2026-10-23.md).

- `baseline.json`: независимый повтор исходного probe Claude на `001–007`;
  exit 0 означает измерение дефектов, не приёмку исправления.
- `final.json`: 2 RED, 15 GREEN, 4 mutants, 55 регрессий, 1 отказ установки;
  exit 0, cleanup/source stability true.
- `common.json`: текущий gate 11/11, без повторного live PG opt-in.
- `run1.json`: отказ установки из-за зарезервированного имени NEXT в PL/pgSQL;
  исправлен до успешных прогонов, не RED безопасности.
- `run2.json`: все 15 GREEN, последний мутант отвергнут по слишком узкому
  диагностическому oracle. Исправлен oracle опасного marker, не runtime.
- `run3.json`: 15 GREEN / 4 mutants до добавления полного регрессионного блока.
- `raw-runs.tar.gz`: все исходные файлы прогонов/commands/SQL и snapshots.
  `raw-files.json` содержит хэши каждого файла архива; bytes не нормализованы.
- `baseline-probe.py.snapshot`: использованный read-only probe Claude.
- `workflow.json`: локальный lint и явный NOT OBSERVED для hosted CI.
- `manifest.sha256`: хэши файлов пакета, кроме самого manifest.

SQL metadata не является DSSE-криптографией. AD-03/AD-04/AD-05 и независимая
приёмка остаются открытыми; прежние evidence не изменены.
