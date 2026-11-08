# Quiescent floor-authority recovery — 08.11.2026

Один Codex, реализация и саморевью. Общий/независимый аудит отложен владельцем.
База `17fcc948`, реализация `411f1026`.

**IMPLEMENTED / TESTED:** управляемое восстановление floor authority из более
старого backup с independently retained exact public heads/floors, полным fixed
roster, новой incarnation и новыми transport/runtime identities. Старый backup
не выбирает latest state. Cutover всего набора checkpoint атомарен, а прежние
runtime scope/LOGIN не принимаются после переключения current pointer.

[Контракт и запуск](../conformance/floorrecovery/README.md),
[ADR](ADR-2026-11-08-FLOOR-REINCARNATION.md),
[evidence](FLOOR-REINCARNATION-codex-2026-11-08-evidence/README.md).

## Реализация и полномочия

`aprime-floor-recovery export` читает public head через отдельный read-only floor
LOGIN, проверяет настоящие root signatures и повторяет exact remote read. Cache
не открывается. Оператор сохраняет complete fixed roster и exact latest floors
независимо от backup/cache; экспорт сам не является signed latest attestation.
При построении плана старый minimum не разрешает candidate выбрать произвольный
более высокий head: требуется равенство independently retained exact latest floor.

`prepare` принимает trusted restore config и строгий transport
`{"Version":"aprime-floor-retained/v1","Records":[...]}`. Он сверяет точные внешние
floors, полный уникальный набор, service/previous incarnation, actual roots,
identity и clock. Возвращает детерминированный Plan с exact public head bytes и
PlanDigest. Нет network/cache/client private-key доступа и CI clearance.

SQL `002_incarnation_cutover.sql` дополняет standalone floor SQL 001, который не
изменён. Новая `service_heads` фиксирует текущую incarnation. Все прежние runtime
read/CAS/cache-recovery gateways берут shared row lock до COMMIT; cutover берёт
exclusive lock прежде child-head locks. После переключения old scope отказывает.
Это граница DB transaction, не запрет доставки уже принятого point-in-time output.

`install` использует отдельный actual LOGIN/OID/service-scoped restore capability.
Сам credential не разрешает выбирать seed: owner заранее вносит exact prepared
PlanDigest/previous/next incarnation в immutable restore_permits. Runtime writer,
cache-recovery и restore identities не могут mint/reset permit или direct-write
таблицы. Новая SQL функция проверяет permit, current-incarnation CAS, complete
fixed roster, nonreused incarnation, forward sequence/time/state, equal-sequence
exact bytes и свежие writer/recovery LOGIN names/OIDs без прежнего service
registration/cross-capability. Затем одним COMMIT создаёт new-scope heads/grants,
immutable cutover receipt и current pointer. Прежняя history сохраняется.

Actual roots проверяются до SQL и перед explicit confirmation; SQL metadata не
заменяет crypto. Known expired deny переносится в тех же signed bytes, без
renewal/active restoration. Restore output exit 0 — административный результат,
не outcome freshness/CI success. Normal verifier сохраняет valid absence exit 3 /
CISuccess=false. Error/uncertainty даёт exit 1 с пустым stdout.

Lost install COMMIT не повторяется автоматически и не даёт receipt. Повторный
install после состоявшегося cutover отказывает. Отдельный `confirm` заново готовит
тот же exact plan из внешних inputs и возвращает только matching immutable
cutover при всё ещё current incarnation, после подтверждённого read COMMIT.

## Саморевью и проверенные отказы

Go 1.27.3 Debian Docker: build/vet/test -race/gofmt exit 0, **43 packages PASS /
2098 test pass events**, включая **23 reincarnation events**. Один прежний Groovy
runtime test SKIP; packages without tests не считаются PASS. Новые импорты
остаются в принятой architecture policy; dependencies не менялись.

**6/6 semantic Go controls** сняли service binding, source incarnation binding,
fresh incarnation, exact receipt, post-install cancellation и actual root crypto.
Все дали named RED, baseline/restored GREEN; build/setup errors не считались
за detection. Тесты используют actual signatures и file persistence; installer
response timing/loss/clock/cancellation — явно модели.

Live qualification выявила и исправила transport integration regression:
общий strict decoder принимает root struct, прежний новый Run ошибочно передавал
root slice. Decoder не ослаблялся: введён versioned Retained object. Настоящий
bootstrap-тест с public files/root keys воспроизвёл named RED на before-source
overlay и GREEN после исправления; он также отвергает array, foreign version,
duplicate key и null. Независимо исправлено имя helper в test harness, совпавшее
с унаследованным config dictionary. Оба неудачных live запуска сохранены с
cleanup=true. Два дополнительных setup failures (Docker overlay mount placement
и default psql database) тоже сохранены отдельно и не считаются semantic RED.
Саморевью также привело comparator плана к полному strings.Compare contract;
уникальность enrollment проверяется до сортировки.

Первый полный профиль прошёл **15/15**, затем final qualified профиль на
`411f1026` прошёл **15/15, cleanup=true**, **284/284** reported source inputs
совпали с Git bytes. Prequalified source до последней правки comparator сохранён
отдельно; его hash не выдаётся за final source. Historical packets,
operationstore SQL 001–022 и floor SQL 001 не изменены.

## Наблюдавшийся живой путь

Owned PostgreSQL 18.6, kind/Kubernetes 1.37 и OpenBao 2.7.2 UBI производят один
actual authorized Create 201, Witness GET 404 и production KMS Sign. Actual
SecurityOperator LOGIN fixtures вызывают outcome revoke / Witness suspect,
прежние purpose-root publishers подписывают snapshots. External operator identity
issuance вне fixture не квалифицирована. Replicas=0, workload Pods отсутствуют;
image execution/rollout не квалифицированы.

Actual `pg_dump -Fc` сохраняет более старые active heads пяти enrollment. После
принятых deny read-only tool экспортирует latest public heads. Source DB получает
ALLOW_CONNECTIONS=false, sessions завершаются; actual catalog подтверждает false/0.
Тот же dump восстановлен дважды через `pg_restore --exit-on-error`. Новая CA,
server SPKI и writer/recovery/operator client keys находятся вне backup. Новые
LOGIN/OID и exact permit provisioned owner fixture. Prepare работает network none
с public inputs, без cache/private key mount. Install/confirm — actual pinned mTLS.

Отвергнуты incomplete/stale exports, отсутствие/подмена exact permit, partial SQL
roster, old runtime LOGIN reuse, rollback/equal-sequence fork, writer cutover,
permit table access, non-RC и foreign-service restore. Actual installed SQL
removal exact permit разрешила старый active seed и дала named
`unpermitted-restore-seed-accepted`; write откатан, функция восстановлена, запрос
снова отвергнут. Removal current-incarnation filter дала named
`retired-floor-incarnation-accepted`, восстановленная функция снова отказала.

Late cutover trigger failure оставила все heads/history/principals/current
pointer/cutover receipt без изменений. `pg_stat_activity` и `pg_blocking_pids`
зафиксировали install, ожидающий старую shared-incarnation transaction; лишь её
COMMIT разрешил cutover. Это actual SQL lock, не timing wrapper.

Новый consumer с откатанным cache отказал до read-only forward recovery, затем
сохранил deny; known deny replay прошёл actual new-incarnation CAS. Старые
transport/scope и cross-role API отказывают. Новые runtime и restore operator
LOGIN, пересозданные с тем же name/certificate/group, не наследовали OID enrollment.

TLS proxy потерял реальный cutover COMMIT reply: клиент дал exit 1 без receipt,
сервер уже сохранил пять heads, grants, pointer и cutover. Повторный install не
сбросил их. Explicit exact confirm вернул matching current receipt без изменений.
Отдельные network-none PG smoke проверки SQL установки/helper и полного
cutover+confirm на сохранённых public signed heads прошли; они не считаются mTLS
или Kubernetes доказательством.

В qualified profile **19 recovery tool процессов**: export — 5 administrative
exit 0; prepare — 2 exit 0 / 2 exit 1; install — 1 exit 0 под actual lock barrier /
4 exit 1; confirm — 3 exit 0 / 2 exit 1. Дополнительно **17 fenced consumer
процессов**: baseline verify writer — 3 exit 3, остальные verify writer — 5 exit 1;
adopt writer — 4 administrative exit 0 / 1 exit 1; recover recovery — 2 exit 0,
recover writer — 1 exit 1, verify recovery — 1 exit 1. Каждый error stdout пуст.

## Открытые границы и следующий срез

Внешние exact latest floors/complete fixed roster, owner permit, новая incarnation
и transport pins, operator/key custody, process clock/filesystem остаются trust
assumptions. Backup не позволяет вывести потерянные новые отзывы. Совместный
rollback этих внешних опор и БД может воспроизвести старый мир; автоматическое
распознавание whole-world rollback не реализовано и не заявляется.

Old primary, network и sessions должен оградить оператор; old clone с прежними
private transport keys/config вне данной гарантии. Проверен logical dump/restore
на owned primary, не physical/PITR restore, dual-primary/HA failover или потеря
storage/power во время COMMIT. Изменение enrollment set, новые signing roots/keys,
active refresh/restoration и global unseen revocation также отдельные протоколы.

Следующий безопасный срез — доставка опубликованных signed snapshots в online
consumer с exact endpoint/TLS, polling/refresh и fail-closed availability
контрактом. General gate, govulncheck и общий/независимый аудит не запускались.
