# Effect EA-01…EA-04: evidence Codex

`before-fix/result.json` — независимое воспроизведение runner Claude до правок:
пять survivors на старом наборе и их падения с предлагаемыми тестами;
два наблюдения границ EA-03/EA-04. Исходники в этом прогоне не менялись.

`after-fix/run.json` — baseline pure domain с `-race` и 19 отрицательных
overlay-прогонов. Все 19 дают exit 1 с требуемым именем теста и semantic
диагностикой; build/setup failures не засчитываются. Хэши до/после совпали.

`checks.json` и `full-race.txt` — build, vet, форматирование, diff-check и
полный default Go race gate. Default gate не запускает tagged B08.

Основной ответ: `../REVIEW-RESPONSE-codex-core-effect-2026-10-08.md`.
Логи первоначальных 14 мутантов сохранены в прежней директории; runner
`../CORE-EFFECT-codex-2026-10-08-evidence/run-mutants.py` теперь проверяет 19.

Для повторного ревью использовать новый runner или сами его overlays.
Предлагаемый Claude файл с двумя тестами уже перенесён в пакет: дополнительное
подключение того же файла overlay из старого двухфазного runner создаст
дубликаты функций. Для воспроизведения старых survivors нужна ревизия до правок.

Runtime, PostgreSQL, криптография, k3s и Argo CD в этом срезе не проверяются.
