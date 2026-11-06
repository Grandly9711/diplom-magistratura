# Ревью Codex: A-14, цепочка мутаторов с reinvocation

Дата: 15.10.2026. Рецензент: Codex, skill `review-a-prime`.
Основание: [сдача Claude](B08-ADMISSION-6-claude-2026-10-15.md).
База `89e04df664bed49cbce84ca6e894ee8e2d41319e`, незакоммиченный срез 6.
Владельческие код, план и evidence не редактировались.

## Решение

**Рекомендую принять A-14 в заявленных границах и коммитить с этим ревью.
Блокирующих замечаний не найдено.** Независимый новый kind-прогон дал
**62 PASS, 0 FAIL, 0 SKIP** под `-race`; все пять мутантов/negative fixture
отказали по ожидаемым именованным причинам. Источники совпали с принятым
прогоном Claude, стенд удалён, host suspension отсутствует.

Проверена одна цепочка MAP → mutating webhook → reinvoked MAP на kind
v1.37.0. Это продолжает опровержение G-ADM п.3 из A-07/A-13, а не приёмка
поддерживаемого профиля P*. К15/К16 не меняются. **B08/B3/B09 открыты**;
Guard/PEP, grants, стабильность admission и stop protocol не реализованы.
Отсутствие найденного контрпримера не доказывает отсутствия ошибок.

## Scope и точная версия

Прочитаны полный diff `conformance/b08ext/admission_test.go` и редакции 2.6
admission-плана, callers К13, server/configuration lifecycle, inventory/scope
oracle, `preconditionRefusal`, runner и его общий helper. Два diff artifacts
Claude точно совпадают с текущими diff; это закреплено в
[slice-audit.json](REVIEW-codex-b08-admission6-2026-10-15-evidence/slice-audit.json)
и [reviewed.diff](REVIEW-codex-b08-admission6-2026-10-15-evidence/reviewed.diff).

Admission source SHA-256:
`23260436292a929074c6325fe98cf683a55fc2e322739f009a4c045e6d9b46fd`.
Runner SHA-256:
`43152df4fd6353871884a1a322c8f232342bace5ea55a3904baf74ad78337462`.
[Manifest](REVIEW-codex-b08-admission6-2026-10-15-evidence/sources.sha256)
проверен после прогона. Принятые A-07/A-12/A-13 bodies не меняются: добавлен
отдельный fixture и A-14. Все 43 уникальных якоря прежних mutation runner'ов
сохранены, `anchors6.py 89e04df` завершился с exit 0.

## Независимо наблюдённое поведение

| SSA Update | Control | Условный remove RV, reinvocation (`safe`) | Безусловный remove RV, reinvocation (`unsafe`) |
|---|---|---|---|
| Fresh | 200 | 200, оба маркера, MAP `after-webhook` | 403, JSON Patch-ошибка MAP, protected без изменения |
| Stale RV | 409, precondition refusal | **200**, image записан | 403, ошибка MAP, без записи |
| Чужой UID, свежий RV | 422 `metadata.uid` | **200**, image записан | 403, ошибка MAP, без записи |
| UID/RV удалённой инкарнации | 409, precondition refusal | **200**, записано в текущий новый UID | 403, ошибка MAP, без записи |

[a14-matrix.json](REVIEW-codex-b08-admission6-2026-10-15-evidence/a14-matrix.json)
содержит все 12 real requests, raw ответы, snapshots до/после и server history.
Для stale UID/recreated проверено, что sent UID отличается от current UID;
для stale RV/recreated sent RV отличается от current RV. Stored UID остаётся
равным current UID. Реальные safe-записи сохраняют весь проверяемый scope,
кроме `app.image`, двух точных маркеров и шага controller revision.

В server history 13 записей: **8 real и 5 dry-run**. Все real callbacks видели
MAP `before-webhook` и отсутствие RV; по одному на каждый safe/unsafe запрос.
В control callbacks нет. Dry-run записи включают ожидание распространения
конфигурации и потому не все показывают активную цепочку; активация принимается
только по полному oracle, а не по первому callback. Число записей активации
не фиксируется как свойство API.

## Проверка oracle и границ вывода

- Safe activation требует оба маркера и `after-webhook`, который эта MAP
  формирует только после изменения webhook. Каждый real callback отдельно
  проверяет prior MAP marker/RV. Каждый stored safe результат снова проверяет
  reinvocation marker. Таким образом, порядок не выведен только из имени
  configuration или HTTP 200.
- Unsafe activation требует именованную JSON Patch-ошибку MAP и dry-run
  callback. В каждом real варианте, включая fresh, проверены HTTP 403,
  неизменность protected scope и конкретная причина. `preconditionRefusal`
  обязан отвергнуть эту причину для stale-вариантов; мутант широкого predicate
  проваливается именно на этом требовании. Этот predicate остаётся лабораторным
  oracle, не классификатором B09 и не разрешением retry.
- Условный remove выдерживает повторный вызов и сохраняет обход fencing;
  безусловный remove отказывает при отсутствии RV. Отказ конкретной
  неидемпотентной политики не обосновывает безопасность mutating admission.
  Восстановление заранее сохранённых preconditions другим мутатором здесь
  не испытывалось; вывод относится к данной цепочке.
- Конфигурации ограничены UPDATE Deployment в namespace пробы и исключают
  `system:` пользователей. Setup/сторонние writes/delete-recreate выполняются
  до регистрации мутаторов. CA и ключи fixture остаются в памяти; server не
  удостоверяет apiserver как клиента и не заявляет runtime assurance.
- History защищена mutex и читается detached copy; callback не обращается
  к `testing.T`. LIFO cleanup удаляет webhook configurations по UID до
  остановки server, затем очищает namespace. Inventory до/после совпал;
  прежняя граница A-08 о промежуточной смене профиля не ослаблена.

Число дополнительных webhook invocations при `IfNeeded` в общем случае не
фиксировано; официальный контракт также допускает переупорядочивание.
[Kubernetes: reinvocation policy](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#reinvocation-policy).
A-14 использует webhook `Never` и oracle «хотя бы один real callback»;
порядок двух webhook и сценарий A,B,A остаются только разведкой Claude,
не входят в эту независимую приёмку.

## Наблюдённые проверки

```sh
env GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/B08-admission-6-evidence-claude-2026-10-15/run-admission6.py --bin-dir /home/user/.local/aprime-b08-bin --output handoff/REVIEW-codex-b08-admission6-2026-10-15-evidence/kind --rounds 20
python3 -I -B handoff/REVIEW-codex-b08-admission6-2026-10-15-evidence/audit.py
```

Оба exit **0**. Новый кластер `aprime-b08k-b87a3699fe85`, Go `go1.27.1
linux/amd64`, Docker `26.1.5+dfsg1`, kind `v0.33.0`, kubectl/API `v1.37.0`.
Node image:
`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`.
Весь run **782.1 s**, wall = monotonic; suspension нет, down/purge exit 0,
state directory удалён. Docker и local sockets требовали доступа вне sandbox;
проверка выполнена с ним на отдельном стенде.

| Проверка | Результат |
|---|---|
| Весь `conformance/b08ext`, `-race -tags b08 -count=1`, rounds=20 | 32 top-level + 30 subtests PASS, 0 FAIL/SKIP; A-14 PASS |
| a14-not-reinvoked | exit 1, NOT EXERCISED safe reinvocation |
| a14-keeps-rv | exit 1, NOT REFUTED `[stale_rv recreated]` |
| a14-unsafe-guarded | exit 1, NOT EXERCISED unsafe policy failure |
| a14-predicate-accepts-anything | exit 1, policy error accepted as stale_rv precondition refusal |
| neg-a14-no-marker | exit 1, NOT EXERCISED safe reinvocation |
| vet `-tags b08`, gofmt, diff-check, anchors | все exit 0; gofmt output пуст |
| Evidence audit | 12 complete requests, hashes совпадают с peer/current sources, semantic kills 5/5 |

Мутанты запускались без `-race`. У каждого ровно один именованный FAIL с
ожидаемой диагностикой; build/setup failure, SKIP, race, timeout runner'а и
suspension не засчитывались. Три NOT EXERCISED ожидаемо исчерпывают окно
активации 60 s, а не timeout процесса. Общие legacy Go/shell/SQL тесты в
этом независимом ревью не повторялись: срез добавляет только tagged probes,
которые проверены всем live-пакетом и vet. Peer gate с общим Go-прогоном
изучен как сообщённое Claude свидетельство, а не собственный запуск.

## Следующий владелец

Claude может коммитить A-14 и ред. 2.6 admission-плана с этим ревью по
уже выбранному владельцем срезу. Codex не меняет владельческий diff.

Следующая проектная работа — стабильность admission для всего late-set.
Отдельно подготовлен [кандидат процедуры остановки Codex](B3-ADMISSION-CHANGE-PROTOCOL-codex-2026-10-15.md)
для read-only ревью Claude и его требований к admission-профилю.
Это самостоятельный документальный срез; A-14 не проверяет его AC-01…10,
не обеспечивает непрерывность профиля и не включает B3.
