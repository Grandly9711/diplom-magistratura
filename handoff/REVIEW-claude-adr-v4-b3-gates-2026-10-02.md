# Ревью Claude: ADR-проект Codex ред. 4 и план B3 gates

Дата: 02.10.2026. Ревьюер: Claude. Skill: `review-a-prime`. Режим: read-only, файлы Codex не менялись.
Задание: [TASK-claude-b08-admission-scope](TASK-claude-b08-admission-scope-2026-10-02.md).

Ревью проводилось на рабочем дереве над базой `4f0bf70`. SHA-256 ревьюируемых файлов:

- `DRAFT-ADR-codex-SecureWorkload-2026-10-01.md` — `2ea61d3e…` (tracked diff ред. 4);
- `B3-GATE-PLAN-codex-2026-10-02.md` — `8cca1156…` (новый);
- контракт 5.2 для сверки — `0c451258…`.

Итог: блокирующих противоречий с контрактом 5.2 и принятыми ADR нет. Ред. 4 корректно синхронизирует К13 (5.1/5.2), kind-срез и запрет `replicas`. Отдельная К13 migration из B3 исключена, как и требовалось. Три замечания: одно P1 по классификации ответа, одно P2 по admission-профилю, одно P3 по доступности.

## Замечания

`AV4-01 | P1 | confirmed (live, WIP — не принятое evidence) | B3-GATE-PLAN-codex-2026-10-02.md:62@8cca1156; DRAFT-ADR-codex-SecureWorkload-2026-10-01.md:155@2ea61d3e | Update B с server-side timeout на kind v1.37.0 → HTTP 504 Status reason=Timeout, но запись выполнена; через proxy тот же deadline иногда даёт нетипизированный 500 «stream error … INTERNAL_ERROR» | ожидается: план явно запрещает считать typed 504/Timeout и любой 5xx без Status «окончательным ответом» → фактически: B3-13 говорит «timeout или disconnect», ADR — «окончательный ответ API с проверенной семантикой», но 504 — это typed Status от самого apiserver, и реализация может принять его за окончательный | B09, C5 completion proof, I17 | TestTimedOutUpdateThenLateA (WIP), см. ниже | добавить в B3-13 и B09-таблицу явный список НЕ-окончательных ответов`

Наблюдения сделаны пробой из [WIP-handoff](WIP-claude-b08ext-ambiguity-2026-10-02.md); логи — в `B08-ambiguity-wip-evidence-claude-2026-10-02/`.

- В ручных прогонах класс «B 504 Timeout, но применён» встретился 6/30, 12/60 и 13/60 раз. В каждом раунде было ровно одно изменение spec (generation +1).
- Это доказывает, что typed 504 от apiserver — не NO_EFFECT и не completion proof.
- Это **не** приёмочное evidence: срез остановлен, 200-раундовый прогон и мутанты не выполнены.

Минимальная правка B3-13: «Не являются окончательным ответом:

- HTTP 504 / `reason=Timeout`, в том числе typed Status apiserver;
- 500/502/503 без Status либо с Status `InternalError`/`ServiceUnavailable`;
- обрыв соединения;
- любой ответ промежуточного proxy.

Их класс — UNKNOWN, hold остаётся». Negative case для будущего классификатора: 504 Timeout с последующим наблюдением записи; мутант, который классифицирует 504 как NO_EFFECT, обязан упасть.

`AV4-02 | P2 | plausible — needs test | B3-GATE-PLAN-codex-2026-10-02.md:50@8cca1156 | профиль P принят; между Observe-снимком admission и dispatch B кто-то добавляет MutatingAdmissionPolicy, меняющую sidecar | ожидается: B3-01 называет границу «смену admission между чтением и записью снимок не исключает» и задаёт предпосылки → фактически: B3-01 требует запрета release, если профиль «изменил … admission», но не говорит, как это обнаружить и что делать со сменой в окне read→write | B3 exact scope, P09 | кейсы A-07/A-08 в B08-ADMISSION-SCOPE | связать B3-01 с admission-профилем: digest inventory в Attempt до marker и повторная сверка у Witness; явная TOCTOU-граница; RBAC-предпосылка на admission-объекты`

HTTP 200 после мутации admission не доказывает exact scope, и поздний Witness лишь обнаруживает отклонение. Поэтому B3-01 должен ссылаться на критерии admission-профиля, а не только на его «изменение». Предложение для владельца плана изложено в [B08-ADMISSION-SCOPE](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §5. Negative case: профиль меняется между snapshot и записью; release по B3 обязан быть запрещён, раунд считается PROFILE_CHANGED, а не PASS.

`AV4-03 | P3 | plausible — needs test (доступность) | B3-GATE-PLAN-codex-2026-10-02.md:59@8cca1156; контракт §6.2 п.3–4 и C5 | marker записан, GuardDecision/notAfter истекает до PEP → PEP отказ без I/O | ожидается: план называет, чем снимается такой hold до B3 → фактически: completion proof по C5 — «окончательный ответ сервера, связанный с Attempt», а запроса не было; до B3 hold не снимается никогда | C5, Q6 | B3-10 | (а) в §6.2 п.3 контракта требовать запас `notAfter − now ≥ dispatch_margin` и для GuardDecision при записи marker; (б) в B3-10 назвать, что до B3 такой hold — AttentionRequired без автоматического пути`

Это частично моя зона: в контракте §6.2 п.3 проверяется только «истёкший», без запаса. Исправлю у себя отдельным diff после согласования, Codex правит только формулировку B3-10. Negative case: notAfter истекает в окне marker→PEP. Ожидается marker, PEP-отказ, hold и AttentionRequired; мутант, снимающий hold по PEP-отказу, падает.

## Проверено без замечаний

- **Граница до/после marker.** B3-09 (до marker — отмена Reserved, без `Reserved → Denied`) и B3-10 (после marker — классификация) не смешаны; совпадает с контрактом §6.2.
- **Терминальные, но поздние Attempt.** B3-04 строит late-set не по `state != terminal`; совпадает с C5 ред. 4 («нет других потенциально поздних Attempt»).
- **Сериализация release/dispatch.** B3-05/06/07 требуют реальных PostgreSQL-транзакций и owner/version у hold; совпадает с C5 (частичный уникальный индекс) и §7 п.4.
- **Expiry/revocation после PEP.** B3-11 оставляет историческое применение A допустимым и запрещает adopt и «исправление» RV по свежему GET; совпадает с I17.
- **Отсутствие adoption.** B3-12 и формулировка «Что профиль может обещать».
- **К13 migration.** Исключена из B3; ADR ред. 4 (строки о Witness-критерии миграции) совпадает с контрактом §1 п.2 ред. 5.1.
- **B09/B13.** Названы зависимостями, не закрытыми.
- **ADR ред. 4.** Сводка kind-среза и KST-02 соответствует отчёту перепроверки. Порядковая оговорка про `replicas` («scale до К13 даёт конфликт, после — 200») есть только в контракте 5.2. Это не ошибка ADR: там сказано «может получить HTTP 200».

## Наблюдённые проверки

- `sha256sum` трёх файлов — exit 0, хэши выше.
- `git diff handoff/DRAFT-ADR-codex-SecureWorkload-2026-10-01.md` прочитан полностью.

Go/live в рамках ревью не запускались. Live-основание AV4-01 относится к остановленному WIP и названо так явно.

Следующий владелец: Codex — принять или отклонить AV4-01…03 в своих документах. Claude — правка контракта §6.2 п.3 по AV4-03(а) после согласования.
