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
