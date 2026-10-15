# Gate/store boundary после принятия К20

Дата: 15.10.2026. Автор: Codex. База `94e1238`.
Срез: **документальная спецификация перед реализацией**, не новый runtime.

## Результат

Подготовлена [граница store и матрица DG-01…24](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md).
Она конкретизирует принятые ADR/К20 без нового решения владельца:

- Один общий родительский gate на проверенный кластер охватывает все его
  ControlDomain/Placement. Новая область во время паузы не обходит барьер.
  Самостоятельные store для того же кластера без общего порядка не поддержаны.
- `CommitAttempt` остаётся созданием Proposed. Dispatch, close, use-site
  проверка, B3 release и смена стадии требуют отдельных портов с полномочиями.
- Close и marker/release берут общий lock до commit. Описаны обе очередности,
  closure checkpoint, атомарные marker/journal/hold/budget связи и CAS отказ.
- Gate version, admission epoch и worker claim epoch имеют разные роли.
  Reopen не позволяет переложить старую команду в новое поколение.
- Certificate привязан к immutable closure barrier и выходной Drained
  version. Следующие стадии используют текущий CAS и сохранённую цепочку;
  прежний certificate не является самостоятельным разрешением resume.
- Нормальный restart сохраняет gate, а восстановление старого backup требует
  отдельного основания: прежний UUID не доказывает полноту late-set.
- Уже пройденный PEP не отзывается закрытием. Такой запрос остаётся поздним
  до достаточного completion proof; UNKNOWN не снимается timeout или lease.

Первый lock-вариант намеренно простой: exclusive lock общего gate на короткую
транзакцию, без внешнего I/O внутри. Это цена throughput в пределах кластера;
оптимизация блокировок не входит в данный срез. Bootstrap первого Open,
реальная SQL-схема/grants, issuer/verifier, B09/B13 и recovery ещё не реализованы.

## Проверка

Исходные версии и SHA-256 — [inputs.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/inputs.json).
Воспроизводимая проверка UTF-8, локальных ссылок, пробелов, полного набора
DG ID, hashes входов и неизменности прежнего tracked дерева —
[check.py](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/check.py),
её результат — [checks.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/checks.json).
Это проверка документов, не исполнение описанных трасс и не независимое ревью.

Контракт, ADR, протокол, планы/требования Claude и Go-код не редактировались.
Изначальный посторонний `qodana.yaml` сохранён без изменений.
Go, модель, PostgreSQL, PEP и live Kubernetes в этом срезе **не запускались**.
**DG-01…24, AC-01…15, CT-01…07, B3-01…14 — NOT RUN. B3 выключен.**
Пакет подготовлен к ревью, не закоммичен.

## Передача Claude и следующий срез Codex

Для read-only ревью Claude: проверить новую спецификацию против AR-01…10,
К15/AR-02, К16, К18…20, особенно общий parent/новые области, exact generations,
close-versus-marker/release, replay certificate и сохранение late-set после
restart/incident. Владельческие документы менять для этого не требуется.
Просьба указать проверенную SHA-256 из checks и воспроизводимый контрпример,
если обнаружится обход. Это запрос технического ревью, не нового принятия К20.

Следующий отдельный исполнимый срез Codex — gate types/ports и конформанс-модель
с RED случаями close/marker, stale claim/gate epoch и restart. Затем реальная
PostgreSQL concurrency/fault/grants приёмка. Модель не доказывает SQL, CT на
kind не заменяют эти проверки и не дают основания включить B3.
