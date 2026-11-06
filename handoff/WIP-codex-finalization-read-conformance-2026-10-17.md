# WIP: conformance чтения Witness-финализации

Codex, 17.10.2026, `implement-a-prime`. Git base aa38bd8; предыдущий
application read-срез ещё не закоммичен и остаётся отдельным входом.
Claude оставил только WIP ревью 003/002/К24; SQL и его файлы не трогаю.

Отдельный пакет conformance/finalizationstore проверяет read port напрямую
и через WitnessFinalizationQueryService: exact scope/parent/current key,
аутентифицированный fixture-client против WorkerID аргумента, expiry без
renew, closed-work, reopen, error-zero, detached history и invalid journal.
Factory получает журнал, не готовый Effect; Inspect читает raw состояние
независимо от runtime Load. Все hooks обязательны, SKIP нет.

Текущая factory будет только mutex-моделью в _test.go. Обозначение principal
и lease в ней — fixture assertions, не реальные credentials/clock/SQL.
Два возможных результата неизвестного завершения задаются начальными seeds.
Никакого write API или fault injection настоящего COMMIT этот набор не добавляет.

Прежние API/read-service/тесты приложения сохраняю побайтно. Приёмка:
зелёная модель с race, named overlay variants с осмысленными FAIL,
неизменность Inspect после reads/denials, общий build/vet/race и переносимость
evidence (логи не игнорируются, Go snapshots имеют суффикс .snapshot).
Коммит — отдельно по слову владельца.

Завершено: 9 групп, 50 PASS events, 16/16 controls; общий build/vet/race/gofmt
зелёный. Итоговый отчёт: HANDOFF-codex-finalization-read-conformance-2026-10-17.md.
Независимого ревью этого среза нет; реальная SQL factory не реализована.
