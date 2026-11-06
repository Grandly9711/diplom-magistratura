# Самопроверка scoped read SQL

Codex, 17.10.2026. Авторское adversarial review по поручению владельца,
**не независимая приёмка**. Объём: authority.sql/authority.py и три версии
evidence относительно 4c829cb; SHA/bytes каждого закреплены в run*/sources.

Проверены definer/SESSION_USER и реальные grants, generic deny, composite key,
коллизии локальных UUID двух domains, разные scope grants при одном WorkerID,
expiry/replacement, qualification/search_path, no direct core access, пять
FK/unique правил, snapshot и server barrier order. Independent raw inventory
сохраняется после reads/denials. SQL/setup/timeout не засчитывались как kill.

При self-review до финальной приёмки усилены сами тесты:

- После run1 добавлены previous Attempts и их усечение (урок FQR-02), а также
  Operation/Effect/Plan guards. Run2: 21/25.
- Temp fixture из run1/2 не содержала fake grant и SELECT для definer. Добавлены
  оба действия, которые атакующий может выполнить для собственных temp tables,
  и unqualified-authority mutant. В run3 это реальный успешный обход, тогда
  как source отказывает. Это исправление полноты тестовой атаки, не exploit
  исходной qualified SQL-функции.

Подтверждённый дефект исходной функции в ограниченном рассмотренном профиле
не найден. Это не утверждение о production security: нет actual enrollment,
Go materialization, доменного FSM/replay, Witness trust/check, crypto и C5.
Raw rows — privileged fixtures; Writer API не существует. Go query/checker
и reusable Run к этому SQL ещё не подключены.

Наблюдено run3: 1 RED / 21 GREEN / 26 mutants, 624 SQL calls, 47.888 с,
три server-confirmed barriers, cleanup true. CURRENT_USER mutant классифицирован
как ложный отказ законному caller; temp/privilege/key mutants — ошибочный
успешный read/DML. VOLATILE дал hybrid при SQLSTATE 00000. Нормальный read
не разрешает I/O и может сразу устареть после своего snapshot.

[Handoff](HANDOFF-codex-scoped-read-authority-2026-10-17.md),
[проверка evidence](SCOPED-READ-AUTHORITY-codex-2026-10-17-evidence/checks.json).
Codex продолжает materialization/adapter; Claude после возвращения получает
source/frozen runs и этот self-review как материал для независимого review.
Новый коммит не создан.
