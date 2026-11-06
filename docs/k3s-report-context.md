# Контекст тестирования на k3s (для отчёта)

Дата: 2026-06-09. Сырьё для главы отчёта о тестировании инструмента на k3s: что
проверено на реальном кластере и с какими результатами. Перепиши своими словами под
текст диплома.

## 1. Зачем
`pipeline-tool` поддерживает Kubernetes-runtime `k3s` (для edge/IoT). Цель — показать,
что инструмент работает на настоящем k3s, а не только на minikube: анализ проекта,
генерация k3s-ориентированного Jenkinsfile, живые проверки кластера, security-сканы.

## 2. Окружения
- **Рабочий кластер (VPS):** Debian 12, 4 CPU / 6 ГБ, виртуализация KVM; k3s,
  Kubernetes **v1.35.5+k3s1**, узел `Ready`. Развёрнут лёгкий проект
  **example-voting-app** (5 сервисов на готовых публичных образах: vote, result,
  worker, redis, db). Всё поднялось полностью.
- **Локальный k3s (ноутбук):** хост `honor`, k3s установлен **по официальной
  инструкции** (`get.k3s.io`), Kubernetes v1.35.5+k3s1. Использован для лёгкого
  приложения **podinfo** (официальный Helm-чарт).

## 3. Что работает (с результатами)
### 3.1 Анализ проекта
`analyze` на podinfo: язык **go**, тип backend, dockerized; разобраны **зависимости
из go.mod** (74 пакета), `testing=true`, build_tools `[docker, make]`, deployment
`[helm, docker]`. На voting-app анализ так же корректен (java и т.п.).

### 3.2 Генерация k3s-пайплайна
`generate ... --kubernetes-runtime k3s --deploy --image registry.local/...`:
- стадии **Build / Test / Ensure Kubernetes Cluster** (k3s, не minikube) **/ Deploy**
  (`docker build` + условный `docker push` под `KUBERNETES_IMAGE_PUSH`, kube-hunter)
  **/ Security Scan / Publish Pipeline Report**;
- с флагами observability/DORA дополнительно пишутся ассеты Prometheus/Grafana и
  стадии отчётов DORA.

### 3.3 Живые проверки кластера — главный результат (VPS, voting-app)
`test-pipeline --run-kubernetes --kubernetes-runtime k3s --namespace vote`:
```
nodes 1/1 | pods 5/5 | deployments 5/5 | endpoints 4/4 | metrics nodes=1 pods=5
Pipeline integration checks passed.
```
Инструмент использовал текущий kubectl-контекст k3s, достучался до API, собрал
метрики. Узел под нагрузкой: cpu ~14 %, memory ~16 % (запас большой).

### 3.4 Сценарий деградации + диагностика (локальный k3s, podinfo)
Поды Running, но Service без готовых endpoint'ов:
```
pods 4/4 | deployments 1/1 | endpoints 0/1
degraded: service/podinfo has no ready endpoints
```
Инструмент вывел первопричины в warning-событиях: flannel `subnet.env`, ошибки
readiness/liveness exec-проб (`context canceled`), HPA не получил метрики. Это прямо
демонстрирует ценность живых проверок: инструмент ловит сбой и показывает причину.

## 4. Находки и честные ограничения
- **Локальный podinfo не доходит до «зелёного» из-за окружения, не из-за инструмента.**
  exec-пробы podinfo отменяются containerd на ноутбуке (`context canceled`), поэтому
  поды не попадают в EndpointSlice (он пустой при Running-подах — подтверждено:
  и legacy Endpoints, и EndpointSlice пусты). На VPS такой проблемы нет.
- **flannel `subnet.env`** транзиентно теряется после ребута/сна машины → временные
  `FailedCreatePodSandBox`; лечится `sudo systemctl restart k3s`.
- **k3s + сборка Docker** требует registry-qualified `--image` — по дизайну: на
  не-minikube кластере образ должен попасть в реестр, доступный кластеру.
- Для гарантированно зелёного **локального** скриншота достаточно приложения без
  exec-проб (например, `nginx`).

## 5. Цифры для отчёта (рабочий k3s, VPS)
- Узел `Ready`, Kubernetes **v1.35.5+k3s1**.
- Здоровый стек: **pods 5/5, deployments 5/5, endpoints 4/4 → passed**.
- Деградация (локально): **endpoints 0/1**, инструмент показал первопричины.
- Ресурсы узла под нагрузкой: cpu ~14 %, memory ~16 %.

## 6. Воспроизводимость
- `scripts/k3s-test-server-setup.sh` — поднятие k3s + сборка инструмента + деплой
  voting-app + базовая живая проверка.
- `scripts/k3s-demo-tests.sh` — полный прогон по разделам 1–8 (автотесты, analyze,
  generate, статические проверки, состояние кластера, live, resilience+smoke,
  kubescape/kube-bench).
- Точные команды для показа пайплайнов — см. раздел ниже / в отчёте.
