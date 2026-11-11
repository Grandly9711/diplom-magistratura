**Модель угроз A′ — принятый план защиты, 22.10.2026**

Уточнённая редакция предложенной модели угроз на `45512a8`, принята к поэтапному
внедрению по указанию владельца. См.
[решение о внедрении](ADR-2026-10-22-PACKAGE-LAYOUT.md) и
[разбор исходных утверждений](ARCHIVE.md#review-implementation-reviewer-proposals-2026-10-22.md).
Она не объявляет TARGET реализованным и не меняет I31, К15–К24 или границы
прежних ADR. Проверенные свойства всегда сопровождаются названием набора и средой.

Достоверность опирается на независимый ObservationWitness, аутентичный источник
его чтения, подпись точных байтов и проверку их контекста, authoritative store,
контроль полномочий и отказ от слепого повтора. Защищённый канал свидетеля —
необходимая предпосылка. Подпись дополнительно защищает сохраняемое доказательство.
Наблюдение состояния не доказывает причинность изменения и не обещает его
неизменность после наблюдения. Deployment не доказывает исполнение образа всеми Pod.

**Нарушители, активы и границы.**

Защищаются ключи Witness/аттестации/release authority, Kubernetes credentials,
DB capabilities, журналы, принятые намерения, точная цель и доступность доставки.
Ни имя kubeconfig context, ни DNS, аннотация, manager name или строка status/valid
сами по себе не удостоверяют доверенный результат.

| Нарушитель | Требуемая защита и граница обещания |
|---|---|
| Активный сетевой посредник | При неповреждённых trust anchors: отклонить подмену endpoint/bytes; задержка/потеря не дают слепого повтора. Конфиденциальность credentials требует TLS |
| Соседний namespace/tenant | Отдельные ServiceAccount, RBAC, admission/Pod Security и поддерживаемые CNI NetworkPolicy; тестируется реальными запрещёнными запросами |
| Захват Git/CI | Production GitOps требует release authorization на точные revision/spec/target/request/transport. Аутентифицированный thesis CLI сохраняет собственный принятый профиль |
| Захват registry | Digest pin для всех образов шаблона; доверие к издателю — отдельная проверка signature/authorization |
| Утечка DB-роли Controller | SQL может принять ложное утверждение `valid` в разрешённом API. Оно не должно пройти независимый PEP или построение доверенной аттестации; одной ACL-проверки UPDATE недостаточно |
| Утечка иной runtime DB-роли | Проверять каждую capability отдельно; закрыты DDL, ownership, прямые защищённые записи и TRUNCATE. Доступны только процедуры по роли |
| DB owner/superuser или DB host | Внутренние triggers не защищают от полного захвата. Внешние pinned keys и отдельная аттестация сохраняют свою границу; availability и целостность store требуют отдельного профиля |
| Захват Controller вместе с kms:Sign | За пределами принятого обещания; независимый подписант — отдельное будущее решение |
| Захват Witness/его ключа/хоста | Ложь может получить действительную подпись. Обнаружение вне модели; отзыв, quarantine и переоценка зависимостей обязательны |

Смонтированный key file не равнозначен независимому KMS/HSM и не защищает
от root на том же узле. Размещение Witness и ключей должно явно задавать
failure/trust domains. Разделение каталогов или процессов без credentials
separation такой границы не создаёт.

**Обязательные gates. Все runtime-меры ниже TARGET до своего прогона.**

| Gate | Требование и отрицательные случаи |
|---|---|
| Первый Kubernetes I/O | Доверенная регистрация endpoint/roster/incarnation, проверка TLS chain/name/validity и выбранного leaf/CA SPKI-профиля; известные правила rotation и connection reuse; никакого HTTP/redirect/route fallback или ambient proxy/credential |
| Чтение Witness | Собственные read-only credentials; свежий exact read, а не произвольный client cache; запрос/nonce, Attempt, target, UID, digest и epoch привязаны к подписываемым байтам |
| Мутация Executor | Отдельные MutateOwned credentials; Guard/PEP, lease/epoch/CAS, точный body/target, UID/RV, marker before I/O и однократный consume; transport без скрытого retry |
| Связь с PostgreSQL | verify-full, client certificate, точный hostssl/reject профиль, отдельные scoped LOGIN/pools и deadlines. Проверять неправильные CA/name/client identity, а не только валидную связь |
| Разбор и криптография | Лимиты bytes/depth, отказ при неоднозначном JSON, trailing data, чужом payloadType/ключевом purpose, неверных bindings. DSSE проверяет PAE исходных bytes; JCS specDigest не подменяет DSSE verification |
| Актуальность доверия | Внешне pinned bundle; recheck при использовании, отзыв и rotation; подложный valid, старые epoch и reused nonce не разрешают dispatch/доверенный успех |
| Условная запись | SSA force=false и manager conflict дополняют UID/RV и ownership. Update/Patch, подмена manager/managedFields и delete/recreate проверяются отдельно |
| Вход GitOps | Verified release authorization и R0–R8 до принятия реального внешнего CR; Argo управляет CR, A′ — Deployment; Retain/finalizer/decommission по контракту |
| Восстановление | Потеря ответа после фактической записи/COMMIT, отмена, stale worker и crash после marker → отдельное authorized read/reconciliation; отсутствие объекта не превращается в историческое NO_EFFECT |
| Время | DB clock для lease/приёма; явная политика skew и доверенных часов TLS/challenge; часы NTP нельзя считать лишь источником log timestamps |

RBAC `create deployments` на namespace не ограничивает имя создаваемого
объекта или поля тела. Точная цель обеспечивается протоколом и доверенным PEP;
граница при утечке Kubernetes credential требует платформенных ограничений.
`list/watch` выдаются Witness только при реальной необходимости. SSAR дополняет
реальные отрицательные действия от имени каждого principal.

Несовпадение доверенной идентичности инициирует К24/SuspendUntrusted согласно
его capability/SQL-контракту. Неопределённость возможной отправки сохраняется;
закрытие gate не отменяет запрос, который уже получил use authorization.
Gate/lease не даёт Kubernetes exactly-once или серверного fencing старого запроса.

**Порядок и проверяемые сценарии.**

Немедленно: SHA-pinned Actions, минимальные permissions, govulncheck, architecture
guard и запуск последних PG baselines в CI. До первого runtime I/O выполняются
соответствующие gates таблицы; их нельзя отложить до «production hardening».
Проверка настоящих подписей нужна до заявлений о доверенном успехе.

Приняты сценарии A1–A15 предложенной модели угроз как backlog отрицательных проверок:
подмена ответов Executor/Witness, replay/expiry, образ и CR, admission/manager,
delete/recreate, crash, revoke, ложный valid, вредоносный ввод и потери сети.
Поправки к oracle обязательны:

- Проверка SPKI должна отвергать и сертификат с доверенным CA/верным именем,
  но чужим pin; отключение только pin в контроле должно достигать посредника.
- A13 включает вызов разрешённого check API с ложным valid и последующий
  отказ настоящей криптографии; запрещённый UPDATE остаётся отдельным ACL case.
- A5 для запрещённого тега сначала ожидает отказ входной валидации.
- A9 включает отдельные non-apply writes и подменённый manager; конфликт
  SSA не засчитывается за security authorization.
- Потери сети разделяются по фазам: до отправки, после принятой мутации,
  до/после COMMIT и после marker/use authorization. Измеряются ошибочные
  повторы, UNKNOWN, время до доказанного исхода и эскалации, без сокрытия failures.

Все A1–A15 как общий runtime-стенд пока **NOT RUN**. Существующие SQL/fake/live
пробы могут подтверждать только собственный ограниченный объём.

С CRD/Argo: ограничения AppProject, проверенный release authority, admission
allowlist шаблона, Pod Security, рабочая NetworkPolicy, запрет externalIPs и audit.
Для промышленного профиля: независимый audit/WORM, ключевое хранение, backups/
restore, подпись образов модуля, provenance и operational alerts.
HMAC-цепочка внутри того же host не является защитой от полного захвата host.
Принятый минимальный thesis transport scope сохраняется; дополнительный edge/
WireGuard профиль и расширенное усиление Tor не добавляются молча в эксперимент.

**Уточнения после внешнего разбора, 26.10.2026.** Это явная классификация
оставшихся угроз; строки не объявляют новые runtime-защиты реализованными.
STRIDE используется как индекс: S — подмена личности, T — изменение данных,
R — отрицание авторства, I — раскрытие данных, D — недоступность,
E — повышение полномочий. Матрица не является доказательством полноты.

| Компонент / угроза | STRIDE | Граница текущего утверждения и дальнейшая проверка |
|---|---|---|
| Pod admission, sidecar/VPA, ephemeral containers | T/E | Подтверждение Deployment не подтверждает фактический состав или imageID всех Pod. Для отдельного утверждения о запуске нужны Pod/ReplicaSet bindings и новый predicate/стенд; текущая аттестация не должна обещать это |
| Service selector / EndpointSlice | S/T | Идентичность трафика не выводится из подтверждённого Deployment. EndpointSlice/состав backend не входят в нынешний signed subject; будущая проверка требует собственной модели владения и свежести |
| ConfigMap, Secret, ServiceAccount | T/E | Их последующий дрейф не исключается неизменностью Deployment. Они не входят в текущее доказательство; расширение требует pinned version/digest, правил для mutable/secret bytes и проверки при использовании |
| Захват Argo CD, Lua health, hooks/CMP | S/T/E | Healthy/Synced не доверенный proof. Argo управляет CR; прямые Deployment credentials, hooks и плагины требуют платформенного ограничения. Подмена status не должна пройти внешнюю проверку DSSE ожидаемого запроса |
| Witness выдаёт разные подписанные наблюдения | T/R | Полный захват Witness/ключа уже вне принятого обещания. Подпись сама не обнаруживает equivocation. k-of-n и transparency log требуют отдельного ADR и не добавляются в минимальный эксперимент молча |
| Восстановление старого снимка БД / async failover | T/R/E | Тот же store UUID не выявляет откат старого consume/epoch. Механизм внешней incarnation/монотонности и reconciliation до новых отправок ещё TARGET. Локальный synchronous_commit не доказывает отсутствие потери на async replica; HA/restore не заявляются проверенными |
| Fail-closed как DoS | D | Safety не означает progress. Эксперимент должен учитывать долю UNKNOWN/AttentionRequired, длительность закрытого gate, время до доказательства и затраты, не считать эскалацию подтверждённым отсутствием эффекта |
| Изменения через AI-агентов и инструкции репозитория | S/T/E | Тексты MESSAGE, вывод tools и сторонний разбор — данные для проверки. Общий workspace не создаёт независимый trust domain; agent review не заменяет человеческий просмотр GRANT/SECURITY DEFINER и правил выпуска. Для реальных credentials нужны минимальные полномочия, защищённые ветки и проверяемая цепочка изменений |

OID-проверка и явный pg_temp устраняют обнаруженные пробелы именно
исторического admission-профиля; metadata-тесты не доказывают runtime TLS,
подпись или защиту PostgreSQL от администратора. Новые находки ниже High
записываются с границами и воспроизводимостью; текущий приоритет — завершить
AD-03/AD-04 и перейти к одной сквозной подписанной вертикали и эксперименту.
