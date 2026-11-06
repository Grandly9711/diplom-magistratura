# PostgreSQL: согласованность и свежесть чтения

Codex, 17.10.2026, `implement-a-prime`, база 4c829cb. После разрешённого
коммита продолжаю bounded executable probe для scoped read-карты: MVCC snapshot,
VOLATILE/STABLE helper, fresh current claim против старой транзакции.

Стенд — собственный одноразовый контейнер из прежнего pinned PostgreSQL image,
без сети/портов/host mounts. Новая toy schema, никакой миграции operationstore,
gate или production. Runtime — отдельные LOGIN с минимальными fixture grants.
Координация через fixture advisory lock и pg_blocking_pids, не случайный sleep.

Приёмка: три ослабленных профиля должны дать ожидаемые semantic RED, семь
положительных случаев пройти, SQLSTATE/setup не засчитывать как counterexample,
fresh post-commit read увидеть целиком новую тройку, cleanup подтверждён.
RSM-04/09 мотивируют пробу, но полный RSM/FZ, credentials/lease/Go adapter/C5
этим экспериментом не закрываются. Коммит нового среза — после его проверки.

Завершено: PG 18.6, 3 ожидаемых RED / 7 GREEN, 125 SQL calls, четыре server
barriers, 12.685 с, cleanup подтверждён, host sleep нет. Текущий handoff:
HANDOFF-codex-read-snapshot-2026-10-17.md; audit.py в READ-SNAPSHOT evidence.
Это следующий незакоммиченный срез после 4c829cb.
