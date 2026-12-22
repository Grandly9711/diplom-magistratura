# Контекст и история: полное тестирование pipeline-tool на petclinic

<details>
<summary>На других языках</summary>

**Русский** · [English](testing-session-context.en.md) · [简体中文](testing-session-context.zh-CN.md)

</details>

<a id="контекст-и-история-полное-тестирование-pipeline-tool-на-petclinic"></a>

Дата: 2026-06-03. Документ фиксирует всё, что было сделано в сессии по тестированию дипломного инструмента на реальном проекте, с результатами и текущим состоянием окружения. Черновик (untracked) — при желании перепиши под текст диплома.

<a id="1-контекст"></a>

## 1. Контекст

- **трубопроводный инструмент** — Go CLI (диплом): анализирует проект, генерирует Jenkins-пайплайн, деплоит в Kubernetes, проверяет кластер, считает DORA, добавляет observability и security-сканы. Каталог: `/home/artem/Documents/diplom-main`.
- **Тестовый проект**: `spring-petclinic-microservices` (Spring Cloud, Maven, монорепо, 8 сервисов; в docker-compose 11 сервисов). Путь: `/home/artem/Documents/diplom-test/...`.
- **Цель сессии**: протестировать инструмент по всем функциям на живом кластере и собрать материал/скриншоты для отчёта (тесты, метрики, дашборды, производительность, безопасность).

<a id="2-история-работы-хронология"></a>

## 2. История работы (хронология)

1. **Исправлен баг** в `internal/integration/kubernetes.go`: функция `runOutput` использовала `cmd.CombinedOutput()` (склейка stdout+stderr). На Kubernetes ≥1.33 `kubectl get endpoints -o json` пишет в stderr предупреждение `Warning: v1 Endpoints is deprecated...`, оно попадало в JSON → `json.Unmarshal` падал → проверка эндпоинтов ложно проваливалась. Фикс: раздельный захват stdout/stderr. Коммит `1248d92`. Соседняя `run` намеренно осталась на `CombinedOutput` (там нужен только успех/ошибка).
2. **Созданы документы**: `docs/architecture.md` (архитектура + защита), `docs/testing.md` (методика тестирования + разбор бага).
3. **Кластер**: minikube пересоздан на **4 CPU / 6 ГиБ** (kvm2, k8s v1.35.1), включён `metrics-server`. (Старый 4 ГиБ не вмещал стек.)
4. **Деплой petclinic**: kompose скачан в `/tmp/kompose` (без установки в систему), `docker-compose.yml` сконвертирован в `/tmp/petclinic-k8s` (как делает пайплайн).
   - Сценарий деградации: все 11 под квотой 2 ГиБ → допущено 4, остальные блокированы
     (тест диагностики).
   - Здоровый стек: ядро из 7 сервисов (config, discovery, api-gateway, customers, vets,
     visits, admin), образы предзагружены в VM, квота поднята до 5 ГиБ.
5. **Мониторинг** (пространство имён `monitoring`): развёрнуты Prometheus + Grafana + kube-state-metrics (`/tmp/monitoring.yaml`). Экспортёр DORA — `serve-dora` на хосте (:9091), Prometheus скрейпит его через `host.minikube.internal`. В Grafana — 3 дашборда.
6. **Нагрузка**: под `loadgen` (busybox) в пространство имён `default` бьёт по сервисам petclinic (~440 req/s). Метрики приложения (`/actuator/prometheus`) заведены в Prometheus.
7. **Безопасность**: kube-bench (Job с hostPath, `/tmp/kube-bench-job.yaml`), kubescape (`/tmp/kubescape`, v4.0.9) по манифестам petclinic.

<a id="3-результаты-тестирования"></a>

## 3. Результаты тестирования

| Тест | Результат |
|------|-----------|
| Юнит-тесты (`go test ./...`) | 132 теста, все `ok`; build/vet чисто |
| Петклиника `analyze` | java / Spring-boot / microservices / тестирование |
| Генерация (basic/deploy/security) | корректный Jenkinsfile, observability-файлы, стадия Security Scan |
| Статические проверки | базовый 5/5, deploy 8/8 `[OK]` |
| `--check-tools` | верно нашёл отсутствие kompose → failed |
| Живое: здоровый стек | Pods 7/7, развертывания 7/7, конечные точки 7/7, метрики — `passed` |
| Живое: деградация | deployments 4/11, endpoints 4/11, 75 warning-событий (квота) — `failed` |
| Фикс эндпоинтов на v1.35 | 0 ошибок разбора JSON в обоих прогонах |
| Эврика | зарегистрированы API-GATEWAY, CUSTOMERS/VETS/VISITS-SERVICE, ADMIN — приложение функционально |
| Открывается приложение (дым) | `passed 200` (~15 мс); UI на `http://localhost:18080/` |
| Производительность | ~440 req/s; средняя латентность 0.7–1.8 мс; JVM Heap 48 — 60 MiB |
| Устойчивость (`--failure-tests`) | rollout restart ~5.5 c, pod deletion ~5.4 c восстановление |
| kube-bench (CIS) | 56 PASS / 14 FAIL / 56 WARN |
| кубескейп | NSA 70.00, cis-v1.10.0 78.79; 39 прошел / 8 провалился |
| DORA (`report-dora`) | frequency 1.96/день, CFR 0.40, lead time 330 c, MTTR 1200 c |

<a id="4-ключевые-находки"></a>

## 4. Ключевые находки

- **Главный баг** (разбор JSON из-за stderr-warning) — найден живым интеграционным тестом, юнит-тесты с моками его не ловили. Исправлен и подтверждён вживую. Сильный материал в главу о методике тестирования.
- **Ограничения анализатора на Java/Maven**: зависимости из `pom.xml` не разбираются (`dependencies: null`), из-за этого сложность 8 сервисов = `low`, Maven не попадает в `build_tools`. Честно зафиксировать как направление доработки.
- **Кубескейп v4**: короткое имя `cis` не работает, нужно полное `cis-v1.10.0` (передаётся через `--kubescape-framework`).
- **Порог kubescape** `--compliance-threshold 75`: NSA 70% (< 75 → сборка упала бы), CIS 78.79% (прошёл) — гейт реально срабатывает.

<a id="5-созданные-файлы-и-артефакты"></a>

## 5. Созданные файлы и артефакты

В репозитории (untracked-черновики, кроме коммита фикса):
- `docs/architecture.md`, `docs/testing.md`, `docs/testing-session-context.md` (этот файл)
- `demo-tests.sh` — демо по разделам (`bash demo-tests.sh 1..7`)
- `TESTING-GUIDE.md` — полный сценарий прогона всех тестов

Во `/tmp` (эфемерное, до перезагрузки):
- `kompose`, `kubescape` — бинари инструментов
- `petclinic-k8s/` — манифесты из kompose; `monitoring.yaml`; `kube-bench-job.yaml`
- `dora-reports/` — примеры отчётов сборок для DORA
- отчёты: `kube-bench-report.txt`, `kubescape-out.txt`, `*-report.json`, дашборд `pt-gen-deploy/observability/grafana/dashboards/petclinic-performance.json`

Git: единственный коммит сессии — `1248d92` (фикс `runOutput`). Документы и скрипты не коммичены.

<a id="6-текущее-состояние-окружения-живое"></a>

## 6. Текущее состояние окружения (живое)

- minikube 6 ГиБ / 4 CPU, k8s v1.35.1, metrics-server.
- пространство имён `petclinic`: 7 сервисов Running, квота `mem-cap` 5 ГиБ.
- пространство имён `monitoring`: Графана, прометей, kube-state-метрика.
- пространство имён `default`: под `loadgen` (нагрузка), Job `kube-bench` (завершён).
- На хосте: `serve-dora` :9091; порт-форварды :3000 (Grafana), :9090 (Prometheus), :18080 (api-gateway).
- Дашборды Grafana: `petclinic-perf`, `dfnzhchyxab5sc` (DORA/CI-CD), `ffnzhchv6fshsf` (K8s).

<a id="7-запуск-восстановление-очистка"></a>

## 7. Запуск, восстановление, очистка

Полный сценарий всех тестов — в `TESTING-GUIDE.md`. Восстановить порт-форварды/нагрузку:

```bash
pkill -f '[k]ubectl port-forward'
kubectl port-forward -n monitoring svc/grafana 3000:3000 --address 127.0.0.1 &
kubectl port-forward -n monitoring svc/prometheus 9090:9090 --address 127.0.0.1 &
kubectl port-forward -n petclinic svc/api-gateway 18080:8080 --address 127.0.0.1 &
/home/artem/Documents/diplom-main/pipeline-tool serve-dora --input /tmp/dora-reports --listen :9091 &
```

Очистка после отчёта:

```bash
kubectl delete namespace petclinic monitoring
kubectl delete job kube-bench -n default
kubectl delete pod loadgen -n default
pkill -f '[k]ubectl port-forward'; pkill -f 'serve-dora'
```
