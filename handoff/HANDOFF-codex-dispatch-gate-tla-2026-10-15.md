# Dispatch gate после ревью: GR-01/02 и ограниченный TLA+ срез

Дата: 15.10.2026. Владелец: Codex. База `9129ace`, рабочее дерево.
Статус: **исправления и новый формальный срез готовы к независимому ревью;
runtime отсутствует; commit не создавался**.

Во время работы появилось [независимое ревью Claude](REVIEW-claude-dispatch-gate-model-2026-10-15.md).
Блокирующих замечаний нет, GR-01 и GR-02 приняты и исправлены:

- Refusal не принимает caller CAS общего cluster ledger. Exact marker state
  и основание инвалидации проверяются атомарно, следующий ledger version
  назначает store. Запись соседнего scope не блокирует drainer.
- Setup больше не откатывает Changing. Его отдельная история сохраняется;
  Abort отказывает даже после privileged регресса проекции с новым CAS/basis.

Оба исходных случая воспроизведены RED до исправления. Подробности и новые
сценарии — [ответ GR-01/02](REVIEW-RESPONSE-codex-gate-model-gr01-gr02-2026-10-15.md).
Исправленный Go-набор прошёл `-race`, расширенный runner отклонил **19/19**
нарушений. Общие `go test -buildvcs=false -count=1 ./...`, `go vet`, `go build`,
`gofmt -l .`, `git diff --check` — exit 0:
[checks.json](DISPATCH-GATE-RECHECK-codex-2026-10-15-evidence/checks.json).
Общий checker выполнялся вне sandbox для прежних loopback httptest тестов.

## Формальный срез

Добавлены [DispatchGate.tla](../formal/dispatchgate/DispatchGate.tla), пять
конечных `.cfg`, воспроизводимый [runner](../formal/dispatchgate/check.py)
и [описание предпосылок/соответствия Go](../formal/dispatchgate/README.md).
Runtime Go-код для TLA+ не добавляется. Jar лежит в `/tmp`, не в репозитории.

Использован официальный `tla2tools.jar v1.7.4`, TLC `2.19` (08.08.2024),
OpenJDK `25.0.4.1`. Закреплённый SHA-256:
`936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`.
Download URL, точные команды, effective input hashes, exit codes, счётчики,
время wall/monotonic и неизменность исходников —
[run.json](DISPATCH-GATE-TLA-codex-2026-10-15-evidence/run/run.json).

```sh
python3 -I -B formal/dispatchgate/check.py \
  --jar /tmp/aprime-tla2tools-1.7.4.jar \
  --output handoff/DISPATCH-GATE-TLA-codex-2026-10-15-evidence/run
```

Команда завершилась exit 0; для повторения нужен новый output path.
TLC запускался вне sandbox: встроенный RMI monitor требует local socket.
Один worker, BFS, `-fp 0`, seed 1, heap 768 MB; симуляция/state constraints не
использованы, все baseline queues исчерпаны. Fingerprints оставляют указанный
TLC вероятностный риск коллизий; не заявляется математическое доказательство.

| Конфигурация | Distinct states | Глубина | Exit |
|---|---:|---:|---:|
| Основная: 1 кластер, 2 запроса, claim/trust 1…2, 1 change | 1 115 568 | 23 | 0 |
| Два независимых кластера | 921 600 | 27 | 0 |
| Неизвестная непрерывность | 900 | 12 | 0 |
| Два последовательных change | 49 484 | 22 | 0 |
| Повреждение gate projection после Changing | 8 984 | 17 | 0 |

В каждой конфигурации проверены **19 инвариантов**. Все **13** намеренно
ослабленных моделей дали конкретный ожидаемый контрпример; все **4** отдельных
reachability probes дали ожидаемую трассу. Эти nonzero TLC exits трактуются
только как ожидаемые counterexamples/witnesses и отдельно от baseline PASS.
Parse failure, другая ошибка, timeout и suspension не засчитывались.

Достигнутые важные трассы: поздний Send после Close; lost consume reply;
Abort при незавершённом UseAuthorized; Refused при Open после claim replacement.
Так модель явно сохраняет ограничение «close не fencing» и не блокирует
управляемую отмену неизменного P0 из-за UNKNOWN.

## Границы и передача

Новый `NoBlindRedispatch` ограничен одним физическим request/marker. Operation
FSM и typed eligibility новых Attempts того же Effect ещё не формализованы.
Полный тезисный model checking gate этим срезом не закрыт.

Atomic store actions, authenticated scopes, trusted cluster mapping, exact
completion proof и достаточная непрерывность — предпосылки модели. Нет SQL,
реальных clock/lease, signer/verifier, route enrollment, budgets, transport,
Argo CD и обычного P1 resume. Deadlock checking отключён для допустимых
терминальных/UNKNOWN состояний; fairness/liveness claims не делаются.
Модель не доказывает эквивалентность Go/TLA+/SQL и не заменяет concurrent SQL
тесты. **Полные DG/AC/CT/B3 gates NOT RUN, B3 не включён.**

Прежние evidence не переписывались. Файлы Claude, контракт и `qodana.yaml`
не редактировались; чужие параллельные B08 изменения не входят в этот срез.

Для независимой перепроверки: GR-01/02 по [ответу](REVIEW-RESPONSE-codex-gate-model-gr01-gr02-2026-10-15.md),
TLA+ guards и counterexamples по карте в README, особенно lost reply,
completion/continuity premises, исторический Changing и граница per-marker
`NoBlindRedispatch`. После перепроверки — отдельный реконструированный SQL
contract/schema/roles с реальными транзакционными и fault барьерами; до
принятия этих зависимостей runtime остаётся неподключённым.
