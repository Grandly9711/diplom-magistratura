# Proxy v3 и реестр непрерывности в рабочем Docker

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.en.md) · [简体中文](HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.zh-CN.md)

</details>

<a id="proxy-v3-и-реестр-непрерывности-в-рабочем-docker"></a>

Проверенная ревизия `441491f0d56ff4b94eb4b307eea632de393bbbb5`. Развёртывание, проверка и саморевью выполнены одним разработчиком.

<a id="рабочий-профиль"></a>

## Рабочий профиль

В контуре `aprime-delivery-work` работает `aprime-delivery-work-dispatch-continuity` с PostgreSQL 18.6 (Debian). Реестр имеет собственные PGDATA, PostgreSQL system identifier, CA и scoped mTLS LOGIN. Сеть внутренняя, порты на хост не опубликованы. Контейнер настроен на перезапуск с Docker, серверные TLS-файлы хранятся в PGDATA. Runtime может получить допуск через `require_active`, а подтверждение восстановления принадлежит оператору реестра. Прежние SQL-вызовы proxy и якоря отозваны для runtime.

В отдельном scope и lane одобрен Create для `test-ns/test-app-continuity`. Сохранён действующий Kubernetes mutator и его аудит, kind продолжил работу без перезапуска. Admission разрешает Create только для новой цели и сохраняет прежние правила UPDATE. Старый anchored scope остановлен, его история и Deployment сохранены.

Первый старт новой БД остановился на подготовке bind-каталога. При `umask 077` PostgreSQL не мог пройти через каталог PGDATA с режимом `0700`. Подготовка теперь явно устанавливает `0755` на корне bind внутри приватного каталога оператора. Первый старт завершился до миграций рабочего якоря, Dispatch Authority и изменений Kubernetes. Повторная установка прошла.

[Команда установки и проверки](../../../../scripts/docker-delivery/WORK-LOCAL.md#переход-действующего-create-на-v3)

<a id="подтверждённый-create"></a>

## Подтверждённый Create

Authorizer, Intake и Guard подготовили новую работу. Одноразовый Compose job использовал закреплённый образ v3, шесть внутренних сетей и шесть только для чтения подключений, включая `/continuity`. В одном backend реестра зафиксированы `require_active` и проверка сессии после COMMIT якоря и журнала. API вернул HTTP 201. Независимый Observe получил HTTP 200 и UID `eb8d250a-0a7d-4506-ad79-c064deb16095`, совпавший с аудитом единственного Create. Новый Use записан один раз. Повтор вернул код 1 без новой записи Use и POST. Активная запись оператора закреплена как v3.

[Запись развёртывания](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/rollout.json) · [Журнал реестра](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/registry-session.log)

<a id="сохранность-и-проверка-исходников"></a>

## Сохранность и проверка исходников

Штатный `dispatch-local.py verify` подтвердил активный v3. Варианты `--anchor-v2` и `--legacy` подтвердили прежние UID, доступные реплики и прежние записи Use. Совпали состояния всех шести контейнеров доставки, floor с последовательностью 3, SHA-256 и inode consumer контрольная точка и ревизия источника 5.

На итоговой ревизии прошли 13 проверок исходников, включая Go race. Сверка исходников и сводка сырых событий сохранены рядом с журналом. Первый gate зафиксировал изменение скрипта после исправления PGDATA.

[Сверка рабочего контура](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/working-verification.json) · [Сводка исходного gate](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.md)
