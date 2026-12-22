# Отказ Create и перезапуск реестра непрерывности

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.en.md) · [简体中文](HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.zh-CN.md)

</details>

<a id="отказ-create-и-перезапуск-реестра-непрерывности"></a>

Проверенная ревизия `b3686e1758ae1fd3f77b944499f5d796074e62ac`. Проверка и саморевью выполнены одним разработчиком.

<a id="отдельный-docker-стенд"></a>

## Отдельный Docker-стенд

Сценарий запустил proxy v3 с настоящими PostgreSQL 18.6 (Debian) и Kubernetes kind с Cilium. Реестр получил отдельную сеть и собственный Docker-том PGDATA. Для отказа остановлен только контейнер реестра командой `docker stop --time 20`. Proxy вернул код 1 с диагностикой неподтверждённой непрерывности. OperationStore сохранила единственный локальный переход в `use_authorized`. В Dispatch Authority осталось ноль Use, в аудите Kubernetes ноль новых Create, независимый Observe вернул HTTP 404. Отметки Dispatch Authority и якоря совпали с исходными.

Команда `docker start` запустила тот же контейнер с тем же томом. Время старта PostgreSQL изменилось. Сохранились system identifier, OID базы и LOGIN, текущая инкарнация и привязки реестра. Scoped LOGIN снова получил допуск по TLS 1.3 на прежнем маршруте. Повтор прежнего задания отклонён как уже использованный, без нового локального перехода, Use или POST.

Новое одобренное задание с другим WorkID и маркером получило HTTP 201. Аудит записал ровно один Create, независимый Observe получил HTTP 200 и тот же UID. В Dispatch Authority появился один Use новой работы. Остальные сценарии восстановления якоря на этом стенде тоже прошли. Подтверждены все 11 проверок и очистка, включая удаление тома реестра.

[Сценарий](../../../../conformance/dispatchanchorrestore/check.py) · [Отчёт стенда](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/docker-report.json) · [Лог прогона](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/docker.stdout.txt)

<a id="рабочий-контур-и-исходники"></a>

## Рабочий контур и исходники

Рабочий контур проверен чтением до и после прогона. Совпали floor с последовательностью 3, SHA-256 и inode consumer контрольная точка, ревизия источника 5 и состояния шести контейнеров доставки. Совпали идентификаторы и времена старта шести контейнеров рабочего dispatch, включая реестр. Все три рабочих Deployment сохранили UID и доступные реплики.

Штатный Docker source gate прошёл 13 проверок. Сверены 728 исходных входов с Git. Go race зарегистрировал 2440 PASS-событий в 166 пакетах без FAIL.

[Сверка рабочего контура](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/working-preservation.json) · [Сводка исходного gate](../../../../handoff/DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.md)
