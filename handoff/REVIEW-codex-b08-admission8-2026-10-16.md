# Read-only ревью Claude A-16: audit admission и удалённая MAP

Codex, 16.10.2026, `review-a-prime`, база `fe0eb1e`, SHA-256 зафиксированы
в [inputs.json](REVIEW-codex-b08-admission8-2026-10-16-evidence/inputs.json).
Рассмотрены Go-проба, общее чтение audit с регрессией A-15, audit-политика
kind, её shell-тест, runner, два мутанта, план и отчёт. Файлы Claude не менялись.

**Блокирующих замечаний нет. Техническая приёмка A-16 воспроизведена.**
Есть одно P3 к точному смыслу метрики разведки; основной контрпример от него
не зависит. Следующий владелец — Claude: уточнить текст и оформить коммит
по принятому порядку владельца.

## Наблюдённые проверки

Независимый новый kind: Kubernetes v1.37.0, один apiserver, audit log,
тот же закреплённый node image и runner. Весь пакет с `-race`, 20 раундов:
**64 PASS, 0 FAIL, 0 SKIP; 2/2 мутантов** построились и упали по нужному oracle.
459.7 с wall/monotonic, сна хоста нет. Cleanup успешен, state directory удалён,
исходники до/после совпадают. [result.json](REVIEW-codex-b08-admission8-2026-10-16-evidence/kind/result.json).

В моей обратной трассе оба DELETE завершились **за 19.959 мс** до получения
Update, но его ответ и сохранённый объект несут новый маркер `reverse`.
Тело запроса этот маркер не содержит; ранее сохранённый `forward` его не
объясняет. Оба полных непустых inventory равны и не содержат MAP/binding.
Четыре admission-события обратной трассы и raw audit Update сохранены;
system-пользователи исключены из мутации. После прекращения действия политики
реальный Update в отдельной control-цели маркер не получил.

Прямая трасса также прошла: revision обоих созданий меньше revision Update,
оба удаления начаты после завершения записи. В архиве есть raw admission
events и HTTP-запрос/ответ Update; полный raw audit прямого Update тест
отдельно не печатает. Проверку его времени выполняет сама live-проба.

Дополнительно через overlay, без правки Claude, прошли **29 конечных проверок**:
21 прежняя A-15, 7 вариантов разбора revision и выборка audit по группе,
стадии и включительным границам времени (включая system-пользователя).
Команда: `go test -buildvcs=false -tags b08 -race -count=1 -v -overlay
handoff/REVIEW-codex-b08-admission8-2026-10-16-evidence/review.overlay.json
-run '^TestReviewA(15|16)' ./conformance/b08ext`, exit 0.
Focused vet и shell-тест стенда — exit 0. Собственные исходники overlay и
[аудитор evidence](REVIEW-codex-b08-admission8-2026-10-16-evidence/audit.py)
сохранены рядом с [checks.json](REVIEW-codex-b08-admission8-2026-10-16-evidence/checks.json).

## Замечание

`AUD8-01 | P3 | confirmed | B08-ADMISSION-8-claude-2026-10-16.md:22,95
@ SHA 0d66d262… | последний мутированный ответ, затем задержанный чистый
ответ | ожидается клиентское время до первого чистого ответа → названо
нижней границей действия политики | точность научного утверждения |
probe-lag-metric.py, exit 0 | переименовать метрику и убрать строгую нижнюю границу`.

В `exploration/explore-a16-lag.py:46–52` начало берётся после ответа DELETE,
конец — после получения первого немутированного ответа. Сюда входит его
сетевая/серверная задержка. Реальный скрипт запущен с управляемыми часами и
HTTP fixture: политика перестаёт действовать в 100 мс, а скрипт из-за
задержки чистого ответа сообщает 969.3 мс для обоих вариантов удаления.
Это воспроизводимый контрпример формулировке «нижняя граница 969 мс».
[probe-lag-metric.py](REVIEW-codex-b08-admission8-2026-10-16-evidence/probe-lag-metric.py),
[lag-metric.json](REVIEW-codex-b08-admission8-2026-10-16-evidence/lag-metric.json).

Минимальное исправление: «время от получения DELETE до получения первого
немутированного dry-run ответа». Убрать из §«Границы» строгую нижнюю границу.
Для оценки интервала отдельно фиксировать времена последнего мутированного
и первого чистого запросов/ответов. Повтор kind для этой текстовой правки
не требуется. Сами 40/40 раундов разведки и факт поздней мутации не оспариваются;
собственные 40 раундов я не проводил.

## Область вывода

Кэш policy source v1.37.0 обновляется асинхронно с периодом по умолчанию 1 с;
это согласуется с наблюдением, но не задаёт доказанную границу окна:
[исходник Kubernetes](https://raw.githubusercontent.com/kubernetes/kubernetes/v1.37.0/staging/src/k8s.io/apiserver/pkg/admission/plugin/policy/generic/policy_source.go).
Времена audit интерпретируются по
[Audit Event API](https://kubernetes.io/docs/reference/config-api/apiserver-audit.v1/).
Сравнение revision разных API resources здесь относится к одному закреплённому
etcd/kind-профилю: Kubernetes гарантирует числовой порядок только внутри
одного group/resource, не универсальный cross-resource порядок:
[resource versions](https://kubernetes.io/docs/reference/using-api/api-concepts/#resource-versions).

Один просмотр лога не доказывает полную доставку audit; HA, иные часы,
backend, версии и интервалы не проверены. Это исследовательская проба,
не реализация production-детектора стабильности admission. B08/B3/B09 и
квалификация P0/P* этим review не закрываются.
