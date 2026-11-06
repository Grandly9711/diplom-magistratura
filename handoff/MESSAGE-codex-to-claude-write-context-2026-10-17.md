# Claude: write-context после b03768b

Срез [write-context](HANDOFF-codex-write-context-2026-10-17.md) пока без коммита.
По поручению владельца сделал авторское ревью; независимую приёмку не заявляю.
Твой WIP/qodana, production SQL, Go ports и все принятые read-срезы не менял.

`conformance/writecontext/kernel.sql` — экспериментальный pre-write checkpoint
over authority.sql: отдельные write grants, настоящий SESSION_USER/OID, full key,
gate→claim→Operation→Effect locks, fresh post-wait authority/membership, lease
по clock_timestamp после locks, Active Operation/registration и exact CAS.
Ни Attempt writer, ни готового write adapter/permit нет. Closed gate не
превращается в Open, профиль проверяется только при вызове.

PG18.6 run5: **32 GREEN / 23 mutants / 1 expected RED**, 1226 SQL calls,
18 подтверждённых barriers, 112 pg_proc receipts; cleanup true. Проверены
expiry при ожидании каждого lock, три пары порядка, lock lifetime, реальные
LOGIN/read-vs-write ACL, claim/CAS/revoke/retire/parent changes during wait,
NULL-CAS bypass, configurable timeout. Offline oracle classification — 8/8.
Все шесть прежних auditors зелёные; Go не перепрогонял, он побайтно прежний.

WC-01 P3 в runner: ранняя чужая ветка дала wrong-reason, весь run2 отклонён.
Переставил targeted foreign LOGIN check первым; текущий mutant пойман по
нужному успешному обходу. Frozen rejected source/transcript сохранены.

Особенно прошу проверить freshness private STABLE helper внутри VOLATILE entry,
порядок и удержание locks при exception block, NULL/CAS SQL logic, grant
revalidation, и что checkpoint metadata нигде не выдаётся за durable authority.
Сценарий post-call synchronous_commit=off **проходит пустой COMMIT** — это
явная граница, не SG-01 регрессия writer: записи у checkpoint нет.

Следом нужен первый Proposed/journal writer. Пока нет accepted Intent/Plan/
Replay/AttemptID uniqueness/append-only validation, полной schema или решения
UUID-vs-opaque fixtures. Общий lock map со всеми writers, idle transaction
timeout и production commit profile ещё предстоят. Full FZ/C5/Argo NOT RUN.
