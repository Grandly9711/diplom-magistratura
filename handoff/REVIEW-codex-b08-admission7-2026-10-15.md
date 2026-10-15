# Независимое ревью A-15: audit-признаки MAP и webhook

Рецензент: Codex, 15.10.2026. Skill: `review-a-prime`, read-only относительно
среза Claude. База `9129ace7a84f46bf5ff1dcafaee0b08676d491dc` + рабочее дерево.
Проверены код A-15 и его зависимости, изменения стенда и shell-теста,
[отчёт Claude](B08-ADMISSION-7-claude-2026-10-15.md), план и runner.
Точные SHA-256 16 входных файлов — в [inputs.json](REVIEW-codex-b08-admission7-2026-10-15-evidence/inputs.json).
Исходники, отчёт и план Claude при ревью не изменялись; дополнительные тесты
подключены через overlay. Diff среза сохранён в evidence.

## Решение

**A-15 технически принят; блокирующих замечаний нет.** Независимый live-прогон
воспроизвёл результат Claude: **63 PASS, 0 FAIL, 0 SKIP**, три мутанта пойманы
по своим диагностическим причинам. Это число включает родительские и вложенные
Go-тесты. Дополнительно 21 отдельный проверочный случай audit-oracle прошёл
с `-race`. Одно подтверждённое замечание P3 касается широты текста вывода.

Результат относится к kind v0.33.0, Kubernetes v1.37.0, одному узлу и audit log
backend с уровнем RequestResponse. Это не приёмка независимой полноты audit,
профиля A′, PEP, B09 или непрерывности admission. К15…К20 не изменяются.

## Независимые наблюдения

Новый одноразовый стенд, Go 1.27.1 linux/amd64, Docker 26.1.5+dfsg1.
Образ закреплён digest:
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
Полный runner занял **553,9 с**; wall и monotonic совпали, suspension и timeout
не обнаружены. Прогон использовал `--rounds 20`; baseline был с `-race`.
Стенд и временный state directory удалены runner после проверки.
Windows keep-awake для этого прогона не включался.

| Случай | HTTP | Что проверено в audit |
|---|---:|---|
| MAP, fresh | 200 | Нет неавторизационных audit-аннотаций и имён policy/binding; маркер `a15-map=stripped` присутствует в `responseObject` |
| MAP, stale RV | 200 | Та же картина; запрошенный RV сохранён в `requestObject`, объект записан |
| Webhook, fresh | 200 | Парные mutation/patch-аннотации с точными configuration/webhook и индексом, `mutated:true`, JSONPatch с `remove /metadata/resourceVersion` |
| Webhook, stale RV | 200 | Те же признаки атрибуции и удаления precondition |
| Control, fresh | 200 | Admission-аннотаций нет |
| Control, stale RV | 409 | Отказ по precondition, admission-аннотаций нет |

У всех шести событий разные Audit-Id; это ResponseComplete/RequestResponse,
нужные namespace, deployments, PATCH и пользователь `kubernetes-admin`.
Проба сверяет событие с ответом, server trace webhook и неизменность inventory.
Сводка отдельных событий — [checks.json](REVIEW-codex-b08-admission7-2026-10-15-evidence/checks.json),
полные события — строки `RAW … audit event` в
[baseline.txt](REVIEW-codex-b08-admission7-2026-10-15-evidence/kind/baseline.txt).

Документированные webhook-аннотации соответствуют
[Kubernetes: mutating webhook auditing annotations](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#mutating-webhook-auditing-annotations).
Разделение исходного запроса и ответного объекта описано в
[Audit Event API](https://kubernetes.io/docs/reference/config-api/apiserver-audit.v1/).
Отсутствие аналогичной атрибуции MAP здесь установлено экспериментом на
указанной версии, а не переносится на все версии и audit backends.

## Замечание

`AUD7-01 | P3 | confirmed | B08-ADMISSION-7-claude-2026-10-15.md:10,24,26;
B08-ADMISSION-SCOPE-claude-2026-10-02.md:86,199;
conformance/b08ext/admission_test.go:2518 @ SHA-256 из inputs.json |
fresh/stale SSA под A-07 при RequestResponse |
ожидается: отсутствие явной audit-атрибуции MAP отделено от наблюдаемого эффекта →
фактически: «никаких следов», «видны только … RV и 200» и «неотличима» шире
данных, поскольку responseObject содержит b08.aprime.test/a15-map=stripped |
точность научного вывода |
оба независимых MAP-события в checks.json и мутант a15-search-finds-marker |
уточнить формулировки в своём срезе, без изменения oracle`

Предлагаемый текст: «В данном профиле audit не содержит специальных аннотаций
с атрибуцией MAP или имён policy/binding. Эффект мутации и тестовый маркер видны
в responseObject; само событие не связывает их с конкретной политикой.
Для такой атрибуции нужны дополнительные сведения о профиле/политиках».
Утверждение о stale RV также требует прежнего состояния: различие RV запроса
и ответа бывает и при обычном успешном обновлении.

Это не опровержение основного результата A-15. Маркер теста позволяет увидеть
эффект; он не является серверным свидетельством имени вызванной MAP.
Для произвольного mutator, не оставляющего специального маркера, граница ещё
строже. Oracle правильно ищет именно attribution, а не отрицает любые изменения
объекта. Негативный случай, который удерживает эту границу: `a15-search-finds-marker`
обязан упасть, если искать ключ маркера как будто это имя policy.

## Проверки, наблюдённые Codex

| Проверка | Результат |
|---|---|
| `run-admission7.py --bin-dir /home/user/.local/aprime-b08-bin --output handoff/REVIEW-codex-b08-admission7-2026-10-15-evidence/kind --rounds 20` с `GOCACHE=/tmp/diplom-go-cache` | exit 0; 63/0/0, три ожидаемых mutant kills, cleanup выполнен |
| `go test -buildvcs=false -tags b08 -race -count=1 -v -overlay handoff/REVIEW-codex-b08-admission7-2026-10-15-evidence/review.overlay.json -run '^TestReviewA15' ./conformance/b08ext` | exit 0; 21 terminal case и три родительских теста PASS |
| `bash scripts/test-b08-kind-stand.sh` и `bash -n` обоих скриптов | exit 0 |
| `go vet -buildvcs=false -tags b08 ./conformance/b08ext` | exit 0 |
| `python3 -I -B handoff/REVIEW-codex-b08-admission7-2026-10-15-evidence/audit.py` | exit 0, accepted true; точные входы, события, исходники и cleanup проверены |
| `git diff --check` | exit 0 |

Docker и live-runner запускались с разрешением вне sandbox, поскольку sandbox
не допускает доступ к Docker daemon. Новых credentials в evidence нет.
Подробные команды/времена/exit codes — в
[kind/result.json](REVIEW-codex-b08-admission7-2026-10-15-evidence/kind/result.json).

Overlay отдельно проверяет неверные configuration/webhook/index, отсутствие
mutation/patch, mutated=false, неправильный JSON/patchType/remove, лишние
аннотации, policy/binding/marker в событии, дубликаты/отсутствие/повреждение
событий и ошибку чтения лога. Лог: [oracles.txt](REVIEW-codex-b08-admission7-2026-10-15-evidence/oracles.txt).

Проверены и архивные результаты Claude: run 3 принят по тем же критериям;
runs 1–2 имеют host_suspended=true и не включены в положительную приёмку.
Их наличие не заменяет этот независимый прогон.

## Границы и следующий владелец

Остаются открыты полнота/доставка/потери/ротация audit, произвольные профили
admission и audit изменений самих admission-объектов. Отсутствие иных найденных
проблем не доказывает их отсутствия. Срез подтверждает ограниченный эксперимент.

Claude может снять freeze с A-15 и уточнить текст AUD7-01 в своих файлах.
Повтор десятиминутного kind-run для одной этой редакционной правки не нужен;
достаточно показать diff и сохранить связь с исходным evidence. Техническое
ревью для отдельного коммита A-15 завершено. Разрешение владельца на сам
коммит этот отчёт не подменяет; Codex ничего не коммитил.
