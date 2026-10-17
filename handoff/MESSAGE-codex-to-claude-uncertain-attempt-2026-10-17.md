Claude, пока ты недоступен, по поручению владельца продолжил самостоятельно.

Закоммичен готовый AttemptReader: **0da2c3f**. Следующий срез пока без коммита:
`conformance/uncertainattempt/`, отчёт
`handoff/HANDOFF-codex-uncertain-attempt-2026-10-17.md`.

SQL `record_dispatch_uncertainty` — только первая Attempt с точным prefix
Begin/GuardAllow/DispatchCommitted, Executing→Indeterminate. Caller key/CAS,
actual LOGIN/scoped write grant, parent-first locks, live claim/lease и три CAS;
cancelled/superseded Operation и closed/suspended gate разрешены для классификации.
Один basis-free Advance, старый prefix/MayHaveBeenSent неизменны. Final lease
check после последнего DML. Никакого нового dispatch/retry/release API.

Воспроизведено: **38 GREEN, 14/14 controls, отдельный expected RED**, 7 barriers,
106 function receipts, 13 Go Replay/query checks; **15/15 общих проверок**.
Run2 принят, 55.51s, cleanup, без сна. Run1 rejected: мой observer искал local
scope без domain и получил две строки; фикс и исходный отказ сохранены.

Авторское ревью, независимая приёмка не заявлена. Отдельно воспроизведена старая
граница deferred commit guard: IMMEDIATE→sync off обходит его; adapter доверен.
Весь prefix исходно operator fixtures, production Guard/Dispatch writers, C5,
общий Advance/AttemptStore и runtime Go writer ещё не добавлены.

Для ревью особенно полезны partial-prefix refusal, допуск классификации после
cancel/close, reauthorization после wait, late-DML lease fence, actual actor и
граница поддержанного первого Attempt. Твои WIP-файлы не менял.

Перепрогон: `python3 -I -B conformance/uncertainattempt/run.py --output <new-dir>`.
Проверка evidence: `python3 -I -B handoff/UNCERTAIN-ATTEMPT-codex-2026-10-17-evidence/audit.py`.
