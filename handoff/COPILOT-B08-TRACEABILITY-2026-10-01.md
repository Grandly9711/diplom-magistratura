# Трассировка контракта ред. 5.1 к B08-тестам

Дата: 01.10.2026  
Базовая ревизия: `b312154` плюс рабочее дерево `conformance/b08ext`  
SHA-256 контракта: `3779ab4953c5a898c7872fe428454d69adb4e256237399def9b2b7c985d74611`

| # | Требование | Раздел контракта | Тест: пакет, функция, подслучай | Строки теста | Live-результат в evidence | Ограничение стенда |
|---:|---|---|---|---:|---|---|
| 1 | Argo применяет только CR; Deployment не получает tracking-метку и не является ребёнком CR | §1, абзац 1 | нет теста | — | нет в evidence | — |
| 2 | A′ создаёт Deployment целиком, затем обновляет только image точного контейнера | §1, К1 | `conformance/kubernetes`: `TestB08ConditionalSSA/fresh`; `TestFullTemplateUpdateBody` | `conditional_ssa_test.go:48-49,104-211`; `update_body_test.go:10-53` | `PASS` — `handoff/B08-k13-evidence-2026-10-01/test-output.txt` строки 106-107, 197-198 | bare kube-apiserver v1.37.0; offline serializer не заменяет live |
| 3 | Изменение иного шаблона в новой generation отвергается как неподдержанное | §1, К1 | нет теста (отказ `TemplateChangeUnsupported` — уровень CR/Controller; `template_omission` и `foreign_sidecar` проверяют другое — см. строки 21 и «Тесты без требования») | — | нет в evidence | — |
| 4 | Create — POST под `a-prime-executor` | §1, п.1; §3 Create | `TestB08ConditionalSSA/fresh`, `TestCreateAcrossDeletion/late_create_after_replacement`, `TestConcurrentCreate` | `conditional_ssa_test.go:48-49,116-120`; `b08ext/create_test.go:22-60`; `b08ext/concurrency_test.go:73-100` | `PASS` — `B08-k13-evidence.../test-output.txt:106-107`; `B08-ext-evidence.../test-output.txt:22-24,5-6` | ext: 200 раундов; один bare стенд без controllers |
| 5 | Занятое имя даёт `AlreadyExists` без записи | §1, п.1; §3 Create; «Проверки P01» | `TestB08ConditionalSSA/create_already_exists`, `TestCreateAcrossDeletion/late_create_after_replacement` | `conditional_ssa_test.go:162-173`; `b08ext/create_test.go:38-57` | `PASS` — `B08-k13-evidence...:106-107`; `B08-ext-evidence...:22-24` | поздний Create A проверен после наблюдения B |
| 6 | Запоздалый Create A после B также не меняет B | §1, п.1 | `TestCreateAcrossDeletion/late_create_after_replacement` | `b08ext/create_test.go:22-60` | `PASS` — `B08-ext-evidence-2026-10-01/test-output.txt:22-24` | UID history — наблюдение этого клиента |
| 7 | SSA Apply для Create запрещён | §1, п.1 | нет теста в сохранённом baseline; в handoff описан только мутант | — | нет в evidence | — |
| 8 | Миграция — отдельный Effect с собственным Attempt и Guard | §1, п.2 | нет теста | — | нет в evidence | HTTP-тесты не моделируют Effect/Attempt/Guard |
| 9 | Неопределённый исход миграции классифицируется, а не повторяется вслепую | §1, п.2 | нет теста | — | нет в evidence | — |
| 10 | Миграция тестирует UID, RV и всю собственную managedFields-запись; выбор по manager/operation/apiVersion/fieldsType/subresource | §1, п.2; §3 managedFields | `TestOwnershipMigrationBody` cases `owned_replicas`, `foreign_first`, `status_first`, `duplicate_executor`, `wrong_entry_version`, `wrong_fields_type`, `missing_fields`, `missing_spec` | `migration_body_test.go:14-95` | `PASS` — `B08-k13-evidence...:174-195` | offline body fixtures; live package does live migration cases |
| 11 | Нулевая или неоднозначная запись — отказ Plan до I/O | §1, п.2 | `TestOwnershipMigrationBody` cases `foreign_only`, `duplicate_executor`, malformed cases | `migration_body_test.go:35-42,53-95` | `PASS` — `B08-k13-evidence...:174-195` | — |
| 12 | Миграция заменяет только `Update` на `Apply` | §1, п.2; §3 managedFields | `TestOwnershipMigrationBody`; `TestB08ConditionalSSA` migration path | `migration_body_test.go:72-95`; `conditional_ssa_test.go:145-161,210-211` | `PASS` — `B08-k13-evidence...:106-107,174-195` | — |
| 13 | `remove f:spec/f:replicas` добавляется только при наличии ownership | §1, п.2; §2.1 replicas; §3 replicas | `TestB08ConditionalSSA/replicas_unscaled`, `replicas_scaled`, `replicas_scaled_before_migration`, `replicas_create_omitted`, `replicas_owned_omission` | `conditional_ssa_test.go:109-160,199-211,365-378` | `PASS` — `B08-k13-evidence...:106-127`; `replicas_owned_omission` — `PASS` как unsafe control по `test-output.txt` строкам 97-100, 126 | replica cases требуют `APRIME_B08_NO_CONTROLLERS=true` |
| 14 | Чужое ownership не меняется; отказ JSON Patch test — 422 без записи | §1, п.2; §3 managedFields | `TestB08ConditionalSSA/migration_stale_rv`, `migration_stale_uid`, `migration_replay`, `migration_other_manager` | `conditional_ssa_test.go:174-222` | `PASS` — `B08-k13-evidence...:118-121` | — |
| 15 | До успешной миграции Update не планируется | §1, п.2 | нет теста (планирование Effect вне harness; завершение подслучая после отказа миграции — свойство теста, не Plan) | — | нет в evidence | — |
| 16 | Успех миграции определяется FSM/Witness, а не HTTP 200; нужны прежние UID/spec/metadata, Apply без replicas и сохранённые чужие записи | §1, п.2 | нет теста | — | нет в evidence | В evidence нет FSM или ObservationWitness |
| 17 | Update — полный шаблон CR с новым digest, без `spec.replicas`, с UID+RV и `force=false` | §1, п.3; §3 image/replicas | `TestFullTemplateUpdateBody`; `TestB08ConditionalSSA/fresh`, `replicas_*` | `update_body_test.go:10-53`; `conditional_ssa_test.go:104-211` | `PASS` — `B08-k13-evidence...:106-127,197-198` | full template serializer offline; live bare server |
| 18 | Миграция сама не изменяет наблюдение и не alias-ит snapshot | §1, п.2 | `TestOwnershipMigrationBody` | `migration_body_test.go:72-95` | `PASS` — `B08-k13-evidence...:174-195` | offline |
| 19 | Post-Create managedFields с `Update` после миграции становится `Apply` | §3 managedFields | `TestB08ConditionalSSA` migration assertions; `TestOwnershipMigrationBody` | `conditional_ssa_test.go:145-161,210-211`; `migration_body_test.go:72-95` | `PASS` — `B08-k13-evidence...:106-107,174-195` | — |
| 20 | Посторонний image manager вызывает FieldManagerConflict без перезаписи | §3 image; «Проверки P01» | `TestB08ConditionalSSA/manager_conflict` | `conditional_ssa_test.go:315-352`; oracle `conflict_oracle_test.go:14-55` | `PASS` — `B08-k13-evidence...:106-107,140-151` | — |
| 21 | Постороннее изменение sidecar вызывает конфликт и не откатывается | §3 прочие поля; «Проверки P01» | `TestB08ConditionalSSA/foreign_sidecar` | `conditional_ssa_test.go:328-352` | `PASS` — `B08-k13-evidence...:106-107` | — |
| 22 | Занятое имя при Create не меняет protected spec/RV/managedFields | §3, «Проверки P01» | `TestB08ConditionalSSA/create_already_exists`; `TestCreateAcrossDeletion/late_create_after_replacement` | `conditional_ssa_test.go:162-173`; `b08ext/create_test.go:38-57` | `PASS` — `B08-k13-evidence...:106-107`; `B08-ext-evidence...:22-24` | — |
| 23 | После К13 scale replicas сохраняется; A′ не включает replicas в SSA Update | §3 replicas; «Проверки P01» | `TestB08ConditionalSSA/replicas_scaled`, `replicas_scaled_before_migration`, `replicas_unscaled` | `conditional_ssa_test.go:122-160,365-378` | `PASS` — `B08-k13-evidence...:122-126` | bare server; HPA controller не запускается |
| 24 | Два concurrent Create одного имени: ровно один 201, второй 409 | §3 Create; §1 п.1 | `TestConcurrentCreate` | `b08ext/concurrency_test.go:73-100` | `PASS` — `B08-ext-evidence-2026-10-01/test-output.txt:5-6` | 200 раундов, два запроса |
| 25 | Два concurrent K13 Update на одной паре UID/RV: один 200, второй plain 409; победитель сохраняет spec/RV | §3 image/managedFields; §1 п.2-3 | `TestConcurrentK13Update` | `b08ext/concurrency_test.go:103-140` | `PASS` — `B08-ext-evidence-2026-10-01/test-output.txt:10-11` | 200 раундов, два запроса |
| 26 | Argo пишет `SecureWorkload.spec` через apply CR | §3 SecureWorkload.spec | нет теста | — | нет в evidence | — |
| 27 | A′ status adapter пишет `SecureWorkload.status` повторяемо через status subresource | §3 SecureWorkload.status | нет теста | — | нет в evidence | — |
| 28 | Controller ставит lifecycle finalizer JSON Patch после записи Operation | §3 `metadata.finalizers[aprime…/lifecycle]` | нет теста | — | нет в evidence | — |
| 29 | Create устанавливает stable owner marker и operation annotation | §3 owner marker; §3 operation annotation | нет теста | — | нет в evidence | — |
| 30 | `metadata.ownerReferences` запрещены; наличие означает Foreign | §3 ownerReferences | нет теста | — | нет в evidence | — |
| 31 | Прочие поля Deployment после Create повторно утверждаются тем же значением; конфликт не перезаписывается | §3 прочие поля Deployment | `TestB08ConditionalSSA/foreign_sidecar`; `TestFullTemplateUpdateBody` | `conditional_ssa_test.go:328-352`; `update_body_test.go:10-53` | `PASS` — `B08-k13-evidence...:106-107,197-198` | offline serializer и live bare server |

## Тесты без требования

- `TestConflictCauseOracle/rv_conflict`, `manager_conflict`, `self_only_manager_conflict`, `self_and_other`, `other_on_unrelated_field`, `manager_masks_rv`, `rv_is_not_manager`, `wrong_status_reason`, `non_status_body`, `malformed_causes`, `malformed_cause` — проверяют разбор Status и различение RV/FieldManager conflict.
- `TestOwnershipMigrationBody/missing_uid`, `empty_rv`, `numeric_rv`, `missing_metadata`, `wrong_kind`, `missing_entries`, `nonlist_entries`, `nonobject_entry`, `status_only`, `already_apply`, `malformed_replicas` — проверяют отказ небезопасных snapshot/managedFields данных.
- `TestFullTemplateUpdateBody` — проверяет сериализацию полного intended template и исключение серверных полей.
- `TestB08ConditionalSSA/stale_uid`, `stale_rv`, `missing`, `recreated`, `recreated_current_rv`, `same_snapshot_updates`, `applied_then_fresh_then_replay`, `template_omission` — проверяют дополнительные rejection/replay/omission cases.
- `TestCreateAcrossDeletion/late_create_on_absent_name_creates` — фиксирует, что POST на отсутствующее имя создаёт новую инкарнацию.
- `TestPodSecurityRestricted` — проверяет PSA на Pod и предупреждение при принятии Deployment.

## Метод и ограничения

Строки 3, 13 и 15 исправлены ведущим (Claude) при ревью, см. `REVIEW-COPILOT-g02-traceability-2026-10-01.md`.

Read-only команды поиска: `sha256sum handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md conformance/b08ext/api_test.go conformance/b08ext/concurrency_test.go conformance/b08ext/create_test.go` (exit 0); `rg -n '^func Test|t\.Run|PASS|FAIL|SKIP' conformance/kubernetes conformance/b08ext handoff/B08-k13-evidence-2026-10-01/test-output.txt handoff/B08-ext-evidence-2026-10-01/test-output.txt` (exit 0); `rg -n '^## |К1|К13|P01|replicas|Механизм|Отказ' handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` (exit 0). Номера строк взяты из сохранённых файлов рабочего дерева.

Live-прогон Copilot не выполнял. Все `PASS`/`FAIL`/`SKIP` в таблице взяты дословно только из сохранённых `test-output.txt`; отдельные offline PASS также не выдаются за live-результат.

Проверка результата: `git diff --check` (exit 0); `git status --short` должен содержать новый файл `handoff/COPILOT-B08-TRACEABILITY-2026-10-01.md` и исходные незакоммиченные входы, которые не изменялись этим заданием.
