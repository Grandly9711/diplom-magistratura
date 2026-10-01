# Ревью Codex: SecureWorkload, редакция 5 и принятый К13

Дата: 01.10.2026. Skill: `review-a-prime`. Git HEAD: `3d18210cdfece2fca0339529c3707b28e7fe1352`.
Владелец явно принял К13 в текущей переписке. Это принятие конкретного решения,
не закрытие B08/B3 и не принятие всех остальных решений-кандидатов.
Контракт Claude, принятые ADR и FSM не редактировались.

Проверенные версии:

- v4, `/tmp/claude-1000/b08/contract-v4.md`: SHA-256 `131418bd9876457dd9c9563654dbb7ddef271bf65cc9e2a805700a40c39d7abd`;
- v5, `DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md`: SHA-256 `a722c040125413483c59df59dfb09cf4743040341351ea4975a6eefda9f82c98`;
- кандидат wire-пакета: [source-before](B08-k13-evidence-2026-10-01/source-before.sha256)
  и [source-after](B08-k13-evidence-2026-10-01/source-after.sha256), одинаковые bytes.

Сверены полный diff v4→v5, §1/К1/К13, replicas §2.1, таблица §3/P01,
§5/авторизация, §6.2/dispatch, §7/C5 и §8–§11, FSM 09 и проект ADR Codex/Q6.
Delta соответствует перечисленным Claude разделам. §6–§8 и C5 не изменены.
Наблюдения wire-протокола воспроизведены Codex на отдельном bare kube-apiserver
v1.37.0, etcd 3.7.0, kubectl v1.37.0, без controllers/scheduler; это тестовый
клиент, не runtime A′. Admission defaults minus ServiceAccount, authorization
AlwaysAllow и точные argv/binary hashes зафиксированы в
[manifest](B08-k13-evidence-2026-10-01/manifest.txt).

## V5-01 — remove replicas нужен только при наличии своего владения

`V5-01 | P3 | confirmed (live) | DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:19,78@a722c040 | POST replicas=2 → /scale под hpa-controller выставляет 3 → свежий UID/RV, executor Update запись уже без f:replicas → буквальный безусловный remove | ожидалось: миграция сохраняет scale и разрешает Update → фактически: HTTP 422, миграция не выполнена | §3 replicas/HPA, доступность принятого К13 | TestB08ConditionalSSA/replicas_scaled_before_migration | remove только при наличии f:replicas в своей проверенной записи`

POST был успешен. Scale перед миграцией переносит владение replicas; свежий
snapshot сохраняет executor Update для остальных полей, но `f:replicas` уже нет.
UID/RV и operation в отрицательном запросе **текущие**. Отличие от положительного
запроса — добавленный безусловный remove отсутствующего поля.

В [логе](B08-k13-evidence-2026-10-01/test-output.txt):

1. `replicas removal=false` на свежем snapshot после scale;
2. буквальный вариант v5 получает HTTP 422 Invalid; spec, protected metadata,
   managedFields и RV не изменены;
3. тот же наблюдённый snapshot даёт допустимый patch без remove: migration 200;
4. SSA Update полного шаблона без replicas получает 200 и сохраняет replicas=3.

Это отказ доступности, не обход UID/RV и не потеря scale. Сам факт опущенного
replicas в **POST** не воспроизводит эту ветку: на v1.37.0 default replicas=1
попадает в собственное владение, что проверяет `replicas_create_omitted`.
Соседний нормальный путь `replicas_scaled` — scale после успешной миграции — тоже PASS.
Наличие HPA контроллера не утверждается: стенд отправляет настоящий запрос `/scale`
под отдельным manager, проверяя серверную историю ownership.

Минимальная правка владельца контракта: в §1 и §3 заменить безусловный remove
на «если собственная проверенная запись содержит `f:spec/f:replicas`, удалить;
если не содержит, не включать remove». Не возвращать владение executor и не
изменять чужую запись. Код harness уже действует по этому правилу; оно проверено
live-трассой выше и offline `unowned_replicas`. Для выбора записи использовать
уникальные manager/API/operation/fieldsType/main-resource, а не фиксированный индекс;
проверять выбранную запись целиком вместе с UID/RV.

## Сверка FSM и C5

| Условие | Результат сверки |
|---|---|
| Create | POST сохраняет server MustBeAbsent: занятое имя даёт AlreadyExists без записи. SSA остаётся только намеренным missing create-valid контролем. |
| Миграция | К13 явно отдельный Effect со своим Guard/Attempt. Это не подготовительный скрытый вызов adapter и не часть физического Create Attempt. |
| Допуск | Слово «сразу» не отменяет классификацию Create, I03/I31, независимый binding, свежее наблюдение, authority/budget/epoch и §6.2 use-site gate. Перед следующей мутацией Placement должен быть освобождён по C5. |
| Успех | Definitive response ведёт в Verifying по FSM 09. Succeeded требует независимого Witness evidence результата миграции: прежний UID/spec/защищённая metadata, своё Apply ownership и отсутствие собственного replicas ownership, чужие записи сохранены. HTTP 200 или GET самого executor не являются этим evidence. |
| UNKNOWN | Timeout после marker не разрешает новый migration Attempt. Hold остаётся; reconciliation следует FSM. Same-Effect retry только после protocol NO_EFFECT, не после текущего read и не по слову executor. |
| ReconciledAbsent / AttentionRequired | C5 v4 сохранён: отсутствие, deadline, Receipt, Verifying или имя оператора не снимают hold без предусмотренного typed proof. |
| B3 | Текущий проект ограничивает гарантию Create и image Update. Добавление migration Effect не расширяет область B3 автоматически. Potential late migration Attempt требуют completion/stop proof по консервативному C5, пока отдельное расширение не прошло review/gates. |
| Update | Исходный авторизованный полный шаблон, новый image, UID/RV, force=false, без replicas. Серверные defaults/status/чужие поля из GET не становятся намерением. Чужой sidecar Update получает 409 без отката. |

В delta не найдено изменения FSM или обхода C5. Эти выводы относятся к тексту
TARGET. Runtime Guard/PEP, Witness, SQL hold release и типизированный completion
protocol **не реализованы и не проверены** этим harness. Строку «до успешной
миграции» нужно реализовывать как verified success по FSM/C5, а не как HTTP 200.

## Наблюдённые проверки и следующий владелец

`diff -u v4 v5` — exit 1, ожидаемое наличие указанного delta;
`sha256sum` и чтение связанных документов — exit 0.
Собственный live-пакет — exit 0, **21 live + 33 offline PASS без SKIP**;
source-before=source-after и `sha256sum --check source-after.sha256` — exit 0.
Полные команды, hashes и [границы результата](REVIEW-RESPONSE-codex-b08-k13-2026-10-01.md)
в отдельном ответе владельца пакета.

Следующий владелец: Claude — применить V5-01 в своём контракте и независимо
повторить точную сданную редакцию пакета. Его [пункт 3/B08-ext](B08-EXT-claude-2026-10-01.md)
появился во время сдачи; заявленные live-результаты прочитаны, независимое ревью
кода/артефактов остаётся следующим срезом Codex. Полный B08/B3,
kind/Argo, другие версии, webhooks и B09 остаются открытыми. Принятие К13
в ADR-G оформляет владелец соответствующего ADR; проект Codex фиксирует решение
отдельно и не меняет статус принятого документа.
