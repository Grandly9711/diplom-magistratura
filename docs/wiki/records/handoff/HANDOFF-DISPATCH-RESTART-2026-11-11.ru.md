# Обычный перезапуск рабочего Create scope

<details>
<summary>На других языках</summary>

**Русский** · [English](HANDOFF-DISPATCH-RESTART-2026-11-11.en.md) · [简体中文](HANDOFF-DISPATCH-RESTART-2026-11-11.zh-CN.md)

</details>

<a id="обычный-перезапуск-рабочего-create-scope"></a>

Проверенная ревизия `47284be74fd5ae41511f96415f89d75031d09df4`. Саморевью выполнено одним разработчиком.

Операторская команда `dispatch-local.py verify` проверяет установленные Docker-пины и читает сохранённый Create в трёх независимых PostgreSQL. Она связывает Attempt и локальный consume с использованным разрешением и текущим policy head. Операторский kubeconfig используется для GET к зарегистрированному API. Проверка сверяет UID `kube-system`, исходный UID Deployment и его готовность. SQL читается в транзакциях READ ONLY.

Перезапущены только OperationStore Create, policy head, Dispatch Authority и control-plane kind. Сохранились ID контейнеров и сетей, PGDATA и bind данных Kubernetes. Времена запуска четырёх контейнеров изменились. Сверка до и после дала одинаковые байты. Локальный маркер сохранил `use_authorized`, Dispatch Authority сохранила одну запись и эпоху 1, policy head сохранил ревизию 2. У `test-ns/test-app` тот же UID и одна доступная реплика.

Три scoped LOGIN выполнили только для чтения запросы к своим PostgreSQL по TLS 1.3 с проверкой CA и DNS. Два контейнера proxy сохранили состояние завершённых заданий и исходные времена запуска. Исходный Create с HTTP 201 прочитан в предыдущем логе API. В текущем логе новых Create для этого исполнителя не было. Прогон от начала перезапуска до завершения проверок занял около 30 секунд.

Полное состояние рабочей доставки совпало при сверке до и после. Floor сохранил последовательность 3. Совпали SHA-256 и inode контрольная точка, ревизия источника 5 и времена запуска шести контейнеров доставки. Проверка относится к сохранности текущего Create после штатного перезапуска контейнеров.

В Docker прошли все 13 проверок source gate, включая Go race. Содержимое 709 входов сверено с Git проверенной ревизии.

[Команда оператора](../../../../scripts/docker-delivery/WORK-LOCAL.md#защищённый-create-через-proxy) · [Запись перезапуска](../../../../handoff/DISPATCH-RESTART-2026-11-11-evidence/restart.json) · [Сохранённый Create](../../../../handoff/DISPATCH-RESTART-2026-11-11-evidence/retained-create.json) · [Результаты проверок](../../../../handoff/DISPATCH-RESTART-2026-11-11-evidence/qualification.json)

[Исходный документ](../../../../handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.md)
