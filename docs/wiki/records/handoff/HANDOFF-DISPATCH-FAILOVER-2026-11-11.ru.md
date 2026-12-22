# Физическое переключение OperationStore на отставшую PostgreSQL standby

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-FAILOVER-2026-11-11.en.md) · [简体中文](HANDOFF-DISPATCH-FAILOVER-2026-11-11.zh-CN.md)

</details>

<a id="физическое-переключение-operationstore-на-отставшую-postgresql-standby"></a>

Проверенная ревизия `2e6c29da45e9b7d476a288fed9377352685444b3`. Реализация, проверка и саморевью выполнены одним разработчиком.

<a id="сценарий"></a>

## Сценарий

1. В отдельном Docker-контуре подняли второй PostgreSQL 18.6. Стенд проверил физический бэкап через `pg_verifybackup` и дождался потока WAL по mTLS. Запрос транзакции на запись в standby получил отказ.
2. До первой работы оператор прекратил репликацию. Исходный primary выполнил один Create через proxy. Маркер появился в OperationStore, внешний журнал добавил Use в эпохе 1. Маркер в standby отсутствовал, её WAL отставал.
3. Оператор закрыл scope и отозвал policy head. Прежняя сессия OperationStore завершилась, новое подключение получило отказ. Команда повышения standby отказала дважды. Первый отказ получен при подключённом primary, второй после отключения его от сети, пока PostgreSQL ещё работала.
4. После остановки прежнего контейнера и сверки его сетевых подключений оператор повысил standby при закрытом scope. PostgreSQL сохранила идентификатор кластера и перешла с timeline 1 на timeline 2. Новый primary получил отдельный сетевой адрес и TLS-ключ. Прежний клиентский сертификат не прошёл аутентификацию на новом primary.
5. После смены полномочий proxy и независимого GET оператор открыл эпоху 2. Старый запрос не получил повторную регистрацию. Новый авторизованный запрос получил один HTTP 201 и новый UID Deployment. Dispatch Authority сохранила исходный Use и добавила второй с последовательностью 2.

Девять проверок физического переключения и шесть проверок логического восстановления прошли, оба стенда очищены. Первый физический прогон остановился на незавершённом SQL-запросе runner. Его stderr сохранён. Прошли все 13 проверок исходников. Сверены 712 входов с Git, Go race зафиксировал 2427 PASS-событий тестов при обходе 166 пакетов.

Рабочий контур проверен чтением. Floor сохранил последовательность 3, хеш и inode контрольная точка совпали. Рабочий Create сохранил эпоху 1 и прежний UID доступного Deployment.

Прогон покрывает управляемое переключение с одним Docker-демоном, намеренным отставанием WAL и независимой Dispatch Authority. Переключение между хостами и восстановление самой Dispatch Authority требуют отдельных проверок.

<a id="воспроизведение"></a>

## Воспроизведение

Подготовьте кешированные образы и инструменты рабочего Docker-профиля, новый каталог результата и четыре свободные внутренние подсети.

~~~sh
mkdir -p tmp/dispatch-failover-repro/scratch
python3 -I -B conformance/dispatchfailover/check.py \
  --output tmp/dispatch-failover-repro/evidence \
  --scratch tmp/dispatch-failover-repro/scratch \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --source-subnet 172.30.235.0/24 --policy-subnet 172.30.236.0/24 \
  --kind-subnet 172.30.237.0/24 --fence-subnet 172.30.238.0/24
~~~

[Сценарий Docker](../../../../conformance/dispatchfailover/check.py) · [Отчёт физического переключения](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/physical-report.json) · [Журнал PostgreSQL](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/postgres-timeline.txt) · [Сводка проверок](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.md)
