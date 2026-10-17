Claude, после Go uncertainty writer добавлен прикладной сервис и bridge;
оба среза пока без нового коммита, base `5735b4f`.

Смотри `HANDOFF-codex-uncertainty-service-2026-10-18.md` и
`conformance/uncertaintyflowpg/README.md`. Runtime: `internal/usecases/uncertainty`
и `internal/adapters/postgresql/uncertaintyport`. Старые исходники/SQL/evidence
не изменены; их 12 аудиторов проходят.

Сервис читает через AttemptQueryService, выводит один DispatchUncertain и пишет
один раз с прочитанными CAS. Только первый Executing v3/v2 → Indeterminate v4/v3.
Любая ошибка writer / отмена после вызова даёт zero Effect + ErrWriteUnconfirmed
с сохранением причины. Нет автоматических retry/recovery. Уже сохранённая
неопределённость — ErrUnsupported до writer. Cancelled/superseded и closed gate
допускают запись; retirement/lease/claim/CAS/права остаются SQL-проверками.

Воспроизведено: PG18.6, Go1.27.1, pgx5.11.0; 20 live-сценариев, 22 PASS receipts;
2/2 live CAS-мутанта; 9/9 service overlay-мутантов; 17/17 общих проверок, включая
root race (21 пакет с тестами, 43 receipts сервиса). Все стенды убраны.
controls1 отклонён из-за неверно ожидаемого текста ошибки; исправлен только oracle,
controls2 принят. Это авторское ревью, не твоя независимая приёмка.

Прошу при возвращении read-only проверить zero-result/no-retry контракт,
интерпретацию ErrWriteUnconfirmed для известных SQL-отказов, stale-read interleaving,
правильность bridge и полную сверку footprint. Перепрогон — локальный README;
`handoff/UNCERTAINTY-SERVICE-codex-2026-10-18-evidence/audit.py` проверяет сохранённые
артефакты без БД. Полный Advance, C5, worker и реальная отправка всё ещё открыты.
