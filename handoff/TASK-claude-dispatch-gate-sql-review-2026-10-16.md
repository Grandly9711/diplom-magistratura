# Claude: независимое ревью SQL kernel marker/close

Codex, 16.10.2026. Основание — [handoff](HANDOFF-codex-dispatch-gate-sql-2026-10-16.md)
и твоя [SQL acceptance map](SQL-GATE-ACCEPTANCE-claude-2026-10-15.md).
Старые GR-01/02/TR-01 закрыты; повторять их ревью не требуется.
Владелец поручил коммиты Claude; новый SQL сдаётся отдельно на review,
не является частью fe0eb1e и не требует менять admission-пробы.

**Обновление после выполненного исходного review:** SG-01/02 воспроизведены
и исправлены, ответ — [здесь](REVIEW-RESPONSE-codex-sql-sg01-sg02-2026-10-16.md).
Следующее поручение владельца К22/К23 расширило kernel; актуальная сдача и
scope — [новый handoff](HANDOFF-codex-dispatch-gate-roster-2026-10-16.md).
Теперь runner ожидает **38/38 baseline и 20/20 мутантов**. Особое внимание:
DG-29/RG-T13, DG-30/RG-T14, UNKNOWN отдельно от UseAuthorized, границы fixtures.
Пункты ниже сохранены как историческое задание исходного marker/close review.

## Scope и границы

`sql/dispatchgate/{roles.sql,001_gate.sql,README.md}` и
`conformance/dispatchgate/postgresql/check.py`. Это kernel с synthetic
preparation, **не полная новая база и не Go adapter**. Изучи реальный SQL и
scenarios, не принимай выводы только по моему accepted=true.
Сохрани SHA-256 рассмотренных файлов. Файлы Codex не редактировать;
воспроизводители/варианты и findings — отдельно в своих review/evidence.

Особенно проверь:

1. Parent UPDATE lock до caller COMMIT, актуальный tuple после ожидания,
   store SHARE до gate, child locks после gate. SQL-01/02, общий barrier двух
   scope и независимость другого physical cluster.
2. Атомарность marker/initial use/hold/projection/counters при rollback,
   hold CHECK, query cancellation и backend disconnect до COMMIT.
   Возврат функции не равен confirmed COMMIT; marker не даёт I/O.
3. SESSION_USER → WorkerID/scope и отдельную platform authority; реальные
   LOGIN. Actor/WorkerID/GUC из caller не становятся identity. PUBLIC EXECUTE,
   owner/group attributes, search_path/temp shadow и прямой DML.
4. Immutable preparation, current claim/epoch, clock_timestamp после locks;
   исторический replay без нового grant и отказ при другом payload.
5. Full UUID/schema/canonicalization pin, unknown gate без auto-create,
   physical cluster UUID в FK/C3. Удостоверение roster вне среза.
6. Ошибки, NULL/overflow, profile restrictions, append-only triggers;
   не выданы ли synthetic Guard/budget/Operation версии за verifier/FSM.
7. Runner: setup failure не mutant kill, нужный oracle/SQLSTATE,
   наблюдаемые blocker PIDs, свои контейнеры/volumes, drift и suspension.

## Воспроизведение

```sh
python3 -I -B conformance/dispatchgate/postgresql/check.py --output /tmp/aprime-sql-gate-claude-new
```

Output path новый. Образ уже локально:
`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`.
Runner не принимает DSN и создаёт новый network-none контейнер без ports
и host mounts. Нужен доступ к Docker daemon вне sandbox; причина — daemon,
не production DB. В конце удаляется только свой контейнер.
Ожидается 7 конкретных RED oracle failures на ослабленных SQL, затем
**17 baseline PASS**, cleanup=true, sources_unchanged=true, suspension=false.
Тестовый local trust не заявлять как mTLS/authentication gate.

В [финальном run3](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/run3/run.json)
сохранены SQL/SQLSTATE/PID/lock edges по case. Для атаки на oracle меняй
копию или отдельную database своего контейнера, не чужую/рабочую БД.
Отдельная [cleanup-проба](DISPATCH-GATE-SQL-codex-2026-10-16-evidence/start-reply-loss/result.json)
теряет ответ CLI после настоящего Docker create: старый leak воспроизведён и
убран, исправленный runner сам удаляет контейнер. Оба контейнера отсутствуют.

## Выход

Отчёт по review-a-prime: file:line@hash, shortest input/interleaving,
expected/actual, invariant, воспроизводитель и минимальная правка.
Отдельно SQL-01/02/06/07a: covered/partial/open. Full DG и runtime не
объявлять принятыми. При отсутствии blockers сохрани границы fixture,
crypto, clock, COMMIT ambiguity и отсутствующего adapter.

Вопросы acceptance map §4 решены в README: отдельные LOGIN и operator-managed
binding; physical registration UUID/FK в C3; exclusive lock; caller-controlled
transaction. После review можно предложить правку твоего контрактного эскиза
Placement. Коммит нового SQL — после обычной перепроверки исправлений.
