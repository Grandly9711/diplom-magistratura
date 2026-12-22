# Недоступность и перезапуск независимого якоря Dispatch Authority

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.en.md) · [简体中文](HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.zh-CN.md)

</details>

<a id="недоступность-и-перезапуск-независимого-якоря-dispatch-authority"></a>

Проверенная ревизия `3bdfc429663bdce3c79110fa74a05992a197c364`. Проверка и саморевью выполнены одним разработчиком.

<a id="отказ-при-недоступном-якоре"></a>

## Отказ при недоступном якоре

На отдельном Docker-стенде подготовили одобренный Create. После проверки метаданных оператор приостановил только контейнер независимого якоря. Proxy подтвердил локальный consume OperationStore и вернул код 1 с диагностикой неподтверждённой непрерывности журнала. Предварительный Use откатился. В Dispatch Authority осталось ноль записей Use, в аудите Kubernetes ноль Create, независимый GET получил HTTP 404.

После `docker unpause` сохранились отметка журнала и ревизия 1 якоря. Два новых одобренных запроса получили по HTTP 201. Отдельные проверки восстановления старого журнала, восстановления OperationStore и возврата актуального журнала сохранили ожидаемую блокировку. Все семь проверок и очистка стенда прошли.

<a id="рабочий-docker"></a>

## Рабочий Docker

Оператор удерживал `dispatch_lock` и проверил отсутствие выполняющихся заданий перед `docker restart --time 20 aprime-delivery-work-dispatch-anchor`. Перезапустился только контейнер якоря. Сохранились его идентификатор, постоянный PGDATA, TLS-пин и PostgreSQL system identifier. Совпали история, привязки LOGIN/OID, ревизия 2 рабочего scope и операторская остановка прежнего scope на ревизии 1.

Клиент с рабочим сертификатом до и после выполнил запрос по TLS 1.3 с `sslmode=verify-full`. LOGIN сохранил право на scoped advance и отсутствие доступа к внутренней схеме. `dispatch-local.py verify` и `verify --legacy` подтвердили прежние UID и доступные реплики обоих Deployment. Последовательность floor осталась 3. SHA-256 и inode контрольная точка, ревизия источника 5 и состояния шести контейнеров доставки совпали.

<a id="проверки-исходников"></a>

## Проверки исходников

Штатный Docker source gate прошёл все 13 проверок. Сверены 720 входов с Git. Go race зарегистрировал 2433 PASS-события тестов без FAIL.

[Сценарий недоступности](../../../../conformance/dispatchanchor/check.py) · [Отчёт стенда](../../../../handoff/DISPATCH-ANCHOR-AVAILABILITY-2026-11-12-evidence/docker-report.json) · [Сверка рабочего перезапуска](../../../../handoff/DISPATCH-ANCHOR-AVAILABILITY-2026-11-12-evidence/working-restart.json) · [Сводка проверок](../../../../handoff/DISPATCH-ANCHOR-AVAILABILITY-2026-11-12-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.md)
