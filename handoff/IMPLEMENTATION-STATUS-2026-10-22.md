**Текущее состояние A′ — обновлено 26.10.2026**

База runtime: `45512a8`; первый архитектурный/CI срез — `c04e7ed`.
README актуализирован благодаря отдельной проверке исторического Git-снимка;
старые packets и их assertions не переписаны.

| Область | AS-IS и граница TESTED |
|---|---|
| Go domain/application | FSM, Effect/journal/retry, планы/цели, предложение Attempt, исторические reads/finalization inspection |
| PostgreSQL reads | Отдельные adapters finalizationreader и attemptreader на conformance-схеме; это не production store |
| PostgreSQL writes | initialwriter и uncertaintywriter; первая Executing Attempt → Indeterminate через uncertainty service/bridge; CAS, LOGIN/claim/lease и журнал перепроверяются в SQL |
| Неопределённый COMMIT | Error withholding, нулевой результат и отдельное чтение; live driver controls до/после настоящего COMMIT. Потеря TCP-пакета/host crash не испытаны |
| Полный runtime | Full AttemptStore/Guard/dispatch writers, процессы и production composition root отсутствуют |
| Криптография | Настоящие Go Witness signing/verification, externally pinned bundle, PEP и DSSE ещё TARGET; SQL valid — metadata |
| Kubernetes/GitOps | Контракты и отдельные API conformance probes; рабочих процессов A′, CRD/operator и Argo e2e ещё нет |
| Доказательства | Авторские packets и отдельные прежние независимые reviews; последнее авторское ревью не заменяет ожидаемое ревью Claude |

По указанию владельца предложения Claude приняты к поэтапному внедрению с
поправками: [структура и план](ADR-2026-10-22-PACKAGE-LAYOUT.md),
[модель угроз](THREAT-MODEL-2026-10-22.md),
[разбор оснований](REVIEW-codex-claude-proposals-2026-10-22.md).

Первый новый срез включает import guard в `internal/architecture`, явные
минимальные CI permissions, Actions по проверенным SHA, race/govulncheck и
два CI PG baselines. Root module остаётся без внешних runtime dependencies.
Существующие Go/SQL adapters и исторические evidence не перемещены и не изменены.
GitHub-hosted workflow считается проверенным только после настоящего CI run.

Свежий повтор baseline на Go 1.26.10 и PostgreSQL 18.6 (pinned digest из runners)
дал build/vet/race/gofmt GREEN; writer PG — 21 case / 22 PASS receipts,
service PG — 20 cases / 22 PASS receipts; cleanup обоих успешен. Сервисные
overlay controls — 9/9 ожидаемых отказов. Это self-review Codex.
Новый guard проходит; 3/3 импортных мутанта обнаружены в временной копии
исходников, без изменения production files. После добавления guard root race
прошёл на 22 пакетах с тестами; build/vet/gofmt и nested driver vet — exit 0.
govulncheck v1.9.0 — exit 0, уязвимостей не найдено.
actionlint v1.7.12 проверил изменённый workflow: exit 0. SHA Actions сверены
с официальными tags checkout v4.3.1 и setup-go v5.5.0 через git ls-remote.
GitHub-hosted запуск нового workflow пока NOT RUN.

Исторический результат `conformance/uncertaintyflowpg/verify.py` на `c04e7ed` — **14/17**, exit 1:
GO-PG-READER, WRITE-CONTEXT и INITIAL-ATTEMPT требуют отсутствующий локальный
`qodana.yaml`, который не входит в `45512a8`. Это открытый дефект старой
воспроизводимости (OW-05), не новая ошибка Go/PG и не зелёная приёмка.
Старые packets не исправлялись; полная историческая перепроверка не заявляется.
Новый текущий gate — `scripts/check-aprime.py`; первый профиль с двумя PG modules
прошёл 13/13. PG-матрица CI и live opt-in расширены до всех пяти modules;
изолированный кандидат этого среза прошёл 16/16, включая все пять live baselines
с успешной очисткой. GitHub-hosted CI, SQL-runners и TLA+ этим не проверены.
Исторический протокольный профиль отдельно проверил 14 307 файлов и
13/13 auditors на pinned Git tree. Полные исходные утверждения о двух локальных
файлах остаются `not_reproduced`; `full_original_audits_reproduced=false`.
Контракт и команды — в [отчёте](HANDOFF-codex-historical-evidence-2026-10-22.md).

Получено независимое ревью `c04e7ed`: Go/govulncheck/оба PG jobs GREEN на чистом
снимке, 10 import mutants обнаружены. ARC-01 (P3) исправлен владельцем:
stdlib allowlist, RED/GREEN регрессия, 12/12 реальных import mutations обнаружены;
[перепроверка автора](RECHECK-codex-arc01-2026-10-22.md). Независимый recheck открыт. SQL review
завершено в `3d6d6ce`: [отчёт](REVIEW-claude-journal-finalize-k24-2026-10-22.md).
FW-01/FW-02 (P1) подтверждены и исправлены в историческом профиле через
`004` (Claude, R2) и `005` (Codex, выбранный proof API). Независимый повтор
`004`: 6 RED, 5 mutants, 9 GREEN, 54 регрессии. Финальный авторский повтор `005`:
5 RED, 3 mutants, 7 GREEN, 54 регрессии; probe — 9/9. Claude независимо принял
сам guard `005` при допущении неизменной цели. [Handoff и evidence](HANDOFF-codex-selected-witness-binding-2026-10-22.md).
RT-01 закрыт миграцией Claude `006`, коммит `275725e`. Независимая приёмка
Codex — `f51e532`: установка 1/1, RED 6/6, mutants 5/5, GREEN 8/8,
без `005` 4/4, регрессии 77/77, дополнительные проверки 3/3.
[Ревью и evidence](REVIEW-codex-effect-identity-2026-10-22.md).
Это неизменность уже записанной цели Effect. TI-01 (P1) подтверждён отдельно:
writer создаёт новый Effect вне плана/на другом кластере, дописывает ресурсы
в принятый план и сам вставляет Guard allow. Трассы воспроизведены Codex;
до исправления нельзя заявлять происхождение цели от авторизованного намерения.
FW-03/FW-04 остаются открытыми решениями по digest/freshness. Сами исторические
`001/003` не переписывались; старые зелёные наборы дефект не опровергают.

TI-01 реализован автором в новом историческом metadata-профиле `007`;
независимая приёмка ещё открыта. Замечания PB-01…PB-07 приняты: locked head и
active deploy Operation на каждом шаге новой работы, один Effect на item,
серверные digests, явный container, отдельные scoped capabilities для intake,
planner, observation и Guard. На окончательных исходниках: 52 GREEN и
20/20 убитых мутантов; дополнительные 10 GREEN и 3 отказа установки. Это
авторские результаты. Старые `001–006` и evidence не переписаны; отдельная
регрессия `006` снова прошла 77/77 и 5 мутантов. Текущий gate отдельно проверяет
все пять Go/PG baselines. Новый job CI добавлен, GitHub-hosted запуск NOT RUN.
[Реализация, воспроизведение и границы](HANDOFF-codex-plan-admission-2026-10-23.md),
[уточнённый контракт](PLAN-ADMISSION-STORE-BOUNDARY-codex-2026-10-22.md).
Независимое ревью реализации `4661d8e` воспроизвело числа `007`, но TI-01 не
принят: AD-01…AD-05 подтверждены. Решения владельца — `a20c0c1`. Новая `008`
разделяет Authorizer/coordinator и отзывает legacy raw grants, авторские
2 RED / 15 GREEN / 4 mutants / 55 регрессий / 1 отказ установки; current gate
11/11. [Handoff](HANDOFF-codex-admission-authority-2026-10-23.md). Независимое
ревью `008` выполнено в `cd403bf`: запись Authorizer отделена, worker fence
закрыт, но AU-01 обнаружил применение authorization из другой области.
Новая `009` проверяет release_checks/scope/current pin при Intake и повторно
на Guard/reserve/marker, отказывает legacy без check, хранит signed notAfter
без искусственного 10-минутного срока и выделяет явный platform coordinator.
Авторские результаты: 3 RED / 17 GREEN / 6 mutants / 70 регрессий, два
дополнительных ACL RED/GREEN и два отказа установки; current gate 11/11.
[Handoff и ограничения](HANDOFF-codex-release-scope-2026-10-26.md).
Независимое ревью `009` принято в `f0b1b1e`: AU-01…AU-03 и AD-01 закрыты,
AD-02 закрыт для worker. SQL записывает metadata внешней проверки,
Go DSSE ещё TARGET. Scoped lease отложен; fence остаётся глобальным.
AD-03 — отвязать план от session и выдавать session coordinator для worker/epoch;
AD-05 реализован автором в `010`: admission closure отдельно от исхода,
sent UNKNOWN остаётся `indeterminate`, selected-proof классификация атомарно
обновляет Operation. 2 RED / 26 GREEN / 7 mutants / 85 регрессий, 3
установочные проверки и 3 их мутанта; current gate 11/11, actionlint exit 0.
AD-05 принят Claude в `afd1b29` на `9a3d123`: авторский runner повторён,
16 независимых оракулов выполнены. [Handoff](HANDOFF-codex-operation-outcome-2026-10-26.md).
Новая `011` настраивает pg_catalog/pg_temp для всех функций пяти managed schemas независимо от владельца (поправка HY-01), привязывает
admission/platform-регистрацию к OID и закрывает private NAME-only обходы.
TEMP отзывается в bootstrap БД. После HY-01 авторский итог: 4 RED, 7 GREEN, 8 mutants,
4 установки и 111 регрессий; current gate 11/11. Независимая приёмка ожидается.
[Границы и evidence](HANDOFF-codex-authority-hygiene-2026-10-26.md).
AD-04 — typed denial/cancel.
Прежний worker-issued API `007` ещё действует и не считается принятым решением.
Перенос uncertainty без изменения поведения подготовлен отдельно, коммит
`fee30e1`, ветка `codex/uncertainty-application-20261023`, в main не включён:
до/после gate 16/16, API совпадает с точностью до пути, service.go побайтно тот же.
Сначала завершение и независимое ревью TI-01, затем интеграция переноса;
затем полноценный функциональный срез ObservationWitness с соответствующими
TLS/credentials/challenge/sign/submit gates, до заявлений о доверенном результате.


26.10, решение владельца Proposed → Cancelled: `012` реализует отдельный
coordinator/platform API с typed DB predicates, приоритетом Deny/NoOp,
current epoch/CAS и прежним parent lock order. Технический retry требует
отдельных session/Guard. Go FSM, diagram 09, SQL FSM и effect.Replay согласованы.
`001–011` и прежние evidence не переписаны. `011` принята в `2a17128`.
AD-03/AD-04 реализованы автором; независимая приёмка TI-01 ещё ожидается.
[Текущий handoff](HANDOFF-codex-attempt-sessions-2026-10-26.md) задаёт точные
пределы: global fence, отказ при unjoined gate cohosting, metadata-профиль
без подписанного kind/runtime пути. Решений пользователя по Proposed больше
не требуется; следующий продуктовый результат после ревью — подпись и эксперимент.


29.10.2026, общий коммит по прямому указанию владельца: объединены перенос
`uncertainty` (`fee30e1`) и ObservationWitness collection v1 (`18fb4b0`) с
текущим main и сообщениями ревью `38221c9`, `8cc17df`, `e50643b`.
Пакет uncertainty теперь в `internal/aprime/application/uncertainty`;
production service.go при переносе побайтно сохранён. Старые пакеты evidence
не переписываются. Указания «не включён в main» в прежних handoff описывают
состояние на момент их выпуска, до этого интеграционного коммита.

`012` и DSSE ранее приняты независимо и уже объединены. AD-03/AD-04 и TI-01
закрыты в ограниченном SQL-профиле по `0305e88`, не как Kubernetes e2e.
Runtime collection v1 имеет собственные процессы, mTLS, DSSE и запись проверки
над сохранёнными bytes; правила matching/selection FW-03/FW-04 остаются открыты.
Профиль 013 запрещает терминальную финализацию collection proof и обход нового
admission через старый submit. Наличие общего коммита не является независимой
приёмкой runtime. Kind и govulncheck остаются NOT RUN; ничего не устанавливалось
и не скачивалось. Подробности: [runtime handoff](HANDOFF-codex-witness-runtime-2026-10-28.md).

06.11.2026, по указанию владельца работа продолжается одним Codex с саморевью.
В загрузчике operator configuration ObservationWitness воспроизведён и исправлен
WR-CFG-01: повторы ключей, case/Unicode aliases, null и невалидный UTF-8 теперь
отвергаются до загрузки ключей/сетевых клиентов. File-list race/vet загрузчика
проходят, четыре семантических мутанта обнаружены. Общий gate в этой копии
красный: отсутствуют закреплённые зависимости в офлайн-кэше и Git history для
исторического аудита; 28 доступных пакетов прошли race. Полные процессы,
live PG/kind и govulncheck повторно не приняты. Это авторское саморевью.
[Отчёт, команды и ограничения](SELF-REVIEW-observation-config-codex-2026-11-06.md).

06.11.2026, следующий срез по прямому указанию владельца: разрешены Docker pulls
актуальных обычных образов; общий аудит отложен. Недостающий module cache
подготовлен без смены dependency versions. Root build/vet/race и race внутри
Debian `golang:latest` (Go 1.27.3) прошли; 30 пакетов PASS. Observation collection
повторена над PostgreSQL 18.6 и настоящим Kubernetes v1.37.0 в kind v0.33.0,
в отдельных Witness/Checker контейнерах. Два valid и три invalid, OpenSSL,
пять реальных RBAC 403 и два exact GET audit events наблюдались. Cleanup true.
Проверен явный internal-IP профиль Docker; штатный внешний kubeconfig-export
kind сохранил exit 1 и не объявлен успешным. FW-03/FW-04 остаются открытыми;
terminal collection finalization запрещена. В этой копии отсутствовала
`.git`: создана новая локальная история, начиная с `3a41695f`; прежняя не
восстановлена. Это саморевью одного Codex, без общего аудита.
[Текущий handoff и воспроизведение](HANDOFF-codex-observation-docker-2026-11-06.md).

06.11.2026, следующий основной срез одним Codex: `8ab6178c` добавляет настоящий
deploy-only release authorization checker (application + DSSE adapter + CLI).
Проверяется подпись exact frozen bytes и binding независимого домена, версии
spec projection, principal/key policy, artifact/CR/target/request/transport,
signed config revision и срока. Root build/vet/race прошли: 33 пакета PASS.
Docker Debian Go 1.27.3/OpenSSL 3.5.7: 28/28 случаев, 10/10 semantic mutants,
cleanup true. Саморевью, без независимой приёмки и общего аудита. Это отдельный
checker прототипного wire profile, не принятие всех К4/К12 и не cryptographic
admission: SQL `008–009` остаётся metadata-профилем. Подлинность/currentness
внешней policy, upstream CR canonicalization и context-preserving admission/PEP
bridge ещё OPEN; FW-03/FW-04 не менялись.
[Реализация, команды и границы](HANDOFF-codex-release-verifier-2026-11-06.md).

07.11.2026, интеграция release authorization с admission/Guard, `5c767b22`:
новый application service и mTLS PG adapter сохраняют полный independent intake
context вместе с DSSE bytes. Intake принимает только этот frozen document;
Go Guard заново проверяет bytes/current external policy. Новая `014` повторяет
context/pin barriers при записи и reserve/marker, закрывает legacy raw ACL paths
и сохраняет Deny/NoOp под expiry. Root build/vet/race: 35 packages PASS; Docker
PostgreSQL 18.6 — 18/18 случаев, 7 Go + 2 SQL semantic mutants обнаружены,
cleanup=true. Это саморевью одного Codex, без независимой приёмки и общего аудита.
SQL остаётся metadata barrier; Executor PEP, signed policy loader, upstream
CR canonicalization, ArtifactAuthorization/provenance и Kubernetes mutation
этим срезом не реализованы. FW-03/FW-04 не менялись.
[Текущий handoff и воспроизведение](HANDOFF-codex-release-admission-2026-11-07.md).

07.11.2026, первый Create-срез Executor PEP, `4e937e51`: pure service,
mandatory real release/artifact DSSE checks, exact retained Deployment bytes,
single-use opaque command и mTLS POST без retry/redirect/fallback. Новый
`dispatchgate/003` добавляет OID/preparation pins и consume barriers к
**изолированному gate 001**; это ещё не joined bridge с operationstore `001–014`.
Preparation/claims/reservations/qualification остаются synthetic privileged
fixtures. Root build/vet/race: 38 packages PASS. Owned PostgreSQL 18.6 + Go
process + loopback mTLS API: 15/15, включая настоящую потерю ответа COMMIT
с committed use, отсутствием HTTP и запретом replay; cleanup=true. Восемь
семантических мутантов обнаружены. Саморевью одного Codex, общий аудит и
независимая приёмка отложены. Полный SHA-256 Deployment JSON — lab profile,
не SecureWorkload/JCS; artifact permission — не OCI provenance. API fixture —
не Kubernetes. Signed trust loader, producers/budgets/joined bridge и production
composition ещё OPEN; owned Update/adoption закрыты до Witness/FW-03/FW-04.
[Реализация, evidence и следующий шаг](HANDOFF-codex-executor-pep-2026-11-07.md).

07.11.2026, следующий срез Executor PEP, `679c74c1`: новая operationstore `015`
соединяет admission `001–014` с gate `001 + 003`. Scoped producer создаёт
preparation из настоящих immutable rows и резервирует реальные attempt/contact
счета; отдельный Executor с external store/cluster pins атомарно записывает
conservative spend, реальный Attempt marker и gate marker/Unused/hold. PEP перед
consume и после TLS проверяет actual admission/Guard/session/release/budget
связь и реальные подписи. Operation после marker остаётся indeterminate.
Root build/vet/race: 38 packages PASS. Финальный owned PG/mTLS профиль: 19/19,
включая marker/consume COMMIT loss, atomic rollback и четыре marker/close races;
2 SQL semantic mutants обнаружены, cleanup=true. Саморевью одного Codex, без
общего аудита/независимой приёмки. Run7 с ошибочным TLS hook не принят; run8
подтверждает completed mTLS и новый primary read после SNI-hook. Enrollment,
qualification, current policy и preflight ещё fixtures; API не Kubernetes.
Полные recovery budgets/cancellation/classification, signed loader, production
Controller и actual Kubernetes/RBAC путь OPEN; Update/adoption/FW-03/FW-04 закрыты.
[Handoff, команды и точные пределы](HANDOFF-codex-executor-join-2026-11-07.md).

07.11.2026, следующий Create-срез, `ff89a0cf`: прежний joined admission/Guard/PEP
и SQL `001–015` выполнены на настоящем owned kind/Kubernetes 1.37.0 с отдельными
mTLS Observe/Mutate credentials, RBAC и static lab admission scope policy.
Финальный прогон 9/9, 15 RBAC 403, четыре policy refusals, named semantic RED
без policy; cleanup=true. Actual apiserver audit показывает ровно три runtime
Create: 201,409,403; replay/fallback отсутствуют, foreign UID/owner/image после
409 сохранены. Deployment имеет replicas=0: нет Pod/image pull/rollout claim.
Operation остаётся indeterminate; exact fixture GET не является signed Witness
proof или основанием для успеха. Production Go/SQL/dependencies не менялись;
root Go suite в этом Python-only срезе не повторялась. Авторское саморевью одного
Codex, общий аудит/независимая приёмка отложены. Production policy/session source,
enrollment/qualification lifecycle, Witness matching/selection/FW-03/FW-04 и
classification остаются OPEN; owned Update/adoption по-прежнему закрыты.
[Реальные команды, evidence и границы](HANDOFF-codex-executor-kind-2026-11-07.md).

08.11.2026, signed policy/session source, `492ff72c`: отдельный strict
`cmd/aprime-executor`, DSSE one-command policy capsule под внешним dedicated root,
primary-clock lease <=120s и независимый durable Linux rollback floor.
Source/transport используют один sealed capture actual TLS material; unsigned
policy fallback отсутствует. Timely signed revocation сохраняет новую ревизию
до отказа; rollback/fork запрещены и после restart. Final real PG/mTLS — 7/7,
real kind — 5/5 с actual audit Create 201/409/403, exact Observe UID, no Pods;
cleanup=true. Девять semantic mutants обнаружены. Root build/vet/race: 40 packages
PASS, один Groovy runtime SKIP; gofmt чист. Авторское саморевью одного Codex,
общий аудит/независимая приёмка отложены. SQL и зависимости не менялись.
Это offline short lease: unseen-policy withholding до expiry, полный restore
checkpoint доверенным владельцем, enrollment/qualification/clock health и
root lifecycle не закрыты. Signed Witness matching/FW-03/FW-04 и classification
остаются OPEN; Operation indeterminate, owned Update/adoption запрещены.
[Handoff, воспроизведение и evidence](HANDOFF-codex-executor-policy-2026-11-08.md).

08.11.2026, captured Witness matching/selection prerequisite, `b8c2f745`:
новые production Capture/Inspect процессы и SQL `016` сохраняют exact response
bytes атомарно с прежней v1 DSSE и задают immutable last-issued per-Attempt round.
Inspector заново проверяет подпись/body/context/freshness против independently
retained Create fields; forged DB valid и новый pending/invalid round не дают
старого favorable proof. Исправлен actual concurrent issuance deadlock: FK KEY
SHARE → FOR UPDATE заменён на совместимый NO KEY UPDATE. Final live PG/kind
15/15, шесть actual exact Witness GET и один runtime Create в audit, cleanup=true.
10 Go mutants и один SQL selection mutant обнаружены; сохранён pre-fix 40P01 RED.
Root build/vet/race: 41 packages PASS, один Groovy SKIP; gofmt чист.
Авторское саморевью одного Codex, общий аудит/независимая приёмка отложены.
Это не закрытие FW-03/FW-04: fields_match без independently expected UID остаётся
unbound, history unknown; finalization/ResourceBinding/attestation отсутствуют,
collection-only запрет 013 сохранён. SQL 001–015 / dependencies не менялись.
[Контракт, RED/GREEN и следующий срез](HANDOFF-codex-observation-matching-2026-11-08.md).

08.11.2026, typed selection/CAS prerequisite, `9fd7d38f` + `7d4996ac`: opaque observed-current-
absence proposal и новая `017` фиксируют immutable metadata selection + per-Attempt
head/version. Actual signature/body/currentness проверяются повторно внутри locked
transaction; новый valid/pending/invalid round, CAS/epoch changes не подменяют
frozen proposal. Final live 21/21, actual lost COMMIT response/stable-ID recovery,
queued issuance barrier и concurrent proposals→one event; cleanup=true.
6 Go mutants и 2 SQL CAS/isolation mutants обнаружены. Root build/vet/race: 41 packages PASS,
один Groovy SKIP, gofmt чист. Один Codex с саморевью, общий аудит отложен.
Attempt/Operation остаются indeterminate, use/hold/charges сохранены, terminal
proof отсутствует; collection-only запрет 013 не ослаблен. SQL 001–016 и зависимости
сохранены. FW-03/FW-04 в целом, terminal consumer/classification, ownership и outcome
attestation остаются OPEN. Global fence/lease не является scoped HA/restore fence.
[Handoff, protocol evidence и границы](HANDOFF-codex-observation-selection-2026-11-08.md).

SQL READ COMMITTED guard в `7d4996ac` не допускает stale transaction snapshots
через direct RR/SERIALIZABLE caller; named semantic oracle подтверждён live.

08.11.2026, qualified observed-absence consumer, `c00d0cb3`: новый `018` и
production finalizer переводят verifying→reconciled_absent только по current
selected signed absence с повторной actual signature/body verification под
terminal locks/CAS. State/journal/Operation projection/check/qualified+selected
proof атомарны. Старый raw collection API остаётся закрытым без qualification.
Live 17/17, queued issuer без lock-upgrade deadlock, late proof rollback и actual
lost terminal COMMIT recovery; cleanup=true. Три qualified Attempts завершены,
use/hold/spend сохранены, no retry/ResourceBinding/refund/external attestation.
6 Go mutants и 1 SQL terminal CAS mutant обнаружены. Root build/vet/race:
41 packages PASS, 1815 pass events, один Groovy SKIP; gofmt чист. Один Codex с
саморевью, общий аудит отложен. SQL sources 001–017 и зависимости не менялись.
Полные FW-03/FW-04, Create success/causality, owned Update/adoption, attestation,
clock/root distribution, scoped HA/restore и recovery budgets остаются OPEN.
[Handoff, evidence и следующий срез](HANDOFF-codex-observed-absence-2026-11-08.md).

08.11.2026, unsigned outcome preparation, `98482985`: новая 019 scoped RC read
связывает qualified reconciled_absent completion/journal/selected proof с exact
Witness bytes и frozen admitted context. Production `aprime-outcome-prepare`
заново проверяет actual signature/body/current trust/freshness и independently
retained CI/plan/work, затем выдаёт deterministic unsigned Statement/v1 + digest.
Local preparation predicate/schema/golden не являются VerifiedOutcomeAttestation.
Live 13/13: repeat bytes, wrong context/versions, scope/OID/ACL/isolation,
write-once valid, actual key revoke и forged valid+qualified terminal с wrong
actual signature → no Statement; cleanup=true. 6 Go mutants обнаружены; root
build/vet/race PASS, 42 packages / 1848 test pass events, один Groovy test SKIP,
gofmt чист. Один Codex с саморевью, общий аудит отложен. SQL 001–018 sources и
зависимости не менялись. Нет KMS/outcome authority/epoch, signed envelope,
persistent payload freeze, publication/CI success, retry/ownership/refund.
[Handoff, evidence и следующий signing gate](HANDOFF-codex-outcome-preparation-2026-11-08.md).

08.11.2026, outcome authority / pre-KMS payload freeze, `05715baf`: separate
root-signed outcome_attestation authority, purpose/target/SPKI/epoch/revision,
external pins/floors и dedicated scoped SecurityOperator LOGIN/OID/CAS. Новая 020
не меняет Witness/artifact epoch. Root/Witness/body/CI перепроверяются под RC locks;
один exact unsigned payload и audit event на Attempt атомарны, payload/DSSE PAE
SHA-256 отдельно constrained. Первый issuedAt сохраняется через commit/retry;
conflicting payload/new authority не пересобирает старый. Live 17/17: actual
crypto, scope/OID/CAS/epoch/revoke/restore, rollback, genuinely blocked concurrent
commits, actual authority wait, real lost COMMIT recovery; cleanup=true.
7 Go + 1 SQL semantic mutants обнаружены. Root build/vet/race: 42 packages PASS,
1878 test pass events, один Groovy test SKIP, gofmt чист. Один Codex с саморевью,
общий аудит отложен. SQL 001–019 sources и зависимости не менялись. Пока нет KMS,
signed envelope/accepted attestation/offline verifier/publication/CI success;
DB receipts/lookups не signing permits. Hold/use/spend сохранены, no retry/refund.
[Handoff, evidence и следующий KMS gate](HANDOFF-codex-outcome-freeze-2026-11-08.md).

08.11.2026, outcome KMS / DSSE envelope, `7bce8765`: новая 021, отдельно scoped
signer capability, один заранее funded round limit, durable marker с двумя
possible contacts перед Metadata/Sign и один accepted envelope/event на Attempt.
Production signer повторяет actual root/Witness/CI/frozen-byte checks под RC
locks после каждого TLS handshake и после Sign, проверяет actual provider SPKI,
ECDSA/DSSE exact PAE и canonical saved envelope при replay. Official OpenBao 2.7.2
UBI / non-dev Raft / TLS 1.3 mTLS, отдельный токен; strict exact-version string
ACL квалифицирован фактическими API probes. Runtime не имеет outcome private key.
Final owned PG18.6/kind1.37/OpenBao run 23/23: wrong SPKI/DER/version, lost KMS
reply, late audit rollback, actual DB-clock expiry, budget exhaustion, обе стадии
COMMIT reply loss, actual blocked concurrency и queued revoke. 15 frozen Attempts,
11 canonical envelopes; 17 actual provider Sign подтверждены provider audit,
15 Create 201 + 15 Witness GET 404, no Pods. Full Go build/vet/race/gofmt green,
6/6 semantic controls, саморевью; общий/independent audit отложен. SQL 001–020,
dependencies и historical evidence не менялись. Reconciled_absent сохраняет
history unknown, failed Operation, budgets/use/hold, без retry/ownership/refund/
success. Standalone offline CI semantics/revocation snapshot и publication gate,
provider HA/HSM/cloud/rotation qualification остаются OPEN.
[Handoff, evidence и следующий offline verifier gate](HANDOFF-codex-outcome-kms-2026-11-08.md).

08.11.2026, standalone offline outcome/Witness verifier, `bd167358`: новый
`aprime-outcome-verify` с public-only bootstrap, independent expected CI и двумя
separately rooted key-state snapshots/floors проверяет actual ECDSA/DSSE, exact
Statement/subject/request/target/terminal semantics и nested Witness/body/freshness
на explicit AsOf. IssuedAt не обновляет proof; exclusive ValidUntil учитывает все
trust/proof/snapshot-age bounds. Verified absence → CISuccess=false + exit 3,
invalid/unavailable → exit 1/empty stdout; supported profile не выдаёт success 0.
Final 34/34 cases после закрытия producer PG/kind/KMS, public mounts/network none;
35 processes (7 exit 3, 28 exit 1). One real marker-backed KMS outcome и 13 real
adversarial operator resigns отмечены отдельно; audit подтвердил все 14 signatures,
one Create 201 + one Witness GET 404, template replicas=0. Full Go build/vet/race/gofmt green,
8 unit semantic controls + compiled CLI exit mutant detected, self-review time
RED→GREEN; общий/independent audit отложен. SQL 001–021/dependencies/history не
менялись. Только reconciled_absent/as-of trust: signed-state publisher/distribution,
external monotonic checkpoint/rotation/restore и publication/interop gates остаются
OPEN; без ownership/retry/refund/CI deployment success или live state guarantee.
[Handoff, evidence и следующий trust-state publication gate](HANDOFF-codex-outcome-offline-2026-11-08.md).

09.11.2026, prerequisite running-Pod v2, `d52e7176`: отдельный native Go codec
для закрытого тела `aprime/deployment-template-bytes/v2`; явная версия сохранена
в opaque PEP wire. Bootstrap/policy/transport по-прежнему допускают только v1:
без независимой текущей платформенной квалификации v2 запрещён до consume/TLS,
до чтения credentials/DB и optional marker. Matching QualificationRef и реальная
release-подпись не заменяют квалификацию. Четыре isolated-copy цикла GREEN→named
RED→restored GREEN,17 native DSSE cases,16 прямых API403 и реальный Running Pod
в candidate-only стенде. Full Go build/vet/race/gofmt:44 tested packages,2201
test PASS, zero FAIL, прежний Groovy SKIP. Поддерживаемый v1 полный live путь
selection/finalization/freeze/KMS:23 cases/13 envelopes, cleanup/source pins true.
Это body prerequisite, не production v2 dispatch, Witness Pod observation или
v2 outcome. Исторический gate остаётся BLOCKED из-за отсутствующего45512a8;
исторические evidence, v1 bytes/goldens, SQL и formal не менялись. Один Codex,
саморевью, локальные коммиты; общий аудит отложен. Restore и root custody —
отдельные открытые решения. [Handoff и evidence](HANDOFF-codex-running-pod-v2-2026-11-09.md).

09.11.2026, signed platform assertion verifier, `0ecb43cf`: новый закрытый DSSE
профиль квалификации, отдельный purpose-root, immutable ID/revision/payload hash
и полное сравнение независимого enrollment. Public-only `aprime-platform-verify`
не имеет DB/Kubernetes/signing/dispatch ports. Проверены31 signed foreign Spec,
пять вариантов reuse другого root, expiry/final clock/revocation/old/forked pins.
Три named RED/restored GREEN; live40 CLI процессов (1 допустимый,39 отказов),
включая реальное пересоздание SA и смену UID; cleanup/source pins true.
Full Go45 tested packages/2292 PASS/zero FAIL, прежний Groovy SKIP. Общий gate
остаётся красным только из-за отсутствующего45512a8. Узкий crypto import bridge
добавлен явно, прочие запреты сохранены. Это проверка подписанного assertion,
не production current publisher/floor или v2 dispatch. Далее — versioned capsule
с qualification binding, fresh/fenced provider и связь с frozen body/session.
Один Codex, саморевью/локальные коммиты, общий аудит отложен.
[Handoff и evidence](HANDOFF-codex-platform-qualification-2026-11-09.md).

09.11.2026, qualified executor-policy capsule v2: отдельный подписанный capsule
с qualification binding/envelope, два внешних root, immutable body/session,
fresh independent current-head до/после проверки. Новый `aprime-executor-v2`
сохраняет обычный locked consume/recheck и явный qualified transport до/после TLS;
v1 форматы/entry points не расширены. Новый independent `sql/policyhead/001`
с read-only LOGIN/OID/enrollment, primary RC и owner-only revision/digest CAS.
Live04:12 checks, реальный001–023 intake/Guard/marker/consume, два отдельных PG/CA,
loopback mTLS, один POST/no replay, post-TLS revoke и restore-old-files refusal,
actual lost head-read COMMIT; cleanup/source pins true. Пять Go + два SQL named
RED/restored GREEN; прежние4 v1+3 qualification controls сохранены. Full Go46
tested packages/2328 PASS/zero FAIL, прежний Groovy SKIP. Исторический gate всё
ещё BLOCKED из-за45512a8. HTTP201 — receipt, Operation indeterminate, без ownership/
success/refund/retry. Это reference v2 dispatch; live Kubernetes facts/publisher,
Witness/default-aware v2 outcomes и production acceptance остаются OPEN.
Один Codex, саморевью/локальные коммиты, общий аудит отложен.
[Handoff и evidence](HANDOFF-codex-executor-capsule-v2-2026-11-09.md).

09.11.2026, Executor v2 → реальный Kubernetes → signed Deployment inspection:
новый owned kind/Cilium-профиль соединяет неизменённые001–023 Guard/PEP,
independent head PG и два разных mTLS actor для Create/exact GET. Новый явный
`aprime-observation-inspect-v2` проверяет подписанные точные байты Deployment,
полный защищённый template и закрытый список API defaults. Свежесть, current
trust, latest round и реальная подпись проверяются заново; DB valid недостаточен.
Live03:10 checks, один Create201/no replay, Running Pod/operator UID-lineage/
runtime probes, шесть Witness GET, actual drift/restore, forged valid/wrong key,
отзыв и отказ старых v1 selection/terminal/outcome для v2. Cleanup/source pins
true;5 Go GREEN→namedRED→restoredGREEN + отдельный server scope control. Full
Go46 tested packages/2364 PASS/zero FAIL, прежний Groovy SKIP. Исторический gate
всё ещё BLOCKED из-за45512a8. Pod-пробы пока не являются signed Witness proof;
inspection nonterminal/unbound/history unknown, signed terminal outcome v2 OPEN.
Один Codex, саморевью/локальные коммиты, общий аудит отложен.
[Handoff и evidence](HANDOFF-codex-executor-v2-kubernetes-2026-11-09.md).

10.11.2026, signed present-Pod proof после qualified Executor v2: отдельный
`aprime-pod-observation/v1`, collector/inspector и новая024; старые signed
Deployment/v1 outcome профили закрыты. Одноразовый claim LOGIN/OID и8 подтверждённых
ordinal charges, точные ограниченные GET/List, UID/RV lineage, закрытые defaults/
security/status поля, fresh primary trust/current external head/реальная
qualification и Witness signature. Live05:14 checks,2 Create201/40 Witness reads/
5 signed bundles, lost-COMMIT/no-GET/no-resume, actual drift/recreation, SQL scope/
OID/claim/ACL/CAS и head/key revoke; cleanup/source pins true.5 новых Go +2 SQL
named RED/restored GREEN; прежние5 v2 controls и10-check live после024 проходят.
Full Go47 tested packages/2415 PASS/zero FAIL, прежний Groovy SKIP. Отдельный
PAE/OpenSSL проверил7 Pod envelopes и3 trust bundles. Исторический gate всё ещё
BLOCKED из-за45512a8. Inspection nonterminal/history unknown, без ResourceBinding,
terminal evidence или KMS authority; versioned terminal v2 outcome остаётся OPEN.
Один Codex, саморевью/локальные коммиты, общий аудит отложен.
[Handoff и evidence](HANDOFF-codex-signed-pod-proof-2026-11-10.md).

10.11.2026, qualified Pod selection: код `dce355cd`, новая025 и отдельные
`aprime-pod-select`/`aprime-pod-selection-read`. Typed kind `qualified_present_pod/v1`
фиксирует точный byte-pair/UID/node/image/head/qualification reference только после
real crypto/projection/currentness; Prepare и locked Record проверяют CAS заново.
Отдельный selector LOGIN/capability, RC/NO KEY UPDATE parent locks, immutable
event+head atomicity, actual lost-COMMIT recovery по стабильному ID. Live02:
14 checks,2 Create/40 Witness reads,7 selections в двух БД6+1; late-write rollback,
queued issuer lock,9 SQL substitutions, OID/scope/ACL/RC, head/key revoke.4 новых
Go+2 SQL named RED/restored GREEN; прежние5 Pod controls и14-check live проходят.
Full Go47 packages/2446 PASS/zero FAIL, прежний Groovy SKIP;15 envelopes/3 trust
bundles проверены отдельным PAE/OpenSSL. Cleanup/source pins true; исторический
gate BLOCKED из-за45512a8. Attempt/verifying, Operation/indeterminate, hold1,
zero bindings/outcomes сохраняются. Это metadata selection, не terminal v2
proof или KMS permission. Следующий срез — qualified terminal consumer и отдельно
versioned outcome/freeze/sign. Один Codex, саморевью/локальные коммиты, аудит отложен.
[Handoff и evidence](HANDOFF-codex-pod-selection-2026-11-10.md).

10.11.2026, qualified Pod terminal consumer, `bbab1875`: новая026 и отдельные
finalize/history entry points выполняют Create-only verifying→succeeded после
повторной реальной crypto/currentness проверки под primary locks и точного
retained CI/plan/body/physical-qualification сравнения. Proof/state/journal/
projection/original receipt атомарны; lost COMMIT восстанавливается по stable ID,
конкурирующие авторизации дают один terminal event. Live02:17 checks,5 Creates/
48 Witness reads/6 signed bundles, late-write rollback, scope/OID/RC/ACL и head/
key revoke; cleanup/source pins true.5 Go+2 SQL controls и прежние9 Go/14-check
selection live проходят. Full Go47 packages/2486 test PASS/zero FAIL, Groovy SKIP;
13 envelopes/3 trust bundles и wrong-key refusal проверены отдельным OpenSSL.
Это historical DB metadata: SQL-credential способен записать ложный succeeded,
что явно воспроизведено как untrusted; runtime/crypto его отвергают. Binding/
owned Update/hold release/external v2 outcome/KMS не включены; следующий срез
обязан заново проверить raw proof/retained CI/current trust до freeze/sign.
Исторический gate BLOCKED из-за45512a8, общий аудит отложен; один Codex,
саморевью/локальные коммиты. [Handoff и evidence](HANDOFF-codex-pod-finalization-2026-11-10.md).

10.11.2026, v2 present-Pod outcome/pre-KMS freeze, `5c944fd0`: отдельные027,
policy media/version/predicate, prepare/freeze/history CLI и schema/golden.
Точный retained CI/plan/native body, actual Witness/qualification/current head
и outcome root проверяются заново под primary locks; одно immutable payload/PAE
и обязательный audit event на Attempt, stable issuedAt/command replay и actual
lost-COMMIT recovery. Live04:22 checks,6 Creates/48 Witness reads, scope/OID/RC,
late audit rollback, policy/head/key revoke, false DB succeeded и SQL byte poison
refusal перед будущим Sign.8 Go+2 SQL controls, прежние5 terminal controls и17-check
live проходят. Full Go48 packages/2555 test PASS/zero FAIL, Groovy SKIP; отдельный
OpenSSL проверил20 Pod/5 trust/26 policy frames и отрицательные подписи. Cleanup/
source pins true,667 source files привязаны к коммиту. Payload unsigned: KMS,
external v2 attestation/verification, binding/owned Update, custody/restore остаются
OPEN. Expired proof не обновляется автоматически; distributed atomicity нет.
Исторический gate BLOCKED из-за45512a8; один Codex, саморевью/локальные коммиты,
общий аудит отложен. [Handoff и evidence](HANDOFF-codex-pod-outcome-freeze-2026-11-10.md).

10.11.2026, v2 KMS signing, initial `6a938272` + signer-role hardening `11e62d2a`:
новая028 и отдельные sign/history CLI подписывают ровно027 frozen payload/PAE
после actual locked proof/CI/qualification/root/current-head проверок. Только
подтверждённый marker COMMIT выдаёт одноразовые два KMS-контакта; fixed funded
budget не сбрасывает uncertainty. Реальные SPKI/version/P256 DER/DSSE проверки,
one canonical envelope+audit, lost marker/accept COMMIT recovery, concurrency,
TLS/post-Sign revocation и false DB envelope/frozen-byte poison refusal проходят.
Саморевью выявило унаследованный Controller issuer: членство теперь INHERIT FALSE,
SET FALSE с явным clock grant; signing API отвергает широкую конфигурацию.
Final live07:28 checks,17 Creates/136 Witness reads, OpenBao UBI2.7.2 nonexportable
server key, без Alpine.5 Go+3 SQL semantic controls; прежние8 Go/22-check freeze
regression проходят. Full Go48 packages/2576 test PASS/zero FAIL, Groovy SKIP;
отдельный PAE/OpenSSL проверяет41 сохранённую запись envelope, включая replay и
partial-run duplicates, плюс2 false signature refusals.678 source files привязаны
к code commit, cleanup/source pins true; все неудачные harness/gate прогоны
сохранены отдельно. Whole historical gate BLOCKED из-за45512a8. Independent
external v2 offline/current consumer, binding/owned Update, custody/restore и
policy distribution остаются OPEN; профиль unknown/unbound сохранён. Один Codex,
саморевью/локальные коммиты, общий аудит отложен.
[Handoff и evidence](HANDOFF-codex-pod-outcome-kms-2026-11-10.md).

10.11.2026, independent v2 outcome consumer, `c994e14a` + regression `5f57b2ee`:
отдельные public-only offline и обязательный floor/head current CLI проверяют
реальный P256/DSSE до parsing, independent CI/plan/target, оба root-signed state,
Witness/qualification/Pod projection и прежние receipt/challenge/deadline.
Профиль succeeded/fields_match/unknown/unbound сохранён. Offline — только explicit
AsOf/CurrentTrust=false; current использует wall clock, свежий active policy head
до/после crypto и после exact confirmed remote/local checkpoint persistence.
Live01:1 Create/8 Witness reads/1 marker-backed KMS envelope,50 offline-векторов
(48 negative) и15 current-процессов; actual lost floor COMMIT, отдельный recovery
LOGIN, deny/rollback/recovery и head revoke проходят. После остановки всех сервисов
offline replay byte-identical/network-none.24 adversarial operator KMS re-signs
отдельны от runtime accounting.7 Go controls GREEN/named RED/restored GREEN и2
compiled CLI exit controls; полный Go48 packages/2654 PASS/zero FAIL, Groovy SKIP.
OpenSSL:49 valid outer records/1 fake refusal,4 valid+2 invalid distinct inner,
14 root frames. Первоначально surviving one-step floor mutant честно сохранён
как FAIL; прежний тест оставлен, добавлен двухшаговый rollback с правильным future
floor digest.696 code inputs/3 prepared inputs привязаны к Git, cleanup/source
pins true. Whole historical gate BLOCKED из-за45512a8. V2 SecurityOperator signed
state publication/delivery, active refresh/custody/whole-authority restore,
binding/owned Update остаются OPEN; current — fresh KNOWN state, не глобальная
latest-revocation или distributed atomicity. Один Codex, саморевью/локальные
коммиты, общий аудит отложен. [Handoff и evidence](HANDOFF-codex-pod-outcome-consumer-2026-11-10.md).
