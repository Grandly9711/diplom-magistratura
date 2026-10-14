# Ревью Codex: B08 admission A-12, срез 3 — 14.10.2026

Рецензент — Codex, skill `review-a-prime`, только чтение владельческого среза.
Основание: [отчёт Claude](B08-ADMISSION-3-claude-2026-10-14.md).
HEAD `5eef7764885cc3a2affd69faa14e124c679c5fba` и незакоммиченный срез 3.
Код Claude, его план и evidence не редактировались. RP-01 Codex в том же
дереве рассмотрен в [отдельном ответе](REVIEW-RESPONSE-codex-rp01-2026-10-14.md).

## Решение и scope

**Рекомендую принять A-12 и исправление oracle A-09 в заявленных лабораторных
границах. Блокирующих замечаний не найдено.** Независимо повторён весь пакет
на свежем kind: **58 PASS, 0 FAIL, 0 SKIP**, все четыре mutants и две
negative fixtures дали ожидаемые отказы. Отсутствие найденного контрпримера
не доказывает отсутствия ошибок.

Рассмотрены полный diff `conformance/b08ext/admission_test.go` к HEAD,
изменения строки A-12 и §8 п.5 в тест-плане, caller helpers точного К13,
scope/inventory oracle, cleanup и runner вместе с его базовыми helpers.
SHA-256 admission source:
`40cd0063eb2742f104a97553c2d6680006d3dafcc1d08a215e5ac574f07195c2`.
Остальные B08 inputs и скрипты закреплены в
[sources.sha256](REVIEW-codex-b08-admission3-2026-10-14-evidence/sources.sha256).
[Рассмотренный diff](REVIEW-codex-b08-admission3-2026-10-14-evidence/reviewed.diff).

Не входят в приёмку: Guard/PEP, production B09 classification, signed
NO_EFFECT proof, P* enforcement, mutating webhook/reinvocation, A-07,
другие версии или хосты. **B08/B3/B09 остаются открытыми.**

## Что проверено

1. **Достигнут настоящий webhook.** Одноразовый CA задаётся в caBundle,
   сервер слушает IP хоста docker-сети стенда. Activation опирается на
   записанный dry-run вызов, без предположения о классе ответа. Реальные
   forbidden/mimic/control requests отдельно увеличивают non-dry-run count;
   удаление этих записей не превращается в PASS.
2. **Ответ различает отказ и сбой вызова.** A-12a требует 4xx, префикс
   точного webhook и marker раунда. HTTP 500 server mutant даёт call failure
   и обнаруживается. Mutant, допускающий запрещённый image, обнаруживается
   по защищённым полям после свежего GET, а не только по HTTP code.
3. **409 не классифицируется по одному коду.** Независимо наблюдался ответ
   mimic request с HTTP 409, reason Conflict, без causes и с текстом RV
   conflict при свежих UID/RV. Префикс именует webhook. Исправленный
   `preconditionRefusal` отвергает его; удаление нового gate обнаруживается
   live и offline. Официальный контракт разрешает webhook выбирать code и
   message через status, поэтому одного кода для такой классификации
   недостаточно. [Kubernetes: AdmissionReview response](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#response).
4. **Scope и положительный контроль.** К13 body сохраняет свежие UID/RV,
   выделенный fieldManager и force=false. После двух отказов protected scope
   равен исходному; разрешённый request даёт 200 и только ожидаемый image
   Update плюс отдельно учтённую controller revision. Inventory до/после
   совпадает; это ограниченный детектор, не proof стабильности всей цепочки.
5. **Lifecycle.** Webhook configuration удаляется по UID precondition в
   cleanup до закрытия HTTPS-server и удаления namespace. Внешний runner
   всегда выполняет down --purge своего свежего стенда. TLS private keys
   остаются в памяти; kubeconfig/ключи не копируются в evidence.
6. **Регрессия.** Вынос `standHost` сохраняет tarpit; прежние A-01…A-11 и
   остальные controller/ambiguity probes пакета прошли с -race. 20 раундов
   циклических probes — регрессия, не новая приёмка B08/B3.

Поведение префикса подтверждено именно на проверенном v1.37.0. Это не
стабильный API-контракт и не authenticated runtime NO_EFFECT evidence.
Новое имя внутреннего producer в отчёте Claude не использовалось как
доказательство: решение основано на исходниках fixture, документации API
и повторённых raw ответах стенда.

## Наблюдавшиеся команды и результаты

Полный независимый запуск:

```sh
python3 -I -B handoff/B08-admission-3-evidence-claude-2026-10-14/run-admission3.py --bin-dir /home/user/.local/aprime-b08-bin --output handoff/REVIEW-codex-b08-admission3-2026-10-14-evidence/kind
```

Exit **0**, 324.9 s wall/monotonic, suspension нет.
Стандартный sandbox запрещает Docker socket; после read-only preflight
прогон выполнен вне sandbox. Go `go1.27.1 linux/amd64`, Docker
`26.1.5+dfsg1`, kind `v0.33.0`, kubectl/API `v1.37.0`.
Новый кластер `aprime-b08k-6883a7f40ea2`, node image:
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
[Manifest](REVIEW-codex-b08-admission3-2026-10-14-evidence/kind/stand-manifest.txt),
[result.json](REVIEW-codex-b08-admission3-2026-10-14-evidence/kind/result.json).

| Проверка | Наблюдение |
|---|---|
| Весь пакет, -race -tags b08 -count=1, rounds=20 | exit 0; 28 top-level + 30 subtests PASS, 0 FAIL/SKIP |
| a12-allows-forbidden | exit 1; G-ADM 1 violated: forbidden image changed protected fields |
| a12-call-fails | exit 1; forbidden Update was not refused by the decision of named hook |
| a12-precondition-trusts-code | exit 1; webhook decision accepted as stale_rv precondition refusal |
| a12-precondition-trusts-code-offline | exit 1; webhook shaped as stale rv accepted incorrectly |
| neg-a12-no-record | exit 1; NOT EXERCISED at activation |
| neg-a12-real-unrecorded | exit 1; NOT EXERCISED for real Update call |
| down --purge | exit 0; state directory removed |

Mutants/fixtures запускались без -race, как явно указано в runner; baseline
прошёл с -race. По логам нет build/setup failures или data race. Каждый
отказ содержит ожидаемый test name и semantic diagnostic. B08 sources и
stand scripts до/после совпадают с текущими файлами; те же inputs совпадают
с accepted run Claude. Минимальный MemAvailable 3,599,404 kB.

Дополнительно наблюдались offline predicates под
`go test -buildvcs=false -race -tags b08 -count=1 -v -run '^Test(WebhookDecisionPredicate|PreconditionRefusalPredicate)$' ./conformance/b08ext`,
exit 0, без endpoint. Общий build/vet, vet -tags b08, test/test-race,
format/diff и четыре fake shell набора прошли на неизменном общем manifest;
логи находятся в
[гейтах текущего среза](RP01-journal-gates-codex-2026-10-14-evidence/README.md).

## Ограничения и следующий владелец

Подтверждён один host/kind/Kubernetes profile. CA сервера — тестовый;
аутентификация API server перед webhook, подмена пути/ответа, другие версии,
живые mimic causes для stale UID/missing, mutating webhook/reinvocation и
A-07 не испытаны. Недостижимый host address остаётся NOT EXERCISED. Проба
не выпускает proof для реального retry и не закрывает доверенный Executor.

Следующий владелец — владелец репозитория: решение о коммите A-12 с этим
ревью и evidence. Блокирующее исправление среза 3 не требуется.
Следующее расширение B08 должно иметь свой явный scope и independent gate;
перенос этих результатов на mutating webhook или production не допускается.
RP-01 отдельно ждёт перепроверки Claude/Astra. Codex ничего не коммитил.
