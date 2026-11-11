# SQL projection → существующий Go codec/query

**TESTED prototype**, база 7b43290, PostgreSQL 18.6. Текущий run3: **7 GREEN
groups, 1 ожидаемый RED, 14/14 mutants**, 232 SQL calls, 57 вызовов Go checker.
Это отдельный conformance-срез без production migration и Go DB driver.

```sh
python3 -I -B conformance/finalizationstore/postgresql/projection.py --output /tmp/aprime-projection-new
python3 -I -B scripts/check-historical-evidence.py --original-audit SQL-PROJECTION
```

Нужны Python 3, Go, Docker и уже установленный pinned image прежнего стенда.
Новый output обязателен. Runner не принимает endpoint, не скачивает образ,
создаёт свой контейнер без сети/ports/host mounts и удаляет его с volumes.
Сначала загружает неизменённый authority.sql, затем отдельный projection.sql.
Исторические production schemas/runners не загружаются и не меняются.

## Данные и read path

Функция `read_api.load_finalization_document` вызывает прежний authority API:
исходный `SESSION_USER` → LOGIN OID → worker → scoped grant → full key/current
claim. Profile — primary, read-only READ COMMITTED. Nested STABLE functions
используют общий snapshot прямого вызывающего SELECT. Expiry/closed work не
закрывают историческое чтение; само чтение не renew/claim и не выдаёт permit.

Затем SQL собирает принятый `aprime.witness-finalization-read/v1` из отдельных
records. Effect/Attempt versions, state, number, dispatch, original completion
actor/CAS/time — scalar columns. Accepted Intent, immutable Plan content,
original journal Input и Basis metadata сохраняются отдельными JSONB
subdocuments. Полный ordered journal всех Attempts и отдельная projection
проверяются Go Replay; SQL не выводит один из другого и не исправляет damage.

Proof/check metadata живут в двух дополнительных tables с composite FK. Read
возвращает их **независимые** verification refs/digests; несовпадение не скрывает.
Command gate/scope/identity разрешаются по composite work chain. Реальный writer
должен обеспечить immutable membership/content; здесь такого writer/append-only
protocol нет. `projection_*` tables не являются Witness signature verification.

`fixture/` — локальный Go tool оператора стенда. Он строит expected snapshots
через domain proposals, экспортирует seeds и проверяет SQL output существующими
codec + QueryService. UUIDs рождаются в fixture сразу; opaque application IDs
не remap'ятся. RG-02 hashes — fixture registration, не enrollment. UID и
resourceVersion остаются opaque strings, intent revision и CAS доходят до
MaxInt64. Commit time — PostgreSQL-compatible microseconds; nanos не обещаются.

SQL credentials находятся только у psql sessions. Go tool получает файл после
SQL read, не подключается к БД и не аутентифицирует LOGIN во wrapper. Snapshot
сравнивается с независимо построенным domain proposal. Raw inventory всех
15 tables отдельно фиксирует неизменность rows и raw lease expiry.

## Принятые сценарии

| Group | Проверено |
|---|---|
| documents | pending, succeeded, Update после FailedNoEffect, closed/superseded/retired + absence, empty Effect, другой domain; по current и missing ID — 12 views |
| authority | чужие LOGIN/domain/scope, неверные store/canonicalization/parent/epoch; RW/RR; direct SELECT и SET ROLE owner |
| intent_damage | изменённый accepted Intent доходит до query refusal; read его не чинит |
| digest_damage | отдельный checked digest не подменяется proof digest |
| proof_damage | отдельная checked verification не подменяется command verification |
| claim_replaced | old key/forged new holder отказаны; новый реальный holder читает original actor epoch 7 при current epoch 8 |
| completion_race | server barrier после context, atomic fixture completion, полный before и fresh after |

В двух domains совпадают local work IDs и WorkerID, grants разные. Все lease
истекли в 2000 году; closed case одновременно имеет superseded Operation,
suspended gate и retired registration. Это проверка комбинации, не всех
возможных сочетаний lifecycle states. Missing ID сохраняет весь Effect journal.

Mutants убирают authority/full ordering/scoped journal, подменяют kind, actor,
flags, canonicalization и original CAS либо «чинят» несовпадающие Intent/check
metadata. VOLATILE вариант в подтверждённой гонке возвращает Effect v4 вместе
с journal length 5, succeeded projection и completion. Go отказывает, а
исходный STABLE read возвращает согласованный before; следующий read — after.

Run3 читает pg_proc: exact prosrc hash, volatility, owner, SECURITY DEFINER,
search_path и EXECUTE ACL совпадают с нужным API/variant. SP-01 в runner исправлен:
checker crash/IO failure не считается semantic mutant kill. SQL/setup/timeout
errors также прерывают приёмку. Reviewer проверяет сохранённый run без Docker;
для нового output нужны его собственные transcript/source checks.

## Граница

В самом этом срезе нет Go database/sql adapter или factory к `conformance/finalizationstore.Run`.
Нет runtime enrollment, K22/K23 write protocol, C5/release, append-only writer,
crypto, actual nonce/key/trust verification, Controller/Executor/Witness/Argo.
Private writer records здесь создаёт privileged fixture, не модуль A′.
SQL defaults/nullability не являются окончательной production схемой. TLS и
authentication transport не испытаны: контейнерный transport — local trust.
UUID-native SQL profile ещё не совместим со всеми opaque refs старых suites.
JSONB не сохраняет исходные signed bytes или потерянные до read duplicate keys.

Продолжение реализовано в отдельном [read adapter / PostgreSQL factory](../finalizationpg/README.md):
свежая read-only READ COMMITTED транзакция, pgx, unchanged reusable Run —
10 групп / 57 PASS events с `-race`. Это отдельная приёмка чтения, без writer.
Полные FZ/RSM/C5 из этих семи групп не следуют.

[Отчёт и self-review](../../handoff/ARCHIVE.md#handoff-implementation-sql-projection-2026-10-17.md).
