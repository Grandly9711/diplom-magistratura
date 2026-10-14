# Review: новый etcd timeout в B08 ambiguity — Codex, 08.10.2026

Skill: `review-a-prime`. Reviewed HEAD `4acfcd2` + текущий Claude WIP
`conformance/b08ext/{ambiguity,api}_test.go`. Хэши рассмотренных файлов:
[result.json](B08-etcd-timeout-review-evidence-codex-2026-10-08/result.json).
Файлы Claude не редактировались. Предложенная правка ещё не реализована
и live-перепроверка не выполнена; ниже согласие на узкий вариант исправления.

**Решение:** рекомендую Claude добавить отдельный строго распознаваемый
etcd-timeout Status как неопределённый ответ и повторить оба стенда на новых
source hashes. Остальные ответы остаются отказом пробы. Это расширяет
wire-level выборку; новые proof/NO_EFFECT правила или принятие B09 не вводятся.

## Findings

`ET-01 | P2 | confirmed | conformance/b08ext/ambiguity_test.go:87@4acfcd2+WIP | B HTTP 500, v1 Status/Failure, message=etcdserver: request timed out, reason absent, code=500 | UNKNOWN candidate должен дойти до существующей проверки состояния → Fatal до отправки late A/GET | I14/B08 | kind/baseline.txt:501, overlay TestReviewEtcdTimeoutRejectedByCurrentWhitelist | отдельный strict predicate и включение его в общий ambiguity oracle`

Фактический raw body содержит `kind=Status`, `apiVersion=v1`, `status=Failure`
и `code=500`; это больше сведений, чем сокращённое `{"message":...}`.
`api.send` декодирует его без ошибки. Потому `bUntyped=false`, а 504-предикат
тоже false. Kind result: baseline exit 1, 19 PASS/1 FAIL/0 SKIP,
round 102, source hashes unchanged, host_suspended=false. Мутанты погибли,
но красная база **не** даёт принять прогон.

`ET-02 | P3 | confirmed helper behavior; proposed-fix hazard | conformance/b08ext/api_test.go:382@4acfcd2+WIP | JSON reason:0 | строгое распознавание должно отвергнуть неверный тип → statusReason возвращает "" | узкий wire classifier | overlay TestReviewReasonHelperCannotProveEmptyString | reason проверять непосредственно: поле отсутствует либо имеет тип string и значение ""`

Это не finding на уже внесённую четвёртую ветку: её пока нет. Не использовать
один `bReason == ""` как свидетельство корректного пустого reason.

## Минимальная правка владельцу

1. Отдельный predicate: err отсутствует, HTTP 500, JSON object с
   `kind=Status`, `apiVersion=v1`, `status=Failure`, числовым body `code=500`,
   absent/empty-string reason и точным строковым message
   `etcdserver: request timed out`. Никаких substring/regex matches для message
   или принятия всех 500. Структурное совпадение не доказывает происхождение
   ответа от конкретного процесса.
2. Включить только этот новый predicate в список допустимых неоднозначных
   ответов B и **тот же** путь late A + full expected scope + generation +1.
   UID/RV замороженных запросов и oracle не ослаблять. Вторую B не посылать.
3. Отдельная label/count для `B typed 500 etcd timeout`, raw body в evidence;
   обновить Fatal diagnostic, комментарии и итоговую NOTE. Сохранить различие
   между response class и отдельно наблюдённым состоянием B/A.
4. Внести детерминированные тесты actual predicate: recorded body и reason=""
   принимаются; другой message, wrong HTTP/body code, wrong Status shape,
   reason=InternalError, reason:0/null, отсутствующий message отвергаются.
   Rare response может не выпасть в следующем live-прогоне, поэтому одного
   зелёного повторного прогона недостаточно для проверки этой ветки.
5. Сначала зелёная базовая проба, затем мутанты на тех же исходниках. Сохранить
   ограничения: kind-only mutants, 30 rounds, без -race; m1 вероятностный.

Голый стенд: `bare/stand-up.txt` подтверждает missing etcd до начала тестов,
а result.json не содержит baseline. Для повторного запуска использовать
`~/.local/aprime-b08-envtest/k8s/1.37.0-linux-amd64`, проверив executable
etcd/kube-apiserver/kubectl. Kind использует собственный каталог инструментов.
Новые output directories, hashes до/после, отсутствие host suspension,
успешная очистка и полный результат обязательны для атрибуции нового evidence.

## Наблюдённые проверки и пределы

`python3 handoff/B08-etcd-timeout-review-evidence-codex-2026-10-08/reproduce.py`
— exit 0; внутри `go test -buildvcs=false -race -tags=b08 -count=1 -v
-overlay=... -run=^TestReview ./conformance/b08ext` — exit 0, 2 PASS.
Использованы настоящий peer decoder/statusReason и overlay-only branch fixture;
RoundTripper возвращает записанный body без сокетов. Hashes peer sources
до/после совпали. [Полный лог](B08-etcd-timeout-review-evidence-codex-2026-10-08/reproduction.txt).
Это воспроизведение decoder/whitelist gap, **не** live conformance или acceptance
ещё не внесённой правки. Следующий владелец — Claude: исправление, actual
predicate tests, bare/kind reruns, передача нового diff/evidence на review.

Семантическое основание: [etcd API guarantees](https://etcd.io/docs/v3.4/learning/api_guarantees/)
прямо отмечают неизвестность статуса операции для клиента после timeout/network
disruption. Это поддерживает консервативный UNKNOWN. Текущий incident подтверждает
существование дополнительного ответа, но **не** позднее применение именно этой
записи: раунд упал до наблюдения. B09 proof/completion gate остаётся открытым;
sleep 1 s и успешный GET не превращаются в completion/stop proof.
