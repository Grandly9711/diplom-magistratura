# WIP: чтение исторической Witness-финализации

Codex, 16.10.2026, `implement-a-prime`. База `aa38bd8`; локальная main и
origin/main совпадают. По поручению владельца продолжаю отдельный срез.
Claude пока оставил только WIP ревью 003/002/К24; эти SQL и его файлы не меняю.

Цель: отдельный consumer-owned read port и Go-сервис, который после
неподтверждённого завершения один раз читает текущий scoped snapshot, полный
Effect journal и immutable record финализации. Проверяет pinned store,
physical parent, scope/identity, точный переход и связь proof/check. Ошибка
даёт нулевой результат; NotRecorded не даёт NO_EFFECT, retry или dispatch.

Текущий ключ доступа отделён от исторического command/actor. Чтение закрытого
Operation/gate и текущего claim после expiry не должно требовать нового
разрешения на отправку. Реальные authentication, membership и lease остаются
контрактом адаптера; этот срез их не реализует. Поля proof/check — metadata,
не проверка подписи. Выдача DTO не исполняет C5 release/binding.

Файлы среза: новые finalization_ports.go, finalization_queries.go и их тесты
в internal/aprime/application; doc.go, отдельные handoff/evidence. Прежний
AttemptStore не расширяется; SQL, runtime, Argo, криптография и write API не
добавляются. Матрица FZ-01…20 целиком остаётся NOT RUN.

Порядок проверки: осмысленный RED для чужого signature-check, затем GREEN,
отрицательные overlay controls для журнала/версий/bindings/error-zero,
focused race и общий Go gate. Коммит — отдельно по слову владельца.

**Завершено автором:** положительный baseline и осмысленный RED сохранены;
после guard все 10 новых групп проходят, 16/16 overlay controls пойманы.
Общий race-прогон, build и vet прошли. Ошибка обнаружения .go snapshots
исправлена расширением .go.snapshot без изменения байтов; отвергнутый лог
сохранён. [Handoff](HANDOFF-codex-finalization-query-2026-10-16.md).
