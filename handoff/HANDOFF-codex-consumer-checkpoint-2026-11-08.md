# Persistent current consumer checkpoint — 08.11.2026

Один Codex, implementation и саморевью. Общий/независимый аудит отложен по
указанию владельца. База `00311300`, реализация `0c5fdf44`.

**IMPLEMENTED / TESTED:** public-only consumer принимает опубликованные signed
deny snapshots в persistent checkpoint. Принятый отзыв сохраняется между
процессами; старый config или active replay не снимает его, а истечение срока
deny не разрешает fallback. Новый current verifier использует process clock и
полную прежнюю криптографическую проверку outcome/Witness/independent expected
context. Valid absence остаётся exit 3 / CISuccess=false.

[Контракт и запуск](../conformance/outcomecurrent/README.md),
[ADR](ADR-2026-11-08-CONSUMER-CHECKPOINT.md),
[evidence](CONSUMER-CHECKPOINT-codex-2026-11-08-evidence/README.md).

## Срез и полномочия

Новые `aprime-trust-state-adopt` и `aprime-outcome-verify-current` получают только
public config/roots/baselines/bundles, отдельный writable checkpoint и binary
mount. Нет DB/KMS/Kube, private key reader или network fetch. Purpose выбирается
явно; unsigned publisher State/Anchor/Source не выбирают root/key/status. Actual
root подпись stored envelopes проверяется при каждом use, не cached valid flag.

Два stream находятся в одном owner-provisioned checkpoint: IDs, enrollment ID,
монотонная sequence, CheckedAt и exact envelopes. Initial active baselines
закреплены вне candidate; runtime принимает только deny. Signed epoch/revision
не уменьшаются; равная revision требует тот же envelope, revoked не ослабляется
до suspected. Time window signed state сохраняется побайтно. Companion freshness
и validity outcome не блокируют сохранение отдельного deny; malformed/invalid
stored checkpoint не исправляется автоматически.

Linux adapter требует 0700 directory/0600 regular head+lock/current UID без leaf
symlink/hard link. `flock` удерживается через crypto и durable update;
file fsync → rename → directory fsync предшествуют результату. Missing state не
инициализируется. Отказ/неопределённость выдаёт нулевой результат; уже записанный
deny не откатывается. Административный adoption exit 0 не является CI success.
Trusted clock читается после ожидания lock и перепроверяется после persistence;
clock rollback относительно CheckedAt и expiry в ходе I/O дают отказ.

External Floor закрепляет checkpoint/enrollment IDs, минимальную sequence и
exact canonical head digest на этой sequence. Returned receipt содержит новый
floor; оператор должен независимо сохранить его вне rollback domain каталога.
Restore ниже сохранённого floor или equal-sequence fork отказывает. Local
sequence меняется при каждом confirmed assessment и не равна signed revision.
Старый floor остаётся нижней границей, не очищая текущий deny.

**Предел restore guarantee:** при восстановлении одновременно каталога и его
внешнего floor локальная программа не обнаружит rollback. Это явно показано
positive boundary control на ещё свежем active baseline. Restore неизвестной
версии выше старого retained floor также не ограждается. Нужен независимый
monotonic backend/retention protocol; он не имитируется соседним файлом.

## Саморевью

Воспроизведён semantic RED: store реально сохранял новый head, но fault wrapper
возвращал предыдущий корректно подписанный head без error. Приложение принимало
такой stale receipt в обоих путях (`adopt`, `verify`). Добавлена сверка exact
canonical digest подготовленного next head с confirmed reply. Тот же тест стал
GREEN; сохранённый deny не откатывается. Before-source, RED/GREEN logs и отдельный
qualified guard-removal control сохранены. Это reply model после реального
filesystem persistence, не заявленный injected disk failure.

Первый live профиль прошёл 10 checks до этого усиления и сохранён отдельно как
prequalified. Повторный профиль exact implementation inputs также прошёл
**10/10 checks, cleanup=true**, inputs **266/266** совпали с `0c5fdf44`.
Historical SQL 001–022, payloads, зависимости и прежние evidence не менялись.

## Наблюдавшиеся проверки

Go 1.27.3 Debian Docker: build/vet/test -race/gofmt exit 0, **43 packages PASS /
2053 test pass events**, включая **44 новых current-consumer events**. Один прежний
Groovy runtime test SKIP; packages without tests не считаются PASS.

**10/10 Go semantic controls**: confirmation exact head, external sequence/digest,
epoch, status weakening, revision fork, scope, exclusive age, actual root signature
и fallback к baseline. Все дали named assertions; baseline/restored GREEN,
build/setup failures не считались detection. Отдельный compiled CLI mutant
убрал exit 3: полный proof прошёл с CISuccess=false, процесс дал 0, named oracle
`current-absence-promoted-to-CI-success` обнаружил нарушение.

Producer получил один actual authorized Create 201, Witness GET 404 и один
production OpenBao KMS outcome, затем реальные outcome revoke / Witness suspect
events и два actual root-file publisher результата. Operator source calls —
fixture-owned psql LOGINs; внешняя identity issuance не квалифицирована. Consumer
процессы работали `--network none` с public-only inputs. Их actual AsOf проверен
между host before/after timestamps. Replicas=0, workload Pods отсутствовали;
image execution/rollout не квалифицированы.

Проверены actual OS flock и два consumer процесса: первый verifier удерживал
lock, callback второго adopter вошёл только после durable verification result.
После adoption новый процесс отказывал. Отдельный fixture был реально SIGKILL
(exit 137) после confirmed file+directory fsync до receipt; deny сохранился.
Это crash после persistence, не crash/power loss в середине rename/fsync.

Retained external floor отверг actual directory rollback/equal-sequence active
fork. Strict current config отказывает AsOf/credential fields при действительном
active control. После shutdown PG/kind/KMS и реального истечения 30 секунд
unknown expired deny отказал, known deny replay сохранил exact signed bytes,
а current verification осталась запрещённой.

Итого **34 ordinary consumer processes**: current verification — 4 exit 3,
16 expected exit 1; adoption — 10 administrative exit 0, 3 expected exit 1;
compiled CLI mutant — один deliberately bad exit 0, обнаруженный oracle.
Три paused fixtures отдельно: exit 3, exit 0, SIGKILL 137. Provider audit
подтвердил один completed production KMS Sign, без adversarial KMS resigns.

## Открытые границы и следующий срез

Root holder, initial provisioning, protected filesystem/owner, independent floor
retention и process clock остаются trust assumptions. Runtime active refresh,
new-key/root enrollment/restoration, сетевой distribution/worker, independent
monotonic floor backend, crash во время I/O и injected disk failure не реализованы
или не квалифицированы. Принятый отзыв локально sticky; unseen newer revocation
не становится известным без adoption. Historical AsOf verifier сохраняет прежний
отдельный контракт, current command его не подменяет.

Следующий безопасный срез — внешний monotonic floor retention/delivery с отдельным
restore/authentication протоколом, затем сеть publication/ingest/retrieval и
независимая проверка Archivista/Chainloop. General gate, govulncheck и
независимый/общий аудит в этой работе не запускались.
