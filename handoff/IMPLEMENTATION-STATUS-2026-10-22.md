**Текущее состояние A′ — 22.10.2026**

База реализации: `45512a8`. Этот документ учитывает narrow write adapters,
которых ещё нет в старом описании README. README и ряд комментариев закреплены
историческими auditors; их обновление выполняется вместе с разделением
исторической проверки и проверки текущего дерева, без переписывания evidence.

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

Общий gate `conformance/uncertaintyflowpg/verify.py` — **14/17**, exit 1:
GO-PG-READER, WRITE-CONTEXT и INITIAL-ATTEMPT требуют отсутствующий локальный
`qodana.yaml`, который не входит в `45512a8`. Это открытый дефект старой
воспроизводимости (OW-05), не новая ошибка Go/PG и не зелёная приёмка.
Старые packets не исправлялись; полная историческая перепроверка не заявляется.
Claude начал read-only review 002/003/К24 и последних writes; результат ожидается.

Ближайшие обязательные шаги: независимое ревью последней реализации;
forward-compatible проверка исторических evidence; небольшой перенос uncertainty;
затем полноценный функциональный срез ObservationWitness с соответствующими
TLS/credentials/challenge/sign/submit gates, до заявлений о доверенном результате.
