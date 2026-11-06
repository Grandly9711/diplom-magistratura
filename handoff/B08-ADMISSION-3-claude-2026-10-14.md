# B08 admission, срез 3: A-12 — явный `allowed:false` от webhook-сервера (Claude), сдача на ревью

Дата: 14.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `5eef776` и рабочее дерево, не закоммичено. Основание: [план B08 admission](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §2 после таблицы и §8 п.5; владелец 14.10: «пока займись пунктом 3». Заявка и дизайн: [WIP](WIP-claude-b08-admission-3-2026-10-14.md).

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, только для этого профиля.** Ревью Codex 14.10: рекомендовано к принятию, блокирующих замечаний нет ([ревью](REVIEW-codex-b08-admission3-2026-10-14.md), независимый прогон 58 PASS, все мутанты и фикстуры пойманы). Ждёт решения владельца о коммите. B08, B3 и B09 открыты; Guard, PEP, классификатор B09 и профиль P\* не реализуются. A-07, mutating webhook и reinvocation не покрыты.

## Изменённые пути

| Путь | Что |
|---|---|
| `conformance/b08ext/admission_test.go` | `b7467806…5be2` → `40cd0063…c2`: проба A-12, офлайн `TestWebhookDecisionPredicate`, три случая в `TestPreconditionRefusalPredicate`, два рычага мутантов, хелперы ниже. [diff к `5eef776`](B08-admission-3-evidence-claude-2026-10-14/admission_test.diff) |
| `handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md` | ред. 2.2: строка A-12 в §2, §8 п.5. [diff](B08-admission-3-evidence-claude-2026-10-14/plan.diff) |
| [`B08-admission-3-evidence-claude-2026-10-14/`](B08-admission-3-evidence-claude-2026-10-14/) | runner, три прогона, проверка якорей, гейт, хэши |
| этот файл, [WIP](WIP-claude-b08-admission-3-2026-10-14.md) | отчёт и заявка |

Остальные файлы пакета и скрипт стенда не менялись: [`source.sha256`](B08-admission-3-evidence-claude-2026-10-14/source.sha256).

Изменения в принятом коде того же файла:

- Поиск адреса хоста вынесен из `tarpit` в `standHost`. Поведение тарпита и его текст ошибки прежние.
- `preconditionRefusal` (oracle A-09) теперь отвергает решение webhook до проверки варианта (ниже, A-12b). Для ответов без префикса webhook логика прежняя.
- Изменилась doc-строка `webhookAt`.

Якоря runner'ов сохранены. [`anchors.py`](B08-admission-3-evidence-claude-2026-10-14/anchors.py) собирает строковые литералы всех `.py` в `handoff/`, которые встречаются в `admission_test.go@5eef776`. 25 из них уникальны, то есть могут быть якорями замены, и все по-прежнему встречаются ровно один раз. 16 повторяющихся — подстроки диагностик. Имена новых констант не длиннее `activateFor`.

## A-12

**Сервер.** HTTPS-сервер в процессе теста слушает адрес хоста в docker-сети стенда (`172.18.0.1`), тот же приём, что у тарпита A-04. Его сертификат на этот IP выпускает одноразовый CA теста (ECDSA P-256, срок 1 ч). PEM CA передаётся в `caBundle`, ключи остаются в памяти. Сервер разбирает AdmissionReview v1, записывает каждый вызов и решает только по `app.image`:

| Образ | Ответ сервера |
|---|---|
| X | `allowed:false`, 403 `Forbidden` с маркером раунда |
| Z (имитатор) | `allowed:false`, 409 `Conflict` с текстом настоящего RV-отказа |
| иначе | `allowed:true` |

Webhook: `Fail`, `timeoutSeconds: 5`, Deployment UPDATE в namespace пробы. Сервер закрывается после удаления конфигурации благодаря порядку cleanup.

**Активация, факт 1 плана §3:** собственная запись сервера о dry-run вызове на X. Она не предполагает класс ответа (см. «Прогоны 1–2»).

| Шаг (K13 Update, свежие UID/RV) | Oracle |
|---|---|
| **A-12a**, U на X | защищённые поля без изменений; ответ 4xx с префиксом `admission webhook "<hook>" denied the request:` и маркером, то есть решение webhook, а не `failed calling webhook` (A-03/A-04); сервер записал не-dry-run вызов (факт 2) |
| **A-12b**, U на Z | защищённые поля без изменений; сервер записал вызов; префикс webhook на месте; клиент получил 409 `Conflict` без causes; `preconditionRefusal("stale_rv")` его **отвергает** |
| control, U на разрешённый образ | 200, меняется только `app.image`, сервер записал вызов |
| inventory до/после | равны |

**A-12b — опровержение, которое закрывает пробел в моём oracle.** У отказа webhook код, reason и causes выбирает сам webhook, а apiserver только приписывает префикс к message (`ToStatusErr`). Живьём при свежих UID/RV клиент получил:

```
HTTP 409 {"kind":"Status","status":"Failure","reason":"Conflict","code":409,
 "message":"admission webhook \"a12-….b08.aprime.test\" denied the request: Operation cannot be fulfilled on deployments.apps \"a12\": the object has been modified; please apply your changes to the latest version and try again"}
```

Прежний `preconditionRefusal` (A-09, принят на ревью AL-01) смотрел только на код, reason, отсутствие causes и подстроку. Такой ответ он засчитал бы как `stale_rv`. Офлайн это подтверждено: без новой проверки три имитации (`stale_rv`, `missing`, `stale_uid`) проходят как отказ по precondition, с ней — отвергаются. Живьём мутант `a12-precondition-trusts-code` падает с `a webhook decision was accepted as the stale_rv precondition refusal`. На A-09 это не влияло: в его профиле нет отвечающего webhook. Но любая будущая классификация «409 значит отказ по RV» для A′ неверна, пока в цепочке может быть webhook. Различает только префикс сообщения.

**Наблюдения, не oracle:**

- Webhook видит SSA PATCH пробы как `operation: UPDATE` с `options.kind: UpdateOptions` и `fieldManager: a-prime-executor`.
- Dry-run вызовы приходят с `dryRun: true` и тоже записываются.
- 403 из A-12a тоже передан без изменений: `reason: Forbidden`, `code: 403`.

## Результаты

Runner [`run-admission3.py`](B08-admission-3-evidence-claude-2026-10-14/run-admission3.py) (`3aff8c7a…`) получен из `run-admission2.py`: отличаются только мутанты, новые тесты, порт и префиксы. Базовые шаги, хэши, проверка сна и замер памяти — из `run-ambiguity.py`. Runner поднимает новый стенд kind, гоняет весь пакет с `-race` и `APRIME_B08_RACE_ROUNDS=20` как регрессию, затем через `-overlay` прогоняет мутанты и фикстуры без `-race` и снимает стенд. Каждый мутант засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая диагностика. Запуск: [`run-all.sh`](B08-admission-3-evidence-claude-2026-10-14/run-all.sh) через `setsid nohup`.

**Прогон 3 — принятый** ([`kind/`](B08-admission-3-evidence-claude-2026-10-14/kind/), [`result.json`](B08-admission-3-evidence-claude-2026-10-14/kind/result.json)): 14.10 11:15–11:21 UTC, кластер `aprime-b08k-857c185b3f60`, node `kindest/node:v1.37.0@sha256:a1ed56cf…`.

- **База:** exit 0, весь пакет: 28 тестов верхнего уровня (22 живых, 6 офлайн) и 30 подтестов PASS, 0 FAIL, 0 SKIP. Циклические ambiguity-пробы — 20 раундов, это регрессия, а не их приёмка.
- **Мутанты и фикстуры:** все шесть exit 1 по ожидаемой диагностике.

| Прогон через overlay | Диагностика |
|---|---|
| a12-allows-forbidden (`a12Decides=false`) | `G-ADM 1 violated: the forbidden image changed protected fields (HTTP 200)` |
| a12-call-fails (`a12Answers=false`) | `Update to the forbidden image was not refused by the decision of …: HTTP 500 … failed calling webhook …` |
| a12-precondition-trusts-code (live) | `a webhook decision was accepted as the stale_rv precondition refusal: HTTP 409 reason="Conflict" …` |
| a12-precondition-trusts-code-offline | `webhook shaped as stale rv / missing / stale uid: predicate error <nil>, want accepted=false` |
| neg-a12-no-record (сервер не записывает вызовы) | `NOT EXERCISED: A-12 webhook called on the forbidden image not observed within 1m0s` |
| neg-a12-real-unrecorded (записывает только dry-run) | `NOT EXERCISED: the server saw no call for the real Update to the forbidden image` |

- **Прочее:** 323,6 с, сна хоста нет, стенд снят, `conformance/b08ext/*.go` и скрипт стенда до и после те же. Минимальный `MemAvailable` 3,82 GiB, IDE закрыта.

**Прогоны 1–2 — неудачная история, сохранена.**

- **Прогон 1** ([`kind-run1-activation-by-class/`](B08-admission-3-evidence-claude-2026-10-14/kind-run1-activation-by-class/)). База зелёная, но мутант `a12Decides=false` упал на NOT EXERCISED, а не на G-ADM 1. Активация ждала ответа класса «решение или сбой вызова», а пропускающий сервер отвечает dry-run 200. Это изъян моей активации, а не сервера. Исправлено: факт 1 теперь берётся из записи сервера о dry-run вызове.
- **Прогон 2** ([`kind-run2-fixture-diagnostic/`](B08-admission-3-evidence-claude-2026-10-14/kind-run2-fixture-diagnostic/)). Код уже в нынешнем виде (`40cd0063…`). Четыре мутанта убиты. Фикстура «сервер не записывает вызовы» тоже дала верный NOT EXERCISED, но на активации, а не на ожидаемом факте 2. Код не менялся: фикстура разделена на две в runner'е, и прогон повторён целиком на тех же hashes.

**Гейт** ([`gate.sh`](B08-admission-3-evidence-claude-2026-10-14/gate.sh) → [`gate.txt`](B08-admission-3-evidence-claude-2026-10-14/gate.txt)), все exit 0:

- build, vet, vet `-tags b08`;
- `go test ./...`;
- офлайн `-race -tags b08` пакета;
- `gofmt -l .`, `git diff --check`;
- `anchors.py`.

Дерево при гейте — HEAD `5eef776`, этот срез и незакоммиченный срез Codex AP-02 (`attemptstore`, `effect`, `application/ports.go`).

## Границы

- **Один профиль.** kind v1.37.0 на этом хосте. На стенде вне этого хоста адреса нет, и проба получает статус NOT EXERCISED, как A-04.
- **Сервер — тестовая фикстура, не Guard и не PEP.** TLS проверяет только `caBundle` теста. Аутентификация apiserver перед webhook не настраивалась, подмена ответа на пути не исследовалась.
- **Префикс `admission webhook "…" denied the request`** — свойство `ToStatusErr` этой версии, проверенное на одном стенде, а не гарантия API. Если в будущих версиях его не будет, классификацию надо перепроверить.
- **Имитировался только 409 из A-12b.** Имитации `missing` и `stale_uid` проверены офлайн. Что webhook может прислать произвольные `details.causes`, живьём не проверялось.
- **Не покрыты:** mutating webhook, reinvocation, A-07.

## Следующий шаг

Ревью Codex по `review-a-prime` выполнено 14.10: [рекомендовано к принятию](REVIEW-codex-b08-admission3-2026-10-14.md). Для повторной перепроверки достаточно:

```sh
python3 -I -B handoff/B08-admission-3-evidence-claude-2026-10-14/run-admission3.py --bin-dir ~/.local/aprime-b08-bin --output <новый каталог>
```

Нужен стенд kind на этом хосте; IDE лучше закрыть (память). Коммит — по решению владельца.
