# Восстановление рабочего реестра непрерывности в Docker

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.en.md) · [简体中文](HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.zh-CN.md)

</details>

<a id="восстановление-рабочего-реестра-непрерывности-в-docker"></a>

Проверенная ревизия `25b32752beda3b45685ffbd9fca842260fc57eb2`. Восстановление и саморевью выполнил один разработчик.

<a id="архив-и-подтверждение"></a>

## Архив и подтверждение

Для проверки отказа и успешного Create использованы две отдельные одобренные Work с точными scope и разными целями. Финальный логический архив рабочего реестра включил их привязки. Его SHA-256 и полное состояние реестра совпали с независимой квитанцией Dispatch Authority №2. Архив восстановлен в новой PostgreSQL с отдельным PGDATA и свежими scoped TLS-клиентами. До подтверждения в восстановленной копии была закреплена физическая идентичность старой базы.

Исходный контейнер отключён от сети. До его остановки финальная отметка ограждения записана в Dispatch Authority. После остановки подтверждение сверило эту отметку, архив, кандидата и живые якорь и журнал. Исходный контейнер оставлен остановленным с отключённым автозапуском. Его PGDATA `continuity-data` сохранён.

[Отчёт восстановления](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-restore.json) · [Лог перехода](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/cutover.stdout.txt) · [Процедура подтверждения](../../../../sql/dispatchcontinuity/README.md#бэкап-и-восстановление-самого-реестра)

<a id="create-до-и-после-подтверждения"></a>

## Create до и после подтверждения

До подтверждения тот же образ proxy v3 получил отказ PostgreSQL `registry database instance requires independent confirmation`. Задание завершилось с кодом 1, локальный consume сохранился. В независимом журнале и в аудите Kubernetes появилось 0 новых Use и 0 новых Create. Отдельный Observe вернул HTTP 404.

После подтверждения свежая Work через proxy v3 получила HTTP 201 для `test-ns/test-app-continuity-recovered`. Независимый Observe вернул HTTP 200 с UID `3029592c-99dc-4f66-8d0c-4ee46665c0ec`. В журнале сохранились четыре прежних Use и добавился один новый. Повтор задания завершился с кодом 1 без нового Use или Create.

[Отказ до подтверждения](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/before-confirmation.json) · [Успешное задание](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/positive-job.json) · [Лог сеансов PostgreSQL](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/registry-session.log)

<a id="состояние-после-перехода"></a>

## Состояние после перехода

Штатный proxy v3 использует восстановленный реестр с прежним основным scope `coordination-continuity`. Сохранены исходные подписанные файлы Work и исторические квитанции Create. Оба проверочных scope остановлены. Дополнительный LOGIN переведён в NOLOGIN. Возвращены штатное условие Create и прежние права Observe. Для нового Deployment сохранён допуск на UPDATE. Квота `test-ns` увеличена с 4 до 5 pod. Все пять Deployment имеют по одной доступной реплике, UID четырёх прежних совпали.

Внешний floor сохранил последовательность 3. SHA-256 и inode consumer контрольная точка, ревизия источника 5 и идентичности и времена старта шести контейнеров доставки совпали с исходным снимком. Стандартная команда сняла бэкап активного реестра с независимой квитанцией №3. Рабочие архивы с квитанциями №2 и №3 находятся в приватных каталогах `tmp/dispatch-continuity-backups/2026-11-12-cutover-467bfcdf` и `tmp/dispatch-continuity-backups/2026-11-12-restored-467bfcdf`.

Штатный source gate в Docker прошёл 13 проверок. Сверены 732 входа с Git. Go race зарегистрировал 2440 PASS-событий тестов в 166 пакетах без FAIL.

[Исходный снимок](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-before.json) · [Итоговая сверка и квитанция №3](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-verification.json) · [Проверка исходников](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/source-gate.json) · [Лог Go race](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/go-race.jsonl.gz) · [Сводка проверок](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/qualification.json) · [Контрольные суммы](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/SHA256SUMS)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md)
