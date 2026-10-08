# Checkpoint Codex перед перезагрузкой WSL — 08.10.2026

**Статус 09.10.2026:** владелец явно возобновил работу («вернись к своим таскам»).
Query-срез завершён, red/race/mutation/full gates выполнены; общий Go-гейт зелёный.
Актуальные scope, evidence и открытое независимое ревью:
[HANDOFF-codex-attempt-query-2026-10-09.md](HANDOFF-codex-attempt-query-2026-10-09.md).
Ниже сохранена историческая запись остановки; она не описывает текущий код.

Владелец явно остановил работу для перезагрузки системы и изменения WSL configs.
Работу не возобновлять без его указания. Активных процессов Codex не осталось.

Последний завершённый собственный срез: `HANDOFF-codex-attemptstore-recovery-2026-10-08.md`.
Новый незавершённый срез: `internal/aprime/application/queries.go` и `queries_test.go`.
Файлы записаны и обработаны gofmt; build/test/vet для этой ревизии НЕ запускались.

Добавлены read-only AttemptReader/AttemptQueryService и тесты чтения точной Attempt,
закрытых Operation, исторических IDs, missing-ID при UNKNOWN, ошибочных запросов,
ошибок load/cancellation, foreign metadata и detached observations.
Это WIP: snapshot-validation gate в ReadAttempt ещё НЕ подключён. Тесты foreign
snapshot и accepted-context должны обнаружить этот пробел, но red run пока НЕ выполнен.
Новый query нельзя считать готовым или принятым. Прежний ProposeAttempt не менялся.

После явного возобновления: воспроизвести red tests; вынести существующие проверки
snapshot из ProposeAttempt в общий helper (сохранив active gate только для proposal),
подключить helper в ReadAttempt; выполнить targeted/race/mutation/full checks и handoff.
Operation query не должна выдавать retry/dispatch authority или проверенный outcome.
Новая SQL schema, B13 clock, crypto suites и реальные adapters остаются открытыми.

Предыдущие handoff/evidence относятся к своим source hashes и не служат проверкой
добавленных query-файлов. Все изменения остаются в рабочем дереве, новых commits нет.
Чужой B08 WIP принадлежит Claude и не редактировался Codex в этом продолжении.
