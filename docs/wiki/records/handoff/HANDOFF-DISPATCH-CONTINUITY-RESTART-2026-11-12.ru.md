# Перезапуск рабочего реестра и новый Create через proxy v3

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.en.md) · [简体中文](HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.zh-CN.md)

</details>

<a id="перезапуск-рабочего-реестра-и-новый-create-через-proxy-v3"></a>

Проверенная ревизия `426765ea7f71b946efec9856087bab53277c29c8`. Операция, проверка и саморевью выполнены одним разработчиком.

<a id="рабочий-перезапуск"></a>

## Рабочий перезапуск

Под `dispatch_lock` проверено отсутствие активных proxy jobs и runtime сессий реестра. `docker restart --time 20` выполнен для точного ID `aprime-delivery-work-dispatch-continuity`. Время старта PostgreSQL изменилось. Сохранились ID контейнера, внутренний адрес, bind PGDATA, PostgreSQL system identifier, OID базы и LOGIN, строки реестра и дайджесты публичных TLS-сертификатов. Scoped LOGIN до и после получил допуск по TLS 1.3 с `sslmode=verify-full`. Отметки якоря и Dispatch Authority сразу после перезапуска совпали с исходными.

[Сверка перезапуска](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/registry-restart.json)

<a id="новый-одобренный-create"></a>

## Новый одобренный Create

Выбран отдельный target `test-ns/test-app-continuity-restart` с собственными scope и lane. Точный Create был разрешён на время проверки. Новый выпуск прошёл Authorizer, Intake и Guard. Одноразовый Docker job использовал установленный образ, шесть внутренних сетей и те же TLS-пины proxy v3. В одной PostgreSQL-сессии зафиксированы `require_active` и проверка доступности удерживаемого допуска после COMMIT журнала и якоря.

Proxy вернул HTTP 201. Аудит записал ровно один Create, а независимый Observe получил HTTP 200 и тот же UID `bbab05b2-9e54-4e83-b183-2a449fb6c37a`. Dispatch Authority сохранила три прежних Use и добавила один новый. Повтор задания завершился с кодом 1 без новой записи Use или POST.

Тестовый scope остановлен в якоре. Временное разрешение Observe отозвано. Прежняя точная цель Create восстановлена, для нового Deployment оставлено разрешение UPDATE. Новый Deployment сохранён с одной доступной репликой. Квота `test-ns` поднята с трёх до четырёх Pod. Штатная запись `operator-v3.json` совпала побайтово с исходной.

[Запись Create](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/create.json) · [Лог реестра](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/registry-session.log)

<a id="сохранность-и-проверки-исходников"></a>

## Сохранность и проверки исходников

Сверены UID и доступные реплики всех трёх прежних Deployment. Совпали floor с последовательностью 3, SHA-256 и inode consumer контрольная точка, ревизия источника 5 и состояния шести контейнеров доставки. В рабочем dispatch изменилось только время старта реестра.

Штатный Docker source gate прошёл 13 проверок. Сверены 728 входов с Git. Go race зарегистрировал 2440 PASS-событий в 166 пакетах без FAIL.

[Рабочая сверка](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/working-verification.json) · [Сводка исходного gate](../../../../handoff/DISPATCH-CONTINUITY-RESTART-2026-11-12-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.md)
