**ADR — границы пакетов и поэтапное внедрение**

Дата: 22.10.2026. Статус: **принято к поэтапному внедрению по указанию
владельца** «правки нужно так или иначе принять в ближайшее время».
Основание — два архитектурных предложения на `45512a8` и
[разбор с поправками](ARCHIVE.md#review-implementation-reviewer-proposals-2026-10-22.md).
Принятие требований не означает их реализации или независимой приёмки.
I01–I31, К15–К24 и прежние ADR о доверии, транспорте и GitOps сохраняются.

Принимаются направленные зависимости, consumer-owned порты, чистый домен,
изолированные инфраструктурные адаптеры и точки сборки отдельных процессов.
Модель угроз принимается в [уточнённой редакции](THREAT-MODEL-2026-10-22.md).

**Действующая структура и проверяемые правила.**

| Область | Назначение и допустимые production-зависимости |
|---|---|
| `internal/aprime/{attempt,effect,plan,target}` | Домен; stdlib без прямого I/O и другие доменные пакеты |
| `internal/aprime/application` | Сценарии, read projections, consumer-owned порты; домен и stdlib |
| `internal/aprime/application/uncertainty` | Прикладной сценарий DispatchUncertain; перенесён из `internal/usecases/uncertainty` отдельным сохраняющим поведение срезом 23.10, ожидает независимого ревью |
| `internal/adapters/postgresql` | Существующие SQL adapters; application/domain, database/sql и инфраструктура |
| `internal/architecture` | Только проверка границ; вне замороженного inventory `internal/aprime` |
| `conformance` | Тестовые модели, fixtures и integration wiring; может импортировать настоящие A′ adapters, включая nested modules |
| Legacy `internal/{cli,analyzer,generator,integration,domain,dora,k8sruntime,projectfs}` | Существующий Jenkins CLI; без импортов A′ |

Будущие `coordination`, `evidence`, `intake`, `operation` создаются вместе с
реальными правилами и первым потребителем. `StoreIdentity` и store projections
не становятся доменом только из-за переименования каталога. `AttemptKey` остаётся
прикладным контекстом. Перенос не должен усиливать валидацию под видом рефакторинга.

Новые сценарии располагаются в `internal/aprime/application/<scenario>`;
адаптеры — в `internal/aprime/adapters/<backend>`; сборка —
`cmd/aprime-*` и при необходимости `internal/aprime/bootstrap`.
Существующие пакеты пока остаются на своих местах. Kubernetes/Argo/driver-типы
не пересекают application/domain boundary. Production domain/application
не импортируют database/sql, net, os, syscall, unsafe, crypto/tls,
crypto/ed25519 и внешнюю инфраструктуру. Проверка импортов не обнаруживает
все скрытые side effects: часы передаются явно, это дополнительно проверяет ревью.

Поправка ARC-01: production domain/application используют явный allowlist stdlib:
`context`, `errors`, `fmt`, `math`, `regexp`, `slices`, `strings`, `time`.
Любая другая зависимость требует отдельного расширения проверяемой политики.
Разрешение пакета не означает разрешения всех его операций: например, прямой
вывод через fmt и чтение часов time.Now остаются предметом проверки чистоты кода.

Adapters могут использовать общий codec. Существующий
`uncertaintyport → uncertaintywriter` — разрешённый capability bridge.
Другие связи adapter → adapter требуют явного расширения политики вместе с
реальным потребителем. Группировка по процессу допускается, но полномочия,
LOGIN и отдельные пулы определяются capability, а не именем каталога.

Тестовые файлы и conformance fixtures могут собирать интеграционный путь;
они проверяются отдельно от production restrictions. Запрет смешения legacy/A′
сохраняется. Guard сканирует imports всех Go-файлов в этих областях, включая
build tags и nested modules; Go build по-прежнему проверяет разрешение импортов
и циклы. Неизвестный пакет в сканируемых областях требует явной классификации.
Это не sandbox и не доказательство runtime credentials isolation.

Криптографическая реализация находится за проверяющим портом/адаптером.
Типизированный SignatureCheck или `valid` из БД не является постоянным
разрешением: Controller и Executor PEP выполняют предусмотренные I31
проверки точных байтов, контекста и актуального закреплённого bundle.
Замена алгоритма требует отдельной проверки протокола, ключей и совместимости.

**Принятый порядок внедрения.**

| Шаг | Результат и критерий завершения |
|---|---|
| Сейчас | Guard текущего графа, отрицательный import-контроль, SHA-pinned Actions, минимальные permissions, race/govulncheck, CI baseline двух последних PG-наборов; текущий статус реализации отдельным документом |
| Перед следующим переносом | Разделить проверку исторических evidence на их revision и проверку актуального кода. Старые пакеты/логи не переписывать; новый тест не должен требовать обновления старых hashes |
| Ближайший малый рефакторинг | Перенести uncertainty в application с необходимыми imports/runners в одном зелёном срезе; затронутые PG cases/controls должны сохранить конкретные результаты и причины отказов |
| Первый процесс | Composition root, строгая конфигурация, shutdown, минимальные capability-пулы, ObservationWitness как полноценная вертикаль с challenge/read/sign/submit |
| Первый внешний I/O | TLS/cluster registration, раздельные Observe/MutateOwned credentials, RBAC и точная цель; отрицательные сценарии из модели угроз |
| Следующие функциональные срезы | Домен evidence, настоящая криптография и use-site проверки, Executor/Controller, CRD/intake и Argo; новые пакеты появляются вместе с поведением |
| Поздняя навигационная чистка | Legacy по умолчанию остаётся в том же модуле; перенос в `internal/legacy` и `cmd/pipeline-tool` при реальной необходимости. Отдельный модуль/репозиторий сейчас не требуется |

Массовый перенос adapters/legacy не является условием эксперимента. Если такой
перенос сделан до окончательной фиксации цифр, затронутый профиль квалифицируется
повторно. Оценка «2–3 дня на всё» не принимается как подтверждённый срок.

Alias совместим по типу, но не сохраняет доступность unexported методов после
смены пакета. Перенос и механические правки imports/runners входят в один
собираемый коммит либо сопровождаются рабочей совместимостью. SQL, formal и
закрытые evidence не редактируются в коммите рефакторинга. Сначала закрывается
текущий WIP владельца пакета. Публичные сущности описываются по entity-comments;
глоссарий вводится вместе с соответствующими доменными сущностями.

**Зависимости и приёмка.**

Нулевые внешние зависимости root module — AS-IS, а не вечное ограничение.
Драйвер pgx уже закреплён в conformance modules. Его добавление в runtime
разрешено вместе с первым настоящим composition root; client-go/controller-runtime
добавляются вместе с Kubernetes adapter. Нужны точные версии, go.sum,
govulncheck и минимальная область импорта; framework/DI без потребителя не нужен.
Tool-only govulncheck устанавливается отдельно, root go.mod не меняет.

Каждый шаг проверяется подходящими Go/PG тестами и read-only ревью второго
ведущего. SQL signature metadata не засчитывается за Go crypto; synthetic
driver faults — за сетевой COMMIT loss; fake API — за Kubernetes e2e.
Точное выполнение первого шага и оставшиеся gates — в
[статусе 22.10](ARCHIVE.md#implementation-status-2026-10-22.md).
