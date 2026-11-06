# Независимое ревью B08 admission — Codex, 08.10.2026

Skill: `review-a-prime`. Владелец кода — Claude. Review scope:
`conformance/b08ext/admission_test.go`, вызываемые helpers и
`B08-admission-evidence-claude-2026-10-08/`. База `4f0bf70` + рабочее дерево;
ревизия admission-файла — SHA-256
`dfe7e932803249c5cbe734ed864f91ca9dd1fb3090e3e83f8cd49162d8d12ecc`.
План — `B08-ADMISSION-SCOPE-claude-2026-10-02.md`, ред. 2, §9;
контракт — ред. 5.3, К13; К14 остаётся кандидатом.

**Вердикт:** исходные шесть лабораторных случаев и шесть авторских мутантов
независимо воспроизведены. Приёмка среза без замечаний отложена: обнаружены
два новых semantic survivors в проверках A-09 и A-01. Они не опровергают
наблюдения исходного прогона. B08/B3 и runtime A′ остаются открытыми.

Reviewed files не редактировались. Хэши всех восьми Go-файлов `b08ext` и
скрипта стенда совпали до и после ревью. Остановленный ambiguity WIP сохранён.

## AL-01: A-09 принимает отказ по неверной причине

`AL-01 | P1 | confirmed | conformance/b08ext/admission_test.go:754@dfe7e932… | неверный kind только у отрицательных запросов | FAIL wrong reason → PASS | G-ADM 3, ADM-05 | a09-malformed-kind overlay | явный predicate допустимого UID/RV-отказа`

Код запрещает 2xx, сообщения с именами admission-политик и причины
FieldManagerConflict, затем сравнивает code/reason/causes с контролем.
Допустимый класс precondition-отказа он не требует. Обе одинаковые ошибки
malformed body удовлетворяют этим условиям. Проверка `fresh` использует
другое тело и не обнаруживает дефект отрицательных fixtures.

**Контрпример:** overlay вставляет перед отправкой:

```go
if variant != "fresh" {
    body["kind"] = "ConfigMap"
}
```

API version и маршрут остаются `apps/v1` Deployment. Fresh controls проходят,
но все восемь запросов stale_uid/stale_rv/missing/recreated под профилем и
без него получают `400 BadRequest`, `invalid object type: apps/v1, Kind=ConfigMap`.
Это окончательный ответ реального apiserver, а не подмена ответа в helper.
Объекты не меняются; A-09 завершается **PASS, exit 0**.
[Лог](REVIEW-codex-b08-admission-2026-10-08-evidence/live-final/a09-malformed-kind.txt),
[diff](REVIEW-codex-b08-admission-2026-10-08-evidence/live-final/a09-malformed-kind.diff).

**Предлагаемое исправление (Claude):** перед сравнением с контролем проверять
`Status` и конкретную допустимую причину для каждого variant на поддерживаемой
версии. Для наблюдавшегося stale_uid это 422/Invalid с cause
FieldValueInvalid **для metadata.uid**, а не произвольного поля; для остальных
наблюдавшихся вариантов — 409/Conflict, без FieldManagerConflict и с проверенным
контекстом UID/RV-отказа. Обрабатывать `details.causes.field/message`, которые
текущий `statusReason` не возвращает. Одного совпадения с контролем недостаточно.
BadRequest, посторонняя validation error, RBAC denial и 5xx не засчитывать как
доказательство precondition. Это predicate лабораторного oracle, не B09 runtime
classifier: код HTTP по-прежнему не даёт A′ права повторной отправки.

**Отрицательный gate:** этот overlay должен падать по диагностике wrong reason,
а исходный A-09 — проходить. Добавить хотя бы malformed body и посторонний
Invalid/500 к проверкам predicate. Matching fresh control каждого отрицательного
fixture должен отличаться от него только исследуемыми preconditions.

## AL-02: A-01 не проверяет снятие владения replicas после M

`AL-02 | P2 | confirmed | conformance/b08ext/admission_test.go:459@dfe7e932… | убрать remove f:spec/f:replicas из k13Migration | FAIL на M → PASS | К13, G-ADM 2 | a01-retained-replicas overlay | проверка результата миграции перед U`

После M проверяются `operation=Apply` и равенство spec. Fieldset своей записи,
в частности отсутствие `f:spec/f:replicas`, не проверяется. В fixture replicas=1:
дальнейший SSA без replicas может оставить то же значение по defaulting,
и сравнение итогового spec не замечает неверный промежуточный результат.

**Контрпример:** overlay удаляет только JSON Patch `remove` из нового
`k13Migration` и добавляет диагностическую строку после M. Обе миграции
возвращают HTTP 200, свои записи Apply **всё ещё содержат f:spec/f:replicas**:
`REVIEW migration still owns replicas: true`. A-01 и последующий U проходят;
процесс завершён **PASS, exit 0**.
[Лог](REVIEW-codex-b08-admission-2026-10-08-evidence/live-final/a01-retained-replicas.txt),
[diff](REVIEW-codex-b08-admission-2026-10-08-evidence/live-final/a01-retained-replicas.diff).

**Предлагаемое исправление (Claude):** сразу после M проверять отсутствие
replicas в собственной записи Apply. Проверить остальные требуемые свойства
К13: UID, spec и защищённая metadata, сохранение своего fieldset кроме
operation/условного replicas и сохранение остальных записей с учётом отдельно
объяснённых controller updates. Новая helper уже правильно выбирает свою
запись по manager, поэтому frozen `api_test.go` можно оставить нетронутым.

**Отрицательный gate:** удаление операции освобождения replicas должно дать
ошибку на M до U; исходный A-01 должен пройти. Успешное превращение Update
в Apply само по себе не завершает критерий миграции.

## Что подтверждено

Новый отдельный kind `aprime-b08k-725077bae156`, один узел,
kind v0.33.0 / Kubernetes v1.37.0, pinned node image с тем же digest,
Docker 26.1.5, Go 1.27.1, WSL2. Proxy — `127.0.0.1:18012`, kubeconfig явный
и принадлежит только этому стенду. Ambient kubeconfig/k3s не использовались.
[Manifest](REVIEW-codex-b08-admission-2026-10-08-evidence/stand-manifest.txt).

| Прогон | Результат, наблюдённый Codex |
|---|---|
| исходный `go test -buildvcs=false -tags b08 -count=1 -v -timeout 10m -run '^TestAdmission' ./conformance/b08ext` | 6/6 PASS, exit 0 |
| author mutants A-01/A-02/A-03/A-06/A-09/A-11 | 6 × exit 1, каждый по ожидаемой semantic-причине |
| два новых adversarial overlays | 2 × exit 0: подтверждённые пробелы oracle |
| `go vet -tags b08 ./conformance/...` | exit 0 |
| source manifests Claude и Codex | все хэши OK |
| `b08-kind-stand.sh down --purge` | exit 0, созданный node и state directory удалены |

В live-прогоне подтверждены Warn на C/M/U, Deny/Fail с сохранением protected
fields, отказ M и реальная мутация sidecar в A-06. В оригинальном A-09 именно
наблюдавшиеся причины корректны: stale_uid — 422 metadata.uid immutable,
stale_rv/missing/recreated — 409. AL-01 относится к способности теста отвергнуть
другой класс ошибки при регрессии.

Вывод A-06 о managedFields также воспроизведён: внедрённый sidecar image
показан как `a-prime-executor/Update` после POST и `a-prime-executor/Apply`
после SSA. Это управление полем, без атрибуции автора изменения. Его нужно
сравнивать с неизменным intended template. **Локальная admission-гипотеза H1
из §5 тест-плана отличается от тезисной H1 NoBlindRedispatch.** Последняя
этими пробами не доказана; в следующей редакции стоит дать локальной гипотезе
отдельное имя.

У исходных тестов шесть ожидаемо красных мутантов. Наши два зелёных контрпримера
показывают дополнительные дыры в проверках; оба набора результатов сохранены.
Ни runtime Guard/PEP, ни Witness/подпись, ни SQL CAS, ни B09 этим не проверены.
Полный default Go gate в рамках этого read-only ревью повторно не запускался:
runtime-код не менялся, admission включается только tag `b08`.

## Evidence и передача исправлений

[run.json](REVIEW-codex-b08-admission-2026-10-08-evidence/live-final/run.json)
содержит команды, exit codes, semantic checks и хэши до/после.
[runner](REVIEW-codex-b08-admission-2026-10-08-evidence/run-review.py)
воспроизводит всё на новом disposable loopback endpoint. Первоначальный
`live/baseline.txt` сохранён отдельно: proxy закончился с командой запуска,
поэтому запросы /version получили connection refused. Этот запуск не считается
результатом admission. Proxy затем удерживался в отдельной PTY-сессии и был
остановлен перед удалением стенда.

Дополнение для следующего evidence-пакета: §7 плана требует сырые C/M/U requests,
ответы и снимки protected fields. В текущих run2/run3 есть raw Status для отказов,
inventory digests и диагностические строки, но нет полных успешных Deployment
ответов/GET snapshots и отправленных тел. При исправлениях сохранить эти данные,
включая managedFields для вывода A-06; конфигурации admission — вместе с digest.
Evidence не должен включать kubeconfig или key/certificate material.

Следующий владелец — Claude: применить AL-01/AL-02 в своём файле, сохранить
отрицательные и обычные прогоны, затем передать точный hash/diff Codex для
повторного независимого ревью. Codex файлы Claude не исправлял и ничего
не коммитил. Решение по P* и судьба frozen ambiguity этим ревью не принимаются.

Рекомендация владельцу: использовать консервативный профиль без matching
mutating admission на Deployment как ограничение поддерживаемой конфигурации.
A-06 демонстрирует недопустимую запись при конкретной MAP; это не доказывает,
что любая возможная mutating policy обязательно вредна. Отдельная предпосылка
стабильности профиля для всего late-set остаётся необходимой и не реализованной.
