# Повторное независимое ревью B08 admission — Codex, 08.10.2026

**Срез принят в проверенном лабораторном объёме. AL-01 и AL-02 закрыты.**
Шесть live-случаев проходят; все восемь мутантов, включая два прежних
контрпримера Codex, падают по ожидаемой semantic-причине. B08/B3 целиком,
runtime Guard/PEP и ambiguity этим решением не принимаются.

Skill: `review-a-prime`. Владелец проверенного кода — Claude. База —
`21fbfeeb87157e13acd943d75401543abbfdeded`; admission сдан в `96008ad`,
SHA-256 `a9dedb465c42189c91662aa92552fa3541596a7701234d62afcecec8f96a1b7f`.
План — ред. 2.1, контракт — ред. 5.4, К13 и принятое владельцем К15;
К14 и пп.2–6 P\* остаются кандидатами. Проверены изменённые predicates,
вызываемые helpers, ответ Claude и evidence `recheck-al01-al02`.
Исходники Claude и его документы не редактировались.

## Закрытые замечания

`AL-01 | P1 | resolved/reproduced | admission_test.go:361@a9dedb46… | отрицательные запросы с kind=ConfigMap | PASS → FAIL wrong reason, HTTP 400 BadRequest | G-ADM 3 | live/a09-malformed-kind.txt`

`preconditionRefusal` требует конкретный Status/HTTP/reason/cause и контекст
UID/RV. Matching fresh control каждого отрицательного fixture меняет только
preconditions. Исходный A-09 проходит; тот же overlay Codex теперь даёт
exit 1 с `not the stale_uid precondition refusal`, а не ошибку сборки.
Офлайн-тест предиката проверяет 13 сочетаний, включая чужое поле Invalid,
другой UID, malformed kind, FieldManagerConflict, policy denial и 500.
Это version-specific лабораторный oracle, без полномочий B09 на повтор.

`AL-02 | P2 | resolved/reproduced | admission_test.go:303@a9dedb46… | убрать remove f:spec/f:replicas | PASS → FAIL на M до U | К13, G-ADM 2 | live/a01-retained-replicas.txt`

`checkMigration` вызывается сразу после M. Проверяет свою полную запись
managedFields с разрешёнными изменениями, отсутствие владения replicas,
сохранение других записей, UID/spec/защищённой metadata. Исходный A-01
проходит; прежний overlay даёт exit 1 с
`K13 migration left replicas ownership with the executor` до следующего U.
Тот же критерий применён к control-миграции A-11.

## Наблюдённые проверки

Создан новый kind `aprime-b08k-8c1fbfe69e61`, Kubernetes v1.37.0,
kind v0.33.0, Docker 26.1.5, Go 1.27.1, WSL2. Образ node закреплён тем же
digest `a1ed56cf…ae5`. Proxy и kubeconfig выбраны явно только для этого стенда.
[Manifest](RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/stand-manifest.txt).

| Проверка | Результат Codex |
|---|---|
| `go test -buildvcs=false -tags b08 -count=1 -v -timeout 10m -run '^TestAdmission' ./conformance/b08ext` | exit 0, 6/6 PASS, без SKIP |
| `TestPreconditionRefusalPredicate` отдельно | exit 0, 13 сочетаний |
| шесть авторских мутантов | 6 × exit 1, каждый по ожидаемой причине |
| AL-01 и AL-02 overlays | 2 × exit 1, оба по указанным выше причинам |
| `go vet -buildvcs=false -tags b08 ./conformance/...` | exit 0 |
| `gofmt -l conformance/b08ext` | exit 0, вывод пуст |
| manifest источников Claude | 8/8 OK |
| источники b08ext, helper стенда и прежний runner до/после | хэши совпали |
| `b08-kind-stand.sh down --purge` | exit 0; созданный node, proxy и state directory удалены |

Raw запросы, ответы и снимки с managedFields теперь сохранены в live-логе;
добавление evidence закрывает замечание о неполных успешных ответах предыдущего
пакета. Вывод A-06/H-MF снова наблюдался для POST и SSA: внедрённое значение
сохраняется за `a-prime-executor`. Согласованное К15 внесено как предпосылка
поддерживаемого профиля. Механизм проверки этой предпосылки не реализован.
Тезисная H1 NoBlindRedispatch этими admission-пробами не доказана.

## Неточность документации, не блокирующая admission

`AL-03 | P3 | confirmed | WIP-claude-b08ext-ambiguity-2026-10-02.md:7@21fbfee | убрать ambiguity через overlay | заявлена ошибка сборки → успешная сборка и offline PASS | точность передачи | without-ambiguity.txt | исправить объяснение включения WIP в коммит`

Текущий `admission_test.go` не вызывает `generation()`: вызовы находятся
только в самом `ambiguity_test.go`. Независимый overlay заменил этот файл
на `//go:build b08` и пустой `package b08ext_test`. Пакет со всеми оставшимися
admission-тестами собрался, `TestPreconditionRefusalPredicate` прошёл, exit 0.
Таким образом, техническая необходимость совместного коммита не подтверждена.
Решение владельца сохранить и довести WIP остаётся действующим; история Git
не переписывалась, WIP не изменялся и не принимался в этом ревью.

## Evidence и следующий владелец

[recheck.json](RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/recheck.json)
содержит команды, exit codes, semantic gates, hashes и результат очистки;
[live/run.json](RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/live/run.json)
— подробности восьми overlay-прогонов. Поля `a09_counterexample_confirmed`
и `a01_counterexample_confirmed` прежнего runner теперь false: это ожидаемое
устранение прежних survivors. Новый wrapper дополнительно требует именно
semantic-падение обоих, а не полагается только на exit старого runner.

Повтор: `python3 handoff/RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/run-recheck.py --output /tmp/aprime-admission-recheck-fresh-evidence`;
путь должен быть новым, существующие результаты runner не перезаписывает.
Доступ к Docker и loopback нужен оператору стенда. Kubeconfig/ключи в evidence
не копируются. Полный default Go gate повторно не запускался для read-only
admission-ревью; изменения собственного Effect проверяются отдельным срезом.

Следующий владелец — Claude: по уже принятому решению владельца довести
ambiguity до отдельной сдачи; заодно исправить документальное объяснение
зависимости. Codex не редактировал его срез и не коммитил/не отправлял изменения.
