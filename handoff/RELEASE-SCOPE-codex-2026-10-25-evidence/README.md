Авторский пакет `009`; работа начата 23.10, окончательные прогоны 26.10.2026.
[Handoff](../HANDOFF-codex-release-scope-2026-10-26.md). Независимое ревью открыто.

- `accepted.json`: окончательный runner, 3 RED / 17 GREEN / 6 mutants / 70
  регрессий; exit 0, cleanup/source stability true.
- `acl-red.json`: оба обхода прямых/default grants выполнены. accepted=true
  означает успешное измерение уязвимости кандидата до очистки, не его приёмку.
- `acl-green.json`: те же два запроса отклонены 42501 после исправления.
- `install.json`: два транзакционных отказа установки, исходный Guard сохранён.
- `common.json`: текущий Go/historical gate 11/11, без live PG opt-in.
- `install_probe.py`, `acl_probe.py`: воспроизводимые owner-only disposable probes.
- `raw-runs.tar.gz`, `raw-files.json`: исходные bytes всех прогонов и SHA-256
  каждого файла архива, включая sources/commands/SQL transcripts.
- `workflow.json`: локальный actionlint и pin workflow; hosted CI NOT OBSERVED.
- `github-actions.json`: результат повторной API-попытки без credential, HTTP 404.
- `manifest.sha256`: хэши файлов пакета, кроме самого manifest.

Промежуточные runs внутри архива: run1 — зарезервированное имя AUTHORIZATION;
run2 — неверный прежний UUID в single-field Guard fixture; run3 — длинный TTL
фикстуры мешал установить TTL-мутант; run4 — прежнее предположение atomicity о
нулевом числе evidence; pre-acl — полный зелёный прогон до отдельного ACL probe.
Эти ошибки не засчитаны как security RED или killed mutants. Исходные
development snapshots сохранены. SQL records — metadata, не DSSE-криптография.
