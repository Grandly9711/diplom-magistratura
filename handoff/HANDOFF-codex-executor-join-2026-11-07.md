# Admission/Guard → Executor PEP — 07.11.2026

Один Codex, реализация и саморевью по указанию владельца; общий аудит и
независимая приёмка отложены. Реализация: `679c74c1`, база `597aae1e`.
Новая `operationstore/015_executor_dispatch.sql` соединяет цепочку `001–014`
с gate `001 + 003`. Прежние SQL, dependency versions и evidence не менялись.

**AS-IS:** preparations и reservation больше не задаются оператором вручную в
этом профиле: их создаёт scoped producer API из настоящих admitted rows.
Координатор выдаёт реальные SQL funding/session assertions, отдельный Executor
атомарно записывает marker и списания, затем настоящий Go PEP выполняет fresh
consume и один exact mTLS POST. Это по-прежнему disposable conformance profile:
enrollment/qualification/current policy/preflight — fixtures, API — не Kubernetes.

[Контракт и воспроизведение](../conformance/executorjoin/README.md),
[новый пакет evidence](EXECUTOR-JOIN-codex-2026-11-07-evidence/README.md).

## Реализация и граница полномочий

- `dispatch_lanes` — пустая при установке operator-only связь actual store /
  physical cluster / target membership с admission scope, producer LOGIN/OID
  и другим executor LOGIN/OID. Поддержана явная conformance mapping
  `canon-v1` ↔ gate integer version 1; новая регистрация или Open не выводится
  из параметров runtime.
- `pin_dispatch_session` сохраняет immutable assertion координатора о его
  scoped MutateOwned session и credential digest. PEP external policy и реальный
  DER client certificate должны независимо совпасть; это не production enrollment.
- `fund_dispatch_budget` создаёт один bounded episode и два budget accounts на
  intent revision. Exact retry не пополняет лимиты и не продлевает deadline.
  Funding authority принадлежит coordinator, не producer или Executor.
- `reserve_admitted_dispatch` получает только ссылки. Полный Context, body,
  plan/action/precondition digests, Guard, session, target и owner берутся из
  настоящих admitted rows. Один attempt и один Kubernetes contact резервируются
  вместе с реальным `proposed → reserved`, frozen gate preparation и executor pin.
- `commit_admitted_dispatch` принимает external store/schema/canonical/cluster
  pins и reserved-version CAS от отдельного Executor. Одна primary transaction
  повторяет current checks, переводит обе reservations в consumed, меняет counters,
  записывает `executing / may_have_been_sent`, gate marker / Unused / hold и immutable связь.
  Raw gate marker закрыт для runtime; новая роль — `pipeline_pep_executor`,
  историческая широкая `pipeline_executor` не переиспользуется.
- `executorstore.CommitAdmittedMarker` возвращает plain marker reference только
  после подтверждённого COMMIT. Потеря ответа возвращает zero/error и останавливает
  этот вызов до PEP. Ссылка или historical marker receipt — не send capability.
- Joined gate snapshot перед consume и при каждом recheck проверяет actual
  Attempt/head/Operation/Guard/observation/session/epoch/release pins, immutable
  связь и полный набор reservations/counters. Затем обязательный PEP повторяет
  настоящие release/artifact signatures и exact body/session checks. Нового
  конструктора AuthorizedCommand или доверия к DB `valid` не появилось.

После marker прежняя `010` честно проецирует Operation в `indeterminate`.
Новый private sent-attempt check обслуживает только эту executing Attempt,
сохраняя current head/closure/sealed plan и все текущие Guard/session/release
проверки. Старые функции не ослаблены до допуска `indeterminate` для новой работы.
HTTP 201 остаётся transport metadata, Operation не становится succeeded.

Порядок блокировок: gate store/parent/claims → head → Operation → plan/Attempt →
binding/trust/session → budgets. Parent/claim lock берёт отдельный gate-owner
helper: UPDATE на gate identity/parent роли pipeline_owner не выдаётся. Этот
NOLOGIN definer получает необходимые cross-schema privileges и входит в TCB;
runtime LOGINs их не наследуют. Все новые функции имеют фиксированный search_path,
private/default/direct ACL paths очищены. Новые provenance tables immutable,
включая запрет TRUNCATE.

I10/I11/I12/I14/I15/I16/I19/I28 затронуты **в указанном Create-профиле**. Это
не полное закрытие I15/cooldowns, I24 scoped fencing или всего I31. SQL metadata
не является Ed25519 verification. Отзыв после последней проверки не отменяет
уже ушедший запрос; server fence и exactly-once не заявляются.

## Наблюдавшиеся проверки

| Проверка | Результат |
|---|---|
| Root build / vet | exit 0 / 0 |
| Root `go test -buildvcs=false -race -count=1 -json ./...` | 38 packages PASS, exit 0 |
| gofmt изменённых Go файлов | пустой вывод |
| Joined PostgreSQL + separate Go processes + mTLS API | 19/19, финальный `live-run8`, cleanup=true |
| SQL semantic mutants на финальном API | 2/2 обнаружены named behavioral RED, с passing positive control |

Единственный named root SKIP — legacy `TestGroovyRuntimePreservesShellCommand`
(Groovy runtime отсутствует). Общий исторический gate и govulncheck не запускались.
Тесты остаются авторскими; OpenSSL — отдельная реализация подписания fixture,
не независимый рецензент. Root dependencies неизменны.

Live: PostgreSQL 18.6 Debian; Go 1.27.3 / OpenSSL 3.5.7 в обычном Debian Docker.
Image IDs и binary digest записаны. Signer keys не монтируются в Go processes.
Authorizer/intake/Guard/Executor используют различные mTLS DB credentials.
Producer/coordinator SQL идут через owned local test harness под настоящими LOGINs;
эта локальная часть не заявляется как mTLS evidence. DB — explicit private IP
internal Docker network, API — owned loopback, PEP process — host-network profile.
Вход чужой DB/cluster URL не предусмотрен, Alpine и pull не используются.

19 случаев охватывают полный signed path; replay без второго debit/HTTP;
изменённый настоящий Attempt; frozen budget; реальное истечение observation по
primary DB clock; смену release pin, epoch и gate stage; post-TLS revoke;
подложный Controller DB `valid`; exhaustion; fault после gate marker с полным
rollback Attempt/списаний/marker/hold; настоящую потерю COMMIT reply отдельно при
marker и consume; ACL separation; четыре server-observed marker/close lock races;
неверный external marker store pin до списаний.

Post-TLS oracle дополнительно наблюдает завершённый TLSv1.3 с client certificate,
новую попытку snapshot-read в PG log после SNI-hook, committed use и ноль HTTP.
Счётчик в evidence — вхождения текста запроса в log: LOG и ERROR STATEMENT могут
описывать один failed query дважды; это не число отдельных успешных reads.
Owned test-PKI proxy видит настоящий backend COMMIT completion и обрывает ответ.
Marker loss оставляет committed charges / Unused без HTTP; consume loss —
committed charges / UseAuthorized без HTTP и без разрешённого replay.

Два мутанта снимают mandatory actual admission link и consumed-budget check.
Оба позволяют запрещённый POST в owned API при прежнем gate snapshot; named
oracle падает. Setup/compile/unrelated failures за detection не считаются.

## Саморевью и открытые границы

Саморевью исправило два существенных момента: отдельную проверку sent Attempt
без ослабления active admission и проверку external store/cluster pins **до**
marker/debit. Также проверено, что read-lock gateway не требует выдавать
pipeline_owner UPDATE на gate identity. В тестах сохранена authority separation
workload coordinator / global platform coordinator.

Ранние прогоны содержат setup/fixture failures и сохранены как FAILED. В run7
runner напечатал PASS, но SNI callback ошибочно возвращал список, что могло
сорвать handshake и ложно подтвердить post-TLS отказ. **Run7 не принят как
полный зелёный результат.** В run8 callback возвращает None, успешный mTLS и новый
primary query подтверждены отдельно. Старые reports не переписывались.

Открыты production signed trust loader/currentness, Controller/CRD/Argo intake,
physical enrollment/qualification и clock health, SecureWorkload/JCS и OCI
provenance/transparency, настоящий Kubernetes/RBAC путь и полный recovery budget
с elapsed/cost/route/cooldown. Этот срез учитывает только фиксированную стоимость
Create: attempt=1 и Kubernetes contact=1; DB checks в неё не входят. Списание
при marker консервативно, возвратов нет. Existing cancellation по-прежнему
отказывает при cohosting gate; joined cancellation/classification/refunds —
отдельный протокол. Сохраняется global SQL epoch fence; отдельный scoped lease
acquisition не реализован. Owned Update/adoption и FW-03/FW-04 остаются закрытыми.

Следующий безопасный шаг — повторить этот Create-path на owned kind с реальным
Deployment и отдельными Observe/Mutate RBAC, сохраняя indeterminate до независимой
верификации и не выдавая HTTP receipt за deployment success.
