# B08 admission, срез 6: A-14 — цепочка мутаторов с reinvocation на K13 Update (Claude), сдача на ревью

Дата: 15.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `89e04df` и рабочее дерево, не закоммичено. Основание: [план B08 admission](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §8 п.5 и строка A-14 в §2 (ред. 2.6). Владелец 15.10: «Следующий срез — reinvocation и порядок нескольких мутаторов; audit MAP пока отложи». Заявка, разведка и дизайн — в [WIP](WIP-claude-b08-admission-6-2026-10-15.md).

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, только для этого профиля.** Ревью Codex 15.10: рекомендовано к принятию, блокирующих замечаний нет ([ревью](REVIEW-codex-b08-admission6-2026-10-15.md), независимый прогон 62 PASS, 5/5 мутантов и фикстура пойманы). Коммит по указанию владельца 15.10. **G-ADM п.3 опровергнута и в цепочке с reinvocation**; выводы A-07/A-13 и второе основание К15 от числа мутаторов не зависят. К15 и К16 срез не меняет. B08, B3 и B09 открыты; Guard, PEP, классификатор B09 и профиль P\* не реализуются. Порядок нескольких webhook и webhook для системных пользователей в приёмку не входят.

## Главный результат

На v1.37.0 MutatingAdmissionPolicy вызывается **раньше** mutating webhook. Если webhook изменил объект, политика с `reinvocationPolicy: IfNeeded` вызывается **ещё раз**. Это видно в ответе dry-run и в сохранённом объекте: маркер политики `after-webhook`. Сервер webhook получает объект с маркером политики `before-webhook` и уже без `metadata.resourceVersion`.

| K13 SSA Update | `control` (без мутаторов) | `safe`: условный `remove` RV, reinvocation | `unsafe`: безусловный `remove` RV, reinvocation |
|---|---|---|---|
| fresh | 200 | 200, оба маркера, `after-webhook` | **403** `policy '…' … denied request: JSON Patch: error in remove …`, без записи |
| RV до сторонней записи | 409 | **200**, записано | 403, без записи |
| чужой UID, свежий RV | 422 `metadata.uid` | **200**, записано | 403, без записи |
| UID/RV удалённой и пересозданной цели | 409 | **200**, записано в новый объект | 403, без записи |

Это ответы принятого прогона ([`kind/baseline.txt`](B08-admission-6-evidence-claude-2026-10-15/kind/baseline.txt)). На каждый запрос в `safe` и `unsafe` сервер webhook получил ровно один настоящий вызов. Каждый раз объект нёс маркер политики `before-webhook` и не нёс RV. В `control` вызовов не было.

**Что это значит.**

- **Reinvocation не восстанавливает fencing.** Мутатор, который снимает preconditions и переносит повторный вызов (условный `remove`), снимает их и в цепочке. Поздний мутатор получает объект уже без RV и вернуть precondition не может: исходного значения у него нет. Вывод A-07/A-13 и второе основание К15 от числа мутаторов не зависят.
- **Reinvocation может случайно превратить обход в отказ** — и это отказ не того рода. Безусловный `remove` на повторном вызове падает, и `failurePolicy: Fail` отказывает **каждый** Update, свежий тоже. Записи нет (G-ADM п.1 выполнена), но это не precondition-отказ. Классификатор, принимающий любой 4xx за stale, ошибся бы. `preconditionRefusal` такой отказ не принимает; мутант, заставляющий его принять, проба ловит.
- **Число вызовов webhook на запрос не фиксировано.** В разведке webhook с `IfNeeded` перед другим webhook получил один запрос дважды (A, B, A). Oracle вызова A-13 и A-14 («хотя бы один») поэтому верен, а журнал сервера webhook нельзя читать как «один вызов — один запрос».
- **Dry-run отражает всю цепочку**, включая повторные вызовы (разведка, все сценарии; в пробе — активация обеих цепочек). Это данные к п.6 P\*, а не доказательство: TOCTOU сохраняется.

## Изменённые пути

| Путь | Что |
|---|---|
| `conformance/b08ext/admission_test.go` | `7afc057e…359a` → `23260436…46fd`. Добавлены: проба A-14; общий `webhookServer`, которым пользуется только A-14; сервер `markingServer` с `markCall`, `review`, `seen`, `calls`; `a14Policy`; предикат `policyPatchError`; четыре рычага мутантов; строка в шапке. Принятый код A-07/A-12/A-13 не менялся, только добавления. [diff к `89e04df`](B08-admission-6-evidence-claude-2026-10-15/admission_test.diff) |
| `handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md` | ред. 2.6: строка A-14 в §2, §8 п.5. [diff](B08-admission-6-evidence-claude-2026-10-15/plan.diff) |
| [`B08-admission-6-evidence-claude-2026-10-15/`](B08-admission-6-evidence-claude-2026-10-15/) | runner, прогон, разведка, гейт, хэши |
| этот файл, [WIP](WIP-claude-b08-admission-6-2026-10-15.md) | отчёт и заявка |

## A-14

**Разведка** — на отдельном стенде, до кода; это не evidence приёмки ([`exploration/`](B08-admission-6-evidence-claude-2026-10-15/exploration/)). Семь сценариев: MAP и webhook, два webhook, снимающий мутатор первым или вторым, `Never` или `IfNeeded`. Таблица — в WIP.

Неудачные прогоны разведки сохранены:

- **прогон 1** не увидел активации;
- **прогон 2** показал причину: мой сервер сравнивал путь вместе с query `?timeout=5s`, который добавляет apiserver;
- **прогон 4** отдельно проверил, что условный `remove` проходит проверку типов CEL.

**Мутаторы.**

- **Политика** (`a14Policy`) — одна на `safe` и одна на `unsafe`, `failurePolicy: Fail`, `reinvocationPolicy: IfNeeded` (`a14Reinvoke`), только пользователи не `system:`. Её JSON Patch:
  - снимает RV: в `safe` условно (`a14StripRV`), в `unsafe` безусловно (`a14GuardAll` делает его условным);
  - подставляет UID из `oldObject`;
  - пишет маркер `…/a14-map` = `after-webhook`, если маркер webhook уже есть, иначе `before-webhook` (`a14Marks`).
- **Webhook** (`markingServer` на общем `webhookServer`, конфигурация `mutatingWebhook` из A-13, `Never`) только добавляет маркер `…/a14-webhook`. Он записывает, был ли в объекте маркер политики и RV.

**Подготовка** — как в A-07: по четыре Deployments через K13 в `safe`, `unsafe` и `control`; все сторонние записи, удаление и пересоздание — до установки мутаторов.

| Шаг | Oracle |
|---|---|
| активация `safe` | dry-run свежего U: 200, маркер webhook и маркер политики `after-webhook`; иначе NOT EXERCISED |
| активация `unsafe` | dry-run свежего U: 403 с именем политики и `JSON Patch` (`policyPatchError`), сервер видел dry-run вызов; иначе NOT EXERCISED |
| каждый запрос | в `safe` и `unsafe` сервер видел хотя бы один настоящий вызов, в `control` — ни одного; каждый вызов видел маркер политики `before-webhook` и, где политика снимает RV, объект без RV |
| `safe` | fresh и каждый stale SSA-вариант записаны; записанный объект = текущий + `app.image` + оба маркера (`after-webhook`) + revision; отказ stale — NOT REFUTED |
| `unsafe` | каждый вариант, включая fresh, — отказ `policyPatchError`; защищённые поля без изменений; `preconditionRefusal` для stale-вариантов должен вернуть ошибку |
| `control` | fresh записан без маркеров; stale-варианты отказывают по предикату A-09 |
| inventory до/после | равны |

## Результаты

Runner [`run-admission6.py`](B08-admission-6-evidence-claude-2026-10-15/run-admission6.py) получен из `run-admission5.py`. Отличаются мутанты, новый тест, порт `18006` и префиксы. Порядок тот же: новый стенд kind, весь пакет с `-race` и 20 раундами как регрессия, мутанты через `-overlay` без `-race`, снятие стенда. Мутант засчитывается, только если пакет собрался, тест упал и в выводе есть ожидаемая диагностика.

**Прогон 1 — принятый** ([`kind/`](B08-admission-6-evidence-claude-2026-10-15/kind/), [`result.json`](B08-admission-6-evidence-claude-2026-10-15/kind/result.json)). Runner `43152df4…`, 14.10 21:30–21:43 UTC (15.10 00:30–00:43 MSK), кластер `aprime-b08k-26e760ce4d99`, node `kindest/node:v1.37.0@sha256:a1ed56cf…`.

- **База:** exit 0, весь пакет. 32 теста верхнего уровня PASS (из них A-14) и 30 подтестов PASS — всего 62 PASS, 0 FAIL, 0 SKIP. Циклические ambiguity-пробы — 20 раундов, это регрессия. A-07 и A-13 в том же прогоне снова дали опровержение.
- **Мутанты и фикстура:** все пять exit 1 по ожидаемой диагностике.

| Прогон через overlay | Диагностика |
|---|---|
| a14-not-reinvoked (`a14Reinvoke=false`) | `NOT EXERCISED: A-14 safe chain reinvokes the policy after the webhook not observed within 1m0s` |
| a14-keeps-rv (`a14StripRV=false`) | `NOT REFUTED: under the reinvoked chain the stale SSA Update was refused for [stale_rv recreated]` |
| a14-unsafe-guarded (`a14GuardAll=true`) | `NOT EXERCISED: A-14 unsafe chain fails on the reinvoked policy not observed within 1m0s`: с условным `remove` политика на повторном вызове не падает |
| a14-predicate-accepts-anything (`preconditionRefusal` возвращает `nil` вместо последней ошибки) | `A-14 stale_rv in … (unsafe): the policy error was accepted as the stale_rv precondition refusal: HTTP 403 …` |
| neg-a14-no-marker (`a14Marks=false`) | `NOT EXERCISED: A-14 safe chain reinvokes the policy after the webhook not observed within 1m0s` |

- **Прочее:** 781 с, wall равен monotonic, сна хоста нет. Стенд снят, state directory удалён. `conformance/b08ext/*.go` и скрипт стенда до и после те же. Минимальный `MemAvailable` 3,32 GiB.

Неудачных прогонов приёмки нет. До запуска на стенде разведки были smoke A-14 (PASS) и ручной smoke пяти мутантов ([`exploration/`](B08-admission-6-evidence-claude-2026-10-15/exploration/)).

**Гейт** ([`gate.sh`](B08-admission-6-evidence-claude-2026-10-15/gate.sh) → [`gate.txt`](B08-admission-6-evidence-claude-2026-10-15/gate.txt)): все 9 шагов exit 0.

- `sha256sum` исходника;
- build, vet, vet `-tags b08`;
- `go test ./...`;
- офлайн `-race -tags b08` пакета;
- `gofmt -l .`, `git diff --check`;
- [`anchors6.py`](B08-admission-6-evidence-claude-2026-10-15/anchors6.py) `89e04df`: 43 уникальных якоря прежних runner'ов, включая `run-admission5.py`; изменено 0. `anchors6.py` — это `anchors5.py` с новыми именами. Единственное совпадение — литерал `webhook config` из скрипта разведки среза 5, не якорь.

**Дерево при гейте:** HEAD `89e04df` и этот срез. Других незакоммиченных изменений, кроме постороннего `qodana.yaml`, не было.

## Границы

- **Один профиль.** kind v1.37.0 на этом хосте.
- **Одна цепочка: MAP, затем webhook.** Порядок двух webhook и их повторные вызовы наблюдались только в разведке (сценарий s4) и в приёмку не входят. Сочетание с validating-политиками не испытано.
- **Мутаторы не трогают пользователей `system:`.**
- **Отказ в `unsafe`** — свойство конкретной политики (безусловный `remove`), а не защита: условная версия той же политики снимает preconditions (мутант `a14-unsafe-guarded`). Профиль с такой политикой нерабочий и под К15 неподдерживаемый.
- **Объяснение порядка фаз** (MAP раньше webhook, reinvocation после изменения) — факт поведения этой версии, а не утверждение о любой версии.

## Следующий шаг

Ревью Codex по `review-a-prime` выполнено 15.10: [рекомендовано к принятию](REVIEW-codex-b08-admission6-2026-10-15.md). Для повторной перепроверки достаточно:

```sh
python3 -I -B handoff/B08-admission-6-evidence-claude-2026-10-15/run-admission6.py --bin-dir ~/.local/aprime-b08-bin --output <новый каталог>
```

Нужен стенд kind на этом хосте; хост не усыплять около 13 минут. Коммит — по указанию владельца 15.10. Audit MAP (§8 п.4) отложен по указанию владельца.
