# Scoped read authority: SQL-прототип

<details>
<summary>На других языках</summary>

**Русский** · [English](AUTHORITY.en.md) · [简体中文](AUTHORITY.zh-CN.md)

</details>

<a id="scoped-read-authority-sql-прототип"></a>

**TESTED на PostgreSQL 18.6:** сырой JSON API `read_api.inspect_effect`, **run3: 21 GREEN, 26/26 мутантов, один предварительный RED**. Это отдельный исполняемый прототип в conformance, без Go adapter и production migration.

```sh
python3 -I -B conformance/finalizationstore/postgresql/authority.py --output /tmp/aprime-scoped-read-new
python3 -I -B scripts/check-historical-evidence.py --original-audit SCOPED-READ-AUTHORITY
```

Python 3, Docker и pinned image из check.py должны быть установлены заранее. Output — новый каталог. Runner не принимает внешний конечная точка, не скачивает образ, создаёт только свой контейнер без сети/ports/host mounts и удаляет его с volumes. Исторические schemas/runners не меняются и не загружаются.

Owner — NOLOGIN, runtime имеет EXECUTE без core/security DML/SELECT. SECURITY DEFINER проверяет исходный `SESSION_USER` → LOGIN OID → работник, **отдельный** domain/placement/scope grant и current holder/epoch. CURRENT_USER внутри definer является владельцем функции. Проверены два LOGIN с одинаковым WorkerID и разными grants, а также обычный DROP/CREATE имени с новым OID.

Полный key включает store UUID/schema/canonicalization, domain/placement/scope, registered parent, Operation/Effect/Plan и worker/epoch. PRA03 отказывает без JSON rows. Missing Effect — ошибка, missing AttemptID сохраняет весь journal. Expiry/closed gate/retired registration/superseded Operation читаются без renew. Исторический completion actor не заменяется новым holder.

Профиль API: primary, только для чтения READ COMMITTED, STABLE function и полностью квалифицированные relations; неверный profile — PRA02. Source не содержит barrier: только тестовая копия замедляется после context SELECT. pg_blocking_pids подтверждает ожидание до operator commit. Нормальный read видит полный before, следующий read — after. VOLATILE mutant возвращает hybrid context v1/history 2.

Проверены scope/domain/worker/key отказы, multiple Attempts/missing IDs, claim replacement в обеих очередностях, прямые privileges/SET ROLE/session authorization, пять FK/unique ограничений и temp-table атака. Последняя создаёт fake principal/grant и SELECT для owner: unqualified mutant действительно выдаёт чужой JSON с SQLSTATE 00000. Корректная функция возвращает PRA03. Документация PostgreSQL: [определяющий](https://www.postgresql.org/docs/18/sql-createfunction.html), [сессионная идентичность](https://www.postgresql.org/docs/18/sql-set-session-authorization.html), [снимок волатильность](https://www.postgresql.org/docs/18/xfunc-volatility.html).

Не реализованы Go materialization/adapter, effect.Replay/FSM, Witness proof/check, release authorization, append-only writer, live enrollment/roster, аренда-write clock, C5 и attestation. Plan/events/result — raw privileged тестовые данные payloads; синтетические события не являются валидным Go Effect journal. SQL UUID codec не связан с opaque Go references. Trust transport контейнера не проверяет TLS/password. Duplicate physical registration между domains (RSM-02b) остаётся открытой policy. Полные RSM/FZ и Go conformance Run здесь не объявляются PASS.

[Увольнение](../../../handoff/ARCHIVE.md#handoff-implementation-scoped-read-authority-2026-10-17.md), [самоанализ](../../../handoff/ARCHIVE.md#review-implementation-scoped-read-authority-self-2026-10-17.md).
