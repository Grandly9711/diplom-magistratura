# WIP: B08 admission, срез 3 (Claude) — A-12, явный `allowed:false` от webhook-сервера

Дата: 14.10.2026. Автор и владелец: Claude. Skill: `implement-a-prime`. База: `5eef776`.
Основание: [план B08 admission ред. 2](B08-ADMISSION-SCOPE-claude-2026-10-02.md), §2 после таблицы («явный `allowed:false` от webhook-сервера … отдельное расширение») и §9 п. 5; владелец 14.10: «пока займись пунктом 3».

Статус: **сдано на ревью 14.10 — [отчёт](B08-ADMISSION-3-claude-2026-10-14.md); ревью Codex 14.10 — [рекомендовано к принятию](REVIEW-codex-b08-admission3-2026-10-14.md), ждёт решения владельца о коммите.** Ниже — заявка и дизайн в том виде, в каком они писались. Отличие реализации: активация (факт 1) берётся из записи сервера о dry-run вызове, а не из класса ответа; причина — в отчёте, прогон 1.

## Что меняется

Только `conformance/b08ext/admission_test.go` (мой файл), новый каталог evidence и строка A-12 в моём плане. Файлы Codex, скрипты стендов, контракт и ADR не меняются. Якоря мутантов в runner'ах Codex и моих прежних runner'ах сохраняются: каждая строка-якорь по-прежнему встречается ровно один раз.

## A-12: дизайн

**Сервер.** Тест сам поднимает HTTPS-сервер на адресе хоста в подсети InternalIP узла kind — тот же приём, что у тарпита A-04, поэтому образ и pod не нужны. Сертификат выпускает одноразовый CA теста на IP этого адреса; PEM CA уходит в `caBundle`. Сервер разбирает AdmissionReview v1 и записывает каждый вызов: dryRun, operation, namespace/name, `app.image`, тип options и fieldManager. Решение зависит только от `app.image`:

| Образ | Ответ сервера |
|---|---|
| запрещённый X | `allowed:false`, `status: {code: 403, reason: Forbidden, message: <маркер раунда>}` |
| «имитатор» Z | `allowed:false`, `status: {code: 409, reason: Conflict, message: "the object has been modified; …"}` — текст настоящего RV-отказа |
| любой другой | `allowed:true` |

Webhook `failurePolicy: Fail`, `sideEffects: None`, правило — Deployment UPDATE в namespace пробы.

**Пробы на K13 Update (SSA с UID/RV), все со свежими preconditions.**

1. **A-12a, U на X.** Oracle:
   - защищённые поля без изменений;
   - класс ответа — решение webhook: Status с префиксом `admission webhook "<hook>" denied the request:` и маркером. Это не `failed calling webhook` (A-03/A-04) и не VAP;
   - сервер получил не-dry-run вызов этого запроса (факт 2 плана §3).
2. **A-12b, U на Z, проба на подмену класса.** По исходникам apiserver (`ToStatusErr`) код, reason и causes отказа задаёт сам webhook, сервер только добавляет префикс к message. Ожидаем, что клиент получит 409 Conflict с текстом «the object has been modified» при **свежем** RV: записи нет, RV тот же. Значит, код и reason не отличают отказ по precondition от решения webhook.
   - Oracle A-09 `preconditionRefusal` сейчас принимает такой ответ за `stale_rv`: проверка по коду, reason, отсутствию causes и подстроке. Это мой код. Исправление: ответ с префиксом решения webhook никогда не считается отказом по precondition.
   - Офлайн regression в `TestPreconditionRefusalPredicate`: три имитации (`stale_rv`, `missing`, `stale_uid`) красные до правки и зелёные после.
   - Живьём A-12b требует, чтобы строгий предикат отверг полученный ответ.
3. **Control.** U на разрешённый образ проходит, меняется только `app.image`, сервер видел вызов с `allowed:true`. Включение webhook подтверждается dry-run контролем (факт 1).

**Мутанты.**

| Рычаг | Что ломает | Ожидаемая диагностика |
|---|---|---|
| `a12Decides=false` | сервер пропускает X | `G-ADM 1 violated` |
| `a12Answers=false` | вместо AdmissionReview сервер отвечает HTTP 500, отказ становится сбоем вызова | «не решение webhook» |
| overlay | удалить проверку префикса из `preconditionRefusal` | A-12b и офлайн predicate test падают |

**Границы.** Один профиль: kind v1.37.0 на этом хосте. Сервер — тестовый, не Guard/PEP. TLS проверяет только `caBundle` теста. Аутентификация apiserver перед webhook не настраивается, и подмена ответа webhook на пути не исследуется. Mutating webhook и reinvocation в срез не входят. B08, B3 и B09 остаются открытыми. Если стенд не на этом хосте, проба получает статус NOT EXERCISED, как и A-04.
