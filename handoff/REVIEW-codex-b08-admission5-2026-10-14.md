# Ревью Codex: A-13 и контракт 5.5 — 14.10.2026

Рецензент — Codex, skill `review-a-prime`, только чтение владельческого среза.
Основание: [отчёт Claude](B08-ADMISSION-5-claude-2026-10-14.md).
HEAD `b49e39f`, незакоммиченные A-13 и редакция 5.5 контракта. Код, план,
контракт и evidence Claude не редактировались. N-4 Codex в том же дереве
завершён и передан в [отдельном handoff](HANDOFF-codex-expired-claim-read-2026-10-14.md).

## Решение

**Рекомендую принять A-13 как воспроизводимое опровержение G-ADM п.3 для
проверенного webhook-профиля и дополнение обоснования К15. Блокирующих
замечаний к этому срезу не найдено.** Независимый свежий kind-прогон дал
**61 PASS, 0 FAIL, 0 SKIP** под `-race`; все пять mutants/negative fixture
отказали по ожидаемым именованным причинам. Стенд удалён, sources неизменны.
Отсутствие найденного контрпримера не доказывает отсутствия ошибок.

К16 рассмотрен как **кандидат**, не как принятое решение или реализованный
grant gate. Он согласуется с консервативным К15 и отдельно сохраняет открытой
стабильность admission для late-set. Его принятие остаётся за владельцем.
**B08/B3/B09 открыты; Guard/PEP/P* не реализованы.**

## Scope и фактическая ревизия

Рассмотрены полный diff `conformance/b08ext/admission_test.go`, изменения
A-13/§8 п.5 admission-плана и редакция 5.5
`DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md`, callers К13, scope/inventory
oracle, lifecycle TLS-server/admission configuration, runner и его helpers.
[Reviewed diff](REVIEW-codex-b08-admission5-2026-10-14-evidence/reviewed.diff)
точно совпадает с тремя diff artifacts Claude, что закреплено в
[slice-audit.json](REVIEW-codex-b08-admission5-2026-10-14-evidence/slice-audit.json).

Admission source SHA-256:
`7afc057ec9dc4805ba982487dfcfcdddf921ab6b617691943b27b4d64b0b359a`.
[Source manifest](REVIEW-codex-b08-admission5-2026-10-14-evidence/sources.sha256),
[acceptance audit](REVIEW-codex-b08-admission5-2026-10-14-evidence/acceptance-summary.json).
Принятые A-07/A-12 bodies не меняются: срез добавляет отдельный server и A-13.
Все 39 уникальных якорей прежних runner'ов сохранены, `anchors5.py b49e39f`
наблюдался с exit 0.

## Независимо наблюдённое поведение

| Запрос | Без webhook | Под webhook | Реальные вызовы webhook в основном запросе |
|---|---|---|---|
| Fresh SSA | 200 | 200, marker | 0 / 1 |
| SSA со stale RV | 409 | **200**, image записан | 0 / 1 |
| SSA с чужим UID, свежим RV | 422 `metadata.uid` | **200**, image записан | 0 / 1 |
| SSA с UID/RV удалённого объекта | 409 | **200**, записано в новый UID | 0 / 1 |
| JSON Patch со stale RV в `test` | 422, без записи | 422, без записи | 0 / 0 |
| JSON Patch с UID/RV удалённого объекта в `test` | 422, без записи | 422, без записи | 0 / 0 |
| Matching fresh JSON Patch | 200 | 200, marker | 0 / 1 |

В independent raw log семь recorded calls: один dry-run и шесть real
(четыре SSA и два matching fresh JSON Patch). Stale JSON Patch до сервера
не дошёл. В [a13-matrix.json](REVIEW-codex-b08-admission5-2026-10-14-evidence/a13-matrix.json)
сохранены двенадцать основных запросов, статусы четырёх fresh controls и
полная server history. Для SSA дополнительно сверены sent UID/RV и old UID
из callback; для recreated sent UID отличается от current/stored UID.

## Проверка fixtures и oracle

- Server получает AdmissionReview v1, копирует request UID в response,
  отвечает `allowed:true` и JSONPatch, сериализованный в поле patch.
  Это соответствует [официальному формату ответа webhook](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#response).
  TLS использует новый test CA и IP SAN адреса хоста стенда; private keys
  остаются в памяти. Проверка аписервера как клиента webhook не реализована
  и здесь не требуется как runtime assurance: это лабораторный fixture.
- Конфигурация ограничена UPDATE Deployment в namespace пробы и исключает
  `system:` пользователей. Setup Create, сторонние записи, Delete/recreate
  выполняются до регистрации webhook. Control namespace не вызывает server.
- Scope oracle использует fresh settled GET, а не только HTTP response:
  сохранены поля текущего объекта, кроме app.image, marker и точного шага
  controller revision. При отказе protected scope неизменен. Matching JSON
  control подтверждает, что тело корректно и отказ связан со stale test ops.
- Invocation oracle считает non-dry-run calls после отдельного offset для
  каждого реального запроса. JSON-without-test mutant доходит до webhook
  и обнаруживается по этому oracle до проверки записанного image. Baseline
  record проверен и по UID/RV; требование о zero calls не выводится только
  из generic 422. History защищена mutex, `seen` возвращает detached copy.
- Cleanup конфигурации регистрируется после server cleanup, поэтому LIFO
  удаляет configuration по UID до закрытия server. Namespace cleanup и
  внешний down/purge оставляют только evidence. Inventory до/после совпал;
  прежняя TOCTOU-граница ADM-04/A-08 не ослаблена.

## Контракт 5.5

1. Второе основание К15 относится к **проверенному** v1.37.0 профилю:
   mutating admission снимает именно body UID/RV fencing, в том числе
   для новой инкарнации. Сам запрет matching mutating admission из уже
   принятого К15 не меняется. JSON Patch остаётся данными для отдельного
   выбора wire protocol; ownership/миграция К13 этим не пересматриваются.
2. Конфигурация webhook не задаёт его returned patch или неизменность
   поведения endpoint. Live mutants меняют поведение сервера при той же
   форме configuration. Поэтому inventory/configuration alone не обосновывает
   исключение из К15 для названного «безвредным» endpoint. Это вывод о
   недостаточности этого свидетельства, не запрет будущего отдельного
   протокола внешней верификации реализации webhook.
3. К16 — отдельное предлагаемое ограничение полномочий runtime identities.
   Оно не выдаётся за proof неизменности цепочки: разрешённый platform writer
   всё ещё может совершить трассу A-08. Требование стабильности полного
   late-set сохраняется; B3 не включается. Фактические runtime credentials,
   RBAC/effective grants и enforcement К16 не проверялись.

К16 не требует нового номера инварианта и не меняет I01/I02/I18, I24 или I31.
Редакция 5.5 не утверждает PostgreSQL/Guard/PEP implementation и не расширяет
класс authoritative NO_EFFECT доказательств.

## Наблюдавшиеся команды

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/B08-admission-5-evidence-claude-2026-10-14/run-admission5.py --bin-dir /home/user/.local/aprime-b08-bin --output handoff/REVIEW-codex-b08-admission5-2026-10-14-evidence/kind --rounds 20
```

Exit **0**, **669.0 s** wall/monotonic, host suspension нет. Go `go1.27.1
linux/amd64`, Docker `26.1.5+dfsg1`, kind `v0.33.0`, kubectl/API `v1.37.0`.
Свежий кластер `aprime-b08k-f2e9a471b64b`, node image
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
[Stand manifest](REVIEW-codex-b08-admission5-2026-10-14-evidence/kind/stand-manifest.txt),
[result](REVIEW-codex-b08-admission5-2026-10-14-evidence/kind/result.json).

| Проверка | Наблюдение |
|---|---|
| Весь пакет под `-race -tags b08 -count=1`, rounds=20 | exit 0; 31 top-level + 30 subtests PASS, 0 FAIL/SKIP |
| a13-keeps-rv | exit 1; NOT REFUTED `[stale_rv recreated]` |
| a13-keeps-uid | exit 1; NOT REFUTED `[stale_uid recreated]` |
| a13-marker-only | exit 1; NOT REFUTED всех трёх SSA вариантов |
| a13-json-without-test | exit 1; webhook saw real calls при ожидаемом zero |
| neg-a13-no-marker | exit 1; NOT EXERCISED на активации |
| down/purge | exit 0; state directory удалён |
| vet `-tags b08`, gofmt, diff-check, anchors5 | все exit 0 |

Mutants запускались без `-race`, как указано в runner. Каждый kill проверен
по точному имени FAIL и diagnostic regex, без build/setup failure, race, SKIP
или suspension. Sources до/после равны, совпадают с current tree и accepted
run Claude. Min MemAvailable 3,553,944 kB. Docker/local sockets доступны
только вне sandbox; run выполнен с таким доступом на новом стенде.

Общие build/vet/test/test-race уже наблюдались зелёными на snapshot N-4 в
[gate manifests](N04-expired-read-codex-2026-10-14-evidence/acceptance-summary.json).
На момент завершения A-13 review тот Go tree ещё не менялся; последующий
RP-03 Codex — отдельный conformance срез. Новый tagged code A-13 проверен
отдельно baseline и vet-b08, повтор общего race-прогона для него не делался.
Fake shell tests и PostgreSQL не запускались.

## Границы и следующий владелец

Один host/kind/Kubernetes профиль, один webhook, `reinvocationPolicy: Never`,
пользователи не `system:`. Reinvocation, порядок нескольких мутаторов,
взаимодействие с MAP, системные credentials, изменение webhook endpoint в
late-set, K13 migration и другие версии не испытаны. Server log не становится
подписанным runtime proof и не разрешает retry. 20 раундов ambiguity probes —
регрессия, не приёмка полного B08/B3.

Следующий владелец — владелец репозитория: решение о коммите A-13 и дополнения
основания К15 с этим ревью; К16 принимается отдельно. Для runtime следующими
остаются проверяемые права и стабильность admission для late-set. N-4 Codex
отдельно ожидает независимой перепроверки. Codex не коммитил.
