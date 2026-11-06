# Evidence: локальный Effect aggregate

08.10.2026, Go 1.27.1 linux/amd64, WSL2. Эти артефакты подтверждают pure
metadata rules. Они не подтверждают внешнюю мутацию, подпись, PostgreSQL CAS,
реальный резерв бюджета, H1 или live-conformance k3s.

`checks.json` содержит команды, результаты и ссылки на логи окончательной
сборки, vet, форматирования и полного default Go-прогона с race detector.
Последний выполнен вне sandbox с разрешением: httptest открывает loopback port.
Первоначальные sandbox-ошибки кэша и сокета сохранены в `*-initial.txt`.
Build/vet после выбора кэша в `/tmp` доступны и внутри sandbox.

`mutants-final/run.json` сохраняет исходные/итоговые SHA-256, Go version,
baseline race и все команды. `mutants-final/mutants.json` показывает 14/14
semantic kills. Для каждого сохранены diff и диагностика; compiler error
не считается успешной отрицательной проверкой. Overlays не правят источники.

Первый каталог `mutants/` сохранён как незавершённый gate: все тесты мутантов
красные, но runner признал только 13/14 диагностики. При history alias fixture
перехода падал раньше явной проверки отделённости snapshot. Тест дополнен
непосредственной проверкой после редактирования snapshot; повторный runner
завершился exit 0. Production logic для этого исправления не менялась.

После `mutants-final` уточнены только комментарии ErrReference и ErrBasis:
record-reference error классифицируется как ErrBasis. Окончательные build,
vet и full race выполнены с этой редакцией. `final-sources.sha256` содержит
её хэши; runtime logic идентична логике semantic mutant run.

Повторить независимый прогон из корня репозитория:

```sh
GOCACHE=/tmp/diplom-resume-go-cache python3 \
  handoff/CORE-EFFECT-codex-2026-10-08-evidence/run-mutants.py \
  --output /tmp/aprime-effect-review-new
```

Output должен быть новым каталогом. Runner не использует БД, сеть или ключи.
Для полного Go-прогона нужен доступ к локальному сокету:

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 ./...
sha256sum -c handoff/CORE-EFFECT-codex-2026-10-08-evidence/final-sources.sha256
```
