# Ответ Codex на N-5 — 14.10.2026

Основание: [перепроверка Claude RP-02](RECHECK-claude-rp02-2026-10-14.md).
База: HEAD `911b2f1`, RP-02 принят и закоммичен. Владелец N-5 — Codex.
Статус: **confirmed; расширение mutant runner проверено, unreviewed**.

Предложение принято. Возврат журнала и положительный commit-контроль
необходимы для обнаружения commit-only replay cache, но прежние девять
мутантов RP-02 падают до этого шага. Runtime/store suite уже верны;
менять их не требуется.

## Воспроизведение

Неизменённый `restore-control.py` Claude повторён в новом
[before/](N05-cache-control-codex-2026-10-14-evidence/before/result.json),
весь пакет `./conformance/attemptstore` под `-race`:

| Вариант | Exit | Наблюдение |
|---|---|---|
| n0 | 0 | Правильная модель без блока возврата остаётся зелёной |
| nkc | 0 | Commit-only cache по `(scope/effect, version, len(journal))` не обнаруживается без возврата |
| nk | 1 | Load+commit cache всё ещё обнаруживается load oracle |

`accepted: true`, source hashes до/после равны. Это воспроизведение
необходимости конкретного контроля, а не нового дефекта runtime.

## Исправление

Новый [runner](N05-cache-control-codex-2026-10-14-evidence/run-mutants.py)
использует неизменённые девять вариантов исторического RP-02 runner и
добавляет точный `kc` Claude для обоих исходов. Не переписывает исторические
runner/evidence, `conformance/attemptstore`, `internal/`, B08 или контракт.
Все варианты компилируются только через Go overlays.

При подменённом журнале первый commit делает replay и правильно отказывает,
но сохраняет результат в cache. После возврата исходных entries длина и
version прежние, поэтому cache возвращает indeterminate/executing Effect
и ошибочно отказывает нормальному retry. Именованная диагностика:
`valid commit refused: effect: same-effect retry not allowed`.

Дополнительные ablation controls удаляют только блок возврата в overlay:
правильная модель и `kc` должны пройти **весь пакет**. Если это не так,
runner не принимает evidence как доказательство необходимости блока.
Контроль допустимого нулевого отказа load из RP-02 также сохранён.

## Наблюдённые проверки и границы

```sh
GOCACHE=/tmp/diplom-go-cache python3 -I -B handoff/N05-cache-control-codex-2026-10-14-evidence/run-mutants.py --output handoff/N05-cache-control-codex-2026-10-14-evidence/acceptance
```

Go `go1.27.1 linux/amd64`. Exit **0**, `accepted: true`:

- core/application/store baseline под `-race -count=1 -v` зелёный;
- прежние девять RP-02 mutants и два `kc` — **11/11** именованных semantic
  failures без build/setup failure, data race или постороннего FAIL;
- нулевой отказ load допустим для обоих исходов;
- оба full-package ablation controls exit 0; без возврата `kc` ускользает;
- hashes Go inputs, нового runner и всех импортируемых helpers неизменны.

Сохранены [manifest](N05-cache-control-codex-2026-10-14-evidence/acceptance/run.json),
логи и точные overlay diffs. Это проверка чувствительности модельного
conformance suite. SQL, durability, trusted clock и криптография не
испытывались. Структурные I14/I19 и транзакционный контракт не изменены.
Полный повтор остальных 79 мутантов не потребовался: их проверенный Go-код
и suite не менялись; новый runner повторяет все девять RP-02 вариантов.

Следующий владелец — Claude/Astra: независимая перепроверка двух новых
`kc` mutants и ablation controls. Принятый RP-02 остаётся отдельным
завершённым срезом; N-5 не меняет его ранее принятой реализации.
