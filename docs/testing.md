# Тестирование pipeline-tool

Рабочая заметка о том, как тестируется программа и какой дефект был найден при
живом прогоне. Перепиши своими словами под главу диплома — здесь сырой
материал и факты.

## 1. Уровни тестирования

1. **Модульные тесты по пакетам.** Покрыты `analyzer`, `generator`,
   `projectfs`, `dora`, `k8sruntime`, `cli`, `integration`. Всего 13 тестовых
   файлов, 132 тестовые функции, ~3200 строк тестов на ~4900 строк кода.

2. **Тесты генератора на детерминизм и совместимость.** Текст Jenkinsfile
   сравнивается как строка. Проверяется, что без новых флагов
   (security-сканы и т.п.) вывод не меняется — обратная совместимость.

3. **Интеграционные тесты пакета `integration` без кластера.** Сбор снимков
   состояния кластера вынесен за функцию-коллектор, в тестах подставляются
   статические JSON-фикстуры. Так логика разбора kubectl-вывода проверяется
   без реального Kubernetes.

4. **Живой прогон на minikube.** Реальная проверка: сборка, генерация,
   `test-pipeline --run-kubernetes-checks` против работающего кластера. Именно
   этот уровень нашёл дефект, который не видели модульные тесты.

## 2. Найденный дефект: разбор JSON ломался из-за warning в stderr

### Симптом
На здоровом кластере проверка «Kubernetes service endpoints» падала. В снимке
было: `endpoints: unable to parse kubectl JSON`. То есть программа считала
кластер сломанным, хотя он был в порядке.

### Причина
Функция `runOutput` (в `internal/integration/kubernetes.go`) запускала kubectl
через `cmd.CombinedOutput()`, который склеивает stdout и stderr. На Kubernetes
1.33+ команда `kubectl get endpoints -o json` пишет в **stderr**
предупреждение:

```
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
```

После склейки эта строка оказывалась **первой**, перед `{`. JSON становился
невалидным, `json.Unmarshal` падал, проверка эндпоинтов давала ложный провал.

### Почему модульные тесты не поймали
В тестах команды мокаются и фикстуры возвращают чистый JSON без stderr. Реальный
kubectl на новой версии кластера пишет предупреждение в stderr — этого в мок-
данных не было. Дефект проявляется только на живом кластере нужной версии.

### Исправление
`runOutput` теперь разделяет потоки: парсит stdout, а stderr использует только
для текста ошибки.

```go
var stdout, stderr bytes.Buffer
cmd.Stdout = &stdout
cmd.Stderr = &stderr
if err := cmd.Run(); err != nil {
    message := strings.TrimSpace(stderr.String())
    if message == "" {
        message = strings.TrimSpace(stdout.String())
    }
    return nil, fmt.Errorf("%s %s failed: %w: %s", name, strings.Join(args, " "), err, message)
}
return stdout.Bytes(), nil
```

Соседняя функция `run` намеренно оставлена на `CombinedOutput`: её вывод не
парсится, нужны только успех/ошибка и текст ошибки, и stderr там как раз
полезен. То есть исправлена ровно та функция, где это важно.

### Проверка исправления (живой кластер, Kubernetes v1.35.1)

Корень проблемы виден прямо на кластере — предупреждение идёт в stderr и при
склейке встаёт перед JSON:

```
# старый путь (CombinedOutput, stderr+stdout):
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
{
    "apiVersion": "v1",

# после фикса (только stdout):
{
    "apiVersion": "v1",
    "items": [
```

Прогон самой программы против живого кластера после фикса:

```
[OK] Kubernetes API - kubectl can reach the Kubernetes API
[OK] Kubernetes nodes ready - Ready nodes: 1/1
[OK] Kubernetes pods ready - Ready pods: 7/7, restarts: 9
[OK] Kubernetes deployments available - Available deployments: 1/1
[OK] Kubernetes service endpoints - Services with endpoints: 1/1
Pipeline integration checks passed.
```

Проверка эндпоинтов, которая раньше падала с ошибкой разбора JSON, теперь
проходит. Модульные тесты (132 функции) зелёные, `go build` и `go vet` чистые.

### Вывод для методики
Моки с идеальным вводом-выводом могут скрывать поведение, зависящее от среды
(stderr, предупреждения по версии API). Живое интеграционное тестирование
поймало то, что модульные тесты по своей природе поймать не могли. Это хороший
аргумент в пользу многоуровневого тестирования.

## 3. Как воспроизвести

```bash
go build ./...
go vet ./...
go test ./... -count=1

# живой прогон против текущего kubectl-контекста
./pipeline-tool test-pipeline . --run-kubernetes-checks --namespace kube-system
```

## 4. Живой тест на реальном проекте (spring-petclinic-microservices)

Инструмент прогнан на стороннем проекте `spring-petclinic-microservices`
(Spring Cloud, Maven, монорепо из 8 сервисов; в `docker-compose.yml` 11
сервисов вместе с zipkin/grafana/prometheus). Кластер — minikube,
Kubernetes v1.35.1.

### 4.1. Проверка функций инструмента

| Функция | Результат |
|---------|-----------|
| `analyze` | язык java, фреймворк spring-boot, тип backend, структура microservices+dockerized, testing=true |
| `generate` базовый | стадии Build/Test с `mvn package` и `mvn test` |
| `generate` deploy+observability+DORA | стадии Ensure Cluster / Deploy (`kompose convert` -> `kubectl apply` -> kube-hunter) / Benchmark / Publish reports; JSON-дашборды Grafana валидны |
| `generate` +security | стадия Security Scan: kube-bench (`--benchmark cis-1.9`), kubescape (`framework nsa,cis --compliance-threshold 75`) |
| `test-pipeline` статические | базовый 5/5, deploy 8/8 проверок OK |
| `test-pipeline --check-tools` | нашёл отсутствие kompose в системе и корректно дал failed |

Ограничения анализатора на Java/Maven (зафиксированы честно): зависимости из
`pom.xml` не разбираются (`dependencies: null`), из-за этого сложность 8
сервисов определяется как `low`, а Maven не попадает в `build_tools`.

### 4.2. Два живых сценария

Деплой шёл тем же путём, что генерирует пайплайн: `kompose convert` ->
`kubectl apply`. На namespace вешалась `ResourceQuota` по памяти как страховка
ноды.

**Сценарий А — деградация.** Применены все 11 сервисов под квотой 2 ГиБ. Квота
допустила 4 пода (config, discovery, admin, api-gateway), остальные 7 отклонены
(`exceeded quota`). Инструмент показал:

```
nodes 1/1 | pods 4/4 ready | deployments 4/11 | endpoints 4/11
events: 75 warning (первопричина — exceeded quota: mem-cap)
итог: checks failed
```

То есть отличил здоровые поды (4/4) от недоступных деплойментов и сервисов без
эндпоинтов, и через события вывел первопричину.

**Сценарий Б — здоровый стек.** minikube пересоздан на 4 CPU / 6 ГиБ с
metrics-server, поднято рабочее ядро из 7 сервисов (config, discovery,
api-gateway, customers, vets, visits, admin). Все `Running 1/1`, 0 рестартов;
сервисы зарегистрировались друг у друга в Eureka (`API-GATEWAY`,
`CUSTOMERS-SERVICE`, `VETS-SERVICE`, `VISITS-SERVICE`, `ADMIN-SERVER`).
Инструмент показал:

```
nodes 1/1 | pods 7/7 | deployments 7/7 | endpoints 7/7
metrics: nodes=1 pods=7
итог: checks passed
```

Все 11 сервисов одновременно поднять не удалось по причинам среды, не
инструмента: grafana/prometheus в compose это `build:`-образы (нет в реестре,
нужна сборка), genai-service требует `OPENAI_API_KEY`, а памяти хоста на 11 JVM
не хватает.

### 4.3. Выводы

- Инструмент верно различает деградацию и здоровое состояние одного и того же
  проекта.
- Фикс из раздела 2 (разделение stdout/stderr) держится под реальной нагрузкой:
  в обоих прогонах на кластере v1.35 ноль ошибок разбора JSON эндпоинтов.
- Найденные ограничения анализатора на Java/Maven честно зафиксированы как
  направление доработки, а не выданы за фичу.
