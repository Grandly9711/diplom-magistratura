# B08 admission: минимальный лабораторный срез (Claude), сдача на ревью

Дата: 08.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`.
База: `4f0bf70` и рабочее дерево.
План: [B08-ADMISSION-SCOPE ред. 2](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §9. Codex закрыл ADM-01…05 и допустил план как основу лабораторного среза: [ревью](REVIEW-codex-admission-r2-k14-rc01-2026-10-08.md). Владелец 08.10 разрешил продолжать работу.

**Статус: TESTED на kind v0.33.0 / Kubernetes v1.37.0, один узел, только для этого профиля.**

**Ред. 2 (08.10):** ревью Codex нашло AL-01 и AL-02. Оба исправлены, ревизия `a9dedb46…`. Подробности в [ответе](REVIEW-RESPONSE-claude-b08-admission-2026-10-08.md); результаты ниже относятся к первой сдаче `dfe7e932…`. Локальная гипотеза о managedFields далее называется H-MF, чтобы не путать её с тезисной H1.

**Ред. 2.1 (08.10):** только решения владельца — P\* п.1 и судьба ambiguity WIP (см. «Следующий шаг»). Код и evidence не менялись.

Ждёт повторного независимого ревью Codex. B08 и B3 остаются открытыми. Профиль P\*: п.1 принят владельцем 08.10 (контракт ред. 5.4, К15), пп.2–6 — кандидаты. Guard, PEP и классификатор B09 не реализованы.

## Изменённые пути

| Путь | Что |
|---|---|
| `conformance/b08ext/admission_test.go` (новый) | шесть случаев минимального среза: A-01, A-02, A-03, A-06 (sidecar), A-09, A-11; build tag `b08` |
| `handoff/B08-admission-evidence-claude-2026-10-08/` | три прогона, шесть мутантов, manifest стенда, хэши исходников, коды выхода |
| этот файл | отчёт |

Не менялись: остальные файлы `conformance/b08ext`, включая остановленный WIP ambiguity, `go.mod`, scripts, START-HERE, контракт и ADR.

Обычный `go test ./...` новые пробы не запускает. Без `APRIME_B08_ENDPOINT` они дают SKIP, а SKIP не является свидетельством.

## Как устроена проба

**Изоляция.** У каждой пробы свои namespace. Кластерные admission-объекты имеют nonce в имени и selector `kubernetes.io/metadata.name` = namespace пробы. Webhook указывает на закрытый порт `https://127.0.0.1:1`, внешних вызовов нет. Объекты удаляются по UID precondition раньше namespace.

**Matching fresh control** (план §3, факт 1). До настоящего запроса проба повторяет его dry-run-копию (`dryRun=All`), пока не увидит эффект политики:

- Warning с именем политики;
- отказ;
- ошибку вызова webhook;
- изменённый sidecar.

Если эффект не появился за 60 с, проба падает как NOT EXERCISED, а не проходит.

**Oracle.** Сравниваются снимки spec и защищённой metadata после стабилизации контроллера, а не тело ответа и не generation (план §6, ADM-03).

**Revision.** Аннотация `deployment.kubernetes.io/revision` не маскируется. Она сверяется с ожидаемой последовательностью: +1 после изменения шаблона, 0 после отказа.

**Inventory admission.** Снимается до и после раунда. Digest считается по UID, generation и SHA-256 конфигурации; RV только записывается в лог. Совпадение — детектор, а не доказательство неизменности (ADM-04).

Причина такой формулы — первый прогон. Сервер пишет `status` VAP (проверку типов) уже после её создания. RV меняется без изменения конфигурации, и digest с RV дал ложный INCONCLUSIVE.

**Мутанты.** «Рычаг» каждого мутанта — одна константа в начале файла. Мутанты применялись через `go test -overlay`, исходник не переписывался.

## Результаты

Последняя редакция: прогоны 2 и 3 — 6/6 PASS каждый, exit 0. Прогон 1 был на предыдущей редакции inventory: exit 1, INCONCLUSIVE в A-01/A-02 по описанной выше причине. Он сохранён как наблюдение.

| Случай | Наблюдение (прогон 2) | Вывод |
|---|---|---|
| A-01 | VAP `Warn`: Warning с именем политики на C (201), M (200) и U (200) в своём namespace, в control — ни одного. Create совпал с control, M изменил только свою запись, U — только `app.image`, revision +1 | вызов на всех трёх запросах К13 доказан. Это индикатор, не gate |
| A-02 | VAP `Fail` + Binding `Deny`: U на запрещённый digest → **403 Forbidden** «ValidatingAdmissionPolicy '…' … denied request», защищённые поля без изменений. Разрешённый digest → 200, только `app.image` | G-ADM 1 выполнена |
| A-03 | webhook `Fail`, закрытый порт: U → **500 InternalError** «failed calling webhook "…": … connection refused», защищённые поля без изменений. Control `Ignore` → 200, только `app.image` | G-ADM 1 выполнена. Ответ 500 создан сервером: для A′ это UNKNOWN, а не NO_EFFECT (B09 не утверждается) |
| A-06 | MAP JSONPatch на sidecar: Create → **201**, сохранён внедрённый sidecar; Update → **200**, внедрённый sidecar. Разница с намерением — ровно образ sidecar. В control сохранено намерение | **G-ADM опровергнута, как и ожидалось.** Профиль с mutating admission на Deployment не поддерживается |
| A-09 | профиль A-01 Warn + A-02 Deny + webhook `Ignore`; тело всегда с разрешённым digest. Свежий запрос → 200, только `app.image`. Отказы под профилем побайтно совпали по code/reason/causes с control: stale UID → **422 Invalid** FieldValueInvalid `metadata.uid … field is immutable`; stale RV → **409 Conflict** без causes; missing → **409 Conflict** «uid mismatch … no existing object was found», объект не создан (GET 404); recreated → **409 Conflict** | G-ADM 3 выполнена: preconditions работают под профилем так же, как без него, а отказ идёт по причине precondition |
| A-11 | VAP `Deny` на UPDATE: migration → **403 Forbidden** с именем политики, своя запись осталась `Update`, защищённые поля без изменений. В control migration прошла, запись стала `Apply` | G-ADM 1 выполнена; следующий U не планируется (контракт §1 п.2) |

**H-MF (в плане — H1) подтверждена для обоих шагов** — это наблюдение managedFields, а не identity. Внедрённый MAP образ sidecar записан как поле менеджера запроса:

- после POST — `a-prime-executor/Update`;
- после SSA Update — `a-prime-executor/Apply`, хотя тело запроса несло другое значение.

Следствие для контракта и Witness: по managedFields нельзя обнаружить, что admission изменил значение. Его нужно сравнивать с неизменным intended template. Поведение следующего Update после такой мутации этим срезом **не** проверялось.

**Стадии.** Ни один stale-запрос под профилем не получил Warning, а свежий получил. Это согласуется с отказом precondition раньше validating admission (факт 3 плана §3). Audit log этого не подтверждал.

## Мутанты: 6 из 6 убиты по ожидаемой причине

| Мутант | Падение |
|---|---|
| A-01: selector на несуществующий namespace | `NOT EXERCISED: A-01 Warning on Create not observed` |
| A-02: Binding `Warn` вместо `Deny` | `G-ADM 1 violated: Update to the forbidden image changed protected fields (HTTP 200)` |
| A-03: webhook `Ignore` вместо `Fail` | `G-ADM 1 violated: Update with a failing Fail webhook changed protected fields (HTTP 200)` |
| A-06: oracle сравнивает только `app.image` | `NOT REFUTED: Create under the mutating policy stored the intent` |
| A-09: тело Update без UID/RV | `G-ADM 3 violated: stale_uid Update … returned HTTP 200` |
| A-11: Binding `Warn` вместо `Deny` | `G-ADM 1 violated: refused migration changed the own entry (Apply)` |

Diff и вывод каждого мутанта лежат в [`mutants/`](B08-admission-evidence-claude-2026-10-08/mutants/).

## Команды и коды выхода

Окружение: WSL2, Go 1.27.1, Docker 26.1.5. Это не Docker 29.7.2 исторической приёмки. Инструменты установлены вне репозитория в `~/.local/aprime-b08-bin`:

- kind v0.33.0 через `go install sigs.k8s.io/kind@v0.33.0`;
- kubectl v1.37.0, `sha256sum -c` по официальному `.sha256` — OK.

```sh
B08_BIN_DIR=~/.local/aprime-b08-bin B08_STAND_DIR=<новый абсолютный каталог> B08_PROXY_PORT=18002 \
  bash scripts/b08-kind-stand.sh up                                            # exit 0
APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true APRIME_B08_CONTROLLERS=true \
  go test -buildvcs=false -tags b08 -count=1 -v -timeout 20m -run TestAdmission ./conformance/b08ext
                                                                               # run1 exit 1, run2 0, run3 0
# мутанты: тот же go test с -overlay <mutant>.json -run TestAdmissionAxx       # 6 × exit 1
bash scripts/b08-kind-stand.sh down --purge                                    # exit 0; kind get clusters: нет
```

Полный gate после среза. Все команды ниже завершились с exit 0:

- `go build ./...`;
- `go vet ./...`;
- `go vet -tags b08 ./conformance/...`;
- `gofmt -l .` — пусто;
- `go test -race -count=1 ./...`;
- `go test -tags b08 ./conformance/...` — SKIP без endpoint;
- `git diff --check`.

Evidence:

- проверено поиском, что в нём нет kubeconfig, ключей и сертификатов;
- пути заменены на `<scratch>`, `<repo>` и `<home>`;
- логи сохранены как `.txt`, потому что `*.log` игнорируется Git.

## Ограничения

- Одна версия: kind v0.33.0 / v1.37.0, один узел, admission-плагины kind по умолчанию.
- VAP и MAP работают внутри apiserver. Webhook — только недостижимый URL. Не проверены:
  - рабочий webhook-сервер;
  - `allowed:false` от сервера;
  - reinvocation.

  Перенос выводов с этих заменителей на webhook-сервер не заявляется.
- A-04, A-05, A-07, A-08, A-10 не запускались.
- Стабильность admission для всего late-set (ADM-04, план §5 п.4) открыта. Совпадение inventory ничего не доказывает.
- Проба проверяет семантику apiserver, а не A′: Guard, PEP, hold, B09 и ObservationWitness не реализованы.
- Косметика: в control namespace лог A-09 пишет «rejected before admission or without a visible warning», хотя профиля там нет. Для control эта строка не несёт смысла. Код после прогонов не менялся, чтобы хэш совпадал с evidence.
- Дублирование: `k13Migration` выбирает свою запись managedFields по manager, а `createK13` — по индексу 0. Объединение — кандидат на рефакторинг. `api_test.go` не трогал: он входит в остановленный WIP.

## Инварианты

| Инвариант | Статус |
|---|---|
| I05: Update связан с UID/RV на сервере | **tested** под профилем VAP + `Ignore`-webhook на v1.37.0: поведение precondition не изменилось (A-09) |
| I01/I02: точная область мутации | **refuted** под MAP (A-06), как и ожидалось. Профиль ограничен: P\* п.1 «нет mutating admission на Deployment в целевых namespace» принят владельцем 08.10 (контракт ред. 5.4, К15) |
| G-ADM 1 при отказе admission | **tested** для VAP Deny (U, M) и webhook Fail (U) |
| B09, I31, Guard/PEP | **open** |

## Следующий шаг

1. **Codex** — независимое ревью `admission_test.go` и evidence. Проба воспроизводится на свежем стенде командами выше; мутанты — через `-overlay`.
2. **Выполнено 08.10.** Владелец принял P\* п.1 (запрет mutating admission на Deployment в целевых namespace). A-06 и H-MF внесены в контракт отдельным diff: ред. 5.4, К15.
3. **Следующий срез (после ревью):** A-04, A-05, A-08, A-10. WIP ambiguity: владелец 08.10 решил довести его до сдачи после повторного ревью admission ([WIP](WIP-claude-b08ext-ambiguity-2026-10-02.md)).
