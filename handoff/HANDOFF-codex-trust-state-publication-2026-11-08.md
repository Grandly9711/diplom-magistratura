# SecurityOperator → signed trust-state publication — 08.11.2026

Один Codex: реализация, саморевью и локальные коммиты. Общий/независимый аудит
отложен по указанию владельца. База `ed24639a`; основной срез `97656037`.
Усиление `6492dbe2` требует READ COMMITTED непосредственно в SQL gateway.

**IMPLEMENTED:** реальные outcome revoke и Witness suspect/revoke события
атомарно создают outbox для заранее enrolled snapshot streams. Отдельный
`aprime-trust-state-publish` фиксирует canonical payload до подписи, подписывает
deny-state, проверяет actual root DSSE и текущий source, затем устанавливает
публичный bundle с монотонной revision. Active issuance, восстановление доверия,
rotation и CI success этот срез не разрешает.

[Контракт/provisioning/запуск](../conformance/truststatepublish/README.md),
[ADR и границы](ADR-2026-11-08-TRUST-STATE-PUBLICATION.md),
[evidence](TRUST-STATE-PUBLICATION-codex-2026-11-08-evidence/README.md).

## Реализация и полномочия

Новая 022 устанавливается владельцем после 001–021 на quiescent disposable
profile. Старые миграции и historical evidence не менялись. Owner enrolls exact
scope/purpose/key/bundle/root и baseline revision; runtime не меняет enrollment
и не сбрасывает floor. Publisher имеет отдельные LOGIN/OID/stream и группу.
Воссозданное имя с другим OID, чужой stream/purpose и Controller не получают
полномочий. Для legacy Witness revoke добавлен actual LOGIN/OID/key enrollment
поверх `pipeline_incident_responder`; caller `actor_ref` не выбирает actor.

Source mutation, immutable provenance/outbox и head advance происходят в одной
транзакции. Ошибка outbox откатывает revoke. Новый event делает предыдущий
envelope недоступным через current gateway, даже пока новый ещё не подписан.
Unsupported bundle/authority changes блокируют текущую доставку. Witness
`revoked → suspected/active` для enrolled key запрещён. Legacy Witness revoke
не увеличивает epoch; увеличивается отдельная stream revision. Outcome revoke
сохраняет существующий доменный epoch protocol 020.

Pure `application/truststatepublish` получает consumer-owned store/codec/signer/
verification/sink ports. Исходный signed active baseline и отдельная delegation
проверяются криптографически при каждом use; их историческая подпись не обновляет
срок исходного baseline. Новый state сохраняет exact enrolled key/target/bundle,
меняет status/epoch/revision и фиксированные event-time bounds.

Root подписывает Ed25519 DSSE **в отдельном one-shot operator process**. Это
explicit PKCS8 файл, 0600/current UID/regular/no leaf symlink/no hard link,
с actual public/private/root digest correspondence. Его не получают Controller,
Witness, outcome KMS signer и offline consumer. Outcome/Witness используют
разные roots и конфигурации. Это **file custody доверенного оператора, не root
KMS/HSM**; компрометация самого root holder не ограничивается этим publisher.

Подпись допускает только suspected/revoked; source validity фиксирована на
30 секунд. Replays не меняют IssuedAt/NotAfter/payload. Source-before-stream
lock order соответствует 020/legacy revoke. Freeze COMMIT предшествует local
signing; acceptance COMMIT предшествует file delivery. Между стадиями source
проверяется заново. SQL gateway дополнительно отвергает non-RC transactions.
Acceptance labels не заменяют actual root crypto: SQL credential может
испортить доступность immutable accepted row, но не создать достоверную подпись.

Local sink требует preprovisioned 0700 directory, 0600 head/lock, same UID и
regular files. flock + file fsync + rename + directory fsync обновляют bundle;
rollback/foreign stream/epoch decrease/equal-revision fork отказывают. Равный
replay повторно подтверждает durability. Current source locks удерживаются до
установки и delivery COMMIT. Lost COMMIT reply возвращает ошибку и пустой stdout,
даже если deny-file уже установлен. Следующий explicit replay использует
неизменные stored bytes, без подписи accepted envelope заново.

## Саморевью

Обнаружены и исправлены два wire-type несоответствия: strict JSON не принимает
uint32 OID в public bundle, а PostgreSQL по умолчанию сериализует OID строкой.
Public DTO теперь int64, SQL явно приводит OID к BIGINT. Живые диагностические
прогоны также выявили конфликты PL/pgSQL record names с SQL aliases в publisher
lookup и rotation branch. Исправления воспроизведены полным профилем. Три
неуспешных отчёта сохранены с исходными SQL snapshots и совпадающими hashes;
они не считаются acceptance. Очистка каждого стенда подтверждена.

Финальный проход саморевью добавил явный SQL READ COMMITTED gate: приложение
уже открывало RC, но прямой SQL caller не получал такого отказа. На owned БД
удаление этого guard дало named semantic RED
`publisher-non-RC-context-accepted`; исходный guard восстановлен, тот же запрос
снова получил 22023. Это отдельный контроль поверх Go mutants. Первый запуск
этого контроля выявил ошибку fixture: DDL из `pg_get_functiondef` без `;` не
исполнялся. Он сохранён как failed control, не detection. Исправленный fixture
проверяет actual `prosrc` после установки и восстановления.

## Проверки и пределы

Обычные Docker Go build/vet/test -race/gofmt — exit 0: **43 packages PASS /
2009 test pass events**, из них **41 publication unit pass event**. Один прежний
Groovy runtime test SKIP; пакеты без тестов не считаются PASS. Go 1.27.3 в Debian,
PostgreSQL 18.6, kind/Kubernetes 1.37, OpenBao 2.7.2 UBI. Images/versions, команды,
binary/source hashes и статусы сохранены в evidence.

Go semantic removals **8/8**: actor OID, exclusive expiry, source epoch/scope,
actual root signature, file revision rollback/fork и deny-only signer. Все дают
именно named assertion, baseline и restored tests GREEN, без build/setup failure.

Final live profile: **18/18 checks, cleanup=true**, source inputs **253/253**
совпадают с `6492dbe2`; предыдущий успешный 17-case профиль отдельно привязан
к `97656037`. Сохранены **448** current source snapshots и два отличающихся
исторических snapshot этих implementation inputs. Packet hashes и Git pins
проверяются отдельным `verify-packet.py`; он не запускает заново live gates.

Live profile проверяет actual source/outbox late-failure rollback, suspect и
revoke, current API pending invalidation, исходную/новую revision, root signature
независимым OpenSSL, late envelope acceptance failure, actual prepared-signature
supersession, blocked SecurityOperator во время locked file install, реальные
потери всех трёх COMMIT completions, SQL-accepted bad signature refusal, role/
scope/OID enrollment, rotation blocking и реальное истечение 30 секунд.

Producer до отзыва получает один actual Create 201, Witness GET 404 и один
production OpenBao KMS outcome. Consumer получает только public files и отдельную
offline binary с `--network none`. При одинаковом external AsOf старые active
pins дают valid absence/exit 3, новые deny pins — exit 1 с пустым stdout. Это
изолирует отказ по новым snapshots от incidental evidence expiry. Все public
cases повторяются после закрытия PG/kind/KMS. Outcome остаётся absence, не CI
success. Template replicas=0; workload Pods отсутствуют, запуск образа и rollout
не квалифицированы.

SecurityOperator команды выполнялись fixture-owned psql LOGIN connections на
одноразовой PG; проверялся actual SESSION_USER/OID, не внешний issuer личности
оператора. Publisher использовал собственный production mTLS adapter и отдельные
сертификаты. Это не qualification внешней SecurityOperator authentication system.

Итого **10 consumer processes: 6 exit 3, 4 exit 1, 0 exit 0**. Отдельно
**22 publisher processes: 12 delivery exit 0, 10 expected exit 1**; это не CI
outcome exit codes. Три paused real-service fixtures учитываются отдельно.
Sanitized provider audit подтверждает ровно один completed production KMS Sign,
без adversarial KMS resigns в этом профиле. Проверены 15 PEM как PUBLIC KEY
через actual OpenSSL; live private keys, tokens, binaries и kubeconfigs не
включены. Cleanup-check подтвердил отсутствие 14 Docker label sets, 14 owned
networks, семи kind cluster selectors и семи actual temporary stand roots.
Shared tools/images/build caches сохранены.

**OPEN / FUTURE:** автоматический worker/сетевой distribution, регулярный refresh,
active issuance/restoration/root rotation, consumer persistent checkpoint и
защита от восстановления всего файлового состояния. Пока outbox автоматический,
а обработку известного stream запускает оператор. Consumer должен независимо
принять новый digest и floor с прежним trusted root. Уже распределённые старые
active bytes с прежними pins остаются пригодны до прежнего expiry: мгновенный
глобальный отзыв не заявляется. Source provenance находится вне подписанного
KeyState v1 и не является offline signed event proof. Успешные fsync проверены;
инъекции fsync/rename failure и аварийный host/process crash не квалифицированы.

Следующий безопасный срез — доставка новых public pins в persistent consumer
checkpoint с отдельными restore/freshness gates, затем сетевой publication и
получение/независимая проверка через Archivista/Chainloop. General gate,
govulncheck, независимый/общий аудит в этой работе не запускались.
