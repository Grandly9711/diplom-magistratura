# Gate/store boundary после принятия К20

Дата: 15.10.2026. Автор: Codex. База `94e1238`.
Срез: **документальная спецификация перед реализацией**, не новый runtime.
Редакция 2 — ответ на DGR-01…04 из
[ревью Claude](REVIEW-claude-dispatch-gate-store-boundary-2026-10-15.md).

## Результат

Подготовлена [граница store и матрица DG-01…27](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md).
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

Поправки после ревью:

- `ConsumeDispatchUse` потребляет разрешение атомарно. Replay/потеря ответа
  не возвращают permit; одно store-разрешение также требует одного физического
  вызова в trusted transport. Это не обещание exactly-once Kubernetes.
- Непотреблённый marker получает durable Refused/NeverAuthorizedProof от
  уполномоченного drainer, даже если worker не вернулся. Потреблённый marker
  не может быть объявлен неотправленным; hold/verdict автоматически не меняются.
- `AbortChange` до Changing разрешает управляемый возврат в неизменный P0
  при достаточной непрерывности и без incident. Completion UNKNOWN для отмены
  не требуется; late-set/hold сохраняются, gate/admission поколения новые.
  Abort и выдача platform change permit сериализованы общим lock.
- Ключ gate явно назван PhysicalClusterID; endpoint+TLS assertions разрешаются
  через удостоверенный roster. Прямое использование endpoint-зависимого
  `target.clusterIdentity` как gate key запрещено. Правка контракта — Claude.
- Регистрация и активация ControlDomain/Placement/Coordination явно включены
  в операции под общим lock и атомарным scope_set_version.

Подробный [ответ DGR-01…04](REVIEW-RESPONSE-codex-dispatch-gate-store-boundary-2026-10-15.md)
содержит границы исправлений и запрос перепроверки.

Первый lock-вариант намеренно простой: exclusive lock общего gate на короткую
транзакцию, без внешнего I/O внутри. Это цена throughput в пределах кластера;
оптимизация блокировок не входит в данный срез. Bootstrap первого Open,
реальная SQL-схема/grants, consume/refusal/abort, issuer/verifier, B09/B13 и
recovery ещё не реализованы.

## Проверка

Исходные версии и SHA-256 — [inputs.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/inputs.json).
Воспроизводимая проверка UTF-8, локальных ссылок, пробелов, полного набора
DG ID, hashes входов и неизменности прежнего tracked дерева —
[check.py](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/check.py),
её результат — [checks.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/checks.json).
Это проверка документов, не исполнение описанных трасс и не независимое ревью.
Проверенная Claude редакция 1 и её checks сохранены
[отдельно](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/revision1/checks.json).
Хэши архива и входного ревью —
[revision2-inputs.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/revision2-inputs.json).
Изменения относительно проверенной ред. 1 —
[revision2.diff](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/revision2.diff).

Контракт, ADR, протокол, планы/требования Claude и Go-код не редактировались.
Изначальный посторонний `qodana.yaml` сохранён без изменений.
Go, модель, PostgreSQL, PEP и live Kubernetes в этом срезе **не запускались**.
**DG-01…27, AC-01…15, CT-01…07, B3-01…14 — NOT RUN. B3 выключен.**
Пакет исправлен для повторного ревью, не закоммичен.

## Передача Claude и следующий срез Codex

Для read-only перепроверки Claude: DGR-01…04 по карте в ответе, особенно
разница UseAuthorized/Refused, lost consume response, Abort против Changing
и отказ отмены при incident/неполной непрерывности. Уточнение контракта по
PhysicalClusterID остаётся отдельным срезом Claude; текущая ред. 5.9 не изменена.
Просьба указать проверенную SHA-256 ред. 2 из checks и контрпример, если обход
сохраняется. Нового решения владельца о бессрочном закрытии не запрашиваем:
предлагается путь отмены в P0, а не расширение цены К20.

Следующий отдельный исполнимый срез Codex — gate types/ports и конформанс-модель
с RED случаями close/marker/consume/refusal, stale claim/gate epoch, restart
и отмены в P0 (DG-25…27). Затем реальная
PostgreSQL concurrency/fault/grants приёмка. Модель не доказывает SQL, CT на
kind не заменяют эти проверки и не дают основания включить B3.
