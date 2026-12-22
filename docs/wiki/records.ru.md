# Архитектурные решения и история испытаний

<details>
<summary>На других языках</summary>

**Русский** · [English](records.en.md) · [简体中文](records.zh-CN.md)

</details>

Здесь собраны датированные решения, отчёты и материалы передачи проекта. На каждой странице указана ссылка на оригинал, по которому можно сверить результаты.

<a id="documents"></a>

## Документы

| Документы | Исходный путь |
|---|---|
| [A′. Исходники, моделирование угроз и задание на ревью](records/aprime-agent-handoff/context/original-handoff.ru.md) | `aprime-agent-handoff/context/original-handoff.md` |
| [Локальные проверки безопасности A′](records/aprime-agent-handoff/payload/docs/security-local.ru.md) | `aprime-agent-handoff/payload/docs/security-local.md` |
| [ADR — формат результата и имя независимого наблюдателя](records/handoff/ADR-2026-09-29-ATTESTATION-INTEROP.ru.md) | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md` |
| [ADR — Argo CD, Clean Architecture и масштабирование A′](records/handoff/ADR-2026-09-29-GITOPS-SCALE.ru.md) | `handoff/ADR-2026-09-29-GITOPS-SCALE.md` |
| [ADR: PostgreSQL dispatch gate и плановая смена admission](records/handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.ru.md) | `handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.md` |
| [ADR — границы пакетов и поэтапное внедрение](records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.ru.md) | `handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md` |
| [Источник политики исполнителя v1 — профиль реализации](records/handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.ru.md) | `handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.md` |
| [Постоянный потребитель отзыв контрольная точка (8 November 2026)](records/handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.ru.md) | `handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.md` |
| [Спокойное восстановление полномочий пола и перекрытие воплощения](records/handoff/ADR-2026-11-08-FLOOR-REINCARNATION.ru.md) | `handoff/ADR-2026-11-08-FLOOR-REINCARNATION.md` |
| [Реставрация независимого этажа и местного контрольная точка](records/handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.ru.md) | `handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.md` |
| [Наблюдение за профилем реализации matching/selection](records/handoff/ADR-2026-11-08-OBSERVATION-MATCHING.ru.md) | `handoff/ADR-2026-11-08-OBSERVATION-MATCHING.md` |
| [Типовое предложение об отсутствии наблюдений и профиль отбора транзакций](records/handoff/ADR-2026-11-08-OBSERVATION-SELECTION.ru.md) | `handoff/ADR-2026-11-08-OBSERVATION-SELECTION.md` |
| [Квалифицированный потребитель терминала наблюдаемого отсутствия](records/handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.ru.md) | `handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.md` |
| [Оффлайн проверка наблюдаемого отсутствия в явное время](records/handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.ru.md) | `handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.md` |
| [Регулятор результатов и точная заморозка полезной нагрузки до KMS](records/handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.ru.md) | `handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.md` |
| [Подписание итогов: явный профиль транзита OpenBao](records/handoff/ADR-2026-11-08-OUTCOME-KMS.ru.md) | `handoff/ADR-2026-11-08-OUTCOME-KMS.md` |
| [Профиль подготовки к наблюдаемому отсутствию](records/handoff/ADR-2026-11-08-OUTCOME-PREPARATION.ru.md) | `handoff/ADR-2026-11-08-OUTCOME-PREPARATION.md` |
| [Однократный выстрел прикрепил доставку HTTPS к огороженному потребителю](records/handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.ru.md) | `handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.md` |
| [Событие отзыв → подписано офлайн-состояние доверия (8 ноябрь 2026)](records/handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.ru.md) | `handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md` |
| [Разделение возможностей Jenkins](records/handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.ru.md) | `handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.md` |
| [Связанная с v2 конвергенция доверия и государства](records/handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.ru.md) | `handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.md` |
| [Канонический агентный контекст — трубопроводный инструмент TARGET A′](records/handoff/AGENT-CONTEXT.ru.md) | `handoff/AGENT-CONTEXT.md` |
| [Задание основному агенту: проверка подписи evidence и оставшиеся работы](records/handoff/BRIEF-FOR-MAIN-AGENT.ru.md) | `handoff/BRIEF-FOR-MAIN-AGENT.md` |
| [Задание Copilot: инвентаризация Kubernetes-команд генератора (G02, 01.10.2026)](records/handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.ru.md) | `handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.md` |
| [Решение владельца: Proposed → Cancelled](records/handoff/DECISION-owner-proposed-cancellation-2026-10-26.ru.md) | `handoff/DECISION-owner-proposed-cancellation-2026-10-26.md` |
| [Черновик контракта `SecureWorkload` v1alpha1, владения полями и scope/epoch](records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md) | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` |
| [A′. Исходники, моделирование угроз и задание на ревью](records/handoff/HANDOFF-AGENT-2026-11-19.ru.md) | `handoff/HANDOFF-AGENT-2026-11-19.md` |
| [Блокировка Create при откате Dispatch Authority](records/handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.md` |
| [Недоступность и перезапуск независимого якоря Dispatch Authority](records/handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.md` |
| [Proxy v2 с независимым якорем в рабочем Docker](records/handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.md` |
| [Восстановление независимого якоря Dispatch Authority](records/handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.md` |
| [Отказ Create и перезапуск реестра непрерывности](records/handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.md` |
| [Бэкап и восстановление реестра непрерывности](records/handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.md` |
| [Плановый бэкап рабочего реестра непрерывности](records/handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.md` |
| [Proxy v3 и реестр непрерывности в рабочем Docker](records/handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.md` |
| [Перезапуск рабочего реестра и новый Create через proxy v3](records/handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.md` |
| [Восстановление рабочего реестра непрерывности в Docker](records/handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.ru.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md` |
| [Защищённый Create в рабочем Docker-контуре](records/handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.md` |
| [Физическое переключение OperationStore на отставшую PostgreSQL standby](records/handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.md` |
| [Открытие новой эпохи Dispatch Authority после восстановления OperationStore](records/handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.md` |
| [Обычный перезапуск рабочего Create scope](records/handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.md` |
| [Защита Create при восстановлении OperationStore](records/handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.ru.md) | `handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.md` |
| [Состояние A′ на 11 ноября 2026](records/handoff/PROJECT-STATUS-2026-11-11.ru.md) | `handoff/PROJECT-STATUS-2026-11-11.md` |
| [Забор для восстановления OperationStore — предлагаемое решение](records/handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.ru.md) | `handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.md` |
| [Offline root и ограниченный отказ издателя — предлагаемое решение](records/handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.ru.md) | `handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md` |
| [Запуск профиля Pod v2 — предлагаемое решение и контрактный дифференциация](records/handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.ru.md) | `handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.md` |
| [Модель угроз A′ — принятый план защиты, 22.10.2026](records/handoff/THREAT-MODEL-2026-10-22.ru.md) | `handoff/THREAT-MODEL-2026-10-22.md` |
| [Транспорт A′ на проверенной ревизии](records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.ru.md) | `handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.md` |
| [Матрица будущей приёмки](records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.ru.md) | `handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.md` |
| [Развёртывание на новой Debian 13](records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.ru.md) | `handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md` |
| [Сквозная приёмка A′ через нативный I2P](records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.ru.md) | `handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md` |
| [Перенос до переустановки](records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.ru.md) | `handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.md` |
| [Сквозная приёмка A′ через Tor exit](records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.ru.md) | `handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.md` |
| [Задание основному агенту: проверка подписи evidence и оставшиеся работы](records/handoff/witness-signature-check-2026-09-28/BRIEF-FOR-MAIN-AGENT.ru.md) | `handoff/witness-signature-check-2026-09-28/BRIEF-FOR-MAIN-AGENT.md` |
