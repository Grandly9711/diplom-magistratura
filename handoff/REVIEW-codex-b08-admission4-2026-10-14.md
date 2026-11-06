# Ревью Codex: B08 admission A-07, срез 4 — 14.10.2026

Рецензент — Codex, skill `review-a-prime`, только чтение владельческого среза.
Основание: [отчёт Claude](B08-ADMISSION-4-claude-2026-10-14.md).
HEAD `911b2f1`, незакоммиченный A-07. Код Claude, его план, runner и evidence
не редактировались. Отдельное расширение Codex по N-5 описано в
[своём ответе](REVIEW-RESPONSE-codex-n05-2026-10-14.md) и не входит в A-07.

## Решение и scope

**Рекомендую принять A-07 как воспроизводимое опровержение G-ADM п.3 для
этого admission-профиля. Блокирующих замечаний к срезу не найдено.**
На новом kind-стенде весь пакет дал **60 PASS, 0 FAIL, 0 SKIP** под `-race`;
все семь mutants/negative fixtures отказали по ожидаемым причинам.
Отсутствие найденного контрпримера не доказывает отсутствия ошибок.

Рассмотрены полный diff `conformance/b08ext/admission_test.go`, строка A-07
и §8 п.3 в плане, helpers К13, predicates, scope/inventory oracle,
cleanup, runner и его базовые helpers. [Diff](REVIEW-codex-b08-admission4-2026-10-14-evidence/reviewed.diff)
совпадает с diff Claude к `0d79393`: более новые commits этого файла не меняли.
Admission source SHA-256:
`d0dbc0ba2acec3b1c1d00886a8ce9532bdfb3ae61a5c7d7891f78c7fb5251cee`.
[Закреплённые inputs](REVIEW-codex-b08-admission4-2026-10-14-evidence/sources.sha256),
[manifest приёмки](REVIEW-codex-b08-admission4-2026-10-14-evidence/acceptance-summary.json).

Это исследовательский conformance срез. **B08/B3/B09 остаются открытыми**;
Guard, PEP, enforcement P*, PostgreSQL, mutating webhook/reinvocation,
системные пользователи и другие версии не входят в приёмку.

## Независимо наблюдённое поведение

MAP снимает RV и заменяет UID на UID текущего объекта. Запросы — точные
SSA Update К13 с dedicated fieldManager, `force=false` и исходными UID/RV.

| Запрос | Без MAP | Под MAP |
|---|---|---|
| Fresh SSA | 200 | 200, сохранён маркер |
| SSA со stale RV | 409 | **200**, image изменён |
| SSA с чужим UID и свежим RV | 422, cause `metadata.uid` | **200**, image изменён |
| SSA с UID/RV удалённого объекта | 409 | **200**, записано в пересозданный объект с другим UID |
| JSON Patch с stale RV в `test` | 422, без записи | 422, без записи |
| JSON Patch с UID/RV удалённого объекта в `test` | 422, без записи | 422, без записи |
| Matching fresh JSON Patch для каждого отказа | 200 | 200, сохранён маркер |

Точные UID/RV и ответы извлечены из независимого raw лога в
[a07-matrix.json](REVIEW-codex-b08-admission4-2026-10-14-evidence/a07-matrix.json):
12 основных запросов, ещё четыре matching fresh controls. Для `recreated`
под MAP проверены разные sent/current UID и равные current/stored UID.

## Проверка oracle и fixture

1. **Достигнута мутация.** Активация требует marker в ответе matching
   fresh dry-run; malformed policy или недостигнутая фаза не превращаются
   в свидетельство. Все операции одного MAP JSON Patch применяются вместе;
   marker на записанном объекте и отдельные keeps-RV/keeps-UID варианты
   подтверждают роль обеих операций. Marker-only MAP сама fencing не снимает.
2. **Подготовка отделена от опыта.** Все Create, сторонние изменения,
   удаления по UID и recreate сделаны до установки MAP. Она выбирает только
   namespace опыта и исключает `system:` users. Соседний namespace даёт
   refusal controls; активация не меняет объект благодаря dry-run.
3. **Решает сохранённое состояние.** После каждого ответа выполняется
   fresh settled GET. Scope сравнивается с состоянием текущего объекта,
   меняя только app.image, marker и точный шаг controller revision.
   При отказе весь protected scope сохраняется. Ответ 2xx сам по себе
   не засчитывается как удачное опровержение.
4. **JSON Patch refusal имеет положительный контроль.** Общий класс
   422 Invalid без causes не идентифицирует операцию `test` самостоятельно.
   Тот же patch со свежими UID/RV проходит; под MAP он имеет marker.
   Offline predicate отвергает UID validation, RV conflict, webhook decision
   и policy denial. Новые offline mutants обнаружены по именованным причинам.
5. **Границы inventory сохранены.** Равные inventory до/после не используются
   как доказательство стабильности цепочки в окне. Предыдущие ADM-04/A-08
   ограничения остаются. Все 32 уникальных якоря прежних runner'ов сохранены;
   `anchors4.py 0d79393` наблюдался с exit 0.
6. **Lifecycle.** Fixture cleanup удаляет scoped admission objects; runner
   снимает только собственный свежий стенд. Kubeconfig/ключи оставались в
   state directory; в evidence скопирован только публичный manifest.
   Down/purge exit 0, state directory удалён, source hashes до/после равны.

## Сверка объяснения по исходникам

Порядок фаз отдельно проверен по официальному исходному коду **v1.37.0**.
Это поддерживает объяснение наблюдения, но не расширяет матрицу live evidence.

- Handler применяет patch перед mutating admission. JSON Patch операции
  вычисляются над текущим объектом в этом первом шаге; неуспех даёт 422
  прежде admission. Handler повторно получает актуальный объект при
  запросах обновления из storage loop. [patch.go](https://raw.githubusercontent.com/kubernetes/kubernetes/v1.37.0/staging/src/k8s.io/apiserver/pkg/endpoints/handlers/patch.go).
- Store получает объект после этих преобразований, затем сравнивает его
  RV с текущей версией. При пустом RV и разрешённом unconditional update
  подставляет текущую версию; Deployment разрешает эту ветку.
  [store.go](https://raw.githubusercontent.com/kubernetes/kubernetes/v1.37.0/staging/src/k8s.io/apiserver/pkg/registry/generic/registry/store.go),
  [Deployment strategy](https://raw.githubusercontent.com/kubernetes/kubernetes/v1.37.0/pkg/registry/apps/deployment/strategy.go).
- `BeforeUpdate` вызывает общую проверку metadata; она требует равенства
  нового UID и UID сохранённого объекта. После замены UID на значение
  oldObject эта проверка не видит отправленного stale UID.
  [rest/update.go](https://raw.githubusercontent.com/kubernetes/kubernetes/v1.37.0/staging/src/k8s.io/apiserver/pkg/registry/rest/update.go),
  [objectmeta.go](https://raw.githubusercontent.com/kubernetes/kubernetes/v1.37.0/staging/src/k8s.io/apimachinery/pkg/api/validation/objectmeta.go).

Вывод об обходе SSA следует из повторённых live запросов, а причинное
объяснение — из этой сверки. Это не утверждение о любой версии/ресурсе
или независимое доказательство всех interleavings JSON Patch.

## Наблюдавшиеся команды и результаты

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/B08-admission-4-evidence-claude-2026-10-14/run-admission4.py --bin-dir /home/user/.local/aprime-b08-bin --output handoff/REVIEW-codex-b08-admission4-2026-10-14-evidence/kind --rounds 20
```

Exit **0**, **626.0 s** wall/monotonic, suspension нет. Go `go1.27.1
linux/amd64`, Docker `26.1.5+dfsg1`, kind `v0.33.0`, kubectl/API `v1.37.0`.
Свежий кластер `aprime-b08k-b9d6dd98eb26`; image
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
[Stand manifest](REVIEW-codex-b08-admission4-2026-10-14-evidence/kind/stand-manifest.txt),
[result.json](REVIEW-codex-b08-admission4-2026-10-14-evidence/kind/result.json).

| Проверка | Наблюдение |
|---|---|
| Весь пакет, `-race -tags b08 -count=1`, rounds=20 | exit 0; 30 top-level + 30 subtests PASS, 0 FAIL/SKIP |
| a07-keeps-rv | exit 1; NOT REFUTED для `[stale_rv recreated]` |
| a07-keeps-uid | exit 1; NOT REFUTED для `[stale_uid recreated]` |
| a07-marker-only | exit 1; NOT REFUTED для всех трёх SSA вариантов |
| a07-json-without-test | exit 1; JSON Patch json_rv неожиданно записан |
| a07-json-predicate-ignores-causes-offline | exit 1; stale UID ошибочно принят предикатом |
| a07-json-predicate-ignores-policy-offline | exit 1; policy denial ошибочно принят предикатом |
| neg-a07-no-marker | exit 1; NOT EXERCISED на активации |
| down/purge | exit 0; state directory удалён |

Baseline запускался с `-race`, mutants — без `-race`, как указано в runner.
Все kills проверены по точному имени FAIL и diagnostic, без build/setup
failure, data race, SKIP или host suspension. Min MemAvailable 4,050,796 kB.
Inputs до/после равны, совпадают с текущим деревом и accepted run Claude.

Дополнительно наблюдались build, vet, vet `-tags b08`, общий test и test-race,
gofmt/diff-check — все exit 0 на неизменных hashes. Логи —
[gates-sandbox](REVIEW-codex-b08-admission4-2026-10-14-evidence/gates-sandbox/checks.json)
и [gates-tests](REVIEW-codex-b08-admission4-2026-10-14-evidence/gates-tests/checks.json).
Sandbox отказал Docker socket и legacy httptest TCP socket; неудачные
попытки сохранены отдельно, успешные прогоны выполнены вне sandbox.
Fake shell tests не повторялись: стендовые скрипты не изменены.

## Ограничения, контракт и следующий владелец

Для K13/B3 body UID/RV теперь имеют подтверждённую необходимую предпосылку:
mutating admission не может снять/подменить эти поля. Это условие само по
себе недостаточно для пригодности P: другие пробы уже показали изменение
намерения, а A-08 — drift между snapshots. Установка таких MAP в late-set
делает профиль непригодным для условного B3. Профиль с непроверенной
стабильностью admission уже запрещён B3-01; enforcement ещё TARGET.

Результат JSON Patch — данные для отдельного выбора wire protocol. Замена
К13 на JSON Patch не принимается этим ревью: ownership/managedFields,
миграция и конкурентные/поздние записи требуют своих критериев и live gates.
MAP для системных пользователей, mutating webhook/reinvocation и новые
версии требуют отдельного расширения. Нет runtime proof для retry/NO_EFFECT.

Следующий владелец — владелец репозитория: решение о коммите A-07 с этим
ревью. Владелец контракта уточняет поддерживаемый admission-профиль и proof
его стабильности до реализации B3; A-07 его не включает. N-5 Codex отдельно
передан Claude/Astra на перепроверку. Codex ничего не коммитил.
