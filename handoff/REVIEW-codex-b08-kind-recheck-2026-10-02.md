# B08-kind: перепроверка исправлений KST-01 и KST-02

Дата: 02.10.2026. База `1f38326` плюс срез Claude и его
[ответ на ревью](REVIEW-RESPONSE-claude-b08-kind-2026-10-02.md).
Skill: `review-a-prime`. **KST-01 (P2) и KST-02 (P3) закрыты; срез принят.**
Полный B08/B3 остаётся открытым.

## Редакция и результат

`sha256sum -c handoff/B08-kind-fix-evidence-claude-2026-10-02/source.sha256` —
exit 0, все OK. Изменённые scripts byte-for-byte совпадают с предложенным
inventory patch Codex. Go-файлы не изменились с независимого ревью.
Точные source hashes до/после нового live-прогона совпали:
[evidence](B08-kind-recheck-evidence-codex-2026-10-02/).

| Finding | Перепроверка | Итог |
|---|---|---|
| KST-01 | `reproduce-kst01.sh` exit 0: fake inventory failure даёт down exit 1, сохраняет state и блокирует purge. `test-b08-kind-stand.sh` exit 0: listing/Delete/TERM/KILL failures и отказы up также покрыты. Новый live up/status/down --purge прошёл на исправленном script. | Closed |
| KST-02 | Diff контракта ред. 5.2 ограничен историей редакций и ячейкой replicas §3. Удалено универсальное обещание FieldManagerConflict; явный запрет replicas проверяется до dispatch. Различены scale до/после снятия владения К13. | Closed |

Guard/PEP и serializer здесь по-прежнему TARGET: текст не является свидетельством
реализованного enforcement в production adapter. Результат HPA-пробы относится
к проверенной версии и последовательности запросов.

## Новый независимый live-прогон

Свежий собственный одноузловой kind v0.33.0, Docker 29.7.2, API server и настоящий
kubectl v1.37.0; node image закреплён digest `a1ed56cf…80ae5`, Go 1.26.8.
Kind controllers defaults, metrics-server отсутствует; UID kube-system сверён
скриптом напрямую и через proxy. Полный manifest сохранён отдельно от state dir.

```sh
APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true \
  APRIME_B08_CONTROLLERS=true APRIME_B08_RACE_ROUNDS=200 \
  GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -tags b08 -count=1 -v ./conformance/b08ext
```

Exit 0; семь top-level PASS и обе ветки CreateAcrossDeletion. Все 200 Create
раундов имели одного победителя (201) и один AlreadyExists (409), распределение
[99 101]. Все 200 K13 Update раундов имели один 200 и один plain RV Conflict (409),
распределение [91 109]. ReplicaSet PSA, HPA replicas hazard и GC ownerReference PASS.
`source-before.sha256` / `source-after.sha256` совпали. Live down --purge exit 0.

Результат дополняет прежние общие Go/shell-проверки и три независимых FAIL-мутанта
из [первого ревью](REVIEW-codex-b08-kind-2026-10-02.md), включая HPA serializer с
лишними replicas. Эти проверки после неизменившегося Go-кода повторно не расширялись.
Fake inventory fault не объявляется испытанием реального сбоя Docker daemon.

## Очистка и фиксация

Прежний кластер `aprime-b08k-437beb2a6d68` проверен перед удалением: Docker kind-label
совпал с именем, creation time `2026-10-01T14:20:15.478436769Z`; кроме системных
компонентов kind остался только namespace `aprime-b08x-aecd5a920b91` с GC fixtures
`free` и `owned`. Другие приложения при этой проверке не обнаружены.
После разрешения на удаление выполнен точный `kind delete cluster --name` с отдельным
пустым kubeconfig во временном каталоге; ambient kubeconfig не затрагивался.
Delete exit 0, удалён ровно его control-plane node. Лог сохранён в evidence.
Собственный recheck stand тоже удалён, credential files в evidence не копировались.

Коммит допустим для этого проверенного среза; он не закрывает B08/B3 и не замораживает
CRD/SQL. Следующий безопасный шаг — синхронизировать START-HERE с принятым kind-срезом,
затем выбрать следующий отсутствующий B08/B3 gate; не считать sample гонок полным
release/dispatch, expiry/revoke или Witness/DSSE свидетельством.
