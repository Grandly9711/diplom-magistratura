# Independent floor authority — 08.11.2026

Один Codex, реализация и саморевью. Общий/независимый аудит отложен владельцем.
База `84b2bf5d`, реализация `c5cf26e0`.

**IMPLEMENTED / TESTED:** online consumer использует независимую PostgreSQL
floor authority. Восстановление cache вместе со старым config не возвращает
более раннее доверие: каждый вызов требует exact equality с freshly read head
отдельной authority. Принятые signed deny сохраняются вне rollback domain
consumer. При недоступной authority fallback отсутствует.

[Контракт и запуск](../conformance/checkpointfloor/README.md),
[ADR](ADR-2026-11-08-INDEPENDENT-FLOOR.md),
[evidence](INDEPENDENT-FLOOR-codex-2026-11-08-evidence/README.md).

## Реализация и полномочия

Новый `aprime-checkpoint-fenced verify|adopt|recover` получает прежние public
roots/baselines/bundles и writable checkpoint, а также отдельный scoped mTLS
client key floor authority. Это online профиль с сетевым доступом к явному
IP/port/database/LOGIN; producer operation-store, KMS, Kubernetes и signing-root
credentials ему не передаются. Прежние public-only команды сохраняют свой
контракт. Нет DSN, PG environment/service/passfile, DNS failover или plaintext.

Standalone `sql/checkpointfloor/001_independent_floor.sql` устанавливается на
отдельном writable primary. Service/incarnation, checkpoint/enrollment и actual
LOGIN/OID заранее закрепляет оператор; runtime не может enroll/reset/delete.
Writer и recovery имеют разные LOGIN/OID/capability и API grants. Новая роль с
тем же LOGIN/certificate/group не наследует прежнюю регистрацию.

Application `checkpointfence` владеет портами и не содержит I/O/driver/TLS.
Адаптер `floorstore` использует primary READ COMMITTED, строгие bounded bytes и
подтверждённый COMMIT. Authority хранит exact public head + SHA-256, append-only
history и current pointer. CAS сверяет предыдущие sequence **и digest**. SQL
дополнительно запрещает stream/epoch/revision/time rollback, equal-revision fork,
ослабление deny и active refresh. Структурная SQL проверка не заменяет actual
root signatures: Go проверяет их при каждом use и recovery. Украденный writer
может отравить availability неверными signed bytes, но не создать crypto trust
или очистить retained deny старым действительным active envelope.

Под local flock: свежий remote read → exact local/remote equality → прежняя
полная core validation → remote CAS COMMIT → local file fsync/rename/directory
fsync → fresh remote reconfirmation → post-I/O core clock checks → результат.
Старый config Floor остаётся минимумом; он не подменяет текущий remote head.
Checkpoint sequence и signed revision/epoch различаются.

Remote COMMIT предшествует локальной записи. При потере ответа, crash или local
write failure authority может оказаться впереди; вызов не выдаёт результат.
Явный `recover` с отдельно зарегистрированным read-only capability читает remote
public head, проверяет actual root signatures/identity/clock, устанавливает его
только вперёд в существующий cache и повторно сверяет authority. Нет implicit
initialization missing state. Equal-sequence fork, local-ahead, foreign enrollment
и invalid root signature отказывают. Recovery даёт административный receipt,
не freshness/outcome/CI разрешение.

`verify` с действительной absence по-прежнему exit **3** / CISuccess=false.
`adopt`/`recover` exit 0 относятся только к административному сохранению. Любая
неопределённость/error даёт exit 1 с пустым stdout. Финальный remote read задаёт
point-in-time fence; другой consumer может продвинуть head после этого read.

## Саморевью и наблюдавшиеся проверки

Go 1.27.3 Debian Docker: build/vet/test -race/gofmt exit 0, **43 packages PASS /
2075 test pass events**, включая **22 новых floor events**. Один прежний Groovy
runtime test SKIP; packages without tests не считаются PASS.

**6/6 Go semantic controls** дали named RED при снятии service pin, incarnation
pin, exact local/remote equality, confirmed CAS reply, final equality и actual
recovery root verification. Baseline и restored GREEN; build/setup failure не
считались detection. Fork специально проверен выше старого static floor, чтобы
старый локальный minimum не скрывал отсутствие новой защиты. Отдельно смоделирован
конкурентный remote advance до post-persistence read.

Два owned live прогона прошли **15/15 checks, cleanup=true**. Первый сохранён как
prequalified; окончательный квалифицирован по **276/276** reported source inputs
из `c5cf26e0`. Evidence хранит команды, exit codes, версии и snapshots исходников.
Никакой исторический пакет или operationstore SQL 001–022 не изменён.

Живой producer использует PostgreSQL 18.6, kind/Kubernetes 1.37 и OpenBao 2.7.2
UBI: один authorized Create 201, Witness GET 404, один production KMS Sign, actual
SecurityOperator outcome revoke/Witness suspect и прежние root-file publishers.
Authority — другой PG instance/data volume, CA, сеть и label. Active positive
control изолирует отказы по CA/name/SPKI/unenrolled credential от known deny.
Нет workload Pods, replicas=0: image execution/rollout не квалифицированы.

Проверены rollback cache выше старого minimum; rollback cache **и** старого config
после принятого deny; read-only recovery и отказ cross-role API. Реальный fixture
получил SIGKILL 137 после confirmed remote COMMIT до local write: remote deny
сохранился, normal use отказал, recovery закрыл разрыв. TLS proxy терял реальные
ответы COMMIT на initial read, CAS и final reconfirmation. Во всех трёх случаях
нет результата, фактические remote/local sequence соответствуют стадии отказа.

Late history INSERT failure откатил и history, и pointer до local write; после
снятия fault повтор прошёл. В actual installed SQL удаление previous-digest CAS
дало named `independent-floor-stale-digest-CAS-accepted`; принятый mutant write
был ROLLBACK, исходная функция восстановлена, тот же запрос снова отвергнут.
Проверены non-RC/direct reset/unenrolled scope, LOGIN recreation с новым OID,
outage без fallback и restart той же отдельной storage. Producer закрыт до
финальных recovery/deny checks, authority оставалась доступной.

**41 обычный floor consumer процесс:** verify writer — 6 exit 3 / 15 exit 1,
verify recovery — 1 exit 1; adopt writer — 6 administrative exit 0 / 6 exit 1;
recover recovery — 6 administrative exit 0, recover writer — 1 exit 1. Paused
SIGKILL fixture учитывается отдельно. Шесть label sets, шесть owned networks и
два временных stand directory после обоих прогонов отсутствовали. Все десять
сохранённых PEM разобраны OpenSSL как PUBLIC KEY; live private keys не сохранены.

## Открытые границы и следующий срез

Authority primary/storage/operator/identity должны быть независимы от consumer
rollback и остаются доверенными. Rollback/cloning самой authority этим протоколом
не обнаруживается. Нужен отдельно закреплённый incarnation/recovery протокол для
её backup restore; восстановление всей системы не заявляется защищённым.

Initial provisioning, roots, filesystem/owner/path ancestors и process clock —
trust assumptions. No multi-host HA, root/key rotation, active restoration,
recurring publication/retrieval worker или global unseen revocation guarantee.
Go authority timing — явно model; local failure test реально убирает directory
write permission после modeled remote COMMIT. Это не injected disk/power-loss
или crash в середине rename/fsync.

Следующий безопасный срез — authority backup/restore incarnation fencing либо
доставка опубликованных snapshots в online consumer с отдельно заданным
refresh/availability контрактом. General gate, govulncheck и общий/независимый
аудит в этой работе не запускались.
