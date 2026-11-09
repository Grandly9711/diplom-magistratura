# Jenkins + k3s для IoT и edge-устройств

Инструкция для IoT, edge и одноплатных устройств, где кластер уже работает
как k3s.

В отличие от minikube, pipeline-tool не ставит и не запускает k3s. Он
генерирует пайплайны для runtime k3s и проверяет состояние кластера через
kubectl. Контекст кластера передавайте явно через `--kube-context`: без него
сгенерированный Deploy работает как legacy demo на текущем контексте, а живые
проверки отказывают.

Ссылки:

- быстрый старт k3s: https://docs.k3s.io/quick-start
- доступ к кластеру: https://docs.k3s.io/cluster-access
- приватный реестр: https://docs.k3s.io/installation/private-registry

## 1. Доступ к k3s

На сервере k3s kubeconfig лежит в:

```bash
/etc/rancher/k3s/k3s.yaml
```

Это административный credential оператора (`system:admin` / `system:masters`).
Он остаётся на k3s-хосте под root:root с mode `0600`. Локальные проверки оператора:

```bash
sudo stat -c '%u:%g %a' /etc/rancher/k3s/k3s.yaml  # 0:0 600
sudo kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml --context default get nodes
```

Установщик сохраняет в systemd явный префикс аргументов сервера:

```bash
server --write-kubeconfig /etc/rancher/k3s/k3s.yaml --write-kubeconfig-mode 0600 --write-kubeconfig-group root
```

При fresh/re-run/`--skip-k3s` он проверяет persistent unit, структурированный
effective ExecStart systemd и его MainPID, owner/mode файла до обращения к API.
k3s скрывает process title, поэтому `/proc/cmdline` не является источником флагов.
Проверка требует работающие systemd/systemctl и busctl с JSON output. Поддерживается один
прямой systemd ExecStart с этим префиксом; wrapper, дополнительные exec hooks,
expansion, дублирующие kubeconfig-флаги, drop-ins и pending daemon-reload дают
отказ. Конфигурация и credentials автоматически не исправляются. Оператору нужно
сохранить остальные необходимые server options после префикса, убрать конфликтующие
настройки и запланировать daemon-reload/restart. Затем повторить проверку:

```bash
sudo python3 -I -B scripts/check-k3s-admin.py
```

Не переносите admin kubeconfig в CI. `chmod` защищает текущий файл, но не старую
копию; явные CLI-флаги задают настройку следующего старта. Смысл параметров и их
приоритет описаны в [k3s server](https://docs.k3s.io/cli/server) и
[configuration](https://docs.k3s.io/installation/configuration).

### Отдельный CI observer

В reference-профиле доверенный observer читает только Deployment `ci-demo/app`.
Build agent не получает этот credential. Оператор отдельно создаёт namespace и
Deployment, проверяет effective grants (включая ClusterRoleBindings и группы)
и применяет [минимальный RBAC](k8s/ci/observer.yaml). Это единственное действие
этого principal: GET точного объекта; Secrets, списки, exec, RBAC и mutations
не выдаются. Для другого target требуется явное согласованное изменение RBAC.

Оператор на доверенном хосте получает только короткоживущий ServiceAccount token
и public server CA. `--server` должен соответствовать SAN сертификата API. Public
CA можно взять из `server/tls/server-ca.crt` k3s; приватные ключи не копируются.
Ни stdout токена, ни admin config не сохраняются в job logs или artifacts:

```bash
sudo kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml --context default apply -f k8s/ci/observer.yaml
set -o pipefail
sudo kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml --context default -n ci-demo \
  create token ci-observer --duration=10m -o json |
  python3 -I -B scripts/ci-observer-config.py \
    --server https://k3s.example.test:6443 --ca-file /trusted/public-server-ca.crt \
    --namespace ci-demo --output /trusted/new-ci-client
```

Writer принимает фактический срок не более 10 минут, создаёт новый каталог `0700`
и файлы `0600`: public CA, token и kubeconfig с `tokenFile`. Это не свидетельство
полномочий: их задаёт API/RBAC. Доставляйте весь набор только выделенному
доверенному observer, сохраняя относительные пути и закрытые права; не в workspace
недоверенного build. Положительная CI-проверка:

```bash
kubectl --kubeconfig /trusted/new-ci-client/client.json --context ci-observer \
  -n ci-demo get deployment app -o json
```

Это доступ к Kubernetes metadata, не A′ Witness proof и не разрешение выпуска.
Он не подходит для широких live smoke/metrics/deploy сценариев ниже: такие
операторские legacy demos не должны получать дополнительные CI-права ради PASS.
Разделение controller/build/deploy Jenkins квалифицируется отдельным срезом.

### Если admin credential уже передавался

1. Остановить затронутые CI jobs/доставку credentials и убрать копии из рабочих
   каталогов, хранилищ и artifacts. Это containment, а не криптографический отзыв.
2. Запланировать отдельное обслуживание всех API servers. Удаление RoleBinding,
   новая копия kubeconfig, chmod и перевыпуск leaf через `certificate rotate`
   не лишают старый `system:masters` сертификат его полномочий.
3. По [процедуре K3s CA rotation](https://docs.k3s.io/cli/certificate) подготовить
   независимое новое основание client trust и re-enrollment всех нужных clients.
   Старый client CA не должен остаться ни в одном принимаемом authentication
   bundle или cross-signed пути. Новая root CA требует disruptive rotation и
   согласованного обновления узлов; не подменять файлы действующего TLS каталога.
4. На каждом API endpoint подтвердить отказ старого synthetic/скомпрометированного
   credential и работу нового operator credential. Пока старый credential
   принимается, отзыв не завершён. Если такое обслуживание пока невозможно,
   ограничить API ingress и оставить инцидент открытым; сетевой containment
   не объявлять отзывом сертификата. Реальная ротация здесь не выполняется.

## 2. Доставка образа

Для k3s пайплайны не используют `minikube docker-env`. Они собирают и пушат
образ, который кластер может скачать.

Возьмите реестр, доступный со всех узлов k3s:

```bash
export APP_IMAGE=registry.local/demo/app
```

Сгенерируйте Jenkinsfile (`k3s-edge` — пример имени context из kubeconfig
агента; без `--kube-context` Deploy работает как legacy demo на текущем
контексте):

```bash
go run . generate ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --image "$APP_IMAGE"
```

Если реестр требует аутентификации, настройте image pull secrets в Kubernetes
и доступ к реестру для агента Jenkins. Реестр для containerd в k3s задаётся в
`/etc/rancher/k3s/registries.yaml`, после правки нужен перезапуск k3s.

Важно: если вы деплоите готовые манифесты `k8s/`, `kubernetes/`, Helm или
Kustomize, они должны сами ссылаться на тот же образ, что передан в `--image`.
Режим `--image-injection workloads` сейчас отключён: генератор отказывает,
поскольку не может доказать владение изменяемой нагрузкой.

## 3. Генерация и проверка пайплайна

Генерация:

```bash
go run . generate ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --image registry.local/demo/app \
  --observability \
  --prometheus \
  --grafana \
  --jenkins-metrics \
  --benchmarks \
  --dora
```

Проверка пайплайна и сбор состояния кластера:

```bash
go run . test-pipeline ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --image registry.local/demo/app \
  --run-kubernetes-checks \
  --kube-context k3s-edge \
  --namespace default \
  --workload api \
  --container application \
  --watch \
  --metrics \
  --events \
  --logs \
  --output-report ./reports/k3s-integration-report.json
```

Чтобы не повторять флаг, используйте `KUBERNETES_RUNTIME`:

```bash
export KUBERNETES_RUNTIME=k3s
go run . test-pipeline ./demo-app --deploy --image registry.local/demo/app --run-kubernetes-checks \
  --kube-context k3s-edge --namespace default --workload api --container application
```

`k3s-edge`, `api` и `application` — пример имён context, Deployment и
контейнера; замените их своими. `--selector` не заменяет точную цель.

## 4. Изолированная CI-сборка

```bash
cp Jenkinsfile.isolated-build.example Jenkinsfile
```

Используйте [профиль отдельного disposable agent](MINIKUBE_JENKINS_SETUP.md):
controller executors=0, public source/cache подготовлены заранее, в build нет
Kubernetes/deploy/admin credentials и Docker socket. Pipeline example требует
отдельно подготовленных workflow plugins; квалифицированный core Freestyle
исполняет `scripts/ci-isolated-build.sh` без них. Внешние launcher/deployer получают
разные узкие capabilities после установки и проверки server admission и CNI.
Положительный reference-прогон подтверждён на kind/Cilium, не на live k3s.

`Jenkinsfile.k3s.example` сохранён как операторский legacy demo с live/deploy
стадиями. Он не назначается недоверенному build и не расширяет его права.

## 5. Проверки сервисов

Следующие проверки запускает отдельный доверенный оператор/observer со своим
явным kubeconfig/context, не build job. Монитор использует выбранный kubectl
контекст; перед запуском проверьте точную цель:

```bash
./scripts/realtime-service-watch.sh \
  -n default \
  --once \
  --fail-on-degraded
```

In-cluster smoke-проверка тоже работает через kubectl:

```bash
./scripts/minikube-service-integration.sh \
  -n default \
  --service my-service \
  --path /health
```

В названии скрипта осталось `minikube`, но по сути это обычная in-cluster
проверка через curl.

## 6. Заметки по IoT

- k3s для устройств с постоянным edge-кластером, minikube для локальных демо.
- Не запускайте и не останавливайте k3s из CI, если это не часть provisioning.
- Держите имена образов registry-qualified.
- Выдавайте CI отдельные capability credentials; храните их только в доверенном
  observer/deploy процессе. Admin kubeconfig в Jenkins не передаётся.
- Для multi-node k3s проверьте, что каждый узел может скачать образ.

## 7. Частые команды

Кластер:

```bash
kubectl get nodes -o wide
kubectl get pods -A
kubectl top nodes
```

Роллаут:

```bash
kubectl -n default rollout status deployment/myapp
```

События:

```bash
kubectl -n default get events --sort-by=.lastTimestamp
```

Отчёт:

```bash
cat ./reports/k3s-integration-report.json
```

## 8. Security-сканы (kube-bench + kubescape)

pipeline-tool может добавить в пайплайн опциональные сканеры в отдельной
стадии `Security Scan`. Они пишут JSON-отчёты и работают только при
включённой security (`--no-security` их выключает). kube-hunter и так
запускается на деплое.

kube-bench запускает CIS-бенчмарк. На k3s стандартный CIS шумит, поэтому без
выбранного бенчмарка стадия печатает предупреждение. Укажите профиль под k3s:

```bash
go run . generate ./demo-app \
  --deploy \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --image registry.local/demo/app \
  --kube-bench \
  --kube-bench-benchmark k3s-cis-1.24
```

kubescape сканирует манифесты по выбранным фреймворкам и может уронить сборку
по порогу:

```bash
go run . generate ./demo-app \
  --kubescape \
  --kubescape-framework nsa,cis \
  --kubescape-threshold 75
```

Свои политики: kube-bench берёт каталог через `--kube-bench-config <dir>`,
kubescape берёт файл через `--kubescape-policy <file>`.

Скрипт `scripts/check-pipeline-on-project.sh` принимает эти флаги и
пробрасывает их в `generate` и `test-pipeline`:

```bash
./scripts/check-pipeline-on-project.sh \
  --project ./demo-app \
  --kubernetes-runtime k3s \
  --kube-context k3s-edge \
  --kube-bench --kube-bench-benchmark k3s-cis-1.24 \
  --kubescape --kubescape-framework nsa,cis --kubescape-threshold 75
```

Отчёты `kube-bench-report.json` и `kubescape-report.json` архивируются вместе
с остальными.

Заметка: kube-bench запускается одноразовым подом. Полные CIS-проверки узла
требуют привилегированного Job с hostPath; лёгкая форма пода здесь покрывает
проверки уровня кластера и нагрузок, а также контролы из своего образа.
