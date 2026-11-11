# ObservationWitness: саморевью загрузки конфигурации

Дата: 06.11.2026. Выполнено одним Codex по указанию владельца. Независимой
приёмкой не является. Git metadata этой рабочей копии недоступны; исходный
`run.go` сохранён до правок, отдельный снимок `config.go` — после механического
выделения прежнего загрузчика. Сравнение с прежним Git commit не выполнялось.

**WR-CFG-01 | P2 | confirmed, исправлено и проверено автором** |
`internal/aprime/bootstrap/observation/run.go` до исправления, функция
`readConfig`, строка 121 в снимке
`sha256:fecf84d24e7f24e5f7d7e9d86c1e3f50d7636e96ead326cba7aa572cba859385` |
`{"Purpose":"controller","Purpose":"witness"}` либо
`{"Database":{"User":"other","User":"witness"}}` |
ожидался отказ неоднозначной operator configuration → `encoding/json` выбирал
последнее значение. `DisallowUnknownFields` также принимал case/Unicode aliases.
Повторный объект мог объединять поля разных блоков. Граница: выбор scope,
LOGIN, TLS pins и credential paths должен иметь единственную интерпретацию.
Предпосылка — доверенный операторский файл; проверка его происхождения остаётся
вне среза. Находка подтверждает дефект разбора конфигурации.

Минимальный воспроизводитель — `TestConfigRejectsAmbiguousAuthority`:
12 случаев падают на прежнем загрузчике именно из-за принятой конфигурации.
Дополнительно воспроизведено принятие root `null`. После исправления все проходят.
Отдельные положительные проверки сохраняют явные значения, omission
необязательных настроек Controller и JSON escape точного имени.

`Config` и загрузчик выделены в `config.go`. Новый разбор следует полям struct:
точные имена, уникальность на каждом уровне, обязательный object для struct,
отказ от `null` и невалидного UTF-8. Скалярные типы и диапазон `uint16`
проверяет стандартный JSON decoder. Неизвестные поля, trailing data, неверные
типы и лимит 64 KiB по-прежнему отвергаются; ошибка возвращает нулевой `Config`.
Глубина объектов ограничена схемой Config. Метод `Run` после выделения
побайтно совпадает с сохранённым телом функции, кроме конечных пробелов/переносов.
Загрузка ключей и соединений следует после успешного разбора.

Изменены `internal/aprime/bootstrap/observation/{run,config,config_test}.go`,
в unit-профиль `conformance/observation/check.py` включён bootstrap-пакет,
описан формат в `conformance/observation/README.md`. SQL 001–013, Go application,
crypto/TLS adapters, зависимости и старые evidence packets не редактировались.
Контракт конфигурации намеренно строже: имена с другим регистром теперь ошибочны.

## Наблюдавшиеся проверки

Среда: Go 1.27.3 linux/amd64. `GOTOOLCHAIN=local`, `GOPROXY=off`, `GOSUMDB=off`;
использован существующий локальный модульный кэш, скачивания не выполнялись.

| Проверка | Результат и точная граница |
|---|---|
| `go test -buildvcs=false -count=1 -v config.go config_test.go` на прежнем загрузчике | exit 1; 12 отказных оракулов воспроизвели принятие неоднозначного ввода, root null тоже принят |
| `go test -buildvcs=false -race -count=1 -v config.go config_test.go` на текущих файлах | exit 0; 3 группы, 24 отрицательных подслучая, положительные проверки |
| `go vet -buildvcs=false config.go config_test.go` | exit 0; загрузчик и его тесты |
| Четыре семантических мутанта во временных копиях | 4/4; повторы → `duplicate_login`, case folding → `tls_alias`, null → `null_credentials`, UTF-8 → `invalid_utf8`; каждый exit 1 с именованной диагностикой, без build failure |
| `scripts/check-aprime.py --output <new-dir>` | exit 1, accepted=false; 2/11 проверок приняты: gofmt и historical-policy tests. Source inventory стабилен |
| Root `go test -buildvcs=false -race -count=1 -json ./...` внутри gate | 28 пакетов PASS; 4 setup failures из-за отсутствующего `golang.org/x/text@v0.29.0`; ни один выполненный тест не упал, один SKIP сохранён |
| Root build/vet; vet пяти nested PG modules | exit 1: офлайн-кэшу недостаёт закреплённого x/text, nested modules также запрашивают puddle/v2 v2.2.2 |
| Historical protocol audit | exit 1: отсутствует Git revision `45512a800a3db5471acf5e532b513176fa11b4a1`; старые packets не переписывались |
| Python AST и архитектурный guard | Python syntax прошёл; guard входит в root race и PASS |

Первые три команды выполняются из `internal/aprime/bootstrap/observation`.
File-list тестирование компилирует реальный загрузчик и тесты без pgx wiring;
полный bootstrap-пакет и оба процесса здесь не пересобраны успешно.
`--unit` целиком после изменения списка пакетов также не объявляется GREEN.

Повторение RED/GREEN/vet/мутантов без скачивания:

```sh
python3 -I -B handoff/SELF-REVIEW-observation-config-codex-2026-11-06-evidence/reproduce.py \
  --output /absolute/new-config-review
```

[Raw evidence и diff](SELF-REVIEW-observation-config-codex-2026-11-06-evidence/)
включают baseline snapshots, оригинальные stdout/stderr, команды/exit codes,
повторный прогон с mutant diffs, полный красный gate и manifest SHA-256.

## Итог саморевью и следующий шаг

Точное и однозначное чтение operator configuration реализовано и проверено
в границах загрузчика. Саморевью охватило пути ошибки/обнуления Config,
структурные типы и лимиты, конструирование TLS/DB authority в `Run`, действующие
fixtures и изменение unit runner. Дополнительного подтверждённого дефекта в
этом срезе не найдено; полнота поиска ошибок не утверждается.

Полный source gate, live PostgreSQL, Kubernetes RBAC/audit и govulncheck остаются
открытыми. В Docker отсутствуют образы; kind/kubectl/govulncheck не найдены.
Установки, pulls и запросы к рабочим БД/кластерам не выполнялись.
Следующий безопасный шаг после предоставления владельцем точных офлайн-входов
и Git history — повтор полного gate, затем owned kind-профиль по runtime handoff.
FW-03/FW-04, matching/selection и право терминальной финализации этим срезом
не изменены.
