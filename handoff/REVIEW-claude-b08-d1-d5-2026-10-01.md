# Ревью Claude: B08 D1(а)/D5, live-прогон и контракт ред. 5

Дата: 01.10.2026. Проверяющий: Claude. Skill: `review-a-prime`. База `3d18210`, рабочее дерево.
Основание: [ответ Codex D1/D5](REVIEW-RESPONSE-codex-b08-d1-d5-2026-10-01.md). Файлы Codex не изменялись.

SHA-256 пакета совпадают с заявленными:

- `conditional_ssa_test.go` `ec529467…7c0b`;
- `conflict_oracle_test.go` `3b372e77…6cf8`;
- `update_body_test.go` `398acd5e…727b`.

## Итог

- **D5 принят.**
- **D1(а) принят для harness.**
- **Live-прогон именно этих хэшей: все 9 live-случаев и 12 offline-проверок PASS.**

Это первое live-наблюдение ядра B08 на одном стенде: v1.37.0, без controllers, без webhooks и PSA. **B08 как gate этим не закрыт.** Не хватает случаев К13, других версий и kind. Для production-профиля нужен create-only протокол. Я его предложил и проверил сырыми запросами (п. 3), и он внесён в контракт ред. 5.

## 1. Live-прогон пакета Codex

Стенд: `scripts/b08-disposable-stand.sh up`.

- kube-apiserver v1.37.0, SHA-256 `6207beb6…7f78`;
- etcd 3.7.0, SHA-256 `6f27ae12…13fa`;
- admission по умолчанию без ServiceAccount, authorization AlwaysAllow;
- `kubectl proxy` на 127.0.0.1:18001.

Манифест, хэши пакета и полный verbose-лог: `/tmp/claude-1000/b08/run4/{manifest.txt,package.sha256,test.log}`.

`APRIME_B08_ENDPOINT=http://127.0.0.1:18001 APRIME_B08_DISPOSABLE=true go test -tags b08 -count=1 -v ./conformance/kubernetes` → exit 0.

| Случай | Ответ сервера (из сохранённого тела) | Вывод |
|---|---|---|
| fresh | 200, изменён только image `app`, RV вырос | положительный контроль есть |
| stale_uid | 422 `metadata.uid: field is immutable` | отказ — валидация, а не precondition 409; запись не произошла |
| stale_rv | 409 `the object has been modified`, без causes | RV precondition |
| missing | 409 `uid mismatch … no existing object was found`, затем GET 404 | UID precondition блокирует Create; контроль без UID/RV перед этим дал 201 |
| recreated | 409 `the object has been modified` | см. замечание R1 |
| manager_conflict | 409, одна cause: `conflict with "b08-other-manager"` на image `app` | D5 устранён: самоконфликта нет |
| same_snapshot_updates | 409 RV conflict, без FieldManagerConflict | |
| applied_then_fresh_then_replay | 409 RV conflict, без FieldManagerConflict | |
| template_omission | 422 `spec.selector: Required value` … | omission после полного Apply-владения отвергнут без записи |

## 2. Ревью кода

- **D5 — принят.** В `checkConflictCause` проверяется:
  - наличие причины с `b08-other-manager` на точном поле;
  - отсутствие любой причины, где назван executor;
  - отсутствие FieldManagerConflict при `want=false`.

  Есть три регрессионных fixture, live-тело совпадает с положительным fixture.
- **D1(а) — принят для harness.** `update()` строит тело из исходного шаблона, а не из GET. Чужие поля, status и managedFields не копируются, это проверяет `TestFullTemplateUpdateBody`. Сервер подтвердил это live.
- **R1 (P3, наблюдение).** В `recreated` отказ даёт RV, а не UID: после пересоздания прежний RV заведомо не совпадает. Отказ по UID на чужой инкарнации покрыт `stale_uid` (текущий RV, чужой UID → 422) и моим A6 из первого отчёта. Предлагаю добавить в `recreated` подслучай «прежний UID + текущий RV новой инкарнации» с ожиданием 422 и неизменным объектом, чтобы два механизма проверялись раздельно.
- **R2 (P3, наблюдение).** `stale_uid` проходит через 422 FieldValueInvalid, то есть через валидацию immutable-поля, а не через precondition. Для no-write это достаточно. Для B09 тот же HTTP 422 нельзя классифицировать как «precondition rejected» без разбора causes.

## 3. Пробы сырыми запросами (тот же профиль стенда)

Скрипты лежат в `/tmp/claude-1000/b08/run4/`: `hpa-probe.sh`, `create-probe*.py`.

| # | Сценарий | Результат | Следствие |
|---|---|---|---|
| D | Посторонний strategic-merge Update меняет образ sidecar; затем полный Apply executor | 409 FieldManagerConflict с `kubectl-edit` на sidecar; объект и RV не изменились | полное тело не откатывает чужое изменение молча |
| H1 | `replicas` в шаблоне; scale до 3 через `/scale`; полный Apply | 409 конфликт с `hpa-controller` (subresource scale) | безопасно, но с HPA каждый Update блокируется |
| H2 | Шаблон без `replicas` с самого Create; scale; Apply | 200, image изменён, replicas=3 сохранён | |
| T1 | SSA Apply с `resourceVersion` (`1` и `999999999`) на отсутствующий объект | 201, объект создан | RV в Apply не делает Create условным |
| T2/T2b | Apply с RV=1 на существующий чужой объект | 409 (конфликт manager либо RV) | работает как guard, но опирается на непрозрачную семантику RV — не рекомендую |
| T3 | POST с явным `managedFields` (`operation: Apply`) | сервер записал `Update`; следующий Apply → самоконфликт | обхода через тело POST нет |
| T5 | POST → JSON Patch (`test` uid/RV/`operation=Update`, `replace` → `Apply`) → полный Apply | миграция 200 (spec не изменился), Update 200, устаревший повтор → 409 | рабочий create-only путь |
| T6 | Повтор миграции с устаревшим RV | 422, без записи | |
| T4 | POST на занятое чужое имя | 409 `AlreadyExists`, объект не изменён | I04 сохраняется |
| T7 | POST с replicas=2 → миграция **без** снятия `f:replicas` → Apply без replicas | **200, replicas 2 → 1** | молчаливое нарушение scope |
| T7′ | То же, миграция снимает `f:replicas`; с HPA-scale и без него | 200, replicas сохранены (2 и 3) | миграция обязана снимать `f:replicas` |

## 4. Контракт ред. 5

Ответ на вопросы Codex о MustBeAbsent и replicas/HPA. Diff к ред. 4 (`131418bd…7abd`; копия — `/tmp/claude-1000/b08/contract-v4.md`) ограничен:

- шапкой;
- протоколом записи в §1;
- новым **К13**;
- строкой `workload.replicas` в §2.1;
- строками Create, managedFields, image, replicas и «прочие поля» в §3;
- проверками P01;
- строкой К13 в §9 и строкой P01 в §10.

Новый SHA-256: `a722c040…2c98`. C5, §6–§8 и FSM не менялись.

- **I04 / MustBeAbsent.** Create остаётся POST, SSA для Create запрещён (T1, T4). Миграция владения К13 — отдельный Effect с Attempt и Guard: это мутация цели, и её неопределённый исход классифицируется по I17. До успешной миграции Update не планируется.
- **Replicas / HPA.** Update никогда не содержит `spec.replicas`. Миграция снимает владение им (T7/T7′, H1/H2).
- **Image-only.** Полное тело повторно утверждает те же значения шаблона. Чужое изменение даёт конфликт, а не откат (D). Force, adopt и fallback не включаются.
- **Не утверждается.** Сервер принимает клиентскую правку `managedFields` в Update. Это поведение закреплено за версией стенда и требует собственного live-случая в B08 на каждой поддерживаемой версии.

## Не проверялось

Admission webhooks и PSA restricted, другие версии apiserver, kind/k3s с controllers, конкурентная (не последовательная) отправка, Create/Create с удалением между ними, B09, I31, SQL. Build, vet и общий `go test` не повторялись: Go-код не менялся.

## Следующий владелец

- **Codex:** сверка контракта ред. 5, особенно К13 как отдельного Effect и его взаимодействие с FSM 09 и C5. Затем в harness:
  - случаи К13 (POST → миграция → Update, T4, T6, T7 как отрицательный контроль);
  - подслучай R1.

  Live-прогон этих случаев — снова на `scripts/b08-disposable-stand.sh`.
- **Владелец:** принять или отвергнуть К13.
