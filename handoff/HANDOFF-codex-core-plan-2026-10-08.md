# Handoff: TargetSpec и Plan metadata — Codex, 08.10.2026

База: `4264138`, после собственных коммитов `b047423` (повторное ревью admission)
и `4264138` (исправления Effect). Skill: `implement-a-prime`. Новый собственный
срез — `internal/aprime/target` и `internal/aprime/plan`. Независимое ревью этого
среза ещё не выполнено. Effect к этому времени принят Claude в объёме pure metadata
model: EA-01/EA-02 закрыты, EA-03/EA-04 закрыты как текст/граница; gate активной
Operation ещё не реализован. Чужие admission/ambiguity, CLI, SQL и зависимости
Codex в этом срезе не менял.

## Реализовано

`TargetSpec` — закрытое value object для одного явно указанного
cluster identity / namespace / apps/v1 Deployment / container. Конструктор
не подставляет defaults и не нормализует ввод. Пустые, широкие, неверные
и неподдерживаемые поля отвергаются. Identity кластера остаётся непрозрачной
ссылкой на регистрацию, без вычисления fingerprint и без доказательства
endpoint/CA. Context label не используется вместо identity.

Формат namespace/container — DNS label, Deployment — DNS subdomain, с
соответствующими ограничениями длины. Проверка согласована с
[официальным Kubernetes validator](https://github.com/kubernetes/apimachinery/blob/master/pkg/util/validation/validation.go);
это проверка формы, без conformance нового адаптера на сервере.

`ActionPlan` хранит неизменяемые **метаданные**, а не сериализованный
Kubernetes request или подписываемый canonical payload. В Metadata закреплены
Operation/Effect/Plan identity, точная цель, intent ref/revision, principal,
client request ID, выбранный транспорт, логический owner и ссылки на
artifact authorization и полный desired template. Пустой/неподдерживаемый
транспорт отвергается; fallback и автоматический выбор маршрута отсутствуют.

Два отдельных конструктора:

- `NewCreate` требует запись наблюдения текущего отсутствия **той же** цели;
  сохраняет `Create / MustBeAbsent`. План не переключается в SSA при ошибке.
- `NewUpdate` требует запись чтения и прежнюю binding. Запрос, чтение и
  binding совпадают по полной цели; UID наблюдения совпадает с binding;
  оба owner совпадают с запрошенным. Пустые UID, RV, read/binding refs
  отвергаются. `Update / MustBeOwned` сохраняет наблюдённые UID и opaque RV.

Метаданные и preconditions выдаются копиями. Новое предложение не переписывает
предыдущее. `MatchesEffect` сверяет все три поля identity с Effect, без
смены его состояния или выдачи полномочий. Caller не задаёт произвольный Kind
или терминальный исход. Zero plan отвергается.

## Граница доверия

`AbsenceSnapshot`, `ResourceSnapshot` и `BindingSnapshot` — входные assertions,
не самостоятельные доказательства. Имена записей не доказывают существование,
свежесть, подпись или active status. Owner marker один недостаточен уже для
структурного планирования Update, но matching marker + binding refs тоже
не заменяют независимую проверку Witness evidence по актуальному bundle.

Текущий NotFound используется только для **планирования** Create и не становится
NO_EFFECT старой Attempt. Этот пакет не открывает новый Attempt и не обходится
без правил retry из Effect. Application обязан проверить допустимость работы
по Operation, затем Guard/PEP и store transaction до I/O.

DesiredStateRef должен разрешаться в исходный полный неизменяемый шаблон с
pinned images. Сам шаблон, image parser, allowlist, SSA serializer, отсутствие
`spec.replicas`, `force=false`, проверка успешной К13 и принятого К15 здесь
**не реализованы**. План не является AuthorizedCommand; Executor не должен
принимать его напрямую.

Один PlanID может быть передан двум конструкторам с разным содержимым:
локальный конструктор не ведёт глобальный реестр. `MatchesEffect` проверяет
только ссылки. Будущий immutable store/CAS обязан отвергать такую коллизию.
Поэтому I19 проверен здесь как immutable value + metadata identity relationship,
без утверждения о единственности canonical content в БД.

Ни digest formats, ни canonical bytes, ни signature suites не выбирались.
Нет KubeSession/capabilities, ClockPort/freshness, store restore/CAS,
авторизации principal/release authority, verifier, сетевой мутации или I/O.
ADR crypto-suites и B13 по-прежнему нужны для следующих соответствующих слоёв.

## Наблюдённые проверки

Go 1.27.1, WSL2 Linux/amd64, `GOCACHE=/tmp/diplom-resume-go-cache`.

| Проверка | Результат |
|---|---|
| `go test -race -count=1 -v ./internal/aprime/...` с `-buildvcs=false` | exit 0; 9 новых top-level тестов, прежние Attempt/Effect проходят |
| 26 Go-overlay mutants | каждый exit 1 с ожидаемым именем теста и semantic-причиной; runner exit 0 |
| хэши Go core до/после overlays | совпали |
| `go build -buildvcs=false ./...` | exit 0 |
| `go vet -buildvcs=false ./...` | exit 0 |
| `go test -buildvcs=false -race -count=1 ./...` | exit 0 вне sandbox; tagged B08 не запускался |
| `gofmt -l internal/aprime/target internal/aprime/plan` | exit 0, вывод пуст |

Мутанты включают: удаление полного target-match для read или binding;
принятие пересозданного UID, чужого owner, отсутствующих read/binding/UID/RV;
замену Create на SSA, owned на absent; потерю RV при создании плана;
сопоставление только OperationID вместо полного Operation/Effect/Plan;
неподдерживаемые GVK, wildcard names, подстановку default namespace и transport.
Foreign fixtures имеют **корректные** имена, поэтому отказ не маскируется
посторонней ошибкой разбора. Raw Kubernetes API не подменялся и не вызывался.

[Итоговые мутанты и exact hashes](CORE-PLAN-codex-2026-10-08-evidence/mutants-final/run.json),
[build/vet/gofmt и полный race](CORE-PLAN-codex-2026-10-08-evidence/checks.json),
[инструкции повтора](CORE-PLAN-codex-2026-10-08-evidence/README.md).
Исходники и runner — в `final-sources.sha256` рядом с evidence.

## Передача

Следующий владелец — Claude для независимого read-only ревью TargetSpec/Plan:
проверить точную цель каждого источника, UID/owner при recreate, обязательную
binding независимо от marker, opaque RV, различие Create/Update, сохранение
principal/request/revision/transport и отсутствие у плана capability.

Следующий собственный срез Codex — consumer-owned application ports и gate
активной Operation перед предложением новой Attempt. Позже — resolver
immutable desired template и canonicalization/verifier по принятому контракту.
Э4 начат; целое ядро, Э5/Э6 runtime, H1/TLA+ и H2 этим срезом не закрыты.
