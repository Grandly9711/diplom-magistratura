# Декодирование снимка финализации

<details>
<summary>На других языках</summary>

**Русский** · [English](README.en.md) · [简体中文](README.zh-CN.md)

</details>

[Обзор](../../../../README.md) · [Справочник модулей](../../../../docs/wiki/modules.ru.md)

Декодер принимает полный JSON-документ хранилища и восстанавливает типы цели, плана и попытки через их конструкторы. Вызывающий получает целостный снимок.

**Что проверить**

Отсутствующее или несогласованное предусловие лишает документ пригодности. Доступ к БД предоставляет отдельный адаптер чтения.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Запрос и свидетельство | Цель и вызов связывают прочитанный объект с работой, для которой был запрошен снимок. Сопоставляйте их с независимо сохранённым ожиданием. |
| Байты и идентификатор | Хеш идентифицирует точное содержимое. Подпись и регистрация открытого ключа устанавливают, кто вправе подтверждать такое содержимое для данного назначения. |

Реализация · [document.go · Encode](document.go#L90)

Проверка или материалы · [document_test.go · TestDocumentRoundTrip](document_test.go#L173)

[Определения](../../../../docs/wiki/entities.ru.md#witness) · [Алгоритм](../../../../docs/wiki/workflows.ru.md#proof) · [Криптография и допуск образов](../../../../docs/wiki/cryptography.ru.md)

**Воспроизведение из корня проекта**

Команда запускает локальную проверку. Сверьте набор выполненных случаев и сообщения о пропусках, прежде чем ссылаться на результат.

```sh
go test -buildvcs=false -race -count=1 ./internal/adapters/postgresql/finalizationcodec
```

<a id="record"></a>

<a id="материализация-read-документа-v1"></a>

## Материализация read-документа v1

**AS-IS:** чистый Go codec `Encode`/`Decode`. **TESTED:** 16 тестовые данные documents, все 13 состояний Attempt, 14/14 mutants, PostgreSQL 18.6 JSONB round-trip и общий Go race. SQL driver/reader factory и production writer здесь не реализованы.

`Decode` восстанавливает `WitnessFinalizationSnapshot` из одного полного документа. Target проходит `target.New`; Plan — `NewCreate`/`NewUpdate`, затем сравнение полного Precondition (constructor не может скрыть лишний UID/binding). Effect воспроизводится из **всего** journal с exact Input/Basis/reservation и committed counters. Отдельная Attempts projection должна совпасть с replay. Ошибка возвращает `ErrDocument` и нулевой снимок, а не пригодный префикс.

Формат `aprime.witness-finalization-read/v1` содержит обязательные поля:

| Поле | Содержимое |
|---|---|
| `format` | Версия формы документа; отдельно от store schema/canonicalization |
| `key`, `placement`, `gate` | Полные application DTO, без нового разрешения |
| `operation` | ID/version/state/flags и независимо сохранённый Intent |
| `plan` | Identity, Intent, Kind и полный Precondition |
| `effect` | Identity, committed Version, отдельная Attempts projection |
| `journal` | Все ordered JournalEntry всех Attempts; пустой список — `[]` |
| `record` | Исходный WitnessFinalizationRecord или `null` |

Внутри DTO сохраняются **точные Go field names с заглавными буквами**, включая flattened поля `effect.Binding.Identity`. Все ключи обязательны даже при zero value. Неизвестные/повторные/изменившие регистр ключи, null scalars/arrays, нецелые/переполненные counters и trailing JSON отвергаются. Golden [v1-update-multi.json](testdata/v1-update-multi.json) фиксирует полный wire shape: добавление поля в публичный DTO не может незаметно изменить v1.

Refs остаются opaque strings: `operation/α`, UID и `resourceVersion` не преобразуются в UUID и не нормализуются. Int64 не проходит через float64. Unicode сохраняется без NFC; допустимы U+FFFD, surrogate **пары** и escaped slash/backslash. NUL и invalid UTF-8/непарные surrogate отвергаются. Перед `json.Marshal` проверяются исходные строки, иначе он уже заменит invalid UTF-8. CommittedAt — JSON-строка RFC3339Nano, не колонка SQL timestamptz. Эксперимент не проверяет согласование точности наносекунд с microsecond precision PostgreSQL timestamptz; это отдельный выбор будущего relational adapter.

Codec не аутентифицирует источник и не проверяет accepted-context, текущий claim или proof/check semantics. После Decode вызывающий применяет существующий `WitnessFinalizationQueryService` с внешними pins и исходным запросом. Тесты проверяют этот путь, включая неверные store/intent/gate/digest и actor chronology. Результат — метаданные, без проверки подписи/nonce/trust или права retry/dispatch. Codec выполняет ноль DB/network calls и ничего не записывает.

Это **новый adapter-local формат**, не JSON прежнего `read_api.inspect_effect`: он пока не строится его SQL joins. JSONB-фабрика хранит целиком operator тестовые данные documents в одной таблице, а не реализует authoritative store. JSONB уже схлопнул бы повторные ключи на входе: Decode не может обнаружить потерянные ранее дубли. Проверка exact signed bytes/ingress до JSONB этим форматом не заменяется; это не canonical signature payload. Никаких UUID aliases для старых Go тестовые данные нет.

```sh
go test -buildvcs=false -race -count=1 ./internal/adapters/postgresql/finalizationcodec
python3 -I -B conformance/finalizationstore/postgresql/materialization.py --output /tmp/aprime-codec-new
python3 -I -B scripts/check-historical-evidence.py --original-audit MATERIALIZATION
```

Последний runner требует новый output и установленный pinned Docker image, создаёт/удаляет только собственный контейнер без сети/ports/mounts. По умолчанию Go tests обходятся без PostgreSQL; runner явно передаёт export/import тестовые данные directories, тот же Go test сравнивает SQL output с независимо построенными domain proposals. Отсутствие переменной не объявляется SQL PASS.

Отдельный [Эксперимент по проекции SQL](../../../../conformance/readprojection/README.md) уже строит этот формат из scoped records и передаёт его этому codec/query: 7 GREEN groups, 14/14 mutants. Продолжение — настоящий [Go DB считыватель](../finalizationreader/README.md) и unchanged `conformance/finalizationstore.Run` через pgx: 10 групп / 57 PASS events. Full FZ/C5, registration и crypto этим не проверены.
