**Текущее состояние A′ — 22.10.2026**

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
Найденный при ревью RT-01 (P2) открыт: writer может поменять `effects.resource_id`
и тем самым обойти привязку `004/005`. Codex отдельно воспроизвёл все три трассы.
Следующий отдельный срез Claude — неизменность цели и идентичности Effect.
FW-03/FW-04 — открытые решения по digest/freshness. Общую защищённость результата
от runtime-writer до закрытия RT-01 не заявляем. Сами исторические `001/003`
не переписывались; старые зелёные наборы дефект не опровергают.

Ближайшие обязательные шаги: отдельное исправление RT-01 и его независимое ревью;
затем небольшой перенос uncertainty;
затем полноценный функциональный срез ObservationWitness с соответствующими
TLS/credentials/challenge/sign/submit gates, до заявлений о доверенном результате.
