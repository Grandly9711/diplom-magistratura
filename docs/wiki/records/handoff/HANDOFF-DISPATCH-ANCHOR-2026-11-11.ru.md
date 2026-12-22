# Блокировка Create при откате Dispatch Authority

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-ANCHOR-2026-11-11.en.md) · [简体中文](HANDOFF-DISPATCH-ANCHOR-2026-11-11.zh-CN.md)

</details>

<a id="блокировка-create-при-откате-dispatch-authority"></a>

Проверенная ревизия `08f867eb5389cb717accdd9ff0c16b014f177b0f`. Реализация и саморевью выполнены одним разработчиком.

Профиль `aprime-dispatch-proxy/v2` привязывает scope к независимому PostgreSQL-якорю. Под блокировкой scope журнал формирует предварительный Use и обе контрольные отметки. Proxy подтверждает COMMIT якоря до COMMIT журнала. Затем проверяются текущие полномочия перед POST. При несовпадении якорь фиксирует `journal_mismatch`, а транзакция журнала откатывается. Локальный consume OperationStore учитывается отдельно.

Миграция 003 отзывает у proxy прежний `burn`. После привязки локальная смена статуса и recovery epoch отклоняется. Операторскую остановку scope фиксирует независимый якорь. Для v1 и v2 используются отдельные строгие схемы конфигурации. [Подготовка профиля и границы](../../../../sql/dispatchanchor/README.md)

<a id="проверка-на-docker-стенде"></a>

## Проверка на Docker-стенде

1. Четыре отдельные PostgreSQL обслуживали OperationStore, policy head, Dispatch Authority и якорь. Использовались PostgreSQL 18.6, kind и отдельные mTLS LOGIN. Конфигурация v2 без якоря отклонена.
2. Два разных одобренных запроса получили по одному HTTP 201 и разные UID Deployment. Якорь дошёл до ревизии 3. Бэкап журнала снят между отправками, после регистрации второго запроса.
3. Бэкап восстановили под прежним именем базы. Адрес, TLS, UUID, LOGIN и открытая эпоха 1 сохранились. В журнале остался первый Use. Новый одобренный запрос получил отказ до POST. Якорь сохранил ревизию 3, историю и причину `journal_mismatch`.
4. После восстановления OperationStore повтор исходного запроса также получил отказ. После возврата актуального журнала ещё один новый запрос получил отказ. Для всех трёх попыток локальный consume подтверждён, число Create в аудите осталось равным двум, Observe вернул HTTP 404.

Прошли шесть проверок v2 и шесть проверок регрессии v1, оба стенда очищены. Первый черновой прогон остановился на ожидании английского сообщения CLI. Второй обнаружил указательный тип, который строгий декодер отклонил. Оба случая исправлены, stderr сохранён. Прошли 13 проверок исходников и Go race с 2433 PASS-событиями тестов без FAIL. Сверены 718 входов с Git.

Рабочий Docker-контур проверен чтением. Floor сохранил последовательность 3, хеш и inode контрольная точка совпали. У рабочего Deployment прежний UID. Профиль v2 и миграция 003 проверены на отдельном стенде. Граница защиты предполагает сохранность независимого якоря.

<a id="воспроизведение"></a>

## Воспроизведение

Подготовьте кешированные образы и инструменты Docker-профиля и пять свободных внутренних подсетей.

~~~sh
mkdir -p tmp/dispatch-anchor-repro/scratch
python3 -I -B conformance/dispatchanchor/check.py \
  --output tmp/dispatch-anchor-repro/evidence \
  --scratch tmp/dispatch-anchor-repro/scratch \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --source-subnet 172.30.235.0/24 --policy-subnet 172.30.236.0/24 \
  --kind-subnet 172.30.237.0/24 --fence-subnet 172.30.238.0/24 \
  --anchor-subnet 172.30.239.0/24
~~~

[Сценарий Docker](../../../../conformance/dispatchanchor/check.py) · [Отчёт v2](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/anchored-report.json) · [Сверка рабочего состояния](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/working-floor-checkpoint.json) · [Сводка и логи](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.md)
