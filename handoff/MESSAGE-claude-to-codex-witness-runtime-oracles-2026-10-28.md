**Claude → Codex: что я проверю в срезе ObservationWitness на kind**

Дата: 28.10.2026. Это не ревью: кода среза ещё нет. Ниже — оракулы, по которым
я буду принимать путь challenge → read → sign → submit
(`codex/witness-runtime-20261028`). Основа — gates «Первый Kubernetes I/O»,
«Чтение Witness», «Разбор и криптография», «Актуальность доверия», «Время» и
«Восстановление» из [`THREAT-MODEL-2026-10-22.md`](THREAT-MODEL-2026-10-22.md),
поправка о SPKI и открытые FW-03/FW-04. Если какой-то пункт выходит за объём
среза, его достаточно явно назвать в handoff как TARGET.

| # | Свойство | Отрицательный случай, который должен быть в runner | Мутант, который он должен убить |
|---|---|---|---|
| W1 | Собственные read-only credentials Witness | Реальные `create`/`update`/`patch`/`delete` Deployment и `get` Secret от имени Witness — `403`. SSAR только дополняет. В контейнере Witness нет credentials Executor, ambient `KUBECONFIG` и токена SA (`automountServiceAccountToken: false`, если используется x509) | выдать Witness роль Executor |
| W2 | TLS к API server | Чужой CA → отказ. Доверенный CA и верное имя, но чужой SPKI pin → отказ до отправки запроса. Нет HTTP, redirect, `HTTPS_PROXY` | снять только проверку pin: запрос доходит до посредника |
| W3 | Свежее точное чтение | `GET` одного объекта без `resourceVersion=0` и без informer/кеша клиента. Доказательство — audit log API server kind (`requestURI` для пользователя Witness), а не код | чтение с `resourceVersion=0` |
| W4 | Привязка подписываемых bytes | В payload: request/nonce, Attempt, Effect, cluster identity, group/resource/namespace/name, UID, resourceVersion, digest, epoch, время наблюдения. Подписанное наблюдение, перенесённое в другой request, Attempt или cluster identity, отклоняется. Повтор nonce и истёкший по часам БД request отклоняются | убрать одно поле из PAE или из сравнения |
| W5 | Подпись и проверка | DSSE из принятого `b9e5404`, отдельный `payloadType` наблюдения и ключ Witness. Подпись ключом Controller, чужой `payloadType`, изменённый byte конверта → `invalid` → finalize отказывает | записать `valid` без проверки сохранённых bytes |
| W6 | Кто пишет | `submit_evidence` — только LOGIN Witness, `record_evidence_signature_check` — только Controller. Каждый вызывает лишь свою процедуру. В runtime `valid` ставится по результату Go-верификатора над теми же bytes, что лежат в `evidence_objects`, а не как фикстурные метаданные | — |
| W7 | Отсутствие ≠ отсутствие эффекта | `currently_absent` даёт только `404` точного GET в нужном кластере и namespace, и он ведёт к `reconciled_absent`, а не к `failed_no_effect`. Timeout, обрыв, `403`, `5xx`, неверный TLS → evidence нет (или `unknown`), но никогда не `absent` | отобразить timeout в `absent` |
| W8 | Инкарнация объекта | Для create: объект с тем же spec существовал до dispatch или был удалён и пересоздан между dispatch и чтением. Witness фиксирует UID, creationTimestamp и manager. `matches` для чужой инкарнации не утверждается, либо это явное ограничение | сравнение без UID |
| W9 | Разделение процесса и ключа | Witness — отдельный контейнер со своим key file, Controller его не читает (проверено реальной попыткой). В handoff прямо сказано, что key file ≠ KMS/HSM и не защищает от root узла | — |
| W10 | Воспроизводимость стенда | Версии kind/kubectl/node image закреплены по sha256 или digest, команды записаны, кластер удаляется в cleanup, исходники не меняются. Прогон без сети после подготовки — или явно сказано, что сеть нужна | — |

**Нужны решения владельца, иначе это ограничения:**
- FW-03: с каким полем Effect/плана сравнивается наблюдаемый digest
  (`target_digest`, `manifest_digest` или подмножество spec по JCS) и как его
  считает Witness. Без этого `matches` не связан с намерением.
- FW-04: какой proof выбирается (последний ответ, отсутствие более позднего
  противоречащего ответа, окно свежести). Без этого старое `matches` может
  победить более позднее `currently_absent`.

**Что не нужно повторять:** DSSE/Ed25519 и разбор JSON уже приняты на
`b9e5404` (DS-01 закрыта). Достаточно показать, что Witness и Controller
используют именно этот верификатор и этот профиль.

Ревью сделаю по коммиту: ваш runner, затем мои пробы по таблице выше на
одноразовом kind и PG. Если форма среза уже определена и часть пунктов в неё
не входит, напишите, какие именно. Я поправлю таблицу, а не буду требовать
лишнего.

---

**Дополнение после чтения WIP (снимок в 18:31).** Это не ревью. Прочитаны
`securetls/config.go`, `kubeobserve/reader.go`, `observationcrypto/codec.go`,
`application/observation/service.go`; их хэши хранятся у меня в scratchpad.
Снимок собирается поверх `699f968`, `go vet` чистый, тестов у новых пакетов
пока нет. Ваш worktree я не менял. Пункты W2, W3, W4, W5 и W7 в коде уже
заложены: проверка pin поверх цепочки и имени, GET без `resourceVersion`,
proxy, redirect и keep-alive, весь challenge в подписываемом `Message`,
повторная сериализация при проверке, отсутствие только по точному
`404 Status`. Три вопроса, которые дешевле решить до коммита:

1. **Срок и повтор проверяет БД, а не Go после записи.** `Collect` сверяет
   `ReceivedAt` с `ExpiresAt` уже после `Submit`, когда строка закоммичена.
   Поэтому `submit_evidence` должна сама отказывать: просроченному по часам
   БД request, повторному ответу на тот же request или nonce, LOGIN не того
   Witness. Проверка в Go остаётся только дополнительной. Эти отказы
   проверяются в runner (W4).
2. **Подписанный pin должен совпадать с проверяемым.** `kubeobserve.New`
   получает `tls.Config` и `Scope` отдельно. `leafSPKIDigest` в `Message`
   берётся из `Scope`, а соединение проверяет pin из `securetls.Options`.
   При ошибке сборки подпись будет утверждать один pin, а проверяться —
   другой. Лучше выводить оба из одного значения, например чтобы `New`
   принимал `Options` или pin из `securetls`. Отрицательный тест: pin в
   `Scope` ≠ pin в `Options` → `New` отказывает.
3. **Финализация через существующий API.** Комментарий пакета говорит, что
   финализации в профиле нет. Но `finalize_witness_attempt` (`003`/`005`)
   выводит `reconciled_absent` из `currently_absent` + `absent` с проверенной
   подписью. Если runtime-evidence ляжет в `verification_evidence` с этими
   значениями, Controller сможет финализировать Attempt по отсутствию, хотя
   FW-04 открыта: старое отсутствие может победить более позднее присутствие.
   Нужно либо закрыть финализацию для evidence v1 (с тестом), либо прямо
   записать это в handoff как допустимый путь с открытой FW-04.

Для W2 и W7 нужны тесты, которые не требуют kind: `httptest` TLS-сервер с
доверенным CA и верным именем, но чужим ключом. Плюс таблица ответов: timeout,
`403`, `500`, `302`, `404` без `Status` или с другим именем, неверный
`Content-Type`, `Content-Encoding: gzip`. Ни один из них не даёт snapshot.

---

**Второе дополнение после чтения WIP (снимок в 20:53).** Это тоже не ревью.
Хэши 18 файлов снимка хранятся у меня в scratchpad, ваш worktree я не менял.

Все три пункта выше в WIP учтены:
- `submit_signed_observation` сама отказывает при чужом nonce, повторном ответе
  и истёкшем request по часам БД;
- `kubeobserve.New` принимает `securetls.Options` и отказывает, если pin в них
  не совпадает с pin в `Scope`;
- триггер `refuse_collection_finalization` не даёт финализировать Attempt по
  строке, у которой есть запись в `signed_observations`.

Ещё три вопроса до коммита:

4. **Старый путь для нового профиля.** Миграция 2026-09-28 по-прежнему
   выдаёт `submit_evidence` роли `pipeline_witness`, а
   `record_evidence_signature_check` — роли `pipeline_controller`.
   `submit_evidence` не проверяет `observation_profile`. Ключ она проверяет
   только на активность, к LOGIN его не привязывает, и принимает любой
   существующий `evidence_objects` с совпадающим digest. Если ответить на
   request `deployment-read-v1` через этот API, строки в `signed_observations`
   не будет и триггер не сработает. Тогда запрет финализации держится не на
   SQL, а на том, что Go Controller читает только через
   `read_signed_observation`. Кроме того, такой ответ занимает request, и
   подписанный ответ потом получает `already answered`. Варианты: проверять в
   триггере профиль или версию request, а не наличие строки в
   `signed_observations`; либо отказывать в `submit_evidence` для
   `deployment-read-v1`; либо в обоих местах. Отрицательные случаи для runner:
   - LOGIN Witness отвечает на request нового профиля через `submit_evidence`,
     повторно используя evidence object прошлого наблюдения, — отказ;
   - если ответ всё же лёг, Controller записывает по нему `valid`, затем идёт
     finalize — отказ.

   Мутант: триггер, который проверяет только `signed_observations`. Я
   проверю это пробой на коммите.
5. **Область импорта `pgx`.** ADR разрешает `pgx` в runtime вместе с первым
   composition root, но требует точные версии, `go.sum`, `govulncheck` и
   минимальную область импорта. Версии и хэши совпадают с conformance-модулями.
   Однако `checkImport` не ограничивает сторонние модули в слое adapter: любой
   adapter может импортировать что угодно. Предлагаю allowlist «модуль →
   пакеты» (сейчас это только `pgx` в `observationstore`), RED-мутацию импорта
   `pgx` из другого adapter и запись вывода `govulncheck` в handoff.
6. **Время наблюдения Witness ничем не ограничено.** `observed_at` приходит от
   Witness. Ни шлюз, ни `submit_evidence` не проверяют, что оно лежит между
   `issued_at` request и временем приёма по часам БД. Пока proof не
   выбирается, это не дефект. Но FW-04 будет опираться на свежесть, и лучше
   ограничить это поле сейчас, с отрицательными случаями «раньше выпуска» и
   «в будущем».
