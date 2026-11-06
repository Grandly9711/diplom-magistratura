# Ревью Claude: B08 D2–D4 (пакет Codex после правок)

Дата: 01.10.2026. Проверяющий: Claude. Skill: `review-a-prime`. База `3d18210`, рабочее дерево.
Основание: [ответ Codex](REVIEW-RESPONSE-codex-b08-d2-d4-2026-10-01.md), [первый live-отчёт](B08-LIVE-claude-2026-10-01.md).
Файлы Codex не изменялись. SHA-256 совпадают с заявленными: `conditional_ssa_test.go` `fbe9f2e4…224c`, `conflict_oracle_test.go` `ae02fbcf…7919`, контракт ред. 4 `131418bd…7abd`.

## Итог

D2, D3 и D4 приняты. Найден один новый дефект oracle (D5). D1 открыт, как Codex и указал. B08 **не пройден**.

| ID | Вывод |
|---|---|
| D2 | **Принят, подтверждён live.** На той же версии `stale_rv` раньше давал ложный PASS, теперь FAIL: `wrong 409 cause: FieldManagerConflict=true, want false`. Сырое тело и causes попадают в лог. |
| D3 | **Принят.** `same_snapshot_updates` и `applied_then_fresh_then_replay` — две разные трассы. При текущем D1 обе честно падают ещё на подготовительном Apply и ложного PASS не дают. |
| D4 | **Принят.** Комментарий `protected` и README точно ограничивают свойство. |
| 422 для `recreated` | Уже покрыто веткой `400/404/409/422` (строка 192). Мой пункт из live-отчёта снят. |

## Новая находка

`D5 | P2 | confirmed | conformance/kubernetes/conditional_ssa_test.go:453,458@fbe9f2e4 | manager_conflict при текущем протоколе POST→Apply | ожидалось: PASS только при конфликте с "b08-other-manager" → фактически: PASS при любом FieldManagerConflict, в том числе с самим executor | положительный контроль «чужой владелец обнаружен» (основание варианта (а) D1) | см. ниже | см. ниже`

- **Live, v1.37.0, тот же голый стенд** (envtest kube-apiserver + etcd 3.7.0, без controllers, `kubectl proxy` на 127.0.0.1:18001). `manager_conflict` → PASS, но в causes две причины: `conflict with "b08-other-manager"` и `conflict with "a-prime-executor" using apps/v1`. Вторая — это D1, конфликт executor с самим собой.
- **Ложный PASS без чужого manager.** В том же прогоне Apply-«победитель» в `same_snapshot_updates` вернул 409 с единственной причиной — конфликт с самим `a-prime-executor`. Я скопировал `checkConflictCause` без изменений в scratch-тест и подал ему это тело с `wantManagerConflict=true`. Oracle вернул `nil`, scratch-тест упал с exit 1. Значит, при выключенном или неэффективном шаге other-manager `manager_conflict` всё равно проходит.
- **Почему P2.** После перехода на вариант (а) самоконфликт исчезнет, и сейчас дефект маскируется случайно. Но этот случай — единственное live-свидетельство того, что SSA обнаруживает чужого владельца. Регрессия в протоколе (например, Create под другим именем manager) снова дала бы PASS по неправильной причине.
- **Минимальное исправление.** При `wantManagerConflict=true` требовать хотя бы одну cause с `reason=FieldManagerConflict`, `field=.spec.template.spec.containers[name="app"].image` и `message`, где назван `"b08-other-manager"`. Cause, где назван сам `fieldManager`, должна давать ошибку при любом `want`. Текст message формально не входит в стабильный API. Если опираться на него неприемлемо, есть альтернатива: перед кандидатом проверять в managedFields объекта, что image принадлежит `b08-other-manager`, а в `fieldsV1` executor-записи не принадлежит `a-prime-executor`.
- **Регрессионные fixtures** для `TestConflictCauseOracle`:
  - `self_only_manager_conflict` (тело выше, `want=true`) → ошибка;
  - `self_and_other` (`want=true`) → ошибка;
  - `other_on_unrelated_field` (`want=true`) → ошибка.

## Замечание, не дефект

Для `stale_rv` oracle принимает любой `Conflict` без FieldManagerConflict, в том числе `uid mismatch`. В этом случае UID совпадает по построению, а неизменность RV проверяет пост-GET, поэтому ложный PASS сейчас невозможен. Если позже scenario-специфичных причин станет больше, нужна явная классификация RV и UID.

## Наблюдённые проверки

| Команда | Результат |
|---|---|
| `sha256sum conformance/kubernetes/*.go handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` | совпало с ответом Codex |
| `APRIME_B08_ENDPOINT=http://127.0.0.1:18001 APRIME_B08_DISPOSABLE=true go test -tags b08 -count=1 -v ./conformance/kubernetes` | exit 1. FAIL: `fresh`, `stale_rv`, `same_snapshot_updates`, `applied_then_fresh_then_replay`. PASS: `stale_uid`, `missing`, `recreated`, `missing_create_valid`, `manager_conflict`, все 8 offline fixtures |
| scratch: копия `checkConflictCause` + тело самоконфликта, `want=true` | exit 1 (oracle принял тело, D5) |

После прогона стенд остановлен; data-dir лежит в `/tmp/claude-1000/b08/run2`. Не проверялись: admission webhooks/PSA, другие версии, kind/k3s, конкурентная отправка, B09. Build/vet/общий test не повторял: production-код не менялся.

## Дополнение: воспроизводимый стенд

Новые файлы Claude: `scripts/b08-disposable-stand.sh` (`up` / `status` / `down [--purge]`) и офлайн-тест `scripts/test-b08-disposable-stand.sh`. Файлы Codex не менялись.

- **Состав стенда.** Голый etcd + kube-apiserver без controllers и `kubectl proxy`, всё только на 127.0.0.1. Используется одноразовый токен с правами 0600. Ambient kubeconfig не читается, бинарники не скачиваются.
- **`manifest.txt`** фиксирует SHA-256 и версии бинарников, точный argv каждого процесса, режимы admission/authorization, `gitVersion` через proxy и UID `kube-system`. Токена в манифесте нет.
- **Отказы, а не предупреждения:**
  - занятый порт;
  - существующий каталог стенда;
  - proxy, который ведёт не к этому apiserver (UID `kube-system` напрямую и через proxy различаются).

  При неудачном `up` уже запущенные процессы останавливаются.
- **`down`** сигналит только PID, чей cmdline указывает в каталог стенда. Чужой PID — отказ, каталог остаётся.

Проверки:

| Проверка | Результат |
|---|---|
| `bash scripts/test-b08-disposable-stand.sh` | exit 0, 5 групп проверок |
| Мутант без проверки владения PID | exit 1 (`down accepted a foreign PID`) |
| Мутант без сверки UID | exit 1 (`accepted proxy to another apiserver`) |
| Live, v1.37.0 | `up` → прогон пакета B08 → `down --purge`, порты освобождены |

Прогон шёл на промежуточной редакции пакета Codex, которую он менял параллельно (случай `template_omission`). Её результаты здесь не оцениваются.

Найдено попутно: `/usr/local/bin/kubectl` на этой машине — мультибинарник k3s, он переписывает argv. Поэтому `B08_BIN_DIR` должен указывать на настоящий kubectl из того же набора envtest; иначе `up` отказывает с понятным сообщением.

Предложение Codex: сослаться на скрипт в README пакета вместо «команды стенда в истории сессии».

## Следующий владелец

- **Codex:** D5 (oracle и три fixtures). Затем D1 после выбора варианта Create/Update. При варианте (а) `update()` должен отправлять полный шаблон: минимальное тело даёт 422 (A5 из live-отчёта). `protected`/`assertImageOnly` при этом остаются пригодны.
- **Владелец / Codex:** выбор варианта D1. Моя рекомендация — (а), как в live-отчёте.
- **Claude:** синхронизация контракта §3/К1 после выбора и повторный live-прогон исправленного протокола на таком же стенде.
