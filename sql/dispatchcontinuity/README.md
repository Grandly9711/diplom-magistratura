# Восстановление независимого якоря

В профиле `aprime-dispatch-proxy/v3` отдельная PostgreSQL непрерывности
хранит текущую инкарнацию якоря и операторский запрет Create на время
восстановления. Реестр хранится и восстанавливается отдельно от
Dispatch Authority и якоря. В рабочем контуре доставки floor и consumer
checkpoint обслуживают прежний протокол.

## Первичная регистрация

- Подготовьте отдельные PGDATA, оператора, CA и scoped mTLS LOGIN
  реестра. Примените `001_dispatch_continuity.sql`.
- При остановленных заданиях примените
  [002_recoverable_incarnation.sql](../dispatchanchor/002_recoverable_incarnation.sql)
  на якоре и [004_recoverable_proxy.sql](../dispatchfence/004_recoverable_proxy.sql)
  на Dispatch Authority. Миграции отзывают предыдущие вызовы proxy.
- Для действующего якоря получите `dispatch_anchor_core.instance()`.
  Это связка PostgreSQL system identifier и OID базы. Оператор один раз
  регистрирует текущую инкарнацию в `dispatch_anchor_core.incarnations`
  и `incarnation_heads`. Независимый оператор фиксирует те же значения
  в `dispatch_continuity_core.incarnations` и `heads`. В `principals`
  регистрируются actual LOGIN/OID и точные authority, lineage и scope.
- В конфигурации v3 поле `Anchor` содержит `ID`, `Incarnation`,
  `Instance`, `Database` и `Continuity`. Последние два поля задают
  отдельные scoped PostgreSQL подключения со своими TLS-пинами.
  Схемы подписанных release, policy и outcome сохраняют прежние версии.

## Операторское восстановление

1. Остановите новые задания. В отдельном реестре вызовите
   `dispatch_continuity_core.freeze(anchor, previous, recovery)`.
   Убедитесь в подтверждении COMMIT. Завершите либо оградите прежние
   runtime-каналы и проверьте отсутствие активных запросов. Уже
   отправленный POST требует сверки с Witness.
2. Удерживайте реестр закрытым. Сверьте все scope и последние
   подтверждённые записи якоря с
   `dispatch_fence_core.anchor_journal(anchor)` на сохранившейся
   Dispatch Authority. Используйте отдельно сохранённую актуальную
   отметку `dispatch_anchor_core.checkpoint(anchor)`. Она включает
   историю, привязки, остановки и предыдущие восстановления.
   При подготовке планового бэкапа снимайте эту отметку после freeze
   и завершения прежних каналов. Запишите её вне обоих бэкапов.
3. Восстановите архив `pg_dump -Fc` через `pg_restore --exit-on-error`
   в отдельную базу. Подготовьте новую инкарнацию, отдельные TLS-пины
   и отдельный свежий LOGIN/OID для каждого действующего scope.
   В `dispatch_continuity_core.permits`
   сохраните точные `anchor_id`, `recovery_id`, `next_incarnation`,
   `next_instance`, `checkpoint_digest`, `journal_digest` и
   `fence_digest`. Digest журнала закрепляет полный упорядоченный список
   scope и их отметок, digest fencing закрепляет проверенные сведения
   об отключении прежних каналов.
4. На изолированной восстановленной базе вызовите
   `dispatch_anchor_core.prepare_restore(anchor, recovery, previous, candidate,
   instance, checkpoint, writers)`. `writers` задаёт JSON-массив с полями
   `authority_id`, `lineage_id`, `scope_id` и `login` для каждого действующего
   scope. SQL сверяет полное восстановленное состояние с внешней отметкой.
   Прежние строки сохраняются. `dispatch_anchor_core.restores` и
   `restore_writers` фиксируют применённый план и новые привязки.
   Реестр продолжает блокировать Create.
5. Независимый оператор читает фактическую запись `restores` и текущую
   инкарнацию восстановленной базы. Повторяет сверку полного журнала и
   fencing. Вызывает `dispatch_continuity_core.confirm(anchor, recovery,
   previous, candidate, instance, checkpoint, journal, fence)` с этими
   наблюдаемыми значениями. Подтверждённый COMMIT активирует новый pin.
   При неоднозначном результате сначала считайте состояние `heads` и
   точную строку `confirmations`. Запускайте только новые независимо
   авторизованные Work через закреплённый v3.

Runtime удерживает shared lock строки реестра на время транзакций якоря
и Dispatch Authority и до завершения HTTP-вызова. Freeze ждёт удерживаемые
допуски. При потере соединения остаётся неопределённость уже начатого
вызова, поэтому перед подтверждением оператор ограждает прежние каналы.
Копия логического бэкапа получает другой OID или system identifier.
Физическая копия с прежней идентичностью требует отдельного fencing
оператором до подтверждения. Защита опирается на сохранность реестра
и точной независимо удержанной отметки. Для неполной истории либо
непроверенного совместного отката сохраняется блокировка.

[Docker-сценарий восстановления](../../conformance/dispatchanchorrestore/check.py)
