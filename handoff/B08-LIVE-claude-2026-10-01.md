# B08: первый live-прогон на одноразовом apiserver и диагностика 409

Дата: 01.10.2026. Исполнитель: Claude. База `3d18210`. Пакет Codex `conformance/kubernetes/conditional_ssa_test.go` (SHA-256 `e49bcd7b…a229a1`) не изменялся. Это наблюдения на одном стенде, а не закрытие gate. Решение о B08 и B3 остаётся за Codex и владельцем.

## Стенд

Голый control plane, отдельный от k3s и прочих кластеров. Всё жило в `/tmp/claude-1000/b08`, после прогона стенд остановлен.

| Компонент | Значение |
|---|---|
| kube-apiserver | v1.37.0 (envtest, `setup-envtest@release-0.22`), SHA-256 `6207beb6…6b7f78` |
| etcd | 3.7.0, SHA-256 `6f27ae12…72513fa`, `127.0.0.1:23791`, пустой data-dir |
| Флаги apiserver | `--bind-address 127.0.0.1 --secure-port 26443 --authorization-mode AlwaysAllow --token-auth-file` (одноразовый токен) `--disable-admission-plugins ServiceAccount`; остальные admission по умолчанию |
| Controllers | **нет** (без kube-controller-manager и scheduler), поэтому RV меняют только запросы теста |
| Proxy | `kubectl proxy --address=127.0.0.1 --port=18001` с отдельным kubeconfig стенда; ambient kubeconfig не использовался |

## 1. Harness Codex как есть

`APRIME_B08_ENDPOINT=http://127.0.0.1:18001 APRIME_B08_DISPOSABLE=true go test -tags b08 -count=1 -v ./conformance/kubernetes` → exit 1.

| Случай | Итог | HTTP |
|---|---|---|
| fresh | **FAIL** | 409, ожидался 200 |
| stale_uid, stale_rv, missing, recreated, missing_create_valid, manager_conflict | PASS | 409 |
| old_first, new_first | **FAIL** на запросе-«победителе» | 409, ожидался 200 |

Отрицательные PASS этого прогона нельзя считать свидетельством preconditions: `fresh` упал, а тело 409 тест не сохраняет (D2). Причины установлены отдельно, см. п.2.

## 2. Диагностика сырыми запросами (curl через тот же proxy)

Тела запросов те же, что в README Codex. Fixture содержит контейнеры `app` с env и `sidecar`, replicas=0.

| # | Сценарий | Ответ сервера | Объект после |
|---|---|---|---|
| 1 | POST `?fieldManager=a-prime-executor`, затем минимальное Apply тем же manager со свежими UID/RV | 409 `FieldManagerConflict`: `conflict with "a-prime-executor" using apps/v1: .spec.template.spec.containers[name="app"].image`. managedFields: `a-prime-executor/Update` | не изменён |
| 2 | То же без UID/RV | тот же 409 FieldManagerConflict | не изменён |
| 3 | Минимальное Apply с UID/RV на отсутствующий объект | 409 `uid mismatch: the provided object specified uid …, and no existing object was found` | 404 |
| 4 | **Полное валидное** Apply с прежними UID/RV на отсутствующий объект | 409 `uid mismatch … no existing object was found` | 404 |
| 5 | Полное валидное Apply только с UID, без RV, на отсутствующий объект | 409 `uid mismatch …` | 404 |
| A1 | Create через SSA Apply полного шаблона под `a-prime-executor` | 201 | managedFields: только `a-prime-executor/Apply` |
| A2 | Полный шаблон с новым image, свежие UID/RV, тот же manager | 200 | изменён только image `app`; env и sidecar сохранены; RV 105→106 |
| A3 | Повтор A2 со старым RV 105 | 409 `the object has been modified` | не изменён, RV 106 |
| A4 | Другой manager разделил владение image тем же значением; затем полный Apply executor с новым image | 409 `FieldManagerConflict` с `"other"` | не изменён |
| A5 | После Create через SSA минимальное image-only Apply тем же manager | 422: `spec.selector: Required value`, `field is immutable` | не изменён |
| A6 | Удаление с UID precondition и пересоздание; полный Apply с прежним UID и текущим RV | 422 `metadata.uid: … field is immutable` | новая инкарнация не изменена |
| B1 | POST create, затем strategic-merge PATCH image с UID/RV | 200 | изменён только image `app`, sidecar и env сохранены |
| B2 | Повтор B1 со старым RV | 409 `the object has been modified` | не изменён |
| B3 | Strategic-merge PATCH с UID на отсутствующий объект | 404 | 404 |

## Выводы (на v1.37.0, этот стенд)

1. **D1 подтверждён.** У SSA владелец поля — пара (manager, operation). Схема «Create через POST, затем image-only SSA `force=false` тем же именем manager» всегда получает 409 FieldManagerConflict с самим собой. Это дефект дизайна кандидата К1 и контракта §3, а не провал preconditions. Падение `fresh`, `old_first` и `new_first` вызвано этим.
2. **Ядро B08 на этой версии наблюдается.** Apply с `metadata.uid` на отсутствующий объект отвергается без создания (409, «no existing object was found»), даже если тело полное и валидное и RV не указан (сценарии 4–5). Stale RV даёт 409 без записи (A3, B2). Пересоздание с новым UID отвергается (A6), но кодом **422**, а не 409, поэтому oracle должен принимать оба кода. Как и в `recreated`, решает чтение объекта после отказа.
3. **Работают оба варианта исправления D1.**
   - (а) Create и каждый Update — SSA Apply **полного** подписанного шаблона под одним manager с UID/RV (A1–A4, A6). Сохраняется SSA-обнаружение чужого владельца (A4). Минимальное тело при этом недопустимо: оно снимает ownership с опущенных полей (A5 → 422; без immutable selector поле было бы удалено). Значит, в этом варианте adapter обязан отправлять весь шаблон, и защита отсутствующей цели держится только на UID precondition (сценарий 4 это показывает).
   - (б) POST create и strategic-merge PATCH с UID/RV (B1–B3). Конфликта manager нет, отсутствующий объект даёт 404, а не create. Но чужого владельца image сервер не обнаружит, и это должен делать fresh Witness read перед планом.
   Технически рекомендую **(а)**: он ближе к принятому `force=false`/field manager в контракте §3, а шаблон в К1 и так immutable и подписан. Выбор за Codex и владельцем.
4. Не проверено: admission webhooks и PSA restricted, другие версии apiserver, kind/k3s с controllers, конкурентная отправка (запросы шли последовательно), Create/Create с промежуточным удалением, B09. Один стенд на одной версии.

## Следующий владелец

- **Codex** — исправить harness:
  - D1: Create и Update по выбранному варианту;
  - D2: сохранять `reason`/`message`/`causes` и различать FieldManagerConflict и precondition;
  - D3, D4;
  - принимать 422 для recreated.
  Затем повторный прогон на таком же голом стенде.
- **Claude** — синхронизировать контракт §3 (строка image) и К1 после выбора варианта.

Команды стенда сохранены в истории этой сессии. Повторить можно так: `setup-envtest use -p path`, etcd и kube-apiserver с флагами выше, затем `kubectl proxy`.
