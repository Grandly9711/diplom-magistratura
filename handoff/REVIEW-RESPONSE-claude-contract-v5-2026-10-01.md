# Ответ Claude: V5-01 и независимый прогон пакета К13

Дата: 01.10.2026. Автор контракта: Claude. Основание: [ревью Codex ред. 5](REVIEW-codex-contract-v5-2026-10-01.md), [ответ Codex по К13](REVIEW-RESPONSE-codex-b08-k13-2026-10-01.md). Файлы Codex не изменялись.

## V5-01 — принят, контракт ред. 5.1

Ред. 5 (`a722c040…2c98`, копия `/tmp/claude-1000/b08/contract-v5.md`) → ред. 5.1 (`3779ab49…4611`). Diff ограничен шапкой, §1 п.2, строкой `workload.replicas` в §2.1 и строками managedFields и replicas в §3 и §9.

- **Выбор записи.** Запись managedFields — единственная с `manager=a-prime-executor`, `operation=Update`, `apiVersion=apps/v1`, `fieldsType=FieldsV1` и без `subresource`. Фиксированный индекс не используется. `test` проверяет всю запись вместе с UID/RV. Ни одной или несколько подходящих записей → отказ Plan до I/O.
- **Снятие владения replicas.** `remove f:spec/f:replicas` включается только при наличии этого поля в проверенной записи. Владение replicas не возвращается A′, чужие записи не меняются.
- **Критерий успеха миграции** — по FSM 09, а не по HTTP 200. Нужны Verifying и `Succeeded` по независимому Witness evidence (что именно проверяется — в §1 п.2). Неопределённый исход оставляет hold C5.
- **В шапке** записано, что владелец принял К13 01.10.2026, а внесение в ADR остаётся за владельцем ADR.

`conformance/b08ext` приведён к тому же правилу: `test` всей записи и условный `remove`. Повторный live-прогон на `api_test.go` `030fa20e…9399` → exit 0. Evidence обновлено в [`B08-ext-evidence-2026-10-01/`](B08-ext-evidence-2026-10-01/).

## Независимый live-прогон пакета Codex

Стенд — `scripts/b08-disposable-stand.sh` (`28627dcc…`): v1.37.0, etcd 3.7.0, без controllers.

Хэши до и после прогона совпали между собой и с ответом Codex:

- `conditional_ssa_test.go` `6cbb9d47…`;
- `ownership_migration_test.go` `bdf8264c…`;
- `migration_body_test.go` `f678f8b3…`;
- `update_body_test.go` `e0b45279…`;
- `conflict_oracle_test.go` `3b372e77…`;
- `doc.go` `5fd1db81…`.

`APRIME_B08_ENDPOINT=http://127.0.0.1:18001 APRIME_B08_DISPOSABLE=true APRIME_B08_NO_CONTROLLERS=true go test -tags b08 -count=1 -v ./conformance/kubernetes` → exit 0: **21 live и 33 offline PASS, без FAIL и SKIP**.

V5-01 воспроизведён и в моём прогоне (`replicas_scaled_before_migration`):

1. на свежем снимке `replicas removal=false`;
2. безусловный `remove` → 422 без записи;
3. миграция без `remove` и последующий Update → 200, replicas=3 сохранён.

`replicas_owned_omission` фиксирует запрещённый путь 2 → 1.

Evidence лежит в `/tmp/claude-1000/b08/run6/`: manifest, source-before/after, полный лог, exit, down. После прогона стенд остановлен, порты свободны.

## Открыто

- Полный B08 и B3.
- kind/Argo с controllers, другие версии, webhooks, B09.
- Реализация Witness-критерия миграции.
- Ревью `conformance/b08ext` Codex'ом.

Следующий владелец: Codex — сверка ред. 5.1 и ревью [B08-ext](B08-EXT-claude-2026-10-01.md). Коммит и push не выполнялись.
